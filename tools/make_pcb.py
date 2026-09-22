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
# cap the router's JVM heap: default is 1/4 of RAM per run and runs were OOM-killed
FR_ENV = dict(os.environ, JAVA_TOOL_OPTIONS=os.environ.get('JAVA_TOOL_OPTIONS', '-Xmx1536m'))
# freerouting has no time limit of its own: bound it here. A pass that overruns fails only that
# attempt (the loop tries again with different settings) instead of killing the whole run.
FR_TIMEOUT = int(os.environ.get('FR_TIMEOUT', 5400))
FR_PASSES = os.environ.get('FR_PASSES', '100')
FPLIB = '/usr/share/kicad/footprints'

# Calipered on the working module 2026-09-21/22: 60.25 x 24.30 mm, pad row centre 1.0 mm above the
# bottom edge, pin 1 centre 4.0 mm from the left edge, last pad 2.80 mm from the right edge, pitch
# 2.54 confirmed. Those close to within 0.11 mm: 4.0 + 21 x 2.54 + 2.80 = 60.14 against 60.25
# measured. Replaces the photo-derived 60.96 x 25.0 with pin 1 at 5.08, which put the connector a
# millimetre out. (A first caliper pass read pin 1 at 2.54 mm, which would have hung R1/R2/R4 over
# the left edge - the leftmost component hole is 1.24 mm from the edge, i.e. 2.76 mm left of pin 1.)
W, H = 60.25, 24.30             # board, mm
PIN1 = (4.0, 24.30 - 1.0)       # J1 pad 1
OX, OY = 100.0, 80.0            # board origin on the KiCad sheet
TRACK, CLEAR, VIA, DRILL = 0.2, 0.127, 0.6, 0.3   # JLC standard process: 0.1 mm min
POWER = {'GND', '+15V', '-15V'}
# routed first on a clear board: audio summing nodes, the long pin-6 run, and every net of
# the translinear core (matched pairs Q4-Q7, SOT-363 at 0.65 mm pitch)
PRIORITY = ['IN-', 'OUT', 'BIAS IN']
CORE = ['Q4', 'Q5', 'Q6', 'Q7']
# thermal cluster: 2x2 common-centroid block at the core's original centre, NPN pairs
# (Q4, Q6) on one diagonal, PNP pairs (Q5, Q7) on the other; top half above bottom half
CLUSTER = {'Q4': (-1, -1), 'Q5': (1, -1), 'Q7': (-1, 1), 'Q6': (1, 1)}
CLUSTER_PITCH = 4.0          # mm between package centres
CLUSTER_KEEPOUT = None       # no-tracks area under the block (mm margin); None = off, it
                             # congested the bottom layer and the thermal gain is marginal
# Locking stage 1 was tried and is much worse: freerouting cannot move the locked tracks and
# returns 88-126 DRC errors (2026-09-20). Leave it off.
LOCK_PRIORITY = os.environ.get('LOCK_PRIORITY', '0') == '1'
# hand adjustments to the original-position placement (mm)
NUDGE = {}
PLACE = {}
AUTO = set()
# TO-92 U4 stays at its original top-right spot (next to Q12/Q13, R40/R41/R47): it is
# clamped inside the board and the SMD parts under it move to the nearest free spot
ANCHOR = {'U4'}
# 100 nF decoupling: on the BACK, directly under its op-amp, one pad by the supply pin (short
# via up) and the other in the B.Cu GND pour. ref -> (op-amp, supply pin, offset from the IC
# centre in mm, rotation)
# Under the package, on the back. Moving them beside the ICs instead was tried and routed much
# worse (26 unconnected vs 3), and under the pin is the better decoupling anyway (2026-09-20).
DECOUPLE = {'C4': ('U1', '8', (0.7, -1.4), 0), 'C5': ('U1', '4', (-0.7, 1.4), 0),
            'C6': ('U2', '8', (0.7, -1.4), 0), 'C7': ('U2', '4', (-0.7, 1.4), 0),
            'C8': ('U3', '8', (0.7, -1.4), 0), 'C9': ('U3', '4', (-0.7, 1.4), 0)}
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
    ps = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    out = [ps.Outline(i).BBox() for i in range(ps.OutlineCount())]
    return out or [fp.GetBoundingBox(False)]


def cluster_core(board):
    """Place the matched pairs as a tight 2x2 common-centroid block + B.Cu no-tracks area."""
    fps = {f.GetReference(): f for f in board.GetFootprints() if f.GetReference() in CLUSTER}
    cx = sum(f.GetPosition().x for f in fps.values()) / len(fps)
    cy = sum(f.GetPosition().y for f in fps.values()) / len(fps)
    half = pcbnew.FromMM(CLUSTER_PITCH / 2)
    for r, (i, j) in CLUSTER.items():
        fps[r].SetOrientationDegrees(0)
        fps[r].SetPosition(pcbnew.VECTOR2I(int(cx + i * half), int(cy + j * half)))
    print('core cluster at', round(pcbnew.ToMM(cx) - OX, 2), round(pcbnew.ToMM(cy) - OY, 2), 'mm')
    if CLUSTER_KEEPOUT is None: return
    k = pcbnew.ZONE(board); k.SetIsRuleArea(True); k.SetLayer(pcbnew.B_Cu)
    k.SetDoNotAllowTracks(True); k.SetDoNotAllowVias(False); k.SetDoNotAllowPads(False)
    k.SetDoNotAllowFootprints(False); k.SetDoNotAllowZoneFills(False)
    m = half + pcbnew.FromMM(1.5 + CLUSTER_KEEPOUT)
    ol = k.Outline(); ol.NewOutline()
    for dx, dy in ((-m, -m), (m, -m), (m, m), (-m, m)): ol.Append(pcbnew.VECTOR2I(int(cx + dx), int(cy + dy)))
    board.Add(k)
    print('core cluster at', round(pcbnew.ToMM(cx) - OX, 2), round(pcbnew.ToMM(cy) - OY, 2), 'mm')


def place_decoupling(board, margin=0.5):
    """Flip each decoupling cap to the back and park it beside its op-amp's supply pin. Falls back
    to the mirrored side / above / below when the first choice would hang off the board or land on
    another back-side part."""
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    lo, hi = mm(margin, margin), mm(W - margin, H - margin)
    for ref, (ic, pin, (dx, dy), rot) in DECOUPLE.items():
        cap, amp = fps.get(ref), fps.get(ic)
        if cap is None or amp is None: continue
        if not cap.IsFlipped(): cap.Flip(cap.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        cap.SetOrientationDegrees(rot)
        c = amp.GetPosition()
        others = [b for o in board.GetFootprints()
                  if o.GetReference() != ref and o.IsFlipped() for b in courtyards(o)]
        for ox, oy in ((dx, dy), (-dx, dy), (dx, -dy), (-dx, -dy), (0, dy * 2.4), (0, -dy * 2.4)):
            cap.SetPosition(pcbnew.VECTOR2I(c.x + pcbnew.FromMM(ox), c.y + pcbnew.FromMM(oy)))
            bb = courtyards(cap)[0]
            if bb.GetLeft() < lo.x or bb.GetTop() < lo.y or bb.GetRight() > hi.x or bb.GetBottom() > hi.y:
                continue
            if any(bb.Intersects(o) for o in others): continue
            break
        else:
            print(f'{ref}: no clear spot beside {ic}, left at the last candidate')


def legalize(board, fixed, rounds=6):
    """Move any footprint whose courtyard overlaps another to its nearest free spot."""
    for _ in range(rounds):
        fps = list(board.GetFootprints())
        boxes = {f.GetReference(): courtyards(f) for f in fps}
        side = {f.GetReference(): f.IsFlipped() for f in fps}
        moved = 0
        for f in fps:
            r = f.GetReference()
            if r in fixed: continue
            mine = boxes[r]
            if any(a.Intersects(b) for o, bs in boxes.items() if o != r and side[o] == side[r]
                   for a in mine for b in bs):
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
    flip = fp.IsFlipped()
    others = [b for o in board.GetFootprints()
              if o.GetReference() != me and o.IsFlipped() == flip for b in courtyards(o)]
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
    pw.SetTrackWidth(pcbnew.FromMM(0.3))   # ~20 mA per rail
    # must be set explicitly: without it the class keeps KiCad's 0.2 mm default, DRC checks the
    # power nets against that while freerouting works to CLEAR, and every near-miss becomes an error
    pw.SetClearance(pcbnew.FromMM(CLEAR))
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
        if ref in DECOUPLE:
            pass                       # placed under its op-amp once every footprint exists
        elif ref == 'J1':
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
    place_decoupling(board)
    cluster_core(board)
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
    legalize(board, fixed={'J1'} | set(ANCHOR) | set(CLUSTER) | set(DECOUPLE))
    place_decoupling(board)            # follow the op-amps if legalize moved them

    board.Save(PCB)
    print('placed', len([f for f in board.GetFootprints()]), 'footprints on', PCB)

    if args.no_route: return
    placed = open(PCB).read()         # placed, unrouted board
    best = None; r = None
    for attempt, threads in enumerate((1, 2, 1, 2, 1, 2)):
        open(PCB, 'w').write(placed)
        try:
            prerouted = route_priority(core=True)      # stage 1: core + audio nodes
        except subprocess.TimeoutExpired:
            print(f'attempt {attempt + 1}: priority pass timed out, skipping'); continue
        board = pcbnew.LoadBoard(PCB)
        for z in list(board.Zones()): board.Remove(z)
        timed_out = False
        with tempfile.TemporaryDirectory() as td:     # stage 2: everything else (+ continuation pass)
            dsn, ses = os.path.join(td, 'b.dsn'), os.path.join(td, 'b.ses')
            for _ in range(2):
                pcbnew.ExportSpecctraDSN(board, dsn)
                try:
                    r = subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', FR_PASSES,
                                        '-mt', str(threads), '--gui.enabled=false'], check=True,
                                       capture_output=True, text=True, timeout=FR_TIMEOUT, env=FR_ENV)
                except subprocess.TimeoutExpired:
                    print(f'attempt {attempt + 1}: routing pass hit FR_TIMEOUT={FR_TIMEOUT}s')
                    timed_out = True; break
                pcbnew.ImportSpecctraSES(board, ses)
        if timed_out and not board.Tracks().size(): continue
        add_pours(board)
        board.Save(PCB)
        n = drc_score()
        if n[0] and not n[1]: n = finish_last_mile()   # close stragglers with simple tracks
        log = [l for l in ((r.stdout + r.stderr) if r else '').splitlines()
               if 'could not be routed' in l or l.startswith('  Net ') or 'Auto-routing stage completed' in l]
        print(f'attempt {attempt + 1} (-mt {threads}, core {prerouted} seg): {n[0]} unconnected, {n[1]} DRC errors')
        if best is None or (n[1], n[0]) < (best[0][1], best[0][0]): best = (n, open(PCB).read(), log)
        if n == (0, 0): break
    if best is None: raise SystemExit('every routing attempt timed out; raise FR_TIMEOUT or lower FR_PASSES')
    open(PCB, 'w').write(best[1])
    open(os.path.join(HERE, 'overlay', 'pcb_route.log'), 'w').write('\n'.join(best[2]) + '\n')
    txt = best[1]
    print('routed:', txt.count('\n\t(segment'), 'segments,', txt.count('\n\t(via'), 'vias;',
          best[0][0], 'unconnected,', best[0][1], 'DRC errors')


def route_priority(core=False, nets=()):
    """Route only the given nets (+ PRIORITY and core nets if core=True) on the saved board;
    other pads become plain obstacles, existing tracks stay. Import, save."""
    board = pcbnew.LoadBoard(PCB)
    tmp = pcbnew.LoadBoard(PCB)
    for z in list(tmp.Zones()): tmp.Remove(z)
    pri = set(nets)
    if core:
        pri |= set(PRIORITY) | {pad.GetNetname() for f in tmp.GetFootprints() if f.GetReference() in CORE
                                for pad in f.Pads()} - POWER - {''}
    # nets routed in earlier stages keep their pads, so their wires stay valid in the session
    tr = tmp.Tracks()
    pri |= {tr[i].GetNetname() for i in range(tr.size())}
    for f in tmp.GetFootprints():
        for pad in f.Pads():
            if pad.GetNetname() not in pri: pad.SetNetCode(0)
    with tempfile.TemporaryDirectory() as td:
        dsn, ses = os.path.join(td, 'p.dsn'), os.path.join(td, 'p.ses')
        pcbnew.ExportSpecctraDSN(tmp, dsn)
        subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', '50', '-mt', '1', '--gui.enabled=false'],
                       check=True, capture_output=True, timeout=1800, env=FR_ENV)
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


def drc_items():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'd.json')
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--save-board', '--format', 'json',
                        '-o', out, PCB], capture_output=True)
        return json.load(open(out))


VIA_SETBACK = 1.0     # mm: how far off a track end the last-mile vias go


def finish_last_mile():
    """Close remaining unconnected pairs with simple straight / L tracks (top, or bottom via
    vias); keep a candidate only if it adds no DRC error. Returns the new (unconnected, errors)."""
    d = drc_items()
    for item in d.get('unconnected_items', []):
        a, b = item['items'][0], item['items'][1]
        pa = (a['pos']['x'], a['pos']['y']); pb = (b['pos']['x'], b['pos']['y'])
        base = open(PCB).read()
        ok = False
        # ends that all but touch on opposite layers only need one via to join them
        if ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** .5 < 0.6:
            for at in (pa, pb, ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)):
                open(PCB, 'w').write(base)
                board = pcbnew.LoadBoard(PCB)
                net = next(p.GetNet() for f in board.GetFootprints() for p in f.Pads()
                           if p.GetNetname() and p.GetNetname() in a['description'] + b['description'])
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
                v.SetNet(net); v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL))
                board.Add(v); board.Save(PCB)
                dd = drc_items()
                if sum(v2['severity'] == 'error' for v2 in dd['violations']) == 0 and \
                        len(dd.get('unconnected_items', [])) < len(d.get('unconnected_items', [])):
                    print(f"last mile: via joins {a['description'][:40]} <-> {b['description'][:40]}")
                    ok = True; break
            if not ok: open(PCB, 'w').write(base)
        for layer in ('F.Cu', 'B.Cu') if not ok else ():
            for corner in ((pb[0], pa[1]), (pa[0], pb[1]), None):
                open(PCB, 'w').write(base)
                board = pcbnew.LoadBoard(PCB)
                net = next(p.GetNet() for f in board.GetFootprints() for p in f.Pads()
                           if p.GetNetname() and p.GetNetname() in a['description'] + b['description'])
                def seg(p0, p1, lname):
                    t = pcbnew.PCB_TRACK(board); t.SetLayer(board.GetLayerID(lname)); t.SetNet(net)
                    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(p0[0]), pcbnew.FromMM(p0[1])))
                    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(p1[0]), pcbnew.FromMM(p1[1])))
                    t.SetWidth(pcbnew.FromMM(TRACK)); board.Add(t)
                ea, eb = pa, pb
                if layer == 'B.Cu':    # vias off the end points (never in an SMD pad), top stubs
                    dx, dy = pb[0] - pa[0], pb[1] - pa[1]; L = max((dx * dx + dy * dy) ** .5, 1e-6)
                    k = VIA_SETBACK
                    ea = (pa[0] + dx / L * k, pa[1] + dy / L * k); eb = (pb[0] - dx / L * k, pb[1] - dy / L * k)
                    for end, v_at in ((pa, ea), (pb, eb)):
                        seg(end, v_at, 'F.Cu')
                        v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(v_at[0]), pcbnew.FromMM(v_at[1])))
                        v.SetNet(net); v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v)
                    corner = ((eb[0], ea[1]) if corner and corner[0] == pb[0] else (ea[0], eb[1])) if corner else None
                pts = [ea] + ([corner] if corner else []) + [eb]
                for p0, p1 in zip(pts, pts[1:]): seg(p0, p1, layer)
                board.Save(PCB)
                dd = drc_items()
                errs = sum(v['severity'] == 'error' for v in dd['violations'])
                if errs == 0 and len(dd.get('unconnected_items', [])) < len(d.get('unconnected_items', [])):
                    print(f"last mile: {a['description'][:40]} <-> {b['description'][:40]} on {layer}")
                    ok = True; break
            if ok: break
        if not ok:
            open(PCB, 'w').write(base); print('last mile: could not close', a['description'][:40])
        d = drc_items()
    return (len(d.get('unconnected_items', [])), sum(v['severity'] == 'error' for v in d['violations']))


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
