"""Write a self-contained interactive review page (overlay/review.html).

Pan/zoom the registered board, toggle photos and traced copper, click a hole
to highlight its PCB net and see the schematic nets of the pins on it, click an
issue to jump to the holes involved.
"""
import base64, json
from collections import defaultdict
import numpy as np, cv2


def _img(rgb, fmt='.jpg'):
    ok, buf = cv2.imencode(fmt, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f'data:image/jpeg;base64,{base64.b64encode(buf).decode()}'


def _mask(m, color):
    a = np.zeros(m.shape + (4,), np.uint8)
    a[m > 0] = color + (255,)
    ok, buf = cv2.imencode('.png', cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA))
    return f'data:image/png;base64,{base64.b64encode(buf).decode()}'


def write_review(path, B, pm, dsu, sch_net_of, issues, swapped, junctions=(), dangling=()):
    pins = defaultdict(list)
    for (r, p), h in pm.items():
        pins[h].append(dict(n=f'{r}.{p}', s=sch_net_of.get((r, p), '')))
    holes = [dict(id=i, x=round(float(x), 1), y=round(float(y), 1), net=int(dsu.find(i)),
                  pins=pins.get(i, []))
             for i, (x, y) in enumerate(B['holes'])]
    data = dict(
        W=B['W'], H=B['H'], holes=holes, issues=issues, swapped=swapped,
        labels=[dict(n=n, x=round(float(x), 1), y=round(float(y), 1)) for n, (x, y) in B['labels']],
        marks=[dict(l=l, x=round(float(x)), y=round(float(y)), k=k) for l, x, y, k in junctions]
              + [dict(l=l, x=round(float(x)), y=round(float(y)), k='dangling') for l, x, y in dangling],
        img=dict(front=_img(B['front']), top=_img(B['top']), bot=_img(B['bot']),
                 red=_mask(B['red'], (255, 40, 40)), blue=_mask(B['blue'], (60, 130, 255))))
    html = TEMPLATE.replace('/*DATA*/', json.dumps(data, separators=(',', ':')))
    open(path, 'w').write(html)


TEMPLATE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VCA Board Review</title>
<style>
:root{--bg:#f6f5f2;--panel:#fff;--ink:#1d1d1b;--muted:#6b6a66;--line:#e2e0da;--accent:#2f6fdf;
--add:#1f8a4c;--conflict:#c2410c;--gap:#9333ea;--view:#111;--sel:#ffd400}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;
--muted:#9c9a94;--line:#333;--accent:#7aa7ff;--add:#4ade80;--conflict:#fb923c;--gap:#c084fc}}
:root[data-theme="dark"]{--bg:#161616;--panel:#1f1f1f;--ink:#ecebe7;--muted:#9c9a94;--line:#333;--accent:#7aa7ff;
--add:#4ade80;--conflict:#fb923c;--gap:#c084fc}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.4 system-ui,sans-serif;height:100vh;display:flex}
#view{flex:1;position:relative;background:var(--view);overflow:hidden;cursor:grab;touch-action:none}
#view.drag{cursor:grabbing}
svg{width:100%;height:100%;display:block}
aside{width:380px;max-width:45vw;background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column}
section{padding:10px 12px;border-bottom:1px solid var(--line)}
h1{font-size:15px;margin:0 0 6px}
h2{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:0 0 6px}
label{margin-right:10px;white-space:nowrap;user-select:none}
input[type=search]{width:100%;padding:5px 7px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
#info{min-height:120px}
#info .pin{font-family:ui-monospace,monospace}
#info .s{color:var(--muted)}
#issues{flex:1;overflow:auto;padding:0}
.grp{padding:8px 12px 2px;font-weight:600}
.grp.add{color:var(--add)}.grp.conflict{color:var(--conflict)}.grp.gap{color:var(--gap)}
.iss{padding:5px 12px 5px 18px;cursor:pointer;border-left:3px solid transparent}
.iss:hover{background:var(--bg)}
.iss.on{border-left-color:var(--accent);background:var(--bg)}
.iss .d{color:var(--muted);font-size:12px;word-break:break-word}
.iss input{float:right;margin-left:6px}
.hint{color:var(--muted);font-size:12px}
.hole{cursor:pointer}
.hole circle{stroke:#000;stroke-width:.6}
.hole.dim{opacity:.12}
.hole.hi circle{stroke:var(--sel);stroke-width:2.2}
.hole text{font:5px ui-monospace,monospace;fill:#fff;paint-order:stroke;stroke:#000;stroke-width:1.4px;pointer-events:none}
.lab{font:bold 9px system-ui;fill:#ffe14d;paint-order:stroke;stroke:#000;stroke-width:2px;pointer-events:none}
.mark{fill:none;stroke-width:1.2}
@media (max-width:700px){body{flex-direction:column}aside{width:100%;max-width:none;height:45vh}}
</style></head><body>
<div id="view"><svg id="svg"><g id="world"></g></svg></div>
<aside>
<section>
<h1>VCA board review</h1>
<div class="hint">Drag to pan · wheel to zoom · click hole → its PCB net · keys 1/2/3/0 photo, t/b traces, n names, f fit</div>
</section>
<section>
<h2>Layers</h2>
<div>Photo:
<label><input type="radio" name="ph" value="front" checked> components</label>
<label><input type="radio" name="ph" value="top"> top</label>
<label><input type="radio" name="ph" value="bot"> bottom</label>
<label><input type="radio" name="ph" value=""> none</label></div>
<div><label><input type="checkbox" id="cRed" checked> top traces</label>
<label><input type="checkbox" id="cBlue" checked> bottom traces</label>
<label><input type="checkbox" id="cNames" checked> pin names</label>
<label><input type="checkbox" id="cLabels"> refdes</label>
<label><input type="checkbox" id="cMarks"> junctions</label></div>
<div>Photo brightness <input type="range" id="bright" min="10" max="100" value="60"></div>
</section>
<section>
<input type="search" id="q" placeholder="find pin / ref / net / hole (e.g. U3.5, R19, GND, #172)">
</section>
<section id="info"><span class="hint">Nothing selected.</span></section>
<div id="issues"></div>
</aside>
<script>
const D=/*DATA*/;
const NS='http://www.w3.org/2000/svg';
const $=id=>document.getElementById(id);
const world=$('world'), svg=$('svg');
const el=(t,a,p)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);(p||world).appendChild(e);return e};
const photo=el('image',{href:D.img.front,width:D.W,height:D.H});
const red=el('image',{href:D.img.red,width:D.W,height:D.H,opacity:.85});
const blue=el('image',{href:D.img.blue,width:D.W,height:D.H,opacity:.8});
const gMarks=el('g',{});
const gHoles=el('g',{});
const gLabels=el('g',{});
// colour per PCB net
const nets={};D.holes.forEach(h=>(nets[h.net]=nets[h.net]||[]).push(h.id));
const netCol={};let k=0;
for(const n in nets){netCol[n]=nets[n].length>1?`hsl(${(k*137.5)%360} 75% 60%)`:'#888';k++}
const holeEl=[];
D.holes.forEach(h=>{
  const g=el('g',{class:'hole'},gHoles);
  el('circle',{cx:h.x,cy:h.y,r:6,fill:netCol[h.net]},g);
  const t=el('text',{x:h.x+7,y:h.y-3},g);t.textContent=h.id;
  const nm=el('text',{x:h.x-8,y:h.y+12,class:'nm'},g);nm.textContent=h.pins.map(p=>p.n).join(' ');
  g.addEventListener('click',e=>{e.stopPropagation();selectNet(h.id)});
  holeEl[h.id]=g;
});
D.labels.forEach(l=>{const t=el('text',{x:l.x-8,y:l.y+3,class:'lab'},gLabels);t.textContent=l.n});
gLabels.style.display='none';
D.marks.forEach(m=>{
  const c=m.k==='cross'?'#0ff':m.k==='dangling'?'#f0f':'#ff0';
  el('circle',{cx:m.x,cy:m.y,r:5,class:'mark',stroke:c},gMarks);
});
gMarks.style.display='none';

// view transform
let vx=0,vy=0,vs=1;
function apply(){world.setAttribute('transform',`translate(${vx},${vy}) scale(${vs})`)}
function fit(x0=40,y0=250,x1=1215,y1=770){
  const r=svg.getBoundingClientRect(),s=Math.min(r.width/(x1-x0),r.height/(y1-y0))*0.95;
  vs=s;vx=r.width/2-s*(x0+x1)/2;vy=r.height/2-s*(y0+y1)/2;apply();
}
svg.addEventListener('wheel',e=>{e.preventDefault();const r=svg.getBoundingClientRect();
  const mx=e.clientX-r.left,my=e.clientY-r.top,f=Math.exp(-e.deltaY*0.0015);
  vx=mx-(mx-vx)*f;vy=my-(my-vy)*f;vs*=f;apply()},{passive:false});
let drag=null;
svg.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,vx,vy,moved:false};$('view').classList.add('drag')});
addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;vx=drag.vx+dx;vy=drag.vy+dy;apply()});
addEventListener('pointerup',e=>{if(drag&&!drag.moved&&e.target.closest&&!e.target.closest('.hole'))clearSel();drag=null;$('view').classList.remove('drag')});
addEventListener('resize',()=>fit());
fit();

// layers
document.querySelectorAll('input[name=ph]').forEach(r=>r.addEventListener('change',setPhoto));
function setPhoto(){const v=document.querySelector('input[name=ph]:checked').value;
  photo.style.display=v?'':'none';if(v)photo.setAttribute('href',D.img[v])}
const tog=(id,elm)=>{$(id).addEventListener('change',()=>elm.style.display=$(id).checked?'':'none')};
tog('cRed',red);tog('cBlue',blue);tog('cLabels',gLabels);tog('cMarks',gMarks);
$('cNames').addEventListener('change',()=>document.querySelectorAll('.nm').forEach(t=>t.style.display=$('cNames').checked?'':'none'));
$('bright').addEventListener('input',()=>photo.style.opacity=$('bright').value/100);photo.style.opacity=.6;

// selection
function highlight(ids){
  const set=new Set(ids);
  holeEl.forEach((g,i)=>{g.classList.toggle('hi',set.has(i));g.classList.toggle('dim',set.size>0&&!set.has(i))});
}
function clearSel(){highlight([]);$('info').innerHTML='<span class="hint">Nothing selected.</span>';
  document.querySelectorAll('.iss.on').forEach(e=>e.classList.remove('on'))}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'})[c])}
function pinsHtml(ids){
  const bySch={};
  ids.forEach(i=>D.holes[i].pins.forEach(p=>(bySch[p.s||'(not in schematic)']=bySch[p.s||'(not in schematic)']||[]).push(p.n)));
  return Object.entries(bySch).map(([s,v])=>`<div><span class="pin">${esc(v.join(' '))}</span> <span class="s">— sch: ${esc(s)}</span></div>`).join('')
}
function selectNet(id){
  const h=D.holes[id],ids=nets[h.net];highlight(ids);
  $('info').innerHTML=`<h2>Hole #${id} · PCB net of ${ids.length} hole(s)</h2>`+
   `<div class="s">holes ${ids.join(', ')}</div>`+pinsHtml(ids);
}
function zoomTo(ids){
  const hs=ids.map(i=>D.holes[i]);if(!hs.length)return;
  const xs=hs.map(h=>h.x),ys=hs.map(h=>h.y),p=40;
  fit(Math.min(...xs)-p,Math.min(...ys)-p,Math.max(...xs)+p,Math.max(...ys)+p);
}
$('q').addEventListener('input',()=>{
  const q=$('q').value.trim().toLowerCase();if(!q){clearSel();return}
  let ids;
  if(q.startsWith('#'))ids=[+q.slice(1)].filter(i=>D.holes[i]);
  else ids=D.holes.filter(h=>h.pins.some(p=>{const n=p.n.toLowerCase();
    return n===q||n.startsWith(q+'.')||p.s.toLowerCase().includes(q)})).map(h=>h.id);
  highlight(ids);
  $('info').innerHTML=`<h2>${ids.length} hole(s) match</h2>`+pinsHtml(ids);
});

// issues, with a per-issue "checked" tick kept in this browser
let done={};try{done=JSON.parse(localStorage.getItem('vca-review-done')||'{}')}catch(e){}
const box=$('issues');
const names={add:'Add: PCB connects schematic-unconnected pins',conflict:'Conflict: PCB merges named schematic nets',gap:'Gap: schematic net split on PCB'};
['conflict','gap','add'].forEach(kind=>{
  const list=D.issues.filter(i=>i.kind===kind);if(!list.length)return;
  const g=document.createElement('div');g.className='grp '+kind;g.textContent=`${names[kind]} (${list.length})`;box.appendChild(g);
  list.forEach(it=>{
    const key=kind+'|'+it.title+'|'+it.detail;
    const d=document.createElement('div');d.className='iss';
    d.innerHTML=`<input type="checkbox" title="mark reviewed" ${done[key]?'checked':''}><div>${esc(it.title)}</div><div class="d">${esc(it.detail)}</div>`;
    d.querySelector('input').addEventListener('click',e=>{e.stopPropagation();done[key]=e.target.checked;
      try{localStorage.setItem('vca-review-done',JSON.stringify(done))}catch(_){}});
    d.addEventListener('click',()=>{document.querySelectorAll('.iss.on').forEach(e=>e.classList.remove('on'));
      d.classList.add('on');highlight(it.holes);zoomTo(it.holes);
      $('info').innerHTML=`<h2>${esc(it.title)}</h2>`+pinsHtml([...new Set(it.holes)])});
    box.appendChild(d);
  });
});
if(D.swapped.length){const g=document.createElement('div');g.className='iss';
  g.innerHTML=`<div class="d">Pin 1↔last swapped to fit schematic: ${esc(D.swapped.join(' '))}</div>`;box.appendChild(g)}

addEventListener('keydown',e=>{
  if(e.target.tagName==='INPUT'&&e.target.type==='search')return;
  const set=v=>{document.querySelector(`input[name=ph][value="${v}"]`).checked=true;setPhoto()};
  const flip=id=>{$(id).click()};
  ({'1':()=>set('front'),'2':()=>set('top'),'3':()=>set('bot'),'0':()=>set(''),
    t:()=>flip('cRed'),b:()=>flip('cBlue'),n:()=>flip('cNames'),f:()=>fit(),Escape:clearSel}[e.key]||(()=>{}))();
});
</script></body></html>
'''
