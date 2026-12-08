"""
Launch-sequence animation (HTML5 canvas, monochrome).

Plays back the flight solved in thermo/flight.py: countdown, ignition, fuel
draining from the propellant tank, lift-off, ascent through the clouds to space,
or the failure modes (pad abort, T/W < 1 hold-down, explosion).
"""
from __future__ import annotations

import json

from thermo.flight import FlightResult
from viz.theme import FONTS


def _downsample(seq, n):
    if len(seq) <= n:
        return [float(v) for v in seq]
    step = len(seq) / n
    return [float(seq[int(i * step)]) for i in range(n)] + [float(seq[-1])]


def launch_html(fr: FlightResult, x_flow: float, vehicle: str, engine_name: str,
                n_eng: int, height: int = 600) -> str:
    N = 600
    data = {
        "t": _downsample(fr.t, N), "h": _downsample(fr.h, N), "v": _downsample(fr.v, N),
        "a": _downsample(fr.a_g, N), "fuel": _downsample(fr.fuel, N), "q": _downsample(fr.q, N),
        "on": [1 if b else 0 for b in _downsample(fr.thrust_on, N)],
        "outcome": fr.outcome, "msg": fr.message, "event": float(fr.event_time), "liftoff": float(fr.liftoff_time),
        "h0": float(fr.h[0]) if fr.h else 0.0, "x": float(x_flow), "vehicle": vehicle.upper(), "engine": engine_name.upper(),
        "neng": n_eng, "goal": fr.goal_text.upper(), "achieved": fr.achieved_text, "met": bool(fr.goal_met),
        "apogee": float(fr.apogee_km), "tw": float(fr.liftoff_tw),
    }
    js = json.dumps(data)
    return f"""
<div id="wrap" style="position:relative;background:#000;border:1px solid #2a2a2a;">
<style>
 {FONTS}
 #wrap button {{ background:#000; color:#fff; border:1px solid #fff; font:600 11px 'JetBrains Mono',monospace;
   letter-spacing:.16em; padding:6px 12px; cursor:pointer; }}
 #wrap button:hover {{ background:#fff; color:#000; }}
 #ctrl {{ position:absolute; right:12px; bottom:12px; display:flex; gap:8px; }}
</style>
<canvas id="c" style="width:100%;height:{height}px;display:block"></canvas>
<div id="ctrl"><button id="rp">⟲ REPLAY</button><button id="sp">SPEED ×1</button></div>
</div>
<script>
const D = {js};
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
let W, H, dpr;
function size() {{ dpr = window.devicePixelRatio || 1; W = cv.clientWidth; H = cv.clientHeight;
  cv.width = W*dpr; cv.height = H*dpr; ctx.setTransform(dpr,0,0,dpr,0,0); }}
size(); window.addEventListener('resize', size);
const MONO = "'JetBrains Mono', monospace", ORB = "'Orbitron', sans-serif";
const tEnd = D.t[D.t.length-1] || 1;
const ground = D.h0 < 1;
let speedMul = 1;
const baseRate = Math.max(1, tEnd / 18);           // whole flight ≈ 18 s of playback
const COUNT = 3.0;                                 // countdown seconds
let start = performance.now();
const stars = Array.from({{length: 260}}, () => ({{x: Math.random(), y: Math.random(), s: Math.random()*1.6+0.2, b: Math.random()}}));
let parts = [], smoke = [], debris = [], flash = 0, exploded = false, lastShift = 0;

function interp(arr, t) {{
  if (t <= D.t[0]) return arr[0];
  if (t >= tEnd) return arr[arr.length-1];
  let lo = 0, hi = D.t.length-1;
  while (hi - lo > 1) {{ const m = (lo+hi)>>1; if (D.t[m] <= t) lo = m; else hi = m; }}
  const f = (t - D.t[lo]) / (D.t[hi] - D.t[lo] || 1);
  return arr[lo] + (arr[hi]-arr[lo]) * f;
}}
function onAt(t) {{ if (t < 0 || t > tEnd) return 0; let i = 0;
  while (i < D.t.length-1 && D.t[i+1] <= t) i++; return D.on[i]; }}

function drawRocket(cx, cy, fuel, burning, t) {{
  // cy = nozzle exit y. Body 26 wide, 150 tall
  const w = 26, hgt = 150, top = cy - hgt;
  ctx.save(); ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.fillStyle = '#000';
  // nose
  ctx.beginPath(); ctx.moveTo(cx - w/2, top + 34); ctx.quadraticCurveTo(cx - w/2, top + 6, cx, top - 6);
  ctx.quadraticCurveTo(cx + w/2, top + 6, cx + w/2, top + 34); ctx.closePath(); ctx.fill(); ctx.stroke();
  // body
  ctx.fillRect(cx - w/2, top + 34, w, hgt - 52); ctx.strokeRect(cx - w/2, top + 34, w, hgt - 52);
  // tank window with propellant level
  const tw0 = top + 46, th = hgt - 82;
  ctx.strokeStyle = '#777'; ctx.strokeRect(cx - w/2 + 5, tw0, w - 10, th);
  const lvl = th * Math.max(0, Math.min(1, fuel));
  const yl = tw0 + th - lvl;
  ctx.fillStyle = 'rgba(255,255,255,0.88)';
  ctx.beginPath(); ctx.moveTo(cx - w/2 + 6, tw0 + th);
  ctx.lineTo(cx - w/2 + 6, yl);
  for (let k = 0; k <= 8; k++) {{ const xx = cx - w/2 + 6 + (w-12)*k/8;
     ctx.lineTo(xx, yl + Math.sin(t*9 + k*1.3) * (burning ? 1.6 : 0.4)); }}
  ctx.lineTo(cx + w/2 - 6, tw0 + th); ctx.closePath(); ctx.fill();
  // feed line streak (fuel flowing to engine)
  if (burning && fuel > 0) {{
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.setLineDash([4,5]); ctx.lineDashOffset = -t*60;
    ctx.beginPath(); ctx.moveTo(cx, tw0 + th); ctx.lineTo(cx, cy - 16); ctx.stroke(); ctx.setLineDash([]);
  }}
  // fins
  ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.fillStyle = '#000';
  ctx.beginPath(); ctx.moveTo(cx - w/2, cy - 44); ctx.lineTo(cx - w/2 - 16, cy - 8); ctx.lineTo(cx - w/2, cy - 18); ctx.closePath(); ctx.fill(); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx + w/2, cy - 44); ctx.lineTo(cx + w/2 + 16, cy - 8); ctx.lineTo(cx + w/2, cy - 18); ctx.closePath(); ctx.fill(); ctx.stroke();
  // engine bell
  ctx.beginPath(); ctx.moveTo(cx - 6, cy - 18); ctx.lineTo(cx - 11, cy); ctx.lineTo(cx + 11, cy); ctx.lineTo(cx + 6, cy - 18); ctx.closePath(); ctx.fill(); ctx.stroke();
  // markings
  ctx.restore();
}}

function emit(cx, cy, alt, strength) {{
  const n = Math.round(10 * strength);
  const spread = 0.25 + Math.min(alt/60000, 1) * 1.6;   // plume widens in thin air
  for (let i = 0; i < n; i++) {{
    const a = Math.PI/2 + (Math.random()-0.5) * spread * 0.6;
    const sp = 6 + Math.random()*6*strength;
    parts.push({{x: cx + (Math.random()-0.5)*8, y: cy + 2, vx: Math.cos(a)*sp*0.4, vy: Math.sin(a)*sp, life: 1, r: 2 + Math.random()*3}});
  }}
}}

function frame(now) {{
  const wall = (now - start) / 1000;
  const tSim = (wall - COUNT) * baseRate * speedMul;
  ctx.clearRect(0,0,W,H);
  const t = Math.max(0, tSim);
  let h = interp(D.h, t), v = interp(D.v, t), acc = interp(D.a, t), fuel = interp(D.fuel, t), q = interp(D.q, t);
  let burning = tSim >= 0 && onAt(t) === 1;
  if (D.outcome === 'abort') burning = false;
  const rel = h - D.h0;

  // sky
  const altKm = h/1000;
  const sky = Math.max(0, 1 - altKm/45);
  const g = ctx.createLinearGradient(0,0,0,H);
  g.addColorStop(0, `rgb(${{Math.round(6+16*sky)}},${{Math.round(6+16*sky)}},${{Math.round(6+16*sky)}})`);
  g.addColorStop(1, `rgb(${{Math.round(10+40*sky)}},${{Math.round(10+40*sky)}},${{Math.round(10+40*sky)}})`);
  ctx.fillStyle = g; ctx.fillRect(0,0,W,H);
  const starA = Math.max(0.12, Math.min(1, (altKm - 5) / 40));
  for (const s of stars) {{
    const yy = ((s.y*H + rel*0.004) % H + H) % H;
    ctx.globalAlpha = starA * (0.4 + 0.6*s.b);
    ctx.fillStyle = '#fff'; ctx.fillRect(s.x*W, yy, s.s, s.s + Math.min(v*0.002, 6)*starA);
  }}
  ctx.globalAlpha = 1;

  // camera
  const padY = H*0.84, cx = W*0.40;
  let rocketY, shift;
  if (ground) {{ const climb = Math.min(rel, 230); rocketY = padY - climb; shift = Math.max(0, rel - 230); }}
  else {{ rocketY = H*0.62; shift = 0; }}
  const sy = (alt) => padY - alt + shift;   // world (m above pad) -> screen
  const dShift = Math.min(shift - lastShift, 14); lastShift = shift;
  for (const p of parts) p.y += dShift;
  for (const s of smoke) s.y += dShift;

  if (ground) {{
    // clouds band 1.5-3.5 km
    for (let k = 0; k < 7; k++) {{
      const ca = 1500 + k*330, yy = sy(ca);
      if (yy > -60 && yy < H+60) {{
        ctx.fillStyle = 'rgba(255,255,255,0.10)';
        for (let j = 0; j < 4; j++) {{ ctx.beginPath();
          ctx.ellipse(((k*173 + j*90) % (W+200)) - 100, yy + j*6, 90 + j*20, 14 + j*3, 0, 0, Math.PI*2); ctx.fill(); }}
      }}
    }}
    // ground, tower, pad
    const gy = sy(0);
    if (gy < H + 40) {{
      ctx.fillStyle = '#000'; ctx.fillRect(0, gy, W, H - gy + 40);
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke();
      ctx.strokeStyle = '#333'; for (let xx = -40; xx < W; xx += 16) {{ ctx.beginPath(); ctx.moveTo(xx, gy+2); ctx.lineTo(xx+14, gy+14); ctx.stroke(); }}
      // tower
      ctx.strokeStyle = '#bbb'; ctx.lineWidth = 1.5; const tx = cx - 70;
      ctx.strokeRect(tx, gy - 210, 22, 210);
      for (let yy = gy; yy > gy - 210; yy -= 16) {{ ctx.beginPath(); ctx.moveTo(tx, yy); ctx.lineTo(tx+22, yy-16); ctx.stroke(); }}
      ctx.beginPath(); ctx.moveTo(tx+22, gy-170); ctx.lineTo(cx-16, gy-170); ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.fillRect(cx - 40, gy - 6, 80, 6);
    }}
  }}

  // smoke at pad
  if (ground && burning && rel < 400 && Math.random() < 0.9) {{
    for (let k = 0; k < 3; k++) smoke.push({{x: cx + (Math.random()-0.5)*30, y: sy(0) - 6, vx: (Math.random()-0.5)*4, vy: -Math.random()*0.6, r: 8, life: 1}});
  }}
  for (const s of smoke) {{ s.x += s.vx; s.y += s.vy; s.r += 0.7; s.life -= 0.008; }}
  smoke = smoke.filter(s => s.life > 0 && s.r < 160);
  for (const s of smoke) {{ ctx.fillStyle = `rgba(200,200,200,${{0.10*s.life}})`; ctx.beginPath(); ctx.arc(s.x, s.y, s.r, 0, Math.PI*2); ctx.fill(); }}

  // explosion
  if (D.outcome === 'explosion' && tSim >= D.event && !exploded) {{
    exploded = true; flash = 1;
    for (let k = 0; k < 220; k++) {{ const a = Math.random()*Math.PI*2, sp = Math.random()*9;
      debris.push({{x: cx, y: rocketY - 70, vx: Math.cos(a)*sp, vy: Math.sin(a)*sp - 2, life: 1, r: Math.random()*3+1}}); }}
  }}
  // plume + rocket
  if (!exploded) {{
    const strength = (D.outcome === 'abort' ? 0 : Math.max(0.25, Math.min(D.x, 1.6)));
    if (burning) emit(cx, rocketY, h, strength);
  }}
  for (const p of parts) {{ p.x += p.vx; p.y += p.vy + (ground && rel < 1 ? 0 : 0); p.life -= 0.045; p.r += 0.35; }}
  parts = parts.filter(p => p.life > 0);
  for (const p of parts) {{ const c = Math.round(255*Math.min(1, p.life*1.4));
    ctx.fillStyle = `rgba(${{c}},${{c}},${{c}},${{p.life*0.9}})`; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI*2); ctx.fill(); }}
  if (burning && !exploded) {{ // hot core
    const L = 30 + 50*Math.min(D.x, 1.6);
    const gg = ctx.createLinearGradient(0, rocketY, 0, rocketY + L);
    gg.addColorStop(0, 'rgba(255,255,255,1)'); gg.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = gg; ctx.beginPath(); ctx.moveTo(cx-10, rocketY); ctx.lineTo(cx+10, rocketY);
    ctx.lineTo(cx + 3 + Math.random()*2, rocketY + L); ctx.lineTo(cx - 3 - Math.random()*2, rocketY + L); ctx.closePath(); ctx.fill();
  }}
  if (!exploded) drawRocket(cx, rocketY, fuel, burning, wall);
  for (const d of debris) {{ d.x += d.vx; d.y += d.vy; d.vy += 0.12; d.life -= 0.008; }}
  debris = debris.filter(d => d.life > 0);
  for (const d of debris) {{ ctx.fillStyle = `rgba(255,255,255,${{d.life}})`; ctx.fillRect(d.x, d.y, d.r, d.r); }}
  if (flash > 0) {{ ctx.fillStyle = `rgba(255,255,255,${{flash}})`; ctx.fillRect(0,0,W,H); flash -= 0.04; }}

  // altitude tape
  const tx = W - 70;
  ctx.strokeStyle = '#555'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(tx, 40); ctx.lineTo(tx, H-60); ctx.stroke();
  const span = Math.max(2, Math.pow(10, Math.floor(Math.log10(Math.max(altKm, 1)))));
  ctx.font = `400 10px ${{MONO}}`; ctx.fillStyle = '#9a9a9a';
  for (let k = -4; k <= 4; k++) {{ const val = Math.round(altKm/span)*span + k*span; if (val < 0) continue;
    const yy = H/2 - (val - altKm)/span * 50; if (yy < 40 || yy > H-60) continue;
    ctx.beginPath(); ctx.moveTo(tx, yy); ctx.lineTo(tx+8, yy); ctx.stroke(); ctx.fillText(val.toFixed(0)+' km', tx+12, yy+3); }}
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.moveTo(tx-2, H/2); ctx.lineTo(tx-12, H/2-6); ctx.lineTo(tx-12, H/2+6); ctx.fill();

  // HUD
  const tm = tSim < 0 ? `T-${{(-tSim/ (baseRate*speedMul)).toFixed(1)}}` : `T+${{t.toFixed(1)}} s`;
  ctx.fillStyle = 'rgba(0,0,0,0.55)'; ctx.fillRect(14, 14, 250, 150); ctx.strokeStyle = '#fff'; ctx.strokeRect(14, 14, 250, 150);
  ctx.fillStyle = '#fff'; ctx.font = `900 12px ${{ORB}}`; ctx.fillText(D.vehicle.slice(0, 30), 24, 34);
  ctx.font = `400 10px ${{MONO}}`; ctx.fillStyle = '#999'; ctx.fillText(`${{D.neng}} × ${{D.engine.slice(0, 26)}}`, 24, 50);
  const rows = [['MET', tm], ['ALTITUDE', `${{altKm.toFixed(altKm < 10 ? 2 : 1)}} km`], ['VELOCITY', `${{v.toFixed(0)}} m/s`],
                ['ACCEL', `${{(acc + (ground ? 1 : 0)).toFixed(2)}} g`], ['DYN. PRESS', `${{(q/1000).toFixed(1)}} kPa`],
                ['PUMP FLOW', `${{(D.x*100).toFixed(1)}} %`], ['LIFTOFF T/W', D.tw.toFixed(2)]];
  ctx.font = `400 11px ${{MONO}}`;
  rows.forEach((r, i) => {{ ctx.fillStyle = '#8a8a8a'; ctx.fillText(r[0], 24, 70 + i*13.5); ctx.fillStyle = '#fff'; ctx.fillText(r[1], 140, 70 + i*13.5); }});
  // fuel gauge
  const fx = W - 120, fy = 40, fh = 150;
  ctx.strokeStyle = '#fff'; ctx.strokeRect(fx, fy, 18, fh);
  ctx.fillStyle = '#fff'; ctx.fillRect(fx+2, fy + fh - (fh-4)*fuel - 2, 14, (fh-4)*fuel);
  ctx.font = `600 10px ${{MONO}}`; ctx.fillStyle = '#fff'; ctx.fillText('PROP', fx - 6, fy + fh + 14);
  ctx.fillText(`${{(fuel*100).toFixed(0)}}%`, fx - 2, fy + fh + 27);

  // countdown / status
  ctx.textAlign = 'center';
  if (tSim < 0) {{ const c = Math.ceil(-tSim / (baseRate*speedMul));
    ctx.font = `900 64px ${{ORB}}`; ctx.fillStyle = '#fff'; ctx.fillText(c > 0 ? String(c) : 'IGNITION', W*0.62, H*0.45); }}
  else if (tSim < 2.5*baseRate && D.outcome === 'flight' && rel < 5) {{
    ctx.font = `900 30px ${{ORB}}`; ctx.fillStyle = '#fff'; ctx.fillText(D.liftoff > 0.5 ? 'HOLD-DOWN · T/W < 1' : 'LIFTOFF', W*0.62, H*0.42); }}
  if (D.outcome === 'abort' && tSim >= 0) {{ ctx.font = `900 26px ${{ORB}}`; ctx.fillStyle = '#fff'; ctx.fillText('PAD ABORT', W*0.62, H*0.42); }}
  if (D.outcome === 'no_liftoff' && tSim >= 0) {{ ctx.font = `900 24px ${{ORB}}`; ctx.fillStyle = '#fff'; ctx.fillText('T/W < 1 · VEHICLE HELD ON PAD', W*0.62, H*0.40); }}
  if (exploded) {{ ctx.font = `900 22px ${{ORB}}`; ctx.fillStyle = '#fff'; ctx.fillText('RAPID UNSCHEDULED DISASSEMBLY', W*0.6, H*0.40); }}
  ctx.textAlign = 'left';

  // bottom status bar
  ctx.fillStyle = 'rgba(0,0,0,0.7)'; ctx.fillRect(0, H-40, W, 40); ctx.strokeStyle = '#333'; ctx.beginPath(); ctx.moveTo(0,H-40); ctx.lineTo(W,H-40); ctx.stroke();
  ctx.font = `400 11px ${{MONO}}`; ctx.fillStyle = '#cfcfcf';
  const done = tSim > tEnd || (D.outcome !== 'flight' && D.outcome !== 'no_liftoff' && tSim > 3);
  const msg = done ? D.msg : `OBJECTIVE · ${{D.goal}}`;
  ctx.fillText(msg.slice(0, Math.floor((W-280)/6.7)), 14, H-16);
  if (done && D.outcome === 'flight') {{
    ctx.fillStyle = D.met ? '#fff' : '#000'; ctx.strokeStyle = '#fff';
    ctx.fillRect(W*0.62 - 170, H*0.18, 340, 64); ctx.strokeRect(W*0.62 - 170, H*0.18, 340, 64);
    ctx.textAlign = 'center'; ctx.fillStyle = D.met ? '#000' : '#fff';
    ctx.font = `900 18px ${{ORB}}`; ctx.fillText(D.met ? 'OBJECTIVE ACHIEVED' : 'OBJECTIVE MISSED', W*0.62, H*0.18 + 27);
    ctx.font = `600 12px ${{MONO}}`; ctx.fillText(`${{D.achieved}} · ${{D.goal}}`, W*0.62, H*0.18 + 48); ctx.textAlign = 'left';
  }}
  requestAnimationFrame(frame);
}}
requestAnimationFrame(frame);
document.getElementById('rp').onclick = () => {{ start = performance.now(); parts = []; smoke = []; debris = []; flash = 0; exploded = false; lastShift = 0; }};
document.getElementById('sp').onclick = (e) => {{ speedMul = speedMul === 1 ? 2 : speedMul === 2 ? 4 : 1;
  e.target.textContent = 'SPEED ×' + speedMul; }};
</script>
"""
