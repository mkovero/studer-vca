"""Minimal KiCad schematic model: s-expression parse with text spans, symbol pin
tip positions, and wire/label/power connectivity across the sheet hierarchy.

Used by sch_apply.py; validated against kicad-cli's netlist (see check()).
"""
import math, os, re
from collections import defaultdict

TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


class Node(list):
    start = end = 0


def parse(text):
    stack, root = [], Node()
    cur = root
    for m in TOK.finditer(text):
        t = m.group()
        if t == '(':
            n = Node(); n.start = m.start(); cur.append(n); stack.append(cur); cur = n
        elif t == ')':
            cur.end = m.end(); cur = stack.pop()
        else:
            cur.append(t[1:-1].replace('\\"', '"') if t[0] == '"' else t)
    return root[0]


def kids(n, key):
    return [c for c in n if isinstance(c, list) and c and c[0] == key]


def kid(n, key):
    k = kids(n, key)
    return k[0] if k else None


def prop(n, name):
    for p in kids(n, 'property'):
        if p[1] == name: return p[2]


def key(x, y):
    return (round(float(x) * 100), round(float(y) * 100))


class Sheet:
    def __init__(self, path):
        self.path = path
        self.text = open(path).read()
        self.root = parse(self.text)
        self.lib = {}
        ls = kid(self.root, 'lib_symbols')
        for s in (kids(ls, 'symbol') if ls else []):
            pins = defaultdict(list)
            base = s[1].split(':')[-1]
            for sub in kids(s, 'symbol'):
                m = re.match(re.escape(base) + r'_(\d+)_(\d+)$', sub[1])
                unit = int(m.group(1)) if m else 0
                for p in kids(sub, 'pin'):
                    at = kid(p, 'at')
                    pins[unit].append((kid(p, 'number')[1], float(at[1]), float(at[2]), float(at[3])))
            self.lib[s[1]] = pins
        self.symbols = []
        for s in kids(self.root, 'symbol'):
            lib_id = kid(s, 'lib_id')[1]
            at = kid(s, 'at')
            mir = kid(s, 'mirror')
            ref = prop(s, 'Reference')
            inst = kid(s, 'instances')
            if inst:
                for pr in kids(inst, 'project'):
                    for pa in kids(pr, 'path'):
                        r = kid(pa, 'reference')
                        if r: ref = r[1]
            unit = int(kid(s, 'unit')[1]) if kid(s, 'unit') else 1
            self.symbols.append(dict(node=s, lib_id=lib_id, ref=ref, value=prop(s, 'Value'), unit=unit,
                                     x=float(at[1]), y=float(at[2]), rot=float(at[3]) if len(at) > 3 else 0,
                                     mirror=mir[1] if mir else None))
        self.wires = []
        for w in kids(self.root, 'wire'):
            xy = kids(kid(w, 'pts'), 'xy')
            self.wires.append(dict(node=w, a=key(xy[0][1], xy[0][2]), b=key(xy[1][1], xy[1][2]),
                                   uuid=kid(w, 'uuid')[1]))
        self.junctions = [key(kid(j, 'at')[1], kid(j, 'at')[2]) for j in kids(self.root, 'junction')]
        self.labels = []
        for kind in ('label', 'global_label', 'hierarchical_label'):
            for l in kids(self.root, kind):
                at = kid(l, 'at')
                self.labels.append(dict(node=l, kind=kind, name=l[1], p=key(at[1], at[2]),
                                        ang=float(at[3]) if len(at) > 3 else 0))

    def pins(self, s):
        """[(number, key(x,y), outward_angle_deg)] for a placed symbol."""
        lib = self.lib[s['lib_id']]
        out = []
        th = math.radians(s['rot'])
        for unit in (0, s['unit']):
            for num, px, py, pa in lib.get(unit, []):
                x, y = px, -py                        # library y is up
                dx, dy = math.cos(math.radians(pa)), -math.sin(math.radians(pa))
                c, sn = math.cos(th), math.sin(th)
                # schematic rotation is counter-clockwise on screen (y down)
                X = x * c + y * sn; Y = -x * sn + y * c
                DX = dx * c + dy * sn; DY = -dx * sn + dy * c
                # KiCad mirrors after rotating: x = about the horizontal axis
                if s['mirror'] == 'x': Y, DY = -Y, -DY
                if s['mirror'] == 'y': X, DX = -X, -DX
                # pin points from tip toward the body; outward is the opposite
                ang = math.degrees(math.atan2(DY, -DX)) % 360   # screen angle, y down
                out.append((num, key(s['x'] + X, s['y'] + Y), round(ang / 90) % 4 * 90))
        return out


def on_segment(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if (x - x1) * (y2 - y1) != (y - y1) * (x2 - x1): return False
    return min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)


class Design:
    def __init__(self, root_path):
        d = os.path.dirname(os.path.abspath(root_path))
        self.root = Sheet(root_path)
        self.sheets = {'/': self.root}
        for sh in kids(self.root.root, 'sheet'):
            f = [p[2] for p in kids(sh, 'property') if p[1] == 'Sheetfile'][0]
            self.sheets[f] = Sheet(os.path.join(d, f))

    def connectivity(self):
        """-> (pin_net {(ref,pin): netkey}, net_names {netkey: set(names)}, point info)"""
        parent = {}
        def f(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        def u(a, b): parent[f(a)] = f(b)
        pin_node = {}
        names = defaultdict(set)
        for sname, sh in self.sheets.items():
            P = lambda p: (sname, p)
            segs = [(w['a'], w['b']) for w in sh.wires]
            pts = set()
            for a, b in segs: pts |= {a, b}
            for a, b in segs: u(P(a), P(b))
            items = []
            for s in sh.symbols:
                for num, p, _ in sh.pins(s):
                    items.append(p)
                    if s['ref'] and not s['ref'].startswith('#'):
                        pin_node[(s['ref'], num)] = P(p)
                    elif s['lib_id'].startswith('power:') and s['value'] != 'PWR_FLAG':
                        u(P(p), ('NET', s['value']))
            for l in sh.labels:
                items.append(l['p'])
                if l['kind'] == 'global_label': u(P(l['p']), ('NET', l['name']))
                elif l['kind'] == 'label': u(P(l['p']), ('LOCAL', sname, l['name']))
            for p in set(items) | set(sh.junctions):
                for a, b in segs:
                    if p == a or p == b or on_segment(p, a, b): u(P(p), P(a))
            # wire end landing on another wire's interior
            for a, b in segs:
                for q in (a, b):
                    for c, d in segs:
                        if on_segment(q, c, d): u(P(q), P(c))
            # coincident pin/label points join even without wires
            for p in items: f(P(p))
        for n in list(parent):
            if isinstance(n, tuple) and n[0] in ('NET', 'LOCAL'):
                names[f(n)].add(n[-1] if n[0] == 'NET' else n[2])
        from kicad_net import load_alias
        alias = load_alias()
        pin_net = {alias.get(k, k): f(v) for k, v in pin_node.items()}
        # label -> net, so callers can delete labels on a given net
        self.label_net = [(sh, l, f((sname, l['p']))) for sname, sh in self.sheets.items() for l in sh.labels]
        return pin_net, names


def check(design, kicad_nets):
    """Compare our pin grouping with kicad-cli's; -> list of mismatches."""
    pin_net, _ = design.connectivity()
    ours = defaultdict(set)
    for k, v in pin_net.items(): ours[v].add(k)
    theirs = {}
    for name, nodes in kicad_nets.items():
        for r, p, _ in nodes: theirs[(r, p)] = name
    bad = []
    for grp in ours.values():
        tn = {theirs.get(k) for k in grp}
        if len(tn) > 1: bad.append(('merged', sorted(grp)))
    for name, nodes in kicad_nets.items():
        on = {pin_net.get((r, p)) for r, p, _ in nodes if not r.startswith('#')}
        if len(on) > 1: bad.append(('split', name))
    return bad
