"""
Animated turbine diagram (SVG + CSS), drawn like a textbook SSSF schematic.

  gas in -> inlet valve (pressure knob) -> heater with wood fire -> TURBINE -> exhaust (state 2)
                                                                   | shaft work -> fuel pump -> engine plume
Everything is driven by the solved state: the rotor spins with shaft power,
the gas streams move with mass flow, the fire grows with heat input and the
engine plume grows with propellant delivery.
"""
from __future__ import annotations

import math

from thermo.turbopump import PlantResult
from viz.theme import FONTS


def _blades(cx, cy, r, n=14):
    s = []
    for i in range(n):
        a = 2 * math.pi * i / n
        s.append(f'<line x1="{cx + .25*r*math.cos(a):.1f}" y1="{cy + .25*r*math.sin(a):.1f}" '
                 f'x2="{cx + .95*r*math.cos(a + .3):.1f}" y2="{cy + .95*r*math.sin(a + .3):.1f}"/>')
    return "".join(s)


TAG_AT = {"valve": (122, 112), "heater": (238, 146), "turbine": (471, 80), "exhaust": (590, 352),
          "pump": (690, 142), "engine": (888, 50)}



def _pipe(pts, w=16, flanges=(), flow_cls="gas", flow_end=None, fw=3):
    """Draw a steel pipe along the polyline pts: outer wall, bore, top highlight,
    bolted flanges at the given points, and the animated flow inside the bore."""
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    fpts = list(pts)
    if flow_end is not None:
        fpts[-1] = flow_end
    fd = "M" + " L".join(f"{x},{y}" for x, y in fpts)
    out = [f'<path d="{d}" stroke="#bdbdbd" stroke-width="{w + 3}" fill="none" stroke-linejoin="round"/>',
           f'<path d="{d}" stroke="#4a4a4a" stroke-width="{w}" fill="none" stroke-linejoin="round"/>',
           f'<path d="{d}" stroke="#0a0a0a" stroke-width="{w - 6}" fill="none" stroke-linejoin="round"/>']
    # specular highlight along the upper/left wall of each straight run
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        o = w / 2 - 1.5
        if y1 == y2:
            out.append(f'<line x1="{x1}" y1="{y1 - o}" x2="{x2}" y2="{y2 - o}" stroke="#fff" stroke-opacity=".55" stroke-width="1.2"/>')
        else:
            out.append(f'<line x1="{x1 - o}" y1="{y1}" x2="{x2 - o}" y2="{y2}" stroke="#fff" stroke-opacity=".55" stroke-width="1.2"/>')
    out.append(f'<path d="{fd}" stroke="#fff" stroke-width="{fw}" fill="none" class="{flow_cls}"/>')
    for fx, fy, vert in flanges:   # vert=True: flange across a horizontal pipe
        h = w + 12
        if vert:
            out.append(f'<rect x="{fx - 4}" y="{fy - h/2}" width="8" height="{h}" rx="1.5" fill="#2a2a2a" stroke="#d0d0d0" stroke-width="1.2"/>'
                       f'<circle cx="{fx}" cy="{fy - h/2 + 3.5}" r="1.4" fill="#d0d0d0"/><circle cx="{fx}" cy="{fy + h/2 - 3.5}" r="1.4" fill="#d0d0d0"/>')
        else:
            out.append(f'<rect x="{fx - h/2}" y="{fy - 4}" width="{h}" height="8" rx="1.5" fill="#2a2a2a" stroke="#d0d0d0" stroke-width="1.2"/>'
                       f'<circle cx="{fx - h/2 + 3.5}" cy="{fy}" r="1.4" fill="#d0d0d0"/><circle cx="{fx + h/2 - 3.5}" cy="{fy}" r="1.4" fill="#d0d0d0"/>')
    return "".join(out)

def _fail_tags(failed) -> str:
    out = []
    for slot in failed or ():
        if slot not in TAG_AT:
            continue
        x, y = TAG_AT[slot]
        out.append(f'<g class="blink"><rect x="{x-46}" y="{y-13}" width="92" height="20" rx="10" fill="#fff"/>'
                   f'<text x="{x}" y="{y+1}" text-anchor="middle" style="font:700 10.5px JetBrains Mono,monospace;'
                   f'fill:#000;letter-spacing:.12em">✕ FAILED</text></g>')
    return "".join(out)


def turbine_diagram_html(r: PlantResult, target_W: float, pressure_frac: float = 0.5, height: int = 420,
                         failed=()) -> str:
    sc, inp, t = r.sc, r.inp, r.turbine
    run = inp.running and inp.mdot > 0
    play = "running" if run else "paused"
    pr = max(r.power_ratio, 0.0)
    rotor = 0.9 / max(math.sqrt(pr), 0.08)
    gas = 1.4 / max(inp.mdot / sc.mdot, 0.08)
    prop = 1.4 / max(r.x, 0.08)
    fire = max(0.0, min(r.Q_fire / (2 * sc.Q_nom), 1.0)) if inp.running else 0.0
    fh = 6 + 64 * fire
    hot = max(0.0, min((r.T1 - 400) / max(sc.T_max - 400, 1), 1.3)) if run else 0.0
    over = r.T1 > sc.T_max and run
    plume = 0.0 if (not inp.running or r.x < sc.x_min or r.danger) else min(r.x, 1.4)
    lvl = r.level
    bfill, btxt = ("#fff", "#000") if lvl in ("success", "danger") else ("#000", "#fff")
    bdash = "6 4" if lvl == "caution" else "none"
    wheel = pressure_frac * 300
    err = (r.W - target_W) / target_W * 100 if target_W else 0
    return f"""
<div class="plantwrap" style="background:#000;border:1px solid #1c1c1c;border-radius:20px;overflow:hidden">
<style>
 {FONTS}
 .l {{ font:600 11px 'JetBrains Mono',monospace; fill:#fff; letter-spacing:.08em }}
 .v {{ font:400 11px 'JetBrains Mono',monospace; fill:#a5a5a5 }}
 .h {{ font:900 13px 'Orbitron',sans-serif; fill:#fff; letter-spacing:.18em }}
 .rot {{ transform-box:fill-box; transform-origin:center; animation:spin {rotor:.3f}s linear infinite; animation-play-state:{play} }}
 .gas {{ stroke-dasharray:3 10; stroke-linecap:round; animation:fl {gas:.3f}s linear infinite; animation-play-state:{play} }}
 .prop {{ stroke-dasharray:12 8; animation:fl {prop:.3f}s linear infinite; animation-play-state:{play} }}
 .flame {{ transform-box:fill-box; transform-origin:50% 100%; animation:fk .15s ease-in-out infinite alternate }}
 .plume {{ transform-box:fill-box; transform-origin:50% 0%; animation:pl .1s ease-in-out infinite alternate }}
 .puff {{ animation:pf 2.4s ease-out infinite; animation-play-state:{play} }}
 .blink {{ animation:bk .7s steps(2) infinite }}
 .slot {{ display:none }}
 .asm .slot {{ display:inline; fill:rgba(255,255,255,.03); stroke:#777; stroke-width:1.5; stroke-dasharray:6 5 }}
 .asm .slot.hot {{ stroke:#fff; fill:rgba(255,255,255,.10) }}
 .asm .slot.bad {{ animation:bad .4s }}
 .asm .slotq {{ display:inline }}
 .slotq {{ display:none; font:600 11px 'JetBrains Mono',monospace; fill:#777; letter-spacing:.12em }}
 .asm .part:not(.placed) {{ display:none }}
 .asm .live, .asm .gas, .asm .prop {{ animation-play-state:paused !important }}
 .asm .live {{ display:none }}
 .part.placed.pop {{ animation:pop .35s ease-out }}
 @keyframes pop {{ from {{ opacity:0 }} to {{ opacity:1 }} }}
 @keyframes bad {{ 0%,100% {{ transform:translateX(0) }} 25% {{ transform:translateX(-6px) }} 75% {{ transform:translateX(6px) }} }}
 @keyframes spin {{ to {{ transform:rotate(360deg) }} }}
 @keyframes fl {{ to {{ stroke-dashoffset:-52 }} }}
 @keyframes fk {{ from {{ transform:scale(1,1) }} to {{ transform:scale(.88,.84) }} }}
 @keyframes pl {{ from {{ transform:scale(1,{plume:.3f}) }} to {{ transform:scale(.95,{plume*.92:.3f}) }} }}
 @keyframes pf {{ 0% {{ transform:translate(0,0) scale(.4); opacity:.55 }} 100% {{ transform:translate(30px,34px) scale(2); opacity:0 }} }}
 @keyframes bk {{ 50% {{ opacity:.2 }} }}
</style>
<svg viewBox="0 20 1000 390" style="display:block;width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">
 <defs>
  <linearGradient id="fg" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <linearGradient id="pg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <radialGradient id="hg"><stop offset="0" stop-color="#fff" stop-opacity="{.1 + .5*min(hot,1):.2f}"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
  <marker id="ar" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 Z" fill="#fff"/></marker>
 </defs>

 <g class="live"><rect x="330" y="18" width="340" height="32" rx="16" fill="{bfill}" stroke="#fff" stroke-dasharray="{bdash}"/>
 <text x="500" y="39" text-anchor="middle" class="h {'blink' if lvl == 'danger' else ''}" style="fill:{btxt};font-size:12px">{r.status}</text></g>

 <!-- inlet line -->
 <text x="22" y="176" class="l">GAS IN</text>
 <text x="22" y="192" class="v">{inp.T_supply:.0f} K</text>
 {_pipe([(22, 206), (404, 206)], 16, [(94, 206, True), (150, 206, True), (172, 206, True), (304, 206, True), (396, 206, True)])}

 <rect class="slot" data-slot="valve" x="92" y="128" width="60" height="100" rx="10"/>
 <text class="slotq" x="122" y="250" text-anchor="middle">?</text>
 <rect class="slot" data-slot="heater" x="170" y="150" width="136" height="196" rx="12"/>
 <text class="slotq" x="238" y="210" text-anchor="middle">?</text>
 <rect class="slot" data-slot="turbine" x="392" y="96" width="158" height="230" rx="14"/>
 <text class="slotq" x="471" y="210" text-anchor="middle">?</text>
 <rect class="slot" data-slot="pump" x="642" y="158" width="96" height="124" rx="14"/>
 <text class="slotq" x="690" y="210" text-anchor="middle">?</text>
 <rect class="slot" data-slot="engine" x="810" y="60" width="160" height="240" rx="14"/>
 <text class="slotq" x="890" y="190" text-anchor="middle">?</text>

 <!-- pressure valve -->
 <g class="part" data-part="valve">
 <path d="M108,194 L136,218 L136,194 L108,218 Z" fill="#000" stroke="#fff" stroke-width="2"/>
 <line x1="122" y1="206" x2="122" y2="172" stroke="#fff" stroke-width="2"/>
 <g transform="rotate({wheel:.0f} 122 160)" stroke="#fff" stroke-width="2" fill="none">
   <circle cx="122" cy="160" r="13"/><line x1="109" y1="160" x2="135" y2="160"/><line x1="122" y1="147" x2="122" y2="173"/></g>
 <text x="122" y="136" text-anchor="middle" class="v">VALVE</text></g>

 <!-- heater + wood fire -->
 <g class="part" data-part="heater">
 <rect x="178" y="178" width="120" height="56" rx="10" fill="#000" stroke="#fff" stroke-width="2"/>
 <path d="M190,206 q9,-14 18,0 t18,0 t18,0 t18,0 t18,0" fill="none" stroke="#fff" stroke-width="1.5" opacity=".7"/>
 <text x="238" y="170" text-anchor="middle" class="l">HEATER</text>
 <g class="flame">
   <path d="M196,{290}  Q206,{290-fh:.1f} 216,290 Z" fill="url(#fg)"/>
   <path d="M220,{290}  Q238,{290-fh*1.3:.1f} 256,290 Z" fill="url(#fg)"/>
   <path d="M260,{290}  Q270,{290-fh*.9:.1f} 280,290 Z" fill="url(#fg)"/></g>
 <g stroke="#fff" stroke-width="1.5" fill="#000">
   <rect x="196" y="290" width="84" height="9" rx="4"/><rect x="204" y="299" width="68" height="9" rx="4"/></g>
 <line x1="186" y1="312" x2="290" y2="312" stroke="#555" stroke-width="2"/>
 <text x="238" y="334" text-anchor="middle" class="l">Q̇ {r.Q_fire/1e3:,.1f} kW</text></g>

 <!-- state 1 -->
 <text x="320" y="190" class="l">1</text>
 <text x="320" y="230" class="v">{inp.P1/1e5:.1f} bar</text>
 <text x="320" y="245" class="v">{r.T1:.0f} K</text>
 <text x="320" y="260" class="v">{inp.mdot:.3g} kg/s</text>

 <!-- turbine (textbook trapezoid) -->
 <g class="part" data-part="turbine">
 <circle cx="470" cy="206" r="96" fill="url(#hg)"/>
 <path d="M402,166 L540,116 L540,296 L402,246 Z" fill="#000" stroke="#fff" stroke-width="{3.5 if over else 2.5}" {'class="blink"' if over else ''}/>
 <g class="rot" stroke="#fff" stroke-width="2.4" stroke-linecap="round"><circle cx="471" cy="206" r="7" fill="#fff" stroke="none"/>{_blades(471, 206, 34)}</g>
 <text x="471" y="104" text-anchor="middle" class="h">TURBINE</text>
 <text x="471" y="318" text-anchor="middle" class="v">η {inp.eta:.2f}</text>
 <path d="M471,286 L471,340" stroke="#fff" stroke-width="1.5" stroke-dasharray="4 4" marker-end="url(#ar)" opacity="{1 if inp.Q_loss > 0 else .25}"/>
 <text x="480" y="356" class="v">Q̇ loss {inp.Q_loss/1e3:,.1f} kW</text></g>

 <!-- exhaust, state 2 -->
 {_pipe([(538, 272), (604, 272)], 16, [(547, 272, True), (598, 272, True)])}
 <path d="M606,258 L628,272 L606,286 Z" fill="#fff"/>
 <circle cx="634" cy="272" r="6" fill="#999" class="puff"/><circle cx="632" cy="272" r="4" fill="#ddd" class="puff" style="animation-delay:.8s"/>
 <text x="556" y="300" class="l">2 · EXHAUST OUT</text>
 <text x="556" y="316" class="v">{inp.P2/1e5:.2f} bar · {t.T_out:.0f} K</text>

 <!-- shaft -->
 <rect x="540" y="200" width="110" height="12" fill="#000" stroke="#fff" stroke-width="1.5"/>
 <line x1="540" y1="206" x2="650" y2="206" stroke="#fff" stroke-dasharray="2 7" class="gas"/>
 <g class="live"><text x="550" y="166" class="l">Ẇ {r.W/1e3:,.1f} kW</text>
 <text x="550" y="148" class="v">target {target_W/1e3:,.1f} kW ({err:+.1f}%)</text></g>

 <!-- pump (load) -->
 <g class="part" data-part="pump">
 <circle cx="690" cy="206" r="40" fill="#000" stroke="#fff" stroke-width="2"/>
 <g class="rot" stroke="#fff" stroke-width="3" fill="none"><path d="M690,206 Q705,190 718,196"/><path d="M690,206 Q676,222 662,216"/><path d="M690,206 Q706,222 702,236"/><path d="M690,206 Q674,190 678,176"/></g>
 <text x="690" y="270" text-anchor="middle" class="l">FUEL PUMP</text></g>

 <!-- feed to engine -->
 {_pipe([(728, 206), (790, 206), (790, 110), (848, 110)], 12, [(738, 206, True), (790, 160, False), (838, 110, True)], "prop", fw=2.5)}
 <text x="738" y="234" class="v live">{r.x*100:.0f} % fuel</text>

 <!-- engine -->
 <g class="part" data-part="engine">
 <rect x="846" y="96" width="84" height="22" rx="4" fill="#000" stroke="#fff" stroke-width="2"/>
 <path d="M856,118 L920,118 L920,176 Q920,192 902,202 L900,206 Q942,244 956,290 L820,290 Q834,244 876,206 L874,202 Q856,192 856,176 Z" fill="#000" stroke="#fff" stroke-width="2"/>
 <text x="888" y="84" text-anchor="middle" class="h">ENGINE</text>
 <g class="live"><g class="plume"><path d="M822,290 L954,290 Q934,360 888,400 Q842,360 822,290 Z" fill="url(#pg)"/>
   <path d="M850,290 L926,290 Q912,338 888,362 Q864,338 850,290 Z" fill="#fff" opacity=".85"/></g></g>
 </g>
 <g class="live">{_fail_tags(failed)}</g>
</svg></div>"""
