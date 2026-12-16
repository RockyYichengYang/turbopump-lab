// TURBINE COMMAND: first-person 3D. Lesson -> hangar hallway build -> sealed engine room (stationary, look around).
const THREE_URL = 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js';
let threeP = null;
const getThree = () => threeP || (threeP = import(/* @vite-ignore */ THREE_URL));

const DEG = Math.PI / 180;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const fmt = (v, d = 0) => Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const rnd = (() => { let s = 12345; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
const C_ROOM = { x: 0, z: 28 };
const ENGINE_A = 156;
const PX = 3000;
const R_ROOM = 3.0;
const EYE = 1.6;

// layout of the round engine room (angle from the +z "forward" direction, clockwise when seen from above)
const LAYOUT = {
  console: 0, flow: 42, turbine: 88, pump: 132, hatch: 180, wood: 212, coal: 246, furnace: 286, pressure: 326,
};
const PARTS = [
  { id: 'furnace', name: 'FURNACE (HEATER)', desc: 'Burns coal and wood. Adds heat Q to the drive gas: T1 = Ts + Q/(m·cp).' },
  { id: 'flow', name: 'FLOW VALVE', desc: 'Hand-wheel gate valve. Sets the gas mass flow rate m.' },
  { id: 'pressure', name: 'PRESSURE REGULATOR', desc: 'Sets the turbine inlet pressure P1 (pressure ratio P1/P2).' },
  { id: 'turbine', name: 'TURBINE', desc: 'SSSF device. Hot gas expands and turns the shaft: W = m·cp·(T1 − T2).' },
  { id: 'pump', name: 'FUEL PUMP', desc: 'The load. W_pump = 0.9·W_turbine = m_fuel·v·ΔP/η_pump.' },
];
const PLANETS = [
  { name: 'MUNARA', desc: 'Grey dust, no air, a black sky.', ground: 0x8e8a84, sky: 0x05070b, fog: 0x05070b, rock: 0x6d6a66, dens: 0.004, space: true },
  { name: 'RUSTA', desc: 'Iron-red plains under a butterscotch sky.', ground: 0xb5562e, sky: 0xd9a079, fog: 0xc98d64, rock: 0x7a3a22, dens: 0.012 },
  { name: 'GLACIA', desc: 'A frozen world of blue ice.', ground: 0xdfe9f2, sky: 0x9cc7ea, fog: 0xb9d6ee, rock: 0x8aa4bb, dens: 0.01 },
  { name: 'VERDA', desc: 'Mossy green hills and thin cold air.', ground: 0x4f7a3a, sky: 0x8fc2e8, fog: 0xa9cfe6, rock: 0x5c5a50, dens: 0.008 },
  { name: 'SULFORA', desc: 'Yellow sulphur flats. Do not breathe.', ground: 0xc9b03a, sky: 0xd8c47a, fog: 0xcbb664, rock: 0x7a6a2a, dens: 0.014 },
  { name: 'AZURA', desc: 'Blue sand dunes under a violet dusk.', ground: 0x3a6aa8, sky: 0x2a2a6a, fog: 0x30387a, rock: 0x1e3560, dens: 0.01 },
  { name: 'OBSIDIA', desc: 'Black glass and lava glow.', ground: 0x1c1a1c, sky: 0x3a120a, fog: 0x40160c, rock: 0x0e0d0e, dens: 0.012, lava: true },
];
const polar = (deg, r, y = 0) => ({ x: C_ROOM.x + Math.sin(deg * DEG) * r, y, z: C_ROOM.z + Math.cos(deg * DEG) * r });

export default function (component) {
  const { data, parentElement } = component;
  let root = parentElement.querySelector('.sg-root');
  if (root && root._game) {
    root._gen = (root._gen || 0) + 1;
    const g = root._gen;
    return () => setTimeout(() => { if (root._gen === g) root._destroy(); }, 200);
  }
  root = document.createElement('div');
  root.className = 'sg-root';
  root.tabIndex = 0;
  parentElement.appendChild(root);
  root._gen = 1;
  const game = new Game(root, data);
  root._game = game;
  let dead = false;
  root._destroy = () => { if (dead) return; dead = true; game.destroy(); root.remove(); };
  return () => setTimeout(() => { if (root._gen === 1) root._destroy(); }, 200);
}

// ======================================================================================== textures
function cnv(w, h, draw) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); return c; }
function noise(x, w, h, a, n = 4000, sz = 2) {
  for (let i = 0; i < n; i++) { x.fillStyle = `rgba(${rnd() < .5 ? '0,0,0' : '255,255,255'},${rnd() * a})`; x.fillRect(rnd() * w, rnd() * h, sz, sz); }
}

// ======================================================================================== audio
class Sfx {
  constructor() { this.ctx = null; }
  start() {
    if (this.ctx) return;
    try {
      const A = window.AudioContext || window.webkitAudioContext;
      const c = this.ctx = new A();
      this.master = c.createGain(); this.master.gain.value = 0.55; this.master.connect(c.destination);
      const buf = c.createBuffer(1, c.sampleRate * 2, c.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      this.noiseBuf = buf;
      const loopNoise = (freq, q, gain) => {
        const s = c.createBufferSource(); s.buffer = buf; s.loop = true;
        const f = c.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = freq; f.Q.value = q;
        const g = c.createGain(); g.gain.value = gain; s.connect(f); f.connect(g); g.connect(this.master); s.start();
        return { f, g };
      };
      this.hum = loopNoise(140, 1, 0.05);
      this.fire = loopNoise(420, 0.7, 0);
      const o = c.createOscillator(); o.type = 'sawtooth'; o.frequency.value = 80;
      const of = c.createBiquadFilter(); of.type = 'bandpass'; of.frequency.value = 900; of.Q.value = 3;
      const og = c.createGain(); og.gain.value = 0; o.connect(of); of.connect(og); og.connect(this.master); o.start();
      this.whine = { o, g: og, f: of };
      this.rumble = loopNoise(60, 1, 0);
    } catch (e) { this.ctx = null; }
  }
  hit(freq = 200, dur = 0.12, gain = 0.4, type = 'noise') {
    const c = this.ctx; if (!c) return;
    const g = c.createGain(); g.gain.setValueAtTime(gain, c.currentTime); g.gain.exponentialRampToValueAtTime(0.001, c.currentTime + dur);
    let s;
    if (type === 'noise') {
      s = c.createBufferSource(); s.buffer = this.noiseBuf;
      const f = c.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = freq; s.connect(f); f.connect(g);
    } else { s = c.createOscillator(); s.type = type; s.frequency.value = freq; s.connect(g); }
    g.connect(this.master); s.start(); s.stop(c.currentTime + dur + 0.05);
  }
  beep(f = 880, d = 0.12, g = 0.12) { this.hit(f, d, g, 'square'); }
  set(name, v) { if (this.ctx && this[name]) this[name].g.gain.setTargetAtTime(v, this.ctx.currentTime, 0.15); }
  pitch(rpm) { if (this.ctx) { this.whine.o.frequency.setTargetAtTime(40 + rpm * 260, this.ctx.currentTime, 0.2); } }
}

// ======================================================================================== game
class Game {
  constructor(root, data) {
    this.root = root;
    this.M = data.missions;
    this.lab = !!data.lab;
    this.progress = {};
    try { this.progress = JSON.parse(localStorage.getItem('turbine_ship_progress') || '{}'); } catch (e) { this.progress = {}; }
    this.sfx = new Sfx();
    this.keys = {};
    this.hudOn = true;
    this.phase = 'home';
    this.settings = { sens: 1, invert: false };
    try { this.name = localStorage.getItem('turbine_ship_name') || ''; } catch (e) { this.name = ''; }
    try { Object.assign(this.settings, JSON.parse(localStorage.getItem('turbine_ship_settings') || '{}')); } catch (e) { }
    this.yaw = 0; this.pitch = 0;
    this.pos = { x: 0, y: EYE, z: 1.6 };
    this.held = null;
    this.locked = false;
    this.ui();
    this.listeners();
    this.root.querySelector('.sg-loading') && 0;
    getThree().then((T) => { this.T = T; this.init3D(); this.showHome(); })
      .catch((e) => { console.error(e); this.ov.innerHTML = '<h2>COULD NOT LOAD THE 3D ENGINE</h2><p>Check the internet connection and reload.</p>'; });
  }

  destroy() {
    this.dead = true;
    cancelAnimationFrame(this.raf);
    for (const [t, ev, fn, o] of this.ls) t.removeEventListener(ev, fn, o);
    try { if (this.ro) this.ro.disconnect(); if (this.renderer) { this.renderer.dispose(); this.renderer.forceContextLoss(); } } catch (e) { }
    try { if (this.sfx.ctx) this.sfx.ctx.close(); } catch (e) { }
    if (this.isLocked()) try { (this.canvas.getRootNode().exitPointerLock || document.exitPointerLock).call(document); } catch (e) { }
  }

  // ------------------------------------------------------------------------------------ DOM / UI
  ui() {
    const r = this.root;
    r.innerHTML = `<canvas></canvas><div class="sg-ui">
      <div class="sg-red"></div><canvas class="sg-crack" style="position:absolute;inset:0;width:100%;height:100%;opacity:0;transition:opacity 1.2s;pointer-events:none"></canvas>
      <div class="sg-marker off"></div><div class="sg-arrow"></div>
      <div class="sg-cross"></div><div class="sg-prompt"></div>
      <div class="sg-obj"></div><div class="sg-hud"></div><div class="sg-held"></div>
      <div class="sg-keys"></div><button class="sg-menu">☰ MENU (M)</button><div class="sg-toast"></div><div class="sg-fade"></div></div>
      <div class="sg-ov"><h2>LOADING…</h2></div>`;
    const q = (s) => r.querySelector(s);
    this.canvas = q('canvas'); this.cross = q('.sg-cross'); this.promptEl = q('.sg-prompt'); this.objEl = q('.sg-obj');
    this.hudEl = q('.sg-hud'); this.heldEl = q('.sg-held'); this.keysEl = q('.sg-keys'); this.toastEl = q('.sg-toast');
    this.fadeEl = q('.sg-fade'); this.ov = q('.sg-ov'); this.menuBtn = q('.sg-menu'); this.menuBtn.onclick = () => this.showHome(); this.markEl = q('.sg-marker'); this.crackEl = q('.sg-crack'); this.arrowEl = q('.sg-arrow'); this.redEl = q('.sg-red');
  }

  toast(text, sub = '', ms = 2600) {
    this.toastEl.innerHTML = text + (sub ? `<small>${sub}</small>` : '');
    this.toastEl.style.opacity = 1;
    clearTimeout(this._tt);
    this._tt = setTimeout(() => { this.toastEl.style.opacity = 0; }, ms);
  }

  fade(on) { this.fadeEl.style.opacity = on ? 1 : 0; }

  overlay(html) { this.ov.innerHTML = html; this.ov.classList.remove('hide'); this.unlock(); }
  hideOverlay() { this.ov.classList.add('hide'); }

  // ------------------------------------------------------------------------------------ input
  on(t, ev, fn, o) { t.addEventListener(ev, fn, o); this.ls.push([t, ev, fn, o]); }
  isLocked() { const rn = this.canvas.getRootNode(); return (rn.pointerLockElement || document.pointerLockElement) === this.canvas || (document.pointerLockElement && document.pointerLockElement.contains && document.pointerLockElement.contains(this.canvas)); }
  lock() {
    if (this.noLock) return;
    try {
      const p = this.canvas.requestPointerLock();
      if (p && p.catch) p.catch(() => { this.noLock = true; });
    } catch (e) { this.noLock = true; }
  }
  unlock() { if (this.isLocked()) try { document.exitPointerLock(); } catch (e) { } }
  active() { return this.isLocked() || this.root.contains(document.activeElement) || this.root === document.activeElement || (this.root.getRootNode().activeElement === this.root); }

  listeners() {
    this.ls = [];
    const cv = this.canvas;
    this.on(cv, 'contextmenu', (e) => e.preventDefault());
    this.on(cv, 'mousedown', (e) => {
      this.sfx.start();
      this.root.focus({ preventScroll: true });
      if (!this.isLocked() && !this.noLock && this.playing()) { this.lock(); this._justLocked = performance.now(); if (!this.noLock) return; }
      this.down = { x: e.clientX, y: e.clientY, b: e.button, moved: 0, t: performance.now() };
      if (e.button === 0) {
        if (this.isLocked()) this.press();
        else {
          const h = this.hover;
          if (h && h.kind === 'wheel') this.press();
        }
      }
      if (e.button === 2) this.throwHeld();
    });
    this.on(window, 'mouseup', (e) => {
      if (this.down && e.button === 0) {
        if (!this.isLocked() && this.down.moved < 5 && !this.valveGrab) this.press();
        this.release();
      }
      this.down = null;
    });
    this.on(document, 'mousemove', (e) => {
      if (this.isLocked()) this.look(e.movementX, e.movementY);
      else if (this.down && this.playing()) {
        this.down.moved += Math.abs(e.movementX) + Math.abs(e.movementY);
        if (this.valveGrab) this.turnValve(e.movementX - e.movementY * 0.5);
        else if (this.down.moved >= 5) this.look(e.movementX * 0.9, e.movementY * 0.9, true);
      }
    });
    this.on(cv, 'wheel', (e) => {
      if (!this.playing()) return;
      e.preventDefault();
      const h = this.valveGrab || (this.hover && this.hover.kind === 'wheel' ? this.hover : null);
      if (h) this.turnValve(-Math.sign(e.deltaY) * Math.min(40, Math.abs(e.deltaY) * 0.4), h);
    }, { passive: false });
    this.on(document, 'pointerlockchange', () => {
      this.locked = this.isLocked();
      if (!this.locked && this.playing() && !this.ov.classList.contains('hide')) return;
      if (!this.locked && this.playing() && !this.noLock && !this._ovOpen) this.pauseScreen();
    });
    this.on(document, 'pointerlockerror', () => { this.noLock = true; this.toast('MOUSE-LOOK: DRAG TO LOOK', 'pointer lock is not available in this frame', 3500); });
    const key = (e, d) => {
      if (!this.active()) return;
      const k = e.key.toLowerCase();
      if (['w', 'a', 's', 'd', 'e', 'g', 'q', 'f', 'h', 'tab', 'm', ' ', 'shift', 'r', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright', '1', '2', '3', '4'].includes(k)) {
        if (this.ov.classList.contains('hide') || k !== ' ') e.preventDefault();
      } else return;
      this.keys[k] = d;
      if (!d || !this.playing()) return;
      if (this.zoom && this.zoom.on && ['1', '2', '3', '4'].includes(k)) { this.graphTab = +k - 1; this.drawGraphs(); return; }
      if (this.zoom && this.zoom.on && (k === 'arrowright' || k === 'arrowleft')) { this.graphTab = (this.graphTab + (k === 'arrowright' ? 1 : 3)) % 4; this.drawGraphs(); return; }
      if (k === 'e') this.press(true);
      if (k === 'g' || k === 'q') this.dropHeld();
      if (k === 'f') this.fullscreen();
      if (k === 'h') this.hudOn = !this.hudOn;
      if (k === 'tab' && this.phase === 'engine') this.missionMenu();
      if (k === 'm') this.showHome();
      if (k === 'r' && this.phase === 'engine' && this.failed) this.beginMission(this.mi);
    };
    this.on(window, 'keydown', (e) => key(e, true));
    this.on(window, 'keyup', (e) => key(e, false));
  }

  fullscreen() {
    try { if (document.fullscreenElement) document.exitFullscreen(); else this.root.requestFullscreen(); } catch (e) { }
  }

  playing() { return (this.phase === 'build' || this.phase === 'engine' || this.phase === 'planet') && this.ov.classList.contains('hide'); }

  look(dx, dy, drag) {
    if (this.zoom && this.zoom.on) return;
    const s = (drag ? 0.0045 : 0.0022) * (this.settings.sens || 1);
    if (this.settings.invert) dy = -dy;
    if (this.valveGrab && !drag) { this.turnValve(dx - dy * 0.5); return; }
    this.yaw -= dx * s;
    this.pitch = clamp(this.pitch - dy * s, -1.35, 1.35);
    this.lookTravel = (this.lookTravel || 0) + Math.abs(dx * s);
  }

  pauseScreen() {
    if (this.phase === 'engine' && this.launching) return;
    this._ovOpen = true;
    this.overlay(`<h2>PAUSED</h2><h1>TURBINE COMMAND</h1>
      <p>Mouse: look · Click: use / pick up · Right-click: throw · G: drop · ${this.phase === 'build' ? 'WASD: walk · Shift: run · ' : 'Hold click on a wheel and move the mouse (or scroll) to turn it · TAB: missions · '}F: fullscreen</p>
      <div><button class="sg-btn" data-a="resume">RESUME</button>${this.phase === 'engine' ? '<button class="sg-btn ghost" data-a="menu">MISSIONS</button>' : ''}<button class="sg-btn ghost" data-a="settings">SETTINGS</button><button class="sg-btn ghost" data-a="home">MAIN MENU</button></div>`);
    this.ov.querySelector('[data-a=home]').onclick = () => this.showHome();
    this.ov.querySelector('[data-a=settings]').onclick = () => this.showSettings(() => this.pauseScreen());
    this.ov.querySelector('[data-a=resume]').onclick = () => { this._ovOpen = false; this.hideOverlay(); this.lock(); };
    const mb = this.ov.querySelector('[data-a=menu]'); if (mb) mb.onclick = () => this.missionMenu();
  }

  pilot() { return (this.name || 'PILOT').toUpperCase(); }
  esc(t) { return String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }

  askName(then) {
    this._ovOpen = true;
    this.overlay(`<h2>NEW PILOT</h2><h1>WHAT'S YOUR NAME?</h1>
      <p>It goes on your rocket and on every flag you plant.</p>
      <div><input class="ans nm" type="text" maxlength="18" placeholder="your name or team" value="${this.esc(this.name)}" style="width:280px"> <button class="sg-btn" data-a="ok">CONTINUE</button></div>
      <div class="sg-fb"></div>`);
    const inp = this.ov.querySelector('.nm'), fb = this.ov.querySelector('.sg-fb');
    const ok = () => {
      const v = (inp.value || '').trim();
      if (!v) { fb.className = 'sg-fb bad'; fb.textContent = 'Type a name first.'; return; }
      this.name = v; try { localStorage.setItem('turbine_ship_name', v); } catch (e) { }
      if (this.rocketName) { const old = this.rocketName; this.rocketName = this.label('TC-1', this.pilot(), 384, '#ff7a2e'); this.rocketName.position.copy(old.position); this.rocketName.scale.copy(old.scale); old.parent.add(this.rocketName); old.parent.remove(old); }
      then();
    };
    this.ov.querySelector('[data-a=ok]').onclick = ok;
    inp.onkeydown = (e) => { e.stopPropagation(); if (e.key === 'Enter') ok(); };
    setTimeout(() => inp.focus(), 50);
  }

  // ------------------------------------------------------------------------------------ home menu
  showHome() {
    this._ovOpen = true;
    const stars = Object.values(this.progress).reduce((a, b) => a + b, 0);
    const built = this.phase === 'engine' || this.phase === 'planet' || this.builtOnce;
    this.overlay(`<h2>AME 310 · STEADY-FLOW GAS TURBINE</h2>
      <h1 style="font-size:52px;letter-spacing:.28em">TURBINE<br>COMMAND</h1>
      ${this.name ? `<p style="color:#ffb070;letter-spacing:.2em">PILOT · ${this.esc(this.pilot())}</p>` : ''}
      <p style="margin-bottom:18px">Build the turbopump. Feed the fire. Turn the valves. Make exactly the shaft work the fuel pump needs, then launch.</p>
      <div style="display:flex;flex-direction:column;gap:6px;align-items:center">
        <button class="sg-btn" data-a="play" style="min-width:260px">${built ? 'CONTINUE' : 'PLAY'}</button>
        <button class="sg-btn ghost" data-a="missions" style="min-width:260px">MISSIONS · ${stars} / ${3 * this.M.length} ★</button>
        <button class="sg-btn ghost" data-a="theory" style="min-width:260px">HOW IT WORKS</button>
        <button class="sg-btn ghost" data-a="controls" style="min-width:260px">CONTROLS</button>
        <button class="sg-btn ghost" data-a="settings" style="min-width:260px">SETTINGS</button>
      </div>`);
    const lb = this.ov.querySelector('[data-a=lab]');
    if (lb) lb.onclick = () => { try { const u = new URL(window.location.href); u.searchParams.set('view', 'lab'); window.location.href = u.toString(); } catch (e) { } };
    const q = (a) => this.ov.querySelector(`[data-a=${a}]`);
    q('play').onclick = () => {
      if (this.phase === 'engine' || this.phase === 'planet') { this._ovOpen = false; this.hideOverlay(); this.lock(); if (!this.m) this.startMission(0, true); return; }
      if (!this.name) this.askName(() => this.showIntro()); else this.showIntro();
    };
    q('missions').onclick = () => { const go = () => { if (this.phase !== 'engine' && this.phase !== 'planet') this.skipBuild(); else this.missionMenu(); }; if (!this.name) this.askName(go); else go(); };
    q('theory').onclick = () => this.showTheory();
    q('controls').onclick = () => this.showControls();
    q('settings').onclick = () => this.showSettings(() => this.showHome());
  }

  back(html, to) {
    this._ovOpen = true;
    this.overlay(html + `<div style="margin-top:16px"><button class="sg-btn" data-a="back">BACK</button></div>`);
    this.ov.querySelector('[data-a=back]').onclick = to || (() => this.showHome());
  }

  showTheory() {
    const r = (eq, t) => `<div style="margin:10px 0"><div style="font-family:'Cambria Math','Times New Roman',serif;font-size:24px;color:#fff">${eq}</div><div style="font-size:12px;color:#aaa;margin-top:3px">${t}</div></div>`;
    this.back(`<h2>HOW IT WORKS</h2><h1>ONE SSSF TURBINE</h1><div style="max-width:760px">
      ${r('Q̇ = ṁ c<sub>p</sub> (T<sub>1</sub> − T<sub>s</sub>)', 'Furnace (heater): steady flow, no work. Heat raises the drive-gas temperature to T₁.')}
      ${r('T<sub>2s</sub> = T<sub>1</sub> (P<sub>2</sub>/P<sub>1</sub>)<sup>(k−1)/k</sup>', 'Ideal (Pv^k) expansion through the pressure ratio set by the regulator.')}
      ${r('T<sub>2</sub> = T<sub>1</sub> − η (T<sub>1</sub> − T<sub>2s</sub>)', 'Turbine efficiency: worn blades (low η) waste part of the enthalpy drop.')}
      ${r('Ẇ = ṁ [ c<sub>p</sub>(T<sub>1</sub> − T<sub>2</sub>) + (V<sub>1</sub>² − V<sub>2</sub>²)/2 ] − Q̇<sub>loss</sub>', 'Turbine energy balance: shaft work from the enthalpy and kinetic-energy drop.')}
      ${r('Ẇ<sub>pump</sub> = 0.9 Ẇ = ṁ<sub>fuel</sub> v ΔP / η<sub>pump</sub>', 'The fuel pump is the load. Pump delivery x = Ẇ / Ẇ<sub>req</sub>; 100 % is the target.')}
      <p>Limits: blade temperature T₁ ≤ T_max, pump between 55 % and 112 %.</p></div>`);
  }

  showControls() {
    this.back(`<h2>CONTROLS</h2><h1>HOW TO PLAY</h1><div class="sg-score" style="font-size:13px">
      <div>WASD · Shift</div><div>walk · run</div><div>Mouse</div><div>look (click the view first; Esc frees the mouse)</div>
      <div>Click / E</div><div>use, pick up, install a part</div><div>Right-click</div><div>throw what you hold</div><div>G</div><div>drop</div>
      <div>Hold click on a wheel + move mouse</div><div>turn the valve (or scroll on it)</div><div>Tab</div><div>missions</div><div>H · F</div><div>readouts · fullscreen</div></div>`);
  }

  showSettings(after) {
    const S = this.settings;
    this.back(`<h2>SETTINGS</h2><h1>MOUSE</h1>
      <div class="sg-score" style="font-size:14px;align-items:center">
        <div>Look sensitivity</div><div><input type="range" class="sens" min="0.3" max="2.5" step="0.05" value="${S.sens}" style="width:220px"> <span class="sv">${S.sens.toFixed(2)}</span></div>
        <div>Valve turning speed</div><div><input type="range" class="vsp" min="0.3" max="3" step="0.05" value="${S.valve || 1}" style="width:220px"></div>
        <div>Pilot name</div><div><button class="sg-btn ghost rn">${this.esc(this.name ? this.pilot() : 'SET NAME')}</button></div>
        <div>Invert vertical look</div><div><button class="sg-btn ghost inv">${S.invert ? 'ON' : 'OFF'}</button></div></div>`, () => {
      try { localStorage.setItem('turbine_ship_settings', JSON.stringify(S)); } catch (e) { }
      after();
    });
    const sl = this.ov.querySelector('.sens'), sv = this.ov.querySelector('.sv'), iv = this.ov.querySelector('.inv');
    sl.oninput = () => { S.sens = +sl.value; sv.textContent = S.sens.toFixed(2); };
    sl.onkeydown = (e) => e.stopPropagation();
    const vs = this.ov.querySelector('.vsp'); vs.oninput = () => { S.valve = +vs.value; }; vs.onkeydown = (e) => e.stopPropagation();
    this.ov.querySelector('.rn').onclick = () => this.askName(() => this.showSettings(after));
    iv.onclick = () => { S.invert = !S.invert; iv.textContent = S.invert ? 'ON' : 'OFF'; };
  }

  skipBuild() {
    this._ovOpen = false; this.hideOverlay();
    if (this.phase !== 'build') this.startBuild();
    for (const p of PARTS) { const g = this.parts[p.id], s = this.slots[p.id]; if (s.filled) continue; s.filled = true; g.userData.installed = true; g.position.copy(s.pos); g.rotation.set(0, s.rotY, 0); s.ring.visible = s.beam.visible = s.label.visible = s.disc.visible = false; if (g.userData.label) g.userData.label.visible = false; }
    this.held = null; this.skipToMenu = true;
    this.sealShip();
  }

  // ------------------------------------------------------------------------------------ lesson
  showIntro() {
    this.overlay(`<h2>AME 310 · TURBINE COMMAND</h2><h1>ENGINE ROOM</h1>
      <p>Your rocket's fuel pump is driven by a small gas turbine, and the turbine isn't built yet.</p>
      <p>Walk down the hangar, carry each part into the ship and set it where its pipes end. The arrows on the pipes show the flow:
      <b>gas supply → flow valve → pressure regulator → furnace (heat Q̇) → turbine → shaft → fuel pump → main engine</b>.</p>
      <button class="sg-btn" data-a="go">ENTER THE HANGAR</button>`);
    this.ov.querySelector('[data-a=go]').onclick = () => { this.hideOverlay(); this.startBuild(); this.lock(); this.sfx.start(); };
  }

  lessonFor(m) {
    const cp = m.cp / 1000, md = m.sol_mdot, P1 = m.sol_P, Q = m.sol_Q / 1000, T1 = m.sol_T1, Ts = m.Ts;
    const eta = m.eta_override != null ? m.eta_override : m.eta;
    const T2s = T1 * Math.pow(m.P2 / P1, (m.k - 1) / m.k), T2 = T1 - eta * (T1 - T2s);
    const g = (k, v) => [k, v];
    const L = {
      m1: { topic: 'HEAT INPUT', eq: 'Q̇ = ṁ · c<sub>p</sub> · ( T<sub>1</sub> − T<sub>s</sub> )', given: [g('MASS FLOW ṁ', md.toFixed(3) + ' kg/s'), g('c<sub>p</sub>', cp.toFixed(4) + ' kJ/kg·K'), g('SUPPLY T<sub>s</sub>', fmt(Ts) + ' K'), g('TURBINE INLET T<sub>1</sub>', fmt(T1) + ' K')], ask: 'Q̇ in kW', ans: md * cp * (T1 - Ts), d: 1, why: 'The furnace is a steady-flow heater with no work, so all its heat goes into the gas.' },
      m2: { topic: 'MASS FLOW', eq: 'ṁ = Q̇ / [ c<sub>p</sub> ( T<sub>1</sub> − T<sub>s</sub> ) ]', given: [g('HEAT Q̇', fmt(Q, 1) + ' kW'), g('c<sub>p</sub>', cp.toFixed(4) + ' kJ/kg·K'), g('SUPPLY T<sub>s</sub>', fmt(Ts) + ' K'), g('SAFE T<sub>1</sub>', fmt(T1) + ' K')], ask: 'ṁ in kg/s', ans: md, d: 3, why: 'Same heat, more gas: each kilogram gets less of it, so T₁ drops below the blade limit.' },
      m3: { topic: 'PRESSURE RATIO', eq: 'T<sub>2s</sub> = T<sub>1</sub> ( P<sub>2</sub> / P<sub>1</sub> )<sup>(k−1)/k</sup>', given: [g('INLET T<sub>1</sub>', fmt(T1) + ' K'), g('INLET P<sub>1</sub>', fmt(P1 / 1e5, 1) + ' bar'), g('OUTLET P<sub>2</sub>', fmt(m.P2 / 1e5, 1) + ' bar'), g('k', m.k.toFixed(2))], ask: 'T₂s in K', ans: T2s, d: 0, why: 'A bigger pressure ratio lets the gas expand further, so it leaves colder and gives more work.' },
      m4: { topic: 'THROTTLING', eq: 'Ẇ<sub>target</sub> = 0.70 · Ẇ<sub>req</sub>', given: [g('FULL-POWER Ẇ<sub>req</sub>', fmt(m.W_req / 1e3, 1) + ' kW'), g('THROTTLE', '70 %')], ask: 'Ẇ in kW', ans: m.target_W / 1e3, d: 0, why: 'Less shaft work means less heat: back the fire off, keep the flow.' },
      m5: { topic: 'LEAN RUNNING', eq: 'T<sub>1</sub> = T<sub>s</sub> + Q̇ / ( ṁ · c<sub>p</sub> )', given: [g('HEAT Q̇', fmt(Q, 0) + ' kW'), g('CAPPED FLOW ṁ', md.toFixed(2) + ' kg/s'), g('c<sub>p</sub>', cp.toFixed(4) + ' kJ/kg·K'), g('SUPPLY T<sub>s</sub>', fmt(Ts) + ' K')], ask: 'T₁ in K', ans: Ts + Q / (md * cp), d: 0, why: 'With less gas each kilogram must do more work, so you need a higher pressure ratio and run close to the blade limit.' },
      m6: { topic: 'SHAFT WORK', eq: 'Ẇ = ṁ · c<sub>p</sub> · ( T<sub>1</sub> − T<sub>2</sub> )', given: [g('MASS FLOW ṁ', md.toFixed(2) + ' kg/s'), g('c<sub>p</sub>', cp.toFixed(4) + ' kJ/kg·K'), g('INLET T<sub>1</sub>', fmt(T1) + ' K'), g('OUTLET T<sub>2</sub>', fmt(T2) + ' K')], ask: 'Ẇ in kW', ans: md * cp * (T1 - T2), d: 0, why: 'If the real numbers do not match this, something in the plant is off. Read T₂, P₂ and the heat on the console.' },
      m7: { topic: 'TURBINE EFFICIENCY', eq: 'T<sub>2</sub> = T<sub>1</sub> − η ( T<sub>1</sub> − T<sub>2s</sub> )', given: [g('INLET T<sub>1</sub>', fmt(T1) + ' K'), g('IDEAL EXIT T<sub>2s</sub>', fmt(T2s) + ' K'), g('WORN η', eta.toFixed(2))], ask: 'T₂ in K', ans: T2, d: 0, why: 'Worn blades turn less of the enthalpy drop into work, so you need more gas and more heat for the same power.' },
    };
    return L[m.key] || L.m1;
  }

  targetsHTML(m) {
    const rows = [
      ['FLOW VALVE · blue wheel', m.controls.includes('flow') ? m.sol_mdot.toFixed(3) + ' kg/s' : 'locked at ' + m.start_flow.toFixed(3) + ' kg/s'],
      ['PRESSURE REGULATOR · red wheel', m.controls.includes('pressure') ? fmt(m.sol_P / 1e5, 1) + ' bar' : 'locked at ' + fmt(m.start_P / 1e5, 1) + ' bar'],
      ['FURNACE HEAT Q̇', this.pw(m.sol_Q)],
      ['RESULT', `pump ${fmt(m.target_x * 100)} % · T₁ ≈ ${fmt(m.sol_T1)} K (limit ${fmt(m.T_max)} K)`],
    ];
    return `<div class="sg-score" style="font-size:14px">${rows.map(r => `<div>${r[0]}</div><div><b>${r[1]}</b></div>`).join('')}</div>`;
  }

  startMission(i, tutorial = false) {
    const m = this.M[i];
    this.learned = this.learned || {};
    const start = () => { this._ovOpen = false; this.hideOverlay(); this.beginMission(i, tutorial); this.lock(); };
    const targets = (fbHtml = '') => {
      this._ovOpen = true;
      this.overlay(`<h2>MISSION ${m.code} · ${m.title}</h2><h1>TARGETS</h1>${fbHtml}<p>${m.brief}</p>${this.targetsHTML(m)}
        <p style="color:#ffb070">Bulbs on each part blink orange until it is in range and turn green when it is right.
        ${tutorial ? 'Take your time in this first run.' : 'You have <b>' + this.timeLimit(m) + ' s</b> once you start.'}</p>
        <button class="sg-btn" data-a="go">START</button>`);
      this.ov.querySelector('[data-a=go]').onclick = start;
    };
    if (this.learned[m.key]) { targets(); return; }
    const L = this.lessonFor(m);
    let tries = 0;
    this._ovOpen = true;
    this.overlay(`<h2>MISSION ${m.code} · LESSON · ${L.topic}</h2>
      <div class="eqbig">${L.eq}</div>
      <div class="given" style="grid-template-columns:repeat(${L.given.length}, auto)">${L.given.map(x => `<div><span>${x[0]}</span>${x[1]}</div>`).join('')}</div>
      <div><input class="ans" type="text" inputmode="decimal" placeholder="${L.ask}"> <button class="sg-btn" data-a="check">CHECK</button></div>
      <div class="sg-fb"></div>
      <div style="margin-top:10px"><button class="sg-btn ghost" data-a="skip">SKIP</button></div>`);
    const inp = this.ov.querySelector('.ans'), fb = this.ov.querySelector('.sg-fb');
    const check = () => {
      const v = parseFloat((inp.value || '').replace(/,/g, ''));
      tries++;
      if (isFinite(v) && Math.abs(v - L.ans) / Math.abs(L.ans) < 0.015) {
        this.learned[m.key] = true; this.sfx.beep(990, 0.15);
        targets(`<div class="sg-fb ok">Correct: ${fmt(L.ans, L.d)}. ${L.why}</div>`);
      } else {
        fb.className = 'sg-fb bad';
        fb.textContent = tries >= 3 ? `Not quite. The answer is ${fmt(L.ans, L.d)}. Check units (kJ, kW, bar → Pa cancels in a ratio).` : 'Not quite. Try again.';
      }
    };
    this.ov.querySelector('[data-a=check]').onclick = check;
    inp.onkeydown = (e) => { e.stopPropagation(); if (e.key === 'Enter') check(); };
    this.ov.querySelector('[data-a=skip]').onclick = () => { this.learned[m.key] = true; targets(); };
    setTimeout(() => inp.focus(), 50);
  }

  timeLimit(m) { return m.scenario === 'sounding' ? 150 : 180; }

  // ------------------------------------------------------------------------------------ 3D setup
  init3D() {
    const T = this.T;
    const R = this.renderer = new T.WebGLRenderer({ canvas: this.canvas, antialias: false, powerPreference: 'high-performance' });
    R.setPixelRatio(1);
    R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap;
    this.scene = new T.Scene();
    this.scene.fog = new T.FogExp2(0x000000, 0.0);
    this.camera = new T.PerspectiveCamera(72, 1, 0.03, 4000);
    this.scene.add(this.camera);
    this.rt = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, depthBuffer: true, samples: 2 });
    this.post = new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({
      uniforms: { tex: { value: this.rt.texture }, time: { value: 0 }, res: { value: new T.Vector2(1, 1) }, vig: { value: 0.9 }, grade: { value: 0 }, hurt: { value: 0 }, expo: { value: 1 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: `uniform sampler2D tex; uniform float time; uniform vec2 res; uniform float vig; uniform float grade; uniform float hurt; uniform float expo; varying vec2 vUv;
        float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453); }
        vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14), 0.0, 1.0); }
        void main(){
          vec2 uv = vUv; vec2 d = uv - 0.5;
          float ca = 0.0016 + 0.002 * hurt;
          vec3 c = vec3(texture2D(tex, uv + d*ca).r, texture2D(tex, uv).g, texture2D(tex, uv - d*ca).b) * expo;
          c = aces(c);
          // grade: 0 = clean hangar, 1 = grimy engine room (warm shadows, crushed blacks)
          vec3 warm = vec3(1.06, 0.95, 0.82);
          c = mix(c, pow(c, vec3(1.12)) * warm + vec3(0.012, 0.006, 0.0), grade);
          c = pow(c, vec3(1.0/2.2));
          float v = smoothstep(0.85, 0.2, length(d) * (0.9 + 0.4*grade)) ;
          c *= mix(1.0, v, vig);
          float g = h(uv * res + fract(time) * 91.7) - 0.5;
          c += g * (0.025 + 0.012 * grade);
          c = floor(c * 64.0 + h(uv*res)*0.9) / 64.0;   // light dither / banding like older consoles
          c.r += hurt * 0.15;
          gl_FragColor = vec4(c, 1.0);
        }`,
      depthTest: false, depthWrite: false,
    }));
    this.postScene = new T.Scene(); this.postScene.add(this.post);
    this.postCam = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this.ro = new ResizeObserver(() => this.resize()); this.ro.observe(this.root);
    this.resize();
    this.ray = new T.Raycaster();
    this.mats();
    this.buildSpace();
    this.buildHallway();
    this.buildRoom();
    this.buildFixtures();
    this.buildPartsAndSlots();
    this.buildPipes();
    this.clock = performance.now();
    const loop = (t) => {
      if (this.dead) return;
      const dt = Math.min((t - this.clock) / 1000, 0.05) * (this.timeScale || 1); this.clock = t;
      try { this.tick(dt, t / 1000); } catch (e) { console.error(e); }
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
    window.__ship = this;
  }

  resize() {
    if (!this.renderer) return;
    const w = this.root.clientWidth || 960, h = this.root.clientHeight || 720;
    this.renderer.setSize(w, h, false);
    const s = this.renderScale || 0.72;
    this.rt.setSize(Math.round(w * s), Math.round(h * s));
    this.post.material.uniforms.res.value.set(w * s, h * s);
    this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
  }

  // ------------------------------------------------------------------------------------ materials
  mats() {
    const T = this.T;
    const tex = (c, rep = [1, 1], srgb = true) => {
      const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(rep[0], rep[1]);
      if (srgb) t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t;
    };
    // futuristic white wall panel
    const panel = cnv(512, 512, (x, w, h) => {
      x.fillStyle = '#d9dde0'; x.fillRect(0, 0, w, h);
      noise(x, w, h, 0.05, 9000, 2);
      x.strokeStyle = '#9aa1a6'; x.lineWidth = 4; x.strokeRect(6, 6, w - 12, h - 12);
      x.strokeStyle = '#b7bdc1'; x.lineWidth = 2; x.strokeRect(40, 40, w - 80, h / 2 - 60); x.strokeRect(40, h / 2 + 20, w - 80, h / 2 - 60);
      for (const [px, py] of [[20, 20], [w - 20, 20], [20, h - 20], [w - 20, h - 20]]) { x.fillStyle = '#80878c'; x.beginPath(); x.arc(px, py, 6, 0, 7); x.fill(); }
      x.fillStyle = '#2a5ea8'; x.fillRect(60, h / 2 - 8, 120, 6);
      x.fillStyle = '#5c6368'; x.font = 'bold 18px monospace'; x.fillText('MOD-' + Math.floor(rnd() * 90 + 10) + '  ▲', 60, h / 2 + 50);
      for (let i = 0; i < 6; i++) { x.fillStyle = '#a9b0b4'; x.fillRect(w - 150 + i * 18, 70, 10, 40); }
    });
    const rough = cnv(256, 256, (x, w, h) => { x.fillStyle = '#7a7a7a'; x.fillRect(0, 0, w, h); noise(x, w, h, 0.25, 6000, 2); });
    this.mPanel = new T.MeshStandardMaterial({ map: tex(panel), roughness: 0.55, metalness: 0.05, roughnessMap: tex(rough, [1, 1], false) });
    const floor = cnv(512, 512, (x, w, h) => {
      x.fillStyle = '#3d4b5c'; x.fillRect(0, 0, w, h);
      for (let i = 0; i < 16; i++) { x.fillStyle = i % 2 ? '#34414f' : '#465566'; x.fillRect(0, i * 32, w, 28); }
      noise(x, w, h, 0.08, 8000, 2);
      x.fillStyle = '#23303d'; for (let i = 0; i <= 512; i += 128) x.fillRect(i - 3, 0, 6, h);
    });
    this.mFloor = new T.MeshStandardMaterial({ map: tex(floor, [2, 8]), roughness: 0.7, metalness: 0.2 });
    // grimy riveted plate (engine room)
    const plateC = cnv(512, 512, (x, w, h) => {
      x.fillStyle = '#9a9690'; x.fillRect(0, 0, w, h);
      noise(x, w, h, 0.12, 20000, 2);
      for (let i = 0; i < 40; i++) { const g = x.createLinearGradient(0, 0, 0, h); const px = rnd() * w; g.addColorStop(0, 'rgba(90,50,20,0)'); g.addColorStop(rnd(), 'rgba(110,60,25,.35)'); g.addColorStop(1, 'rgba(60,30,10,0)'); x.fillStyle = g; x.fillRect(px, 0, 4 + rnd() * 14, h); }
      for (let i = 0; i < 18; i++) { x.fillStyle = `rgba(${80 + rnd() * 50},${40 + rnd() * 20},15,${0.15 + rnd() * 0.25})`; x.beginPath(); x.ellipse(rnd() * w, rnd() * h, 10 + rnd() * 60, 6 + rnd() * 40, rnd() * 3, 0, 7); x.fill(); }
      x.strokeStyle = 'rgba(40,35,30,.9)'; x.lineWidth = 5; x.strokeRect(0, 0, w, h); x.beginPath(); x.moveTo(0, h / 2); x.lineTo(w, h / 2); x.stroke();
      for (let i = 12; i < w; i += 32) for (const yy of [12, h / 2 - 12, h / 2 + 12, h - 12]) { x.fillStyle = '#5b5650'; x.beginPath(); x.arc(i, yy, 5, 0, 7); x.fill(); x.fillStyle = 'rgba(255,255,255,.25)'; x.beginPath(); x.arc(i - 1.5, yy - 1.5, 2, 0, 7); x.fill(); }
    });
    this.plateTex = tex(plateC, [8, 2]);
    this.mWall = new T.MeshStandardMaterial({ map: this.plateTex, roughness: 0.75, metalness: 0.35, bumpMap: this.plateTex, bumpScale: 0.6 });
    const steel = cnv(256, 256, (x, w, h) => { x.fillStyle = '#8c9094'; x.fillRect(0, 0, w, h); for (let i = 0; i < 300; i++) { x.fillStyle = `rgba(255,255,255,${rnd() * 0.06})`; x.fillRect(0, rnd() * h, w, 1); } noise(x, w, h, 0.1, 3000, 2); for (let i = 0; i < 8; i++) { x.fillStyle = `rgba(110,60,20,${rnd() * 0.3})`; x.beginPath(); x.arc(rnd() * w, rnd() * h, 6 + rnd() * 20, 0, 7); x.fill(); } });
    this.mSteel = new T.MeshStandardMaterial({ map: tex(steel, [2, 1]), color: 0xb8b8b8, roughness: 0.42, metalness: 0.85 });
    this.mDark = new T.MeshStandardMaterial({ map: tex(steel, [2, 1]), color: 0x3a3836, roughness: 0.6, metalness: 0.7 });
    this.mRust = new T.MeshStandardMaterial({ map: this.plateTex, color: 0x8a5a3a, roughness: 0.85, metalness: 0.4 });
    this.mRed = new T.MeshStandardMaterial({ color: 0x9a2418, roughness: 0.5, metalness: 0.4 });
    this.mBrass = new T.MeshStandardMaterial({ color: 0xc19a4b, roughness: 0.35, metalness: 0.9 });
    this.mCopper = new T.MeshStandardMaterial({ color: 0xb86f45, roughness: 0.4, metalness: 0.9 });
    const lag = cnv(256, 128, (x, w, h) => { x.fillStyle = '#c9c4b8'; x.fillRect(0, 0, w, h); for (let i = 0; i < w; i += 16) { x.fillStyle = 'rgba(0,0,0,.18)'; x.fillRect(i, 0, 2, h); } noise(x, w, h, 0.15, 3000, 2); for (let i = 0; i < 6; i++) { x.fillStyle = 'rgba(70,40,20,.3)'; x.fillRect(rnd() * w, 0, 10 + rnd() * 30, h); } });
    this.mLag = new T.MeshStandardMaterial({ map: tex(lag, [6, 1]), roughness: 0.9, metalness: 0.1 });
    const bark = cnv(256, 256, (x, w, h) => { x.fillStyle = '#4a3322'; x.fillRect(0, 0, w, h); for (let i = 0; i < 90; i++) { x.strokeStyle = `rgba(${20 + rnd() * 40},${12 + rnd() * 20},8,.8)`; x.lineWidth = 1 + rnd() * 4; x.beginPath(); const px = rnd() * w; x.moveTo(px, 0); x.bezierCurveTo(px + rnd() * 20 - 10, h / 3, px + rnd() * 20 - 10, 2 * h / 3, px, h); x.stroke(); } noise(x, w, h, 0.2, 3000, 2); });
    this.mBark = new T.MeshStandardMaterial({ map: tex(bark), roughness: 0.95 });
    const endg = cnv(128, 128, (x, w, h) => { x.fillStyle = '#c99a62'; x.fillRect(0, 0, w, h); for (let r = 4; r < 64; r += 5 + rnd() * 3) { x.strokeStyle = 'rgba(120,80,40,.6)'; x.lineWidth = 1.5; x.beginPath(); x.arc(64, 64, r, 0, 7); x.stroke(); } x.strokeStyle = '#4a3322'; x.lineWidth = 8; x.beginPath(); x.arc(64, 64, 60, 0, 7); x.stroke(); });
    this.mEnd = new T.MeshStandardMaterial({ map: tex(endg), roughness: 0.9 });
    const split = cnv(128, 128, (x, w, h) => { x.fillStyle = '#c49562'; x.fillRect(0, 0, w, h); for (let i = 0; i < 40; i++) { x.fillStyle = `rgba(110,70,35,${rnd() * 0.5})`; x.fillRect(0, rnd() * h, w, 1 + rnd() * 2); } });
    this.mSplit = new T.MeshStandardMaterial({ map: tex(split), roughness: 0.9 });
    this.mCoal = new T.MeshStandardMaterial({ color: 0x171514, roughness: 0.55, metalness: 0.3, flatShading: true });
    this.mWood = new T.MeshStandardMaterial({ color: 0x6b4a2e, roughness: 0.8 });
    this.mGlass = new T.MeshPhysicalMaterial({ color: 0x223344, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.18 });
    this.mGlow = (c) => new T.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.6, blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide });
  }

  label(text, sub = '', w = 512, col = '#9fe0ff') {
    const T = this.T;
    const c = cnv(w, 160, (x) => {
      x.fillStyle = 'rgba(0,20,30,.55)'; x.fillRect(0, 0, w, 160);
      x.strokeStyle = col; x.lineWidth = 3; x.strokeRect(2, 2, w - 4, 156);
      x.fillStyle = col; x.font = 'bold 42px monospace'; x.fillText(text, 18, 58);
      x.fillStyle = '#d6eef6'; x.font = '22px monospace';
      const words = sub.split(' '); let line = '', y = 98;
      for (const wd of words) { if ((line + wd).length > 38) { x.fillText(line, 18, y); y += 28; line = ''; } line += wd + ' '; }
      x.fillText(line, 18, y);
    });
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace;
    const s = new T.Sprite(new T.SpriteMaterial({ map: t, transparent: true, depthWrite: false }));
    s.scale.set(1.1, 1.1 * 160 / w, 1);
    return s;
  }

  // ------------------------------------------------------------------------------------ world: space
  buildSpace() {
    const T = this.T;
    const g = new T.BufferGeometry(), n = 2500, p = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { const u = rnd() * 2 - 1, a = rnd() * 6.283, s = Math.sqrt(1 - u * u); p.set([s * Math.cos(a) * 1800, u * 1800, s * Math.sin(a) * 1800], i * 3); }
    g.setAttribute('position', new T.BufferAttribute(p, 3));
    this.stars = new T.Points(g, new T.PointsMaterial({ color: 0xffffff, size: 1.4, sizeAttenuation: false, fog: false }));
    this.scene.add(this.stars);
    const pc = cnv(1024, 512, (x, w, h) => {
      x.fillStyle = '#163a63'; x.fillRect(0, 0, w, h);
      x.filter = 'blur(4px)';
      for (let i = 0; i < 60; i++) { x.fillStyle = ['#4b6a35', '#5d7140', '#6e6a45', '#3f5f31'][i % 4]; x.beginPath(); x.ellipse(rnd() * w, 60 + rnd() * (h - 120), 20 + rnd() * 70, 12 + rnd() * 40, rnd() * 3, 0, 7); x.fill(); }
      x.filter = 'none';
      for (let i = 0; i < 400; i++) { x.fillStyle = `rgba(255,255,255,${0.1 + rnd() * 0.2})`; x.beginPath(); x.ellipse(rnd() * w, rnd() * h, 8 + rnd() * 30, 2 + rnd() * 6, 0, 0, 7); x.fill(); }
    });
    const pt = new T.CanvasTexture(pc); pt.colorSpace = T.SRGBColorSpace;
    this.planet = new T.Mesh(new T.SphereGeometry(700, 64, 32), new T.MeshStandardMaterial({ map: pt, roughness: 1, fog: false }));
    this.planet.position.set(-1200, -500, 900);
    this.scene.add(this.planet);
    this.sun = new T.DirectionalLight(0xfff2e0, 1.6); this.sun.position.set(-1, 0.4, 0.2);
    this.scene.add(this.sun);
  }

  // ------------------------------------------------------------------------------------ world: hallway (station module)
  buildHallway() {
    const T = this.T, S = this.scene;
    const hw = new T.Group(); this.hall = hw; S.add(hw);
    const W = 3.2, H = 2.8, L = 24;
    const flo = new T.Mesh(new T.PlaneGeometry(W, L), this.mFloor); flo.rotation.x = -Math.PI / 2; flo.position.set(0, 0, L / 2); flo.receiveShadow = true; hw.add(flo);
    const ceil = new T.Mesh(new T.PlaneGeometry(W, L), this.mPanel); ceil.rotation.x = Math.PI / 2; ceil.position.set(0, H, L / 2); hw.add(ceil);
    // walls built from 1.5 m segments; some are windows
    const seg = 1.5;
    for (const side of [-1, 1]) {
      for (let z = 0; z < L; z += seg) {
        const window_ = side === -1 && (Math.abs(z - 9) < 0.1 || Math.abs(z - 15) < 0.1);
        const grp = new T.Group(); grp.position.set(side * W / 2, 0, z + seg / 2); grp.rotation.y = -side * Math.PI / 2; hw.add(grp);
        if (window_) {
          const lo = new T.Mesh(new T.PlaneGeometry(seg, 0.9), this.mPanel); lo.position.y = 0.45; grp.add(lo);
          const hi = new T.Mesh(new T.PlaneGeometry(seg, 0.6), this.mPanel); hi.position.y = H - 0.3; grp.add(hi);
          const gl = new T.Mesh(new T.PlaneGeometry(seg - 0.2, H - 1.5), this.mGlass); gl.position.set(0, 0.9 + (H - 1.5) / 2, 0.02); grp.add(gl);
          const fr = new T.Mesh(new T.BoxGeometry(seg, 0.08, 0.12), this.mSteel); fr.position.set(0, 0.9, 0.04); grp.add(fr);
          const fr2 = fr.clone(); fr2.position.y = H - 0.6; grp.add(fr2);
        } else {
          const p = new T.Mesh(new T.PlaneGeometry(seg, H), this.mPanel); p.position.y = H / 2; p.receiveShadow = true; grp.add(p);
          // rack hardware
          if (rnd() < 0.7) {
            const box = new T.Mesh(new T.BoxGeometry(0.5 + rnd() * 0.5, 0.3 + rnd() * 0.5, 0.12), this.mPanel); box.position.set(rnd() * 0.6 - 0.3, 1.4 + rnd() * 0.8, 0.06); grp.add(box);
          }
          const rail = new T.Mesh(new T.CylinderGeometry(0.02, 0.02, seg * 0.8, 8), new T.MeshStandardMaterial({ color: 0x2a5ea8, roughness: 0.4 })); rail.rotation.z = Math.PI / 2; rail.position.set(0, 1.05, 0.1); grp.add(rail);
        }
        const trim = new T.Mesh(new T.BoxGeometry(seg, 0.12, 0.06), new T.MeshStandardMaterial({ color: 0x29507f, roughness: 0.5 })); trim.position.set(0, 0.06, 0.03); grp.add(trim);
      }
    }
    // ceiling light strips
    for (let z = 2; z < L; z += 3) {
      const lp = new T.Mesh(new T.BoxGeometry(1.4, 0.04, 0.5), new T.MeshStandardMaterial({ color: 0xffffff, emissive: 0xeaf4ff, emissiveIntensity: 2.2 })); lp.position.set(0, H - 0.02, z); hw.add(lp);
    }
    this.hallLights = [];
    for (const z of [4, 11, 18]) { const l = new T.PointLight(0xe8f2ff, 9, 14, 1.6); l.position.set(0, H - 0.3, z); hw.add(l); this.hallLights.push(l); }
    const hemi = new T.HemisphereLight(0xdfe8f0, 0x404650, 0.7); hw.add(hemi); this.hallHemi = hemi;
    // back wall
    const back = new T.Mesh(new T.PlaneGeometry(W, H), this.mPanel); back.position.set(0, H / 2, 0); hw.add(back);
    // briefing screen on the back wall
    const sc = cnv(512, 300, (x, w, h) => {
      x.fillStyle = '#06121c'; x.fillRect(0, 0, w, h); x.strokeStyle = '#7fd0ff'; x.lineWidth = 4; x.strokeRect(4, 4, w - 8, h - 8);
      x.fillStyle = '#7fd0ff'; x.font = 'bold 30px monospace'; x.fillText('ASSEMBLY ORDER 0047', 24, 50);
      x.fillStyle = '#cfeaf6'; x.font = '20px monospace';
      ['Turbopump for vehicle TC-1.', 'Carry each part into the ship', 'and set it in its glowing slot.', '', 'FURNACE  FLOW VALVE  REGULATOR', 'TURBINE  FUEL PUMP'].forEach((t, i) => x.fillText(t, 24, 96 + i * 30));
    });
    const st = new T.CanvasTexture(sc); st.colorSpace = T.SRGBColorSpace;
    const scr = new T.Mesh(new T.PlaneGeometry(1.4, 0.82), new T.MeshBasicMaterial({ map: st })); scr.position.set(0, 1.6, 0.02); hw.add(scr);
    // end wall with round hatch frame
    const shape = new T.Shape(); shape.moveTo(-W / 2, 0); shape.lineTo(W / 2, 0); shape.lineTo(W / 2, H); shape.lineTo(-W / 2, H); shape.lineTo(-W / 2, 0);
    const hole = new T.Path(); hole.absarc(0, 1.15, 0.75, 0, Math.PI * 2, true); shape.holes.push(hole);
    const endW = new T.Mesh(new T.ShapeGeometry(shape, 48), this.mPanel); endW.material = this.mPanel.clone(); endW.material.side = T.DoubleSide; endW.position.set(0, 0, L); hw.add(endW);
    const ring = new T.Mesh(new T.TorusGeometry(0.78, 0.07, 16, 64), this.mSteel); ring.position.set(0, 1.15, L); hw.add(ring);
    const tun = new T.Mesh(new T.CylinderGeometry(0.78, 0.78, 1.0, 48, 1, true), this.mSteel.clone()); tun.material.side = T.BackSide; tun.rotation.x = Math.PI / 2; tun.position.set(0, 1.15, L + 0.5); hw.add(tun);
    const tf = new T.Mesh(new T.BoxGeometry(1.1, 0.4, 1.0), this.mFloor); tf.position.set(0, 0.2, L + 0.5); hw.add(tf);
    const sign = this.label('TC-1 ENGINE ROOM', 'Install the turbopump here', 512, '#ffb070'); sign.position.set(0, 2.25, L - 0.05); sign.scale.multiplyScalar(1.2); hw.add(sign);
    // hatch door (closes at the end of assembly)
    const door = new T.Group();
    const dd = new T.Mesh(new T.CylinderGeometry(0.76, 0.76, 0.1, 48), this.mDark); dd.rotation.x = Math.PI / 2; door.add(dd);
    const hwheel = new T.Mesh(new T.TorusGeometry(0.25, 0.03, 8, 24), this.mRed); hwheel.position.z = -0.08; door.add(hwheel);
    door.position.set(0, 1.15, L + 0.05); door.visible = false; hw.add(door);
    this.hatch = door;
  }

  // ------------------------------------------------------------------------------------ world: round engine room
  buildRoom() {
    const T = this.T, S = this.scene;
    const room = new T.Group(); this.room = room; S.add(room);
    room.position.set(C_ROOM.x, 0, C_ROOM.z);
    const H = 3.2;
    // wall: cylinder with an opening for the hatch (thetaStart avoids the hatch sector)
    const gap = 30 * DEG;
    const wallG = new T.CylinderGeometry(R_ROOM, R_ROOM, H, 72, 1, true, Math.PI + gap / 2 - Math.PI / 2 - Math.PI / 2, Math.PI * 2 - gap);
    // three's cylinder: theta measured from +z toward +x; hatch is at theta = 180deg
    const wall = new T.Mesh(new T.CylinderGeometry(R_ROOM, R_ROOM, H, 72, 1, true, Math.PI + gap / 2, Math.PI * 2 - gap), this.mWall);
    wall.material = this.mWall.clone(); wall.material.side = T.BackSide; wall.position.y = H / 2; wall.receiveShadow = true; room.add(wall);
    void wallG;
    // hatch sector above/below the door
    const sect = (y0, y1) => { const m = new T.Mesh(new T.CylinderGeometry(R_ROOM, R_ROOM, y1 - y0, 12, 1, true, Math.PI - gap / 2, gap), wall.material); m.position.y = (y0 + y1) / 2; room.add(m); };
    sect(1.95, H); sect(0, 0.35);
    const fl = new T.Mesh(new T.CircleGeometry(R_ROOM, 72), this.mFloorRoom || this.mWall); fl.material = this.mWall.clone(); fl.material.map = this.plateTex.clone(); fl.material.map.repeat.set(3, 3); fl.material.map.needsUpdate = true;
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; room.add(fl); this.roomFloor = fl;
    const grate = new T.Mesh(new T.RingGeometry(0.0, 1.2, 48), new T.MeshStandardMaterial({ color: 0x2a2826, roughness: 0.8, metalness: 0.6 })); grate.rotation.x = -Math.PI / 2; grate.position.y = 0.005; room.add(grate);
    const ceMat = this.mWall.clone(); ceMat.map = this.plateTex.clone(); ceMat.map.repeat.set(3, 3); ceMat.map.needsUpdate = true;
    const ce = new T.Mesh(new T.CircleGeometry(R_ROOM, 72), ceMat); ce.rotation.x = Math.PI / 2; ce.position.y = H; room.add(ce);
    // ribs
    for (let a = 0; a < 360; a += 30) {
      if (Math.abs(a - 180) < 20) continue;
      const rib = new T.Mesh(new T.BoxGeometry(0.12, H, 0.1), this.mDark); const p = polar(a, R_ROOM - 0.04);
      rib.position.set(p.x - C_ROOM.x, H / 2, p.z - C_ROOM.z); rib.rotation.y = a * DEG; room.add(rib);
      const cr = new T.Mesh(new T.BoxGeometry(0.1, 0.1, R_ROOM * 0.9), this.mDark); const q = polar(a, R_ROOM / 2);
      cr.position.set(q.x - C_ROOM.x, H - 0.06, q.z - C_ROOM.z); cr.rotation.y = a * DEG; room.add(cr);
    }
    const kick = new T.Mesh(new T.TorusGeometry(R_ROOM - 0.05, 0.05, 6, 72), this.mDark); kick.rotation.x = Math.PI / 2; kick.position.y = 0.1; room.add(kick);
    // caged bulb (Iron Lung style)
    const bulbG = new T.Group(); bulbG.position.set(0, H - 0.35, 0); room.add(bulbG);
    const bulb = new T.Mesh(new T.SphereGeometry(0.08, 16, 12), new T.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffe2b0, emissiveIntensity: 3 })); bulbG.add(bulb);
    for (let i = 0; i < 6; i++) { const w = new T.Mesh(new T.TorusGeometry(0.13, 0.006, 4, 24, Math.PI), this.mDark); w.rotation.y = i * Math.PI / 6; w.rotation.z = Math.PI; bulbG.add(w); }
    const cap = new T.Mesh(new T.CylinderGeometry(0.07, 0.1, 0.1, 16), this.mDark); cap.position.y = 0.14; bulbG.add(cap);
    const cord = new T.Mesh(new T.CylinderGeometry(0.008, 0.008, 0.25, 6), this.mDark); cord.position.y = 0.3; bulbG.add(cord);
    this.bulb = bulb; this.bulbG = bulbG;
    this.bulbLight = new T.PointLight(0xffe0b0, 6, 9, 1.5); this.bulbLight.position.set(0, H - 0.45, 0); this.bulbLight.castShadow = true;
    this.bulbLight.shadow.mapSize.set(512, 512); this.bulbLight.shadow.bias = -0.002; room.add(this.bulbLight);
    this.roomWhite = new T.PointLight(0xf0f6ff, 10, 10, 1.4); this.roomWhite.position.set(0, H - 0.5, 0.6); room.add(this.roomWhite);
    this.roomAmb = new T.HemisphereLight(0xffd6a8, 0x301810, 0.0); room.add(this.roomAmb);
    this.alarm = new T.PointLight(0xff2010, 0, 8, 1.5); this.alarm.position.set(0, H - 0.3, -1.5); room.add(this.alarm);
    const beacon = new T.Mesh(new T.CylinderGeometry(0.08, 0.1, 0.14, 12), new T.MeshStandardMaterial({ color: 0x550000, emissive: 0xff1a0a, emissiveIntensity: 0.0, transparent: true, opacity: 0.9 }));
    const bp = polar(180, R_ROOM - 0.15, 2.3); beacon.position.set(bp.x - C_ROOM.x, bp.y, bp.z - C_ROOM.z); room.add(beacon); this.beacon = beacon;
    // porthole over the console
    const pp = polar(0, R_ROOM - 0.02, 2.12);
    const porth = new T.Group(); porth.position.set(pp.x - C_ROOM.x, pp.y, pp.z - C_ROOM.z); porth.rotation.y = Math.PI; room.add(porth);
    this.portU = { t: { value: 0 }, launch: { value: 0 }, landP: { value: 0 }, skyc: { value: new T.Color(0x000000) }, gnd: { value: new T.Color(0x000000) } };
    const pw = new T.Mesh(new T.CircleGeometry(0.34, 48), new T.ShaderMaterial({
      uniforms: this.portU,
      vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
      fragmentShader: `uniform float t; uniform float launch; uniform float landP; uniform vec3 skyc; uniform vec3 gnd; varying vec2 vUv;
        float h(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }
        void main(){ vec2 p = vUv; float l = launch;
          vec3 skyDay = mix(vec3(0.55,0.72,0.95), vec3(0.18,0.35,0.7), p.y);
          vec3 space = vec3(0.0);
          vec2 g = floor((p + vec2(0.0, t*0.02*l*l)) * 90.0); float st = step(0.985, h(g));
          vec3 c = mix(vec3(0.03,0.03,0.05) + st, skyDay, smoothstep(0.0,0.25,l) * (1.0 - smoothstep(0.55,0.95,l)));
          c = mix(c, space + st, smoothstep(0.85,1.0,l));
          vec3 sky2 = mix(skyc*1.3, skyc*0.7, p.y) + st * (1.0 - landP);
          c = mix(c, sky2, smoothstep(0.0, 0.35, landP));
          float hz = landP * 0.75 - 0.15 + 0.03*sin(p.x*20.0);
          c = mix(c, gnd * (0.6 + 0.4*p.y), step(p.y, hz) * step(0.05, landP));
          float fl = smoothstep(0.02,0.15,l) * (1.0 - smoothstep(0.6, 0.9, l)) * smoothstep(0.7, 0.0, p.y) * (0.6+0.4*sin(t*40.0));
          c += vec3(1.0,0.55,0.2) * fl;
          gl_FragColor = vec4(c, 1.0); }`,
    }));
    pw.position.z = 0.01; porth.add(pw);
    const pr = new T.Mesh(new T.TorusGeometry(0.36, 0.05, 12, 48), this.mBrass); porth.add(pr);
    for (let i = 0; i < 12; i++) { const b = new T.Mesh(new T.SphereGeometry(0.018, 8, 6), this.mBrass); b.position.set(Math.cos(i / 12 * 6.283) * 0.43, Math.sin(i / 12 * 6.283) * 0.43, 0); porth.add(b); }
    // room hatch door (inside)
    const hd = new T.Group(); const hp = polar(180, R_ROOM - 0.02, 1.15); hd.position.set(hp.x - C_ROOM.x, hp.y, hp.z - C_ROOM.z); room.add(hd);
    const hdr = new T.Mesh(new T.TorusGeometry(0.8, 0.07, 12, 48), this.mSteel); hd.add(hdr);
    this.innerDoor = new T.Mesh(new T.CircleGeometry(0.78, 48), new T.MeshStandardMaterial({ color: 0x3b3a38, roughness: 0.6, metalness: 0.7, side: T.DoubleSide }));
    this.innerDoor.visible = false; hd.add(this.innerDoor);
    const gapW = 2 * R_ROOM * Math.sin(16 * DEG);
    this.hatchPlate = new T.Mesh(new T.PlaneGeometry(gapW + 0.1, 2.0), this.mDark.clone()); this.hatchPlate.material.side = T.DoubleSide;
    this.hatchPlate.position.set(0, 1.15 - 1.15 + 1.0 - 0.0, (R_ROOM * Math.cos(16 * DEG) - R_ROOM) - 0.0); this.hatchPlate.position.y = -0.15; this.hatchPlate.visible = false; hd.add(this.hatchPlate);
    this.innerDoor.position.z = R_ROOM * Math.cos(16 * DEG) - R_ROOM + 0.03;
    this.hatchLight = new T.PointLight(0xffe0c0, 0, 8, 1.4); this.hatchLight.position.set(0, 0, 0.8); hd.add(this.hatchLight);
    const iw = new T.Mesh(new T.TorusGeometry(0.25, 0.035, 8, 24), this.mRed); iw.position.z = 0.04; this.innerDoor.add(iw);
    // seat in the centre
    const seat = new T.Group(); room.add(seat);
    const base = new T.Mesh(new T.CylinderGeometry(0.06, 0.25, 0.45, 16), this.mDark); base.position.y = 0.22; seat.add(base);
    const cush = new T.Mesh(new T.BoxGeometry(0.55, 0.1, 0.5), new T.MeshStandardMaterial({ color: 0x2b2420, roughness: 0.9 })); cush.position.y = 0.5; seat.add(cush);
    this.seat = seat;
    this.seatGlow = new T.Mesh(new T.RingGeometry(0.4, 0.55, 48), this.mGlow(0xffb070)); this.seatGlow.rotation.x = -Math.PI / 2; this.seatGlow.position.y = 0.02; this.seatGlow.visible = false; room.add(this.seatGlow);
  }

  // place an object at angle a in the room, facing the centre
  atAngle(obj, a, r, y = 0) {
    const p = polar(a, r, y); obj.position.set(p.x, p.y, p.z); obj.rotation.y = a * DEG; return obj;
  }

  // ------------------------------------------------------------------------------------ fixtures (console, coal, wood)
  buildFixtures() {
    const T = this.T, S = this.scene;
    this.inter = [];
    const reg = (mesh, kind, extra = {}) => { mesh.userData = { kind, ...extra }; this.inter.push(mesh); return mesh; };
    this.reg = reg;
    // ---- console
    const con = new T.Group(); this.atAngle(con, LAYOUT.console, 2.45); S.add(con);
    const desk = new T.Mesh(new T.BoxGeometry(1.5, 0.9, 0.55), this.mDark); desk.position.set(0, 0.45, 0.1); desk.castShadow = true; con.add(desk);
    const top = new T.Mesh(new T.BoxGeometry(1.55, 0.06, 0.75), this.mRust); top.position.set(0, 0.92, 0); top.rotation.x = -0.25; con.add(top);
    const crtBox = new T.Mesh(new T.BoxGeometry(0.62, 0.48, 0.45), new T.MeshStandardMaterial({ color: 0x3a3732, roughness: 0.7 })); crtBox.position.set(0, 1.25, 0.18); con.add(crtBox);
    this.crtC = cnv(512, 384, () => { });
    this.crtTex = new T.CanvasTexture(this.crtC); this.crtTex.colorSpace = T.SRGBColorSpace;
    const crt = new T.Mesh(new T.PlaneGeometry(0.52, 0.39), new T.MeshBasicMaterial({ map: this.crtTex, toneMapped: false })); crt.position.set(0, 1.25, -0.045); crt.rotation.y = Math.PI; con.add(crt);
    crt.rotation.y = 0; crt.position.z = -0.051; crt.rotation.y = Math.PI;
    // crt must face the centre: group faces centre already (rotation y = a + pi) so local -z points to centre
    crt.rotation.y = Math.PI; crt.position.z = -0.051;
    this.crt = crt;
    this.crtLight = new T.PointLight(0x7dff9a, 0.8, 2.5, 2); this.crtLight.position.set(0, 1.25, -0.4); con.add(this.crtLight);
    // analog gauges
    this.gauges = {};
    const gauge = (key, x, y, label, red) => {
      const g = new T.Group(); g.position.set(x, y, -0.02); con.add(g);
      const face = cnv(256, 256, (c) => {
        c.fillStyle = '#e8e0cc'; c.beginPath(); c.arc(128, 128, 124, 0, 7); c.fill();
        c.strokeStyle = '#222'; c.lineWidth = 3;
        for (let i = 0; i <= 10; i++) { const a = (-225 + 27 * i) * DEG; c.beginPath(); c.moveTo(128 + Math.cos(a) * 100, 128 + Math.sin(a) * 100); c.lineTo(128 + Math.cos(a) * 116, 128 + Math.sin(a) * 116); c.stroke(); }
        if (red) { c.strokeStyle = '#c0261a'; c.lineWidth = 12; c.beginPath(); c.arc(128, 128, 108, (-225 + 270 * red[0]) * DEG, (-225 + 270 * red[1]) * DEG); c.stroke(); }
        c.fillStyle = '#222'; c.font = 'bold 24px monospace'; c.textAlign = 'center'; c.fillText(label, 128, 190);
        c.fillStyle = 'rgba(120,80,40,.25)'; for (let i = 0; i < 20; i++) { c.beginPath(); c.arc(rnd() * 256, rnd() * 256, rnd() * 18, 0, 7); c.fill(); }
      });
      const ft = new T.CanvasTexture(face); ft.colorSpace = T.SRGBColorSpace;
      const f = new T.Mesh(new T.CircleGeometry(0.11, 32), new T.MeshStandardMaterial({ map: ft, roughness: 0.6 })); f.rotation.y = Math.PI; g.add(f);
      const rim = new T.Mesh(new T.TorusGeometry(0.115, 0.014, 8, 32), this.mBrass); g.add(rim);
      const nd = new T.Mesh(new T.BoxGeometry(0.008, 0.09, 0.004), new T.MeshStandardMaterial({ color: 0x8a0a0a })); nd.geometry.translate(0, 0.04, 0);
      const piv = new T.Group(); piv.position.z = -0.008; piv.add(nd); g.add(piv);
      this.gauges[key] = { piv, v: 0 };
    };
    gauge('T1', 0.55, 1.42, 'T1 · BLADE', [0.75, 1]);
    gauge('W', -0.55, 1.42, 'POWER %', [0.85, 1]);
    gauge('P', 0.55, 1.12, 'P1 bar', null);
    gauge('M', -0.55, 1.12, 'FLOW kg/s', null);
    // launch lever
    const lev = new T.Group(); lev.position.set(-0.45, 0.98, -0.12); con.add(lev);
    const lb = new T.Mesh(new T.BoxGeometry(0.16, 0.06, 0.2), this.mDark); lev.add(lb);
    const arm = new T.Group(); lev.add(arm);
    const rod = new T.Mesh(new T.CylinderGeometry(0.015, 0.015, 0.32, 8), this.mSteel); rod.position.y = 0.16; arm.add(rod);
    const knob = new T.Mesh(new T.SphereGeometry(0.045, 16, 12), this.mRed); knob.position.y = 0.33; arm.add(knob);
    arm.rotation.x = 0.5;
    this.lever = arm;
    const lhit = new T.Mesh(new T.BoxGeometry(0.2, 0.45, 0.2), new T.MeshBasicMaterial({ visible: false })); lhit.position.y = 0.2; lev.add(lhit);
    reg(lhit, 'lever');
    const ltag = this.label('LAUNCH', 'pull when the pump is at power', 512, '#ff7a2e'); ltag.scale.multiplyScalar(0.3); ltag.position.set(-0.45, 0.88, -0.25); con.add(ltag);
    this.console = con;
    // ---- graph monitor on the wall (click to zoom in)
    { const mg = new T.Group(); this.atAngle(mg, 25, R_ROOM - 0.3, 1.72); S.add(mg);
      const W = 0.92, H = 0.575;
      const frame = new T.Mesh(new T.BoxGeometry(W + 0.08, H + 0.08, 0.08), new T.MeshStandardMaterial({ color: 0x2a2826, roughness: 0.6, metalness: 0.5 })); frame.position.z = 0.04; mg.add(frame);
      this.graphC = cnv(1280, 800, () => { }); this.graphTex = new T.CanvasTexture(this.graphC); this.graphTex.colorSpace = T.SRGBColorSpace; this.graphTex.anisotropy = 8;
      const scr = new T.Mesh(new T.PlaneGeometry(W, H), new T.MeshBasicMaterial({ map: this.graphTex, color: new T.Color(1.15, 1.15, 1.15) })); scr.rotation.y = Math.PI; scr.position.z = -0.001; mg.add(scr);
      for (const [bx, by] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) { const b = new T.Mesh(new T.CylinderGeometry(0.012, 0.012, 0.02, 8), this.mBrass); b.rotation.x = Math.PI / 2; b.position.set(bx * (W / 2 + 0.025), by * (H / 2 + 0.025), -0.005); mg.add(b); }
      const arm = new T.Mesh(new T.BoxGeometry(0.06, 0.06, 0.1), this.mDark); arm.position.set(0, -H / 2 - 0.06, 0.05); mg.add(arm);
      reg(scr, 'monitor'); this.monitor = scr; this.monitorG = mg; this.graphTab = 0; this.hist = []; }
    // ---- coal bunker + shovel
    const coal = new T.Group(); this.atAngle(coal, LAYOUT.coal, 2.4); S.add(coal);
    const bin = new T.Mesh(new T.BoxGeometry(0.9, 0.55, 0.65), this.mRust); bin.position.y = 0.275; bin.castShadow = true; bin.receiveShadow = true; coal.add(bin);
    const inner = new T.Mesh(new T.BoxGeometry(0.8, 0.05, 0.55), this.mCoal); inner.position.y = 0.53; coal.add(inner);
    const lumpG = new T.DodecahedronGeometry(0.05, 0);
    for (let i = 0; i < 70; i++) { const l = new T.Mesh(lumpG, this.mCoal); l.position.set(rnd() * 0.74 - 0.37, 0.55 + rnd() * 0.12 * (1 - Math.abs(rnd() - 0.5)), rnd() * 0.5 - 0.25); l.rotation.set(rnd() * 3, rnd() * 3, 0); l.scale.setScalar(0.6 + rnd() * 0.8); coal.add(l); }
    const ch = new T.Mesh(new T.BoxGeometry(0.85, 0.3, 0.6), new T.MeshBasicMaterial({ visible: false })); ch.position.y = 0.6; coal.add(ch); reg(ch, 'coal');
    const ct = this.label('COAL', 'shovel → furnace', 384, '#ffb070'); ct.scale.multiplyScalar(0.35); ct.position.set(0, 0.95, 0); coal.add(ct);
    this.coalBin = coal;
    // ---- wood pile + chopping block + axe
    const wood = new T.Group(); this.atAngle(wood, LAYOUT.wood, 2.45); S.add(wood);
    this.logGeo = new T.CylinderGeometry(0.085, 0.09, 0.5, 14);
    for (let i = 0; i < 9; i++) {
      const row = i < 4 ? 0 : i < 7 ? 1 : 2, col = row === 0 ? i : row === 1 ? i - 4 : i - 7;
      const lg = this.makeLog(); lg.rotation.z = Math.PI / 2; lg.position.set(-0.55 + col * 0.19 + row * 0.095, 0.09 + row * 0.16, 0.15); wood.add(lg);
    }
    const wh = new T.Mesh(new T.BoxGeometry(0.75, 0.5, 0.45), new T.MeshBasicMaterial({ visible: false })); wh.position.set(-0.35, 0.25, 0.15); wood.add(wh); reg(wh, 'logs');
    const block = new T.Mesh(new T.CylinderGeometry(0.26, 0.28, 0.45, 20), [this.mBark, this.mEnd, this.mEnd]); block.position.set(0.45, 0.225, -0.15); block.castShadow = true; wood.add(block);
    const bh = new T.Mesh(new T.CylinderGeometry(0.3, 0.3, 0.9, 12), new T.MeshBasicMaterial({ visible: false })); bh.position.set(0.45, 0.5, -0.15); wood.add(bh); reg(bh, 'block');
    this.blockTop = new T.Vector3(); this.blockLocal = new T.Vector3(0.45, 0.45, -0.15); this.woodGroup = wood;
    const wt = this.label('WOOD', 'log → block → axe', 384, '#ffb070'); wt.scale.multiplyScalar(0.35); wt.position.set(-0.3, 0.78, 0.15); wood.add(wt);
    // ---- tools
    this.items = [];
    this.axe = this.makeAxe(); this.axe.userData = { kind: 'item', item: 'axe', name: 'AXE' }; this.inter.push(this.axe); S.add(this.axe);
    this.shovel = this.makeShovel(); this.shovel.userData = { kind: 'item', item: 'shovel', name: 'SHOVEL' }; this.inter.push(this.shovel); S.add(this.shovel);
    this.resetTools();
  }

  resetTools() {
    const T = this.T;
    this.woodGroup.updateMatrixWorld(true);
    this.blockTop.copy(this.blockLocal).applyMatrix4(this.woodGroup.matrixWorld);
    // axe stuck in the block
    const side = new T.Vector3(Math.cos(LAYOUT.wood * DEG), 0, -Math.sin(LAYOUT.wood * DEG));
    this.axe.position.copy(this.blockTop).addScaledVector(side, 0.36).add(new T.Vector3(0, -0.08, 0));
    this.axe.rotation.set(0, LAYOUT.wood * DEG, 0); this.axe.rotateZ(0.35);
    this.axe.userData.free = false;
    const sp = polar(LAYOUT.coal + 19, 2.72, 0);
    this.shovel.position.set(sp.x, 0.6, sp.z); this.shovel.rotation.set(0, (LAYOUT.coal + 19) * DEG, 0); this.shovel.rotateX(-0.22);
    this.shovel.userData.phys = null; this.axe.userData.phys = null; this.shovel.userData.loaded = false;
    if (this.shovelCoal) this.shovelCoal.visible = false;
    for (const it of this.items) { this.scene.remove(it); this.inter.splice(this.inter.indexOf(it), 1); }
    this.items = [];
    this.blockLog = null;
  }

  makeLog() {
    const T = this.T;
    const lg = new T.Mesh(this.logGeo, [this.mBark, this.mEnd, this.mEnd]); lg.castShadow = true; lg.receiveShadow = true; return lg;
  }
  makeSplit() {
    const T = this.T;
    const g = new T.CylinderGeometry(0.085, 0.09, 0.48, 10, 1, false, 0, Math.PI);
    const m = new T.Mesh(g, [this.mBark, this.mEnd, this.mEnd]);
    const face = new T.Mesh(new T.PlaneGeometry(0.17, 0.48), this.mSplit); face.rotation.y = Math.PI / 2; m.add(face);
    m.castShadow = true; return m;
  }
  makeAxe() {
    const T = this.T, g = new T.Group();
    const handle = new T.Mesh(new T.CylinderGeometry(0.016, 0.02, 0.72, 10), this.mWood); handle.position.y = 0.0; g.add(handle);
    const headS = new T.Shape(); headS.moveTo(0, -0.04); headS.lineTo(0.16, -0.08); headS.quadraticCurveTo(0.2, 0, 0.16, 0.08); headS.lineTo(0, 0.04); headS.lineTo(-0.05, 0.03); headS.lineTo(-0.05, -0.03);
    const head = new T.Mesh(new T.ExtrudeGeometry(headS, { depth: 0.025, bevelEnabled: true, bevelSize: 0.004, bevelThickness: 0.004 }), this.mSteel); head.position.set(0, 0.3, -0.0125); g.add(head);
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }
  makeShovel() {
    const T = this.T, g = new T.Group();
    const handle = new T.Mesh(new T.CylinderGeometry(0.017, 0.02, 1.0, 10), this.mWood); g.add(handle);
    const grip = new T.Mesh(new T.TorusGeometry(0.05, 0.012, 6, 16), this.mWood); grip.position.y = 0.53; g.add(grip);
    const blade = new T.Mesh(new T.BoxGeometry(0.24, 0.3, 0.02), this.mDark); blade.position.set(0, -0.62, 0.02); blade.rotation.x = 0.25; g.add(blade);
    const lip = new T.Mesh(new T.BoxGeometry(0.24, 0.03, 0.08), this.mDark); lip.position.set(0, -0.48, -0.02); g.add(lip);
    const load = new T.Group(); for (let i = 0; i < 9; i++) { const l = new T.Mesh(new T.DodecahedronGeometry(0.035, 0), this.mCoal); l.position.set(rnd() * 0.18 - 0.09, -0.6 + rnd() * 0.12, 0.0 + rnd() * 0.02); load.add(l); }
    load.visible = false; g.add(load); this.shovelCoal = load;
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }

  // ------------------------------------------------------------------------------------ parts (built in the hallway, installed in the room)
  buildPartsAndSlots() {
    const T = this.T, S = this.scene;
    this.parts = {}; this.slots = {};
    const mk = {
      furnace: () => {
        const g = new T.Group();
        const pts = []; const prof = [[0.0, 0], [0.48, 0], [0.5, 0.08], [0.48, 0.12], [0.5, 0.55], [0.45, 0.85], [0.3, 1.1], [0.16, 1.2], [0.16, 1.62], [0.2, 1.64], [0.2, 1.74], [0.0, 1.74]];
        for (const [r, y] of prof) pts.push(new T.Vector2(r, y));
        const body = new T.Mesh(new T.LatheGeometry(pts, 40), this.mRust.clone()); body.material.color.set(0x7a6658); body.castShadow = true; body.receiveShadow = true; g.add(body);
        for (const y of [0.3, 0.7]) { const b = new T.Mesh(new T.TorusGeometry(0.5 - (y > 0.6 ? 0.03 : 0), 0.025, 8, 40), this.mDark); b.rotation.x = Math.PI / 2; b.position.y = y; g.add(b); }
        // mouth (faces local -z which points to the room centre)
        const mouthFrame = new T.Mesh(new T.BoxGeometry(0.5, 0.42, 0.16), this.mDark); mouthFrame.position.set(0, 0.42, -0.45); g.add(mouthFrame);
        const fireC = cnv(128, 128, (x) => {
          const gr = x.createRadialGradient(64, 110, 4, 64, 90, 90); gr.addColorStop(0, '#fff3c0'); gr.addColorStop(0.25, '#ffb040'); gr.addColorStop(0.6, '#b83a08'); gr.addColorStop(1, '#1a0500');
          x.fillStyle = gr; x.fillRect(0, 0, 128, 128);
          for (let i = 0; i < 26; i++) { x.fillStyle = `rgba(${10 + rnd() * 30},${5 + rnd() * 10},0,.95)`; x.beginPath(); x.ellipse(rnd() * 128, 112 + rnd() * 16, 6 + rnd() * 10, 4 + rnd() * 6, rnd() * 3, 0, 7); x.fill(); }
        });
        const fireTex = new T.CanvasTexture(fireC); fireTex.colorSpace = T.SRGBColorSpace;
        const fireMat = new T.MeshBasicMaterial({ map: fireTex, color: 0x220800 });
        const mouth = new T.Mesh(new T.PlaneGeometry(0.38, 0.3), fireMat); mouth.position.set(0, 0.42, -0.535); mouth.rotation.y = Math.PI; g.add(mouth);
        g.userData.fireMat = fireMat;
        const tray = new T.Mesh(new T.BoxGeometry(0.42, 0.04, 0.25), this.mDark); tray.position.set(0, 0.25, -0.62); g.add(tray);
        // door on a hinge
        const hinge = new T.Group(); hinge.position.set(0.21, 0.42, -0.54); g.add(hinge);
        const door = new T.Mesh(new T.BoxGeometry(0.42, 0.34, 0.03), this.mDark); door.position.set(-0.21, 0, 0); hinge.add(door);
        const handle = new T.Mesh(new T.CylinderGeometry(0.012, 0.012, 0.12, 8), this.mBrass); handle.rotation.x = Math.PI / 2; handle.position.set(-0.36, 0, -0.06); hinge.add(handle);
        g.userData.doorHinge = hinge; g.userData.door = door;
        // flames inside (sprites)
        const fl = new T.Group(); fl.position.set(0, 0.3, -0.56); g.add(fl);
        const fc = cnv(64, 128, (x) => { const gr = x.createRadialGradient(32, 90, 2, 32, 80, 60); gr.addColorStop(0, 'rgba(255,240,200,1)'); gr.addColorStop(0.3, 'rgba(255,150,40,.9)'); gr.addColorStop(1, 'rgba(255,60,0,0)'); x.fillStyle = gr; x.beginPath(); x.ellipse(32, 80, 26, 60, 0, 0, 7); x.fill(); });
        const ft = new T.CanvasTexture(fc);
        g.userData.flames = [];
        for (let i = 0; i < 8; i++) { const s = new T.Sprite(new T.SpriteMaterial({ map: ft, transparent: true, blending: T.AdditiveBlending, depthWrite: false })); s.position.set(rnd() * 0.24 - 0.12, 0.1, -rnd() * 0.02); s.scale.set(0.1, 0.18, 1); s.visible = false; fl.add(s); g.userData.flames.push(s); }
        const embers = new T.Mesh(new T.CircleGeometry(0.2, 16), new T.MeshBasicMaterial({ color: 0x000000 })); embers.rotation.x = -Math.PI / 2; embers.position.set(0, 0.27, -0.3); g.add(embers); g.userData.embers = embers;
        return g;
      },
      valve: (col) => {
        const g = new T.Group();
        const stand = new T.Mesh(new T.CylinderGeometry(0.09, 0.09, 1.1, 20), this.mSteel); stand.position.y = 0.55; stand.castShadow = true; g.add(stand);
        for (const y of [0.05, 1.08]) { const f = new T.Mesh(new T.CylinderGeometry(0.15, 0.15, 0.04, 20), this.mSteel); f.position.y = y; g.add(f); }
        const body = new T.Mesh(new T.SphereGeometry(0.16, 20, 14), this.mDark); body.position.y = 0.95; body.scale.set(1, 0.8, 1); g.add(body);
        const bonnet = new T.Mesh(new T.CylinderGeometry(0.06, 0.08, 0.28, 12), this.mDark); bonnet.rotation.x = Math.PI / 2; bonnet.position.set(0, 0.95, -0.22); g.add(bonnet);
        const wheel = new T.Group(); wheel.position.set(0, 0.95, -0.38); g.add(wheel);
        const rim = new T.Mesh(new T.TorusGeometry(0.2, 0.022, 10, 36), new T.MeshStandardMaterial({ color: col, roughness: 0.5, metalness: 0.3 })); wheel.add(rim);
        for (let i = 0; i < 5; i++) { const sp = new T.Mesh(new T.CylinderGeometry(0.012, 0.012, 0.4, 6), rim.material); sp.rotation.z = i * Math.PI / 5; wheel.add(sp); }
        const hub = new T.Mesh(new T.CylinderGeometry(0.04, 0.04, 0.05, 12), this.mBrass); hub.rotation.x = Math.PI / 2; wheel.add(hub);
        const knob = new T.Mesh(new T.CylinderGeometry(0.018, 0.018, 0.08, 8), this.mWood); knob.rotation.x = Math.PI / 2; knob.position.set(0.2, 0, -0.04); wheel.add(knob);
        g.userData.wheel = wheel;
        // tag
        const lockG = new T.Group(); lockG.visible = false; g.add(lockG);
        for (let i = 0; i < 7; i++) { const l = new T.Mesh(new T.TorusGeometry(0.03, 0.007, 6, 12), this.mSteel); l.position.set(-0.17 + i * 0.055, 0.95 - Math.sin(i / 6 * Math.PI) * 0.06, -0.4); l.rotation.y = i % 2 ? Math.PI / 2 : 0; lockG.add(l); }
        const pad = new T.Mesh(new T.BoxGeometry(0.07, 0.08, 0.03), this.mBrass); pad.position.set(0, 0.85, -0.42); lockG.add(pad);
        const tag = new T.Mesh(new T.PlaneGeometry(0.12, 0.07), new T.MeshStandardMaterial({ color: 0xc0261a, side: T.DoubleSide })); tag.position.set(0.05, 0.78, -0.42); lockG.add(tag);
        g.userData.lock = lockG;
        // small dial
        const dial = new T.Mesh(new T.CylinderGeometry(0.06, 0.06, 0.03, 20), new T.MeshStandardMaterial({ color: 0xe8e0cc })); dial.rotation.x = Math.PI / 2; dial.position.set(0.16, 1.18, -0.1); g.add(dial);
        return g;
      },
      turbine: () => {
        const g = new T.Group();
        const base = new T.Mesh(new T.BoxGeometry(0.8, 0.35, 0.6), this.mDark); base.position.y = 0.175; base.castShadow = true; g.add(base);
        const vol = new T.Mesh(new T.TorusGeometry(0.3, 0.13, 16, 40), this.mSteel); vol.position.set(0, 0.75, 0); vol.castShadow = true; g.add(vol);
        const disk = new T.Mesh(new T.CylinderGeometry(0.3, 0.3, 0.2, 40), this.mSteel); disk.rotation.x = Math.PI / 2; disk.position.set(0, 0.75, 0); g.add(disk);
        const inlet = new T.Mesh(new T.CylinderGeometry(0.08, 0.08, 0.45, 16), this.mSteel); inlet.position.set(0.28, 1.05, 0); inlet.rotation.z = 0.5; g.add(inlet);
        const ex = new T.Mesh(new T.CylinderGeometry(0.12, 0.09, 0.4, 16), this.mSteel); ex.position.set(0, 0.75, 0.3); ex.rotation.x = Math.PI / 2; g.add(ex);
        // spinning coupling disc visible on the side facing the centre
        const rotor = new T.Group(); rotor.position.set(0, 0.75, -0.13); g.add(rotor);
        const rd = new T.Mesh(new T.CylinderGeometry(0.2, 0.2, 0.03, 32), this.mBrass); rd.rotation.x = Math.PI / 2; rotor.add(rd);
        for (let i = 0; i < 4; i++) { const sp = new T.Mesh(new T.BoxGeometry(0.36, 0.035, 0.035), this.mDark); sp.rotation.z = i * Math.PI / 4; sp.position.z = -0.02; rotor.add(sp); }
        g.userData.rotor = rotor;
        for (let i = 0; i < 12; i++) { const b = new T.Mesh(new T.CylinderGeometry(0.012, 0.012, 0.03, 6), this.mBrass); const a = i / 12 * 6.283; b.rotation.x = Math.PI / 2; b.position.set(Math.cos(a) * 0.4, 0.75 + Math.sin(a) * 0.4, -0.06); g.add(b); }
        // tachometer
        const tc = new T.Mesh(new T.CylinderGeometry(0.07, 0.07, 0.03, 20), new T.MeshStandardMaterial({ color: 0xe8e0cc })); tc.rotation.x = Math.PI / 2; tc.position.set(0.3, 0.3, -0.31); g.add(tc);
        return g;
      },
      pump: () => {
        const g = new T.Group();
        const base = new T.Mesh(new T.BoxGeometry(0.7, 0.3, 0.5), this.mDark); base.position.y = 0.15; base.castShadow = true; g.add(base);
        const housing = new T.Mesh(new T.CylinderGeometry(0.24, 0.24, 0.42, 28), this.mRed); housing.rotation.z = Math.PI / 2; housing.position.y = 0.6; housing.castShadow = true; g.add(housing);
        for (let i = -3; i <= 3; i++) { const fin = new T.Mesh(new T.TorusGeometry(0.245, 0.012, 6, 28), this.mDark); fin.rotation.y = Math.PI / 2; fin.position.set(i * 0.055, 0.6, 0); g.add(fin); }
        const volute = new T.Mesh(new T.CylinderGeometry(0.28, 0.28, 0.14, 28), this.mSteel); volute.rotation.z = Math.PI / 2; volute.position.set(-0.28, 0.6, 0); g.add(volute);
        const outP = new T.Mesh(new T.CylinderGeometry(0.06, 0.06, 0.6, 12), this.mSteel); outP.position.set(-0.28, 0.6 - 0.3, 0.2); g.add(outP);
        const pul = new T.Group(); pul.position.set(0.26, 0.6, 0); g.add(pul);
        const pd = new T.Mesh(new T.CylinderGeometry(0.14, 0.14, 0.05, 24), this.mBrass); pd.rotation.z = Math.PI / 2; pul.add(pd);
        for (let i = 0; i < 3; i++) { const sp = new T.Mesh(new T.BoxGeometry(0.06, 0.24, 0.03), this.mDark); sp.rotation.x = i * Math.PI / 3; sp.position.x = 0.03; pul.add(sp); }
        g.userData.rotor = pul;
        const lab = new T.Mesh(new T.PlaneGeometry(0.2, 0.08), new T.MeshStandardMaterial({ color: 0xe8e0cc })); lab.position.set(0, 0.6, -0.245); lab.rotation.y = Math.PI; g.add(lab);
        return g;
      },
    };
    const addScreen = (g, x, y, z, w = 0.32, h = 0.14, postFrom = null) => {
      const c = cnv(640, Math.round(640 * h / w), () => { });
      const tx = new T.CanvasTexture(c); tx.colorSpace = T.SRGBColorSpace; tx.anisotropy = 8;
      const box = new T.Mesh(new T.BoxGeometry(w + 0.04, h + 0.04, 0.04), this.mDark); box.position.set(x, y, z + 0.021); g.add(box);
      const sc = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: tx, color: new T.Color(1.25, 1.25, 1.25) })); sc.position.set(x, y, z - 0.001); sc.rotation.y = Math.PI; g.add(sc);
      if (postFrom != null) { const post = new T.Mesh(new T.CylinderGeometry(0.018, 0.018, y - h / 2 - postFrom, 8), this.mDark); post.position.set(x, (y - h / 2 + postFrom) / 2, z + 0.04); g.add(post); }
      g.userData.screen = { c, tx };
    };
    const addBulb = (g, x, y, z) => {
      const b = new T.Mesh(new T.SphereGeometry(0.045, 16, 12), new T.MeshStandardMaterial({ color: 0x332211, emissive: 0x000000, emissiveIntensity: 0, roughness: 0.3 }));
      b.position.set(x, y, z); g.add(b);
      const cage = new T.Mesh(new T.CylinderGeometry(0.05, 0.05, 0.07, 6, 1, true), new T.MeshStandardMaterial({ color: 0x222222, wireframe: true })); cage.position.copy(b.position); g.add(cage);
      const base = new T.Mesh(new T.CylinderGeometry(0.04, 0.05, 0.04, 12), this.mDark); base.position.set(x, y - 0.05, z); g.add(base);
      g.userData.bulb = b;
    };
    const builders = { furnace: mk.furnace, flow: () => mk.valve(0x2e6ab0), pressure: () => mk.valve(0xb0302e), turbine: mk.turbine, pump: mk.pump };
    const slotR = { furnace: 2.35, flow: 2.35, pressure: 2.35, turbine: 2.3, pump: 2.3 };
    const ped = [[-1, 4.5], [1, 7], [-1, 11.5], [1, 14.5], [-1, 18.5]];
    PARTS.forEach((p, i) => {
      const g = builders[p.id]();
      g.traverse(o => { if (o.isMesh) { o.castShadow = true; } });
      if (p.id === 'furnace') { addScreen(g, 0, 1.05, -0.46, 0.5, 0.26); addBulb(g, 0.33, 0.78, -0.42); }
      if (p.id === 'flow' || p.id === 'pressure') { addScreen(g, 0, 1.52, -0.12, 0.46, 0.24, 1.1); addBulb(g, 0.15, 1.2, -0.12); }
      if (p.id === 'turbine') addScreen(g, 0.05, 1.5, -0.32, 0.62, 0.36, 0.35);
      if (p.id === 'pump') addScreen(g, 0, 1.3, -0.27, 0.52, 0.27, 0.3);
      g.userData = { ...g.userData, kind: 'part', part: p.id, name: p.name, installed: false };
      this.drawScreen(g, p.name.split(' (')[0], [['', 'NOT INSTALLED', '#7fd0ff']]);
      // pedestal in the hallway
      const [side, z] = ped[i];
      const pd = new T.Mesh(new T.CylinderGeometry(0.55, 0.6, 0.12, 40), this.mSteel); pd.position.set(side * 1.0, 0.06, z); pd.receiveShadow = true; this.hall.add(pd);
      const ring = new T.Mesh(new T.RingGeometry(0.5, 0.56, 48), this.mGlow(0x7fd0ff)); ring.rotation.x = -Math.PI / 2; ring.position.set(side * 1.0, 0.125, z); this.hall.add(ring);
      g.position.set(side * 1.0, 0.12, z); g.rotation.y = side < 0 ? -Math.PI / 2 : Math.PI / 2;
      g.userData.home = g.position.clone(); g.userData.homeRot = g.rotation.y;
      S.add(g);
      const lb = this.label(p.name, p.desc); lb.position.set(side * 1.0, p.id === 'furnace' ? 2.15 : 1.75, z); this.hall.add(lb);
      g.userData.label = lb;
      this.parts[p.id] = g; this.inter.push(g);
      // slot in the room
      const sg = new T.Group(); const sp = polar(LAYOUT[p.id], slotR[p.id], 0); sg.position.set(sp.x, 0, sp.z); sg.rotation.y = LAYOUT[p.id] * DEG; S.add(sg);
      const sr = new T.Mesh(new T.RingGeometry(0.42, 0.5, 48), this.mGlow(0x56d6ff)); sr.rotation.x = -Math.PI / 2; sr.position.y = 0.012; sg.add(sr);
      const disc = new T.Mesh(new T.CircleGeometry(0.42, 48), this.mGlow(0x1a6a90)); disc.material.opacity = 0.25; disc.rotation.x = -Math.PI / 2; disc.position.y = 0.01; sg.add(disc);
      const beam = new T.Mesh(new T.CylinderGeometry(0.45, 0.5, 2.2, 40, 1, true), new T.MeshBasicMaterial({ color: 0x56d6ff, transparent: true, opacity: 0.07, blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide })); beam.position.y = 1.1; sg.add(beam);
      const sl = this.label(p.name, 'SLOT ' + (i + 1), 512, '#56d6ff'); sl.scale.multiplyScalar(0.6); sl.position.y = 2.0; sg.add(sl);
      this.slots[p.id] = { g: sg, ring: sr, beam, disc, label: sl, filled: false, pos: new T.Vector3(sp.x, 0, sp.z), rotY: LAYOUT[p.id] * DEG };
    });
  }

  // ------------------------------------------------------------------------------------ pipes (appear once the parts are installed)
  buildPipes() {
    const T = this.T;
    const grp = new T.Group(); this.scene.add(grp); this.pipes = grp; this.arrows = [];
    const arrowMat = {};
    const pipe = (curve, r, mat, seg = 64, flanges = 0.9, col = null) => {
      const m = new T.Mesh(new T.TubeGeometry(curve, seg, r, 16, false), mat); m.castShadow = true; m.receiveShadow = true; grp.add(m);
      if (col) {
        const L0 = curve.getLength(), na = Math.max(1, Math.floor(L0 / 0.45));
        for (let i = 0; i < na; i++) {
          const u = (i + 0.5) / na, p = curve.getPointAt(u), t = curve.getTangentAt(u);
          const inward = new T.Vector3(C_ROOM.x - p.x, 0, C_ROOM.z - p.z).normalize();
          const mat2 = new T.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.9, depthWrite: false });
          const a = new T.Mesh(new T.ConeGeometry(r * 0.55, r * 1.3, 3), mat2);
          a.position.copy(p).addScaledVector(inward, r + 0.012); a.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), t);
          a.userData.ph = i * 0.18; grp.add(a); this.arrows.push(a);
        }
      }
      const L = curve.getLength(), n = Math.max(1, Math.floor(L / flanges));
      for (let i = 0; i <= n; i++) {
        const u = i / n, p = curve.getPointAt(u), t = curve.getTangentAt(u);
        const f = new T.Mesh(new T.CylinderGeometry(r * 1.55, r * 1.55, 0.035, 20), this.mSteel);
        f.position.copy(p); f.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), t); grp.add(f);
        for (let b = 0; b < 6; b++) {
          const bolt = new T.Mesh(new T.CylinderGeometry(r * 0.12, r * 0.12, 0.06, 6), this.mBrass);
          const a = b / 6 * 6.283, off = new T.Vector3(Math.cos(a) * r * 1.3, 0, Math.sin(a) * r * 1.3).applyQuaternion(f.quaternion);
          bolt.position.copy(p).add(off); bolt.quaternion.copy(f.quaternion); grp.add(bolt);
        }
      }
      return m;
    };
    const arc = (a0, a1, r, y) => {
      const pts = []; const n = Math.max(8, Math.ceil(Math.abs(a1 - a0) / 6));
      for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * i / n; const p = polar(a, r, y); pts.push(new T.Vector3(p.x, p.y, p.z)); }
      return pts;
    };
    const path = (pts) => new T.CatmullRomCurve3(pts, false, 'catmullrom', 0.05);
    const drop = (a, r, yTop, yBot) => { const p = polar(a, r, 0); return path([new T.Vector3(p.x, yTop, p.z), new T.Vector3(p.x, (yTop + yBot) / 2, p.z), new T.Vector3(p.x, yBot, p.z)]); };
    const RP = 2.78;
    // cold gas supply: enters through the ceiling near the flow valve, runs along ring A to the regulator and the furnace
    pipe(drop(LAYOUT.flow + 8, RP, 3.2, 2.7), 0.055, this.mSteel, 64, 0.9, 0x4fb3ff);
    pipe(path(arc(LAYOUT.flow + 8, LAYOUT.pressure - 360, RP, 2.7)), 0.055, this.mSteel, 96, 0.9, 0x4fb3ff);
    pipe(path(arc(LAYOUT.pressure - 360, LAYOUT.furnace - 360, RP, 2.7)), 0.055, this.mSteel, 48, 0.9, 0x4fb3ff);
    for (const k of ['flow', 'pressure']) { const p = polar(LAYOUT[k], 2.35, 0); const q = polar(LAYOUT[k], RP, 0); pipe(path([new T.Vector3(p.x, 1.1, p.z), new T.Vector3(p.x, 1.6, p.z), new T.Vector3(q.x, 2.2, q.z), new T.Vector3(q.x, 2.7, q.z)]), 0.05, this.mSteel, 24, 2, 0x4fb3ff); }
    { const p = polar(LAYOUT.furnace, 2.35, 0); const q = polar(LAYOUT.furnace, RP, 0); pipe(path([new T.Vector3(q.x, 2.7, q.z), new T.Vector3(p.x, 2.2, p.z), new T.Vector3(p.x, 1.74, p.z)]), 0.05, this.mSteel, 24, 2, 0x4fb3ff); }
    // hot gas: furnace stack -> ring B (lagged) -> over the hatch -> turbine inlet
    { const p = polar(LAYOUT.furnace, 2.35, 0); const q = polar(LAYOUT.furnace, RP, 0); pipe(path([new T.Vector3(p.x, 1.6, p.z + 0.001), new T.Vector3((p.x + q.x) / 2, 2.7, (p.z + q.z) / 2), new T.Vector3(q.x, 3.0, q.z)]), 0.075, this.mLag, 24, 2, 0xff7a2e); }
    pipe(path(arc(LAYOUT.furnace, LAYOUT.turbine, RP, 3.0)), 0.075, this.mLag, 120, 1.2, 0xff7a2e);
    { const p = polar(LAYOUT.turbine + 4, 2.4, 0); const q = polar(LAYOUT.turbine, RP, 0); pipe(path([new T.Vector3(q.x, 3.0, q.z), new T.Vector3(p.x, 2.2, p.z), new T.Vector3(p.x, 1.25, p.z)]), 0.075, this.mLag, 24, 2, 0xff7a2e); }
    // exhaust: turbine -> up through the ceiling
    { const p = polar(LAYOUT.turbine - 6, 2.62, 0); pipe(path([new T.Vector3(p.x, 0.8, p.z), new T.Vector3(p.x, 2.0, p.z), new T.Vector3(p.x, 3.2, p.z)]), 0.1, this.mRust, 24, 0.8, 0x9a9a9a); }
    // shaft: turbine -> pump (low, along the wall)
    { const a = polar(LAYOUT.turbine + 10, 2.3, 0.75), b = polar(LAYOUT.pump - 10, 2.3, 0.6);
      const sh = new T.CatmullRomCurve3([new T.Vector3(a.x, 0.75, a.z), new T.Vector3((a.x + b.x) / 2 * 1.0, 0.66, (a.z + b.z) / 2), new T.Vector3(b.x, 0.6, b.z)]);
      const m = new T.Mesh(new T.TubeGeometry(sh, 24, 0.035, 10), this.mSteel); grp.add(m); this.shaftMesh = m; }
    // fuel lines from the pump through the floor
    { const a = polar(LAYOUT.pump - 6, 2.62, 0), b = polar((LAYOUT.pump + ENGINE_A) / 2, 2.75, 0), c = polar(ENGINE_A - 7, 2.5, 0);
      pipe(path([new T.Vector3(a.x, 0.3, a.z), new T.Vector3(b.x, 0.35, b.z), new T.Vector3(c.x, 0.85, c.z)]), 0.045, this.mCopper, 32, 2, 0x6ae36a); }
    // fuel line dives through the deck to the main engine below
    { const c = polar(ENGINE_A - 7, 2.5, 0); pipe(path([new T.Vector3(c.x, 0.85, c.z), new T.Vector3(c.x, 0.3, c.z), new T.Vector3(c.x, -0.2, c.z)]), 0.045, this.mCopper, 16, 2, 0x6ae36a);
      const sg = new T.Group(); this.atAngle(sg, ENGINE_A + 2, R_ROOM - 0.03, 1.45); this.scene.add(sg);
      const sc = cnv(512, 256, (x, w, h) => { x.fillStyle = '#e8c21a'; x.fillRect(0, 0, w, h); for (let k = -h; k < w; k += 48) { x.fillStyle = '#151515'; x.beginPath(); x.moveTo(k, 0); x.lineTo(k + 24, 0); x.lineTo(k + 24 + h * 0.3, 40); x.lineTo(k + h * 0.3, 40); x.fill(); } x.fillStyle = '#111'; x.fillRect(0, 40, w, h - 80); x.fillStyle = '#e8c21a'; x.font = 'bold 58px monospace'; x.textAlign = 'center'; x.fillText('TO MAIN ENGINE', w / 2, 120); x.font = 'bold 72px monospace'; x.fillText('▼  ▼  ▼', w / 2, 196); });
      const st = new T.CanvasTexture(sc); st.colorSpace = T.SRGBColorSpace;
      const pl = new T.Mesh(new T.PlaneGeometry(0.62, 0.31), new T.MeshStandardMaterial({ map: st, roughness: 0.6 })); pl.rotation.y = Math.PI; sg.add(pl); this.mainEngine = sg; }
    // flow labels on the pipework
    const tag = (text, sub, a, r, y, col) => { const l = this.label(text, sub, 448, col); l.scale.multiplyScalar(0.6); const p = polar(a, r, y); l.position.set(p.x, y, p.z); grp.add(l); };
    tag('1 · GAS SUPPLY IN', 'cold drive gas from the tank', LAYOUT.flow + 8, 2.45, 2.92, '#7fc8ff');
    tag('COLD GAS', 'flow valve → regulator → furnace', LAYOUT.pressure + 16, 2.45, 2.45, '#7fc8ff');
    tag('2 · HOT GAS → TURBINE', 'heated by the furnace (Q̇)', 210, 2.4, 2.78, '#ffb070');
    tag('3 · EXHAUST OUT', 'expanded gas leaves', LAYOUT.turbine - 6, 2.35, 2.3, '#cccccc');
    tag('4 · SHAFT', 'turbine drives the pump', (LAYOUT.turbine + LAYOUT.pump) / 2, 2.25, 1.15, '#ffe08a');
    tag('5 · FUEL → ENGINE', 'pump output, down to the engine', (LAYOUT.pump + ENGINE_A) / 2 + 4, 2.4, 0.75, '#9fe39f');
    // decorative conduits on the walls
    for (const [a0, a1, y, r] of [[300, 400, 0.4, 0.025], [20, 160, 2.95, 0.03], [200, 280, 1.95, 0.02]]) {
      const m = new T.Mesh(new T.TubeGeometry(path(arc(a0, a1, 2.95, y)), 64, r, 8), this.mCopper); grp.add(m);
    }
  }

  // title + rows of [label, value, colour]; large sans-serif type so it reads from the seat
  drawScreen(g, title, rows) {
    const s = g.userData.screen; if (!s) return;
    const x = s.c.getContext('2d'), W = s.c.width, H = s.c.height;
    x.fillStyle = '#010a04'; x.fillRect(0, 0, W, H);
    x.fillStyle = '#0d3a1a'; x.fillRect(0, 0, W, 64);
    x.fillStyle = '#c8ffd6'; x.font = 'bold 40px Arial, Helvetica, sans-serif'; x.textBaseline = 'middle'; x.fillText(title, 20, 34);
    const rh = (H - 72) / rows.length;
    rows.forEach(([lab, val, col], i) => {
      const y = 72 + rh * (i + 0.5);
      const big = Math.min(rh * 0.72, rows.length === 1 ? 110 : 78);
      if (lab) { x.fillStyle = '#9fe0b0'; x.font = `bold ${Math.round(big * 0.5)}px Arial, Helvetica, sans-serif`; x.fillText(lab, 20, y); }
      x.fillStyle = col || '#7dff9a'; x.font = `bold ${Math.round(big)}px Arial, Helvetica, sans-serif`; x.textAlign = lab ? 'right' : 'left';
      x.fillText(val, lab ? W - 20 : 20, y); x.textAlign = 'left';
    });
    s.tx.needsUpdate = true;
  }

  drawGraphs() {
    const c = this.graphC, x = c.getContext('2d'), W = c.width, H = c.height, m = this.m, hs = this.hist;
    x.fillStyle = '#04100a'; x.fillRect(0, 0, W, H);
    const tabs = ['TEMPERATURES', 'POWER', 'PUMP', 'ENERGY SPLIT'];
    tabs.forEach((t, i) => { const tw = W / 4; x.fillStyle = i === this.graphTab ? '#1f6b3a' : '#0b2416'; x.fillRect(i * tw + 4, 4, tw - 8, 64); x.fillStyle = i === this.graphTab ? '#ffffff' : '#7fbf90'; x.font = 'bold 30px Arial, sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(`${i + 1} · ${t}`, i * tw + tw / 2, 36); });
    x.textAlign = 'left';
    if (!m || hs.length < 2) { x.fillStyle = '#7fbf90'; x.font = 'bold 40px Arial'; x.fillText('Waiting for data…', 60, 300); this.graphTex.needsUpdate = true; return; }
    const L = 130, R = 40, T0 = 110, B = 90, PW = W - L - R, PH = H - T0 - B;
    const t1 = hs[hs.length - 1].t, t0 = Math.max(hs[0].t, t1 - 90);
    const X = (t) => L + PW * (t - t0) / Math.max(1, t1 - t0);
    const axes = (ymin, ymax, unit, fmtY) => {
      x.strokeStyle = '#1d4a2c'; x.lineWidth = 2; x.font = 'bold 26px Arial'; x.fillStyle = '#9fd8ae'; x.textBaseline = 'middle';
      for (let i = 0; i <= 5; i++) { const v = ymin + (ymax - ymin) * i / 5, y = T0 + PH * (1 - i / 5); x.beginPath(); x.moveTo(L, y); x.lineTo(L + PW, y); x.stroke(); x.textAlign = 'right'; x.fillText(fmtY(v), L - 14, y); }
      x.textAlign = 'left'; x.fillText(unit, 14, T0 - 30); x.fillText('time →  last ' + fmt(t1 - t0) + ' s', L, H - 40);
      return (v) => T0 + PH * (1 - (v - ymin) / (ymax - ymin));
    };
    const line = (Y, key, col, wdt = 5) => { x.strokeStyle = col; x.lineWidth = wdt; x.beginPath(); let st = false; for (const h of hs) { if (h.t < t0) continue; const px = X(h.t), py = Y(h[key]); st ? x.lineTo(px, py) : x.moveTo(px, py); st = true; } x.stroke(); };
    const hline = (Y, v, col, lab) => { x.setLineDash([14, 10]); x.strokeStyle = col; x.lineWidth = 3; x.beginPath(); x.moveTo(L, Y(v)); x.lineTo(L + PW, Y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = col; x.font = 'bold 26px Arial'; x.fillText(lab, L + 12, Y(v) - 18); };
    const legend = (items) => { let lx = L + PW - 20; x.font = 'bold 28px Arial'; x.textAlign = 'right'; for (const [t, col] of items.reverse()) { x.fillStyle = col; x.fillText(t, lx, T0 + 24); lx -= x.measureText(t).width + 40; } x.textAlign = 'left'; };
    const last = hs[hs.length - 1];
    if (this.graphTab === 0) {
      const top = Math.max(m.T_max * 1.15, ...hs.map(h => h.T1)) , Y = axes(250, top, 'K', (v) => fmt(v));
      x.fillStyle = 'rgba(255,90,70,.12)'; x.fillRect(L, T0, PW, Y(m.T_max) - T0);
      hline(Y, m.T_max, '#ff6a50', 'BLADE LIMIT ' + fmt(m.T_max) + ' K');
      line(Y, 'T2s', '#6a8cff', 3); line(Y, 'T2', '#7fd0ff'); line(Y, 'T1', '#ffb070');
      legend([['T₁ in ' + fmt(last.T1) + ' K', '#ffb070'], ['T₂ out ' + fmt(last.T2) + ' K', '#7fd0ff'], ['T₂s ideal ' + fmt(last.T2s) + ' K', '#6a8cff']]);
    } else if (this.graphTab === 1) {
      const top = Math.max(m.sol_Q * 1.3, ...hs.map(h => h.Q)), Y = axes(0, top, Math.abs(top) >= 1e6 ? 'MW' : 'kW', (v) => Math.abs(top) >= 1e6 ? fmt(v / 1e6, 1) : fmt(v / 1e3));
      x.fillStyle = 'rgba(125,255,154,.15)'; x.fillRect(L, Y(m.target_W * (1 + m.tol)), PW, Y(m.target_W * (1 - m.tol)) - Y(m.target_W * (1 + m.tol)));
      hline(Y, m.target_W, '#7dff9a', 'TARGET Ẇ ' + this.pw(m.target_W));
      line(Y, 'Q', '#ffb070'); line(Y, 'W', '#ffffff');
      legend([['Q̇ heat in ' + this.pw(last.Q), '#ffb070'], ['Ẇ shaft out ' + this.pw(last.W), '#ffffff']]);
    } else if (this.graphTab === 2) {
      const Y = axes(0, 140, '%', (v) => fmt(v));
      x.fillStyle = 'rgba(125,255,154,.18)'; x.fillRect(L, Y(m.target_x * 100 * (1 + m.tol)), PW, Y(m.target_x * 100 * (1 - m.tol)) - Y(m.target_x * 100 * (1 + m.tol)));
      x.fillStyle = 'rgba(255,90,70,.12)'; x.fillRect(L, T0, PW, Y(m.x_max * 100) - T0); x.fillRect(L, Y(m.x_min * 100), PW, T0 + PH - Y(m.x_min * 100));
      hline(Y, m.x_max * 100, '#ff6a50', 'OVERSPEED ' + fmt(m.x_max * 100) + ' %'); hline(Y, m.x_min * 100, '#ff6a50', 'FLAMEOUT ' + fmt(m.x_min * 100) + ' %');
      line(Y, 'xp', '#7dff9a');
      legend([['pump ' + fmt(last.xp, 1) + ' %   target ' + fmt(m.target_x * 100) + ' %', '#7dff9a']]);
    } else {
      // energy split: heat in = shaft work + exhaust energy above supply temperature + casing loss
      const Qin = Math.max(last.Q, 1), parts = [['SHAFT WORK Ẇ', last.W, '#ffffff'], ['EXHAUST  ṁ·cₚ·(T₂ − Tₛ)', last.ex, '#7fd0ff'], ['CASING LOSS', last.loss, '#ff6a50']];
      x.font = 'bold 34px Arial'; x.fillStyle = '#ffb070'; x.fillText('HEAT IN  Q̇ = ' + this.pw(Qin), L, T0 + 20);
      const bw = PW, by0 = T0 + 70; x.fillStyle = '#ffb070'; x.fillRect(L, by0, bw, 56);
      let xx = L; const by = by0 + 110;
      for (const [lab, v, col] of parts) { const w = bw * Math.max(0, v) / Qin; x.fillStyle = col; x.fillRect(xx, by, Math.max(w, 2), 56); xx += w; }
      parts.forEach(([lab, v, col], i) => { const y = by + 140 + i * 64; x.fillStyle = col; x.fillRect(L, y - 18, 36, 36); x.fillStyle = '#e8e8e8'; x.font = 'bold 32px Arial'; x.fillText(`${lab}`, L + 54, y); x.textAlign = 'right'; x.fillText(`${this.pw(v)}  ·  ${fmt(100 * v / Qin, 1)} %`, L + PW, y); x.textAlign = 'left'; });
      x.fillStyle = '#9fd8ae'; x.font = 'bold 28px Arial'; x.fillText('Kinetic-energy change makes up any small remainder.', L, H - 50);
    }
    x.fillStyle = '#6fa880'; x.font = 'bold 24px Arial'; x.textAlign = 'right'; x.fillText(this.zoom ? 'CLICK: NEXT GRAPH · 1–4: PICK · E: BACK' : 'CLICK TO ZOOM IN', W - 30, H - 24); x.textAlign = 'left';
    this.graphTex.needsUpdate = true;
  }

  drawScreens(p) {
    const m = this.m, P = this.parts, ok = (v) => v ? '#7dff9a' : '#ffcf5a';
    const fl = m.controls.includes('flow'), pr = m.controls.includes('pressure');
    this.drawScreen(P.furnace, 'FURNACE · HEAT RATE Q̇', [['NOW', this.pw(p.Q), ok(this.inRange.furnace)], ['TARGET', this.pw(m.sol_Q), '#e8e8e8']]);
    this.drawScreen(P.flow, 'FLOW VALVE · ṁ', [['NOW', p.mdot.toFixed(3) + ' kg/s', fl ? ok(this.inRange.flow) : '#9a9a9a'], ['TARGET', fl ? m.sol_mdot.toFixed(3) : 'LOCKED', '#e8e8e8']]);
    this.drawScreen(P.pressure, 'REGULATOR · P₁', [['NOW', fmt(p.P1 / 1e5, 1) + ' bar', pr ? ok(this.inRange.pressure) : '#9a9a9a'], ['TARGET', pr ? fmt(m.sol_P / 1e5, 1) + ' bar' : 'LOCKED', '#e8e8e8']]);
    this.drawScreen(P.turbine, 'TURBINE', [['T₁ IN', fmt(p.T1) + ' K', p.T1 > m.T_max ? '#ff6a50' : p.T1 > 0.95 * m.T_max ? '#ffcf5a' : '#7dff9a'], ['T₂ OUT', fmt(p.T2) + ' K', '#7fd0ff'], ['LIMIT', fmt(m.T_max) + ' K', '#e8e8e8'], ['SHAFT Ẇ', this.pw(p.W), '#ffffff']]);
    this.drawScreen(P.pump, 'FUEL PUMP', [['NOW', fmt(p.x * 100, 1) + ' %', Math.abs(p.W / m.target_W - 1) <= m.tol ? '#7dff9a' : '#ffcf5a'], ['TARGET', fmt(m.target_x * 100) + ' %', '#e8e8e8']]);
  }

  // ------------------------------------------------------------------------------------ planet landing
  buildPlanet() {
    const T = this.T;
    const g = new T.Group(); g.position.set(PX, 0, 0); this.scene.add(g); this.planetG = g;
    const geo = new T.PlaneGeometry(500, 500, 150, 150); geo.rotateX(-Math.PI / 2);
    const pa = geo.attributes.position;
    for (let i = 0; i < pa.count; i++) {
      const x = pa.getX(i), z = pa.getZ(i), r = Math.hypot(x, z);
      const k = clamp((r - 30) / 40, 0, 1);
      pa.setY(i, k * (Math.sin(x * 0.04) * Math.cos(z * 0.035) * 9 + Math.sin(x * 0.11 + z * 0.07) * 3 + r * 0.03));
    }
    geo.computeVertexNormals();
    const gc = cnv(256, 256, (x, w, h) => { x.fillStyle = '#9a9a9a'; x.fillRect(0, 0, w, h); noise(x, w, h, 0.3, 9000, 3); for (let i = 0; i < 60; i++) { x.fillStyle = `rgba(0,0,0,${rnd() * 0.15})`; x.beginPath(); x.arc(rnd() * w, rnd() * h, 2 + rnd() * 14, 0, 7); x.fill(); } });
    const gt = new T.CanvasTexture(gc); gt.wrapS = gt.wrapT = T.RepeatWrapping; gt.repeat.set(60, 60); gt.colorSpace = T.SRGBColorSpace;
    this.groundMat = new T.MeshStandardMaterial({ map: gt, roughness: 1 });
    const ground = new T.Mesh(geo, this.groundMat); ground.receiveShadow = true; g.add(ground);
    this.rockMat = new T.MeshStandardMaterial({ roughness: 0.9, flatShading: true });
    const rg = new T.DodecahedronGeometry(1, 0);
    for (let i = 0; i < 90; i++) { const a = rnd() * 6.283, r = 8 + rnd() * 120; const rk = new T.Mesh(rg, this.rockMat); const s = 0.2 + rnd() * rnd() * 3; rk.scale.set(s, s * (0.5 + rnd() * 0.6), s); rk.position.set(Math.cos(a) * r, s * 0.25, Math.sin(a) * r); rk.rotation.set(rnd() * 3, rnd() * 3, 0); rk.castShadow = true; g.add(rk); }
    // landed rocket (outside of the ship you were in)
    const rk = new T.Group(); g.add(rk);
    const white = new T.MeshStandardMaterial({ color: 0xe8e8e8, roughness: 0.5, metalness: 0.2 });
    const body = new T.Mesh(new T.CylinderGeometry(3.2, 3.2, 9, 48), white); body.position.y = 6.2; body.castShadow = true; rk.add(body);
    const nose = new T.Mesh(new T.ConeGeometry(3.2, 5, 48), white); nose.position.y = 13.2; rk.add(nose);
    const band = new T.Mesh(new T.CylinderGeometry(3.22, 3.22, 0.5, 48), new T.MeshStandardMaterial({ color: 0xff7a2e })); band.position.y = 9.6; rk.add(band);
    const skirt = new T.Mesh(new T.CylinderGeometry(3.2, 2.2, 1.6, 48), this.mDark); skirt.position.y = 0.9; rk.add(skirt);
    for (let i = 0; i < 4; i++) { const a = i / 4 * 6.283 + 0.4; const leg = new T.Mesh(new T.BoxGeometry(0.3, 4, 0.3), this.mDark); leg.position.set(Math.cos(a) * 3.6, 1.6, Math.sin(a) * 3.6); leg.rotation.z = Math.cos(a) * 0.35; leg.rotation.x = -Math.sin(a) * 0.35; rk.add(leg); const pad = new T.Mesh(new T.CylinderGeometry(0.6, 0.7, 0.15, 16), this.mDark); pad.position.set(Math.cos(a) * 4.3, 0.08, Math.sin(a) * 4.3); rk.add(pad); }
    const door = new T.Mesh(new T.PlaneGeometry(1.6, 2.2), new T.MeshBasicMaterial({ color: 0x3a1c08 })); door.position.set(0, 3.0, 3.22); rk.add(door);
    const glow = new T.PointLight(0xffb070, 4, 8, 1.6); glow.position.set(0, 3, 3.6); rk.add(glow);
    const ramp = new T.Mesh(new T.BoxGeometry(1.6, 0.1, 4.6), this.mSteel); ramp.position.set(0, 1.0, 5.3); ramp.rotation.x = 0.42; rk.add(ramp);
    this.rocketName = this.label('TC-1', this.pilot(), 384, '#ff7a2e'); this.rocketName.position.set(0, 8, 3.4); this.rocketName.scale.multiplyScalar(2.4); rk.add(this.rocketName);
    // flag spot + flag
    this.flagSpot = new T.Vector3(PX + 7, 0, 12);
    const ring = new T.Mesh(new T.RingGeometry(0.7, 0.9, 40), this.mGlow(0xffb070)); ring.rotation.x = -Math.PI / 2; ring.position.set(7, 0.05, 12); g.add(ring); this.flagRing = ring;
    const flag = new T.Group(); flag.position.set(7, 0, 12); g.add(flag); flag.visible = false; this.flag = flag;
    const pole = new T.Mesh(new T.CylinderGeometry(0.03, 0.03, 2.6, 8), this.mSteel); pole.position.y = 1.3; flag.add(pole);
    this.flagC = cnv(512, 320, () => { }); this.flagTex = new T.CanvasTexture(this.flagC); this.flagTex.colorSpace = T.SRGBColorSpace;
    const cloth = new T.Mesh(new T.PlaneGeometry(1.5, 0.95, 16, 4), new T.MeshStandardMaterial({ map: this.flagTex, side: T.DoubleSide, roughness: 0.8 }));
    cloth.position.set(0.78, 2.1, 0); flag.add(cloth); this.cloth = cloth;
    this.planetHemi = new T.HemisphereLight(0xffffff, 0x404040, 0.8); g.add(this.planetHemi);
    this.lava = new T.PointLight(0xff4010, 0, 60, 1.2); this.lava.position.set(0, 2, 0); g.add(this.lava);
  }

  land() {
    const m = this.m, P = PLANETS[this.mi % PLANETS.length];
    this.fade(true);
    setTimeout(() => {
      if (!this.planetG) this.buildPlanet();
      const T = this.T;
      this.crackEl.style.opacity = 0; this.phase = 'planet'; this.planted = false; this.flag.visible = false; this.flagRing.visible = true;
      this.groundMat.color.set(P.ground); this.rockMat.color.set(P.rock);
      this.scene.background = new T.Color(P.sky); this.scene.fog.color.set(P.fog); this.scene.fog.density = P.dens;
      this.planetHemi.color.set(P.sky); this.planetHemi.groundColor.set(P.ground); this.lava.intensity = P.lava ? 600 : 0;
      this.stars.visible = !!P.space;
      const fx = this.flagC.getContext('2d');
      fx.fillStyle = '#0d0d0d'; fx.fillRect(0, 0, 512, 320); fx.fillStyle = '#ff7a2e'; fx.fillRect(0, 0, 512, 34); fx.fillRect(0, 286, 512, 34);
      fx.fillStyle = '#fff'; fx.textAlign = 'center'; { const nm = this.pilot(); let fs = 72; fx.font = `bold ${fs}px monospace`; while (fx.measureText(nm).width > 470 && fs > 24) { fs -= 4; fx.font = `bold ${fs}px monospace`; } fx.fillText(nm, 256, 175); }
      fx.font = '26px monospace'; fx.fillStyle = '#ffb070'; fx.fillText(`${P.name} · MISSION ${m.code}`, 256, 262); this.flagTex.needsUpdate = true;
      const u = this.post.material.uniforms; u.grade.value = 0.25; u.vig.value = 0.6; u.expo.value = 1.1; this.renderScale = 0.8; this.resize();
      this.sun.intensity = 2.4; this.sun.position.set(0.5, 0.8, 0.3);
      this.pos = { x: PX + 0.3, y: EYE, z: 9.5 }; this.yaw = Math.atan2(-(7 - 0.3), -(12 - 9.5)); this.pitch = -0.05;
      this.objEl.innerHTML = `<div class="h">LANDED · ${P.name}</div>Step out, walk to the glowing marker and press <b>E</b> to plant the flag.`;
      this.keysEl.innerHTML = 'WASD WALK · SHIFT RUN · MOUSE LOOK · E PLANT FLAG';
      this.fade(false);
      this.toast(`TOUCHDOWN · ${P.name}`, `${P.desc}`, 4000);
    }, 1000);
  }

  impact() {
    this.done = true; this.launching = false; this.landedShip = true; this._descent = 0;
    this.sfx.set('rumble', 0); this.sfx.hit(50, 1.6, 1.0); this.sfx.hit(1800, 0.5, 0.5);
    this.shake = 1.0; this.post.material.uniforms.expo.value = 3.0;
    setTimeout(() => { if (this.post) this.post.material.uniforms.expo.value = 1.25; }, 140);
    this.bulbOff = 2.0;
    const P = PLANETS[this.mi % PLANETS.length];
    this.toast('HARD LANDING · ' + P.name, 'Open the hatch and step outside', 4000);
    this.objEl.innerHTML = `<div class="h">LANDED · ${P.name}</div>Walk to the <b>hatch</b> behind the seat and click it to open.`;
  }

  drawCracks() {
    const c = this.crackEl, W = c.width = this.root.clientWidth, H = c.height = this.root.clientHeight, x = c.getContext('2d');
    x.clearRect(0, 0, W, H);
    const cx = W * (0.3 + Math.random() * 0.4), cy = H * (0.3 + Math.random() * 0.3);
    const line = (x0, y0, a, len, w, depth) => {
      let px = x0, py = y0; x.beginPath(); x.moveTo(px, py);
      const n = 8 + Math.floor(Math.random() * 6);
      for (let i = 0; i < n; i++) { a += (Math.random() - 0.5) * 0.5; px += Math.cos(a) * len / n; py += Math.sin(a) * len / n; x.lineTo(px, py);
        if (depth < 2 && Math.random() < 0.25) { x.stroke(); line(px, py, a + (Math.random() - 0.5) * 1.6, len * 0.4, w * 0.7, depth + 1); x.beginPath(); x.moveTo(px, py); } }
      x.lineWidth = w; x.stroke();
    };
    x.lineCap = 'round';
    for (let pass = 0; pass < 2; pass++) {
      x.strokeStyle = pass ? 'rgba(255,255,255,.85)' : 'rgba(0,0,0,.6)';
      const seed = Math.random;
      for (let i = 0; i < 14; i++) line(cx + (pass ? 0 : 1.5), cy + (pass ? 0 : 1.5), i / 14 * 6.283 + seed() * 0.3, Math.max(W, H) * (0.25 + seed() * 0.6), pass ? 1.6 : 3, 0);
    }
    for (let r = 20; r < 120; r += 34) { x.strokeStyle = 'rgba(255,255,255,.55)'; x.lineWidth = 1.2; x.beginPath(); for (let a = 0; a <= 6.3; a += 0.4) { const rr = r * (0.8 + Math.random() * 0.4); x.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr); } x.stroke(); }
    const g = x.createRadialGradient(cx, cy, 0, cx, cy, 60); g.addColorStop(0, 'rgba(255,255,255,.5)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(cx - 60, cy - 60, 120, 120);
    c.style.opacity = 1;
  }

  openHatch() {
    if (this.hatchOpen != null) return;
    const P = PLANETS[this.mi % PLANETS.length];
    this.hatchOpen = 0; this.hatchLight.color.set(P.sky); this.hatchLight.intensity = 30; this._plateMat = this.hatchPlate.material; this.hatchPlate.material = new this.T.MeshBasicMaterial({ color: new this.T.Color(P.sky).multiplyScalar(1.6), side: this.T.DoubleSide });
    this.sfx.hit(120, 1.2, 0.8); this.sfx.hit(3000, 0.8, 0.15);
    this.toast('HATCH OPEN', 'Step outside', 1500);
    setTimeout(() => { this.landedShip = false; this.land(); }, 1700);
  }

  plantFlag() {
    this.planted = true; this.flag.visible = true; this.flagT = 0; this.flagRing.visible = false;
    this.sfx.hit(200, 0.3, 0.6); setTimeout(() => this.sfx.beep(880, 0.2), 300); setTimeout(() => this.sfx.beep(1320, 0.3), 550);
    this.toast('FLAG PLANTED', `${this.pilot()} claims ${PLANETS[this.mi % PLANETS.length].name}`, 3500);
    setTimeout(() => this.showResult(), 4200);
  }

  tickPlanet(dt, t) {
    this.walk(dt, (x, z) => { const d = Math.hypot(x - PX, z); return d < 28 && d > 4.0; });
    if (this.flag.visible) {
      this.flagT += dt; const k = clamp(this.flagT / 1.2, 0, 1);
      this.flag.position.y = -2.6 * (1 - k);
      const pa = this.cloth.geometry.attributes.position;
      if (!this.cloth.userData.x0) this.cloth.userData.x0 = Float32Array.from(pa.array);
      const x0 = this.cloth.userData.x0;
      for (let i = 0; i < pa.count; i++) { const x = x0[i * 3]; pa.setZ(i, Math.sin(x * 4 + t * 5) * 0.06 * (x + 0.75)); }
      pa.needsUpdate = true;
    } else this.flagRing.material.opacity = 0.5 + 0.4 * Math.sin(t * 4);
    this.sfx.set('hum', 0.02); this.sfx.set('fire', 0); this.sfx.set('whine', 0);
  }

  returnToShip() {
    this.phase = 'engine';
    this.hatchOpen = null; this.innerDoor.position.x = 0; this.hatchLight.intensity = 0; if (this._plateMat) this.hatchPlate.material = this._plateMat; this.portU.landP.value = 0;
    this.scene.background = null; this.stars.visible = true; this.sun.intensity = 1.6; this.sun.position.set(-1, 0.4, 0.2);
    this.pos = { x: C_ROOM.x, y: EYE, z: C_ROOM.z }; this.yaw = Math.PI; this.pitch = -0.05;
    this.setLook('engine');
    this.keysEl.innerHTML = 'WASD WALK · MOUSE LOOK · CLICK USE / PICK UP · RIGHT-CLICK THROW · G DROP · HOLD CLICK ON A WHEEL + MOVE MOUSE (OR SCROLL) · TAB MISSIONS · M MENU · H READOUTS · F FULLSCREEN';
  }

  // ------------------------------------------------------------------------------------ phases
  startBuild() {
    this.phase = 'build';
    this.pos = { x: 0, y: EYE, z: 1.6 }; this.yaw = Math.PI; this.pitch = 0;
    this.setLook('build');
    this.objEl.innerHTML = `<div class="h">ASSEMBLY · 0 / 5 INSTALLED</div>Pick up each part in the hangar and carry it through the hatch into the engine room. Set it down in the glowing slot with its name.`;
    this.keysEl.innerHTML = 'WASD WALK · SHIFT RUN · MOUSE LOOK · E / CLICK PICK UP · E INSTALL · G DROP · M MENU · F FULLSCREEN';
    this.toast('THE HANGAR', 'Five parts. One engine room. Build the turbopump.', 3500);
  }

  setLook(mode) {
    const u = this.post.material.uniforms;
    if (mode === 'build') {
      u.grade.value = 0; u.vig.value = 0.55; this.renderScale = 0.8; this.resize();
      for (const s of Object.values(this.slots)) s.g.visible = true;
      this.roomWhite.visible = true; this.bulbLight.intensity = 3; this.alarm.visible = false;
      this.room.children.forEach(() => { });
      this.wallTint(0xd0d4d8);
      this.scene.fog.density = 0;
    } else {
      u.grade.value = 1; u.vig.value = 0.9; this.renderScale = 0.9; this.resize();
      this.roomWhite.visible = false; this.bulbLight.intensity = 5; this.alarm.visible = true; this.roomAmb.intensity = 0.55; u.expo.value = 1.25;
      this.wallTint(0x8a6a58);
      this.scene.fog.color.set(0x080402); this.scene.fog.density = 0.06;
    }
  }

  wallTint(c) {
    this.room.traverse(o => { if (o.isMesh && o.material && o.material.map === this.plateTex) o.material.color.set(c); });
    this.room.traverse(o => { if (o.isMesh && o.material && o.material.map && o.material.map.image === this.plateTex.image) o.material.color.set(c); });
  }

  allInstalled() { return PARTS.every(p => this.slots[p.id].filled); }

  install(part) {
    const id = part.userData.part, slot = this.slots[id];
    slot.filled = true; part.userData.installed = true;
    this.held = null; this.heldEl.textContent = '';
    this.anim = { obj: part, from: part.position.clone(), to: slot.pos.clone(), r0: part.rotation.y, r1: slot.rotY, t: 0, dur: 0.7, rx0: part.rotation.x };
    slot.ring.visible = false; slot.beam.visible = false; slot.label.visible = false; slot.disc.visible = false;
    if (part.userData.label) part.userData.label.visible = false;
    this.sfx.hit(160, 0.3, 0.6); setTimeout(() => this.sfx.hit(90, 0.4, 0.5), 180);
    const n = PARTS.filter(p => this.slots[p.id].filled).length;
    this.objEl.innerHTML = `<div class="h">ASSEMBLY · ${n} / 5 INSTALLED</div>${n < 5 ? `${PARTS.find(p => p.id === id).name} installed. ${5 - n} to go.` : 'All parts installed. The pipework is connecting…'}`;
    this.toast(PARTS.find(p => p.id === id).name + ' INSTALLED', `${n} / 5`);
    if (n === 5) setTimeout(() => this.assembled(), 900);
  }

  assembled() {
    for (const a of this.arrows) a.material.opacity = 1;
    this.sfx.hit(80, 1.2, 0.6);
    this.toast('ENGINE ASSEMBLED', 'Take your seat in the centre of the engine room.', 4000);
    this.seatGlow.visible = true;
    this.objEl.innerHTML = `<div class="h">ASSEMBLY COMPLETE</div>Walk to the glowing seat in the middle of the engine room.`;
    this.waitSeat = true;
  }

  sealShip() {
    this.waitSeat = false;
    this.fade(true);
    this.sfx.hit(70, 1.4, 0.8);
    setTimeout(() => {
      this.phase = 'engine';
      this.hatch.visible = true; this.innerDoor.visible = true; this.hatchPlate.visible = true; this.reg(this.innerDoor, 'hatch');
      this.seatGlow.visible = false;
      this.pos = { x: C_ROOM.x, y: EYE, z: C_ROOM.z }; this.yaw = Math.PI; this.pitch = -0.05;
      for (const s of Object.values(this.slots)) s.g.visible = false;
      this.hall.visible = false;
      this.setLook('engine');
      this.keysEl.innerHTML = 'WASD WALK · MOUSE LOOK · CLICK USE / PICK UP · RIGHT-CLICK THROW · G DROP · HOLD CLICK ON A WHEEL + MOVE MOUSE (OR SCROLL) · TAB MISSIONS · M MENU · H READOUTS · F FULLSCREEN';
      this.fade(false);
      this.sfx.hit(1200, 0.08, 0.2, 'square');
      this.toast('HATCH SEALED', 'Main power off. Emergency lighting.', 3000);
      this.builtOnce = true;
      setTimeout(() => { if (this.skipToMenu) { this.skipToMenu = false; this.missionMenu(); } else this.startMission(0, true); }, 1800);
    }, 1100);
  }

  // ------------------------------------------------------------------------------------ missions
  missionMenu() {
    this._ovOpen = true;
    const cards = this.M.map((m, i) => {
      const st = this.progress[m.key] || 0, lock = i > 0 && !this.progress[this.M[i - 1].key] && !this.progress[m.key] && !this.unlockAll;
      return `<div class="sg-mcard ${lock ? 'lock' : ''}" data-i="${i}"><div class="c">MISSION ${m.code} · ${m.vehicle.toUpperCase()}</div><div class="t">${m.title}</div><div class="s">${'★'.repeat(st)}${'☆'.repeat(3 - st)}</div></div>`;
    }).join('');
    this.overlay(`<h2>ENGINE ROOM · MISSIONS</h2><h1>SELECT MISSION</h1><div class="sg-mlist">${cards}</div>
      <div style="margin-top:18px"><button class="sg-btn ghost" data-a="close">BACK</button><button class="sg-btn ghost" data-a="all">UNLOCK ALL</button></div>`);
    this.ov.querySelectorAll('.sg-mcard').forEach(c => c.onclick = () => {
      if (c.classList.contains('lock')) return;
      this.startMission(+c.dataset.i);
    });
    this.ov.querySelector('[data-a=close]').onclick = () => { this._ovOpen = false; this.hideOverlay(); this.lock(); };
    this.ov.querySelector('[data-a=all]').onclick = () => { this.unlockAll = true; this.missionMenu(); };
  }

  beginMission(i, tutorial = false) {
    const m = this.M[i];
    this.mi = i; this.m = m;
    this.timeLeft = tutorial ? null : this.timeLimit(m);
    this.landedShip = false; this._descent = 0; if (this.portU) this.portU.landP.value = 0; this.hist = []; this.histT = 0; this.zoom = null;
    this.failed = false; this.launching = false; this.done = false;
    this.fault = m.fault ? ['worn', 'exhaust', 'wet', 'leak'][Math.floor(Math.random() * 4)] : null;
    this.mdot = m.start_flow; this.P1 = m.start_P; this.tMdot = this.mdot; this.tP1 = this.P1;
    this.fuel = [];
    this.Qset = m.start_Q; this.fed = { coal: 0, split: 0, log: 0 };
    this.Qeff = this.Qset; this.rpm = 0; this.hold = 0; this.dmg = 0; this.grace = tutorial ? 9999 : 8;
    this.doorOpen = false; this.updateDoor(true);
    this.resetTools();
    if (this.held) { this.held = null; this.heldEl.textContent = ''; }
    for (const id of ['flow', 'pressure']) this.parts[id].userData.lock.visible = !m.controls.includes(id);
    this.tut = tutorial ? 0 : -1;
    this.redEl.style.opacity = 0;
    this.lever.rotation.x = 0.5; this.portU.launch.value = 0;
    this.toast(`MISSION ${m.code} · ${m.title}`, m.brief, 6000);
    if (!tutorial) setTimeout(() => this.toast('TURBINE ENGAGES IN 8 s', 'Set the parts to their targets', 2500), 6200);
    if (!tutorial && m.key === 'm2') setTimeout(() => this.toast('TURN THE FLOW WHEEL', 'Hold click on the blue wheel and move the mouse, or scroll', 4000), 8800);
    this.objUpdate();
  }

  fuelRelease() { return this.Qset || 0; }

  addFuel(kind) {
    const m = this.m;
    const wet = this.fault === 'wet' ? 0.6 : 1;
    const dq = { coal: 0.2, split: 0.08, log: 0.04 }[kind] * m.Q_nom * wet;
    this.Qset = (this.Qset || 0) + dq;
    this.fuel.push({ kind, q: dq, age: 0 });
    this.fed[kind] = (this.fed[kind] || 0) + 1;
    this.sfx.hit(300, 0.4, 0.5);
    this.sparks = 1;
    this.toast(`+${this.pw(dq)} HEAT RATE`, kind === 'log' ? 'Unsplit wood smoulders: chop it for more heat' : kind === 'split' ? 'Split wood: a small, fine top-up' : 'One shovel of coal', 1400);
  }

  plant() {
    const m = this.m;
    let eta = m.eta_override != null ? m.eta_override : m.eta;
    let P2 = m.P2, Qloss = 0;
    if (this.fault === 'worn') eta *= 0.7;
    if (this.fault === 'exhaust') P2 += 5e5;
    if (this.fault === 'leak') Qloss = 0.2 * m.W_req;
    const mdot = this.mdot, P1 = this.P1, cp = m.cp, R = m.R, k = m.k;
    const Q = this.Qeff;
    const T1 = mdot > 1e-9 ? Math.min(m.Ts + Q / (mdot * cp), 4000) : (Q > 0 ? 4000 : m.Ts);
    let T2s = T1, T2 = T1;
    if (P2 < P1) { T2s = T1 * Math.pow(P2 / P1, (k - 1) / k); T2 = T1 - eta * (T1 - T2s); }
    const V1 = m.A1 ? mdot * R * T1 / (P1 * m.A1) : 0, V2 = m.A2 ? mdot * R * T2 / (P2 * m.A2) : 0;
    const W = mdot > 0 ? mdot * (cp * (T1 - T2) + (V1 * V1 - V2 * V2) / 2) - Qloss : 0;
    return { T1, T2, T2s, W, x: W / m.W_req, Q, P2, eta, Qloss, mdot, P1 };
  }

  objUpdate() {
    if (this.phase !== 'engine' || !this.m) return;
    if (this.tut >= 0) { const st = this.tutSteps()[this.tut]; if (st) { this.objEl.innerHTML = `<div class="h">TUTORIAL · STEP ${this.tut + 1} / ${this.tutSteps().length}</div>${st.text}`; return; } }
    const m = this.m;
    const tg = [m.controls.includes('flow') ? `FLOW → <b>${m.sol_mdot.toFixed(3)} kg/s</b>` : null, m.controls.includes('pressure') ? `P1 → <b>${fmt(m.sol_P / 1e5, 1)} bar</b>` : null, `Q̇ → <b>${this.pw(m.sol_Q)}</b>`].filter(Boolean).join(' · ');
    this.objEl.innerHTML = `<div class="h">MISSION ${m.code} · ${m.title}</div><span class="eq">${tg}</span><br>Pump ${fmt(m.target_x * 100)} % (Ẇ ${this.pw(m.target_W)}) for 8 s → <b>TARGET REACHED</b> → pull the LAUNCH lever.${this.fault ? '<br><span style="color:#ffb070">Something is off this run: read T₂, P₂ and the heat on the console.</span>' : ''}`;
  }

  holdNeed() { return 8; }
  aimAt(obj, dy = 0) {
    const v = new this.T.Vector3(); (obj.isVector3 ? v.copy(obj) : obj.getWorldPosition(v)); v.y += dy;
    const d = v.sub(this.camera.position);
    this.yaw = Math.atan2(-d.x, -d.z); this.pitch = Math.atan2(d.y, Math.hypot(d.x, d.z));
    this.tick(0.001, performance.now() / 1000);
    return this.hover;
  }
  pw(W) { return Math.abs(W) >= 1e6 ? fmt(W / 1e6, 2) + ' MW' : fmt(W / 1e3, 1) + ' kW'; }

  tutSteps() {
    if (this._tsteps) return this._tsteps;
    const g = this;
    const furn = () => this.parts.furnace;
    this._tsteps = [
      { text: 'You are sealed in the engine room. <b>Look around</b> with the mouse: everything you need is within reach.', target: null, done: () => g.lookTravel > 4 },
      { text: 'The furnace is the heater. Click its <b>door handle</b> to open it.', target: () => furn().userData.door, done: () => g.doorOpen },
      { text: 'Pick up the <b>SHOVEL</b> leaning by the coal bunker.', target: () => g.shovel, done: () => g.held === g.shovel },
      { text: 'Click the <b>COAL</b> bunker to load the shovel.', target: () => g.coalBin, done: () => g.shovel.userData.loaded || g.fed.coal > 0 },
      { text: 'Click the <b>furnace mouth</b> to throw the coal in.', target: () => furn().userData.door, done: () => g.fed.coal >= 1 },
      { text: 'Look at the <b>console</b>. The heat Q̇ raises the gas temperature: <span class="eq">T₁ = Tₛ + Q̇/(ṁ·cₚ)</span>. Higher T₁ → more shaft work Ẇ.', target: () => g.crt, done: () => g._lookedConsole > 1.5 },
      { text: 'Each shovel of coal adds a big step of heat rate. Split wood adds a small step for fine tuning. Press <b>G</b> to drop the shovel, then grab a <b>LOG</b> from the pile.', target: () => g.woodGroup, done: () => g.held && g.held.userData.item === 'log' },
      { text: 'Click the <b>chopping block</b> to stand the log on it.', target: () => g.woodGroup, done: () => !!g.blockLog || g.items.some(i => i.userData.item === 'split') },
      { text: 'Pick up the <b>AXE</b> (stuck in the block — drop anything you hold with G).', target: () => g.axe, done: () => g.held === g.axe || g.items.some(i => i.userData.item === 'split') },
      { text: 'Click the log to <b>chop</b> it. Three good hits split it.', target: () => g.blockLog || g.woodGroup, done: () => g.items.some(i => i.userData.item === 'split') || g.fed.split > 0 },
      { text: 'Drop the axe (G), pick up a <b>split piece</b> and click the furnace mouth — or <b>right-click to throw</b> it in.', target: () => g.items.find(i => i.userData.item === 'split') || furn().userData.door, done: () => g.fed.split > 0 },
      { text: 'Bring the pump to <b>100 %</b>. Add coal or wood to raise Q̇; leave the door open to let it fall. Too hot melts the blades. Hold it 8 s.', target: () => g.crt, done: () => g.hold >= g.holdNeed() },
      { text: 'ON TARGET. Close the furnace door (an open door lets the heat rate fall), then <b>pull the LAUNCH lever</b>.', target: () => g.lever, done: () => g.launching },
    ];
    return this._tsteps;
  }

  // ------------------------------------------------------------------------------------ interaction
  pick() {
    if (!this.T) return null;
    const T = this.T;
    this.ray.setFromCamera(new T.Vector2(0, 0), this.camera);
    this.ray.far = this.phase === 'build' ? 2.6 : 3.6;
    const cand = this.inter.filter(o => o.visible !== false && o !== this.held && (this.phase === 'engine' ? !(o.userData.kind === 'part' && !['furnace', 'flow', 'pressure'].includes(o.userData.part)) : true));
    let hits = this.ray.intersectObjects(cand, true);
    // loose items and tools win over the big invisible hit volumes they sit in
    if (hits.length) {
      const d0 = hits[0].distance;
      const top = (h) => { let o = h.object; while (o && !(o.userData && o.userData.kind)) o = o.parent; return o; };
      const pri = hits.find(h => { const o = top(h); return o && (o.userData.kind === 'item' || o.userData.kind === 'blocklog') && h.distance < d0 + 0.45; });
      if (pri) hits = [pri, ...hits];
    }
    for (const h of hits) {
      let o = h.object;
      while (o && !(o.userData && o.userData.kind)) o = o.parent;
      if (!o) continue;
      if (this.phase === 'build' && o.userData.kind !== 'part') continue;
      if (this.phase === 'build' && o.userData.installed) continue;
      if (this.phase === 'engine' && o.userData.kind === 'part') {
        // map furnace / valves to their interactive sub-parts
        const id = o.userData.part;
        if (id === 'furnace') {
          const local = o.worldToLocal(h.point.clone());
          return { kind: local.y < 0.75 && local.z < -0.3 ? 'mouth' : 'furnace', obj: o, point: h.point };
        }
        if (id === 'flow' || id === 'pressure') return { kind: 'wheel', id, obj: o, point: h.point };
        continue;
      }
      return { kind: o.userData.kind, obj: o, point: h.point, item: o.userData.item };
    }
    return null;
  }

  prompt() {
    if (this.phase === 'planet') {
      const near = !this.planted && Math.hypot(this.pos.x - this.flagSpot.x, this.pos.z - this.flagSpot.z) < 1.8;
      this.hover = null; this.promptEl.innerHTML = near ? '<b>[E]</b> PLANT THE FLAG · ' + this.esc(this.pilot()) : ''; this.cross.className = 'sg-cross' + (near ? ' hot' : '');
      return;
    }
    if (this.zoom && this.zoom.on) { this.hover = null; this.promptEl.innerHTML = ''; this.cross.className = 'sg-cross'; return; }
    const h = this.hover = this.pick();
    let txt = '';
    const held = this.held, hi = held && (held.userData.item || held.userData.part);
    if (this.phase === 'build') {
      if (held) {
        const s = this.nearSlot();
        if (s) txt = s.ok ? `<b>[E]</b> INSTALL ${held.userData.name}` : `This slot takes the ${PARTS.find(p => p.id === s.id).name}`;
        else txt = `CARRYING ${held.userData.name} · <b>[G]</b> DROP`;
      } else if (h && h.kind === 'part') txt = `<b>[E]</b> PICK UP ${h.obj.userData.name}`;
    } else if (this.phase === 'engine' && !this.launching) {
      if (h) {
        const k = h.kind;
        if (k === 'mouth') txt = !this.doorOpen ? '<b>[CLICK]</b> OPEN FURNACE DOOR' : hi === 'shovel' ? (this.shovel.userData.loaded ? '<b>[CLICK]</b> THROW COAL IN' : 'Shovel is empty — load it at the coal bunker') : (hi === 'split' || hi === 'log') ? '<b>[CLICK]</b> PUT WOOD IN' : '<b>[CLICK]</b> CLOSE FURNACE DOOR';
        else if (k === 'furnace') txt = `FURNACE · ${this.pw(this.Qeff)} · <b>[CLICK]</b> ${this.doorOpen ? 'CLOSE' : 'OPEN'} DOOR`;
        else if (k === 'wheel') { const ok = this.m.controls.includes(h.id); txt = ok ? `<b>[HOLD + MOVE]</b> ${h.id === 'flow' ? 'FLOW ' + this.mdot.toFixed(3) + ' kg/s' : 'P1 ' + fmt(this.P1 / 1e5, 1) + ' bar'}` : 'LOCKED FOR THIS MISSION'; }
        else if (k === 'coal') txt = hi === 'shovel' ? (this.shovel.userData.loaded ? 'Shovel already loaded' : '<b>[CLICK]</b> SCOOP COAL') : 'Pick up the shovel first';
        else if (k === 'logs') txt = held ? 'Hands full · <b>[G]</b> drop' : '<b>[CLICK]</b> TAKE A LOG';
        else if (k === 'block') txt = hi === 'log' ? '<b>[CLICK]</b> PLACE LOG ON BLOCK' : hi === 'axe' && this.blockLog ? '<b>[CLICK]</b> CHOP' : this.blockLog ? 'Use the axe on the log' : 'Chopping block';
        else if (k === 'item') txt = held ? 'Hands full · <b>[G]</b> drop' : `<b>[CLICK]</b> PICK UP ${h.obj.userData.name}`;
        else if (k === 'blocklog') txt = hi === 'axe' ? '<b>[CLICK]</b> CHOP' : 'Pick up the axe to chop';
        else if (k === 'monitor') txt = '<b>[CLICK]</b> ZOOM INTO THE GRAPHS';
        else if (k === 'hatch') txt = this.landedShip ? '<b>[CLICK]</b> OPEN THE HATCH' : 'HATCH · sealed';
        else if (k === 'lever') txt = this.hold >= this.holdNeed() ? '<b>[CLICK]</b> PULL LAUNCH LEVER' : 'LAUNCH · not ready (hold the pump on target)';
      } else if (held) txt = `HOLDING ${held.userData.name}${held.userData.loaded ? ' (LOADED)' : ''} · <b>[G]</b> DROP · <b>[RMB]</b> THROW`;
    }
    this.promptEl.innerHTML = txt;
    this.cross.className = 'sg-cross' + (h ? ' hot' : '') + (this.valveGrab ? ' grab' : '');
    this.heldEl.textContent = held ? 'HOLDING · ' + held.userData.name + (held.userData.loaded ? ' (LOADED)' : '') : '';
  }

  nearSlot() {
    if (!this.held || !this.held.userData.part) return null;
    const p = this.held.position;
    let best = null;
    for (const [id, s] of Object.entries(this.slots)) {
      if (s.filled) continue;
      const d = Math.hypot(p.x - s.pos.x, p.z - s.pos.z);
      if (d < 1.15 && (!best || d < best.d)) best = { id, d, ok: id === this.held.userData.part };
    }
    return best;
  }

  press(fromKey) {
    if (!this.playing()) return;
    if (this.zoom && this.zoom.on) { if (fromKey) this.zoom.on = false; else { this.graphTab = (this.graphTab + 1) % 4; this.drawGraphs(); this.sfx.beep(1600, 0.04, 0.05); } return; }
    if (this.phase === 'planet') { if (!this.planted && Math.hypot(this.pos.x - this.flagSpot.x, this.pos.z - this.flagSpot.z) < 1.8) this.plantFlag(); return; }
    const h = this.hover, held = this.held, hi = held && (held.userData.item || held.userData.part);
    this.sfx.start();
    if (this.phase === 'build') {
      if (held) { const s = this.nearSlot(); if (s && s.ok) this.install(held); else if (s) { this.sfx.beep(220, 0.15); this.toast('WRONG SLOT', 'This slot takes the ' + PARTS.find(p => p.id === s.id).name, 1800); } else if (fromKey) this.dropHeld(); return; }
      if (h && h.kind === 'part') { this.held = h.obj; this.sfx.hit(400, 0.15, 0.3); if (h.obj.userData.label) h.obj.userData.label.visible = false; }
      return;
    }
    if (this.launching) return;
    if (!h) return;
    const k = h.kind;
    if (k === 'hatch') { if (this.landedShip) this.openHatch(); return; }
    if (k === 'monitor') { this.zoom = { k: 0, on: true }; this.sfx.beep(1400, 0.06, 0.06); return; }
    if (this.landedShip) return;
    if (k === 'wheel') {
      if (!this.m.controls.includes(h.id)) { this.sfx.hit(900, 0.08, 0.3); this.toast('LOCKED', 'This valve is chained shut for this mission', 1500); return; }
      this.valveGrab = h; return;
    }
    if (k === 'lever') {
      if (this.hold >= this.holdNeed() && !this.failed) this.launch(); else { this.sfx.hit(500, 0.1, 0.3); this.toast('NOT READY', 'Hold the pump on target first', 1500); }
      return;
    }
    if (k === 'furnace' || (k === 'mouth' && !this.doorOpen) || (k === 'mouth' && !held)) { this.doorOpen = !this.doorOpen; this.sfx.hit(this.doorOpen ? 260 : 180, 0.35, 0.6); return; }
    if (k === 'mouth' && held) {
      if (hi === 'shovel') {
        if (!this.shovel.userData.loaded) { this.toast('SHOVEL EMPTY', 'Scoop coal from the bunker first', 1500); return; }
        this.swing = { t: 0, kind: 'toss' };
        this.shovel.userData.loaded = false; this.shovelCoal.visible = false;
        setTimeout(() => this.addFuel('coal'), 250);
        return;
      }
      if (hi === 'split' || hi === 'log') { const it = held; this.held = null; this.consumeItem(it); this.addFuel(hi); return; }
      return;
    }
    if (k === 'coal') {
      if (hi === 'shovel' && !this.shovel.userData.loaded) { this.swing = { t: 0, kind: 'scoop' }; this.shovel.userData.loaded = true; this.shovelCoal.visible = true; this.sfx.hit(1400, 0.25, 0.35); }
      else if (!held) this.toast('PICK UP THE SHOVEL', '', 1200);
      return;
    }
    if (k === 'logs') { if (!held) { const lg = this.spawnItem('log', h.point); this.held = lg; this.sfx.hit(300, 0.12, 0.3); } return; }
    if (k === 'block' || k === 'blocklog') {
      if (hi === 'log' && !this.blockLog) {
        const lg = held; this.held = null; this.blockLog = lg; lg.userData.kind = 'blocklog'; lg.userData.hits = 0; lg.userData.phys = null;
        lg.position.copy(this.blockTop).add(new this.T.Vector3(0, 0.25, 0)); lg.rotation.set(0, 0, 0); this.sfx.hit(220, 0.15, 0.4);
        return;
      }
      if (hi === 'axe' && this.blockLog) { this.swing = { t: 0, kind: 'chop' }; setTimeout(() => this.chopHit(), 170); return; }
      return;
    }
    if (k === 'item') {
      if (held) return;
      const o = h.obj; this.held = o; o.userData.phys = null; o.userData.free = true;
      this.sfx.hit(400, 0.1, 0.25);
    }
  }

  release() { if (this.valveGrab) { this.valveGrab = null; } }

  valveRange(id) {
    const m = this.m;
    if (id === 'flow') return [0.02 * m.mdot_nom, m.flow_cap != null ? Math.min(m.flow_cap, m.flow_max) : m.flow_max, 0.2 * m.mdot_nom];
    return [m.P_lo, m.P_lo + m.P_clicks_max * m.P_step, 1.6 * m.P_step];
  }

  turnValve(d, hit) {
    const h = hit || this.valveGrab; if (!h || !this.m) return;
    if (!this.m.controls.includes(h.id)) return;
    const [lo, hi, perTurn] = this.valveRange(h.id);
    const key = h.id === 'flow' ? 'tMdot' : 'tP1';
    const want = this[key] + clamp(d, -60, 60) * 0.0026 * perTurn * (this.settings.valve || 1);
    if (h.id === 'flow' && want > hi && this[key] >= hi - 1e-9 && !this._capT) { this._capT = 1; this.sfx.hit(700, 0.1, 0.4); this.toast('VALVE AT ITS STOP', this.m.flow_cap ? `Flow is capped at ${this.m.flow_cap.toFixed(2)} kg/s in this mission` : 'Fully open', 1500); setTimeout(() => this._capT = 0, 1500); }
    this[key] = clamp(want, lo, hi);
  }

  easeValves(dt) {
    const k = 1 - Math.exp(-dt * 9);
    for (const [id, cur, tgt] of [['flow', 'mdot', 'tMdot'], ['pressure', 'P1', 'tP1']]) {
      if (this[tgt] == null) continue;
      const before = this[cur], [, , perTurn] = this.valveRange(id);
      this[cur] = before + (this[tgt] - before) * k;
      const dv = this[cur] - before;
      this.parts[id].userData.wheel.rotation.z += dv / perTurn * 2 * Math.PI;
      this._creak = (this._creak || 0) + Math.abs(dv / perTurn);
      if (this._creak > 0.08) { this._creak = 0; this.sfx.hit(1800 + Math.random() * 600, 0.05, 0.06); }
    }
  }

  spawnItem(kind, at) {
    const it = kind === 'log' ? this.makeLog() : this.makeSplit();
    it.userData = { kind: 'item', item: kind, name: kind === 'log' ? 'LOG' : 'SPLIT WOOD', free: true };
    if (at) it.position.copy(at);
    this.scene.add(it); this.items.push(it); this.inter.push(it);
    return it;
  }

  consumeItem(it) {
    this.scene.remove(it);
    const i = this.items.indexOf(it); if (i >= 0) this.items.splice(i, 1);
    const j = this.inter.indexOf(it); if (j >= 0) this.inter.splice(j, 1);
    if (this.blockLog === it) this.blockLog = null;
  }

  chopHit() {
    const lg = this.blockLog; if (!lg) return;
    lg.userData.hits = (lg.userData.hits || 0) + 1;
    this.sfx.hit(180, 0.18, 0.8); this.sfx.hit(2500, 0.05, 0.2);
    this.chips = { t: 0, at: lg.position.clone() };
    this.shake = 0.08;
    if (lg.userData.hits >= 3) {
      const T = this.T, at = lg.position.clone();
      this.consumeItem(lg);
      for (const s of [-1, 1]) {
        const p = this.spawnItem('split', at.clone().add(new T.Vector3(0, 0.05, 0)));
        p.rotation.set(0, 0, 0);
        const side = new T.Vector3(Math.cos(LAYOUT.wood * DEG), 0, -Math.sin(LAYOUT.wood * DEG)).multiplyScalar(s);
        p.userData.phys = { v: side.multiplyScalar(1.4).add(new T.Vector3(0, 1.6, 0)), spin: s * 6 };
        p.rotation.y = LAYOUT.wood * DEG; p.rotation.z = s * 0.2;
      }
      this.toast('SPLIT!', 'Pick up a piece and feed the furnace', 1500);
    }
  }

  dropHeld() {
    const it = this.held; if (!it) return;
    this.held = null;
    if (this.phase === 'build') { it.userData.drop = true; return; }
    if (it === this.shovel || it === this.axe || it.userData.item) {
      it.userData.phys = { v: new this.T.Vector3(0, 0, 0), spin: 0 };
    }
  }

  throwHeld() {
    if (!this.playing() || !this.held || this.phase !== 'engine') return;
    const it = this.held; this.held = null;
    const T = this.T, dir = new T.Vector3(); this.camera.getWorldDirection(dir);
    it.userData.phys = { v: dir.multiplyScalar(5.2).add(new T.Vector3(0, 1.2, 0)), spin: 8 };
    this.sfx.hit(600, 0.15, 0.2);
  }

  updateDoor(snap) {
    const h = this.parts.furnace.userData.doorHinge;
    const tgt = this.doorOpen ? -1.9 : 0;
    h.rotation.y = snap ? tgt : lerp(h.rotation.y, tgt, 0.2);
  }

  launch() {
    this.launching = true; this.launchT = 0;
    this.sfx.hit(60, 3, 0.9);
    const p = this.plant(), m = this.m;
    const e = Math.abs(p.W - m.target_W) / m.target_W;
    const acc = 50 * Math.max(0, 1 - e / 0.06);
    const margin = (m.T_max - p.T1) / m.T_max;
    const safe = 20 * Math.min(1, Math.max(0, margin) / 0.10);
    const wn = m.W_req / m.mdot_nom, w = p.W / Math.max(p.mdot, 1e-9);
    const eco = 30 * clamp((w / wn - 0.85) / (1.30 - 0.85), 0, 1);
    const score = Math.round(acc + safe + eco);
    const stars = score >= 90 ? 3 : score >= 70 ? 2 : 1;
    this.result = { score, stars, acc, safe, eco, p };
    this.progress[m.key] = Math.max(this.progress[m.key] || 0, stars);
    try { localStorage.setItem('turbine_ship_progress', JSON.stringify(this.progress)); } catch (err) { }
    if (this.tut >= 0) this.tut = this.tutSteps().length;
  }

  showResult() {
    if (!this.result) { this.returnToShip(); this.missionMenu(); return; }
    const r = this.result, m = this.m, p = r.p;
    this._ovOpen = true;
    const next = this.mi + 1 < this.M.length;
    this.overlay(`<h2>MISSION ${m.code} · ${m.title} · ${PLANETS[this.mi % PLANETS.length].name}</h2><h1>MISSION COMPLETE</h1>
      <div class="sg-stars">${'★'.repeat(r.stars)}${'☆'.repeat(3 - r.stars)}</div>
      <div class="sg-score">
        <div>Pump delivery</div><div>${fmt(p.x * 100, 1)} % (target ${fmt(m.target_x * 100)} %)</div>
        <div>Turbine inlet T₁</div><div>${fmt(p.T1)} K (blade limit ${fmt(m.T_max)} K)</div>
        <div>Heat Q̇ → shaft Ẇ</div><div>${this.pw(p.Q)} → ${this.pw(p.W)} (${fmt(p.W / Math.max(p.Q, 1) * 100, 1)} %)</div>
        <div>Accuracy</div><div>${fmt(r.acc)} / 50</div><div>Blade margin</div><div>${fmt(r.safe)} / 20</div><div>Gas economy</div><div>${fmt(r.eco)} / 30</div>
        <div><b>SCORE</b></div><div><b>${r.score} / 100</b></div>
      </div>
      ${this.fault ? `<p>Hidden fault this run: <b>${{ worn: 'worn blades (η × 0.7)', exhaust: 'blocked exhaust (+5 bar outlet)', wet: 'wet fuel (60 % heat)', leak: 'casing heat leak' }[this.fault]}</b>.</p>` : ''}
      <p style="color:#999">${m.lesson}</p>
      <div>${next ? '<button class="sg-btn" data-a="next">NEXT MISSION</button>' : ''}<button class="sg-btn ghost" data-a="retry">RETRY</button><button class="sg-btn ghost" data-a="menu">ALL MISSIONS</button></div>`);
    const q = (s) => this.ov.querySelector(s);
    if (next) q('[data-a=next]').onclick = () => { this.returnToShip(); this.startMission(this.mi + 1); };
    q('[data-a=retry]').onclick = () => { this.returnToShip(); this.startMission(this.mi); };
    q('[data-a=menu]').onclick = () => { this.returnToShip(); this.missionMenu(); };
  }

  fail(reason, detail) {
    if (this.failed) return;
    this.failed = true;
    this.sfx.hit(80, 1.5, 0.9); this.sfx.hit(3000, 0.6, 0.3);
    this.steam = 1;
    this.toast(reason, detail + ' · press R to retry or TAB for missions', 9000);
    this.objEl.innerHTML = `<div class="h" style="color:#ff6a5a">MISSION FAILED</div>${reason}: ${detail}<br><b>R</b> retry · <b>TAB</b> missions`;
  }

  // ------------------------------------------------------------------------------------ per-frame
  tick(dt, t) {
    const T = this.T;
    this.post.material.uniforms.time.value = t;
    this.portU.t.value = t;
    if (this.phase === 'build') this.tickBuild(dt, t);
    if (this.phase === 'planet') this.tickPlanet(dt, t);
    if (this.arrows) for (const a of this.arrows) a.material.opacity = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * 5 - a.userData.ph * 6), 3);
    if (this.phase === 'engine') this.tickEngine(dt, t);
    if (this.phase === 'home') { this.yaw = Math.PI + Math.sin(t * 0.1) * 0.4; this.pos = { x: 0, y: EYE, z: 2 + Math.sin(t * 0.05) }; }
    // camera
    const cam = this.camera;
    let sx = 0, sy = 0;
    if (this.shake > 0) { sx = (Math.random() - 0.5) * this.shake; sy = (Math.random() - 0.5) * this.shake; this.shake = Math.max(0, this.shake - dt * 0.4); }
    cam.position.set(this.pos.x + sx * 0.3, this.pos.y + (this.bob || 0) + sy * 0.3, this.pos.z);
    cam.rotation.set(0, 0, 0); cam.rotation.order = 'YXZ'; cam.rotation.y = this.yaw + sx * 0.3; cam.rotation.x = this.pitch + sy * 0.3;
    cam.updateMatrixWorld();
    if (this.zoom) {
      const z = this.zoom; z.k = clamp(z.k + (z.on ? dt : -dt) * 2.5, 0, 1);
      const e = z.k * z.k * (3 - 2 * z.k);
      const mp = new this.T.Vector3(), mq = new this.T.Quaternion(); this.monitor.getWorldPosition(mp); this.monitorG.getWorldQuaternion(mq);
      const fwd = new this.T.Vector3(0, 0, -1).applyQuaternion(mq);
      const eye = mp.clone().addScaledVector(fwd, 0.62);
      const look = new this.T.Matrix4().lookAt(eye, mp, new this.T.Vector3(0, 1, 0)), q = new this.T.Quaternion().setFromRotationMatrix(look);
      cam.position.lerp(eye, e); cam.quaternion.slerp(q, e); cam.updateMatrixWorld();
      if (!z.on && z.k <= 0) { this.zoom = null; this.objEl.style.visibility = this.hudEl.style.visibility = this.keysEl.style.visibility = ''; }
      const hide = z.on && z.k > 0.5; this.objEl.style.visibility = this.hudEl.style.visibility = this.keysEl.style.visibility = hide ? 'hidden' : '';
      this.promptEl.innerHTML = '';
    }
    this.updateHeld(dt, t);
    this.physics(dt);
    if (this.anim) {
      const a = this.anim; a.t += dt; const u = clamp(a.t / a.dur, 0, 1), e = u * u * (3 - 2 * u);
      a.obj.position.lerpVectors(a.from, a.to, e); a.obj.position.y += Math.sin(u * Math.PI) * 0.25;
      a.obj.rotation.y = lerp(a.r0, a.r1, e); a.obj.rotation.x = lerp(a.rx0, 0, e);
      if (u >= 1) { a.obj.position.copy(a.to); a.obj.rotation.set(0, a.r1, 0); this.anim = null; this.shake = 0.03; }
    }
    if (this.pipes.visible && this.pipeGrow < 1) { this.pipeGrow = Math.min(1, this.pipeGrow + dt * 0.6); this.pipes.position.y = (1 - this.pipeGrow) * 2.5; }
    if (this.playing()) this.prompt(); else this.promptEl.innerHTML = '';
    this.marker();
    this.hud();
    // render
    const R = this.renderer;
    R.setRenderTarget(this.rt); R.render(this.scene, cam);
    R.setRenderTarget(null); R.render(this.postScene, this.postCam);
  }

  tickBuild(dt, t) {
    this.walk(dt, (x, z) => this.walkable(x, z));
    // slots pulse
    for (const s of Object.values(this.slots)) { s.ring.material.opacity = 0.45 + 0.35 * Math.sin(t * 3); s.beam.material.opacity = 0.05 + 0.04 * Math.sin(t * 3); }
    if (this.waitSeat) {
      this.seatGlow.material.opacity = 0.5 + 0.4 * Math.sin(t * 4);
      if (Math.hypot(this.pos.x - C_ROOM.x, this.pos.z - C_ROOM.z) < 0.6) this.sealShip();
    }
    this.bulbLight.intensity = 3;
    this.sfx.set('hum', 0.05);
  }

  walk(dt, okFn) {
    const sp = (this.keys.shift ? 4.0 : 2.4) * (this.held && this.held.userData.part === 'furnace' ? 0.75 : 1);
    let fx = 0, fz = 0;
    if (this.keys.w || this.keys.arrowup) fz += 1; if (this.keys.s || this.keys.arrowdown) fz -= 1;
    if (this.keys.a || this.keys.arrowleft) fx -= 1; if (this.keys.d || this.keys.arrowright) fx += 1;
    const n = Math.hypot(fx, fz);
    if (n > 0) {
      const sy = Math.sin(this.yaw), cy = Math.cos(this.yaw);
      // camera looks along -z rotated by yaw: forward = (-sin yaw, -cos yaw)
      const dx = (-sy * fz + cy * fx) / n * sp * dt, dz = (-cy * fz - sy * fx) / n * sp * dt;
      const ok = okFn;
      if (ok(this.pos.x + dx, this.pos.z + dz)) { this.pos.x += dx; this.pos.z += dz; }
      else if (ok(this.pos.x + dx, this.pos.z)) this.pos.x += dx;
      else if (ok(this.pos.x, this.pos.z + dz)) this.pos.z += dz;
      this.walkT = (this.walkT || 0) + dt * sp * 2.2;
      this.bob = Math.sin(this.walkT) * 0.03;
      if (Math.sin(this.walkT) < -0.95 && !this._step) { this._step = 1; this.sfx.hit(140, 0.08, 0.15); } else if (Math.sin(this.walkT) > 0) this._step = 0;
    } else this.bob = lerp(this.bob || 0, 0, 0.1);
  }

  walkable(x, z) {
    if (Math.abs(x) <= 0.95 && z >= 0.4 && z <= 24.1) return true;
    if (Math.abs(x) <= 0.5 && z >= 23.9 && z <= 25.6) return true;
    const d = Math.hypot(x - C_ROOM.x, z - C_ROOM.z);
    if (d <= R_ROOM - 0.4) return true;
    return false;
  }

  updateHeld(dt, t) {
    const it = this.held; if (!it) return;
    const T = this.T, cam = this.camera;
    if (it.userData.part) {
      const dir = new T.Vector3(); cam.getWorldDirection(dir); dir.y = 0; dir.normalize();
      const tgt = cam.position.clone().add(dir.multiplyScalar(it.userData.part === 'furnace' ? 1.5 : 1.25));
      tgt.y = it.userData.part === 'furnace' ? 0.25 : 0.45 + Math.max(0, this.pitch) * 0.3;
      it.position.lerp(tgt, 0.18);
      it.rotation.y = lerp(it.rotation.y, this.yaw + Math.PI, 0.15);
      return;
    }
    // tools/wood: held in view
    const off = new T.Vector3(0.28, -0.32, -0.55);
    let rx = 0, ry = 0, rz = 0;
    if (it === this.shovel) { off.set(0.25, -0.18, -0.7); rx = -0.9; rz = 0.15; }
    if (it === this.axe) { off.set(0.3, -0.25, -0.55); rx = -0.2; rz = -0.3; }
    if (it.userData.item === 'log' || it.userData.item === 'split') { off.set(0.18, -0.3, -0.55); rz = Math.PI / 2; ry = 0.3; }
    if (this.swing) {
      const s = this.swing; s.t += dt; const u = clamp(s.t / 0.45, 0, 1);
      const k = Math.sin(u * Math.PI);
      if (s.kind === 'chop') { rx -= k * 1.6 - 0.8 * Math.sin(u * Math.PI * 2) * 0; off.y += k * 0.1; off.z -= k * 0.15; }
      if (s.kind === 'scoop') { rx += k * 0.6; off.y -= k * 0.15; }
      if (s.kind === 'toss') { rx -= k * 0.8; off.z -= k * 0.35; off.y += k * 0.12; }
      if (u >= 1) this.swing = null;
    }
    const p = off.clone().applyMatrix4(cam.matrixWorld);
    it.position.lerp(p, 0.5);
    const q = new T.Quaternion().setFromEuler(new T.Euler(rx, ry, rz, 'YXZ'));
    it.quaternion.slerp(cam.quaternion.clone().multiply(q), 0.5);
  }

  physics(dt) {
    const T = this.T;
    const list = [...this.items, this.axe, this.shovel].filter(o => o && o.userData.phys);
    for (const o of list) {
      const ph = o.userData.phys;
      ph.v.y -= 9.81 * dt;
      o.position.addScaledVector(ph.v, dt);
      o.rotation.x += ph.spin * dt;
      // furnace mouth: thrown wood goes in
      if ((o.userData.item === 'split' || o.userData.item === 'log') && this.phase === 'engine') {
        const f = this.parts.furnace, lp = f.worldToLocal(o.position.clone());
        if (this.doorOpen && Math.abs(lp.x) < 0.24 && lp.y > 0.2 && lp.y < 0.66 && lp.z > -0.7 && lp.z < -0.2) { this.consumeItem(o); this.addFuel(o.userData.item); continue; }
        if (!this.doorOpen && Math.abs(lp.x) < 0.3 && lp.y > 0.2 && lp.y < 0.66 && lp.z > -0.7 && lp.z < -0.45) { ph.v.z *= -0.3; ph.v.x *= -0.3; this.sfx.hit(250, 0.1, 0.4); }
      }
      const r = 0.06;
      if (o.position.y < r) {
        o.position.y = r;
        if (Math.abs(ph.v.y) > 1) this.sfx.hit(260, 0.08, Math.min(0.4, Math.abs(ph.v.y) * 0.08));
        ph.v.y *= -0.25; ph.v.x *= 0.6; ph.v.z *= 0.6; ph.spin *= 0.5;
        if (o.userData.item === 'split' || o.userData.item === 'log') { o.rotation.x = lerp(o.rotation.x, Math.PI / 2, 0.3); }
        if (o === this.shovel || o === this.axe) o.rotation.x = lerp(o.rotation.x, Math.PI / 2, 0.3);
        if (ph.v.length() < 0.15) { o.userData.phys = null; }
      }
      const dx = o.position.x - C_ROOM.x, dz = o.position.z - C_ROOM.z, d = Math.hypot(dx, dz);
      if (d > R_ROOM - 0.25) { const s = (R_ROOM - 0.25) / d; o.position.x = C_ROOM.x + dx * s; o.position.z = C_ROOM.z + dz * s; ph.v.x *= -0.3; ph.v.z *= -0.3; }
    }
    // dropped parts in the build phase fall to the floor
    for (const p of Object.values(this.parts)) {
      if (p.userData.drop && p !== this.held) { p.position.y = lerp(p.position.y, 0.0, 0.2); if (p.position.y < 0.01) p.userData.drop = false; }
    }
  }

  tickEngine(dt, t) {
    if (this.playing() && !(this.zoom && this.zoom.on)) this.walk(dt, (x, z) => Math.hypot(x - C_ROOM.x, z - C_ROOM.z) <= R_ROOM - 0.55);
    if (this.hatchOpen != null) { this.hatchOpen = Math.min(1, this.hatchOpen + dt * 0.8); this.innerDoor.position.x = -1.7 * this.hatchOpen; }
    const m = this.m; if (!m) return;
    this.easeValves(dt);
    const live = !this.failed && !this.done;
    // fuel burn
    // the fire settles to a steady heat rate; an open door lets heat escape and the rate falls
    if (this.doorOpen) this.Qset *= Math.exp(-0.08 * dt);
    this.Qeff += (this.Qset - this.Qeff) * clamp(dt / 3, 0, 1);
    this.updateDoor();
    const p = this.p = this.plant();
    // rotor spin-up (first-order lag toward x)
    this.rpm += (Math.max(p.x, 0) - this.rpm) * clamp(dt / 1.5, 0, 1);
    // part bulbs: orange blink until the part is in range, steady green when right
    this.inRange = {
      furnace: Math.abs(this.Qeff / m.sol_Q - 1) < 0.07,
      flow: Math.abs(this.mdot / m.sol_mdot - 1) < 0.05,
      pressure: Math.abs(this.P1 - m.sol_P) <= 0.6 * m.P_step,
    };
    for (const id of ['furnace', 'flow', 'pressure']) {
      const b = this.parts[id].userData.bulb; if (!b) continue;
      const act = id === 'furnace' || m.controls.includes(id);
      if (!act) { b.material.emissiveIntensity = 0; b.material.color.set(0x222222); continue; }
      if (this.inRange[id]) { b.material.color.set(0x40ff60); b.material.emissive.set(0x40ff60); b.material.emissiveIntensity = 2.2; }
      else { b.material.color.set(0xff8a20); b.material.emissive.set(0xff8a20); b.material.emissiveIntensity = Math.sin(t * 9) > 0 ? 3 : 0.1; }
    }
    if (this.timeLeft != null && live && !this.launching && this.grace < 8) {
      this.timeLeft -= dt;
      if (this.timeLeft <= 0) { this.timeLeft = 0; this.fail('OUT OF TIME', 'the pump never held its target'); }
    }
    // checks
    this.grace -= dt;
    const onT = Math.abs(p.W - m.target_W) / m.target_W <= m.tol && p.T1 <= m.T_max && p.x <= m.x_max && p.x >= m.x_min;
    if (live && !this.launching) {
      this.hold = onT ? this.hold + dt : Math.max(0, this.hold - dt * 2);
      if (this.hold >= this.holdNeed() && !this._readyT) { this._readyT = 1; this.sfx.beep(660, 0.2); setTimeout(() => this.sfx.beep(990, 0.3), 220); this.toast('TARGET REACHED', 'Pull the LAUNCH lever', 3000); }
      if (this.hold < this.holdNeed()) this._readyT = 0;
      if (this.grace <= 0 || this.tut >= 0 && this.tut >= 11) {
        const over = Math.max(0, p.T1 / m.T_max - 1) * 1.0 + Math.max(0, p.x / m.x_max - 1) * 2.0;
        this.dmg = over > 0 ? this.dmg + over * dt * 1.2 : Math.max(0, this.dmg - dt * 0.15);
        if (this.dmg >= 1) {
          if (p.T1 > m.T_max) this.fail('BLADES MELTED', `T₁ ${fmt(p.T1)} K stayed above the ${fmt(m.T_max)} K limit`);
          else this.fail('PUMP OVERSPEED', `the pump ran at ${fmt(p.x * 100)} % (limit ${fmt(m.x_max * 100)} %)`);
        }
      }
    }
    // tutorial
    if (this.tut >= 0) {
      const steps = this.tutSteps();
      if (this.tut < steps.length && steps[this.tut].done()) { this.tut++; this.sfx.beep(1200, 0.08, 0.08); this.objUpdate(); }
      // tutorial safety: no failure until the final steps
      if (this.tut < 11) this.dmg = 0;
    }
    // looking at the console
    const dir = new this.T.Vector3(); this.camera.getWorldDirection(dir);
    const toC = new this.T.Vector3(); this.crt.getWorldPosition(toC); toC.sub(this.camera.position).normalize();
    if (dir.dot(toC) > 0.95) this._lookedConsole = (this._lookedConsole || 0) + dt;
    // visuals: furnace
    const f = this.parts.furnace.userData, heat = clamp(this.Qeff / m.Q_nom, 0, 1.6);
    const n = Math.round(heat * 6);
    f.flames.forEach((s, i) => { s.visible = i < n && this.doorOpen; s.scale.set(0.08 + 0.04 * Math.random(), 0.12 + 0.12 * Math.random() * heat, 1); s.material.opacity = 0.5 + 0.3 * Math.random(); });
    f.embers.material.color.setRGB(Math.min(1, heat * 0.9), heat * 0.35, heat * 0.05);
    const fk = (0.15 + heat * 0.75) * (0.9 + 0.2 * Math.random()); f.fireMat.color.setRGB(fk, fk * 0.8, fk * 0.7);
    if (!this.furnLight) {
      this.furnLight = new this.T.PointLight(0xff7a30, 0, 7, 1.6); this.furnLight.castShadow = true; this.furnLight.shadow.mapSize.set(512, 512); this.furnLight.shadow.bias = -0.003;
      const fp = polar(LAYOUT.furnace, 1.6, 0.6); this.furnLight.position.set(fp.x, 0.6, fp.z); this.scene.add(this.furnLight);
    }
    this.furnLight.intensity = (0.5 + heat * (this.doorOpen ? 9 : 3.5)) * (0.85 + 0.3 * Math.random());
    this.sfx.set('fire', 0.05 + heat * (this.doorOpen ? 0.25 : 0.1));
    // turbine & pump spin
    this.spin = (this.spin || 0) + this.rpm * dt * 40;
    this.parts.turbine.userData.rotor.rotation.z = this.spin;
    this.parts.pump.userData.rotor.rotation.x = this.spin;
    this.sfx.set('whine', 0.02 + clamp(this.rpm, 0, 1.3) * 0.05); this.sfx.pitch(this.rpm);
    // bulb flicker + alarm
    if (this.bulbOff > 0) this.bulbOff -= dt;
    this.bulbLight.intensity = this.bulbOff > 0 ? (Math.random() < 0.3 ? 4 : 0.2) : 5 + (Math.random() < 0.015 ? -3.5 : 0) + 0.3 * Math.sin(t * 13);
    const danger = (p.T1 > m.T_max || p.x > m.x_max) && live;
    void danger;
    this.alarm.intensity = 0; this.beacon.material.emissiveIntensity = 0; this.redEl.style.opacity = 0;
    this.post.material.uniforms.hurt.value = 0;
    // gauges
    const g = this.gauges, set = (k, u) => { const o = g[k]; o.v = lerp(o.v, clamp(u, 0, 1.05), 0.12); o.piv.rotation.z = (-225 + 270 * o.v + 90) * DEG; };
    set('T1', (p.T1 - 250) / (m.T_max * 1.33 - 250));
    set('W', p.W / m.target_W / 1.33 * 1.0 + (Math.random() - 0.5) * 0.004);
    set('P', (this.P1 - 0) / (m.P_lo + m.P_clicks_max * m.P_step));
    set('M', this.mdot / m.flow_max);
    // CRT
    this._crtT = (this._crtT || 0) - dt;
    if (this._crtT <= 0) {
      this._crtT = 0.2; this.drawCRT(p, onT); this.drawScreens(p);
      this.hist.push({ t: (this.histT = (this.histT || 0) + 0.2), T1: p.T1, T2: p.T2, T2s: p.T2s, Q: p.Q, W: p.W, xp: p.x * 100, ex: p.mdot * m.cp * (p.T2 - m.Ts), loss: p.Qloss });
      if (this.hist.length > 600) this.hist.shift();
      this.drawGraphs();
    }
    // launch sequence
    if (this.launching) {
      this.launchT += dt;
      this.lever.rotation.x = lerp(this.lever.rotation.x, -0.6, 0.2);
      const L = clamp(this.launchT / 7, 0, 1);
      this.portU.launch.value = L;
      this.shake = Math.max(this.shake || 0, 0.05 + 0.25 * Math.sin(Math.min(L, 0.6) / 0.6 * Math.PI / 2) * (1 - L * 0.7));
      this.sfx.set('rumble', 0.6 * (1 - L * 0.6));
      this.post.material.uniforms.expo.value = 1.25 + 0.4 * Math.sin(t * 30) * (1 - L);
      if (this.launchT > 7.5 && !this.done) {
        // descent onto the next world
        const P = PLANETS[this.mi % PLANETS.length], D = clamp((this.launchT - 7.5) / 6, 0, 1);
        if (!this._descent) { this._descent = 1; this.portU.skyc.value.set(P.sky); this.portU.gnd.value.set(P.ground); this.toast('DESCENT', P.name + ' below', 2500); }
        this.portU.landP.value = D;
        this.sfx.set('rumble', 0.25 + 0.5 * D);
        this.shake = Math.max(this.shake || 0, 0.04 + 0.18 * D * D);
        if (D >= 1) this.impact();
      }
    }
    // steam / sparks on failure

  }

  drawCRT(p, onT) {
    const c = this.crtC, x = c.getContext('2d'), m = this.m, W = c.width, H = c.height;
    x.fillStyle = '#031208'; x.fillRect(0, 0, W, H);
    const G = '#7dff9a', D = '#2f8a48', R = '#ff6a50';
    x.fillStyle = G; x.font = 'bold 22px monospace';
    x.fillText(`MISSION ${m.code} ${m.title}`, 14, 30);
    x.font = '17px monospace'; x.fillStyle = D; x.fillText(m.vehicle.toUpperCase() + ' · ' + (m.gas || '').toUpperCase(), 14, 52);
    const row = (k, v, y, col = G) => { x.fillStyle = D; x.fillText(k, 14, y); x.fillStyle = col; x.textAlign = 'right'; x.fillText(v, W - 14, y); x.textAlign = 'left'; };
    row('HEAT Q', this.pw(p.Q), 84);
    row('FLOW m', p.mdot.toFixed(3) + ' kg/s', 106);
    row('INLET P1 / OUTLET P2', fmt(p.P1 / 1e5, 1) + ' / ' + fmt(p.P2 / 1e5, 1) + ' bar', 128);
    row('INLET T1', fmt(p.T1) + ' K', 150, p.T1 > m.T_max ? R : G);
    row('OUTLET T2', fmt(p.T2) + ' K', 172);
    row('SHAFT W', this.pw(p.W), 194);
    row('PUMP DELIVERY', fmt(p.x * 100, 1) + ' %', 216, onT ? G : p.x > m.x_max || p.x < m.x_min ? R : '#e8ff7a');
    // band bar
    const bx = 14, by = 236, bw = W - 28, bh = 22, span = 1.6;
    x.strokeStyle = D; x.strokeRect(bx, by, bw, bh);
    const X = (v) => bx + bw * clamp(v / span, 0, 1);
    x.fillStyle = 'rgba(125,255,154,.25)'; x.fillRect(X(m.target_x * (1 - m.tol)), by, X(m.target_x * (1 + m.tol)) - X(m.target_x * (1 - m.tol)), bh);
    x.fillStyle = 'rgba(255,90,70,.3)'; x.fillRect(X(m.x_max), by, bx + bw - X(m.x_max), bh); x.fillRect(bx, by, X(m.x_min) - bx, bh);
    x.fillStyle = '#fff'; x.fillRect(X(p.x) - 2, by - 4, 4, bh + 8);
    // blade bar
    x.fillStyle = D; x.fillText('BLADE TEMP', 14, 286);
    x.strokeStyle = D; x.strokeRect(150, 272, W - 164, 16);
    x.fillStyle = p.T1 > m.T_max ? R : p.T1 > 0.95 * m.T_max ? '#ffcf5a' : G; x.fillRect(150, 272, (W - 164) * clamp(p.T1 / m.T_max, 0, 1), 16);
    // status
    x.font = 'bold 20px monospace';
    let st = 'UNDER-POWERED', col = '#e8ff7a';
    if (this.failed) { st = 'FAILURE'; col = R; }
    else if (p.T1 > m.T_max) { st = 'BLADES OVERHEATING'; col = R; }
    else if (p.x > m.x_max) { st = 'PUMP OVERSPEED'; col = R; }
    else if (onT) { st = this.hold >= this.holdNeed() ? 'READY · PULL LAUNCH LEVER' : `ON TARGET · HOLD ${fmt(Math.max(0, this.holdNeed() - this.hold), 1)} s`; col = G; }
    else if (p.W > m.target_W) st = 'OVER-POWERED';
    if (this.launching) { st = this.launchT < 1 ? 'IGNITION' : 'LIFT-OFF'; col = G; }
    x.fillStyle = col; x.fillText(st, 14, 322);
    x.font = '15px monospace'; x.fillStyle = D;
    x.fillText(`FURNACE ${this.doorOpen ? 'DOOR OPEN · Q FALLING' : 'DOOR SHUT'} · FUEL ${this.fuel.length}${this.timeLeft != null ? ' · TIME ' + fmt(this.timeLeft) + ' s' : ''}`, 14, 348);
    if (this.fault) x.fillText('DIAG: CHECK P2, T2 AND CASING HEAT', 14, 368);
    // scanlines
    x.fillStyle = 'rgba(0,0,0,.25)'; for (let i = 0; i < H; i += 3) x.fillRect(0, i, W, 1);
    this.crtTex.needsUpdate = true;
  }

  hud() {
    if (this.phase !== 'engine' || !this.p || !this.hudOn) { this.hudEl.innerHTML = ''; return; }
    const p = this.p, m = this.m;
    this.hudEl.innerHTML = `<div class="r"><span>PUMP</span><span>${fmt(p.x * 100, 1)} %</span></div>
      <div class="r"><span>T1</span><span style="color:${p.T1 > m.T_max ? '#ff6a5a' : '#ddd'}">${fmt(p.T1)} / ${fmt(m.T_max)} K</span></div>
      <div class="r"><span>Q̇ → Ẇ</span><span>${this.pw(p.Q)} → ${this.pw(p.W)}</span></div>
      <div class="r"><span>HOLD</span><span>${fmt(Math.min(this.hold, 8), 1)} / 8 s</span></div>${this.timeLeft != null ? `<div class="r"><span>TIME</span><span style="color:${this.timeLeft < 30 ? '#ff6a5a' : '#ddd'}">${fmt(this.timeLeft)} s</span></div>` : ''}`;
  }

  marker() {
    const st = this.phase === 'engine' && this.tut >= 0 ? this.tutSteps()[this.tut] : null;
    let obj = st && st.target ? st.target() : null;
    if (this.phase === 'build' && !this.held) {
      // point to the nearest uninstalled part
      let best = null, bd = 1e9;
      for (const p of Object.values(this.parts)) if (!p.userData.installed) { const d = Math.hypot(p.position.x - this.pos.x, p.position.z - this.pos.z); if (d < bd) { bd = d; best = p; } }
      obj = bd > 2.5 ? best : null;
    }
    if (this.phase === 'build' && this.held) obj = this.slots[this.held.userData.part] ? this.slots[this.held.userData.part].g : null;
    if (this.waitSeat) obj = this.seatGlow;
    if (this.phase === 'planet') obj = this.planted ? null : this.flagRing;
    if (!obj || !this.playing()) { this.markEl.classList.add('off'); this.arrowEl.textContent = ''; return; }
    const T = this.T, v = new T.Vector3(); obj.getWorldPosition(v);
    if (obj === this.slots.furnace?.g || (this.held && obj.isGroup)) v.y += 1.0;
    v.y += 0.15;
    const pr = v.clone().project(this.camera);
    const W = this.root.clientWidth, H = this.root.clientHeight;
    const behind = pr.z > 1;
    if (!behind && Math.abs(pr.x) < 0.95 && Math.abs(pr.y) < 0.95) {
      this.markEl.classList.remove('off');
      this.markEl.style.left = ((pr.x + 1) / 2 * W) + 'px'; this.markEl.style.top = ((1 - pr.y) / 2 * H) + 'px';
      this.arrowEl.textContent = '';
    } else {
      this.markEl.classList.add('off');
      let ax = pr.x, ay = pr.y; if (behind) { ax = -ax; ay = -ay; }
      const a = Math.atan2(ay, ax), r = 0.85;
      this.arrowEl.textContent = '➤';
      this.arrowEl.style.left = ((Math.cos(a) * r + 1) / 2 * W) + 'px'; this.arrowEl.style.top = ((1 - Math.sin(a) * r) / 2 * H) + 'px';
      this.arrowEl.style.transform = `rotate(${-a}rad)`;
    }
  }
}
