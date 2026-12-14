// Launch sequence: propellant load -> pressurant fill (transient) -> turbine spin-up (transient) -> live 3D flight.
const THREE_URL = 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js';
let threeP = null;
const getThree = () => threeP || (threeP = import(/* @vite-ignore */ THREE_URL));

const G0 = 9.80665, MU = 3.986004418e14, RE = 6.371e6, DEG = Math.PI / 180;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const fmt = (v, d = 0) => Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const kg = (m) => m >= 1e4 ? fmt(m / 1e3, 1) + ' t' : fmt(m, 0) + ' kg';
const STAGES = ['LOAD PROPELLANT', 'PRESSURIZE', 'SPIN-UP', 'FLIGHT'];

export default function (component) {
  const { data, parentElement, setStateValue } = component;
  let root = parentElement.querySelector('.lc-root');
  if (root && root.dataset.sig === data.sig && root._game) {
    root._game.setState = setStateValue;
    root._gen = (root._gen || 0) + 1;
    const g = root._gen;
    return () => setTimeout(() => { if (root._gen === g) root._destroy(); }, 150);
  }
  if (root && root._destroy) root._destroy();
  parentElement.querySelectorAll('.lc-root').forEach(e => e.remove());
  root = document.createElement('div');
  root.className = 'lc-root';
  root.tabIndex = 0;
  root.dataset.sig = data.sig;
  parentElement.appendChild(root);
  root._gen = 1;
  const game = new Game(root, data, setStateValue);
  root._game = game;
  let dead = false;
  root._destroy = () => { if (dead) return; dead = true; game.destroy(); root.remove(); };
  return () => setTimeout(() => { if (root._gen === 1) root._destroy(); }, 150);
}

// =====================================================================================
class Game {
  constructor(root, data, setState) {
    this.root = root; this.P = data.p; this.goal = data.goal; this.sig = data.sig; this.setState = setState;
    const P = this.P;
    this.stage = 0;
    this.done = [false, false, false];
    this.load = { mf: P.m_f_nom, mo: P.m_o_nom };
    this.pres = { m: 1e5 * P.V_b / (P.R_he * P.T_amb), T: P.T_amb, open: 0.6, flowing: false, warp: 2, t: 0, hist: [], bursts: 0, armed: null };
    this.spin = null;
    this.flight = null;
    this.raf = 0; this.last = performance.now();
    this.keys = {};
    root.innerHTML = `<div class="lc-tabs"></div><div class="lc-body"></div>`;
    this.tabsEl = root.querySelector('.lc-tabs');
    this.body = root.querySelector('.lc-body');
    this.onKey = (e) => this.key(e, true);
    this.onKeyUp = (e) => this.key(e, false);
    root.addEventListener('keydown', this.onKey);
    root.addEventListener('keyup', this.onKeyUp);
    this.drawTabs();
    this.show(0);
    const loop = (t) => {
      const dt = Math.min((t - this.last) / 1000, 0.1);
      this.last = t;
      try { this.tick(dt); } catch (err) { console.error(err); }
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.root.removeEventListener('keydown', this.onKey);
    this.root.removeEventListener('keyup', this.onKeyUp);
    if (this.view) this.view.dispose();
    this.view = null;
  }

  unlocked(i) { return i === 0 || this.done.slice(0, i).every(Boolean); }

  drawTabs() {
    this.tabsEl.innerHTML = STAGES.map((s, i) => {
      const cls = ['lc-tab', i === this.stage ? 'on' : '', i < 3 && this.done[i] ? 'ok' : '', this.unlocked(i) ? '' : 'lock'].join(' ');
      return `<div class="${cls}" data-i="${i}"><b>${String(i + 1).padStart(2, '0')}${i < 3 && this.done[i] ? ' ✓' : ''}</b>${s}</div>`;
    }).join('');
    this.tabsEl.querySelectorAll('.lc-tab').forEach(el => el.onclick = () => {
      const i = +el.dataset.i;
      if (!this.unlocked(i)) return;
      if (this.flight && this.flight.active && i !== 3) return;
      this.show(i);
    });
  }

  show(i) {
    if (this.view && i !== 3) { this.view.dispose(); this.view = null; }
    this.stage = i;
    this.drawTabs();
    this.body.innerHTML = '';
    const pane = document.createElement('div');
    pane.className = i === 3 ? 'fl' : 'lc-pane';
    this.body.appendChild(pane);
    this.pane = pane;
    [this.paneLoad, this.panePres, this.paneSpin, this.paneFlight][i].call(this, pane);
  }

  complete(i) { this.done[i] = true; this.drawTabs(); }

  tick(dt) {
    if (this.stage === 1) this.tickPres(dt);
    if (this.stage === 2) this.tickSpin(dt);
    if (this.stage === 3) this.tickFlight(dt);
  }

  key(e, down) {
    if (this.stage !== 3) return;
    const k = e.key.toLowerCase();
    const used = ['w', 's', 'a', 'd', 'z', 'x', ' ', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown', 'shift', 'control', 'm', 'p', ',', '.', 'r'];
    if (!used.includes(k)) return;
    e.preventDefault();
    this.keys[k] = down;
    if (!down) return;
    const F = this.flight;
    if (!F) return;
    if (k === 'z') F.thr = 1;
    if (k === 'x') F.thr = 0;
    if (k === ' ') this.ignite();
    if (k === 'm') this.toggleMap();
    if (k === 'p') this.toggleHold();
    if (k === '.') this.setWarp(+1);
    if (k === ',') this.setWarp(-1);
  }

  // ------------------------------------------------------------------ physics helpers
  of() { return this.load.mo / Math.max(this.load.mf, 1e-9); }
  isp(of, pf) {
    const P = this.P;
    const base = P.isp_vac - (P.isp_vac - P.isp_sl) * pf;
    return Math.max(base * (1 - P.c_isp * (of / P.of_opt - 1) ** 2), 0);
  }
  mixStatus(of) { return of < this.P.of_min ? 'fuel_rich' : of > this.P.of_max ? 'ox_rich' : 'ok'; }
  heNeed() { const P = this.P; return P.P_reg * P.V_tanks / (P.R_he * P.T_amb); }
  heUsable(m, T) {
    const P = this.P, Pb = m * P.R_he * T / P.V_b;
    if (Pb <= P.P_reg) return 0;
    return m - m * Math.pow(P.P_reg / Pb, 1 / P.k_he);
  }

  // ================================================================== 01 LOAD
  paneLoad(pane) {
    const P = this.P;
    pane.innerHTML = `
      <div class="col" style="width:300px">
        <div class="tanks">
          <div class="tankcol"><div class="tank"><div class="liq f"></div><div class="cap"></div><div class="lbl">${P.fuel}</div><div class="pct pf"></div></div><div class="m mf"></div></div>
          <div class="tankcol"><div class="tank"><div class="liq o"></div><div class="cap"></div><div class="lbl">${P.ox}</div><div class="pct po"></div></div><div class="m mo"></div></div>
        </div>
        <div class="note" style="text-align:center">Dashed line = tank full. Each tank holds 112 % of the nominal load.</div>
      </div>
      <div class="col" style="flex:1">
        <div class="card sl"><div class="t"><span>${P.fuel} (FUEL)</span><span class="vf"></span></div><input type="range" class="rf" min="0" max="${P.cap_f}" step="${P.cap_f / 400}"></div>
        <div class="card sl"><div class="t"><span>${P.ox} (OXIDIZER)</span><span class="vo"></span></div><input type="range" class="ro" min="0" max="${P.cap_o}" step="${P.cap_o / 400}"></div>
        <div class="card">
          <div class="row" style="justify-content:space-between"><span class="k">MIXTURE RATIO O/F = m<sub>ox</sub> / m<sub>fuel</sub></span><span class="badge st"></span></div>
          <div class="mix"><div class="zone"></div><div class="opt"></div><div class="cur"></div></div>
          <div class="mixlab"><span>FUEL-RICH · NO IGNITION</span><span>BEST ${P.of_opt.toFixed(2)}</span><span>OX-RICH · BURN-THROUGH</span></div>
        </div>
        <div class="grid3">
          <div class="card"><div class="k">O/F</div><div class="v vof"></div></div>
          <div class="card"><div class="k">ISP · SEA LEVEL / VAC</div><div class="v visp"></div></div>
          <div class="card"><div class="k">LIFT-OFF MASS</div><div class="v vm0"></div></div>
          <div class="card"><div class="k">LIFT-OFF T/W</div><div class="v vtw"></div></div>
          <div class="card"><div class="k">IDEAL Δv</div><div class="v vdv"></div></div>
          <div class="card"><div class="k">BURN TIME AT FULL THROTTLE</div><div class="v vlo"></div></div>
        </div>
        <div class="row">
          <button class="btn bnom">NOMINAL LOAD</button>
          <button class="btn bfill">FILL BOTH TANKS</button>
          <button class="btn bmatch">MATCH TO BEST O/F</button>
          <div style="flex:1"></div>
          <button class="btn pri bgo">LOAD COMPLETE →</button>
        </div>
        <div class="note">Both turbopumps are on one shaft, so they always draw the tanks at the loaded O/F and empty them together.
          Off the best ratio the exhaust carries less energy per kilogram (lower Isp). Outside the blue window the engine
          <b>won't light</b> (fuel-rich) or <b>burns through</b> (oxidizer-rich).</div>
      </div>`;
    const q = (s) => pane.querySelector(s);
    const rf = q('.rf'), ro = q('.ro');
    rf.value = this.load.mf; ro.value = this.load.mo;
    const span = P.of_max * 1.3;
    q('.zone').style.left = (P.of_min / span * 100) + '%';
    q('.zone').style.width = ((P.of_max - P.of_min) / span * 100) + '%';
    q('.opt').style.left = (P.of_opt / span * 100) + '%';
    const upd = () => {
      this.load.mf = +rf.value; this.load.mo = +ro.value;
      const { mf, mo } = this.load, of = this.of(), st = this.mixStatus(of);
      q('.liq.f').style.height = (mf / P.cap_f * 89) + '%';
      q('.liq.o').style.height = (mo / P.cap_o * 89) + '%';
      q('.pf').textContent = Math.round(mf / P.m_f_nom * 100) + '%';
      q('.po').textContent = Math.round(mo / P.m_o_nom * 100) + '%';
      q('.mf').textContent = kg(mf); q('.mo').textContent = kg(mo);
      q('.vf').textContent = kg(mf); q('.vo').textContent = kg(mo);
      q('.cur').style.left = clamp(of / span * 100, 0, 100) + '%';
      q('.vof').innerHTML = isFinite(of) ? of.toFixed(2) : '∞';
      const sl = this.isp(of, 1), vac = this.isp(of, 0), best = P.isp_vac;
      q('.visp').innerHTML = `${fmt(sl)} / ${fmt(vac)}<small>s · ${fmt(vac / best * 100)}%</small>`;
      const m0 = P.m_dry + mf + mo;
      q('.vm0').innerHTML = kg(m0);
      const pf0 = P.h0 > 0 ? Math.exp(-P.h0 / 8500) : 1;
      const F = P.n_eng * P.x * P.mdot_nom * this.isp(of, pf0) * G0;
      const tw = F / (m0 * G0);
      q('.vtw').innerHTML = P.h0 > 0 ? `${tw.toFixed(2)}<small>in flight</small>` : tw.toFixed(2);
      q('.vtw').style.color = (P.h0 > 0 || tw > 1) ? '#fff' : '#ff7a2e';
      const dv = vac * G0 * Math.log(m0 / P.m_dry);
      q('.vdv').innerHTML = `${fmt(dv / 1e3, 2)}<small>km/s</small>`;
      q('.vlo').innerHTML = `${fmt((mf + mo) / (P.n_eng * (P.x * P.mdot_nom + P.mdot_gg)))}<small>s · tanks empty together</small>`;
      const b = q('.st');
      b.className = 'badge st ' + (st === 'ok' ? (Math.abs(of / P.of_opt - 1) < 0.05 ? 'ok' : 'mid') : 'bad');
      b.textContent = st === 'ok' ? (Math.abs(of / P.of_opt - 1) < 0.05 ? 'NEAR BEST' : 'WILL RUN · LOW ISP') : st === 'fuel_rich' ? 'TOO FUEL-RICH' : 'TOO OX-RICH';
      if (mf <= 0 || mo <= 0) { b.className = 'badge st bad'; b.textContent = 'EMPTY TANK'; }
      q('.bgo').disabled = mf <= 0 || mo <= 0;
    };
    rf.oninput = ro.oninput = upd;
    q('.bnom').onclick = () => { rf.value = P.m_f_nom; ro.value = P.m_o_nom; upd(); };
    q('.bfill').onclick = () => { rf.value = P.cap_f; ro.value = P.cap_o; upd(); };
    q('.bmatch').onclick = () => {
      const mf = +rf.value, mo = mf * P.of_opt;
      if (mo <= P.cap_o) ro.value = mo; else { ro.value = P.cap_o; rf.value = P.cap_o / P.of_opt; }
      upd();
    };
    q('.bgo').onclick = () => { this.complete(0); this.show(1); };
    upd();
  }

  // ================================================================== 02 PRESSURIZE
  panePres(pane) {
    const P = this.P;
    pane.innerHTML = `
      <div class="col" style="flex:1.35">
        <canvas class="plot pp" height="300"></canvas>
        <div class="grid3">
          <div class="card"><div class="k">BOTTLE PRESSURE</div><div class="v vP"></div></div>
          <div class="card"><div class="k">GAS TEMPERATURE</div><div class="v vT"></div></div>
          <div class="card"><div class="k">HELIUM IN BOTTLE</div><div class="v vm"></div></div>
        </div>
        <div class="note">Rigid bottle, unsteady filling: <b>d(mu)/dt = ṁ<sub>in</sub>h<sub>in</sub> + Q̇<sub>wall</sub></b>. Gas arriving at
          ${P.T_amb.toFixed(0)} K pushes in flow work, so a fast fill heats the helium toward k·T<sub>line</sub> ≈ ${fmt(P.k_he * P.T_amb)} K.
          The walls then cool it and the pressure falls. A hot bottle at the same pressure holds less helium.</div>
      </div>
      <div class="col" style="width:330px">
        <div class="card sl"><div class="t"><span>FILL VALVE OPENING</span><span class="vo"></span></div><input type="range" class="ro" min="5" max="100" step="1"></div>
        <div class="row"><button class="btn pri bval">OPEN VALVE</button><button class="btn bvent">VENT</button>
          <div style="flex:1"></div><span class="k">WARP</span><button class="btn bw" data-w="1">1×</button><button class="btn bw" data-w="4">4×</button><button class="btn bw" data-w="10">10×</button></div>
        <div class="card">
          <div class="row" style="justify-content:space-between"><span class="k">PRESSURANT FOR THE WHOLE BURN</span><span class="k vneed"></span></div>
          <div class="meter" style="margin-top:8px"><i class="mi"></i><div class="need"></div></div>
          <div class="note vmeter" style="margin-top:6px"></div>
        </div>
        <div class="card"><div class="note">
          Supply line ${fmt(P.P_supply / 1e5)} bar · <span style="color:#ff4d3a">bottle bursts at ${fmt(P.P_burst / 1e5)} bar</span><br>
          Regulator holds the tanks at ${(P.P_reg / 1e5).toFixed(1)} bar. Below ${(P.P_npsh / 1e5).toFixed(1)} bar the pumps cavitate.</div></div>
        <div class="badge pst" style="align-self:flex-start"></div>
        <div style="flex:1"></div>
        <button class="btn pri barm">ARM PRESSURANT →</button>
      </div>`;
    const q = (s) => pane.querySelector(s);
    this.pq = q;
    const ro = q('.ro');
    ro.value = this.pres.open * 100;
    ro.oninput = () => { this.pres.open = ro.value / 100; q('.vo').textContent = ro.value + ' %'; };
    ro.oninput();
    q('.bval').onclick = () => { this.pres.flowing = !this.pres.flowing; };
    q('.bvent').onclick = () => { this.pres.flowing = false; this.pres.m = 1e5 * P.V_b / (P.R_he * P.T_amb); this.pres.T = P.T_amb; this.pres.hist = []; this.pres.t = 0; };
    pane.querySelectorAll('.bw').forEach(b => b.onclick = () => { this.pres.warp = +b.dataset.w; });
    q('.barm').onclick = () => {
      const S = this.pres;
      S.flowing = false;
      S.armed = { usable: this.heUsable(S.m, S.T), P: S.m * P.R_he * S.T / P.V_b, T: S.T };
      this.complete(1); this.show(2);
    };
    const c = q('.pp');
    c.width = c.clientWidth * devicePixelRatio; c.height = 300 * devicePixelRatio;
    this.drawPres();
  }

  presRhs(m, T, open) {
    const P = this.P, Pb = m * P.R_he * T / P.V_b, cv = P.cp_he - P.R_he;
    let mi = 0;
    if (open > 0 && Pb < P.P_supply) {
      const rho = P.P_supply / (P.R_he * P.T_amb);
      mi = P.CdA * open * Math.sqrt(2 * rho * (P.P_supply - Pb));
    }
    return [mi, (mi * (P.cp_he * P.T_amb - cv * T) + P.hA * (P.T_amb - T)) / (m * cv)];
  }

  tickPres(dt) {
    const S = this.pres, P = this.P;
    let left = dt * S.warp;
    const o = S.flowing ? S.open : 0;
    while (left > 1e-9) {
      const h = Math.min(0.05, left); left -= h;
      const k1 = this.presRhs(S.m, S.T, o);
      const k2 = this.presRhs(S.m + h / 2 * k1[0], S.T + h / 2 * k1[1], o);
      const k3 = this.presRhs(S.m + h / 2 * k2[0], S.T + h / 2 * k2[1], o);
      const k4 = this.presRhs(S.m + h * k3[0], S.T + h * k3[1], o);
      S.m += h / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]);
      S.T += h / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]);
      S.t += h;
      const Pb = S.m * P.R_he * S.T / P.V_b;
      if (!S.hist.length || S.t - S.hist[S.hist.length - 1][0] > 0.25) S.hist.push([S.t, Pb, S.T]);
      if (Pb > P.P_burst) {
        S.bursts++; S.flowing = false;
        S.m = 1e5 * P.V_b / (P.R_he * P.T_amb); S.T = P.T_amb; S.hist = []; S.t = 0;
        S.lastBurst = `BOTTLE BURST at ${fmt(Pb / 1e5)} bar — new bottle fitted`;
        this.pane.classList.remove('boom'); void this.pane.offsetWidth; this.pane.classList.add('boom');
        break;
      }
    }
    if (S.hist.length > 1600) S.hist = S.hist.filter((_, i) => i % 2 === 0);
    this.drawPres();
  }

  drawPres() {
    const q = this.pq, S = this.pres, P = this.P;
    if (!q || !q('.pp')) return;
    const Pb = S.m * P.R_he * S.T / P.V_b;
    q('.vP').innerHTML = `${fmt(Pb / 1e5, 1)}<small>bar</small>`;
    q('.vT').innerHTML = `${fmt(S.T)}<small>K</small>`;
    q('.vm').innerHTML = `${S.m < 10 ? S.m.toFixed(3) : fmt(S.m, 1)}<small>kg</small>`;
    const b = q('.bval');
    b.textContent = S.flowing ? 'CLOSE VALVE' : 'OPEN VALVE';
    b.className = 'btn bval ' + (S.flowing ? 'warn' : 'pri');
    this.pane.querySelectorAll('.bw').forEach(x => x.classList.toggle('on', +x.dataset.w === S.warp));
    const need = this.heNeed(), use = this.heUsable(S.m, S.T);
    const full = need * 1.6;
    q('.mi').style.width = clamp(use / full * 100, 0, 100) + '%';
    q('.mi').className = 'mi' + (use < need * P.P_npsh / P.P_reg ? ' short' : '');
    q('.need').style.left = (need / full * 100) + '%';
    q('.vneed').textContent = `NEED ${need < 10 ? need.toFixed(2) : fmt(need, 1)} kg`;
    const frac = use / need;
    q('.vmeter').innerHTML = `Usable now: <b>${use < 10 ? use.toFixed(2) : fmt(use, 1)} kg</b> (${fmt(frac * 100)} % of the burn).` +
      (frac >= 1 ? ' Tanks stay at regulator pressure to burnout.' :
        frac >= P.P_npsh / P.P_reg ? ' Tank pressure will sag late in the burn but stays above the cavitation limit.' :
          ' <span style="color:#ff7a2e">Tank pressure will drop below the pump limit mid-burn: the engine will cavitate and shut down.</span>');
    const st = q('.pst');
    if (S.lastBurst && S.t < 6) { st.className = 'badge pst bad'; st.textContent = S.lastBurst; }
    else if (Pb > 0.92 * P.P_burst) { st.className = 'badge pst bad'; st.textContent = 'NEAR BURST PRESSURE'; }
    else if (S.flowing) { st.className = 'badge pst mid'; st.textContent = 'FILLING · ' + (S.T > P.T_amb + 40 ? 'GAS HEATING' : 'NEAR WALL TEMP'); }
    else if (S.T > P.T_amb + 15) { st.className = 'badge pst'; st.textContent = 'VALVE SHUT · COOLING, PRESSURE FALLING'; }
    else { st.className = 'badge pst'; st.textContent = 'VALVE SHUT · STEADY'; }
    q('.barm').disabled = Pb < 1.5 * P.P_reg;

    const c = q('.pp'), x = c.getContext('2d'), W = c.width, H = c.height, r = devicePixelRatio;
    x.clearRect(0, 0, W, H);
    const L = 46 * r, R = 46 * r, T = 16 * r, B = 26 * r;
    const tmax = Math.max(30, S.t * 1.1);
    const pmax = P.P_supply / 1e5 * 1.05, Tmax = P.k_he * P.T_amb * 1.05, Tmin = 250;
    const X = (t) => L + (W - L - R) * t / tmax;
    const YP = (p) => H - B - (H - T - B) * p / pmax;
    const YT = (tk) => H - B - (H - T - B) * (tk - Tmin) / (Tmax - Tmin);
    x.font = `${10 * r}px JetBrains Mono, monospace`;
    x.strokeStyle = '#1b1b1b'; x.lineWidth = 1;
    for (let i = 0; i <= 6; i++) { const p = pmax * i / 6; x.beginPath(); x.moveTo(L, YP(p)); x.lineTo(W - R, YP(p)); x.stroke(); x.fillStyle = '#666'; x.fillText(fmt(p), 6 * r, YP(p) + 3 * r); }
    for (let i = 0; i <= 4; i++) { const tk = Tmin + (Tmax - Tmin) * i / 4; x.fillStyle = '#ff7a2e88'; x.fillText(fmt(tk), W - R + 6 * r, YT(tk) + 3 * r); }
    x.fillStyle = '#666'; x.fillText('bar', 6 * r, T - 4 * r); x.fillStyle = '#ff7a2e'; x.fillText('K', W - R + 6 * r, T - 4 * r);
    x.fillStyle = '#666'; x.fillText(`time ${fmt(tmax)} s`, W - R - 80 * r, H - 8 * r);
    const hl = (p, col, lab) => { x.strokeStyle = col; x.setLineDash([5 * r, 5 * r]); x.beginPath(); x.moveTo(L, YP(p)); x.lineTo(W - R, YP(p)); x.stroke(); x.setLineDash([]); x.fillStyle = col; x.fillText(lab, L + 6 * r, YP(p) - 4 * r); };
    hl(P.P_burst / 1e5, '#ff4d3a', 'BURST');
    hl(P.P_supply / 1e5, '#555', 'SUPPLY');
    const hs = S.hist;
    if (hs.length > 1) {
      x.lineWidth = 2 * r;
      x.strokeStyle = '#ff7a2e'; x.beginPath(); hs.forEach((h, i) => i ? x.lineTo(X(h[0]), YT(h[2])) : x.moveTo(X(h[0]), YT(h[2]))); x.stroke();
      x.strokeStyle = '#ffffff'; x.beginPath(); hs.forEach((h, i) => i ? x.lineTo(X(h[0]), YP(h[1] / 1e5)) : x.moveTo(X(h[0]), YP(h[1] / 1e5))); x.stroke();
    }
    x.fillStyle = '#fff'; x.fillText('— pressure', L + 6 * r, H - 8 * r);
    x.fillStyle = '#ff7a2e'; x.fillText('— temperature', L + 110 * r, H - 8 * r);
  }

  // ================================================================== 03 SPIN-UP
  paneSpin(pane) {
    const P = this.P;
    const ss = P.rpm_nom * P.x;
    pane.innerHTML = `
      <div class="col" style="width:300px; align-items:center">
        <canvas class="dial" width="300" height="300" style="width:280px;height:280px"></canvas>
        <div class="badge sst"></div>
      </div>
      <div class="col" style="flex:1">
        <canvas class="plot sp" height="210"></canvas>
        <div class="grid3">
          <div class="card"><div class="k">TURBINE Ẇ (SSSF)</div><div class="v">${P.W >= 1e6 ? fmt(P.W / 1e6, 2) + '<small>MW</small>' : fmt(P.W / 1e3, 1) + '<small>kW</small>'}</div></div>
          <div class="card"><div class="k">PUMP NEEDS Ẇ<sub>req</sub></div><div class="v">${P.W_req >= 1e6 ? fmt(P.W_req / 1e6, 2) + '<small>MW</small>' : fmt(P.W_req / 1e3, 1) + '<small>kW</small>'}</div></div>
          <div class="card"><div class="k">SETTLES AT</div><div class="v">${fmt(ss)}<small>rpm · ${fmt(P.x * 100)}%</small></div></div>
        </div>
        <div class="note">Rotor balance during start: <b>I ω dω/dt = η<sub>mech</sub> Ẇ<sub>turbine</sub>(t) − τ<sub>pump</sub> ω</b>.
          The gas generator lights with a ${P.tau_gg.toFixed(1)} s time constant and the pump torque is constant (fixed ΔP).
          The rotor settles where shaft power equals pump power, at ω/ω<sub>nom</sub> = Ẇ/Ẇ<sub>req</sub> = ${(P.x * 100).toFixed(0)} %.
          Stall below ${fmt(P.x_min * 100)} %, overspeed above ${fmt(P.x_max * 100)} %.</div>
        <div class="row"><button class="btn pri blight">LIGHT GAS GENERATOR</button><button class="btn bshut">SHUT DOWN</button>
          <div style="flex:1"></div><button class="btn pri bgo">GO FOR LAUNCH →</button></div>
      </div>`;
    const q = (s) => pane.querySelector(s);
    this.sq = q;
    const sp = q('.sp');
    sp.width = sp.clientWidth * devicePixelRatio; sp.height = 210 * devicePixelRatio;
    q('.blight').onclick = () => {
      const w0 = P.rpm_start * P.rpm_nom * 2 * Math.PI / 60;
      this.spin = { t: 0, w: w0, hist: [[0, P.rpm_start * P.rpm_nom]], status: 'run', msg: 'SPINNING UP' };
      this.done[2] = false; this.drawTabs();
    };
    q('.bshut').onclick = () => { if (this.spin) { this.spin.status = 'off'; this.spin.msg = 'SHUT DOWN'; } this.done[2] = false; this.drawTabs(); };
    q('.bgo').onclick = () => this.show(3);
    if (!this.spin) this.spin = { t: 0, w: 0, hist: [], status: 'idle', msg: 'READY · LIGHT THE GAS GENERATOR' };
    this.drawSpin();
  }

  tickSpin(dt) {
    const S = this.spin, P = this.P;
    if (!S || S.status === 'idle') return;
    const wn = P.rpm_nom * 2 * Math.PI / 60, tau = P.eta_mech * P.W_req / wn;
    const powered = S.status === 'run' || S.status === 'ok';
    const f = (t, w) => {
      const W = powered ? P.W * (1 - Math.exp(-t / P.tau_gg)) : 0;
      return (P.eta_mech * W / Math.max(w, 1) - tau) / P.I_rotor;
    };
    let left = dt;
    while (left > 1e-9 && S.status !== 'burst') {
      const h = Math.min(0.005, left); left -= h;
      const k1 = f(S.t, S.w), k2 = f(S.t + h / 2, S.w + h / 2 * k1), k3 = f(S.t + h / 2, S.w + h / 2 * k2), k4 = f(S.t + h, S.w + h * k3);
      S.w = Math.max(S.w + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4), 0);
      S.t += h;
    }
    const rpm = S.w * 60 / (2 * Math.PI);
    if (!S.hist.length || S.t - S.hist[S.hist.length - 1][0] > 0.03) S.hist.push([S.t, rpm]);
    if (S.status === 'run' || S.status === 'ok') {
      const fr = rpm / P.rpm_nom;
      if (!P.turbine_ok && S.t > 1.2) { S.status = 'burst'; S.msg = 'TURBINE FAILURE · ' + P.turbine_msg; }
      else if (P.W <= 0) { S.status = 'stall'; S.msg = 'NO TURBINE POWER · START THE TURBINE FIRST'; }
      else if (fr > P.x_max) { S.status = 'burst'; S.msg = `OVERSPEED · ROTOR PAST ${fmt(P.x_max * 100)} % — PUMP DISK BURST`; }
      else if (P.x < P.x_min && S.t > 2 && Math.abs(fr - P.x) < 0.02) { S.status = 'stall'; S.msg = `STALL · ROTOR STUCK AT ${fmt(fr * 100)} % — NOT ENOUGH SHAFT POWER`; }
      else if (S.status === 'run' && P.x >= P.x_min && S.t > 2 && Math.abs(fr - P.x) < 0.02) { S.status = 'ok'; S.msg = `AT SPEED · ${fmt(rpm)} RPM · PUMP DELIVERS ${fmt(P.x * 100)} %`; this.complete(2); }
    }
    this.drawSpin();
  }

  drawSpin() {
    const q = this.sq, S = this.spin, P = this.P;
    if (!q || !q('.dial') || !S) return;
    const rpm = S.w * 60 / (2 * Math.PI);
    const st = q('.sst');
    st.textContent = S.msg;
    st.className = 'badge sst ' + ({ ok: 'ok', burst: 'bad', stall: 'bad', run: 'mid' }[S.status] || '');
    q('.bgo').disabled = !(S.status === 'ok');
    q('.blight').disabled = S.status === 'run';
    // dial
    const c = q('.dial'), x = c.getContext('2d'), cx = 150, cy = 150, R = 120;
    x.clearRect(0, 0, 300, 300);
    const full = P.rpm_nom * 1.3;
    const ang = (v) => (-225 + 270 * clamp(v / full, 0, 1)) * DEG;
    const arc = (a, b, col, w) => { x.strokeStyle = col; x.lineWidth = w; x.beginPath(); x.arc(cx, cy, R, ang(a), ang(b)); x.stroke(); };
    arc(0, full, '#1d1d1d', 14);
    arc(0, P.x_min * P.rpm_nom, '#3a1f15', 14);
    arc(P.x_max * P.rpm_nom, full, '#5a1a14', 14);
    arc(0, rpm, S.status === 'burst' ? '#ff4d3a' : '#ff7a2e', 14);
    x.font = '10px JetBrains Mono, monospace'; x.fillStyle = '#777'; x.textAlign = 'center';
    for (let i = 0; i <= 13; i++) {
      const v = full * i / 13, a = ang(v);
      x.strokeStyle = '#555'; x.lineWidth = 1.5; x.beginPath();
      x.moveTo(cx + Math.cos(a) * (R - 14), cy + Math.sin(a) * (R - 14)); x.lineTo(cx + Math.cos(a) * (R - 22), cy + Math.sin(a) * (R - 22)); x.stroke();
      if (i % 2 === 0) x.fillText(fmt(v / 1000), cx + Math.cos(a) * (R - 36), cy + Math.sin(a) * (R - 36) + 3);
    }
    const tgt = ang(P.x * P.rpm_nom);
    x.strokeStyle = '#7fb2d8'; x.lineWidth = 3; x.beginPath();
    x.moveTo(cx + Math.cos(tgt) * (R - 8), cy + Math.sin(tgt) * (R - 8)); x.lineTo(cx + Math.cos(tgt) * (R + 10), cy + Math.sin(tgt) * (R + 10)); x.stroke();
    const a = ang(rpm);
    x.strokeStyle = '#fff'; x.lineWidth = 3; x.beginPath(); x.moveTo(cx, cy); x.lineTo(cx + Math.cos(a) * (R - 26), cy + Math.sin(a) * (R - 26)); x.stroke();
    x.fillStyle = '#fff'; x.beginPath(); x.arc(cx, cy, 6, 0, 7); x.fill();
    x.font = '600 26px JetBrains Mono, monospace'; x.fillText(fmt(rpm), cx, cy + 52);
    x.font = '10px JetBrains Mono, monospace'; x.fillStyle = '#888'; x.fillText('RPM × 1000 · BLUE = SETTLE POINT', cx, cy + 70);
    // trace
    const c2 = q('.sp'), y = c2.getContext('2d'), W = c2.width, H = c2.height, r = devicePixelRatio;
    y.clearRect(0, 0, W, H);
    const L = 50 * r, Rr = 12 * r, T = 12 * r, B = 22 * r, tmax = Math.max(8, S.t);
    const X = (t) => L + (W - L - Rr) * t / tmax, Y = (v) => H - B - (H - T - B) * v / full;
    y.font = `${10 * r}px JetBrains Mono, monospace`;
    const hl = (v, col, lab) => { y.strokeStyle = col; y.setLineDash([5 * r, 5 * r]); y.lineWidth = 1; y.beginPath(); y.moveTo(L, Y(v)); y.lineTo(W - Rr, Y(v)); y.stroke(); y.setLineDash([]); y.fillStyle = col; y.fillText(lab, 4 * r, Y(v) + 3 * r); };
    hl(P.x_max * P.rpm_nom, '#ff4d3a', 'OVER');
    hl(P.x * P.rpm_nom, '#7fb2d8', 'SETTLE');
    hl(P.x_min * P.rpm_nom, '#ff7a2e', 'STALL');
    y.fillStyle = '#666'; y.fillText(`time ${fmt(tmax, 1)} s`, W - 110 * r, H - 6 * r);
    if (S.hist.length > 1) {
      y.strokeStyle = '#fff'; y.lineWidth = 2 * r; y.beginPath();
      S.hist.forEach((h, i) => i ? y.lineTo(X(h[0]), Y(h[1])) : y.moveTo(X(h[0]), Y(h[1]))); y.stroke();
    }
  }

  // ================================================================== 04 FLIGHT
  paneFlight(pane) {
    const P = this.P;
    pane.innerHTML = `<div class="loading">LOADING 3D VIEW…</div>`;
    this.newFlight();
    getThree().then((THREE) => {
      if (this.stage !== 3 || this.pane !== pane) return;
      pane.innerHTML = `
        <canvas class="gl"></canvas>
        <div class="keys">W/S THROTTLE · A/D PITCH · Z/X FULL/CUT · SPACE IGNITE<br>P PROGRADE · M MAP · , . WARP · DRAG LOOK · WHEEL ZOOM</div>
        <div class="hud hud-tl"></div>
        <div class="hud hud-tr"><div class="goal"></div><div class="log"></div></div>
        <div class="hud hud-bl"></div>
        <div class="hud hud-bc"><div class="thr"><i></i><div class="cap"></div></div><canvas class="ball" width="260" height="260"></canvas></div>
        <div class="ctl">
          <button class="btn" data-h="a">◀ PITCH</button><button class="btn" data-h="d">PITCH ▶</button>
          <button class="btn" data-h="s">THR −</button><button class="btn" data-h="w">THR +</button>
          <button class="btn bhold">PROGRADE</button><button class="btn bmap">MAP</button>
          <button class="btn bwarp">WARP 1×</button><button class="btn bwarp2">WARP ▲</button>
          <button class="btn breset">RESET</button><button class="btn bend">END FLIGHT</button>
          <button class="btn pri bign" style="grid-column:span 2">IGNITE</button>
        </div>
        <div class="center-msg"><div class="big"></div><div class="sub"></div></div>`;
      try {
        this.view = new View(THREE, pane, this);
      } catch (err) {
        console.error(err);
        pane.querySelector('.keys').textContent = '3D VIEW UNAVAILABLE IN THIS BROWSER · FLIGHT STILL RUNS';
      }
      const q = (s) => pane.querySelector(s);
      this.fq = q;
      pane.querySelectorAll('[data-h]').forEach(b => {
        const k = b.dataset.h;
        b.onpointerdown = (e) => { e.preventDefault(); this.keys[k] = true; b.setPointerCapture(e.pointerId); };
        b.onpointerup = b.onpointercancel = () => { this.keys[k] = false; };
      });
      q('.bign').onclick = () => this.ignite();
      q('.bhold').onclick = () => this.toggleHold();
      q('.bmap').onclick = () => this.toggleMap();
      q('.bwarp').onclick = () => this.setWarp(-99);
      q('.bwarp2').onclick = () => this.setWarp(+1);
      q('.breset').onclick = () => { this.newFlight(); if (this.view) this.view.reset(); };
      q('.bend').onclick = () => this.endFlight('user');
      this.root.focus({ preventScroll: true });
    }).catch((err) => {
      console.error(err);
      pane.innerHTML = `<div class="loading">COULD NOT LOAD THE 3D ENGINE (three.js) · CHECK THE CONNECTION AND RE-OPEN THIS TAB</div>`;
    });
  }

  newFlight() {
    const P = this.P;
    const of = this.of();
    const armed = this.pres.armed || { usable: 0 };
    const airborne = P.h0 > 0;
    this.flight = {
      x: 0, y: RE + P.h0, vx: 0, vy: P.v0, mf: this.load.mf, mo: this.load.mo, of,
      thr: 1, pitch: 0, t: 0, landed: !airborne, burning: false, active: false, started: false, countdown: -1,
      liftoffTW: 0, heAvail: armed.usable, Ptank: P.P_reg, status: airborne ? 'coast' : 'pad', warp: 1,
      hold: false, map: false, log: [], maxAlt: P.h0, maxQ: 0, burnoutV: 0, oxTimer: 0, dead: false, result: null,
      apo: 0, peri: 0, q: 0, aoa: 0, ignitions: 0, everBurned: false, coastLock: 0, msg: null,
    };
    this.addLog(airborne ? `Stage separated at ${fmt(P.h0 / 1e3)} km, ${fmt(P.v0)} m/s · press IGNITE` : 'On the pad · press IGNITE to start the countdown');
    if (armed.usable < this.heNeed() * P.P_npsh / P.P_reg) this.addLog('Pressurant is short: expect pump cavitation late in the burn', 'bad');
  }

  addLog(text, cls = '') {
    const F = this.flight;
    if (!F) return;
    F.log.unshift({ text, cls, t: F.t });
    F.log = F.log.slice(0, 5);
  }

  setWarp(d) {
    const F = this.flight; if (!F) return;
    const lv = [1, 2, 4, 10, 25, 50];
    let i = lv.indexOf(F.warp);
    i = d === -99 ? 0 : clamp(i + d, 0, lv.length - 1);
    F.warp = lv[i];
  }
  maxWarp() {
    const F = this.flight, h = Math.hypot(F.x, F.y) - RE;
    if (F.burning && h < 70e3) return 4;
    if (F.burning) return 10;
    return h < 30e3 ? 4 : 50;
  }
  toggleHold() { if (this.flight) { this.flight.hold = !this.flight.hold; this.addLog(this.flight.hold ? 'Prograde hold ON' : 'Prograde hold OFF'); } }
  toggleMap() { if (this.flight) this.flight.map = !this.flight.map; }

  ignite() {
    const F = this.flight, P = this.P;
    if (!F || F.dead || F.result) return;
    if (F.burning) { F.burning = false; this.addLog('Engine shut down'); F.burnoutV = Math.hypot(F.vx, F.vy); return; }
    if (F.mf <= 0 || F.mo <= 0) { this.addLog('No propellant left', 'bad'); return; }
    if (F.cavitated) { this.addLog('Tanks below pump inlet pressure: no restart', 'bad'); return; }
    if (F.landed && !F.started && F.countdown < 0) { F.countdown = 3; F.active = true; this.addLog('Countdown started'); this.drawTabs(); return; }
    this.lightEngine();
  }

  lightEngine() {
    const F = this.flight, P = this.P;
    F.active = true; F.started = true;
    const st = this.mixStatus(F.of);
    if (st === 'fuel_rich') {
      this.addLog(`NO IGNITION · O/F ${F.of.toFixed(2)} is below ${P.of_min} — too little oxidizer to sustain the flame`, 'bad');
      this.endFlight('no_ignition');
      return;
    }
    F.burning = true; F.ignitions++; F.everBurned = true;
    this.addLog(F.ignitions === 1 ? 'IGNITION' : 'Engine relit', 'good');
    if (st === 'ox_rich') F.oxTimer = 1.8;
  }

  explode(reason, outcome) {
    const F = this.flight;
    F.dead = true; F.burning = false;
    this.addLog(reason, 'bad');
    if (this.view) this.view.boom();
    this.endFlight(outcome);
  }

  accel(x, y, vx, vy, thrust, m, pitch) {
    const P = this.P, r = Math.hypot(x, y), ux = x / r, uy = y / r, ex = uy, ey = -ux;
    let ax = -MU * x / (r * r * r), ay = -MU * y / (r * r * r);
    if (thrust > 0) {
      const dx = ux * Math.cos(pitch) + ex * Math.sin(pitch), dy = uy * Math.cos(pitch) + ey * Math.sin(pitch);
      ax += thrust / m * dx; ay += thrust / m * dy;
    }
    const h = r - RE, v = Math.hypot(vx, vy);
    if (h < 150e3 && v > 0 && P.Cd > 0) {
      const D = 0.5 * 1.225 * Math.exp(-Math.max(h, 0) / 8500) * v * v * P.Cd * P.A_ref;
      ax -= D / m * vx / v; ay -= D / m * vy / v;
    }
    return [ax, ay];
  }

  step(h) {
    const F = this.flight, P = this.P;
    const r = Math.hypot(F.x, F.y), alt = r - RE, pf = Math.exp(-Math.max(alt, 0) / 8500);
    const ux = F.x / r, uy = F.y / r, ex = uy, ey = -ux;
    const v = Math.hypot(F.vx, F.vy);
    if (F.hold && v > 30) F.pitch = Math.atan2(F.vx * ex + F.vy * ey, F.vx * ux + F.vy * uy);
    // engine
    let thrust = 0, mdot = 0;
    if (F.burning) {
      const md = F.thr * P.x * P.n_eng * P.mdot_nom;
      thrust = md * this.isp(F.of, pf) * G0;
      mdot = md + (F.thr > 0 ? P.n_eng * P.mdot_gg : 0);
    }
    const m = P.m_dry + F.mf + F.mo;
    F.thrust = thrust; F.mass = m;
    if (F.landed) {
      const wgt = m * MU / (r * r);
      if (thrust * Math.cos(F.pitch) > wgt) {
        F.landed = false; F.liftoffTW = thrust / wgt; F.liftT = F.t;
        this.addLog(`LIFT-OFF · T/W ${F.liftoffTW.toFixed(2)}${F.t > 2 ? ` after ${fmt(F.t)} s on the pad` : ''}`, 'good');
      } else if (F.burning && !F.padWarned && F.t > 0.5) {
        F.padWarned = true;
        this.addLog(`T/W ${(thrust / wgt).toFixed(2)} < 1 · held on the pad until enough propellant burns off`, 'bad');
      }
    }
    if (!F.landed) {
      const s0 = [F.x, F.y, F.vx, F.vy];
      const d = (s) => { const a = this.accel(s[0], s[1], s[2], s[3], thrust, m, F.pitch); return [s[2], s[3], a[0], a[1]]; };
      const add = (s, k, c) => s.map((v_, i) => v_ + c * k[i]);
      const k1 = d(s0), k2 = d(add(s0, k1, h / 2)), k3 = d(add(s0, k2, h / 2)), k4 = d(add(s0, k3, h));
      [F.x, F.y, F.vx, F.vy] = s0.map((v_, i) => v_ + h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]));
    }
    // propellant + pressurant
    if (mdot > 0) {
      F.mf -= mdot / (1 + F.of) * h; F.mo -= mdot * F.of / (1 + F.of) * h;
      if (F.mf <= 0 || F.mo <= 0) {
        F.mf = Math.max(F.mf, 0); F.mo = Math.max(F.mo, 0); F.burning = false;
        F.burnoutV = Math.hypot(F.vx, F.vy);
        this.addLog(`BURNOUT · ${fmt(F.burnoutV)} m/s at ${fmt((Math.hypot(F.x, F.y) - RE) / 1e3, 1)} km`, 'good');
        F.depleted = true;
      }
    }
    const Vull = P.V_tanks - F.mf / P.rho_f - F.mo / P.rho_o;
    const need = P.P_reg * Vull / (P.R_he * P.T_amb);
    F.Ptank = need <= F.heAvail ? P.P_reg : F.heAvail * P.R_he * P.T_amb / Vull;
    if (F.burning && F.Ptank < P.P_npsh) {
      F.burning = false; F.cavitated = true; F.burnoutV = Math.hypot(F.vx, F.vy);
      this.addLog(`PUMP CAVITATION · tank pressure ${(F.Ptank / 1e5).toFixed(2)} bar < ${(P.P_npsh / 1e5).toFixed(1)} bar · engine lost`, 'bad');
    }
    if (F.burning && F.oxTimer > 0) {
      F.oxTimer -= h;
      if (F.oxTimer <= 0) { this.explode(`OXIDIZER-RICH BURN-THROUGH · O/F ${F.of.toFixed(2)} > ${P.of_max}: hot oxygen ate the chamber wall`, 'explosion'); return; }
    }
    F.t += h;
    // aero loads
    const r2 = Math.hypot(F.x, F.y), alt2 = r2 - RE, v2 = Math.hypot(F.vx, F.vy);
    F.q = 0.5 * 1.225 * Math.exp(-Math.max(alt2, 0) / 8500) * v2 * v2;
    F.maxQ = Math.max(F.maxQ, F.q);
    const u2x = F.x / r2, u2y = F.y / r2, e2x = u2y, e2y = -u2x;
    const dx = u2x * Math.cos(F.pitch) + e2x * Math.sin(F.pitch), dy = u2y * Math.cos(F.pitch) + e2y * Math.sin(F.pitch);
    F.aoa = v2 > 30 ? Math.acos(clamp((dx * F.vx + dy * F.vy) / v2, -1, 1)) : 0;
    if (!F.landed && F.q > 8e3 && F.q / 1e3 * F.aoa / DEG > 300 && P.Cd > 0) {
      this.explode(`AERODYNAMIC BREAKUP · ${fmt(F.aoa / DEG)}° off the airflow at q = ${fmt(F.q / 1e3)} kPa`, 'breakup'); return;
    }
    F.maxAlt = Math.max(F.maxAlt, alt2);
    if (!F.landed && alt2 < 0) {
      if (v2 > 12) { this.explode(`IMPACT at ${fmt(v2)} m/s`, 'crash'); return; }
      F.landed = true; F.vx = F.vy = 0; this.addLog('Touchdown');
    }
  }

  orbit() {
    const F = this.flight, r = Math.hypot(F.x, F.y), v2 = F.vx * F.vx + F.vy * F.vy;
    const eps = v2 / 2 - MU / r, hh = F.x * F.vy - F.y * F.vx;
    const e = Math.sqrt(Math.max(0, 1 + 2 * eps * hh * hh / (MU * MU)));
    if (eps >= 0) return { escape: true, e, apo: Infinity, peri: hh * hh / (MU * (1 + e)) - RE };
    const a = -MU / (2 * eps);
    return { escape: false, e, a, apo: a * (1 + e) - RE, peri: a * (1 - e) - RE, hh };
  }

  tickFlight(dt) {
    const F = this.flight, P = this.P;
    if (!F) return;
    if (F.countdown > 0) {
      F.countdown -= dt;
      if (F.countdown <= 0) { F.countdown = 0; this.lightEngine(); }
    }
    if (F.result && !F.dead) {
      // keep showing the coast after the result is locked
    }
    F.warp = Math.min(F.warp, this.maxWarp());
    // pilot inputs act in real time, whatever the warp
    if (!F.dead && !F.result) {
      const steer = (this.keys.a || this.keys.arrowleft ? -1 : 0) + (this.keys.d || this.keys.arrowright ? 1 : 0);
      if (steer && !F.landed) { F.hold = false; F.pitch = clamp(F.pitch + steer * 12 * DEG * dt, -Math.PI, Math.PI); }
      if (this.keys.w || this.keys.shift || this.keys.arrowup) F.thr = clamp(F.thr + 0.7 * dt, 0, 1);
      if (this.keys.s || this.keys.control || this.keys.arrowdown) F.thr = clamp(F.thr - 0.7 * dt, 0, 1);
    }
    const running = F.started || F.countdown > 0 || (P.h0 > 0 && F.started);
    if (F.started && !F.dead) {
      let left = dt * F.warp;
      while (left > 1e-9 && !F.dead) { const h = Math.min(0.05, left); left -= h; this.step(h); }
    }
    const o = this.orbit();
    F.apo = o.apo; F.peri = o.peri; F.escape = o.escape;
    const alt = Math.hypot(F.x, F.y) - RE;
    // automatic end conditions
    if (F.started && !F.dead && !F.result && !F.burning) {
      const vr = (F.x * F.vx + F.y * F.vy) / Math.hypot(F.x, F.y);
      if (F.depleted || F.cavitated) {
        if (o.peri > 100e3 || o.escape) this.endFlight('orbit');
        else if (alt > 100e3 || vr < 0) this.endFlight('flight');
        else if (F.landed && F.everBurned) this.endFlight('no_liftoff');
      }
    }
    if (F.started && F.landed && !F.burning && F.depleted && !F.result) this.endFlight('no_liftoff');
    void running;
    if (this.view) this.view.render(dt);
    this.drawHud();
  }

  endFlight(why) {
    const F = this.flight, P = this.P;
    if (!F || F.result) return;
    const o = this.orbit();
    const alt = Math.hypot(F.x, F.y) - RE;
    let apogee = F.maxAlt;
    if (!F.dead && !o.escape && alt > 60e3 && !F.landed) apogee = Math.max(apogee, o.apo);
    if (F.burning) F.burnoutV = Math.hypot(F.vx, F.vy);
    let outcome = why;
    if (why === 'user') outcome = F.everBurned ? (F.liftoffTW > 0 || P.h0 > 0 ? (o.peri > 100e3 ? 'orbit' : 'flight') : 'no_liftoff') : 'scrub';
    if (outcome === 'flight' && F.liftoffTW === 0 && P.h0 === 0) outcome = 'no_liftoff';
    const res = {
      outcome, apogee_km: apogee / 1e3, burnout_v: F.burnoutV / 1e3, max_q_kpa: F.maxQ / 1e3,
      liftoff_tw: F.liftoffTW, of: F.of, time: F.t, orbit: o.peri > 100e3 || !!o.escape,
      periapsis_km: isFinite(o.peri) ? o.peri / 1e3 : 0, cavitated: !!F.cavitated, n: (this._runs = (this._runs || 0) + 1),
      msg: F.log.length ? F.log[0].text : '', sig: this.sig,
    };
    F.result = res;
    F.burning = false;
    const good = outcome === 'flight' || outcome === 'orbit';
    const ach = this.goal.type === 'apogee' ? res.apogee_km : res.burnout_v;
    const met = good && ach >= this.goal.value;
    F.msg = {
      big: outcome === 'orbit' ? 'ORBIT' : good ? (met ? 'GOAL MET' : 'FLIGHT OVER') :
        { explosion: 'VEHICLE LOST', breakup: 'VEHICLE LOST', crash: 'VEHICLE LOST', no_ignition: 'NO IGNITION', no_liftoff: 'STUCK ON PAD', scrub: 'SCRUBBED' }[outcome] || 'FLIGHT OVER',
      sub: this.goal.type === 'apogee' ? `APOGEE ${fmt(res.apogee_km)} km · GOAL ${fmt(this.goal.value)} km` : `BURNOUT ${res.burnout_v.toFixed(2)} km/s · GOAL ${this.goal.value.toFixed(2)} km/s`,
      bad: !good,
    };
    this.addLog(`Result sent · ${F.msg.big}`, good ? 'good' : 'bad');
    try { this.setState('result', res); } catch (err) { console.error(err); }
    this.drawTabs();
  }

  drawHud() {
    const q = this.fq, F = this.flight, P = this.P;
    if (!q || !q('.hud-tl')) return;
    const r = Math.hypot(F.x, F.y), alt = r - RE, v = Math.hypot(F.vx, F.vy);
    const vr = (F.x * F.vx + F.y * F.vy) / r;
    const km = (m) => !isFinite(m) ? '∞' : Math.abs(m) >= 1e6 ? fmt(m / 1e3) + ' km' : Math.abs(m) >= 1e4 ? fmt(m / 1e3, 1) + ' km' : fmt(m) + ' m';
    const row = (k, val, col) => `<div class="k">${k}</div><div class="v" style="${col ? 'color:' + col : ''}">${val}</div>`;
    const tminus = F.countdown > 0 ? `T−${Math.ceil(F.countdown)}` : `T+${fmt(F.t, 0)} s`;
    q('.hud-tl').innerHTML =
      row('MET', tminus) + row('ALTITUDE', km(alt)) + row('VERT SPEED', fmt(vr) + ' m/s') + row('SPEED', fmt(v) + ' m/s') +
      row('APOAPSIS', F.apo < 0 ? '—' : km(F.apo)) + row('PERIAPSIS', F.escape ? 'ESCAPE' : F.peri < 0 ? 'SUBORBITAL' : km(F.peri), F.peri > 100e3 ? '#7fb2d8' : '') +
      row('DYN. PRESS.', fmt(F.q / 1e3, 1) + ' kPa') +
      row('ANGLE OF ATTACK', fmt(F.aoa / DEG, 1) + '°', F.q > 8e3 && F.q / 1e3 * F.aoa / DEG > 150 ? (F.q / 1e3 * F.aoa / DEG > 240 ? '#ff4d3a' : '#ff7a2e') : '') +
      row('AERO LOAD', F.q > 8e3 ? fmt(Math.min(F.q / 1e3 * F.aoa / DEG / 3, 999)) + ' %' : '—', F.q / 1e3 * F.aoa / DEG > 150 ? '#ff7a2e' : '') +
      row('PITCH', fmt(F.pitch / DEG, 1) + '°' + (F.hold ? ' HOLD' : '')) +
      row('T / W', F.mass ? (F.thrust / (F.mass * MU / (r * r))).toFixed(2) : '—') +
      row('WARP', F.warp + '×');
    const g = this.goal;
    const ach = g.type === 'apogee' ? (alt > 60e3 && !F.burning && !F.escape ? Math.max(F.maxAlt, F.apo) : F.maxAlt) / 1e3 : (F.burning ? v : F.burnoutV) / 1e3;
    q('.goal').innerHTML = `<div class="k">LAUNCH GOAL</div><div style="font-size:13px;margin-top:3px">${g.type === 'apogee' ? `APOGEE ≥ ${fmt(g.value)} km` : `BURNOUT ≥ ${g.value.toFixed(2)} km/s`}</div>
      <div class="bar" style="margin-top:6px"><i style="width:${clamp(ach / g.value * 100, 0, 100)}%;background:${ach >= g.value ? '#7fb2d8' : '#ff7a2e'}"></i></div>`;
    q('.log').innerHTML = F.log.map(l => `<div class="${l.cls}">${l.text}</div>`).join('');
    const fpct = F.mf / Math.max(this.load.mf, 1e-9), opct = F.mo / Math.max(this.load.mo, 1e-9);
    const pt = F.Ptank / P.P_reg;
    q('.hud-bl').innerHTML = `
      <div class="row" style="justify-content:space-between"><span class="k">${P.fuel}</span><span class="k">${kg(F.mf)}</span></div><div class="bar"><i style="width:${fpct * 100}%;background:#ff9a50"></i></div>
      <div class="row" style="justify-content:space-between"><span class="k">${P.ox}</span><span class="k">${kg(F.mo)}</span></div><div class="bar"><i style="width:${opct * 100}%;background:#9fc6ea"></i></div>
      <div class="row" style="justify-content:space-between"><span class="k">TANK PRESSURE</span><span class="k" style="color:${F.Ptank < P.P_npsh * 1.08 ? '#ff4d3a' : '#bbb'}">${(F.Ptank / 1e5).toFixed(2)} bar</span></div>
      <div class="bar"><i style="width:${clamp(pt, 0, 1) * 100}%;background:#ddd"></i><i style="left:${P.P_npsh / P.P_reg * 100}%;width:2px;background:#ff4d3a"></i></div>
      <div class="row" style="justify-content:space-between"><span class="k">O/F ${F.of.toFixed(2)} · ISP</span><span class="k">${fmt(this.isp(F.of, Math.exp(-Math.max(alt, 0) / 8500)))} s</span></div>
      <div class="row" style="justify-content:space-between"><span class="k">ENGINE</span><span class="k" style="color:${F.burning ? '#ff7a2e' : '#888'}">${F.burning ? 'BURNING · ' + fmt(F.thrust / 1e3) + ' kN' : F.cavitated ? 'CAVITATED' : F.depleted ? 'EMPTY' : 'OFF'}</span></div>`;
    q('.thr i').style.height = (F.thr * 100) + '%';
    q('.thr .cap').style.bottom = '100%';
    const bi = q('.bign');
    bi.textContent = F.result ? 'FLIGHT OVER' : F.burning ? 'CUT ENGINE' : (F.landed && !F.started ? (F.countdown > 0 ? 'COUNTDOWN…' : 'IGNITE') : 'RELIGHT');
    bi.disabled = !!F.result || F.countdown > 0;
    q('.bhold').classList.toggle('on', F.hold);
    q('.bmap').classList.toggle('on', F.map);
    q('.bwarp').textContent = 'WARP ' + F.warp + '×';
    const cm = q('.center-msg');
    if (F.countdown > 0) { cm.className = 'center-msg'; cm.querySelector('.big').textContent = Math.ceil(F.countdown); cm.querySelector('.sub').textContent = 'TURBOPUMP AT SPEED · PRESSURANT ARMED'; }
    else if (F.msg) { cm.className = 'center-msg' + (F.msg.bad ? ' bad' : ''); cm.querySelector('.big').textContent = F.msg.big; cm.querySelector('.sub').textContent = F.msg.sub; }
    else { cm.querySelector('.big').textContent = ''; cm.querySelector('.sub').textContent = ''; }
    this.drawBall(q('.ball'), F);
  }

  drawBall(c, F) {
    const x = c.getContext('2d'), W = 260, cx = 130, cy = 130, R = 118;
    x.clearRect(0, 0, W, W);
    x.save(); x.beginPath(); x.arc(cx, cy, R, 0, 7); x.clip();
    const rot = -F.pitch;
    x.translate(cx, cy); x.rotate(rot);
    x.fillStyle = '#2b5f8f'; x.fillRect(-200, -200, 400, 200);
    x.fillStyle = '#7a5530'; x.fillRect(-200, 0, 400, 200);
    x.strokeStyle = '#fff'; x.lineWidth = 2; x.beginPath(); x.moveTo(-200, 0); x.lineTo(200, 0); x.stroke();
    x.restore();
    // vertical reference axis of the ball = local up
    x.save(); x.translate(cx, cy);
    const r = Math.hypot(F.x, F.y), ux = F.x / r, uy = F.y / r, ex = uy, ey = -ux, v = Math.hypot(F.vx, F.vy);
    if (v > 20) {
      const pg = Math.atan2(F.vx * ex + F.vy * ey, F.vx * ux + F.vy * uy) - F.pitch;
      const px = Math.sin(pg) * 70, py = -Math.cos(pg) * 70;
      x.strokeStyle = '#e6ff5a'; x.lineWidth = 2.5; x.beginPath(); x.arc(px, py, 9, 0, 7); x.stroke();
      x.beginPath(); x.moveTo(px - 16, py); x.lineTo(px - 9, py); x.moveTo(px + 9, py); x.lineTo(px + 16, py); x.moveTo(px, py - 9); x.lineTo(px, py - 16); x.stroke();
    }
    x.strokeStyle = '#ff7a2e'; x.lineWidth = 4; x.beginPath(); x.moveTo(-34, 6); x.lineTo(-10, 6); x.lineTo(0, -6); x.lineTo(10, 6); x.lineTo(34, 6); x.stroke();
    x.restore();
    x.strokeStyle = 'rgba(255,255,255,.5)'; x.lineWidth = 2; x.beginPath(); x.arc(cx, cy, R, 0, 7); x.stroke();
  }
}

// =====================================================================================
class View {
  constructor(THREE, pane, game) {
    this.T = THREE; this.game = game; this.pane = pane;
    const P = game.P;
    const canvas = pane.querySelector('canvas.gl');
    this.canvas = canvas;
    const R = new THREE.WebGLRenderer({ canvas, antialias: true, logarithmicDepthBuffer: true, powerPreference: 'high-performance' });
    R.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer = R;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(55, 1, 0.3, 1e11);
    this.resize();
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(pane);

    // vehicle size from reference area
    const d = Math.sqrt(4 * P.A_ref / Math.PI);
    this.D = d; this.L = { sounding: 11 * d * 1.0, booster: 13 * d, upper: 5.5 * d }[P.scenario] || 12 * d;
    const L = this.L;

    // lights
    this.scene.add(new THREE.HemisphereLight(0xbfd8ff, 0x3a3020, 0.9));
    const sun = new THREE.DirectionalLight(0xffffff, 2.6);
    sun.position.set(0.6, 0.8, 0.5);
    this.scene.add(sun);
    this.sunDir = sun.position.clone().normalize();

    // planet
    const pg = new THREE.Group();
    this.planet = pg;
    this.scene.add(pg);
    const tex = new THREE.CanvasTexture(this.planetTexture());
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    const sph = new THREE.Mesh(new THREE.SphereGeometry(RE - 900, 256, 128), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.95, metalness: 0 }));
    sph.rotation.x = Math.PI / 2;
    pg.add(sph);
    // atmosphere rim
    const atmo = new THREE.Mesh(new THREE.SphereGeometry(RE + 100e3, 128, 64), new THREE.ShaderMaterial({
      transparent: true, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `#include <common>
        #include <logdepthbuf_pars_vertex>
        varying vec3 vN; varying vec3 vV;
        void main(){ vec4 mv = modelViewMatrix*vec4(position,1.0); vN = normalize(normalMatrix*normal); vV = normalize(-mv.xyz);
          gl_Position = projectionMatrix*mv;
          #include <logdepthbuf_vertex>
        }`,
      fragmentShader: `#include <common>
        #include <logdepthbuf_pars_fragment>
        varying vec3 vN; varying vec3 vV;
        void main(){
          #include <logdepthbuf_fragment>
          float f = pow(1.0 - abs(dot(vN, vV)), 2.2);
          gl_FragColor = vec4(0.35,0.62,1.0, 1.0) * f * 1.1; }`,
    }));
    pg.add(atmo);
    // launch-site ground patch and pad
    const site = new THREE.Group();
    site.position.set(0, RE, 0);
    pg.add(site);
    this.site = site;
    if (P.h0 === 0) {
      const gtex = new THREE.CanvasTexture(this.groundTexture());
      gtex.colorSpace = THREE.SRGBColorSpace;
      const ground = new THREE.Mesh(new THREE.CircleGeometry(30e3, 128), new THREE.MeshStandardMaterial({ map: gtex, transparent: true, roughness: 1 }));
      ground.rotation.x = -Math.PI / 2;
      ground.position.y = -0.05;
      site.add(ground);
      const conc = new THREE.MeshStandardMaterial({ color: 0x8d8d8d, roughness: 0.9 });
      const pad = new THREE.Mesh(new THREE.CylinderGeometry(L * 1.4, L * 1.6, L * 0.06, 48), conc);
      pad.position.y = -L * 0.03; site.add(pad);
      const steel = new THREE.MeshStandardMaterial({ color: 0xb33a1c, roughness: 0.6, metalness: 0.3 });
      const th = L * 1.15, tw = Math.max(d * 0.9, L * 0.07);
      const tower = new THREE.Group();
      for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(tw * 0.1, th, tw * 0.1), steel);
        leg.position.set(sx * tw / 2, th / 2, sz * tw / 2); tower.add(leg);
      }
      for (let i = 0; i < 12; i++) {
        const b = new THREE.Mesh(new THREE.BoxGeometry(tw, tw * 0.06, tw * 0.06), steel);
        b.position.set(0, th * (i + 0.5) / 12, tw / 2); b.rotation.z = (i % 2 ? 1 : -1) * 0.6; tower.add(b);
        const b2 = b.clone(); b2.position.z = -tw / 2; tower.add(b2);
      }
      tower.position.set(-(d / 2 + tw * 1.2), 0, 0);
      site.add(tower);
      const hang = new THREE.MeshStandardMaterial({ color: 0xd8d8d8, roughness: 0.8 });
      for (const [px, pz, w, hgt, dep] of [[L * 4, L * 3, L * 2.2, L * 0.9, L * 1.4], [L * 7, -L * 2, L * 1.2, L * 0.5, L * 1.2], [-L * 5, L * 4, L * 0.8, L * 0.4, L * 0.8]]) {
        const bld = new THREE.Mesh(new THREE.BoxGeometry(w, hgt, dep), hang); bld.position.set(px, hgt / 2, pz); site.add(bld);
      }
      const tank = new THREE.Mesh(new THREE.SphereGeometry(L * 0.35, 24, 16), new THREE.MeshStandardMaterial({ color: 0xeeeeee, roughness: 0.4 }));
      tank.position.set(L * 2.5, L * 0.35, -L * 2.5); site.add(tank);
    }

    // stars
    const sg = new THREE.BufferGeometry(), n = 3000, pos = new Float32Array(n * 3);
    let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < n; i++) {
      const u = rnd() * 2 - 1, a = rnd() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      pos.set([s * Math.cos(a) * 5e9, u * 5e9, s * Math.sin(a) * 5e9], i * 3);
    }
    sg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    this.stars = new THREE.Points(sg, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0 }));
    this.scene.add(this.stars);

    // rocket
    this.rocket = this.buildRocket();
    this.scene.add(this.rocket);

    // smoke
    this.smokeN = 900;
    this.smokeAbs = new Float64Array(this.smokeN * 3);
    this.smokeAge = new Float32Array(this.smokeN).fill(1e9);
    this.smokeI = 0;
    const smg = new THREE.BufferGeometry();
    this.smokePos = new Float32Array(this.smokeN * 3);
    smg.setAttribute('position', new THREE.BufferAttribute(this.smokePos, 3));
    this.smoke = new THREE.Points(smg, new THREE.PointsMaterial({ map: this.puffTexture(), size: L * 0.9, transparent: true, depthWrite: false, opacity: 0.55, color: 0xdddddd }));
    this.smoke.frustumCulled = false;
    this.scene.add(this.smoke);

    // explosion
    this.fire = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), new THREE.MeshBasicMaterial({ color: 0xffa040, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }));
    this.fire.visible = false;
    this.scene.add(this.fire);
    this.debN = 400;
    this.debV = new Float32Array(this.debN * 3);
    const dg = new THREE.BufferGeometry();
    this.debP = new Float32Array(this.debN * 3);
    dg.setAttribute('position', new THREE.BufferAttribute(this.debP, 3));
    this.debris = new THREE.Points(dg, new THREE.PointsMaterial({ map: this.puffTexture(), size: L * 0.5, color: 0xff9a40, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    this.debris.frustumCulled = false; this.debris.visible = false;
    this.scene.add(this.debris);

    // trajectory (map view)
    this.trajN = 721;
    const tg = new THREE.BufferGeometry();
    this.trajPos = new Float32Array(this.trajN * 3);
    tg.setAttribute('position', new THREE.BufferAttribute(this.trajPos, 3));
    this.traj = new THREE.Line(tg, new THREE.LineBasicMaterial({ color: 0x7fb2d8 }));
    this.traj.frustumCulled = false;
    pg.add(this.traj);
    const mg = new THREE.BufferGeometry();
    mg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(3), 3));
    this.marker = new THREE.Points(mg, new THREE.PointsMaterial({ color: 0xff7a2e, size: 10, sizeAttenuation: false, depthTest: false }));
    this.marker.frustumCulled = false;
    this.scene.add(this.marker);

    // camera control
    this.az = 0.35; this.el = 0.12; this.dist = L * 2.6; this.mapDist = RE * 3.2;
    let drag = null;
    canvas.addEventListener('pointerdown', this.pd = (e) => { drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); game.root.focus({ preventScroll: true }); });
    canvas.addEventListener('pointermove', this.pm = (e) => {
      if (!drag) return;
      this.az -= (e.clientX - drag[0]) * 0.006; this.el = clamp(this.el + (e.clientY - drag[1]) * 0.006, -1.4, 1.45);
      drag = [e.clientX, e.clientY];
    });
    canvas.addEventListener('pointerup', this.pu = () => { drag = null; });
    canvas.addEventListener('wheel', this.wh = (e) => {
      e.preventDefault();
      const f = Math.exp(e.deltaY * 0.0012);
      if (game.flight.map) this.mapDist = clamp(this.mapDist * f, RE * 1.3, RE * 40);
      else this.dist = clamp(this.dist * f, L * 0.8, L * 400);
    }, { passive: false });
    this.boomT = -1;
  }

  reset() { this.rocket.visible = true; this.fire.visible = false; this.debris.visible = false; this.boomT = -1; this.smokeAge.fill(1e9); }

  dispose() {
    try {
      this.ro.disconnect();
      this.canvas.removeEventListener('pointerdown', this.pd);
      this.canvas.removeEventListener('pointermove', this.pm);
      this.canvas.removeEventListener('pointerup', this.pu);
      this.canvas.removeEventListener('wheel', this.wh);
      this.scene.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); } });
      this.renderer.dispose();
      this.renderer.forceContextLoss();
    } catch (err) { console.error(err); }
  }

  resize() {
    const w = this.pane.clientWidth || 800, h = this.pane.clientHeight || 560;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
  }

  planetTexture() {
    const c = document.createElement('canvas'); c.width = 2048; c.height = 1024;
    const x = c.getContext('2d');
    const g = x.createLinearGradient(0, 0, 0, 1024);
    g.addColorStop(0, '#d9e6ee'); g.addColorStop(0.07, '#1b3b5e'); g.addColorStop(0.5, '#14365a'); g.addColorStop(0.93, '#1b3b5e'); g.addColorStop(1, '#d9e6ee');
    x.fillStyle = g; x.fillRect(0, 0, 2048, 1024);
    let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    x.filter = 'blur(5px)';
    const blob = (cx, cy, rr, col) => {
      x.fillStyle = col; x.beginPath();
      for (let i = 0; i <= 28; i++) {
        const a = i / 28 * Math.PI * 2, rr2 = rr * (0.65 + 0.5 * rnd());
        const px = cx + Math.cos(a) * rr2 * 1.6, py = cy + Math.sin(a) * rr2;
        i ? x.lineTo(px, py) : x.moveTo(px, py);
      }
      x.fill();
    };
    const land = ['#3f5f31', '#4b6a35', '#5d7140', '#6e6a45', '#3a5530'];
    for (let i = 0; i < 70; i++) blob(rnd() * 2048, 140 + rnd() * 744, 20 + rnd() * 90, land[i % land.length]);
    blob(1536, 512, 150, '#4a6535'); blob(1500, 470, 110, '#4f6b37'); blob(1580, 560, 120, '#4a6535');
    for (let i = 0; i < 25; i++) blob(rnd() * 2048, 200 + rnd() * 624, 10 + rnd() * 30, '#8a7a50');
    x.filter = 'none';
    for (let i = 0; i < 900; i++) { x.fillStyle = `rgba(255,255,255,${0.04 + rnd() * 0.08})`; x.beginPath(); x.ellipse(rnd() * 2048, rnd() * 1024, 10 + rnd() * 40, 3 + rnd() * 8, 0, 0, 7); x.fill(); }
    return c;
  }

  groundTexture() {
    const c = document.createElement('canvas'); c.width = c.height = 1024;
    const x = c.getContext('2d');
    const g = x.createRadialGradient(512, 512, 0, 512, 512, 512);
    g.addColorStop(0, 'rgba(74,101,53,1)'); g.addColorStop(0.75, 'rgba(74,101,53,1)'); g.addColorStop(1, 'rgba(74,101,53,0)');
    x.fillStyle = g; x.fillRect(0, 0, 1024, 1024);
    let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 260; i++) {
      const a = rnd() * 7, rr = Math.sqrt(rnd()) * 360;
      x.fillStyle = ['rgba(90,115,60,.5)', 'rgba(60,85,45,.5)', 'rgba(120,120,80,.35)'][i % 3];
      x.fillRect(512 + Math.cos(a) * rr, 512 + Math.sin(a) * rr, 8 + rnd() * 30, 8 + rnd() * 30);
    }
    return c;
  }

  puffTexture() {
    const c = document.createElement('canvas'); c.width = c.height = 64;
    const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = g; x.fillRect(0, 0, 64, 64);
    const t = new this.T.CanvasTexture(c); return t;
  }

  buildRocket() {
    const T = this.T, P = this.game.P, d = this.D, L = this.L;
    const g = new T.Group();
    const white = new T.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.45, metalness: 0.1 });
    const black = new T.MeshStandardMaterial({ color: 0x151515, roughness: 0.5 });
    const ember = new T.MeshStandardMaterial({ color: 0xff7a2e, roughness: 0.5 });
    const metal = new T.MeshStandardMaterial({ color: 0x3a3a3a, roughness: 0.35, metalness: 0.8 });
    const bodyL = L * 0.8, noseL = L * 0.14, skirt = L * 0.06;
    const body = new T.Mesh(new T.CylinderGeometry(d / 2, d / 2, bodyL, 40), white);
    body.position.y = skirt + bodyL / 2; g.add(body);
    for (const f of [0.3, 0.62]) {
      const band = new T.Mesh(new T.CylinderGeometry(d / 2 * 1.01, d / 2 * 1.01, L * 0.03, 40), black);
      band.position.y = skirt + bodyL * f; g.add(band);
    }
    const stripe = new T.Mesh(new T.CylinderGeometry(d / 2 * 1.012, d / 2 * 1.012, L * 0.015, 40), ember);
    stripe.position.y = skirt + bodyL * 0.94; g.add(stripe);
    const nose = new T.Mesh(new T.ConeGeometry(d / 2, noseL, 40), P.scenario === 'upper' ? black : white);
    nose.position.y = skirt + bodyL + noseL / 2; g.add(nose);
    const sk = new T.Mesh(new T.CylinderGeometry(d / 2, d / 2 * 1.08, skirt, 40, 1, true), black);
    sk.position.y = skirt / 2; g.add(sk);
    // engines
    const n = P.n_eng, er = n === 1 ? d * 0.32 : d * 0.13, eh = n === 1 ? L * 0.07 : L * 0.04;
    const spots = n === 1 ? [[0, 0]] : [[0, 0], ...Array.from({ length: n - 1 }, (_, i) => [Math.cos(i / (n - 1) * 6.283) * d * 0.33, Math.sin(i / (n - 1) * 6.283) * d * 0.33])];
    this.flames = [];
    const flameMat = new T.MeshBasicMaterial({ color: 0xffa24a, transparent: true, opacity: 0.85, blending: T.AdditiveBlending, depthWrite: false });
    const coreMat = new T.MeshBasicMaterial({ color: 0xfff1d6, transparent: true, opacity: 0.95, blending: T.AdditiveBlending, depthWrite: false });
    for (const [ex, ez] of spots) {
      const bell = new T.Mesh(new T.CylinderGeometry(er * 0.45, er, eh, 24, 1, true), metal);
      bell.position.set(ex, -eh / 2 + skirt * 0.2, ez); g.add(bell);
      const fg2 = new T.ConeGeometry(er * 0.95, 1, 24, 1, true); fg2.rotateX(Math.PI); fg2.translate(0, -0.5, 0);
      const fl = new T.Mesh(fg2, flameMat);
      fl.position.set(ex, -eh + skirt * 0.2, ez);
      const cg = new T.ConeGeometry(er * 0.5, 1, 16, 1, true); cg.rotateX(Math.PI); cg.translate(0, -0.5, 0);
      const core = new T.Mesh(cg, coreMat);
      fl.add(core);
      core.scale.set(1, 0.45, 1);
      g.add(fl); this.flames.push(fl);
    }
    this.flameLen = L * 0.55;
    // fins
    if (P.scenario !== 'upper') {
      const fs = new T.Shape(); fs.moveTo(0, 0); fs.lineTo(d * 0.9, -L * 0.02); fs.lineTo(d * 0.9, L * 0.06); fs.lineTo(0, L * 0.16); fs.lineTo(0, 0);
      const fg = new T.ExtrudeGeometry(fs, { depth: d * 0.04, bevelEnabled: false });
      for (let i = 0; i < 4; i++) {
        const fin = new T.Mesh(fg, black);
        const piv = new T.Group(); piv.rotation.y = i * Math.PI / 2 + Math.PI / 4;
        fin.position.set(d / 2 * 0.95, skirt, -d * 0.02); piv.add(fin); g.add(piv);
      }
    }
    this.flameLight = new T.PointLight(0xff8a3a, 0, L * 6, 2);
    this.flameLight.position.y = -L * 0.2;
    g.add(this.flameLight);
    return g;
  }

  boom() {
    this.boomT = 0; this.fire.visible = true; this.debris.visible = true; this.rocket.visible = false;
    const L = this.L, F = this.game.flight, r = Math.hypot(F.x, F.y);
    const up = [F.x / r, F.y / r];
    for (let i = 0; i < this.debN; i++) {
      const u = Math.random() * 2 - 1, a = Math.random() * 6.283, s = Math.sqrt(1 - u * u), sp = L * (0.6 + Math.random() * 2.4);
      this.debV.set([s * Math.cos(a) * sp + F.vx * 0.15, s * Math.sin(a) * sp + F.vy * 0.15, u * sp], i * 3);
      this.debP.set([0, L * 0.4 * up[1] * 0 + L * 0.4, 0], i * 3);
      this.debP[i * 3] = up[0] * L * 0.4; this.debP[i * 3 + 1] = up[1] * L * 0.4;
    }
    this.dist = Math.max(this.dist, L * 5);
  }

  render(dt) {
    const T = this.T, F = this.game.flight, P = this.game.P, L = this.L;
    const r = Math.hypot(F.x, F.y), alt = r - RE, ux = F.x / r, uy = F.y / r;
    // floating origin: rocket at the world origin
    this.planet.position.set(-F.x, -F.y, 0);
    const up = new T.Vector3(ux, uy, 0), east = new T.Vector3(uy, -ux, 0), north = new T.Vector3(0, 0, 1);
    const dx = ux * Math.cos(F.pitch) + uy * Math.sin(F.pitch), dy = uy * Math.cos(F.pitch) - ux * Math.sin(F.pitch);
    this.rocket.rotation.set(0, 0, -Math.atan2(dx, dy));
    // flame
    const on = F.burning;
    const pf = Math.exp(-Math.max(alt, 0) / 8500);
    const flick = 0.9 + 0.2 * Math.random();
    for (const fl of this.flames) {
      fl.visible = on && F.thr > 0.01;
      const w = 1 + 2.2 * (1 - pf);
      fl.scale.set(w, this.flameLen * (0.4 + 0.6 * F.thr) * flick * (1 + 1.2 * (1 - pf)), w);
    }
    this.flameLight.intensity = on ? 6 * F.thr * flick * L * L : 0;
    // smoke (absolute coordinates)
    const nozzleAbs = [F.x - dx * L * 0.1, F.y - dy * L * 0.1, 0];
    if (on && F.thr > 0.05 && alt < 40e3 && !F.dead) {
      const k = Math.ceil(8 * pf + 1);
      for (let j = 0; j < k; j++) {
        const i = this.smokeI = (this.smokeI + 1) % this.smokeN;
        const spread = L * 0.25 * (F.landed ? 3 : 1);
        this.smokeAbs[i * 3] = nozzleAbs[0] - dx * L * (0.3 + Math.random() * 0.4) + (Math.random() - 0.5) * spread;
        this.smokeAbs[i * 3 + 1] = nozzleAbs[1] - dy * L * (0.3 + Math.random() * 0.4) + (Math.random() - 0.5) * spread * (F.landed ? 0.2 : 1);
        this.smokeAbs[i * 3 + 2] = (Math.random() - 0.5) * spread;
        this.smokeAge[i] = 0;
      }
    }
    for (let i = 0; i < this.smokeN; i++) {
      this.smokeAge[i] += dt;
      const vis = this.smokeAge[i] < 40;
      this.smokePos[i * 3] = vis ? this.smokeAbs[i * 3] - F.x : 0;
      this.smokePos[i * 3 + 1] = vis ? this.smokeAbs[i * 3 + 1] - F.y : -1e12;
      this.smokePos[i * 3 + 2] = vis ? this.smokeAbs[i * 3 + 2] : 0;
    }
    this.smoke.geometry.attributes.position.needsUpdate = true;
    this.smoke.material.opacity = 0.5 * clamp(1 - alt / 40e3, 0.05, 1);
    // explosion
    if (this.boomT >= 0) {
      this.boomT += dt;
      const s = L * (0.3 + 1.4 * Math.sqrt(Math.min(this.boomT, 2)));
      this.fire.scale.set(s, s, s);
      this.fire.position.set(0, 0, 0).addScaledVector(new T.Vector3(ux, uy, 0), L * 0.4);
      this.fire.material.opacity = clamp(1 - this.boomT / 2.2, 0, 1) * 0.9;
      this.fire.material.color.setHSL(0.09 - 0.06 * Math.min(this.boomT / 2.2, 1), 1, 0.55);
      if (this.boomT > 2.4) this.fire.visible = false;
      const g = MU / (r * r);
      for (let i = 0; i < this.debN; i++) {
        this.debV[i * 3] -= ux * g * dt * 0.3; this.debV[i * 3 + 1] -= uy * g * dt * 0.3;
        for (let k = 0; k < 3; k++) this.debP[i * 3 + k] += this.debV[i * 3 + k] * dt;
      }
      this.debris.geometry.attributes.position.needsUpdate = true;
      this.debris.material.opacity = clamp(1 - this.boomT / 6, 0, 1);
      this.debris.material.color.setHSL(0.07, 1, 0.55 - 0.3 * clamp(this.boomT / 3, 0, 1));
      if (this.boomT > 6) this.debris.visible = false;
    }
    // sky
    const day = clamp(1 - alt / 60e3, 0, 1);
    const sky = new T.Color(0x000000).lerp(new T.Color(0x5d93c8), F.map ? 0 : day * day);
    this.scene.background = sky;
    this.stars.material.opacity = clamp((alt - 20e3) / 40e3, 0, 1);
    // trajectory
    const map = F.map;
    this.traj.visible = map || alt > 20e3;
    this.marker.visible = map;
    if (this.traj.visible) this.updateTraj();
    // camera
    const cam = this.camera;
    if (map) {
      const tgt = new T.Vector3(-F.x, -F.y, 0);
      const off = new T.Vector3(0, 0, 1).multiplyScalar(Math.cos(this.el) * Math.cos(this.az))
        .add(new T.Vector3(1, 0, 0).multiplyScalar(Math.cos(this.el) * Math.sin(this.az)))
        .add(new T.Vector3(0, 1, 0).multiplyScalar(Math.sin(this.el)));
      cam.position.copy(tgt).add(off.multiplyScalar(this.mapDist + Math.max(0, alt) * 0.8));
      cam.up.set(0, 1, 0);
      cam.lookAt(tgt);
      cam.near = 1e4;
    } else {
      const tgt = up.clone().multiplyScalar(L * 0.5);
      const off = north.clone().multiplyScalar(Math.cos(this.el) * Math.cos(this.az))
        .add(east.clone().multiplyScalar(Math.cos(this.el) * Math.sin(this.az)))
        .add(up.clone().multiplyScalar(Math.sin(this.el)));
      cam.position.copy(tgt).add(off.multiplyScalar(this.dist));
      cam.up.copy(up);
      cam.lookAt(tgt);
      cam.near = 0.3;
    }
    cam.updateProjectionMatrix();
    this.renderer.render(this.scene, cam);
  }

  updateTraj() {
    const F = this.game.flight, o = this.game.orbit(), n = this.trajN, p = this.trajPos;
    const r = Math.hypot(F.x, F.y);
    if (!isFinite(o.apo) || o.escape) { p.fill(0); this.traj.geometry.attributes.position.needsUpdate = true; return; }
    // conic in the orbital plane: r(nu) = h^2/mu / (1 + e cos nu), periapsis direction from the e-vector
    const vx = F.vx, vy = F.vy, h = F.x * vy - F.y * vx;
    const exv = (vy * h) / MU - F.x / r, eyv = (-vx * h) / MU - F.y / r;
    const e = Math.hypot(exv, eyv), w = Math.atan2(eyv, exv), pp = h * h / MU;
    const sgn = Math.sign(h) || 1;
    for (let i = 0; i < n; i++) {
      const nu = (i / (n - 1)) * Math.PI * 2;
      let rr = pp / (1 + e * Math.cos(nu));
      if (rr < RE) rr = RE * 0.999;
      const a = w + sgn * nu;
      p[i * 3] = rr * Math.cos(a); p[i * 3 + 1] = rr * Math.sin(a); p[i * 3 + 2] = 0;
    }
    this.traj.geometry.attributes.position.needsUpdate = true;
    const mp = this.marker.geometry.attributes.position.array; mp[0] = 0; mp[1] = 0; mp[2] = 0;
    this.marker.geometry.attributes.position.needsUpdate = true;
  }
}
