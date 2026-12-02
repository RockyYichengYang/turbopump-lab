"""
Animated monochrome system diagram (SVG + CSS) of the full turbopump plant.

Everything moves according to the solved thermodynamic state:
  * valve handwheels are drawn at their opening angle
  * burner flames grow with the heat-release rate Q_dot
  * turbine and pump rotors spin at a rate proportional to shaft speed N
  * drive-gas and propellant streams move at a rate proportional to mass flow
  * the engine plume length scales with delivered flow; faults shake the rig
"""
from __future__ import annotations

import math

from thermo.turbopump import SystemResult
from viz.theme import FONTS


def _blades(cx, cy, r, n=16):
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x1, y1 = cx + 0.28 * r * math.cos(a), cy + 0.28 * r * math.sin(a)
        x2, y2 = cx + 0.92 * r * math.cos(a + 0.3), cy + 0.92 * r * math.sin(a + 0.3)
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')
    return "".join(out)


def _vanes(cx, cy, r, n=6):
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x1, y1 = cx + 0.2 * r * math.cos(a), cy + 0.2 * r * math.sin(a)
        xm, ym = cx + 0.62 * r * math.cos(a + 0.55), cy + 0.62 * r * math.sin(a + 0.55)
        x2, y2 = cx + 0.92 * r * math.cos(a + 1.25), cy + 0.92 * r * math.sin(a + 1.25)
        out.append(f'<path d="M{x1:.1f},{y1:.1f} Q{xm:.1f},{ym:.1f} {x2:.1f},{y2:.1f}"/>')
    return "".join(out)


def _valve(x, y, opening, label, vertical=False, active=True):
    """Bow-tie valve body on the pipe with a handwheel on a stem, rotated by opening."""
    ang = opening * 300.0
    rot = "rotate(90 %.1f %.1f)" % (x, y) if vertical else ""
    stroke = "#fff" if active else "#666"
    sx, sy = (x + 26, y) if vertical else (x, y - 24)
    stem = (f'<line x1="{x}" y1="{y}" x2="{sx}" y2="{sy}" stroke="{stroke}" stroke-width="2"/>')
    spokes = "".join(f'<line x1="{sx}" y1="{sy}" x2="{sx + 11*math.cos(math.radians(a + ang)):.1f}" '
                     f'y2="{sy + 11*math.sin(math.radians(a + ang)):.1f}"/>' for a in (0, 90, 180, 270))
    lx, ly = (sx + 18, sy + 4) if vertical else (sx, sy - 18)
    anchor = "start" if vertical else "middle"
    return f"""
    <g transform="{rot}"><path d="M{x-11},{y-8} L{x+11},{y+8} L{x+11},{y-8} L{x-11},{y+8} Z" fill="#000" stroke="{stroke}" stroke-width="2"/></g>
    {stem}
    <g stroke="{stroke}" stroke-width="2" fill="none"><circle cx="{sx}" cy="{sy}" r="12"/>{spokes}</g>
    <text x="{lx}" y="{ly}" class="lbl" text-anchor="{anchor}">{label} {opening*100:.0f}%</text>"""


def engine_diagram_html(r: SystemResult, nominal_mdot_t: float, Q_ref: float, valves=None,
                        active: list | None = None, height: int = 540) -> str:
    inp, spec = r.inputs, r.spec
    running = inp.running
    act = set(active or [])
    n_ratio = r.N_rpm / spec.N_nom_rpm if spec.N_nom_rpm else 0.0
    fault = bool(r.hard_violations) and running
    starving = running and r.x < spec.x_min
    play = "running" if running else "paused"
    rotor_period = 0.8 / max(n_ratio, 0.06)
    gas_period = 1.4 / max(inp.mdot_t / max(nominal_mdot_t, 1e-9), 0.06)
    prop_period = 1.4 / max(r.x, 0.06)

    # burner flame size from heat release
    qf = max(0.0, min(inp.burner_Q / max(Q_ref, 1.0), 1.0)) if running else 0.0
    flame_h = 8 + 62 * qf
    # turbine casing glow from T1
    glow = max(0.0, min((inp.T_t_in - 500) / max(spec.T_turb_max - 500, 1), 1.3)) if running else 0.0
    glow_op = 0.15 + 0.55 * min(glow, 1.0)
    over_t = running and inp.T_t_in > spec.T_turb_max

    plume = 0.0 if (not running or starving or fault) else max(0.15, min(r.x, 1.7))
    shock = running and r.x > inp.target_frac + 0.03 and not fault
    shake = "shake .11s infinite" if fault else "none"

    lvl = r.status_level if running else "info"
    banner_fill = "#ffffff" if lvl == "danger" else "#000"
    banner_txt_col = "#000" if lvl == "danger" else "#fff"
    banner_dash = "6 4" if lvl == "caution" else "none"
    banner = r.status if running else "STANDBY · PRESS START TO OPEN THE GAS-GENERATOR VALVE"

    v = valves
    gv = lambda k, default: getattr(v, k) if v is not None else default
    t, p = r.turbine, r.pump

    svg = f"""
<div style="background:#000;border:1px solid #2a2a2a;position:relative;">
<style>
  {FONTS}
  .lbl {{ font: 600 10.5px 'JetBrains Mono', monospace; fill:#fff; letter-spacing:.06em; }}
  .val {{ font: 400 10.5px 'JetBrains Mono', monospace; fill:#bdbdbd; }}
  .big {{ font: 900 12px 'Orbitron', sans-serif; fill:#fff; letter-spacing:.16em; }}
  .rotor {{ transform-box: fill-box; transform-origin: center; animation: spin {rotor_period:.3f}s linear infinite; animation-play-state:{play}; }}
  .gas {{ stroke-dasharray: 3 9; stroke-linecap: round; animation: flow {gas_period:.3f}s linear infinite; animation-play-state:{play}; }}
  .prop {{ stroke-dasharray: 12 8; animation: flow {prop_period:.3f}s linear infinite; animation-play-state:{play}; }}
  .flame {{ transform-box: fill-box; transform-origin: 50% 100%; animation: flick .14s ease-in-out infinite alternate; animation-play-state:{play}; }}
  .plume {{ transform-box: fill-box; transform-origin: 50% 0%; animation: pl .09s ease-in-out infinite alternate; animation-play-state:{play}; }}
  .puff {{ animation: puff 2.4s ease-out infinite; animation-play-state:{play}; }}
  .rig {{ animation: {shake}; }}
  .blink {{ animation: blink .7s steps(2) infinite; }}
  .scan {{ animation: scan 5s linear infinite; }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  @keyframes flow {{ to {{ stroke-dashoffset: -40; }} }}
  @keyframes flick {{ from {{ transform: scale(1,1); }} to {{ transform: scale(.88,.82); }} }}
  @keyframes pl {{ from {{ transform: scale(1,{plume:.3f}); opacity:.95 }} to {{ transform: scale(.96,{plume*0.93:.3f}); opacity:.8 }} }}
  @keyframes puff {{ 0% {{ transform: translate(0,0) scale(.4); opacity:.6 }} 100% {{ transform: translate(-30px,40px) scale(2); opacity:0 }} }}
  @keyframes shake {{ 0%{{transform:translate(0,0)}} 25%{{transform:translate(2px,-1px)}} 50%{{transform:translate(-2px,1px)}} 75%{{transform:translate(1px,2px)}} }}
  @keyframes blink {{ 50% {{ opacity:.15 }} }}
  @keyframes scan {{ from {{ transform: translateY(-20px) }} to {{ transform: translateY(560px) }} }}
</style>
<svg viewBox="0 0 1000 560" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
      <path d="M20 0 L0 0 0 20" fill="none" stroke="#111" stroke-width="1"/></pattern>
    <linearGradient id="liq" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fff" stop-opacity=".10"/><stop offset="1" stop-color="#fff" stop-opacity=".45"/></linearGradient>
    <radialGradient id="hot" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#fff" stop-opacity="{glow_op:.2f}"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
    <linearGradient id="plg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fff" stop-opacity="1"/><stop offset=".55" stop-color="#cfcfcf" stop-opacity=".55"/>
      <stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
    <linearGradient id="flg" x1="0" y1="1" x2="0" y2="0">
      <stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  </defs>
  <rect width="1000" height="560" fill="url(#grid)"/>
  <rect x="0" y="0" width="1000" height="2" fill="#fff" opacity=".06" class="scan"/>

  <!-- banner -->
  <rect x="270" y="10" width="460" height="30" fill="{banner_fill}" stroke="#fff" stroke-dasharray="{banner_dash}"/>
  <text x="500" y="30" text-anchor="middle" class="big {'blink' if lvl == 'danger' else ''}" style="fill:{banner_txt_col};font-size:11px">{banner}</text>

  <g class="rig">
  <!-- pressurant bottle + valve D -->
  <rect x="26" y="62" width="52" height="96" rx="24" fill="#000" stroke="#fff" stroke-width="2"/>
  <text x="52" y="114" text-anchor="middle" class="big">He</text>
  <path d="M78,84 L190,84" stroke="#fff" stroke-width="3" fill="none"/>
  {_valve(134, 84, gv('tank', 0.5), 'D', active=('tank' in act))}

  <!-- propellant tank -->
  <rect x="190" y="58" width="122" height="150" fill="#000" stroke="#fff" stroke-width="2"/>
  <rect x="192" y="98" width="118" height="108" fill="url(#liq)"/>
  <line x1="192" y1="98" x2="310" y2="98" stroke="#fff" stroke-dasharray="4 3"/>
  <text x="251" y="76" text-anchor="middle" class="lbl">{r.liquid.name.split('(')[0].strip().upper()}</text>
  <text x="251" y="90" text-anchor="middle" class="val">P {inp.P_tank/1e5:.2f} bar · h {inp.h_tank:.0f} m</text>
  <text x="262" y="224" text-anchor="start" class="val">NPSH {p.npsh_available:.0f} m / req {spec.npsh_req:.0f}</text>

  <!-- suction line -->
  <path d="M251,208 L251,250 L660,250 L660,312" fill="none" stroke="#2c2c2c" stroke-width="10"/>
  <path d="M251,208 L251,250 L660,250 L660,312" fill="none" stroke="#fff" stroke-width="3" class="prop"/>
  <text x="520" y="242" class="val">3 · P3 {p.P_in/1e5:.2f} bar · V3 {p.V_in:.1f} m/s</text>

  <!-- gas-generator supply + valves A and B -->
  <rect x="18" y="330" width="94" height="58" fill="#000" stroke="#fff" stroke-width="2"/>
  <text x="65" y="352" text-anchor="middle" class="lbl">GG SUPPLY</text>
  <text x="65" y="368" text-anchor="middle" class="val">{inp.P_supply/1e5:.0f} bar</text>
  <text x="65" y="381" text-anchor="middle" class="val">{inp.T_supply:.0f} K</text>
  <path d="M112,360 L402,360" fill="none" stroke="#2c2c2c" stroke-width="10"/>
  <path d="M112,360 L402,360" fill="none" stroke="#fff" stroke-width="3" class="gas"/>
  {_valve(150, 360, gv('supply', 0.4), 'A', active=('supply' in act))}
  {_valve(214, 360, gv('regulator', 0.4), 'B', active=('regulator' in act))}
  <text x="182" y="392" text-anchor="middle" class="val">ṁ {inp.mdot_t:.3g} kg/s</text>
  <text x="182" y="405" text-anchor="middle" class="val">P1 {inp.P_t_in/1e5:.1f} bar</text>

  <!-- burner / heater -->
  <rect x="250" y="336" width="104" height="48" fill="#000" stroke="#fff" stroke-width="2"/>
  <path d="M258,360 q8,-14 16,0 t16,0 t16,0 t16,0 t16,0 t16,0" fill="none" stroke="#fff" stroke-width="1.5" opacity=".8"/>
  <text x="302" y="330" text-anchor="middle" class="lbl">BURNER</text>
  <g class="flame">
    <path d="M268,{392 + 0:.0f} Q278,{392 - flame_h:.1f} 288,392 Z" fill="url(#flg)"/>
    <path d="M290,392 Q302,{392 - flame_h*1.25:.1f} 314,392 Z" fill="url(#flg)"/>
    <path d="M316,392 Q326,{392 - flame_h*0.9:.1f} 336,392 Z" fill="url(#flg)"/>
  </g>
  <rect x="258" y="392" width="88" height="6" fill="#fff"/>
  <text x="302" y="414" text-anchor="middle" class="val">Q̇ {inp.burner_Q/1e6:.3f} MW</text>
  <text x="302" y="427" text-anchor="middle" class="val">{'' if inp.temp_mode=='burner' else '(set by T1) '}{gv('burner', 0)*100:.0f}% dial</text>

  <!-- turbine -->
  <circle cx="452" cy="360" r="62" fill="url(#hot)"/>
  <circle cx="452" cy="360" r="48" fill="#000" stroke="{'#fff' if not over_t else '#fff'}" stroke-width="{4 if over_t else 2.5}" {'class="blink"' if over_t else ''}/>
  <g class="rotor" stroke="#fff" stroke-width="3" stroke-linecap="round">
    <circle cx="452" cy="360" r="9" fill="#fff" stroke="none"/>{_blades(452, 360, 44)}</g>
  <text x="452" y="296" text-anchor="middle" class="big">TURBINE</text>
  <text x="452" y="310" text-anchor="middle" class="val">1 · {inp.T_t_in:.0f} K · V1 {t.V_in:.0f} m/s</text>
  <rect x="18" y="446" width="250" height="78" fill="#000" stroke="#333"/>
  <text x="28" y="464" class="lbl">TURBINE · Ẇt {r.W_turbine/1e6:.3f} MW</text>
  <text x="28" y="480" class="val">1 → 2 · {inp.T_t_in:.0f} K → {t.T_out:.0f} K · PR {t.pressure_ratio:.1f}</text>
  <text x="28" y="495" class="val">V1 {t.V_in:.0f} → V2 {t.V_out:.0f} m/s · Mach {t.mach_out:.2f}</text>
  <text x="28" y="510" class="val">Q̇loss {t.Q_loss/1e3:.0f} kW · ηt {inp.eta_t:.2f}</text>

  <!-- exhaust + valve C -->
  <path d="M452,408 L452,520" fill="none" stroke="#2c2c2c" stroke-width="10"/>
  <path d="M452,408 L452,520" fill="none" stroke="#fff" stroke-width="3" class="gas"/>
  {_valve(452, 466, gv('exhaust', 0.9), 'C', vertical=True, active=('exhaust' in act))}
  <text x="368" y="470" text-anchor="end" class="val">P2 {inp.P_t_out/1e5:.2f} bar</text>
  <circle cx="452" cy="530" r="8" fill="#aaa" class="puff"/>
  <circle cx="448" cy="528" r="6" fill="#ddd" class="puff" style="animation-delay:.8s"/>
  <circle cx="456" cy="532" r="7" fill="#888" class="puff" style="animation-delay:1.6s"/>

  <!-- shaft -->
  <rect x="500" y="354" width="112" height="12" fill="#000" stroke="#fff" stroke-width="1.5"/>
  <line x1="500" y1="360" x2="612" y2="360" stroke="#fff" stroke-dasharray="2 6" class="gas"/>
  <text x="556" y="345" text-anchor="middle" class="lbl">{r.N_rpm:,.0f} RPM</text>
  <text x="556" y="384" text-anchor="middle" class="val">ηm loss {r.W_bearing_loss/1e3:.0f} kW</text>

  <!-- pump -->
  <circle cx="660" cy="360" r="48" fill="#000" stroke="#fff" stroke-width="2.5"/>
  <g class="rotor" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round">
    <circle cx="660" cy="360" r="8" fill="#fff" stroke="none"/>{_vanes(660, 360, 44)}</g>
  <text x="660" y="426" text-anchor="middle" class="big">PUMP</text>
  <text x="660" y="441" text-anchor="middle" class="val">Ẇp {p.power/1e6:.3f} MW · ηp {inp.eta_p:.2f}</text>
  <text x="660" y="455" text-anchor="middle" class="val">ΔP +{p.delta_p/1e5:.0f} bar · ΔT +{p.T_out-p.T_in:.2f} K</text>

  <!-- discharge to injector -->
  <path d="M708,360 L770,360 L770,92 L842,92" fill="none" stroke="#2c2c2c" stroke-width="10"/>
  <path d="M708,360 L770,360 L770,92 L842,92" fill="none" stroke="#fff" stroke-width="3" class="prop"/>
  <text x="780" y="210" class="lbl">4 · {r.mdot_p:.3g} kg/s</text>
  <text x="780" y="224" class="val">{r.Pd/1e5:.0f} bar</text>
  <text x="780" y="238" class="val">{r.x*100:.1f}% nom</text>

  <!-- engine -->
  <rect x="842" y="78" width="100" height="24" fill="#000" stroke="#fff" stroke-width="2"/>
  <text x="892" y="70" text-anchor="middle" class="big">ENGINE</text>
  <path d="M852,102 L932,102 L932,192 Q932,214 908,228 L906,234 Q960,292 976,350 L808,350 Q824,292 878,234 L876,228 Q852,214 852,192 Z"
        fill="#000" stroke="#fff" stroke-width="2"/>
  <path d="M862,110 L862,190" stroke="#fff" stroke-dasharray="2 4" opacity=".5"/>
  <path d="M922,110 L922,190" stroke="#fff" stroke-dasharray="2 4" opacity=".5"/>
  <text x="892" y="150" text-anchor="middle" class="lbl">Pc</text>
  <text x="892" y="166" text-anchor="middle" class="big">{r.Pc/1e5:.0f} BAR</text>
  <g class="plume">
    <path d="M812,350 L972,350 Q950,470 892,560 Q834,470 812,350 Z" fill="url(#plg)"/>
    <path d="M846,350 L938,350 Q920,420 892,470 Q864,420 846,350 Z" fill="#fff" opacity=".85"/>
    {''.join(f'<ellipse cx="892" cy="{372 + 34*i}" rx="{18 - 3*i}" ry="7" fill="#000" opacity=".55"/>' for i in range(4)) if shock else ''}
  </g>
  <text x="992" y="250" text-anchor="end" class="lbl">THRUST</text>
  <text x="992" y="266" text-anchor="end" class="big">{r.thrust/1e3:,.0f} kN</text>
  </g>
</svg></div>
"""
    return svg
