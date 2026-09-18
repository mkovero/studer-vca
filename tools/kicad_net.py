"""Tiny KiCad s-expression netlist reader: netlist(path) -> (components, nets)."""
import re, sys
def parse(path):
    s=open(path).read()
    toks=re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+',s)
    def rd(i):
        if toks[i]=='(':
            l=[]; i+=1
            while toks[i]!=')':
                v,i=rd(i); l.append(v)
            return l,i+1
        t=toks[i]; return (t[1:-1].replace('\\"','"') if t[0]=='"' else t), i+1
    return rd(0)[0]
def find(l,k): return [x for x in l if isinstance(x,list) and x and x[0]==k]
def val(l,k):
    f=find(l,k); return f[0][1] if f else None
def short(name):
    """'/A-section "CV and bias"/CV' -> 'A/CV'"""
    return re.sub(r'^/([A-Za-z])-section "[^"]*"/', r'\1/', name)
def load_alias():
    """tools/ref_alias.csv: schematic ref.pin -> original board ref.pin (after the SMD part swap)."""
    import csv, os
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ref_alias.csv')
    if not os.path.exists(f): return {}
    return {(r['ref'], r['pin']): (r['orig_ref'], r['orig_pin']) for r in csv.DictReader(open(f))}
def netlist(path, alias=True):
    t=parse(path)
    comps={}
    for c in find(find(t,'components')[0],'comp'):
        comps[val(c,'ref')]=dict(value=val(c,'value'),fp=val(c,'footprint'),lib=(find(c,'libsource')[0] if find(c,'libsource') else None), sheet=val(find(c,'sheetpath')[0],'names') if find(c,'sheetpath') else None)
    nets={}
    for n in find(find(t,'nets')[0],'net'):
        nets[short(val(n,'name'))]=[(val(p,'ref'),val(p,'pin'),val(p,'pinfunction')) for p in find(n,'node')]
    if alias:
        a=load_alias()
        nets={k:[a.get((r,p),(r,p))+(f,) for r,p,f in v] for k,v in nets.items()}
    return comps,nets
