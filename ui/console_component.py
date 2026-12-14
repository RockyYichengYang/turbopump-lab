"""
Interactive operator console (Streamlit bidirectional component, components.v2).

* VALVES are handwheels: grab the wheel and spin it (clockwise = open / more).
  The mouse scroll wheel also turns it. Each 30 degrees of rotation is one step.
* The FIRE is fed by dragging sticks from the woodpile into the fire pit.
  A bundle adds 5 logs at once. Drag a log out of the pit to remove it.

The component reports {pressure, flow, logs} (integer steps) back to Python.
"""
from __future__ import annotations

import streamlit as st

CSS = r"""
:host { display:block; }
.root { display:flex; gap:22px; flex-wrap:wrap; justify-content:center; padding:6px 0 4px;
        font-family:'JetBrains Mono', Menlo, monospace; color:#f2f2f2; user-select:none; -webkit-user-select:none; }
.panel { flex:1 1 250px; max-width:360px; border:1px solid #1f1f1f; border-radius:20px; padding:16px 14px 14px;
         background:rgba(255,255,255,.02); text-align:center; position:relative; }
.panel.fire { flex:2 1 420px; max-width:520px; }
.panel.locked { opacity:.32; }
.panel.locked * { pointer-events:none !important; }
.lab { font-size:11px; letter-spacing:.28em; color:#9a9a9a; text-transform:uppercase; }
.val { font-size:22px; margin-top:6px; color:#fff; }
.sub { font-size:11px; color:#777; margin-top:3px; letter-spacing:.06em; }
.lock { position:absolute; top:12px; right:16px; font-size:10px; letter-spacing:.2em; color:#888; }
.wheel { width:180px; height:180px; margin:6px auto 0; display:block; cursor:grab; touch-action:none; }
.wheel.drag { cursor:grabbing; }
.bar { height:4px; background:#1c1c1c; border-radius:2px; margin:10px 18px 0; overflow:hidden; }
.bar i { display:block; height:100%; background:#fff; }
.hint { font-size:10px; color:#666; margin-top:8px; letter-spacing:.12em; }
.yard { display:flex; align-items:flex-end; justify-content:space-between; gap:14px; margin-top:8px; }
.pile { width:150px; height:170px; position:relative; }
.pit  { flex:1; height:200px; position:relative; border-radius:16px; transition:background .15s, box-shadow .15s; }
.pit.hover { background:rgba(255,255,255,.05); box-shadow:inset 0 0 0 1px #fff; }
.stick { position:absolute; height:12px; border-radius:6px; background:#0c0c0c; border:1.5px solid #e9e9e9;
         cursor:grab; touch-action:none; }
.stick:after { content:""; position:absolute; right:6px; top:2px; width:5px; height:5px; border-radius:50%; border:1px solid #888; }
.bundle { position:absolute; left:10px; bottom:8px; width:130px; height:46px; cursor:grab; touch-action:none; }
.bundle .stick { position:absolute; cursor:inherit; pointer-events:none; }
.bundle span { position:absolute; left:0; right:0; top:-16px; font-size:10px; color:#aaa; letter-spacing:.2em; }
.ghost { position:fixed; z-index:9999; pointer-events:none; transform:translate(-50%,-50%) rotate(-12deg); }
.flames { position:absolute; left:0; right:0; bottom:46px; height:150px; pointer-events:none; }
.fl { transform-origin:50% 100%; animation:fk .17s ease-in-out infinite alternate; }
.fl2 { transform-origin:50% 100%; animation:fk .23s ease-in-out infinite alternate-reverse; }
@keyframes fk { from { transform:scale(1,1); } to { transform:scale(.9,.84); } }
.spark { position:absolute; width:3px; height:3px; background:#fff; border-radius:50%; animation:sp 1.6s linear infinite; opacity:0; }
@keyframes sp { 0% { transform:translateY(0); opacity:.9; } 100% { transform:translateY(-120px); opacity:0; } }
.ring { position:absolute; left:50%; bottom:22px; transform:translateX(-50%); width:78%; height:22px;
        border:1.5px solid #555; border-radius:50%; }
"""

JS = r"""
export default function (component) {
  const { data, parentElement, setStateValue } = component;
  const old = parentElement.querySelector('.root');
  if (old) old.remove();
  const root = document.createElement('div');
  root.className = 'root';
  parentElement.appendChild(root);

  const state = Object.assign({}, data.state);
  const commit = () => setStateValue('value', Object.assign({}, state));
  const cleanups = [];

  // ------------------------------------------------------------------ valves
  for (const v of data.valves) {
    const p = document.createElement('div');
    p.className = 'panel' + (v.locked ? ' locked' : '');
    p.innerHTML = `
      ${v.locked ? '<div class="lock">LOCKED</div>' : ''}
      <div class="lab">${v.label}</div>
      <svg class="wheel" viewBox="0 0 200 200">
        <circle cx="100" cy="100" r="92" fill="none" stroke="#1d1d1d" stroke-width="2"/>
        <g class="ticks"></g>
        <g class="hw">
          <circle cx="100" cy="100" r="74" fill="none" stroke="#fff" stroke-width="9"/>
          <circle cx="100" cy="100" r="74" fill="none" stroke="#000" stroke-width="3" stroke-dasharray="2 9"/>
          ${[0,60,120,180,240,300].map(a => `<line x1="100" y1="100" x2="${100+70*Math.cos(a*Math.PI/180)}" y2="${100+70*Math.sin(a*Math.PI/180)}" stroke="#fff" stroke-width="6" stroke-linecap="round"/>`).join('')}
          <circle cx="100" cy="100" r="16" fill="#000" stroke="#fff" stroke-width="4"/>
          <circle cx="100" cy="26" r="9" fill="#fff"/>
        </g>
      </svg>
      <div class="val"></div>
      <div class="sub">${v.sub}</div>
      <div class="bar"><i></i></div>
      <div class="hint">${v.locked ? '' : 'DRAG TO TURN · SCROLL WORKS TOO'}</div>`;
    root.appendChild(p);
    const svg = p.querySelector('svg'), hw = p.querySelector('.hw');
    const valEl = p.querySelector('.val'), barEl = p.querySelector('.bar i');
    const ticks = p.querySelector('.ticks');
    for (let i = 0; i < 36; i++) {
      const a = i * 10 * Math.PI / 180, r1 = 86, r2 = i % 3 === 0 ? 92 : 89;
      ticks.insertAdjacentHTML('beforeend', `<line x1="${100+r1*Math.cos(a)}" y1="${100+r1*Math.sin(a)}" x2="${100+r2*Math.cos(a)}" y2="${100+r2*Math.sin(a)}" stroke="#444" stroke-width="1.5"/>`);
    }
    const DEG = 30;
    let val = state[v.id], angle = val * DEG;
    const fmt = (n) => (v.lo + n * v.step).toFixed(v.dec) + ' ' + v.unit;
    const draw = () => {
      hw.setAttribute('transform', `rotate(${angle} 100 100)`);
      valEl.textContent = fmt(val);
      barEl.style.width = (100 * (val - v.min) / Math.max(v.max - v.min, 1)) + '%';
    };
    draw();
    if (v.locked) continue;

    let dragging = false, prev = 0, startVal = 0, acc = 0;
    const ang = (e) => {
      const b = svg.getBoundingClientRect();
      return Math.atan2(e.clientY - (b.top + b.height / 2), e.clientX - (b.left + b.width / 2)) * 180 / Math.PI;
    };
    svg.addEventListener('pointerdown', (e) => {
      dragging = true; svg.classList.add('drag'); svg.setPointerCapture(e.pointerId);
      prev = ang(e); startVal = val; acc = 0; e.preventDefault();
    });
    svg.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      const a = ang(e); let d = a - prev;
      if (d > 180) d -= 360; if (d < -180) d += 360;
      prev = a; acc += d;
      const raw = startVal * DEG + acc;
      const lo = v.min * DEG, hi = v.max * DEG;
      angle = Math.max(lo, Math.min(hi, raw));
      val = Math.round(angle / DEG);
      draw();
    });
    const end = () => {
      if (!dragging) return;
      dragging = false; svg.classList.remove('drag');
      angle = val * DEG; draw();
      if (val !== state[v.id]) { state[v.id] = val; commit(); }
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    let t = null;
    svg.addEventListener('wheel', (e) => {
      e.preventDefault();
      val = Math.max(v.min, Math.min(v.max, val + (e.deltaY < 0 ? 1 : -1)));
      angle = val * DEG; draw();
      clearTimeout(t);
      t = setTimeout(() => { if (val !== state[v.id]) { state[v.id] = val; commit(); } }, 450);
    }, { passive: false });
    cleanups.push(() => clearTimeout(t));
  }

  // ------------------------------------------------------------------ fire
  const f = data.fire;
  const fp = document.createElement('div');
  fp.className = 'panel fire' + (f.locked ? ' locked' : '');
  fp.innerHTML = `
    ${f.locked ? '<div class="lock">LOCKED</div>' : ''}
    <div class="lab">Fire · heat added Q̇</div>
    <div class="yard">
      <div class="pile"></div>
      <div class="pit"><div class="flames"></div><div class="ring"></div><div class="logs"></div></div>
    </div>
    <div class="val"></div>
    <div class="sub">${f.sub}</div>
    <div class="hint">${f.locked ? '' : 'DRAG STICKS INTO THE FIRE · DRAG A LOG OUT TO REMOVE IT'}</div>`;
  root.appendChild(fp);
  const pile = fp.querySelector('.pile'), pit = fp.querySelector('.pit');
  const flames = fp.querySelector('.flames'), logsEl = fp.querySelector('.logs'), fval = fp.querySelector('.val');

  const stickHTML = (w, rot) => `<div class="stick" style="width:${w}px;transform:rotate(${rot}deg)"></div>`;

  const drawFire = () => {
    const n = state.logs;
    const s = Math.min(n / (f.nominal * 2), 1);
    const h = n === 0 ? 0 : 30 + 120 * Math.min(n / (f.nominal * 1.3), 1);
    const w = 40 + 140 * Math.min(n / f.nominal, 1.4);
    flames.innerHTML = n === 0 ? '' : `
      <svg viewBox="0 0 300 150" width="100%" height="150" preserveAspectRatio="xMidYMax meet">
        <defs><linearGradient id="g" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#fff"/>
          <stop offset=".55" stop-color="#bdbdbd" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
        <g class="fl"><path d="M${150-w/2},150 Q${150-w/3},${150-h*0.7} ${150-w/8},150 Z" fill="url(#g)"/></g>
        <g class="fl2"><path d="M${150-w/3},150 Q150,${150-h} ${150+w/3},150 Z" fill="url(#g)"/></g>
        <g class="fl"><path d="M${150+w/8},150 Q${150+w/3},${150-h*0.75} ${150+w/2},150 Z" fill="url(#g)"/></g>
        <g class="fl2"><path d="M${150-w/6},150 Q150,${150-h*0.5} ${150+w/6},150 Z" fill="#fff" opacity=".9"/></g>
      </svg>` + Array.from({length: Math.min(n, 14)}, (_, i) =>
        `<div class="spark" style="left:${35 + (i * 37) % 30}%;bottom:${10 + (i*13)%30}px;animation-delay:${(i*0.23)%1.6}s"></div>`).join('');
    // logs stacked in the pit
    logsEl.innerHTML = '';
    const shown = Math.min(n, 21), perRow = 6;
    for (let i = 0; i < shown; i++) {
      const row = Math.floor(i / perRow), col = i % perRow;
      const d = document.createElement('div');
      d.className = 'stick inpit';
      d.style.width = '62px';
      d.style.left = `calc(50% - 150px + ${col * 46 + (row % 2) * 22}px)`;
      d.style.bottom = `${16 + row * 11}px`;
      d.style.transform = `rotate(${(i * 37) % 2 ? -8 : 8}deg)`;
      logsEl.appendChild(d);
      if (!f.locked) makeDraggable(d, -1);
    }
    fval.textContent = `${n} logs · ${(n * f.q_log).toFixed(f.q_dec)} ${f.q_unit}`;
  };

  // woodpile: a few loose sticks + one bundle of 5
  const loose = [[10,140,110,-4],[20,126,118,3],[6,112,104,-2],[18,98,112,5],[12,84,108,-6],[24,70,96,2]];
  for (const [x, y, w, r] of loose) {
    const d = document.createElement('div');
    d.className = 'stick';
    d.style.left = x + 'px'; d.style.top = (y - 70) + 'px'; d.style.width = w + 'px';
    d.style.transform = `rotate(${r}deg)`;
    pile.appendChild(d);
    if (!f.locked) makeDraggable(d, 1);
  }
  const bundle = document.createElement('div');
  bundle.className = 'bundle';
  bundle.innerHTML = '<span>BUNDLE ×5</span>' + [0,1,2,3,4].map(i =>
    `<div class="stick" style="left:${4 + (i%2)*6}px;top:${i*7}px;width:118px"></div>`).join('');
  pile.appendChild(bundle);
  if (!f.locked) makeDraggable(bundle, 5);

  function makeDraggable(el, delta) {
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      const ghost = document.createElement('div');
      ghost.className = 'ghost';
      ghost.innerHTML = Math.abs(delta) > 1
        ? [0,1,2,3,4].map(i => `<div class="stick" style="position:relative;width:100px;margin:2px 0;transform:none"></div>`).join('')
        : `<div class="stick" style="position:relative;width:100px;transform:none"></div>`;
      root.appendChild(ghost);
      const move = (ev) => {
        ghost.style.left = ev.clientX + 'px'; ghost.style.top = ev.clientY + 'px';
        const b = pit.getBoundingClientRect();
        const inside = ev.clientX > b.left && ev.clientX < b.right && ev.clientY > b.top && ev.clientY < b.bottom;
        pit.classList.toggle('hover', delta > 0 && inside);
        el.style.opacity = '.25';
      };
      move(e);
      const up = (ev) => {
        el.removeEventListener('pointermove', move);
        el.removeEventListener('pointerup', up);
        el.removeEventListener('pointercancel', up);
        ghost.remove(); pit.classList.remove('hover'); el.style.opacity = '';
        const b = pit.getBoundingClientRect();
        const inside = ev.clientX > b.left && ev.clientX < b.right && ev.clientY > b.top && ev.clientY < b.bottom;
        let n = state.logs;
        if (delta > 0 && inside) n = Math.min(f.max, n + delta);
        if (delta < 0 && !inside) n = Math.max(0, n - 1);
        if (n !== state.logs) { state.logs = n; drawFire(); commit(); }
      };
      el.addEventListener('pointermove', move);
      el.addEventListener('pointerup', up);
      el.addEventListener('pointercancel', up);
    });
  }

  drawFire();
  return () => { cleanups.forEach(c => c()); root.remove(); };
}
"""

_console = st.components.v2.component("turbine_console", css=CSS, js=JS)


def console(key: str, state: dict, valves: list[dict], fire: dict, on_change):
    """Mount the console. state = {'pressure': int, 'flow': int, 'logs': int}."""
    return _console(key=key, data={"state": state, "valves": valves, "fire": fire},
                    default={"value": state}, on_value_change=on_change)
