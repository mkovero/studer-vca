#!/usr/bin/env python3
"""Build studer-vca.kicad_pcb: same outline and edge pin-out as the original
module, SMD parts placed where their through-hole originals sat, nets from the
schematic, autorouted with Freerouting, GND pours on both layers.

Outline and connector come from the registered photos (connector-aligned
frame, 0.1" pitch from the J1 holes): 60.96 x 25.0 mm, pins 1-6 / 17-22 on a
22-position 2.54 mm row, pin 1 at x = 5.08 mm, row 2.1 mm above the bottom
edge. Run with KiCad's python (pcbnew); needs overlay/holes.csv,
overlay/pcb_netlist.json and tools/ref_alias.csv.

  python3 tools/make_pcb.py [--no-route]
"""
import argparse, csv, json, math, os, subprocess, sys, tempfile
from collections import defaultdict
import pcbnew

sys.path.insert(0, os.path.dirname(__file__))
from kicad_net import load_alias, find, val, parse

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(HERE, 'studer-vca.kicad_pcb')
SCH = os.path.join(HERE, 'studer-vca.kicad_sch')
FREEROUTING = os.environ.get('FREEROUTING', '/home/mui/src/ha/.tools/freerouting-2.4.1-linux-x64/bin/freerouting')
FPLIB = '/usr/share/kicad/footprints'

W, H = 60.96, 25.0              # board, mm
PIN1 = (5.08, 25.0 - 2.1)       # J1 pad 1
OX, OY = 100.0, 80.0            # board origin on the KiCad sheet
TRACK, CLEAR, VIA, DRILL = 0.2, 0.127, 0.6, 0.3   # JLC standard process: 0.1 mm min
POWER = {'GND', '+15V', '-15V'}
# routed first on a clear board: audio summing nodes, the long pin-6 run, and every net of
# the translinear core (matched pairs Q4-Q7, SOT-363 at 0.65 mm pitch)
PRIORITY = ['IN-', 'OUT', 'BIAS IN']
CORE = ['Q4', 'Q5', 'Q6', 'Q7']
LOCK_PRIORITY = False       # let the main pass reroute them if it must
# hand adjustments to the original-position placement (mm)
NUDGE = {}
PLACE = {}
AUTO = set()
# TO-92 U4 stays at its original top-right spot (next to Q12/Q13, R40/R41/R47): it is
# clamped inside the board and the SMD parts under it move to the nearest free spot
ANCHOR = {'U4'}
# like the original, U4's body overhangs the top edge: pad row this far below it (mm)
PAD_ROW_Y = {'U4': 1.3}


def mm(x, y): return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def schematic_netlist():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, SCH],
                       check=True, capture_output=True)
        t = parse(out)
    comps = {}
    for c in find(find(t, 'components')[0], 'comp'):
        fields = {f[1][1]: (f[2] if len(f) > 2 else '') for f in find(find(c, 'fields')[0], 'field')} if find(c, 'fields') else {}
        comps[val(c, 'ref')] = dict(value=val(c, 'value'), fp=val(c, 'footprint'), fields=fields)
    nets = {}
    for n in find(find(t, 'nets')[0], 'net'):
        nets[val(n, 'name')] = [(val(p, 'ref'), val(p, 'pin')) for p in find(n, 'node')]
    return comps, nets


def photo_to_board():
    """Map photo px (top-copper frame) -> board mm via the J1 holes."""
    J = json.load(open(os.path.join(HERE, 'overlay', 'pcb_netlist.json')))['holes']
    hx = {int(r['id']): (float(r['x']), float(r['y'])) for r in csv.DictReader(open(os.path.join(HERE, 'overlay', 'holes.csv')))}
    a, b = hx[J['J1.1']], hx[J['J1.12']]
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    px_per_pitch = math.hypot(b[0] - a[0], b[1] - a[1]) / 21
    ca, sa = math.cos(-ang), math.sin(-ang)
    rot = lambda p: (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca)
    ra = rot(a)
    row = sum(rot(hx[J[f'J1.{k}']])[1] for k in range(1, 13)) / 12

    def f(p):
        r = rot(p)
        return (PIN1[0] + (r[0] - ra[0]) * 2.54 / px_per_pitch, PIN1[1] + (r[1] - row) * 2.54 / px_per_pitch)
    return f, J, hx


def courtyards(fp):
    """Bounding box of each courtyard outline (J1 has two blocks)."""
    fp.BuildCourtyardCaches()
    ps = fp.GetCourtyard(pcbnew.F_CrtYd)
    out = [ps.Outline(i).BBox() for i in range(ps.OutlineCount())]
    return out or [fp.GetBoundingBox(False)]


def legalize(board, fixed, rounds=6):
    """Move any footprint whose courtyard overlaps another to its nearest free spot."""
    for _ in range(rounds):
        fps = list(board.GetFootprints())
        boxes = {f.GetReference(): courtyards(f) for f in fps}
        moved = 0
        for f in fps:
            r = f.GetReference()
            if r in fixed: continue
            mine = boxes[r]
            if any(a.Intersects(b) for o, bs in boxes.items() if o != r for a in mine for b in bs):
                place_free(board, f); boxes[r] = courtyards(f); moved += 1
        if not moved: return


def clamp_inside(fp, margin=0.3):
    """Shift fp so its courtyard lies inside the board."""
    bb = courtyards(fp)[0]
    lo, hi = mm(margin, margin), mm(W - margin, H - margin)
    dx = max(0, lo.x - bb.GetLeft()) - max(0, bb.GetRight() - hi.x)
    dy = max(0, lo.y - bb.GetTop()) - max(0, bb.GetBottom() - hi.y)
    fp.Move(pcbnew.VECTOR2I(dx, dy))


def place_free(board, fp, step=0.25, margin=0.15):
    """Move fp to the free position nearest its current one (courtyards, board inset)."""
    me = fp.GetReference()
    others = [b for o in board.GetFootprints() if o.GetReference() != me for b in courtyards(o)]
    p0 = fp.GetPosition(); best = None
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        for ix in range(int(W / step)):
            for iy in range(int(H / step)):
                pos = mm(ix * step, iy * step); fp.SetPosition(pos)
                bb = courtyards(fp)[0]; bb.Inflate(pcbnew.FromMM(margin))
                if bb.GetLeft() < mm(0, 0).x or bb.GetTop() < mm(0, 0).y or \
                   bb.GetRight() > mm(W, H).x or bb.GetBottom() > mm(W, H).y: continue
                if any(bb.Intersects(o) for o in others): continue
                d = (pos.x - p0.x) ** 2 + (pos.y - p0.y) ** 2
                if best is None or d < best[0]: best = (d, pos, rot)
    if best:
        fp.SetOrientationDegrees(best[2]); fp.SetPosition(best[1])
        print(f'{fp.GetReference()}: free spot at', pcbnew.ToMM(best[1].x) - OX, pcbnew.ToMM(best[1].y) - OY, 'rot', best[2])
    else:
        fp.SetPosition(p0); print(fp.GetReference(), 'no free spot')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-route', action='store_true')
    args = ap.parse_args()
    comps, nets = schematic_netlist()
    alias = load_alias()
    to_mm, J, hx = photo_to_board()

    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    # board constraints = JLCPCB standard 2-layer capability (router necks down at pad entries)
    ds.m_TrackMinWidth = pcbnew.FromMM(0.1)
    ds.m_HoleClearance = pcbnew.FromMM(0.2)
    ds.SetAuxOrigin(mm(0, H))                  # board bottom-left = fab/placement origin
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(pcbnew.FromMM(TRACK)); nc.SetClearance(pcbnew.FromMM(CLEAR))
    nc.SetViaDiameter(pcbnew.FromMM(VIA)); nc.SetViaDrill(pcbnew.FromMM(DRILL))
    pw = pcbnew.NETCLASS('Power')
    pw.SetTrackWidth(pcbnew.FromMM(0.3))   # ~20 mA per rail; pw.SetClearance(pcbnew.FromMM(CLEAR))
    pw.SetViaDiameter(pcbnew.FromMM(0.8)); pw.SetViaDrill(pcbnew.FromMM(0.4))
    ns = ds.m_NetSettings
    ns.SetNetclass('Power', pw)
    for n in POWER: ns.SetNetclassPatternAssignment(n, 'Power')

    netobj = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); netobj[name] = ni
    pad_net = {(r, p): name for name, nodes in nets.items() for r, p in nodes}

    # outline
    for (x0, y0), (x1, y1) in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
        s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(x0, y0)); s.SetEnd(mm(x1, y1)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(pcbnew.FromMM(0.1))
        board.Add(s)

    auto = []
    for ref, c in sorted(comps.items()):
        if ref.startswith('#'): continue
        lib, name = c['fp'].split(':')
        path = os.path.join(HERE, 'studer-vca.pretty') if lib == 'studer-vca' else os.path.join(FPLIB, lib + '.pretty')
        fp = pcbnew.FootprintLoad(path, name)
        fp.SetReference(ref); fp.SetValue(c['value'])
        fp.SetFPIDAsString(c['fp'])
        for k, v in c['fields'].items():      # all symbol fields (schematic parity), hidden
            if k in ('Footprint', 'Reference', 'Value'): continue
            fp.SetField(k, v or '')
            f = fp.GetField(k); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
        if ref != 'J1':   # dense board: reference text to the assembly (Fab) layer, silk stays clean
            fp.Reference().SetLayer(pcbnew.F_Fab)
        # original holes of this part (through the SMD ref alias)
        pins = sorted({p for (r, p) in pad_net if r == ref})
        holes = []
        for p in pins:
            o = alias.get((ref, p), (ref, p))
            h = J.get(f'{o[0]}.{o[1]}')
            if h is not None: holes.append((p, to_mm(hx[h])))
        if ref == 'J1':
            fp.SetPosition(mm(*PIN1))
        elif ref in PLACE:
            x, y, r = PLACE[ref]; fp.SetPosition(mm(x, y)); fp.SetOrientationDegrees(r)
        else:
            cx = sum(q[0] for _, q in holes) / len(holes); cy = sum(q[1] for _, q in holes) / len(holes)
            dx, dy = NUDGE.get(ref, (0, 0))
            fp.SetPosition(mm(cx + dx, cy + dy))
            if len(holes) == 2:     # two-terminal: follow the original lead axis, pin 1 on pin 1's side
                (p1, a), (p2, b) = sorted(holes)
                deg = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
                fp.SetOrientationDegrees(round(deg / 90) * 90 % 360)
        for pad in fp.Pads():
            n = pad_net.get((ref, pad.GetNumber()))
            if n: pad.SetNet(netobj[n])
        board.Add(fp)
        if ref in AUTO: auto.append(fp)
    for fp in auto: place_free(board, fp)
    for ref in ANCHOR:
        a = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        if ref in PAD_ROW_Y:     # keep original x (centre of the pad row), pads near the top edge
            a.SetOrientationDegrees(0)
            pads = sorted(a.Pads(), key=lambda p: p.GetNumber())
            cx = sum(p.GetPosition().x for p in pads) / len(pads)
            a.Move(pcbnew.VECTOR2I(0, mm(0, PAD_ROW_Y[ref]).y - pads[0].GetPosition().y))
        else:
            clamp_inside(a)
        box = courtyards(a)[0]; box.Inflate(pcbnew.FromMM(0.15))
        for f in list(board.GetFootprints()):
            if f.GetReference() in ANCHOR: continue
            if any(box.Intersects(b) for b in courtyards(f)): place_free(board, f)
    legalize(board, fixed={'J1'} | set(ANCHOR))

    board.Save(PCB)
    print('placed', len([f for f in board.GetFootprints()]), 'footprints on', PCB)

    if args.no_route: return
    prerouted = route_priority()
    print('pre-routed', ', '.join(PRIORITY), '+ core nets', f'({prerouted} segments, locked={LOCK_PRIORITY})')
    base = open(PCB).read()           # placed board, priority nets routed
    best = None
    for attempt, threads in enumerate((1, 4, 8, 2)):
        open(PCB, 'w').write(base)
        board = pcbnew.LoadBoard(PCB)
        for z in list(board.Zones()): board.Remove(z)
        with tempfile.TemporaryDirectory() as td:
            dsn, ses = os.path.join(td, 'b.dsn'), os.path.join(td, 'b.ses')
            pcbnew.ExportSpecctraDSN(board, dsn)
            r = subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', '100', '-mt', str(threads),
                                '--gui.enabled=false'], check=True, capture_output=True, text=True, timeout=3600)
            pcbnew.ImportSpecctraSES(board, ses)
            # second pass continues from the result (only unrouted connections get new wires)
            pcbnew.ExportSpecctraDSN(board, dsn)
            subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', '100', '-mt', str(threads),
                            '--gui.enabled=false'], check=True, capture_output=True, timeout=3600)
            pcbnew.ImportSpecctraSES(board, ses)
        add_pours(board)
        board.Save(PCB)
        n = drc_score()
        log = [l for l in (r.stdout + r.stderr).splitlines()
               if 'could not be routed' in l or l.startswith('  Net ') or 'Auto-routing stage completed' in l]
        print(f'attempt {attempt + 1} (-mt {threads}): {n[0]} unconnected, {n[1]} DRC errors')
        if best is None or n < best[0]: best = (n, open(PCB).read(), log)
        if n == (0, 0): break
    open(PCB, 'w').write(best[1])
    open(os.path.join(HERE, 'overlay', 'pcb_route.log'), 'w').write('\n'.join(best[2]) + '\n')
    txt = best[1]
    print('routed:', txt.count('\n\t(segment'), 'segments,', txt.count('\n\t(via'), 'vias;',
          best[0][0], 'unconnected,', best[0][1], 'DRC errors')


def route_priority():
    """Route only PRIORITY nets (others stripped to obstacles), import, lock, save."""
    board = pcbnew.LoadBoard(PCB)
    tmp = pcbnew.LoadBoard(PCB)
    for z in list(tmp.Zones()): tmp.Remove(z)
    pri = set(PRIORITY) | {pad.GetNetname() for f in tmp.GetFootprints() if f.GetReference() in CORE
                           for pad in f.Pads()} - POWER - {''}
    for f in tmp.GetFootprints():
        for pad in f.Pads():
            if pad.GetNetname() not in pri: pad.SetNetCode(0)
    with tempfile.TemporaryDirectory() as td:
        dsn, ses = os.path.join(td, 'p.dsn'), os.path.join(td, 'p.ses')
        pcbnew.ExportSpecctraDSN(tmp, dsn)
        subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', '50', '-mt', '1', '--gui.enabled=false'],
                       check=True, capture_output=True, timeout=1800)
        pcbnew.ImportSpecctraSES(board, ses)
    n = 0
    tracks = board.Tracks()
    for i in range(tracks.size() if hasattr(tracks, 'size') else len(tracks)):
        t = tracks[i]; t.SetLocked(LOCK_PRIORITY); n += 1
    board.Save(PCB)
    return n


def add_pours(board):
    """GND pours on both layers (after routing, so GND is routed as traces too)."""
    net = board.FindNet('GND')
    for layer in (pcbnew.B_Cu, pcbnew.F_Cu):
        z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(net)
        ol = z.Outline(); ol.NewOutline()
        for x, y in [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)]: ol.Append(mm(x, y))
        z.SetLocalClearance(pcbnew.FromMM(0.3)); z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)   # SMD pads solid, THT thermal
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)  # no floating copper
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    stitch(board, net)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    stitch_islands(board, net)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def stitch(board, net, pitch=2.5, r=0.55):
    """GND vias where both pours have copper with room around: ties pour islands top to bottom."""
    zones = [z for z in board.Zones() if z.GetNetname() == 'GND']
    r = pcbnew.FromMM(r)
    def solid(p):
        return all(any(z.HitTestFilledArea(z.GetLayer(), q) for z in zones if z.GetLayer() == L)
                   for L in (pcbnew.F_Cu, pcbnew.B_Cu)
                   for q in [p] + [pcbnew.VECTOR2I(p.x + dx, p.y + dy)
                                   for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r))])
    n = 0
    y = 1.5
    while y < H - 1.0:
        x = 1.5
        while x < W - 1.0:
            p = mm(x, y)
            if solid(p) and all(solid(pcbnew.VECTOR2I(p.x + pcbnew.FromMM(dx), p.y + pcbnew.FromMM(dy)))
                                for dx, dy in ((0.35, 0), (-0.35, 0), (0, 0.35), (0, -0.35))):
                v = pcbnew.PCB_VIA(board); v.SetPosition(p); v.SetNet(net)
                v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v); n += 1
            x += pitch
        y += pitch
    print(f'stitching vias: {n}')


def stitch_islands(board, net, step=0.25, r=0.5):
    """One GND via inside every pour island (either layer) where the other layer's pour is solid."""
    zones = {z.GetLayer(): z for z in board.Zones() if z.GetNetname() == 'GND'}
    rr = pcbnew.FromMM(r)
    def solid(layer, p):
        z = zones[layer]
        return all(z.HitTestFilledArea(layer, q) for q in
                   [p] + [pcbnew.VECTOR2I(p.x + dx, p.y + dy) for dx, dy in ((rr, 0), (-rr, 0), (0, rr), (0, -rr))])
    added = 0
    vias = []
    tr = board.Tracks()
    for i in range(tr.size() if hasattr(tr, 'size') else len(tr)):
        if tr[i].GetClass() == 'PCB_VIA': vias.append(tr[i].GetPosition())
    near = lambda p: any(abs(p.x - v.x) < pcbnew.FromMM(1.0) and abs(p.y - v.y) < pcbnew.FromMM(1.0) for v in vias)
    fp_, bp_ = zones[pcbnew.F_Cu].GetFilledPolysList(pcbnew.F_Cu), zones[pcbnew.B_Cu].GetFilledPolysList(pcbnew.B_Cu)
    for i in range(fp_.OutlineCount()):              # one via in every top/bottom island overlap
        for j in range(bp_.OutlineCount()):
            fo, bo = fp_.Outline(i), bp_.Outline(j)
            fb, bb2 = fo.BBox(), bo.BBox()
            x0, x1 = max(fb.GetLeft(), bb2.GetLeft()), min(fb.GetRight(), bb2.GetRight())
            y0, y1 = max(fb.GetTop(), bb2.GetTop()), min(fb.GetBottom(), bb2.GetBottom())
            if x0 >= x1 or y0 >= y1: continue
            if any(fo.PointInside(v) and bo.PointInside(v) for v in vias): continue
            done = False
            y = y0
            while y < y1 and not done:
                x = x0
                while x < x1 and not done:
                    p = pcbnew.VECTOR2I(int(x), int(y))
                    if fo.PointInside(p) and bo.PointInside(p) and not near(p) \
                            and solid(pcbnew.F_Cu, p) and solid(pcbnew.B_Cu, p):
                        v = pcbnew.PCB_VIA(board); v.SetPosition(p); v.SetNet(net); vias.append(p)
                        v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v)
                        added += 1; done = True
                    x += pcbnew.FromMM(step)
                y += pcbnew.FromMM(step)
    print(f'island stitching vias: {added}')


def drc_score():
    """(unconnected items, DRC errors) of the saved board, zones refilled."""
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'd.json')
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--save-board', '--format', 'json',
                        '-o', out, PCB], capture_output=True)
        d = json.load(open(out))
        return (len(d.get('unconnected_items', [])),
                sum(v['severity'] == 'error' for v in d['violations']))


if __name__ == '__main__':
    main()
