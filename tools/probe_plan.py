"""Continuity probe plan for the bare PCB.

Each step: one anchor hole (keep a probe on it) and numbered target holes to
touch in turn. Steps come from the comparison issues:
  conflict - every hole of the merged PCB net against one anchor
  gap      - one hole from each PCB fragment of a schematic net
Pairs already in tools/probe.csv are skipped.

Writes overlay/probe.html (step viewer on the bare top-copper photo) and
returns the steps so pcb_nets can list them.
"""
import base64, csv, json, os
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE_CSV = os.path.join(HERE, 'probe.csv')
EXTRA = os.path.join(HERE, 'probe_extra.txt')


def load_extra(path=EXTRA):
    """'anchor: t t t | title' lines -> [(anchor, [targets], title, force)];
    a leading '!' re-probes pairs even if earlier measurements imply them."""
    out = []
    if not os.path.exists(path): return out
    for ln in open(path):
        ln = ln.split('#')[0].strip()
        if not ln: continue
        head, _, title = ln.partition('|')
        force = head.lstrip().startswith('!')
        a, _, ts = head.lstrip(' !').partition(':')
        out.append((int(a), [int(t) for t in ts.split()], title.strip(), force))
    return out


def load_probes(path=PROBE_CSV):
    """-> list of (a, b, beep: bool, note). beep 'visual' = trace seen by eye but
    open to the meter (damaged copper on the bare board): counts as connected."""
    if not os.path.exists(path): return []
    out = []
    for r in csv.DictReader(open(path)):
        out.append((int(r['a']), int(r['b']), r['beep'].strip().lower() in ('1', 'y', 'yes', 'beep', 'visual'), r.get('note', '')))
    return out


def plan(issues, pm, dsu, measured):
    done = {frozenset((a, b)) for a, b, _, _ in measured}
    # pairs already implied by measurements: same beep-group, or groups with a measured open
    par = {}
    def f(x):
        while par.get(x, x) != x: x = par[x]
        return x
    for a, b, beep, _ in measured:
        if beep: par[f(a)] = f(b)
    opens = {frozenset((f(a), f(b))) for a, b, beep, _ in measured if not beep}
    known = lambda a, b: f(a) == f(b) or frozenset((f(a), f(b))) in opens
    pins = {}
    for (r, p), h in pm.items(): pins.setdefault(h, []).append(f'{r}.{p}')
    j1 = {h for (r, _), h in pm.items() if r == 'J1'}
    steps = []
    for anchor, targets, title, force in load_extra():
        targets = [t for t in targets if frozenset((anchor, t)) not in done
                   and (force or not known(anchor, t))]
        for t in targets: done.add(frozenset((anchor, t)))
        if targets:
            steps.append(dict(n=len(steps) + 1, kind='follow-up', title=title, expect='tell which beep',
                              anchor=anchor, targets=targets,
                              pins={h: pins.get(h, []) for h in [anchor] + targets}))
    for it in issues:
        hs = list(dict.fromkeys(it['holes']))
        if it['kind'] == 'conflict':
            anchor = next((h for h in hs if h in j1), hs[0])
            targets = [h for h in hs if h != anchor]
            expect = 'traced as connected - all should beep'
        elif it['kind'] == 'gap':
            frags = {}
            for h in hs: frags.setdefault(dsu.find(h), h)
            reps = list(frags.values())
            anchor, targets = reps[0], reps[1:]
            expect = 'schematic says connected, tracing says not'
        else:
            continue
        targets = [t for t in targets if frozenset((anchor, t)) not in done and not known(anchor, t)]
        for t in targets: done.add(frozenset((anchor, t)))
        if targets:
            steps.append(dict(n=len(steps) + 1, kind=it['kind'], title=it['title'], expect=expect,
                              anchor=anchor, targets=targets,
                              pins={h: pins.get(h, []) for h in [anchor] + targets}))
    for st in steps:
        st['pins'] = {h: v or ['via/unassigned'] for h, v in st['pins'].items()}
    return steps


def write_html(path, B, steps):
    ok, buf = cv2.imencode('.jpg', cv2.cvtColor(B['top'], cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    data = dict(W=B['W'], H=B['H'], img='data:image/jpeg;base64,' + base64.b64encode(buf).decode(),
                holes=[[round(float(x), 1), round(float(y), 1)] for x, y in B['holes']], steps=steps)
    open(path, 'w').write(TEMPLATE.replace('/*DATA*/', json.dumps(data, separators=(',', ':'))))


TEMPLATE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Continuity Probe Plan</title>
<style>
:root{--bg:#f6f5f2;--panel:#fff;--ink:#1d1d1b;--muted:#6b6a66;--line:#e2e0da;--accent:#2f6fdf}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;--muted:#9c9a94;--line:#333;--accent:#7aa7ff}}
:root[data-theme="dark"]{--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;--muted:#9c9a94;--line:#333;--accent:#7aa7ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,sans-serif;display:flex;height:100vh}
#view{flex:1;background:#111;overflow:hidden}
svg{width:100%;height:100%;display:block}
aside{width:360px;max-width:45vw;background:var(--panel);border-left:1px solid var(--line);padding:14px;overflow:auto}
h1{font-size:18px;margin:0 0 4px}
.muted{color:var(--muted);font-size:13px}
.nav{display:flex;gap:8px;align-items:center;margin:10px 0}
button{padding:6px 12px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer;font:inherit}
ol{padding-left:22px}
li{margin:3px 0}
.pin{font-family:ui-monospace,monospace}
.a{color:#e11d48;font-weight:700}
text{font:bold 13px system-ui;paint-order:stroke;stroke:#000;stroke-width:3px}
@media (max-width:700px){body{flex-direction:column}aside{width:100%;max-width:none;height:45vh}}
</style></head><body>
<div id="view"><svg id="svg"></svg></div>
<aside>
<h1 id="h">Step</h1>
<div class="muted">Bare board, component side up, edge connector toward you (as in the photo). Keys ← →.</div>
<div class="nav"><button id="prev">← prev</button><span id="pos"></span><button id="next">next →</button>
<label><input type="checkbox" id="all"> whole board</label></div>
<svg id="mini" viewBox="40 250 1175 520" style="width:100%;height:auto;border:1px solid var(--line);border-radius:6px;background:#111"></svg>
<p><b id="kind"></b><br><span class="muted" id="expect"></span></p>
<p><span class="a">A</span> anchor: hole <b id="anc"></b> <span class="pin" id="ancp"></span></p>
<ol id="tg"></ol>
</aside>
<script>
const D=/*DATA*/,NS='http://www.w3.org/2000/svg',$=i=>document.getElementById(i),svg=$('svg');
let i=Math.max(0,(+location.hash.slice(1)||1)-1);
const el=(t,a,p)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);p.appendChild(e);return e};
function show(){
  const s=D.steps[i];if(!s)return;location.hash=s.n;
  $('h').textContent=`Step ${s.n}: ${s.title}`;$('pos').textContent=`${s.n} / ${D.steps.length}`;
  $('kind').textContent=s.kind;$('expect').textContent=s.expect;
  $('anc').textContent=s.anchor;$('ancp').textContent=(s.pins[s.anchor]||[]).join(' ');
  $('tg').innerHTML=s.targets.map(t=>`<li>hole <b>${t}</b> <span class="pin">${(s.pins[t]||[]).join(' ')}</span></li>`).join('');
  svg.innerHTML='';
  const hs=[s.anchor,...s.targets].map(h=>D.holes[h]);
  let x0,y0,x1,y1;
  if($('all').checked){x0=40;y0=250;x1=1215;y1=770}
  else{const xs=hs.map(h=>h[0]),ys=hs.map(h=>h[1]),p=70;
    x0=Math.min(...xs)-p;x1=Math.max(...xs)+p;y0=Math.min(...ys)-p;y1=Math.max(...ys)+p;
    const w=x1-x0,h=y1-y0,m=Math.max(w,h*1.4);x0-=(m-w)/2;x1+=(m-w)/2}
  svg.setAttribute('viewBox',`${x0} ${y0} ${x1-x0} ${y1-y0}`);
  el('image',{href:D.img,width:D.W,height:D.H},svg);
  D.holes.forEach(h=>el('circle',{cx:h[0],cy:h[1],r:3,fill:'#fff',opacity:.35},svg));
  const r=Math.max(9,(x1-x0)/90);
  s.targets.forEach((t,k)=>{const h=D.holes[t];
    el('circle',{cx:h[0],cy:h[1],r,fill:'none',stroke:'#facc15','stroke-width':r/3},svg);
    const tx=el('text',{x:h[0]+r*1.1,y:h[1]-r*0.6,fill:'#facc15','font-size':r*1.6},svg);tx.textContent=k+1});
  const a=D.holes[s.anchor];
  el('circle',{cx:a[0],cy:a[1],r:r*1.2,fill:'none',stroke:'#e11d48','stroke-width':r/2.5},svg);
  const ta=el('text',{x:a[0]+r*1.3,y:a[1]-r*0.7,fill:'#e11d48','font-size':r*1.8},svg);ta.textContent='A';
  const m=$('mini');m.innerHTML='';
  el('image',{href:D.img,width:D.W,height:D.H},m);
  el('rect',{x:x0,y:y0,width:x1-x0,height:y1-y0,fill:'none',stroke:'#fff','stroke-width':4,'stroke-dasharray':'12 8'},m);
  s.targets.forEach(t=>{const h=D.holes[t];el('circle',{cx:h[0],cy:h[1],r:11,fill:'none',stroke:'#facc15','stroke-width':5},m)});
  el('circle',{cx:a[0],cy:a[1],r:14,fill:'none',stroke:'#e11d48','stroke-width':6},m);
  $('prev').disabled=i==0;$('next').disabled=i==D.steps.length-1;
}
$('prev').onclick=()=>{i=Math.max(0,i-1);show()};$('next').onclick=()=>{i=Math.min(D.steps.length-1,i+1);show()};
$('all').onchange=show;
addEventListener('keydown',e=>{if(e.key==='ArrowLeft')$('prev').click();if(e.key==='ArrowRight')$('next').click()});
addEventListener('hashchange',()=>{const n=+location.hash.slice(1);if(n&&n-1!==i){i=n-1;show()}});
show();
</script></body></html>
'''
