#!/usr/bin/env python3
"""Powered DC probe page: where to put the meter for the core-rail measurements.

Unlike probe_plan.py (continuity on the bare board) this one is for the assembled, powered
module: each target is a net, drawn at every pad that carries it, so you can pick whichever is
reachable. The view flips between the copper-side photo and its mirror, because with the module
powered you are usually probing from the solder side.

Writes overlay/probe_volts.html. Usage: python3 tools/probe_volts.py
"""
import base64, csv, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kicad_net import netlist, load_alias

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(HERE, 'tools')
OVL = os.path.join(HERE, 'overlay')
SCH = os.path.join(HERE, 'studer-vca.kicad_sch')

# (label, net in the current schematic, expected, why it matters)
TARGETS = [
    ('GND reference', 'GND', '0 V', 'Park the black lead here (J1 pad 12) and leave it there.'),
    ('BIAS OUT', 'BIAS OUT', 'bench +82 mV / sim −3.90 V',
     'Re-read in the same sweep so the rail readings can be compared against it.'),
    ('CORE_TOP', 'CORE_TOP', 'sim +1.02 V',
     'Top core rail: R50/R10 junction. I(R10) = (V_BIASOUT − V_CORE_TOP) / 1.2 kΩ.'),
    ('CORE_BOT', 'CORE_BOT', 'sim −1.00 V',
     'Bottom core rail: core-side end of R11/R39. I(R11) = (V_BIASOUT − V_CORE_BOT) / 1.2 kΩ.'),
    ('U2A output', 'Net-(U2A--)', 'unknown',
     'U2 pin 1. Drives Q3 base through R7; shows what the bias servo half is doing.'),
    ('Q3 base', 'Net-(Q2-C)', 'unknown',
     'R13/R7 junction. Sets the rail spread between CORE_TOP and CORE_BOT.'),
    ('REF+', 'REF+', '+9.92 V measured',
     'Source of the ~6 mA through R50 that the simulation cannot account for.'),
    ('CORE_BIAS', 'C/CORE_BIAS', 'measured −0.529 V, sim +2.189 V',
     'R29/R32/R37/R38 junction. The node where model and board disagree most; its current balance '
     'does not close with the netlist.'),
    ('R38/R39 junction', 'Net-(R38-Pad1)', '≈ −0.88 V expected',
     'Between CORE_BIAS and CORE_BOT, 4.7 k and 1.5 k either side. A reading outside that range '
     'means the node has a connection the netlist does not have.'),
    ('NET3 (R36/R37)', 'Net-(R36-Pad2)', 'measured 8.30 V',
     'Between REF+ and CORE_BIAS: gives the injection current into the core bias network.'),
]


def fit_frame(img):
    """pcb_overlay.py renders a crop of the XCF frame at some scale and never records the offset,
    but it rings every hole in magenta. Recover (scale, x0, y0) by voting the hole set against
    those rings: image = (frame - (x0, y0)) * scale."""
    import numpy as np
    a = np.asarray(img.convert('RGB')).astype(int)
    ring = (a[:, :, 0] > 180) & (a[:, :, 2] > 180) & (a[:, :, 1] < 90)
    H, W = ring.shape
    near = ring.copy()
    for k in range(1, 8):                      # tolerate landing a few px off the ring
        near[k:, :] |= ring[:-k, :]; near[:-k, :] |= ring[k:, :]
        near[:, k:] |= ring[:, :-k]; near[:, :-k] |= ring[:, k:]
    hx, hy = [], []
    for r in csv.DictReader(open(os.path.join(OVL, 'holes.csv'))):
        hx.append(float(r['x'])); hy.append(float(r['y']))
    hx, hy = np.array(hx), np.array(hy)
    best = None
    for sc in (1.0, 1.5, 2.0, 2.5, 3.0):
        for x0 in range(0, int(hx.min()) + 60):
            ix = ((hx - x0) * sc).astype(int)
            if ix.min() < 0 or ix.max() >= W: continue
            for y0 in range(max(0, int(hy.min()) - 120), int(hy.min()) + 20):
                iy = ((hy - y0) * sc).astype(int)
                if iy.min() < 0 or iy.max() >= H: continue
                hits = int(near[iy, ix].sum())
                if best is None or hits > best[0]: best = (hits, sc, x0, y0)
    hits, sc, x0, y0 = best
    if hits < 0.9 * len(hx):
        raise SystemExit(f'could not fit the overlay frame ({hits}/{len(hx)} holes on a ring) - '
                         'was overlay_top.png regenerated with different settings?')
    return sc, x0, y0


def main():
    with tempfile.TemporaryDirectory() as td:
        net = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr',
                        '-o', net, SCH], check=True, capture_output=True)
        comps, nets = netlist(net, alias=False)

    alias = load_alias()                       # SMD ref.pin -> original board ref.pin
    holes, flip = {}, set()
    for r in csv.DictReader(open(os.path.join(TOOLS, 'pinmap.csv'))):
        holes[(r['ref'], r['pin'])] = (float(r['x']), float(r['y']))
        if 'auto-flip' in (r['note'] or '') or 'guessed' in (r['note'] or ''):
            flip.add(r['ref'])                 # solver picked which lead is pin 1; may be backwards
    # the traced board's own net grouping: holes that are one net in copper. Anchored on pins whose
    # numbering is unambiguous (connector, ICs, transistors), it survives a flipped two-terminal part
    board = json.load(open(os.path.join(OVL, 'pcb_netlist.json')))
    board_net = {}
    for members in board['nets']:
        for m in members: board_net[m] = members

    from PIL import Image
    import io
    img = Image.open(os.path.join(OVL, 'overlay_top.png')).convert('RGB')
    W, H = img.size
    sc, ox, oy = fit_frame(img)          # hole coords are in the XCF frame, the overlay is a crop
    print(f'  overlay frame: scale {sc}, origin {ox},{oy}')

    def jpeg(im):
        b = io.BytesIO(); im.save(b, 'JPEG', quality=82)
        return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
    # the flipped view is a second image rather than an SVG transform: mirroring the group would
    # put pan/zoom into flipped coordinates and the markers drift away from the pointer
    img_front, img_back = jpeg(img), jpeg(img.transpose(Image.FLIP_LEFT_RIGHT))

    out = []
    for label, netname, expect, why in TARGETS:
        nodes = nets.get(netname)
        if nodes is None:
            print(f'  ! net {netname!r} not in the schematic, skipped'); continue
        members = None
        for ref, pin, _ in nodes:                       # anchor on an unambiguous pin
            if ref.startswith('#') or ref[0] not in 'JUQ': continue
            o = alias.get((ref, pin), (ref, pin))
            members = board_net.get(f'{o[0]}.{o[1]}')
            if members: break
        if members is None:                             # no anchor: fall back to the schematic pins
            members = [f"{alias.get((r, p), (r, p))[0]}.{alias.get((r, p), (r, p))[1]}"
                       for r, p, _ in nodes if not r.startswith('#')]
        pads = []
        for name in members:
            ref, _, pin = name.partition('.')
            q = holes.get((ref, pin))
            if not q: continue
            pads.append(dict(name=(ref + ' lead' if ref in flip else name),
                             x=round((q[0] - ox) * sc, 1), y=round((q[1] - oy) * sc, 1)))
        pads.sort(key=lambda d: d['name'])
        out.append(dict(label=label, net=netname, expect=expect, why=why, pads=pads))
        print(f'  {label:14} {netname:16} {len(pads)} pads')

    # J1 pads 1 and 12 are always drawn: they tell you at a glance whether the view is flipped
    marks = []
    for pin, tag in (('1', 'J1 pad 1 (CV)'), ('12', 'J1 pad 12 (GND)')):
        p0 = holes.get(('J1', pin))
        if p0: marks.append(dict(name=tag, x=round((p0[0] - ox) * sc, 1),
                                 y=round((p0[1] - oy) * sc, 1)))
    data = dict(W=W, H=H, img=img_front, imgBack=img_back, targets=out, marks=marks)
    path = os.path.join(OVL, 'probe_volts.html')
    open(path, 'w').write(TEMPLATE.replace('/*DATA*/', json.dumps(data, separators=(',', ':'))))
    print('wrote', path)


TEMPLATE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Core rail probe points</title>
<style>
:root{--bg:#f6f5f2;--panel:#fff;--ink:#1d1d1b;--muted:#6b6a66;--line:#e2e0da;--accent:#2f6fdf}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;--muted:#9c9a94;--line:#333;--accent:#7aa7ff}}
:root[data-theme="dark"]{--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;--muted:#9c9a94;--line:#333;--accent:#7aa7ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,sans-serif;display:flex;height:100vh}
#view{flex:1;background:#111;overflow:hidden;position:relative}
svg{width:100%;height:100%;display:block}
aside{width:380px;max-width:46vw;background:var(--panel);border-left:1px solid var(--line);padding:14px;overflow:auto}
h1{font-size:17px;margin:0 0 2px}
.muted{color:var(--muted);font-size:13px}
.nav{display:flex;gap:8px;align-items:center;margin:10px 0;flex-wrap:wrap}
button{padding:6px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer;font:inherit}
button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.t{border:1px solid var(--line);border-radius:8px;padding:9px 11px;margin:8px 0;cursor:pointer}
.t.sel{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}
.t h2{font-size:14px;margin:0 0 3px}
.pads{font-family:ui-monospace,monospace;font-size:12px;color:var(--muted);margin-top:5px;word-spacing:6px}
.exp{font-size:12px}
.badge{display:inline-block;font-size:11px;border:1px solid var(--line);border-radius:999px;padding:1px 7px;margin-left:6px;color:var(--muted)}
</style></head><body>
<div id="view"><svg id="svg"></svg></div>
<aside>
  <h1>Core rail probe points</h1>
  <div class="muted">Powered module, first power-up config. Black lead parked on GND, every reading taken twice.</div>
  <div class="nav">
    <button id="side" class="on">Solder side (mirrored)</button>
    <button id="reset">Fit</button>
  </div>
  <div class="muted" id="hint"></div>
  <div class="muted" style="margin-top:6px">Pads come from the traced board's copper net, so a
  two-terminal part shows as "R50 lead" — the position is right, but which lead the solver called
  pin 1 is not to be trusted. J1 pad 1 and pad 12 are ringed in green. If they are not
  where you see them on the board in front of you, press the side button.</div>
  <div id="list"></div>
  <div class="muted" style="margin-top:14px">
    With BIAS OUT and both rails measured, the currents follow without trusting any model:<br>
    I(R10) = (V<sub>BIAS OUT</sub> − V<sub>CORE_TOP</sub>) / 1.2 kΩ<br>
    I(R11) = (V<sub>BIAS OUT</sub> − V<sub>CORE_BOT</sub>) / 1.2 kΩ<br>
    The simulation needs those to total about 6 mA into U2B. If they do not, the model is wrong
    about where REF+'s current goes.
  </div>
</aside>
<script>
const D=/*DATA*/;
const NS='http://www.w3.org/2000/svg';
const el=(n,a,p)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e;};
const svg=document.getElementById('svg');
let sel=0, mirror=true, vb={x:0,y:0,w:D.W,h:D.H};
function draw(){
  svg.innerHTML='';
  svg.setAttribute('viewBox',`${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
  const g=el('g',{},svg);
  const MX = x => mirror ? D.W - x : x;      // markers follow the image, nothing else flips
  el('image',{href:mirror?D.imgBack:D.img,width:D.W,height:D.H,opacity:0.85},g);
  (D.marks||[]).forEach(m=>{
    el('circle',{cx:MX(m.x),cy:m.y,r:16,fill:'none',stroke:'#12b886','stroke-width':3,
                 'stroke-dasharray':'5 4'},g);
    const tx=el('text',{x:MX(m.x),y:m.y-24,fill:'#12b886','font-size':20,'font-weight':700,
                        'text-anchor':'middle','font-family':'system-ui,sans-serif'},g);
    tx.textContent=m.name;
  });
  D.targets.forEach((t,i)=>{
    t.pads.forEach(p=>{
      const on = i===sel;
      el('circle',{cx:MX(p.x),cy:p.y,r:on?13:7,fill:'none',
                   stroke:on?'#e11d48':'#2f6fdf',
                   'stroke-width':on?4:2,opacity:on?1:0.45},g);
      if(on){
        const tx=el('text',{x:MX(p.x)+17,y:p.y-13,fill:'#e11d48','font-size':19,'font-weight':700,
                            'font-family':'ui-monospace,monospace'},g);
        tx.textContent=p.name;
      }
    });
  });
}
function list(){
  const L=document.getElementById('list'); L.innerHTML='';
  D.targets.forEach((t,i)=>{
    const d=document.createElement('div'); d.className='t'+(i===sel?' sel':'');
    d.innerHTML=`<h2>${t.label}<span class="badge">${t.expect}</span></h2>`+
                `<div class="exp">${t.why}</div>`+
                `<div class="pads">${t.pads.map(p=>p.name).join(' ')||'no mapped pad'}</div>`;
    d.onclick=()=>{sel=i;draw();list();};
    L.appendChild(d);
  });
  document.getElementById('hint').textContent = mirror
    ? 'Mirrored: the board as you see it from the solder side. Pad positions are correct; the copper image is flipped.'
    : 'Component-side frame (the photo as registered).';
}
document.getElementById('side').onclick=e=>{mirror=!mirror;e.target.classList.toggle('on',mirror);
  e.target.textContent=mirror?'Solder side (mirrored)':'Component side';draw();list();};
document.getElementById('reset').onclick=()=>{vb={x:0,y:0,w:D.W,h:D.H};draw();};
svg.addEventListener('wheel',e=>{e.preventDefault();
  const r=svg.getBoundingClientRect(), k=e.deltaY<0?0.85:1.18;
  const mx=vb.x+(e.clientX-r.left)/r.width*vb.w, my=vb.y+(e.clientY-r.top)/r.height*vb.h;
  vb={x:mx-(mx-vb.x)*k,y:my-(my-vb.y)*k,w:vb.w*k,h:vb.h*k};draw();},{passive:false});
let drag=null;
svg.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,vb:{...vb}};svg.setPointerCapture(e.pointerId);});
svg.addEventListener('pointermove',e=>{if(!drag)return;const r=svg.getBoundingClientRect();
  vb.x=drag.vb.x-(e.clientX-drag.x)/r.width*vb.w; vb.y=drag.vb.y-(e.clientY-drag.y)/r.height*vb.h;draw();});
svg.addEventListener('pointerup',()=>drag=null);
addEventListener('keydown',e=>{if(e.key==='ArrowDown'){sel=(sel+1)%D.targets.length;draw();list();}
  if(e.key==='ArrowUp'){sel=(sel-1+D.targets.length)%D.targets.length;draw();list();}});
draw();list();
</script></body></html>
'''


if __name__ == '__main__':
    main()
