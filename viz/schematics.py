"""Small monochrome SVG schematics for the Exam Practice problems."""

_HEAD = ('<svg viewBox="0 0 520 200" width="100%" height="190" xmlns="http://www.w3.org/2000/svg" '
         'style="background:#000;border:1px solid #2a2a2a">'
         '<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">'
         '<path d="M0,0 L8,4 L0,8 Z" fill="#fff"/></marker></defs>'
         '<style>text{font:600 11px "JetBrains Mono",monospace;fill:#fff;letter-spacing:.06em}'
         '.m{fill:#9a9a9a;font-weight:400}</style>')
_S = 'stroke="#fff" stroke-width="2" fill="none"'


def _arrow(x1, y1, x2, y2, dash=False):
    d = ' stroke-dasharray="5 4"' if dash else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#fff" stroke-width="2" marker-end="url(#ar)"{d}/>'


SCHEMATICS = {
    "turbine": _HEAD + f'''
      {_arrow(40,70,180,70)}<text x="60" y="60">1 · IN</text>
      <path d="M180,40 L330,15 L330,175 L180,150 Z" {_S}/><text x="215" y="100">TURBINE</text>
      {_arrow(330,140,480,140)}<text x="420" y="130">2 · OUT</text>
      {_arrow(255,30,255,-5)}<text x="265" y="22">Ẇ out</text>
      {_arrow(255,163,255,198,True)}<text x="265" y="192" class="m">Q̇ loss</text>
      <text x="40" y="190" class="m">Δz = z1 − z2</text></svg>''',
    "coupled": _HEAD + f'''
      {_arrow(20,60,90,60)}<text x="20" y="50">1 GAS</text>
      <path d="M90,30 L190,10 L190,150 L90,130 Z" {_S}/><text x="105" y="85">TURBINE</text>
      {_arrow(190,130,190,190)}<text x="200" y="185">2</text>
      <line x1="190" y1="80" x2="320" y2="80" stroke="#fff" stroke-width="4"/><text x="215" y="72">COUPLING η_c</text>
      <circle cx="370" cy="80" r="48" {_S}/><text x="350" y="85">PUMP</text>
      {_arrow(370,190,370,130)}<text x="380" y="180">3 RP-1</text>
      {_arrow(418,80,505,80)}<text x="440" y="70">4</text></svg>''',
    "pump_nozzle": _HEAD + f'''
      <rect x="20" y="70" width="110" height="110" {_S}/><line x1="20" y1="92" x2="130" y2="92" stroke="#fff" stroke-dasharray="4 3"/>
      <text x="35" y="130">TANK 1</text>
      <path d="M130,160 L200,160" {_S}/><circle cx="225" cy="160" r="24" {_S}/><text x="208" y="164">P</text>
      <path d="M249,160 L330,160 L330,40 L380,40" {_S}/><text x="270" y="150">2</text>
      <path d="M380,25 L450,32 L450,48 L380,55 Z" {_S}/>{_arrow(450,40,505,40)}<text x="470" y="30">3</text>
      <line x1="470" y1="92" x2="470" y2="48" stroke="#9a9a9a" stroke-dasharray="3 3"/><text x="478" y="75" class="m">Δz</text>
      {_arrow(200,198,215,180)}<text x="150" y="196" class="m">Ẇ in</text></svg>''',
    "nozzle": _HEAD + f'''
      {_arrow(20,100,110,100)}<text x="30" y="88">1</text>
      <path d="M110,40 L400,80 L400,120 L110,160 Z" {_S}/><text x="200" y="105">NOZZLE</text>
      {_arrow(400,100,505,100)}<text x="450" y="88">2</text>
      {_arrow(255,62,255,15,True)}<text x="265" y="30" class="m">q loss</text></svg>''',
    "hx": _HEAD + f'''
      <rect x="150" y="50" width="220" height="100" {_S}/><text x="200" y="104">HEAT EXCHANGER</text>
      {_arrow(500,80,370,80)}<text x="420" y="70">GAS IN Ta</text>
      {_arrow(150,80,20,80)}<text x="30" y="70">GAS OUT Tb</text>
      {_arrow(20,125,150,125,True)}<text x="30" y="145" class="m">FUEL IN</text>
      {_arrow(370,125,500,125,True)}<text x="400" y="145" class="m">FUEL OUT +ΔT</text></svg>''',
    "throttle": _HEAD + f'''
      {_arrow(20,100,215,100)}<text x="40" y="88">S · Ps</text>
      <path d="M215,80 L305,120 L305,80 L215,120 Z" {_S}/><line x1="260" y1="100" x2="260" y2="50" stroke="#fff" stroke-width="2"/>
      <circle cx="260" cy="45" r="12" {_S}/><text x="230" y="150">REGULATOR</text>
      {_arrow(305,100,500,100)}<text x="420" y="88">1 · P1</text></svg>''',
    "mixing": _HEAD + f'''
      <rect x="190" y="50" width="150" height="100" {_S}/><text x="200" y="104">MIXING CHAMBER</text>
      {_arrow(20,75,190,75)}<text x="30" y="65">1 HOT GG GAS</text>
      {_arrow(20,130,190,130,True)}<text x="30" y="150" class="m">2 BYPASS</text>
      {_arrow(340,100,505,100)}<text x="400" y="90">3 → TURBINE</text>
      {_arrow(265,8,265,50)}<text x="275" y="25" class="m">Ẇ fan</text></svg>''',
}
