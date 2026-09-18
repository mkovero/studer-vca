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
def netlist(path):
    t=parse(path)
    comps={}
    for c in find(find(t,'components')[0],'comp'):
        comps[val(c,'ref')]=dict(value=val(c,'value'),fp=val(c,'footprint'),lib=(find(c,'libsource')[0] if find(c,'libsource') else None), sheet=val(find(c,'sheetpath')[0],'names') if find(c,'sheetpath') else None)
    nets={}
    for n in find(find(t,'nets')[0],'net'):
        nets[short(val(n,'name'))]=[(val(p,'ref'),val(p,'pin'),val(p,'pinfunction')) for p in find(n,'node')]
    return comps,nets
