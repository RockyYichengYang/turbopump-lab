"""
The plant diagram as a Streamlit component (components.v2, renders inline, no iframe).

* Live mode: shows the animated turbine diagram.
* Build mode: the same diagram with EMPTY SLOTS. A parts bin on the left holds the
  valve, heater, turbine, fuel pump and engine plus a few wrong parts. Drag each
  part into its slot. Wrong parts bounce back with a short explanation. When all
  five are placed the component reports assembled = True.
"""
from __future__ import annotations

import streamlit as st

CSS = r"""
:host { display:block; }
.wrap { display:flex; gap:14px; align-items:stretch; font-family:'JetBrains Mono', Menlo, monospace; color:#eee;
        user-select:none; -webkit-user-select:none; }
.wrap.build { flex-direction:column; }
.wrap.build .bin { width:auto; flex-direction:row; flex-wrap:wrap; justify-content:center; align-items:center; }
.wrap.build .bin .t { width:100%; }
.wrap.build .tile { width:96px; }
.bin { width:132px; flex:none; border:1px solid #1f1f1f; border-radius:18px; padding:12px 10px;
       background:rgba(255,255,255,.02); display:flex; flex-direction:column; gap:8px; }
.bin .t { font-size:10px; letter-spacing:.28em; color:#8a8a8a; text-align:center; margin-bottom:2px; }
.tile { border:1px solid #333; border-radius:12px; padding:6px 4px 5px; text-align:center; cursor:grab;
        touch-action:none; background:#050505; transition:border-color .15s, opacity .2s; }
.tile:hover { border-color:#fff; }
.tile svg { width:64px; height:38px; display:block; margin:0 auto; }
.tile span { font-size:9.5px; letter-spacing:.14em; color:#ddd; }
.tile.used { opacity:.15; pointer-events:none; }
.stage { flex:1; min-width:0; position:relative; }
.msg { position:absolute; left:50%; top:10px; transform:translateX(-50%); padding:8px 16px; border-radius:999px;
       font-size:11.5px; letter-spacing:.08em; background:#000; border:1px solid #fff; white-space:nowrap;
       opacity:0; transition:opacity .2s; pointer-events:none; z-index:3; max-width:92%; overflow:hidden;
       text-overflow:ellipsis; }
.msg.show { opacity:1; }
.msg.ok { background:#fff; color:#000; }
.ghost { position:fixed; z-index:9999; pointer-events:none; transform:translate(-50%,-50%) scale(1.15);
         border:1px solid #fff; border-radius:12px; background:#000; padding:6px; }
.ghost svg { width:72px; height:42px; display:block; }
.top { font-size:10.5px; letter-spacing:.24em; color:#9a9a9a; text-align:center; margin:0 0 8px; }
"""

JS = r"""
const ICONS = {
  valve:   '<path d="M8,19 L56,19" stroke="#555" stroke-width="3"/><path d="M22,11 L42,27 L42,11 L22,27 Z" fill="#000" stroke="#fff" stroke-width="2"/><line x1="32" y1="19" x2="32" y2="6" stroke="#fff" stroke-width="2"/><circle cx="32" cy="5" r="4" fill="none" stroke="#fff" stroke-width="2"/>',
  heater:  '<rect x="10" y="6" width="44" height="20" rx="5" fill="#000" stroke="#fff" stroke-width="2"/><path d="M15,16 q4,-6 8,0 t8,0 t8,0 t8,0" fill="none" stroke="#fff" stroke-width="1.4"/><path d="M22,36 Q27,24 32,36 Q37,26 42,36 Z" fill="#fff"/>',
  turbine: '<path d="M14,12 L50,2 L50,36 L14,26 Z" fill="#000" stroke="#fff" stroke-width="2"/><circle cx="32" cy="19" r="2.5" fill="#fff"/><g stroke="#fff" stroke-width="1.5"><line x1="32" y1="19" x2="40" y2="13"/><line x1="32" y1="19" x2="24" y2="25"/><line x1="32" y1="19" x2="38" y2="27"/><line x1="32" y1="19" x2="26" y2="11"/></g>',
  pump:    '<circle cx="32" cy="19" r="15" fill="#000" stroke="#fff" stroke-width="2"/><g stroke="#fff" stroke-width="2" fill="none"><path d="M32,19 Q38,12 43,15"/><path d="M32,19 Q26,26 21,23"/><path d="M32,19 Q39,26 37,32"/></g>',
  engine:  '<rect x="24" y="2" width="16" height="6" fill="#000" stroke="#fff" stroke-width="1.5"/><path d="M26,8 L38,8 L38,16 L35,19 Q44,28 46,36 L18,36 Q20,28 29,19 L26,16 Z" fill="#000" stroke="#fff" stroke-width="1.5"/>',
  compressor: '<path d="M14,2 L50,12 L50,26 L14,36 Z" fill="#000" stroke="#fff" stroke-width="2"/><text x="32" y="23" text-anchor="middle" style="font:600 8px monospace;fill:#fff">C</text>',
  nozzle:  '<path d="M8,6 L36,14 L56,10 L56,28 L36,24 L8,32 Z" fill="#000" stroke="#fff" stroke-width="2"/>',
  recup:   '<rect x="10" y="6" width="44" height="26" rx="4" fill="#000" stroke="#fff" stroke-width="2"/><path d="M14,14 L50,14 M50,24 L14,24" stroke="#fff" stroke-width="1.5"/><path d="M44,10 L50,14 L44,18 M20,20 L14,24 L20,28" fill="none" stroke="#fff" stroke-width="1.5"/>',
};
const NAMES = { valve:'VALVE', heater:'HEATER', turbine:'TURBINE', pump:'FUEL PUMP', engine:'ENGINE',
                compressor:'COMPRESSOR', nozzle:'NOZZLE', recup:'HEAT EXCH.' };
const WRONG = {
  compressor: 'A compressor USES shaft work. We need a device that MAKES it.',
  nozzle: 'A nozzle speeds gas up but makes no shaft work.',
  recup: 'No heat exchanger here: the exhaust is dumped overboard in this cycle.',
};
const RIGHT = { valve:'Valve sets the flow of gas into the line.', heater:'Heater adds Q̇ and raises T1.',
                turbine:'Turbine turns the gas energy into shaft work Ẇ.', pump:'Pump uses the shaft work to push fuel.',
                engine:'Engine burns the fuel the pump delivers.' };
const ORDER = ['valve','heater','compressor','turbine','nozzle','pump','recup','engine'];

export default function (component) {
  const { data, parentElement, setStateValue } = component;
  parentElement.querySelectorAll('.wrap, .top').forEach(e => e.remove());
  const build = !data.assembled;

  if (build) {
    const t = document.createElement('div');
    t.className = 'top';
    t.textContent = 'BUILD THE SYSTEM · DRAG EACH PART INTO ITS EMPTY SLOT';
    parentElement.appendChild(t);
  }
  const wrap = document.createElement('div');
  wrap.className = 'wrap';
  parentElement.appendChild(wrap);
  const stage = document.createElement('div');
  stage.className = 'stage';
  stage.innerHTML = data.html + '<div class="msg"></div>';
  const plant = stage.querySelector('.plantwrap');
  const msg = stage.querySelector('.msg');
  if (!build) { wrap.appendChild(stage); stage.querySelectorAll('.part').forEach(p => p.classList.add('placed')); return () => wrap.remove(); }

  plant.classList.add('asm');
  wrap.classList.add('build');
  const bin = document.createElement('div');
  bin.className = 'bin';
  bin.innerHTML = '<div class="t">PARTS</div>';
  wrap.appendChild(bin);
  wrap.appendChild(stage);

  const placed = new Set();
  let timer = null;
  const say = (text, ok) => {
    msg.textContent = text; msg.className = 'msg show' + (ok ? ' ok' : '');
    clearTimeout(timer); timer = setTimeout(() => { msg.className = 'msg'; }, 2600);
  };

  for (const id of ORDER) {
    const tile = document.createElement('div');
    tile.className = 'tile';
    tile.innerHTML = `<svg viewBox="0 0 64 38">${ICONS[id]}</svg><span>${NAMES[id]}</span>`;
    bin.appendChild(tile);
    tile.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      tile.setPointerCapture(e.pointerId);
      const ghost = document.createElement('div');
      ghost.className = 'ghost';
      ghost.innerHTML = `<svg viewBox="0 0 64 38">${ICONS[id]}</svg>`;
      wrap.appendChild(ghost);
      const slotAt = (x, y) => {
        for (const s of stage.querySelectorAll('.slot')) {
          const b = s.getBoundingClientRect();
          if (x > b.left && x < b.right && y > b.top && y < b.bottom) return s;
        }
        return null;
      };
      const move = (ev) => {
        ghost.style.left = ev.clientX + 'px'; ghost.style.top = ev.clientY + 'px';
        stage.querySelectorAll('.slot').forEach(s => s.classList.remove('hot'));
        const s = slotAt(ev.clientX, ev.clientY);
        if (s) s.classList.add('hot');
      };
      move(e);
      const up = (ev) => {
        tile.removeEventListener('pointermove', move);
        tile.removeEventListener('pointerup', up);
        tile.removeEventListener('pointercancel', up);
        ghost.remove();
        stage.querySelectorAll('.slot').forEach(s => s.classList.remove('hot'));
        const s = slotAt(ev.clientX, ev.clientY);
        if (!s) return;
        const want = s.dataset.slot;
        if (placed.has(want)) { say('That slot is already filled.'); return; }
        if (want === id) {
          placed.add(id);
          const part = stage.querySelector(`.part[data-part="${id}"]`);
          part.classList.add('placed', 'pop');
          s.style.display = 'none';
          const q = s.nextElementSibling; if (q && q.classList.contains('slotq')) q.style.display = 'none';
          tile.classList.add('used');
          say('✓ ' + RIGHT[id], true);
          if (placed.size === 5) {
            say('✓ SYSTEM ASSEMBLED · STARTING UP', true);
            setTimeout(() => setStateValue('assembled', true), 900);
          }
        } else {
          s.classList.remove('bad'); void s.getBBox(); s.classList.add('bad');
          say('✗ ' + (WRONG[id] || `The ${NAMES[id].toLowerCase()} doesn't go there. Follow the flow: gas in → … → engine.`));
        }
      };
      tile.addEventListener('pointermove', move);
      tile.addEventListener('pointerup', up);
      tile.addEventListener('pointercancel', up);
    });
  }
  return () => { clearTimeout(timer); wrap.remove(); };
}
"""

_plant = st.components.v2.component("turbine_plant", css=CSS, js=JS)


def plant(key: str, html: str, assembled: bool):
    return _plant(key=key, data={"html": html, "assembled": assembled},
                  default={"assembled": False}, on_assembled_change=lambda: None)


def build_done(key: str) -> bool:
    v = st.session_state.get(key)
    if v is None:
        return False
    v = v.get("assembled") if isinstance(v, dict) else getattr(v, "assembled", None)
    return bool(v)
