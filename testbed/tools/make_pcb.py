#!/usr/bin/env python3
"""Build testbed/studer-vca-testbed.kicad_pcb from the generated schematic.

100 x 80 mm, two layers, through-hole, GND pours. Placement is the point of this script: a
fixture's layout is about where a hand and a probe can reach, not about density, so the parts whose
position matters are pinned by name and everything else is packed into its block's rectangle.

  PINNED    connectors on the edges they take cables from, the module socket across the middle,
            the three pots and five jumpers on one reachable row, the test loops in a row of their
            own along the bottom edge.
  REGIONS   one rectangle per schematic block; the rest of that block's parts are packed into it
            row by row, largest courtyard first, on a 0.5 mm grid.

The module stands vertical in the socket and spans 60.25 mm, so nothing else may sit in the band it
covers - KEEPOUT - and the checks below enforce that, along with edge clearance and courtyard
overlap. Every check is fatal: a board is only written once it passes all of them.

  python3 testbed/tools/make_pcb.py            # place only
  python3 testbed/tools/make_pcb.py --route    # place, then route with KiCadRoutingTools and pour

Needs KiCad's python (pcbnew). The schematic comes first: run tools/sch_gen.py, not this, after
any change to the design.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
from collections import defaultdict
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
TESTBED = os.path.dirname(HERE)
ROOT = os.path.dirname(TESTBED)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from kicad_net import find, val, parse                          # noqa: E402

SCH = os.path.join(TESTBED, 'studer-vca-testbed.kicad_sch')
PCB = os.path.join(TESTBED, 'studer-vca-testbed.kicad_pcb')
FPLIB = '/usr/share/kicad/footprints'
KRT = os.environ.get('KRT', '/home/mui/src/KicadRoutingTools')

W, H = 120.0, 100.0                 # board: 100 x 80 did not hold 57 packed parts
OX, OY = 60.0, 60.0                 # board origin on the KiCad sheet
TRACK, CLEAR, VIA, DRILL = 0.3, 0.2, 0.8, 0.4    # a hand-built fixture: no reason to go fine
# GND stays a --power-net, i.e. left to the pours. Routing it as an ordinary net was tried and is
# worse: KiCadRoutingTools then lays 123 GND tracks that cut the F.Cu pour into islands, and five
# pads end up starved instead of one, with a link left unrouted as well.
RAILS = {'GND', '+15V', '-15V'}
EDGE_MARGIN = 1.0                   # copper to board edge
GRID = 0.5

# The socket: pad 1 of the first strip, and the 40.64 mm to pad 1 of the second, are the module's
# own fitted-pad geometry (studer-vca.pretty/Studer_Edge_12of22_P2.54mm.kicad_mod).
SOCKET1 = (30.0, 46.0)
SOCKET_SPAN = 40.64
# pin 1 is 4.00 mm from the module's left edge (calipers; ../tools/make_pcb.py PIN1). This read
# 2.54 until 2026-09-23, which left the band 1.46 mm short on the left.
MODULE_PIN1_FROM_EDGE, MODULE_LEN = 4.00, 60.25

# Nothing but the socket in the band the module covers when it stands up.
KEEPOUT = (SOCKET1[0] - MODULE_PIN1_FROM_EDGE - 1.0, SOCKET1[1] - 2.5,
           SOCKET1[0] - MODULE_PIN1_FROM_EDGE + MODULE_LEN + 1.0, SOCKET1[1] + 2.5)

# ---------------------------------------------------------------- floorplan
# ref -> (x, y, rotation). Everything here is placed where a hand or a cable needs it.
PINNED = {
    # cable entry along the top edge, each terminal above the block it feeds
    'TJ1': (14.0, 8.0, 0), 'TJ6': (38.0, 8.0, 0), 'TJ7': (52.0, 8.0, 0),
    'TJ5': (66.0, 8.0, 0), 'TJ4': (95.0, 8.0, 0),
    # the module socket, across the middle
    'TJ2': (SOCKET1[0], SOCKET1[1], 90), 'TJ3': (SOCKET1[0] + SOCKET_SPAN, SOCKET1[1], 90),
    # one row of adjustments and options, reachable with the module in place
    'TJP2': (8.0, 83.0, 0), 'TJP3': (16.0, 83.0, 0), 'TJP4': (24.0, 83.0, 0),
    'TJP1': (32.0, 83.0, 0), 'TJP5': (40.0, 83.0, 0),
    'TRV1': (55.0, 85.0, 0), 'TRV2': (70.0, 85.0, 0), 'TRV3': (85.0, 85.0, 0),
}
# test loops: their own row along the bottom edge, in the order the probing usually goes
TP_ROW_Y, TP_X0, TP_PITCH = 94.0, 12.0, 6.0

# block -> (x0, y0, x1, y1) for everything not pinned
REGIONS = {
    'power': (4.0, 16.0, 58.0, 41.0),
    'input': (60.0, 16.0, 78.0, 29.5),
    'cvadj': (60.0, 30.0, 78.0, 43.0),
    'iv': (80.0, 16.0, 116.0, 41.0),
    'servo': (4.0, 52.0, 44.0, 80.0),
    'cv': (46.0, 52.0, 86.0, 80.0),
    'null': (88.0, 52.0, 116.0, 80.0),
    'socket': (4.0, 52.0, 44.0, 80.0),          # nothing unpinned, kept for completeness
    'test': (4.0, 52.0, 44.0, 80.0),
}
# Placement nudges, applied after packing. TR19 landed where the F.Cu pour is pinched between its
# neighbours and the board edge, leaving its GND pad on an isolated island with one thermal spoke.
NUDGE = {'TR19': (0.0, 3.0), 'TR5': (0.0, 1.5)}
# Parts that pack better lying along the row than standing across it. TC7 (10 u film, 18 x 9 mm)
# stood up is taller than the servo region has left under the resistor row.
FLAT = {'TC7'}
# The two socket-flank support holes sit on the edge line with the corner ones. At x = 20 and 100
# they stood in the middle of the routing channel and a track ran 0.23 mm from one, against the
# 0.25 mm hole clearance - the router does not treat an NPTH hole as an obstacle.
MOUNT = [(5.0, 5.0), (115.0, 5.0), (5.0, 94.0), (115.0, 94.0), (5.0, 46.0), (115.0, 46.0)]
MOUNT_FP = ('MountingHole', 'MountingHole_3.2mm_M3')

# which schematic block each reference belongs to, taken from sch_gen's tables
sys.path.insert(0, HERE)
import sch_gen                                                  # noqa: E402
BLOCK = {ref.split('.')[0]: block for ref, _part, _v, block, _p in sch_gen.PARTS}


def stabilise_uuids(path):
    """Deterministic UUIDs and footprint order, borrowed from the module project's make_pcb.py.

    Footprints come out of FootprintLoad with fresh random UUIDs, so two runs with bit-identical
    placement wrote files that differed everywhere and listed the parts in a different order - and
    the router walks the file in order, so that alone can change the route.
    """
    import importlib.util
    src = os.path.join(ROOT, 'tools', 'make_pcb.py')
    spec = importlib.util.spec_from_file_location('studer_make_pcb', src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.stabilise_uuids(path)


def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def netlist():
    """-> ({ref: (footprint, value)}, {net: [(ref, pin)]}) from the schematic, via kicad-cli."""
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr',
                        '-o', out, SCH], check=True, capture_output=True)
        t = parse(out)
    comps = {}
    for c in find(find(t, 'components')[0], 'comp'):
        fp = val(c, 'footprint')
        if fp:                                   # power flags carry no footprint
            comps[val(c, 'ref')] = (fp, val(c, 'value') or '')
    nets = {}
    for n in find(find(t, 'nets')[0], 'net'):
        nodes = [(val(p, 'ref'), val(p, 'pin')) for p in find(n, 'node')]
        if len(nodes) > 1:
            nets[val(n, 'name').lstrip('/')] = nodes
    return comps, nets


def load(fp_id):
    lib, name = fp_id.split(':')
    fp = pcbnew.FootprintLoad(os.path.join(FPLIB, lib + '.pretty'), name)
    if fp is None:
        raise SystemExit(f'{fp_id}: footprint not found')
    return fp


def local_box(fp):
    """Courtyard box in mm *relative to the footprint's origin* -> (dx0, dy0, dx1, dy1).

    The origin is not the centre: on an axial resistor it is pad 1, so a part placed by its origin
    hangs off to one side. Everything below positions by this box instead.
    """
    fp.BuildCourtyardCaches()
    poly = fp.GetCourtyard(pcbnew.F_CrtYd)
    box = poly.BBox() if poly.OutlineCount() else fp.GetBoundingBox(False, False)
    px, py = pcbnew.ToMM(fp.GetPosition())
    return (pcbnew.ToMM(box.GetLeft()) - px, pcbnew.ToMM(box.GetTop()) - py,
            pcbnew.ToMM(box.GetRight()) - px, pcbnew.ToMM(box.GetBottom()) - py)


def size(fp):
    dx0, dy0, dx1, dy1 = local_box(fp)
    return dx1 - dx0, dy1 - dy0


def pack(board, refs, region, margin=2.0):
    """Lay parts into a rectangle, tallest first, row by row. -> the ones that did not fit."""
    x0, y0, x1, y1 = region
    placed, x, y, row_h = [], x0, y0, 0.0
    for ref, fp in sorted(refs, key=lambda r: -size(r[1])[1]):
        w, h = size(fp)
        if w > 1.8 * h and ref not in FLAT:   # axial parts stand up: a row of 3.5 mm-wide parts, not 13 mm
            fp.SetOrientationDegrees(90)
            w, h = size(fp)
        if x + w > x1:
            x, y, row_h = x0, y + row_h + margin, 0.0
        if y + h > y1:
            return [r for r, _ in refs if r not in placed]
        dx0, dy0, _dx1, _dy1 = local_box(fp)
        px = round((x - dx0) / GRID) * GRID          # so the courtyard's top-left lands on (x, y)
        py = round((y - dy0) / GRID) * GRID
        fp.SetPosition(mm(px, py))
        board.Add(fp)
        placed.append(ref)
        x, row_h = x + w + margin, max(row_h, h)
    return []


def place(board, comps):
    """Every footprint onto the board: pinned first, then each block packed into its region."""
    fps = {}
    for ref, (fp_id, value) in comps.items():
        fp = load(fp_id)
        fp.SetReference(ref)
        fp.SetValue(value)          # the schematic's value, not the reference: the fab BOM reads it
        fp.SetFPIDAsString(fp_id)   # with its library, or schematic parity flags every footprint
        if ref in sch_gen.MPN:      # the orderable part, hidden, where the value alone is ambiguous
            fp.SetField('MPN', sch_gen.MPN[ref])
            f = fp.GetField('MPN'); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
        # Default 1 mm reference text is wider than these parts are apart: at the packing margin
        # that fits the board, KiCad's silkscreen check flags the text against the next part's
        # outline. Shrinking the text is the fix that does not cost placement density.
        t = fp.Reference()
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        t.SetTextThickness(pcbnew.FromMM(0.12))
        fps[ref] = fp
    for ref, (x, y, rot) in PINNED.items():
        fp = fps[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(mm(x, y))
        board.Add(fp)
    tps = sorted((r for r in fps if r.startswith('TTP')), key=lambda r: int(r[3:]))
    for i, ref in enumerate(tps):
        fps[ref].SetPosition(mm(TP_X0 + i * TP_PITCH, TP_ROW_Y))
        board.Add(fps[ref])
    rest = defaultdict(list)
    for ref, fp in fps.items():
        if ref not in PINNED and ref not in tps:
            rest[BLOCK[ref]].append((ref, fp))
    for block, refs in sorted(rest.items()):
        left = pack(board, refs, REGIONS[block])
        if left:
            raise SystemExit(f'{block}: no room in {REGIONS[block]} for {left}')
    for ref, (dx, dy) in NUDGE.items():
        fp = fps[ref]
        p = fp.GetPosition()
        fp.SetPosition(pcbnew.VECTOR2I(p.x + pcbnew.FromMM(dx), p.y + pcbnew.FromMM(dy)))
    return fps


def connect(board, nets):
    """Create the nets and hand each pad its own."""
    for name in sorted(nets):
        board.Add(pcbnew.NETINFO_ITEM(board, name))
    pads = {(fp.GetReference(), p.GetNumber()): p for fp in board.Footprints() for p in fp.Pads()}
    for name, nodes in nets.items():
        net = board.FindNet(name)
        for ref, pin in nodes:
            pad = pads.get((ref, pin))
            if pad is None:
                raise SystemExit(f'{ref}.{pin} on net {name} has no pad')
            pad.SetNet(net)


def outline(board):
    for a, b in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(*a))
        s.SetEnd(mm(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        board.Add(s)
    for i, (x, y) in enumerate(MOUNT, 1):
        fp = load(':'.join(MOUNT_FP))
        fp.SetReference(f'TH{i}')
        fp.SetPosition(mm(x, y))
        board.Add(fp)


def socket_legend(board):
    """Which way round the module goes. Its 1-6 / 17-22 pin pattern is symmetric, so it also
    seats turned round - and then CV ADJ and IN+, both straight onto op-amp inputs, land on +15 V
    and -15 V with the module unpowered. So: the module's outline, each socket's end pins numbered,
    and the module's own "1-6" / "17-22" legend repeated between the strips, to be matched by eye.
    """
    def line(a, b):
        s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(*a)); s.SetEnd(mm(*b)); s.SetLayer(pcbnew.F_SilkS)
        s.SetWidth(pcbnew.FromMM(0.15)); board.Add(s)

    def text(t, x, y, size=1.0):
        s = pcbnew.PCB_TEXT(board); s.SetText(t); s.SetLayer(pcbnew.F_SilkS)
        s.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        s.SetTextThickness(pcbnew.FromMM(0.15)); s.SetPosition(mm(x, y)); board.Add(s)

    x0 = SOCKET1[0] - MODULE_PIN1_FROM_EDGE
    x1, y = x0 + MODULE_LEN, SOCKET1[1]
    for a, b in [((x0, y - 2.0), (x1, y - 2.0)), ((x1, y - 2.0), (x1, y + 2.0)),
                 ((x1, y + 2.0), (x0, y + 2.0)), ((x0, y + 2.0), (x0, y - 2.0))]:
        line(a, b)
    last = SOCKET1[0] + SOCKET_SPAN + 5 * 2.54
    for label, x in (('1', SOCKET1[0]), ('6', SOCKET1[0] + 5 * 2.54),
                     ('17', SOCKET1[0] + SOCKET_SPAN), ('22', last)):
        text(label, x, y + 3.2)
    mid = (SOCKET1[0] + 5 * 2.54 + SOCKET1[0] + SOCKET_SPAN) / 2
    text('<- 1-6  MODULE  17-22 ->', mid, y, 0.8)


def checks(board):
    """Courtyard overlap, the module's band, and clearance to the board edge. All fatal."""
    bad = []
    boxes = {}
    for fp in board.Footprints():
        fp.BuildCourtyardCaches()
        poly = fp.GetCourtyard(pcbnew.F_CrtYd)
        box = poly.BBox() if poly.OutlineCount() else fp.GetBoundingBox(False, False)
        boxes[fp.GetReference()] = (pcbnew.ToMM(box.GetLeft()) - OX, pcbnew.ToMM(box.GetTop()) - OY,
                                    pcbnew.ToMM(box.GetRight()) - OX, pcbnew.ToMM(box.GetBottom()) - OY)
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        ax0, ay0, ax1, ay1 = boxes[a]
        if ax0 < EDGE_MARGIN or ay0 < EDGE_MARGIN or ax1 > W - EDGE_MARGIN or ay1 > H - EDGE_MARGIN:
            bad.append(f'{a} is off the board or inside the {EDGE_MARGIN} mm edge margin')
        if a not in ('TJ2', 'TJ3') and not a.startswith('TH'):
            kx0, ky0, kx1, ky1 = KEEPOUT
            if ax0 < kx1 and ax1 > kx0 and ay0 < ky1 and ay1 > ky0:
                bad.append(f'{a} sits under the module')
        for b in refs[i + 1:]:
            bx0, by0, bx1, by1 = boxes[b]
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                bad.append(f'{a} and {b} courtyards overlap')
    if bad:
        raise SystemExit('placement is not legal:\n  ' + '\n  '.join(sorted(set(bad))))


def socket_geometry(board):
    """The two strips must reproduce the module's own pad spacing, or the module will not seat."""
    pads = {(fp.GetReference(), p.GetNumber()): pcbnew.ToMM(p.GetPosition())
            for fp in board.Footprints() for p in fp.Pads()}
    a, b = pads[('TJ2', '1')], pads[('TJ2', '6')]
    c = pads[('TJ3', '1')]
    if abs((b[0] - a[0]) - 5 * 2.54) > 0.01 or abs(b[1] - a[1]) > 0.01:
        raise SystemExit(f'TJ2 does not run along x at 2.54 mm: pad 1 {a}, pad 6 {b}')
    if abs((c[0] - a[0]) - SOCKET_SPAN) > 0.01:
        raise SystemExit(f'TJ2.1 to TJ3.1 is {c[0] - a[0]:.2f} mm, not {SOCKET_SPAN}')


def rules(board):
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = pcbnew.FromMM(0.15)
    ds.m_HoleClearance = pcbnew.FromMM(0.25)
    ds.SetAuxOrigin(mm(0, H))                  # board bottom-left = fab/placement origin
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(pcbnew.FromMM(TRACK))
    nc.SetClearance(pcbnew.FromMM(CLEAR))
    nc.SetViaDiameter(pcbnew.FromMM(VIA))
    nc.SetViaDrill(pcbnew.FromMM(DRILL))
    # The rails feed two op-amps and the module at a few tens of mA; the width is for robustness
    # in a fixture that gets probed and reworked, not for the current.
    pw = pcbnew.NETCLASS('Power')
    pw.SetTrackWidth(pcbnew.FromMM(0.5))
    pw.SetClearance(pcbnew.FromMM(CLEAR))
    pw.SetViaDiameter(pcbnew.FromMM(VIA))
    pw.SetViaDrill(pcbnew.FromMM(DRILL))
    ds.m_NetSettings.SetNetclass('Power', pw)


def drilled_holes(board):
    """Every drilled hole already on the board: pads and vias alike."""
    pts = [p.GetPosition() for fp in board.Footprints() for p in fp.Pads() if p.GetDrillSizeX()]
    tr = board.Tracks()
    for i in range(tr.size() if hasattr(tr, 'size') else len(tr)):
        if tr[i].GetClass() == 'PCB_VIA':
            pts.append(tr[i].GetPosition())
    return pts


def near_hole(p, holes, keep=1.6):
    """A stitching via has to clear every other hole, or DRC calls them co-located."""
    k = pcbnew.FromMM(keep)
    return any(abs(p.x - h.x) < k and abs(p.y - h.y) < k for h in holes)


def stitch(board, net, pitch=3.0, r=0.6):   # 6.0 leaves an island isolated: 1 violation, 1 unconnected
    """GND vias wherever both pours have solid copper: ties the two planes together.

    Adapted from the module project's make_pcb.py. Without it the F.Cu pour is cut into islands by
    the signal tracks, and a pad whose only GND path is one of those islands is a starved thermal
    however the parts are shuffled - moving the part just moves the complaint to another pad.
    """
    zones = [z for z in board.Zones() if z.GetNetname() == 'GND']
    rr = pcbnew.FromMM(r)
    def solid(p):
        return all(any(z.HitTestFilledArea(z.GetLayer(), q) for z in zones if z.GetLayer() == L)
                   for L in (pcbnew.F_Cu, pcbnew.B_Cu)
                   for q in [p] + [pcbnew.VECTOR2I(p.x + dx, p.y + dy)
                                   for dx, dy in ((rr, 0), (-rr, 0), (0, rr), (0, -rr))])
    holes = drilled_holes(board)
    n, y = 0, 2.0
    while y < H - 1.5:
        x = 2.0
        while x < W - 1.5:
            p = mm(x, y)
            if solid(p) and not near_hole(p, holes):
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(p)
                v.SetNet(net)
                v.SetWidth(pcbnew.FromMM(VIA))
                v.SetDrill(pcbnew.FromMM(DRILL))
                board.Add(v)
                holes.append(p)
                n += 1
            x += pitch
        y += pitch
    return n


def stitch_islands(board, net, step=0.25, r=0.5):
    """One GND via inside every top/bottom island overlap the grid above missed."""
    zones = {z.GetLayer(): z for z in board.Zones() if z.GetNetname() == 'GND'}
    rr = pcbnew.FromMM(r)
    def solid(layer, p):
        z = zones[layer]
        return all(z.HitTestFilledArea(layer, q) for q in
                   [p] + [pcbnew.VECTOR2I(p.x + dx, p.y + dy)
                          for dx, dy in ((rr, 0), (-rr, 0), (0, rr), (0, -rr))])
    vias = drilled_holes(board)          # pads count too: a via on a pad is a co-located hole
    near = lambda p: near_hole(p, vias)
    fp_ = zones[pcbnew.F_Cu].GetFilledPolysList(pcbnew.F_Cu)
    bp_ = zones[pcbnew.B_Cu].GetFilledPolysList(pcbnew.B_Cu)
    added = 0
    for i in range(fp_.OutlineCount()):
        for j in range(bp_.OutlineCount()):
            fo, bo = fp_.Outline(i), bp_.Outline(j)
            fb, bb = fo.BBox(), bo.BBox()
            x0, x1 = max(fb.GetLeft(), bb.GetLeft()), min(fb.GetRight(), bb.GetRight())
            y0, y1 = max(fb.GetTop(), bb.GetTop()), min(fb.GetBottom(), bb.GetBottom())
            if x0 >= x1 or y0 >= y1:
                continue
            if any(fo.PointInside(v) and bo.PointInside(v) for v in vias):
                continue
            done, y = False, y0
            while y < y1 and not done:
                x = x0
                while x < x1 and not done:
                    p = pcbnew.VECTOR2I(int(x), int(y))
                    if (fo.PointInside(p) and bo.PointInside(p) and not near(p)
                            and solid(pcbnew.F_Cu, p) and solid(pcbnew.B_Cu, p)):
                        v = pcbnew.PCB_VIA(board)
                        v.SetPosition(p)
                        v.SetNet(net)
                        v.SetWidth(pcbnew.FromMM(VIA))
                        v.SetDrill(pcbnew.FromMM(DRILL))
                        board.Add(v)
                        vias.append(p)
                        added, done = added + 1, True
                    x += pcbnew.FromMM(step)
                y += pcbnew.FromMM(step)
    return added


def pours(board):
    net = board.FindNet('GND')
    for layer in (pcbnew.B_Cu, pcbnew.F_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(net)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)]:
            ol.Append(mm(x, y))
        z.SetLocalClearance(pcbnew.FromMM(0.4))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        # Wide spokes on a narrow thermal gap: with KiCad's defaults one GND pad got a single
        # spoke on F.Cu, which DRC counts as a starved thermal.
        z.SetThermalReliefGap(pcbnew.FromMM(0.3))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.6))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    net = board.FindNet('GND')
    n = stitch(board, net)
    filler.Fill(board.Zones())
    n += stitch_islands(board, net)
    filler.Fill(board.Zones())
    return n


def drc_count():
    """-> (violations, unconnected) from kicad-cli, the same check the fab gate uses."""
    import json
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'drc.json')
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--format', 'json', '-o', out, PCB],
                       check=False, capture_output=True)
        d = json.load(open(out))
    # kicad-cli here has no global footprint table, so every footprint that names its library gets
    # a lib_footprint_issues warning - configuration, not design (see tools/README.md)
    real = [v for v in d['violations'] if v['type'] not in ('lib_footprint_issues', 'lib_footprint_mismatch')]
    return len(real), len(d['unconnected_items'])


def drop_dangling(rounds=3):
    """Delete track stubs DRC calls dangling, by uuid, straight out of the file.

    The router leaves the odd 0.1 mm stub with one end connected to nothing. It is harmless
    electrically and it is still a DRC item, so it goes.
    """
    import json
    for _ in range(rounds):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, 'drc.json')
            subprocess.run(['kicad-cli', 'pcb', 'drc', '--format', 'json', '-o', out, PCB],
                           check=False, capture_output=True)
            d = json.load(open(out))
        ids = {i['uuid'] for v in d['violations'] if v['type'] == 'track_dangling'
               for i in v['items']}
        if not ids:
            return
        text = open(PCB).read()
        for u in ids:
            text = re.sub(r'\n\t\(segment(?:[^()]|\((?:[^()]|\([^()]*\))*\))*?\(uuid "'
                          + re.escape(u) + r'"\)\s*\)', '', text, count=1)
        open(PCB, 'w').write(text)


def route_until_clean(attempts=6):
    """Route, pour, and score; retry from the placed board until DRC is clean.

    The router is *not* deterministic: two serialized runs over an identical placement differ by
    thousands of lines of track geometry, and the quality varies with them - one run came back
    clean, the next with a starved thermal and a dangling track. So the board is not whatever the
    router last produced; it is the first attempt that scores 0 violations and 0 unconnected.
    """
    with tempfile.TemporaryDirectory() as td:
        placed = os.path.join(td, 'placed.kicad_pcb')
        # Strip the pours first. The router reads the board it is given, and a GND zone covering
        # the whole board tells it GND is already connected - it then writes no GND copper at all,
        # which is how one pad ended up hanging off an isolated pour island. Pours go back on
        # after routing.
        board = pcbnew.LoadBoard(PCB)
        for z in list(board.Zones()):
            board.Remove(z)
        board.Save(placed)
        best = None
        for attempt in range(1, attempts + 1):
            shutil.copy(placed, PCB)
            summary = route()
            drop_dangling()
            violations, unconnected = drc_count()
            print(f'  attempt {attempt}: {violations} violations, {unconnected} unconnected')
            if not violations and not unconnected:
                return attempt, summary
            score = (violations + unconnected, attempt)
            if best is None or score < best[0]:
                best = (score, open(PCB).read())
        open(PCB, 'w').write(best[1])
        raise SystemExit(f'no clean route in {attempts} attempts; best left in place with '
                         f'{best[0][0]} DRC items')


def route():
    """KiCadRoutingTools over the placed board, then pour. -> its summary lines."""
    board = pcbnew.LoadBoard(PCB)
    nets = sorted(str(n) for n in board.GetNetsByName().keys() if str(n))
    py = os.path.join(KRT, '.venv', 'bin', 'python')
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'routed.kicad_pcb')
        r = subprocess.run([py if os.path.exists(py) else sys.executable,
                            os.path.join(KRT, 'py_router', 'route.py'), PCB, out, '--nets', *nets,
                            '--layers', 'F.Cu', 'B.Cu', '--track-width', str(TRACK),
                            '--clearance', str(CLEAR), '--via-size', str(VIA),
                            '--via-drill', str(DRILL), '--power-nets', *sorted(RAILS),
                            '--power-nets-widths', *['0.5'] * len(RAILS),
                            '--grid-step', '0.1', '--fab-tier', 'standard', '--escalation', 'off'],
                           capture_output=True, text=True, cwd=KRT)
        if r.returncode or not os.path.exists(out):
            print((r.stdout + r.stderr)[-2000:])
            raise SystemExit('KiCadRoutingTools failed')
        shutil.copy(out, PCB)
    board = pcbnew.LoadBoard(PCB)
    for z in list(board.Zones()):
        board.Remove(z)
    pours(board)
    board.Save(PCB)
    stabilise_uuids(PCB)
    return [l for l in (r.stdout + r.stderr).splitlines() if l.startswith('JSON_SUMMARY')]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--route', action='store_true')
    args = ap.parse_args()

    comps, nets = netlist()
    board = pcbnew.BOARD()
    rules(board)
    place(board, comps)
    outline(board)
    socket_legend(board)
    connect(board, nets)
    socket_geometry(board)
    checks(board)
    pours(board)
    board.Save(PCB)
    stabilise_uuids(PCB)
    print(f'{os.path.relpath(PCB, ROOT)}: {len(comps)} footprints, {len(nets)} nets, '
          f'{W:g} x {H:g} mm, placement legal')
    if args.route:
        attempt, summary = route_until_clean()
        for line in summary:
            print(line)
        print(f'routed clean on attempt {attempt}')


if __name__ == '__main__':
    main()
