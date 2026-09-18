#!/usr/bin/env python3
"""Extract copper connectivity from the traced overlays and compare it with the
KiCad schematic.

  1. build() from pcb_overlay registers photos / strokes / holes.
  2. Each connected red (top) or blue (bottom) stroke joins every hole it
     touches; holes are plated through, so both layers merge per hole.
  3. tools/pinmap.csv maps ref,pin -> hole position (x,y in the top-copper
     frame; the 'hole' column is only the id at the time of writing, see
     overlay/holemap.png). Positions with no detected hole add one.
     Parts whose note says 'auto-flip' (R, C) or 'guessed'/'by geometry'
     (transistor C/E) get pins 1<->last swapped if that agrees better with the
     schematic; every such swap is listed in compare.txt.
  4. The schematic netlist (kicad-cli) is compared pin-pair by pin-pair.

Outputs in overlay/: review.html (interactive), netmap.png, holemap.png,
pcb_nets.txt, compare.txt
"""
import argparse, csv, os, re, subprocess, sys, tempfile
from collections import defaultdict
import numpy as np, cv2
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(__file__))
from pcb_overlay import HERE, build, stroke_endpoints

TOUCH = 9      # px: stroke pixel this close to a hole centre connects it
REACH = 18     # px: a stroke *end* this close to a hole connects it
GAP = 6        # px: stroke ends this close to each other are one stroke
PAD_REACH = 32 # px: same, for the big edge-connector pads (strokes end on the pad body)


class DSU:
    def __init__(s, n): s.p = list(range(n))
    def find(s, a):
        while s.p[a] != a:
            s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a
    def union(s, a, b): s.p[s.find(a)] = s.find(b)


def _skeleton(m):
    from skimage.morphology import skeletonize
    return skeletonize(m > 0)


def stroke_labels(m, holes, cut=10, crossing_tol=35):
    """Label connected strokes, but treat X-shaped junctions away from holes as
    crossovers (two straight strokes that do not connect).
    Returns (label image, DSU over labels, list of (x, y, kind))."""
    sk = _skeleton(m)
    nb = cv2.filter2D(sk.astype(np.uint8), -1, np.ones((3, 3)), borderType=cv2.BORDER_CONSTANT)
    jp = np.argwhere(sk & (nb >= 4))[:, ::-1].astype(float)
    tree = cKDTree(holes)
    centres = []
    if len(jp):
        from scipy.cluster.hierarchy import fcluster, linkage
        cl = fcluster(linkage(jp, 'single'), 12, 'distance') if len(jp) > 1 else np.array([1])
        for c in np.unique(cl):
            ctr = jp[cl == c].mean(0)
            if tree.query(ctr)[0] > 14: centres.append(ctr)
    sy, sx = np.nonzero(sk)
    info = []
    for ctr in centres:
        d = np.hypot(sx - ctr[0], sy - ctr[1])
        ring = (d > cut + 1) & (d < cut + 4)
        ang = np.degrees(np.arctan2(sy[ring] - ctr[1], sx[ring] - ctr[0]))
        # cluster ring hits by angle into branches
        br = []
        for a in np.sort(ang):
            if br and (a - br[-1][-1]) < 25: br[-1].append(a)
            else: br.append([a])
        if len(br) > 1 and (br[0][0] + 360 - br[-1][-1]) < 25:
            br[0] = [a - 360 for a in br[-1]] + br[0]; br.pop()
        dirs = [np.mean(b) % 360 for b in br]
        kind = 'join'
        if len(dirs) == 4:
            opp = lambda a, b: abs(((a - b) % 360) - 180) < crossing_tol
            o = sorted(dirs)
            if opp(o[0], o[2]) and opp(o[1], o[3]): kind = 'cross'
        info.append((ctr, dirs, kind))
    mc = m.copy()
    for ctr, dirs, kind in info:
        if kind == 'cross': cv2.circle(mc, (int(ctr[0]), int(ctr[1])), cut, 0, -1)
    ncc, lab = cv2.connectedComponents(mc, connectivity=8)
    dsu = DSU(ncc)
    # bridge small breaks in hand-drawn strokes: stroke ends a few px apart
    ep = stroke_endpoints(mc)
    if len(ep) > 1:
        for i, j in cKDTree(ep).query_pairs(GAP):
            la, lb = lab[int(ep[i][1]), int(ep[i][0])], lab[int(ep[j][1]), int(ep[j][0])]
            if la and lb: dsu.union(la, lb)
    marks = []
    for ctr, dirs, kind in info:
        marks.append((ctr[0], ctr[1], kind))
        if kind != 'cross': continue
        # join each stub with the stub on the opposite side
        stubs = []
        for a in dirs:
            r = np.radians(a)
            px, py = ctr[0] + (cut + 3) * np.cos(r), ctr[1] + (cut + 3) * np.sin(r)
            win = lab[int(py) - 2:int(py) + 3, int(px) - 2:int(px) + 3]
            ids = [v for v in np.unique(win) if v]
            stubs.append((a, ids[0] if ids else 0))
        for i, (a, la) in enumerate(stubs):
            for b, lb in stubs[i + 1:]:
                if la and lb and abs(((a - b) % 360) - 180) < crossing_tol:
                    dsu.union(la, lb)
    return lab, dsu, marks


def apply_fixes(B, path):
    """tools/trace_fixes.csv: erase stroke pixels (layer top|bot) inside a disk."""
    if not os.path.exists(path): return []
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        key = 'red' if r['layer'] == 'top' else 'blue'
        if r['action'] == 'erase':
            B[key] = B[key].copy()
            cv2.circle(B[key], (int(r['x']), int(r['y'])), int(r['r']), 0, -1)
    return rows


def trace_nets(B, big_pads=()):
    holes = B['holes']; n = len(holes)
    dsu = DSU(n)
    tree = cKDTree(holes)
    yy, xx = np.mgrid[-TOUCH:TOUCH + 1, -TOUCH:TOUCH + 1]
    disk = (xx ** 2 + yy ** 2) <= TOUCH ** 2
    dangling, junctions, edges = [], [], []
    for layer, key in (('top', 'red'), ('bot', 'blue')):
        m = cv2.morphologyEx((B[key] > 0).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        lab, ldsu, marks = stroke_labels(m, holes)
        junctions += [(layer,) + mk for mk in marks]
        touch = defaultdict(set)
        for i, (x, y) in enumerate(holes):
            x, y = int(round(x)), int(round(y))
            win = lab[max(0, y - TOUCH):y + TOUCH + 1, max(0, x - TOUCH):x + TOUCH + 1]
            dk = disk[max(0, TOUCH - y):, max(0, TOUCH - x):][:win.shape[0], :win.shape[1]]
            for c in np.unique(win[dk]):
                if c: touch[ldsu.find(c)].add(i)
        for x, y in stroke_endpoints(m):
            c = ldsu.find(lab[int(y), int(x)])
            d, i = tree.query((x, y))
            if d > REACH:
                big = [j for j in big_pads if np.hypot(*(holes[j] - (x, y))) <= PAD_REACH]
                if big: d, i = 0, big[0]
            if d <= REACH: touch[c].add(i)
            elif c: dangling.append((layer, x, y))
        for c, hs in touch.items():
            if not c: continue
            hs = sorted(hs)
            for h in hs[1:]: dsu.union(hs[0], h)
            # spanning tree along the stroke (shortest links) for edge-level edits
            left, tree_ = set(hs[1:]), {hs[0]}
            while left:
                u, v = min(((u, v) for u in tree_ for v in left),
                           key=lambda e: np.hypot(*(holes[e[0]] - holes[e[1]])))
                edges.append((layer, u, v)); tree_.add(v); left.discard(v)
    B['_edges'] = edges
    groups = defaultdict(list)
    for i in range(n): groups[dsu.find(i)].append(i)
    return dsu, groups, junctions, dangling


def apply_measurements(edges, measured, n):
    """Cut traced hole-hole links so every measured open pair is separated.
    On the traced path between the pair, the longest link not confirmed by a
    measured beep is cut, repeatedly. Returns the cut edges."""
    conf = DSU(n)
    for a, b, beep, _ in measured:
        if beep: conf.union(a, b)
    adj = defaultdict(set)
    for _, u, v in edges: adj[u].add(v); adj[v].add(u)
    for a, b, beep, _ in measured:
        if beep: adj[a].add(b); adj[b].add(a)
    info = {frozenset((u, v)): (l, u, v) for l, u, v in edges}
    cut = []
    def path(a, b):
        prev = {a: None}; q = [a]
        for x in q:
            if x == b: break
            for y in adj[x]:
                if y not in prev: prev[y] = x; q.append(y)
        if b not in prev: return None
        p = [b]
        while prev[p[-1]] is not None: p.append(prev[p[-1]])
        return p
    for a, b, beep, _ in measured:
        if beep: continue
        while (p := path(a, b)):
            cand = [(u, v) for u, v in zip(p, p[1:])
                    if frozenset((u, v)) in info and conf.find(u) != conf.find(v)]
            if not cand: break  # contradiction between measurements
            u, v = cand[0] if len(cand) == 1 else max(cand, key=lambda e: abs(e[0] - e[1]))
            adj[u].discard(v); adj[v].discard(u); cut.append(info.pop(frozenset((u, v))))
    return cut


def load_pinmap(path, B, snap=12):
    """-> ({(ref,pin): hole}, {ref: note}); may append holes to B['holes']."""
    pm, notes = {}, {}
    for row in csv.DictReader(open(path)):
        xy = np.array([float(row['x']), float(row['y'])])
        d = np.hypot(*(B['holes'] - xy).T)
        i = int(d.argmin())
        if d[i] > snap:
            B['holes'] = np.vstack([B['holes'], xy]); i = len(B['holes']) - 1
        pm[(row['ref'], row['pin'])] = i
        notes[row['ref']] = row['note']
    return pm, notes


def resolve_orientation(pm, notes, dsu, sch_net_of, nets):
    """Swap first/last pin of flexible parts (single parts and pairs) while that
    increases the number of schematic pin pairs that are also joined on the PCB."""
    import itertools
    root = {k: dsu.find(h) for k, h in pm.items()}
    def score(rt):
        sc = 0
        for name, nodes in nets.items():
            ks = [(r, p) for r, p, _ in nodes if (r, p) in rt]
            for i, a in enumerate(ks):
                sc += sum(rt[a] == rt[b] for b in ks[i + 1:])
        return sc
    flex = [r for r, n in notes.items() if any(k in n for k in ('auto-flip', 'guessed', 'by geometry'))]
    ends = {r: (min(p for rr, p in pm if rr == r), max(p for rr, p in pm if rr == r)) for r in flex}
    def flipped(rt, refs):
        rt = dict(rt)
        for r in refs:
            a, b = (r, ends[r][0]), (r, ends[r][1])
            rt[a], rt[b] = rt[b], rt[a]
        return rt
    best = score(root); state = set()
    improved = True
    while improved:
        improved = False
        for combo in itertools.chain(((r,) for r in flex), itertools.combinations(flex, 2)):
            cand = flipped(root, combo); sc = score(cand)
            if sc > best:
                best, root, improved = sc, cand, True
                state ^= set(combo)
    for r in state:
        a, b = (r, ends[r][0]), (r, ends[r][1])
        pm[a], pm[b] = pm[b], pm[a]
    return sorted(state, key=lambda r: (r[0], int(r[1:])))


def sch_netlist(sch):
    sys.path.insert(0, os.path.dirname(__file__))
    from kicad_net import netlist
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr',
                        '-o', out, sch], check=True, capture_output=True)
        return netlist(out)


def render_holemap(B, path, s=3):
    top = B['front']
    x0, y0, x1, y1 = 40, 250, 1215, 770
    v = (top * 0.55).astype(np.uint8)
    v[B['red'] > 0] = (255, 40, 40)
    bb = B['blue'] > 0
    v[bb] = (0.3 * v[bb] + 0.7 * np.array([70, 130, 255])).astype(np.uint8)
    v = cv2.resize(v[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    for i, (x, y) in enumerate(B['holes']):
        p = (int((x - x0) * s), int((y - y0) * s))
        cv2.circle(v, p, 18, (255, 0, 255), 2)
        cv2.putText(v, str(i), (p[0] - 12, p[1] + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(v, str(i), (p[0] - 12, p[1] + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    for nm, (x, y) in B['labels']:
        p = (int((x - x0) * s) - 18, int((y - y0) * s) + 8)
        cv2.putText(v, nm, p, cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(v, nm, p, cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 230, 0), 2, cv2.LINE_AA)
    cv2.imwrite(path, cv2.cvtColor(v, cv2.COLOR_RGB2BGR))


def render_netmap(B, pm, dsu, path, s=3):
    """Top-copper photo, strokes, holes coloured per PCB net, pin names."""
    x0, y0, x1, y1 = 40, 250, 1215, 770
    v = (B['top'] * 0.4).astype(np.uint8)
    v[B['red'] > 0] = (200, 50, 50)
    bb = B['blue'] > 0
    v[bb] = (0.4 * v[bb] + 0.6 * np.array([70, 110, 220])).astype(np.uint8)
    v = cv2.resize(v[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    rng = np.random.default_rng(3)
    col = defaultdict(lambda: tuple(int(c) for c in rng.integers(90, 256, 3)))
    names = defaultdict(list)
    for (r, p), h in pm.items(): names[h].append(f'{r}.{p}')
    sizes = defaultdict(int)
    for i in range(len(B['holes'])): sizes[dsu.find(i)] += 1
    for i, (x, y) in enumerate(B['holes']):
        p = (int((x - x0) * s), int((y - y0) * s))
        root = dsu.find(i)
        c = col[root] if sizes[root] > 1 else (140, 140, 140)
        cv2.circle(v, p, 14, c, -1)
        cv2.putText(v, str(i), (p[0] - 10, p[1] + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
        t = ' '.join(names[i])
        if t:
            cv2.putText(v, t, (p[0] - 20, p[1] + 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.putText(v, t, (p[0] - 20, p[1] + 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1, cv2.LINE_AA)
    cv2.imwrite(path, cv2.cvtColor(v, cv2.COLOR_RGB2BGR))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(HERE, 'overlay'))
    ap.add_argument('--pinmap', default=os.path.join(HERE, 'tools', 'pinmap.csv'))
    ap.add_argument('--sch', default=os.path.join(HERE, 'studer-vca.kicad_sch'))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    B = build()
    pm, notes = load_pinmap(args.pinmap, B)
    apply_fixes(B, os.path.join(HERE, 'tools', 'trace_fixes.csv'))
    holes = B['holes']
    with open(os.path.join(args.out, 'holes.csv'), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['id', 'x', 'y'])
        for i, (x, y) in enumerate(holes): w.writerow([i, round(x, 1), round(y, 1)])
    render_holemap(B, os.path.join(args.out, 'holemap.png'))
    dsu, groups, junctions, dangling = trace_nets(B, [h for (r, _), h in pm.items() if r == 'J1'])
    # bare-board continuity measurements override the drawing
    from probe_plan import load_probes, plan, write_html
    measured = load_probes()
    traced_root = [dsu.find(i) for i in range(len(holes))]
    opens_vs_drawing = [(a, b, n) for a, b, beep, n in measured if not beep and traced_root[a] == traced_root[b]]
    cut = apply_measurements(B['_edges'], measured, len(holes))
    dsu = DSU(len(holes))
    cutset = {frozenset((u, v)) for _, u, v in cut}
    for _, u, v in B['_edges']:
        if frozenset((u, v)) not in cutset: dsu.union(u, v)
    for a, b, beep, _ in measured:
        if beep: dsu.union(a, b)
    groups = defaultdict(list)
    for i in range(len(holes)): groups[dsu.find(i)].append(i)

    comps, nets = sch_netlist(args.sch)
    sch_net_of = {}
    for name, nodes in nets.items():
        for r, p, _ in nodes: sch_net_of[(r, p)] = name
    swapped = resolve_orientation(pm, notes, dsu, sch_net_of, nets)
    by_hole = defaultdict(list)
    for (r, p), h in pm.items(): by_hole[h].append(f'{r}.{p}')
    # final board netlist (pins per PCB net) for tools/sch_apply.py
    conf = DSU(len(holes))
    for a, b, beep, _ in measured:
        if beep: conf.union(a, b)
    import json
    out_nets = defaultdict(list)
    for (r, p), h in sorted(pm.items()): out_nets[dsu.find(h)].append(f'{r}.{p}')
    json.dump(dict(nets=[sorted(v) for v in out_nets.values()],
                   holes={f'{r}.{p}': h for (r, p), h in sorted(pm.items())},
                   note='pins per PCB net; measured probes override the drawing'),
              open(os.path.join(args.out, 'pcb_netlist.json'), 'w'), indent=1)
    render_netmap(B, pm, dsu, os.path.join(args.out, 'netmap.png'))

    with open(os.path.join(args.out, 'pcb_nets.txt'), 'w') as f:
        for g in sorted(groups.values(), key=lambda g: -len(g)):
            pins = [x for h in g for x in by_hole[h]]
            f.write(f'{",".join(map(str, g))}: {" ".join(pins) or "-"}\n')
        f.write('\n# dangling stroke ends (no hole within %dpx)\n' % REACH)
        for l, x, y in dangling: f.write(f'{l} {x:.0f},{y:.0f}\n')
        f.write('\n# stroke junctions away from holes (cross = treated as not connected)\n')
        for l, x, y, k in junctions: f.write(f'{l} {x:.0f},{y:.0f} {k}\n')
        f.write('\n# holes with no pin assigned\n')
        f.write(' '.join(str(i) for i in range(len(holes)) if not by_hole[i]) + '\n')

    # Schematic connections are trusted where they exist. Classify each PCB net:
    #   ADD      - PCB ties pins the schematic leaves unconnected onto a net
    #   CONFLICT - PCB merges two named schematic nets (tracing/pinmap suspect)
    # and each schematic net whose pins land on several PCB nets as GAP
    # (stroke missing in the drawing, or pinmap wrong).
    fmt = lambda k: f'{k[0]}.{k[1]}'
    real = lambda n: n and not n.startswith('unconnected')
    pcb_nets = defaultdict(list)
    for k in sorted(pm): pcb_nets[dsu.find(pm[k])].append(k)
    add, conflict, ok = [], [], []
    issues = []  # structured copy for the review page
    for root, ks in sorted(pcb_nets.items(), key=lambda t: t[1]):
        if len(ks) < 2: continue
        named = defaultdict(list); loose = []
        for k in ks:
            n = sch_net_of.get(k)
            (named[n] if real(n) else loose).append(k)
        holes_s = ','.join(map(str, sorted(set(pm[k] for k in ks))))
        desc = '; '.join(f'{n}: {" ".join(map(fmt, v))}' for n, v in named.items())
        if len(named) > 1:
            conflict.append(f'holes {holes_s}\n    {desc}' + (f'\n    + unconnected: {" ".join(map(fmt, loose))}' if loose else ''))
            issues.append(dict(kind='conflict', title=' + '.join(named), holes=[pm[k] for k in ks],
                               detail=desc + (f'; unconnected: {" ".join(map(fmt, loose))}' if loose else '')))
        elif loose:
            tgt = next(iter(named)) if named else '(new net)'
            add.append(f'{tgt} += {" ".join(map(fmt, loose))}   [holes {holes_s}]' + (f'\n    already: {desc}' if named else ''))
            issues.append(dict(kind='add', title=f'{tgt} += {" ".join(map(fmt, loose))}', holes=[pm[k] for k in ks],
                               detail=f'already: {desc}' if named else 'new net'))
        else:
            ok.append(desc)
    gaps = []
    for name, nodes in nets.items():
        if not real(name): continue
        roots = defaultdict(list)
        for r, p_, _ in nodes:
            if (r, p_) in pm: roots[dsu.find(pm[(r, p_)])].append(fmt((r, p_)))
        if len(roots) > 1:
            gaps.append(f'{name}: ' + ' | '.join(' '.join(v) for v in roots.values()))
            issues.append(dict(kind='gap', title=name, detail=' | '.join(' '.join(v) for v in roots.values()),
                               holes=[pm[(r, p_)] for r, p_, _ in nodes if (r, p_) in pm]))
    steps = plan(issues, pm, dsu, measured)
    write_html(os.path.join(args.out, 'probe.html'), B, steps)
    with open(os.path.join(args.out, 'probe_plan.txt'), 'w') as f:
        for st in steps:
            f.write(f"step {st['n']} [{st['kind']}] {st['title']}\n  anchor {st['anchor']} {' '.join(st['pins'][st['anchor']])}\n")
            for k, t in enumerate(st['targets'], 1):
                f.write(f"  {k}. hole {t} {' '.join(st['pins'][t])}\n")
    lines = [f'# probes: {len(measured)} measured, {sum(b for _, _, b, _ in measured)} beep; '
             f'{len(steps)} probe steps left (overlay/probe.html)',
             *[f'# MEASURED OPEN but drawn connected: holes {a}-{b} {n}' for a, b, n in opens_vs_drawing],
             *[f'# traced link cut to honour measurements: {l} holes {u}-{v}' for l, u, v in cut],
             f'# pin 1<->last swapped vs pinmap.csv to fit schematic: {" ".join(swapped) or "-"}',
             f'# {len(ok)} PCB nets agree fully with schematic', '',
             f'## ADD ({len(add)}): PCB connects schematic-unconnected pins', *add, '',
             f'## CONFLICT ({len(conflict)}): PCB merges distinct schematic nets', *conflict, '',
             f'## GAP ({len(gaps)}): schematic net split across PCB nets', *gaps, '',
             '## schematic pins not in pinmap',
             ' '.join(sorted(fmt(k) for k in sch_net_of if k not in pm and not k[0].startswith('#')))]
    from review_html import write_review
    write_review(os.path.join(args.out, 'review.html'), B, pm, dsu, sch_net_of, issues, swapped,
                 junctions, dangling)
    open(os.path.join(args.out, 'compare.txt'), 'w').write('\n'.join(lines) + '\n')
    print(f'{len(holes)} holes, {len(groups)} PCB groups, {len(pm)} mapped pins, '
          f'{len(dangling)} dangling ends')


if __name__ == '__main__':
    main()
