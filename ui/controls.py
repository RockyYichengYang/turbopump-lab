"""Mission controls: turnable knobs and a wood fire (click-based, stored as integer clicks)."""
from __future__ import annotations

import math

import streamlit as st


def _flat(svg: str) -> str:
    """Collapse whitespace so Markdown never treats indented SVG lines as a code block."""
    return " ".join(svg.split())


def _bump(key: str, delta: int, lo: int, hi: int):
    st.session_state[key] = max(lo, min(hi, st.session_state[key] + delta))


def knob_svg(frac: float, value: str, locked: bool) -> str:
    frac = max(0.0, min(1.0, frac))
    a0, a1 = -225, 45                          # sweep from lower-left to lower-right (270 deg)
    ang = a0 + (a1 - a0) * frac
    ticks = []
    for i in range(28):
        a = math.radians(a0 + (a1 - a0) * i / 27)
        on = i / 27 <= frac + 1e-9
        r1, r2 = 70, 78 if i % 3 == 0 else 75
        ticks.append(f'<line x1="{90 + r1*math.cos(a):.1f}" y1="{90 + r1*math.sin(a):.1f}" x2="{90 + r2*math.cos(a):.1f}" '
                     f'y2="{90 + r2*math.sin(a):.1f}" stroke="{"#fff" if on else "#333"}" stroke-width="2"/>')
    ra = math.radians(ang)
    op = 0.35 if locked else 1.0
    grips = "".join(f'<line x1="{90 + 44*math.cos(math.radians(ang + k*30)):.1f}" y1="{90 + 44*math.sin(math.radians(ang + k*30)):.1f}" '
                    f'x2="{90 + 52*math.cos(math.radians(ang + k*30)):.1f}" y2="{90 + 52*math.sin(math.radians(ang + k*30)):.1f}" '
                    f'stroke="#444" stroke-width="2"/>' for k in range(12))
    return f"""<svg viewBox="0 0 180 180" width="150" height="150" style="opacity:{op}">
      {''.join(ticks)}
      <circle cx="90" cy="90" r="56" fill="#0b0b0b" stroke="#fff" stroke-width="2"/>
      {grips}
      <circle cx="90" cy="90" r="40" fill="#000" stroke="#2a2a2a"/>
      <line x1="90" y1="90" x2="{90 + 50*math.cos(ra):.1f}" y2="{90 + 50*math.sin(ra):.1f}" stroke="#fff" stroke-width="4" stroke-linecap="round"/>
      <circle cx="90" cy="90" r="5" fill="#fff"/>
      <text x="90" y="128" text-anchor="middle" style="font:600 12px 'JetBrains Mono',monospace;fill:#fff">{value}</text>
      {'<text x="90" y="160" text-anchor="middle" style="font:600 10px JetBrains Mono,monospace;fill:#888;letter-spacing:2px">LOCKED</text>' if locked else ''}
    </svg>"""


def fire_svg(logs: int, logs_max: int, locked: bool) -> str:
    rows, n, out = [8, 7, 6, 5, 4, 3, 2, 1], 0, []
    for ri, cnt in enumerate(rows):
        for j in range(cnt):
            if n >= logs:
                break
            x = 90 - cnt * 10 + j * 20 + 2
            y = 146 - ri * 9
            out.append(f'<rect x="{x}" y="{y}" width="17" height="8" rx="4" fill="#0b0b0b" stroke="#fff" stroke-width="1.3"/>')
            n += 1
    f = logs / logs_max
    h = 18 + 115 * f
    base = 146 - 4
    flames = "" if logs == 0 else f"""
      <g class="flk"><path d="M60,{base} Q74,{base - h*0.75:.1f} 88,{base} Z" fill="url(#ff)"/></g>
      <g class="flk2"><path d="M70,{base} Q90,{base - h:.1f} 110,{base} Z" fill="url(#ff)"/></g>
      <g class="flk"><path d="M92,{base} Q106,{base - h*0.8:.1f} 120,{base} Z" fill="url(#ff)"/></g>
      <g class="flk2"><path d="M80,{base} Q90,{base - h*0.55:.1f} 100,{base} Z" fill="#fff" opacity=".9"/></g>"""
    op = 0.35 if locked else 1.0
    return f"""<svg viewBox="0 0 180 180" width="150" height="150" style="opacity:{op}">
      <defs><linearGradient id="ff" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#fff"/>
      <stop offset=".6" stop-color="#bbb" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
      {flames}
      {''.join(out)}
      <line x1="2" y1="157" x2="178" y2="157" stroke="#555" stroke-width="2"/>
      <text x="90" y="174" text-anchor="middle" style="font:600 12px 'JetBrains Mono',monospace;fill:#fff">{logs} LOGS</text>
    </svg>"""


def knob(col, title: str, key: str, lo: int, hi: int, value_text: str, locked: bool, sub: str = ""):
    with col:
        frac = (st.session_state[key] - lo) / max(hi - lo, 1)
        st.markdown(f"<div class='ctl'>{_flat(knob_svg(frac, value_text, locked))}<div class='lab'>{title}</div>"
                    f"<div class='val'>{sub}</div></div>", unsafe_allow_html=True)
        if not locked:
            b = st.columns(4)
            for c, (lab, d) in zip(b, (("«", -5), ("−", -1), ("+", 1), ("»", 5))):
                c.button(lab, key=f"{key}_{d}", on_click=_bump, args=(key, d, lo, hi), width="stretch")


def fire(col, key: str, hi: int, locked: bool, sub: str = ""):
    with col:
        st.markdown(f"<div class='ctl'>{_flat(fire_svg(st.session_state[key], hi, locked))}<div class='lab'>FIRE · ADD WOOD</div>"
                    f"<div class='val'>{sub}</div></div>", unsafe_allow_html=True)
        if not locked:
            b = st.columns(2)
            b[0].button("− LOG", key=f"{key}_m", on_click=_bump, args=(key, -1, 0, hi), width="stretch")
            b[1].button("+ LOG", key=f"{key}_p", on_click=_bump, args=(key, 1, 0, hi), width="stretch")
