#!/usr/bin/env python3
"""Build studer-vca.kicad_pcb: same outline and edge pin-out as the original
module, nets from the schematic, autorouted with Freerouting, GND pours on
both layers.

Parts sit where their through-hole originals sat - the hand-laid Studer layout,
which routes clean with KiCadRoutingTools. RELAX=1 anneals them off those spots
instead (STRUCTURE=1 then imposes rows and a per-sheet floorplan); that exists
because *freerouting* could not route the original placement, finishing 3-26
links short every time, and it costs the board its looks.

Outline and connector are calipered from the working module (see W/H below):
60.25 x 24.30 mm, pins 1-6 / 17-22 on a 22-position 2.54 mm row, pin 1 at
x = 4.0 mm, pad row 1.0 mm above the bottom edge. Run with KiCad's python
(pcbnew); needs overlay/holes.csv, overlay/pcb_netlist.json and
tools/ref_alias.csv.

  python3 tools/make_pcb.py [--no-route]
  RELAX=0 / RELAX_MOVES=230000 / RELAX_SEED=... tune the placement relaxation
"""
import argparse, csv, json, math, os, re, shutil, subprocess, sys, tempfile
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
# KiCadRoutingTools (github.com/drandyhaas/KiCadRoutingTools, installed in its own venv with the
# Rust core built from source). A grid A* router that reads and writes .kicad_pcb directly: no
# DSN/SES round trip, deterministic, and it routes this board in ~20 s where freerouting takes
# 5-15 min an attempt. ROUTER=freerouting keeps the old path.
KRT = os.environ.get('KRT', '/home/mui/src/KicadRoutingTools')
ROUTER = os.environ.get('ROUTER', 'krt' if os.path.exists(os.path.join(KRT, 'py_router', 'route.py'))
                        else 'freerouting')
# 0.1 left pour islands and a starved thermal. 0.05 routed the board until vias were kept out of
# SMD pads, which costs the router every escape it used to drill through a pad; at 0.05 it then
# left two nets open. 0.025 gives it back the room, and uses FEWER vias doing it (100 against the
# 136 of the via-in-pad board) because a finer grid finds surface routes rather than diving.
KRT_GRID = os.environ.get('KRT_GRID', '0.025')
# Rip-up budget. The default gave up on GND with two pad pairs still open at this grid.
MAX_RIPUP = os.environ.get('MAX_RIPUP', '200')

# Calipered on the working module 2026-09-21/22: 60.25 x 24.30 mm, pad row centre 1.0 mm above the
# bottom edge, pin 1 centre 4.0 mm from the left edge, last pad 2.80 mm from the right edge, pitch
# 2.54 confirmed. Those close to within 0.11 mm: 4.0 + 21 x 2.54 + 2.80 = 60.14 against 60.25
# measured. Replaces the photo-derived 60.96 x 25.0 with pin 1 at 5.08, which put the connector a
# millimetre out. (A first caliper pass read pin 1 at 2.54 mm, which would have hung R1/R2/R4 over
# the left edge - the leftmost component hole is 1.24 mm from the edge, i.e. 2.76 mm left of pin 1.)
W, H = 60.25, 24.30             # board, mm
PIN1 = (4.0, 24.30 - 1.0)       # J1 pad 1
OX, OY = 100.0, 80.0            # board origin on the KiCad sheet
BOARD_ID = 'STUDER VCA 1.911.290.81 REPRO  REV A  2026-09'   # back silkscreen
TRACK, CLEAR, VIA, DRILL = 0.2, 0.127, 0.6, 0.3   # JLC standard process: 0.1 mm min
# Edge-to-edge, every placed via to a same-net pad. This is an ASSEMBLY rule, not an electrical
# one, and nothing else in the chain enforces it: a via on its own net inside an SMD pad is legal
# copper, so KiCad's DRC passes it and a clean board still shipped 33 drilled holes inside solder
# pads across 24 parts, U2 and the SOT-363 core pairs among them. Tenting does not close a hole
# inside an exposed mask aperture; on the standard tented process ordered here - (capping no)
# (filling no) in the board setup - solder wicks down the barrel at reflow and starves the joint.
# Filled-and-capped (IPC-4761 Type VII) would be the other way out, and is a costlier process tier
# that has to be specified and paid for, not assumed. 0.2 puts the via barrel 0.35 mm clear of the
# pad edge and still routes.
SAME_NET_PAD_CLEAR = float(os.environ.get('SAME_NET_PAD_CLEAR', 0.2))
# hold the router to the pre-routed decoupling stubs rather than letting its cleanup rewrite them
KEEP_STUBS = os.environ.get('KEEP_STUBS', '1') == '1'
# router net ordering; '' = its default (mps). inside_out since the 2026-09-24 floorplan: with the
# core centred the left half is denser, and mps left one link open in every variant tried (R11's
# CORE_BOT, then R1's divider node); inside_out and original both route it clean, identically.
ORDERING = os.environ.get('ORDERING', 'inside_out')
POWER = {'GND', '+15V', '-15V'}
# routed first on a clear board: audio summing nodes, the long pin-6 run, and every net of
# the translinear core (matched pairs Q4-Q7, SOT-457 at 0.95 mm pitch)
PRIORITY = ['IN-', 'OUT', 'BIAS IN']
CORE = ['Q4', 'Q5', 'Q6', 'Q7']
# thermal cluster: 2x2 common-centroid block at the core's original centre, NPN pairs
# (Q4, Q6) on one diagonal, PNP pairs (Q5, Q7) on the other; top half above bottom half
CLUSTER = {'Q4': (-1, -1), 'Q5': (1, -1), 'Q7': (-1, 1), 'Q6': (1, 1)}
# mm between package centres. Also the via-room knob for the core: the four packages carry every
# net that failed to route in the 2026-09-22 GAP=0.15 run. SOT-363 sat at 4.0 mm, leaving
# 1.1-1.6 mm between 2.9 x 2.4 mm courtyards for a 0.6 mm via plus clearance. The BCM56DS/BCM53DS
# core (2026-09-24) is SOT-457, 4.1 x 3.5 mm, and 5.2 mm keeps the same gaps. Widening trades a
# little thermal coupling for room; the common-centroid arrangement is unaffected.
CLUSTER_PITCH = float(os.environ.get('CLUSTER_PITCH', 5.2))
CLUSTER_KEEPOUT = None       # no-tracks area under the block (mm margin); None = off, it
                             # congested the bottom layer and the thermal gain is marginal
# Locking stage 1 was tried and is much worse: freerouting cannot move the locked tracks and
# returns 88-126 DRC errors (2026-09-20). Leave it off.
LOCK_PRIORITY = os.environ.get('LOCK_PRIORITY', '0') == '1'
# hand adjustments to the original-position placement (mm)
NUDGE = {}
# ref -> (x, y, rotation). For a part the original board never had, so there is no hole to derive a
# position from and the fallback below parks it mid-board. R51 is U4's upper divider leg: it sat
# 23 mm away beside Q4, with the REF feedback crossing the core between the two matched-pair
# packages to get there. Here it closes the divider as a column - U4, R51, R47 - with R40's feed
# arriving from the left. The gap between U4 and R47 is 2.48 mm, so it lies flat: at 90 degrees the
# 3.05 mm courtyard does not fit. 0.26 mm of courtyard margin each side.
# R52 and R53 are the other two thirds of the 3.6 k feed to U4's cathode, split so no single 0603
# carries 198 mW (sch_redraw.py BUILD). R40 keeps its original spot in the R40/R41/R42/R43 column
# and these two go below R47, which is the nearest pair of legal spots with real margin: 0.31 mm
# to R43, 0.66 mm to R47, 0.60 mm to U3, 0.95 mm to R48. R52 sits lower than the nearest legal
# spot on purpose: at 0.41 mm from R47 there was no lane left for R47.1's own -15V track, and the
# router finished one net short.
#
# A tighter arrangement beside R40 exists on paper and must not be used. SNAP_TOL is 0.3 mm, so
# snap_axes can close a 0.15 mm gap, and then legalize() calls place_free() on whatever overlaps -
# which cascades: the first attempt at this moved U1 halfway across the board, and the decoupling
# stubs, drawn pad-to-pad, turned into 17 and 25 mm tracks shorting five nets. Anything placed by
# hand here wants more than SNAP_TOL of clearance, not less.
#
# The cost is a ~6 mm run from R52 up to R40. It is a DC supply feed to a shunt reference, not the
# REF node, so length there buys much less trouble than a displaced op-amp.
# Q1 is a BCM56DS holding the bias replica's two NPNs, Q1 and Q3 of the original board (Q3 is its
# unit B). Placed from the holes it would sit at the centroid of Q1 and Q3 - on top of Q2, which
# stands between them - so it takes Q1's own spot; Q2 keeps its own, and Q3's is left free.
PLACE = {'Q1': (21.11, 4.96, 0),
         'R51': (49.86, 6.63, 0),
         'R52': (49.90, 12.35, 0), 'R53': (52.50, 11.80, 90)}

# ---- floorplan, 2026-09-24 (owner: centre the core, tidy both sides) --------------------------
# The core block and its two resistor columns stood where Studer put them, 2.4 mm right of the
# board's centre; the edges had grown parts the through-hole spots could not hold (R4 alone by J1
# pin 1, the R40-R53 group around the shunt reference in no particular order). The centre block is
# now moved as a whole so the core's centre sits on the board's centre line (centre_core()), the
# left half is re-packed to make room for it, and the side groups are laid out in columns. The
# arrangement is still Studer's - op-amps stacked left, Q1/Q2 in a column, the core between its
# two resistor columns, the references right - only the spacing is new. Courtyards keep >= 0.25 mm.
CENTRE_BLOCK = ['Q4', 'Q5', 'Q6', 'Q7'] + [f'R{n}' for n in range(16, 36)]


def _column(x, refs, y0, pitch, rot):
    return {r: (x, round(y0 + i * pitch, 3), rot) for i, r in enumerate(refs)}


FLOOR = {}
# left edge: the CV ADJ divider (R1 R2 R4) and the U1/U2 input parts (C1 R3 C2), two columns
FLOOR.update(_column(1.25, ['R1', 'R2', 'R4'], 3.8, 3.5, 270))
FLOOR.update(_column(3.25, ['C1', 'R3'], 3.8, 3.5, 90))
# C2 lies flat beside U2 at its original height: pin 2 (U2's + input) faces U2.3 directly. Stood
# in the column it pointed away, with C7 in the way, and was the one link the router left open.
FLOOR['C2'] = (3.25, 16.47, 0)
# U2's input column moves 2.1 mm left. R12 and C3 (the IN+ -> C3 -> IN- network) stand upright
# below it, as on the original: continuing the column with them boxed R11 in (2.3 mm from the
# nearest via site) and its CORE_BOT link was the one the router could not close
for r, y, a in (('R5', 2.46, 0), ('R6', 4.96, 180), ('R7', 7.49, 0), ('R8', 9.56, 0),
                ('R9', 11.93, 0), ('R10', 13.86, 0), ('R11', 15.78, 180)):
    FLOOR[r] = (14.5, y, a)
FLOOR.update({'C3': (15.2, 19.6, 90), 'R12': (17.0, 19.6, 90)})
# the bias replica column follows the core block left. R13-R15 (Q2's base divider and Q1's unit-B
# collector load) move up the column under Q2: at x 18.9 their old spot above J1 pin 6 is inside
# J1's courtyard, and next to Q2 is where their nets go anyway
FLOOR.update({'Q1': (18.9, 4.96, 0), 'Q2': (18.9, 9.56, 0)})
FLOOR.update(_column(18.9, ['R13', 'R14', 'R15'], 13.2, 1.9, 180))
# right: the core-bias column follows the core; the references in three columns
for r, y, a in (('R36', 6.79, 270), ('R37', 11.23, 270), ('R38', 15.78, 90), ('R39', 20.23, 90)):
    FLOOR[r] = (40.25, y, a)
FLOOR['R50'] = (42.5, 3.02, 0)
FLOOR.update(_column(44.5, ['R40', 'R41', 'R42', 'R43', 'R44', 'R45', 'R46'], 5.2, 1.95, 0))
FLOOR.update({'U4': (48.5, 3.4, 0), 'R51': (48.5, 6.2, 0), 'R47': (48.5, 8.15, 0),
              'R52': (48.5, 10.1, 0), 'R53': (48.5, 12.05, 0)})
FLOOR.update({'Q13': (52.5, 3.4, 0), 'Q12': (52.5, 7.2, 0), 'R49': (56.5, 5.3, 90),
              'R48': (52.5, 10.6, 0)})
PLACE.update(FLOOR)
AUTO = set()
# Nothing is anchored any more. U4 used to be: it was the one TO-92, hand-soldered, and it kept
# its original top-right spot with the body overhanging the edge. It is a SOT-23 TL431 now, so it
# places like any other part and the relaxation below is free to put it where the routing wants it.
ANCHOR = set()
# 100 nF decoupling, one per op-amp supply pin: ref -> (op-amp, supply pin). place_decoupling()
# parks each one against that pin on the FRONT, so the board needs only one assembly side.
# It was on the back under the package until 2026-09-22 - a shorter loop, but it made these six
# caps the only back-side parts and so bought a whole second setup and reflow pass at the fab.
# (An earlier try at front-side placement routed much worse, 26 unconnected vs 3, but that was on
# the old packed placement; with the relaxed placement there is room.)
DECOUPLE = {'C4': ('U1', '8'), 'C5': ('U1', '4'),
            'C6': ('U2', '8'), 'C7': ('U2', '4'),
            'C8': ('U3', '8'), 'C9': ('U3', '4')}
# a part whose body may overhang the top edge: pad row this far below it (mm). Empty since U4
# stopped being a TO-92; kept because the ANCHOR path still supports it.
PAD_ROW_Y = {}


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
        sp = find(c, 'sheetpath')
        sheet = (val(sp[0], 'names') if sp else '/').strip('/').split('-')[0] or '?'
        comps[val(c, 'ref')] = dict(value=val(c, 'value'), fp=val(c, 'footprint'), fields=fields,
                                    sheet=sheet)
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


def silk_boxes(fp):
    """Bounding boxes of a footprint's visible silkscreen text.

    J1's "1-6" / "17-22" legends are the only silkscreen text on the board - every reference is on
    F.Fab - and they sit just above the pad row, telling you which way round the module goes. They
    are worth keeping, so the placement has to treat them as obstacles instead: parts that land on
    top of them produce silk-over-copper warnings and an unreadable legend.
    """
    out = []
    for item, layer in ([(fp.Reference(), fp.Reference().GetLayer()),
                         (fp.Value(), fp.Value().GetLayer())]):
        if item.IsVisible() and 'Silkscreen' in fp.GetBoard().GetLayerName(layer):
            out.append(item.GetBoundingBox())
    g = fp.GraphicalItems()
    for i in range(g.size()):
        it = g[i]
        if 'TEXT' in it.GetClass().upper() and 'Silkscreen' in fp.GetBoard().GetLayerName(it.GetLayer()):
            out.append(it.GetBoundingBox())
    return out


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


def centre_core(board):
    """Move CENTRE_BLOCK as one so the core block's centre lands on the board's vertical centre line."""
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    cx = sum(fps[r].GetPosition().x for r in CLUSTER) / len(CLUSTER)
    dx = int(mm(W / 2, 0).x - cx)
    for r in CENTRE_BLOCK:
        fps[r].Move(pcbnew.VECTOR2I(dx, 0))
    print(f'core block centred: moved {pcbnew.ToMM(dx):+.2f} mm')


def place_decoupling(board, margin=0.5, clear=0.2):
    """Park each decoupling cap hard against its op-amp's supply pin, on the FRONT of the board.

    These used to sit on the back, directly under the pin. That is the shortest possible loop, but
    it made six 100 nF capacitors the only back-side parts on the whole board - which buys a second
    assembly setup and a second reflow pass at the fab for six passives that cost cents. At op-amp
    bandwidths (a few MHz GBW) a cap a millimetre from the pin on the same side decouples just as
    well, so the board is single-sided and the caps come round to the front.

    The candidate spots are generated from the real geometry rather than hard-coded offsets: just
    clear of the op-amp's courtyard, lined up with the supply pad, tried nearest-first.
    """
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    lo, hi = mm(margin, margin), mm(W - margin, H - margin)
    for ref, (ic, pin, *_rest) in DECOUPLE.items():
        cap, amp = fps.get(ref), fps.get(ic)
        if cap is None or amp is None: continue
        if cap.IsFlipped(): cap.Flip(cap.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        pad = next((q for q in amp.Pads() if q.GetNumber() == pin), None)
        if pad is None:
            print(f'{ref}: {ic} has no pin {pin}'); continue
        pp, ab = pad.GetPosition(), courtyards(amp)[0]
        # Deliberately *not* checking the rest of the board. This runs on the seed placement,
        # which is still packed, so a neighbour would push the cap onto a distant fallback - and
        # that offset is then frozen, because relax_placement() carries each cap as a rigid child
        # of its op-amp. Picking the geometrically best spot and letting the relaxation move the
        # pair as a unit is what keeps every cap ~2 mm from its pin instead of 6 or 7.
        others = [b for o in board.GetFootprints()
                  if o.GetReference() in (ic,) or (o.GetReference() in DECOUPLE
                                                   and DECOUPLE[o.GetReference()][0] == ic
                                                   and o.GetReference() != ref)
                  for b in courtyards(o)]
        # J1 and anything anchored never move, so a cap parked on them stays there: with RELAX=0
        # there is no annealing pass to sort it out afterwards, and C7/C9 sat on the connector.
        for o in board.GetFootprints():
            if o.GetReference() in {'J1'} | set(ANCHOR):
                others += courtyards(o) + silk_boxes(o)

        def fits(x, y, rot):
            """Place the cap there; -> distance from its nearest pad to the supply pad, or None."""
            cap.SetOrientationDegrees(rot)
            cap.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
            bb = courtyards(cap)[0]
            if bb.GetLeft() < lo.x or bb.GetTop() < lo.y or bb.GetRight() > hi.x or bb.GetBottom() > hi.y:
                return None
            if any(bb.Intersects(o) for o in others): return None
            return min(math.hypot(q.GetPosition().x - pp.x, q.GetPosition().y - pp.y) for q in cap.Pads())

        # half-extents of the cap's courtyard. They swap with orientation, so a rot-90 candidate
        # must clear the package by the *width* - getting this wrong pushed three of the six caps
        # onto a fallback spot 6.7 mm away instead of the 2 mm one beside the pin.
        cap.SetOrientationDegrees(0); cb = courtyards(cap)[0]
        hw, hh = cb.GetWidth() // 2, cb.GetHeight() // 2
        g = pcbnew.FromMM(clear)
        cands = [(pp.x, ab.GetTop() - hw - g, 90), (pp.x, ab.GetBottom() + hw + g, 90),
                 (pp.x, ab.GetTop() - hh - g, 0), (pp.x, ab.GetBottom() + hh + g, 0),
                 (ab.GetLeft() - hw - g, pp.y, 0), (ab.GetRight() + hw + g, pp.y, 0),
                 (ab.GetLeft() - hh - g, pp.y, 90), (ab.GetRight() + hh + g, pp.y, 90)]
        best = None
        for x, y, rot in cands:
            d = fits(x, y, rot)
            if d is not None and (best is None or d < best[0]): best = (d, x, y, rot)
        if best is None:
            print(f'{ref}: no clear spot beside {ic} pin {pin}, left at the last candidate')
        else:
            fits(best[1], best[2], best[3])
            print(f'{ref}: {pcbnew.ToMM(best[0]):.2f} mm from {ic}.{pin}')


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
    others += [b for o in board.GetFootprints() if o.GetReference() != me for b in silk_boxes(o)]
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


# ---------------------------------------------------------------- placement relaxation
# The original layout put every part where its through-hole ancestor sat, which is a faithful
# reproduction but a poor SMD placement: those positions were chosen when component leads did much
# of the routing, and freerouting is not Studer's hand layout. Every run finished 3-26 links short.
# Relaxing the placement - optimising for wirelength instead of provenance - is the lever the
# state notes called for, since nothing about the module requires the original spots.
#
# Simulated annealing over (position, orientation) of rigid groups. Groups keep the arrangements
# that are there for electrical reasons: the 2x2 common-centroid core block, and each decoupling
# cap under its op-amp's supply pin. Geometry is read out of pcbnew once per group per orientation
# and the search then runs in plain Python, which is what makes a few hundred thousand moves cheap.
# Off by default again (2026-09-22): the original through-hole positions are a hand-laid Studer
# layout - op-amps stacked on the left, Q1-Q3 in a column, the core pairs symmetric in the middle -
# and they route clean in ~25 s now that KiCadRoutingTools does the routing. The relaxation existed
# to get *freerouting* through the board, and it cost the layout its looks. RELAX=1 brings it back.
RELAX = os.environ.get('RELAX', '0') == '1'
# A fixed number of moves, not a time budget. The time budget made the result depend on machine
# load - two runs with the same seed, one sharing the CPU with another router, gave 835 mm and
# 907 mm of wirelength and routed 3 and 13 links short. Same seed, same inputs -> same board now.
RELAX_MOVES = int(os.environ.get('RELAX_MOVES', 230000))
RELAX_SEED = int(os.environ.get('RELAX_SEED', 20260922))
GRID = 0.25            # mm: positions snap to this, which keeps the result tidy to the eye
EDGE = 0.4             # mm: keep courtyards this far inside the outline
# mm of extra breathing room between courtyards, and the routability knob. Wirelength alone packs
# parts tight and squeezes out the room a 0.6 mm via needs, so a placement can score better on
# wirelength and worse on links: measured 2026-09-22, same annealer, same seed,
#
#   GAP 0.15 -> 600 mm weighted, 9 unconnected   (every failure a via that would not fit)
#   GAP 0.50 -> 685 mm weighted, 0 unconnected   (first fully routed board of the project)
#
# against 960 mm / 3 unconnected for the original through-hole positions. 0.5 it is: the longer
# wirelength buys the channels the router actually needs.
GAP = float(os.environ.get('GAP', 0.5))
# net weights in the cost: GND and the rails are poured, so pulling them short buys little, while
# the audio and core nets are the ones that have to be routed cleanly
W_POWER, W_PRIORITY, W_NORMAL = 0.1, 2.5, 1.0

# --- structure -------------------------------------------------------------------------------
# Wirelength alone has no notion of order, and it shows: op-amps at three different heights, the
# core block off-centre, passives at arbitrary y. The original is a hand-laid Studer board - parts
# on rows, devices square to the board, each stage in its own area - so the structure is imposed
# here and the annealer optimises inside it rather than being asked to discover it.
#
#   * every part centre lands on a horizontal lane, which gives rows instead of scatter
#   * U1, U2, U3 and the matched-pair core all sit on one axis lane, so they line up
#   * the core block is pinned to the centre of the board
#   * each schematic sheet gets an x band, left to right in signal order: A CV in, B input/bias,
#     C log core, D references. That also matches the connector - pins 1-6 (CV, IN, BIAS) are at
#     the left end of the row and 17-22 (OUT, REF, supplies) at the right.
STRUCTURE = os.environ.get('STRUCTURE', '1') == '1'
LANE_PITCH, LANE_Y0, LANE_N = 2.5, 2.0, 8      # rows at 2.0, 4.5, ... 19.5 mm
AXIS_LANE = 3                                  # the lane U1/U2/U3 and the core share
BLOCK_SPAN = {'A': (0.00, 0.20), 'B': (0.20, 0.44), 'C': (0.44, 0.76), 'D': (0.76, 1.00)}
W_BLOCK = 40.0           # cost per mm that a part strays outside its sheet's x band
# Which block each op-amp belongs to. Their x is pinned to that band's centre rather than left to
# the search: at W_BLOCK = 4 the annealer cheerfully swapped U1 and U2 between blocks, and three
# op-amps evenly spread along one row is the look this board is after anyway.
AXIS_BLOCK = {'U1': 'A', 'U2': 'B', 'U3': 'D'}
AXIS_REFS = ('U1', 'U2', 'U3')
# Orientations a group may take when STRUCTURE is on. Two-pin passives are held horizontal: 0 and
# 180 are the same silhouette, so this costs nothing but makes every row read as a row. The core
# block is pinned square - it is a rigid group, and at 90 degrees its centre no longer sits where
# pinning the anchor puts it, which is how it ended up 4 mm off the board centre.
ROTS_PASSIVE = (0, 180)
PIN_ROT = {'Q4': 0}


def group_geometry(board, anchor, members):
    """Courtyard boxes and pad offsets of a rigid group, at each of the four orientations.

    Read from pcbnew rather than derived, so KiCad's rotate-then-mirror order and the flipped
    footprints' B_CrtYd courtyards are handled by the same code that will place the result."""
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    a = fps[anchor]
    a0, rot0 = a.GetPosition(), a.GetOrientationDegrees()
    home = {r: (fps[r].GetPosition(), fps[r].GetOrientationDegrees()) for r in members}
    out = {}
    for k in range(4):
        for r in members:              # rigid-body rotate each member about the anchor
            p, ro = home[r]
            fps[r].SetPosition(pcbnew.VECTOR2I(p.x, p.y))
            fps[r].SetOrientationDegrees(ro)
            if k: fps[r].Rotate(a0, pcbnew.EDA_ANGLE(90 * k, pcbnew.DEGREES_T))
        boxes, pads = [], []
        for r in members:
            f = fps[r]
            for b in courtyards(f):
                boxes.append((f.IsFlipped(), pcbnew.ToMM(b.GetLeft() - a0.x), pcbnew.ToMM(b.GetTop() - a0.y),
                              pcbnew.ToMM(b.GetRight() - a0.x), pcbnew.ToMM(b.GetBottom() - a0.y)))
            for pad in f.Pads():
                n = pad.GetNetname()
                if not n: continue
                q = pad.GetPosition()
                pads.append((n, pcbnew.ToMM(q.x - a0.x), pcbnew.ToMM(q.y - a0.y)))
        offs = {r: (pcbnew.ToMM(fps[r].GetPosition().x - a0.x), pcbnew.ToMM(fps[r].GetPosition().y - a0.y),
                    fps[r].GetOrientationDegrees(), fps[r].IsFlipped()) for r in members}
        out[k] = (boxes, pads, offs)
    for r in members:                  # put it back the way we found it
        p, ro = home[r]
        fps[r].SetPosition(p); fps[r].SetOrientationDegrees(ro)
    return out, (pcbnew.ToMM(a0.x) - OX, pcbnew.ToMM(a0.y) - OY)


# The original positions come from measuring a photograph, so parts Studer drew on one line sit
# up to 0.27 mm apart. Snapping each near-aligned group back onto a single line is faithful to the
# drawing and is what makes a column read as a column. SNAP=0 keeps the measured positions.
SNAP = os.environ.get('SNAP', '1') == '1'
SNAP_TOL = 0.3          # mm: parts within this of each other were meant to share a line


def snap_axes(board, tol=SNAP_TOL):
    """Pull parts that nearly share an x (or y) onto the average of the group."""
    moved = 0
    for axis in (0, 1):
        # Not snapped: the core block, which is rigid - snapping one of its rows onto a neighbour's
        # line breaks the common centroid - and the decoupling caps, which belong to their op-amp.
        # legalize() holds a cap fixed, so a cap snapped into its op-amp's courtyard moves the
        # op-amp instead: C5 took U1 21 mm across the board when the SOT-457 Q2 bridged two lines.
        fps = [f for f in board.GetFootprints()
               if f.GetReference() != 'J1' and f.GetReference() not in CLUSTER and f.GetReference() not in DECOUPLE]
        key = lambda f: pcbnew.ToMM(f.GetPosition().x if axis == 0 else f.GetPosition().y)
        groups, cur = [], []
        for f in sorted(fps, key=key):
            if cur and key(f) - key(cur[-1]) <= tol: cur.append(f)
            else: groups.append(cur); cur = [f]
        groups.append(cur)
        for g in groups:
            if len(g) < 2: continue
            target = round(sum(key(f) for f in g) / len(g), 3)
            for f in g:
                d = pcbnew.FromMM(target - key(f))
                if abs(d) < 100: continue                     # already there, in nm
                f.Move(pcbnew.VECTOR2I(d, 0) if axis == 0 else pcbnew.VECTOR2I(0, d))
                moved += 1
    if moved: print(f'snap: {moved} nudge(s) onto shared axes')
    return moved


def relax_placement(board, sheet_of=None, moves=None, seed=None):
    """Anneal the placement for wirelength, keeping every courtyard legal and inside the board."""
    import random, time
    moves = RELAX_MOVES if moves is None else moves
    rng = random.Random(RELAX_SEED if seed is None else seed)

    # groups: the core block moves as one, each decoupling cap rides with its op-amp
    child = {c: ic for c, (ic, *_) in DECOUPLE.items()}
    for r in CLUSTER:
        if r != 'Q4': child[r] = 'Q4'
    members = defaultdict(list)
    for f in board.GetFootprints():
        r = f.GetReference()
        members[child.get(r, r)].append(r)

    held = {'J1'} | set(ANCHOR)
    # group_geometry() records each member's orientation as it finds it, and the annealer's k is a
    # rotation *on top of* that. The seed places two-terminal parts along their original lead axis,
    # so "k = 0" meant "however this part happened to be seeded" - which is why holding passives to
    # k in (0, 180) still left a third of them standing vertically. Normalise first, then capture.
    if STRUCTURE:
        for f in board.GetFootprints():
            r = f.GetReference()
            if r[0] in 'RC' and r not in DECOUPLE and len(members.get(r, ())) == 1:
                f.SetOrientationDegrees(0)

    geom, start = {}, {}
    for a in members:
        if a in held: continue
        geom[a], start[a] = group_geometry(board, a, members[a])
    names = sorted(geom)

    # anything held is an obstacle and a set of fixed pads, not a variable
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    hard_fixed, silk_fixed, fixed_net = [], [], defaultdict(list)
    for a in sorted(held & set(members)):
        for r in members[a]:
            f = fps[r]
            # courtyards, plus the silkscreen legends, which parts must also stay off
            for b in courtyards(f):
                hard_fixed.append((f.IsFlipped(), pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY,
                                   pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY))
            for b in silk_boxes(f):
                silk_fixed.append((f.IsFlipped(), pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY,
                                   pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY))
            for pad in f.Pads():
                if pad.GetNetname():
                    q = pad.GetPosition()
                    fixed_net[pad.GetNetname()].append((pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY))

    # per group and orientation: net -> pad offsets, so a move only touches the nets it owns
    pads_by_net = {a: [defaultdict(list) for _ in range(4)] for a in names}
    for a in names:
        for k in range(4):
            for n, dx, dy in geom[a][k][1]: pads_by_net[a][k][n].append((dx, dy))
    net_groups = defaultdict(set)
    for a in names:
        for n in pads_by_net[a][0]: net_groups[n].add(a)
    weight = {n: (W_POWER if n in POWER else W_PRIORITY if n in PRIORITY else W_NORMAL)
              for n in sorted(set(net_groups) | set(fixed_net))}   # sorted: sum order is fixed

    # ---- structure: lanes, the shared axis, pinned anchors, per-sheet x bands
    lanes = [LANE_Y0 + i * LANE_PITCH for i in range(LANE_N)] if STRUCTURE else []
    axis_y = lanes[AXIS_LANE] if STRUCTURE else None
    sheet_of = sheet_of or {}
    band = {}          # group -> (x_lo, x_hi) it should stay inside
    pin = {}           # group -> (x or None, y or None), in anchor coordinates
    if STRUCTURE:
        for a in names:
            s = sheet_of.get(a)
            if s in BLOCK_SPAN:
                lo, hi = BLOCK_SPAN[s]
                band[a] = (lo * W, hi * W)
        for a in AXIS_REFS:                             # op-amps share one row, one per block
            if a not in names: continue
            lo, hi = BLOCK_SPAN[AXIS_BLOCK[a]]
            half = max(bx[3] - bx[1] for bx in geom[a][0][0]) / 2
            x = min(max((lo + hi) / 2 * W, half + EDGE), W - half - EDGE)
            pin[a] = (round(x / GRID) * GRID, axis_y)
        if 'Q4' in names:
            # the matched-pair block is the heart of the circuit: centre it on the board. Q4 sits
            # one half-pitch left of and above the cluster centre, so the anchor is offset by that.
            # Only true while the block stays square, which is why PIN_ROT holds it at 0.
            h = CLUSTER_PITCH / 2
            pin['Q4'] = (W / 2 - h, axis_y - h)

    def rots(g):
        """Orientations group g may take."""
        if g in PIN_ROT: return (PIN_ROT[g],)
        if STRUCTURE and len(members[g]) == 1 and g[0] in 'RC': return ROTS_PASSIVE
        # the three op-amps lie the same way, or the row stops reading as a row (U3 came out at 90)
        if STRUCTURE and g in AXIS_REFS: return (0, 180)
        return (0, 90, 180, 270)

    def snap_lane(y):
        return min(lanes, key=lambda v: abs(v - y)) if lanes else y

    state = {}
    for a in names:
        x, y = start[a]
        px, py = pin.get(a, (None, None))
        state[a] = (px if px is not None else round(x / GRID) * GRID,
                    py if py is not None else snap_lane(y),
                    [i for i in range(4) if i * 90 in rots(a)][0])

    if STRUCTURE:
        # Constructive seed: fill each sheet's band row by row before annealing. Annealing alone
        # cannot move a part across the board once everything is packed - the proposal span is a
        # few mm and every intermediate position overlaps something - so a part that starts in the
        # wrong block stays there. Q12 sat 24 mm outside its band through 160k moves for exactly
        # that reason. Starting inside the floorplan leaves the search only local work to do.
        def extent(g, k=0):
            bx = geom[g][k][0]
            return (max(b[3] for b in bx) - min(b[1] for b in bx),
                    max(b[4] for b in bx) - min(b[2] for b in bx))

        taken = []                                  # (x_lo, x_hi, y_lo, y_hi) already committed
        for g in pin:
            w, h = extent(g, state[g][2])
            x, y = state[g][0], state[g][1]
            taken.append((x - w / 2, x + w / 2, y - h / 2, y + h / 2))

        rows = sorted(lanes, key=lambda v: abs(v - axis_y))     # fill outward from the axis row
        cursor = {}
        for g in sorted((n for n in names if n not in pin),
                        key=lambda n: -extent(n)[0]):           # widest first packs tighter
            w, h = extent(g)
            lo, hi = band.get(g, (0.0, W))
            for ln in rows:
                x = max(cursor.get(ln, lo + w / 2), lo + w / 2)
                for _ in range(len(taken) + 1):                 # step past anything already there
                    hit = next((r for r in taken
                                if x - w / 2 - GAP < r[1] and x + w / 2 + GAP > r[0]
                                and ln - h / 2 - GAP < r[3] and ln + h / 2 + GAP > r[2]), None)
                    if hit is None: break
                    x = hit[1] + w / 2 + GAP
                if x + w / 2 <= min(hi + 2.0, W - EDGE):
                    state[g] = (round(x / GRID) * GRID, ln, state[g][2])
                    taken.append((x - w / 2, x + w / 2, ln - h / 2, ln + h / 2))
                    cursor[ln] = x + w / 2 + GAP
                    break
            else:                                               # band full: clamp, let the anneal sort it
                state[g] = (round(min(max(state[g][0], lo + w / 2), hi - w / 2) / GRID) * GRID,
                            snap_lane(state[g][1]), state[g][2])

    def block_cost(a, x):
        """How far this group's anchor strays outside its sheet's x band."""
        if a not in band: return 0.0
        lo, hi = band[a]
        return max(0.0, lo - x) + max(0.0, x - hi)

    def boxes_of(a):
        x, y, k = state[a]
        return [(s, x + x0, y + y0, x + x1, y + y1) for s, x0, y0, x1, y1 in geom[a][k][0]]

    def hpwl(n):
        xs = [p[0] for p in fixed_net.get(n, ())]; ys = [p[1] for p in fixed_net.get(n, ())]
        for a in net_groups[n]:
            x, y, k = state[a]
            for dx, dy in pads_by_net[a][k][n]: xs.append(x + dx); ys.append(y + dy)
        return (max(xs) - min(xs)) + (max(ys) - min(ys)) if xs else 0.0

    def overlap(b1, b2, gap=None):
        """Clearance shortfall between two boxes: the area they would share if each grew by
        gap/2 on every side. With gap=0 this is plain courtyard intersection.

        The cost function wants the inflated version - that is what pushes parts apart into
        routing channels - but *legality* is the gap=0 one. Confusing the two made main() run
        legalize() on placements that were already legal and merely tight, scattering them."""
        if b1[0] != b2[0]: return 0.0      # different sides never collide
        g = GAP if gap is None else gap
        w = min(b1[3], b2[3]) - max(b1[1], b2[1]) + g
        h = min(b1[4], b2[4]) - max(b1[2], b2[2]) + g
        return w * h if w > 0 and h > 0 else 0.0

    def off_board(b):
        return (max(0.0, EDGE - b[1]) + max(0.0, EDGE - b[2])
                + max(0.0, b[3] - (W - EDGE)) + max(0.0, b[4] - (H - EDGE)))

    fixed_boxes = hard_fixed + silk_fixed

    def clash_of(S):
        """Every clash term that involves a group in S, counted once."""
        tot = 0.0
        for a in S:
            for b1 in boxes_of(a):
                tot += 50.0 * off_board(b1)
                tot += sum(overlap(b1, b2) for b2 in fixed_boxes)
            for c in names:
                if c in S and c <= a: continue     # in-set pairs counted once, from the lower name
                if c == a: continue
                tot += sum(overlap(b1, b2) for b1 in boxes_of(a) for b2 in boxes_of(c))
        return tot

    # Overlap has to be effectively forbidden, not merely expensive. At 400 a 0.333 mm^2 overlap
    # costs 133, which the search will happily buy if it saves more than that in wirelength - and
    # it did, returning an illegal placement that legalize() then had to scatter. Large enough that
    # no wirelength gain can pay for it.
    PEN = 20000.0
    wl = {n: hpwl(n) for n in weight}
    wire = sum(weight[n] * v for n, v in wl.items())
    clash = clash_of(names)
    cur = wire + PEN * clash + W_BLOCK * sum(block_cost(a, state[a][0]) for a in names)
    best, best_state = cur, dict(state)
    start_wire = wire

    t0, t1 = 6.0, 0.02
    begin = time.time()
    n_moves = 0
    while n_moves < moves:
        T = t0 * (t1 / t0) ** (n_moves / moves)
        a = rng.choice(names)
        m = rng.random()

        def place(g, x, y, k):
            """A candidate for group g, honouring its pinned coordinates and the lane grid."""
            px, py = pin.get(g, (None, None))
            return (px if px is not None else round(x / GRID) * GRID,
                    py if py is not None else (snap_lane(y) if STRUCTURE else round(y / GRID) * GRID),
                    k)

        if m < 0.60:                              # slide along the row
            x, y, k = state[a]
            span = 0.5 + 10.0 * (T / t0)
            cand = {a: place(a, x + rng.uniform(-span, span), y, k)}
        elif m < 0.78:                            # hop to another row
            x, y, k = state[a]
            y2 = rng.choice(lanes) if STRUCTURE else y + rng.uniform(-6, 6)
            cand = {a: place(a, x + rng.uniform(-2, 2), y2, k)}
        elif m < 0.90:
            x, y, k = state[a]
            cand = {a: place(a, x, y, rng.choice([i for i in range(4) if i * 90 in rots(a)]))}
        else:
            b = rng.choice(names)
            if b == a: continue
            xa, ya, ka = state[a]; xb, yb, kb = state[b]
            cand = {a: place(a, xb, yb, ka), b: place(b, xa, ya, kb)}   # each keeps its own rot

        S = list(cand)
        old = {r: state[r] for r in S}
        touched = sorted({n for r in S for n in pads_by_net[r][0]})   # fixed order, fixed float sums
        d_clash = -clash_of(S)
        d_wire = -sum(weight[n] * wl[n] for n in touched)
        d_block = -sum(block_cost(r, state[r][0]) for r in S)
        state.update(cand)
        d_clash += clash_of(S)
        d_block += sum(block_cost(r, state[r][0]) for r in S)
        new_wl = {n: hpwl(n) for n in touched}
        d_wire += sum(weight[n] * v for n, v in new_wl.items())
        d = d_wire + PEN * d_clash + W_BLOCK * d_block
        n_moves += 1
        if d <= 0 or rng.random() < math.exp(-d / T):
            cur += d; wire += d_wire; clash += d_clash
            wl.update(new_wl)
            if cur < best: best, best_state = cur, dict(state)
        else:
            state.update(old)

    state = best_state
    wl = {n: hpwl(n) for n in weight}
    # report the three clash terms apart: they mean different things. Courtyard overlap between
    # parts is a hard failure, sitting on J1's silkscreen legend is a cosmetic one, and hanging
    # over the board edge is its own problem. Lumping them into one "overlap" number hid a run
    # whose parts were all legal and merely stood on the connector's legend.
    parts, tight, silk, edge = 0.0, 0.0, 0.0, 0.0
    movable = {a: boxes_of(a) for a in names}
    for i, a in enumerate(names):
        for b1 in movable[a]:
            edge += off_board(b1)
            silk += sum(overlap(b1, b2, 0) for b2 in silk_fixed)
            parts += sum(overlap(b1, b2, 0) for b2 in hard_fixed)
            tight += sum(overlap(b1, b2) for b2 in hard_fixed)
            for c in names[i + 1:]:
                parts += sum(overlap(b1, b2, 0) for b2 in movable[c])
                tight += sum(overlap(b1, b2) for b2 in movable[c])
    print(f'relax: {n_moves} moves in {time.time() - begin:.0f}s, wirelength {start_wire:.0f} -> '
          f'{sum(weight[n] * v for n, v in wl.items()):.0f} (weighted mm); '
          f'overlap {parts:.3f} mm^2, within {GAP} mm {tight:.3f} mm^2, '
          f'on silkscreen {silk:.3f} mm^2, over edge {edge:.3f} mm')

    # write the result back: anchor to its new spot, members to their stored offsets
    for a in names:
        x, y, k = state[a]
        for r, (dx, dy, ro, flip) in geom[a][k][2].items():
            f = fps[r]
            if f.IsFlipped() != flip: f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
            f.SetOrientationDegrees(ro)
            f.SetPosition(mm(x + dx, y + dy))
    # only a real courtyard overlap should make main() fall back to legalize(): standing on a
    # silkscreen legend is cosmetic, and scattering parts to fix it would cost more than it buys.
    return parts


# ---------------------------------------------------------------- via room
# A route costs minutes; a placement idea should not need one to be judged. This is a one-second
# check of the thing that actually failed on this board: every unrouted link so far was a *via
# drop* - an F.Cu and a B.Cu track on one net with nowhere to put a 0.6 mm via between them. So it
# asks, for every signal pad, how far the nearest spot is where a via fits clear of all pads.
#
# Calibrated 2026-09-22 against four boards with known outcomes:
#
#   board                          pads with no via site within 1.5 mm   worst   routed
#   0603, decoupling front                         0.0 %                 1.48    0 unconnected
#   0805, decoupling back                          1.1 %                 1.52    0
#   0805, GAP 0.15                                14.0 %                 3.00    9
#   0805, decoupling front                         0.5 %                 1.58    7
#
# It flags the gross failure (GAP 0.15) and misses the marginal one, so it is a diagnostic, not a
# gate: a high figure means do not bother routing, a low one does not promise a clean route. A
# RUDY wire-demand estimate was tried first and separated nothing - the failing single-sided board
# had the *lowest* demand - which is what pointed at via room instead.
VIA_ROOM_CELL = 0.1          # mm
VIA_ROOM_REACH = 1.5         # mm: a pad with no via site this close is starved


def via_room(board):
    """-> (share of signal pads with no via site within VIA_ROOM_REACH, worst distance, worst ref,
    share of the board free for vias)"""
    import numpy as np
    r = VIA / 2 + CLEAR
    nx, ny = int(W / VIA_ROOM_CELL) + 1, int(H / VIA_ROOM_CELL) + 1
    blocked = np.zeros((ny, nx), bool)
    pads = []
    for f in board.GetFootprints():
        for pad in f.Pads():
            bb = pad.GetBoundingBox()
            x0, x1 = pcbnew.ToMM(bb.GetLeft()) - OX - r, pcbnew.ToMM(bb.GetRight()) - OX + r
            y0, y1 = pcbnew.ToMM(bb.GetTop()) - OY - r, pcbnew.ToMM(bb.GetBottom()) - OY + r
            blocked[max(int(y0 / VIA_ROOM_CELL), 0):int(y1 / VIA_ROOM_CELL) + 1,
                    max(int(x0 / VIA_ROOM_CELL), 0):int(x1 / VIA_ROOM_CELL) + 1] = True
            if pad.GetNetname() and pad.GetNetname() != 'GND':      # GND reaches the pour instead
                q = pad.GetPosition()
                pads.append((pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY, f.GetReference()))
    m = int(0.5 / VIA_ROOM_CELL)
    blocked[:m, :] = blocked[-m:, :] = True; blocked[:, :m] = blocked[:, -m:] = True
    fy, fx = np.nonzero(~blocked)
    fx, fy = fx * VIA_ROOM_CELL, fy * VIA_ROOM_CELL
    d = np.array([np.min(np.hypot(fx - x, fy - y)) for x, y, _ in pads])
    k = int(np.argmax(d))
    return float(np.mean(d > VIA_ROOM_REACH)), float(d[k]), pads[k][2], float((~blocked).mean())


def preroute_decoupling(board):
    """Lay each decoupling cap's supply stub by hand, before the router runs.

    The bypass loop is the one piece of routing here that is not the router's to optimise: it
    wants to be the shortest track on the board, and nothing else may have that channel. Left to
    the router it did not stay that way. Once vias were kept out of SMD pads, the router put U2's
    + input through the 1.8 mm gap between U2.8 and C6, and +15V was then left with no way into
    the pin at all - its old way in had been a via drilled through the middle of the pad. One net
    unrouted, and the cure for it was the disease.

    place_decoupling() already parks each cap in line with its supply pin, so every stub is a
    single straight segment. --keep-input-copper holds the router to them.
    """
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    n = 0
    for ref, (ic, pin, *_rest) in DECOUPLE.items():
        cap, amp = fps.get(ref), fps.get(ic)
        if cap is None or amp is None: continue
        ap = next((q for q in amp.Pads() if q.GetNumber() == pin), None)
        if ap is None: continue
        cp = next((q for q in cap.Pads() if q.GetNetname() == ap.GetNetname()), None)
        if cp is None:
            print(f'{ref}: no pad on {ap.GetNetname()}'); continue
        t = pcbnew.PCB_TRACK(board)
        t.SetLayer(pcbnew.F_Cu); t.SetNet(ap.GetNet())
        t.SetStart(ap.GetPosition()); t.SetEnd(cp.GetPosition())
        t.SetWidth(pcbnew.FromMM(0.3))       # a power net, same width the router gives them
        board.Add(t); n += 1
    print('decoupling stubs pre-routed:', n)
    return n


def preroute_gnd_taps(board):
    """Give every GND SMD pad its own via down to the plane, before the router competes for the room.

    Ground used to reach several pads only through the front pour, and the pour reaches the back
    plane only where a stitching via lands. Around U3.3 and C9.1 the one spot that worked was
    inside the pads themselves, so the shipped board tied U3's ground pin and C9 to the plane
    through holes drilled in their own solder joints. Take those spots away and there is no room
    left: the router fails the same two pads, and no after-the-fact fanout fits either, because by
    then U3A--, Q13-E, -15V and REF- have all crossed the corridor.

    So claim the room first. Each tap is a short track to a via that clears every pad by
    SAME_NET_PAD_CLEAR and sits outside every courtyard; the router then works around them, the
    same way it works around the decoupling stubs. Costs a via per GND pad and buys a ground
    connection that does not depend on where a pour happened to fill.
    """
    m = pcbnew.FromMM(VIA / 2 + SAME_NET_PAD_CLEAR)
    keep = pad_keepout(board)
    courts = [f.GetCourtyard(pcbnew.F_CrtYd).BBox() for f in board.GetFootprints()]
    gnd = sorted(((f.GetReference(), p.GetNumber(), p) for f in board.GetFootprints() for p in f.Pads()
                  if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNetname() == 'GND'),
                 key=lambda t: (t[0], t[1]))
    n = 0
    for ref, num, pad in gnd:
        at = pad.GetPosition()
        for r_mm in (0.85, 1.0, 1.2, 1.45, 1.7, 2.0):
            hit = None
            for k in range(24):
                a = math.radians(k * 15)
                q = pcbnew.VECTOR2I(int(at.x + pcbnew.FromMM(r_mm) * math.cos(a)),
                                    int(at.y + pcbnew.FromMM(r_mm) * math.sin(a)))
                x, y = pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY
                if not (0.8 < x < W - 0.8 and 0.8 < y < H - 0.8): continue
                if any(bx.Contains(q) for bx in keep): continue
                if any(c.Contains(q) for c in courts): continue
                hit = q; break
            if hit is None: continue
            t = pcbnew.PCB_TRACK(board); t.SetLayer(pcbnew.F_Cu); t.SetNet(pad.GetNet())
            t.SetStart(at); t.SetEnd(hit); t.SetWidth(pcbnew.FromMM(0.3)); board.Add(t)
            v = pcbnew.PCB_VIA(board); v.SetPosition(hit); v.SetNet(pad.GetNet())
            v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v)
            keep.append(pcbnew.BOX2I(pcbnew.VECTOR2I(hit.x - m, hit.y - m),
                                     pcbnew.VECTOR2I(2 * m, 2 * m)))
            n += 1
            break
        else:
            print(f'{ref}.{num}: no room for a ground tap')
    print('GND plane taps pre-routed:', n)
    return n


def print_congestion(board):
    starved, worst, ref, free = via_room(board)
    verdict = '  <- expect unrouted links' if starved > 0.05 else ''
    print(f'via room: {starved:.1%} of signal pads have no via site within {VIA_ROOM_REACH} mm '
          f'(worst {worst:.2f} mm, at {ref}); {free:.0%} of the board free for vias{verdict}')


def main():
    global PCB                             # --attempt re-points it at that attempt's copy
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-route', action='store_true')
    ap.add_argument('--congestion', nargs='?', const=PCB, metavar='BOARD',
                    help='only print the via-room check of a board (default: the project one)')
    ap.add_argument('--attempt', metavar='BOARD', help=argparse.SUPPRESS)   # child of route_parallel
    ap.add_argument('--threads', type=int, default=1, help=argparse.SUPPRESS)
    ap.add_argument('--floor', type=int, default=0, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.congestion:
        print_congestion(pcbnew.LoadBoard(args.congestion)); return
    if args.attempt:
        PCB = args.attempt                 # every routing helper works on the module-level PCB
        res = route_attempt(args.threads, args.floor)
        print('RESULT ' + json.dumps(None if res is None else
                                     dict(score=res[0], log=res[1], core=res[2])))
        return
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
    for n in sorted(POWER): ns.SetNetclassPatternAssignment(n, 'Power')  # sorted: keeps .kicad_pro diff-stable

    netobj = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); netobj[name] = ni
    pad_net = {(r, p): name for name, nodes in nets.items() for r, p in nodes}

    # outline
    for (x0, y0), (x1, y1) in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
        s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(x0, y0)); s.SetEnd(mm(x1, y1)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(pcbnew.FromMM(0.1))
        board.Add(s)
    # board identity on the back, which carries no parts: five reproductions and one original on
    # the bench need telling apart, and "which board had which fix" needs a revision to answer to
    t = pcbnew.PCB_TEXT(board); t.SetText(BOARD_ID); t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.0), pcbnew.FromMM(1.0)))
    t.SetTextThickness(pcbnew.FromMM(0.15)); t.SetPosition(mm(W / 2, H / 2))
    board.Add(t)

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
        elif not holes:
            # a part the original board never had (R51, the TL431's upper divider leg): drop it in
            # the middle, let place_free find it a legal spot and the relaxation carry it home
            fp.SetPosition(mm(W / 2, H / 2)); auto.append(fp)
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
    centre_core(board)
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
    if SNAP and not RELAX:
        for _ in range(6):                    # snapping x re-forms the y groups, and vice versa
            if not snap_axes(board): break
        legalize(board, fixed={'J1'} | set(ANCHOR) | set(CLUSTER) | set(DECOUPLE))
    if RELAX:
        # relax off the original positions: they are a reproduction of a through-hole layout, not
        # a routable SMD one. Groups stay rigid, so the core block and the decoupling survive.
        if relax_placement(board, {r: c['sheet'] for r, c in comps.items()}) > 1e-6:
            legalize(board, fixed={'J1'} | set(ANCHOR) | set(CLUSTER) | set(DECOUPLE))
            place_decoupling(board)

    board.Save(PCB)
    stabilise_uuids(PCB)
    board = pcbnew.LoadBoard(PCB)
    print('placed', len([f for f in board.GetFootprints()]), 'footprints on', PCB)
    if preroute_decoupling(board) + preroute_gnd_taps(board): board.Save(PCB)

    print_congestion(board)
    if args.no_route: return
    placed = open(PCB).read()         # placed, unrouted board
    # Some DRC errors can belong to the fixed geometry, not to the routing. J1's pads once sat
    # 0.2 mm from the edge against the 0.5 mm rule and made 12 of them, so a perfect route still
    # read as 12, `n == (0, 0)` never fired, and every run ground through all six attempts. They
    # now keep 0.3 mm under a J1-only rule in studer-vca.kicad_dru and the floor is 0; measuring
    # it on the unrouted board stays, so any future fixed-geometry error is scored fairly.
    floor = drc_score()[1]
    print(f'unrouted board: {floor} DRC errors from the fixed geometry (the score to beat is 0)')
    if ROUTER == 'krt':
        import time
        t0 = time.time()
        n, log = route_krt(floor)
        print(f'KiCadRoutingTools ({time.time() - t0:.0f}s): {n[0]} unconnected, {n[1]} DRC errors')
        best = (n, open(PCB).read(), log)
    else:
        best = route_parallel(placed, floor)
    if best is None: raise SystemExit('every routing attempt timed out; raise FR_TIMEOUT or lower FR_PASSES')
    open(PCB, 'w').write(best[1])
    open(os.path.join(HERE, 'overlay', 'pcb_route.log'), 'w').write('\n'.join(best[2]) + '\n')
    txt = best[1]
    print('routed:', txt.count('\n\t(segment'), 'segments,', txt.count('\n\t(via'), 'vias;',
          best[0][0], 'unconnected,', best[0][1], 'DRC errors')
    bad = vias_in_pads(pcbnew.LoadBoard(PCB))
    print('vias in SMD pads:', len(bad))
    for ref, where, gap in bad[:10]:
        print(f'  {ref} at {where[0]:.3f},{where[1]:.3f} ({gap})')
    if bad:
        raise SystemExit('via-in-pad: %d via(s) sit in or across an SMD pad. KiCad DRC passes '
                         'these - they are same-net copper - so this is the only thing that '
                         'catches them. See SAME_NET_PAD_CLEAR.' % len(bad))


# ---------------------------------------------------------------- routing attempts
# Attempts are independent - each starts from the same placed board and freerouting's result
# varies run to run - so they run side by side as separate processes, each on its own copy of the
# board, and the first clean one wins. Run one after another they took 6 x (up to) 40 min; the
# machine has the memory for several at once (each JVM is capped at 1.5 GB). Every attempt uses a
# single router thread: freerouting 2.x's -mt 2 routes measurably worse, not faster.
PARALLEL = int(os.environ.get('PARALLEL', 3))
ATTEMPTS = int(os.environ.get('ATTEMPTS', 6))


def route_attempt(threads, floor):
    """One routing attempt on the board at PCB, in place. -> ((unconnected, errors above floor),
    router log lines, core segments), or None if the router timed out before laying anything."""
    try:
        prerouted = route_priority(core=True)      # stage 1: core + audio nodes
    except subprocess.TimeoutExpired:
        print('priority pass timed out'); return None
    board = pcbnew.LoadBoard(PCB)
    for z in list(board.Zones()): board.Remove(z)
    timed_out, r = False, None
    with tempfile.TemporaryDirectory() as td:     # stage 2: everything else (+ continuation pass)
        dsn, ses = os.path.join(td, 'b.dsn'), os.path.join(td, 'b.ses')
        for _ in range(2):
            pcbnew.ExportSpecctraDSN(board, dsn)
            try:
                r = subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', FR_PASSES,
                                    '-mt', str(threads), '--gui.enabled=false'], check=True,
                                   capture_output=True, text=True, timeout=FR_TIMEOUT, env=FR_ENV)
            except subprocess.TimeoutExpired:
                print(f'routing pass hit FR_TIMEOUT={FR_TIMEOUT}s')
                timed_out = True; break
            pcbnew.ImportSpecctraSES(board, ses)
    if timed_out and not board.Tracks().size(): return None
    add_pours(board)
    board.Save(PCB)
    n = drc_score()
    if n[0] and n[1] <= floor:                     # close stragglers with simple tracks
        n = finish_last_mile(floor)
    n = (n[0], max(0, n[1] - floor))               # score only the errors routing can fix
    log = [l for l in ((r.stdout + r.stderr) if r else '').splitlines()
           if 'could not be routed' in l or l.startswith('  Net ') or 'Auto-routing stage completed' in l]
    return n, log, prerouted


def route_krt(floor):
    """Route the board at PCB with KiCadRoutingTools, in place, then pour, stitch and score it
    exactly like a freerouting attempt. -> ((unconnected, errors above floor), log lines)."""
    board = pcbnew.LoadBoard(PCB)
    # Net names come from pcbnew, not from the file text: they are stored escaped, and one of them
    # carries quotes (/C-section "log core"/CORE_BIAS). A regex over the file dropped exactly that
    # net from --nets, the router was never asked to route it, and still reported 48 of 48.
    #
    # GND is routed too, as a power net, and poured over afterwards - the same as the freerouting
    # path. Leaving it to the pour alone looked tidier and was wrong: with no GND tracks, the edge
    # pin J1.12 in the board corner got one thermal spoke per layer (DRC wants two) and the two
    # pours were left joined only where stitching happened to land.
    nets = sorted(str(n) for n in board.GetNetsByName().keys() if str(n))
    power = sorted(POWER)
    py = os.path.join(KRT, '.venv', 'bin', 'python')
    pro = os.path.splitext(PCB)[0] + '.kicad_pro'
    keep = open(pro).read() if os.path.exists(pro) else None
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'routed.kicad_pcb')
        # --fab-tier standard / --escalation off hold it to our rules exactly. Without them it
        # shrinks vias to the costlier advanced tier where they will not fit, and rewrites the
        # project's DRC minimums so the result still checks clean.
        r = subprocess.run([py if os.path.exists(py) else sys.executable,
                            os.path.join(KRT, 'py_router', 'route.py'), PCB, out, '--nets', *nets,
                            '--layers', 'F.Cu', 'B.Cu', '--track-width', str(TRACK),
                            '--clearance', str(CLEAR), '--via-size', str(VIA), '--via-drill', str(DRILL),
                            '--power-nets', *power, '--power-nets-widths', *['0.3'] * len(power),
                            '--grid-step', KRT_GRID, '--fab-tier', 'standard', '--escalation', 'off',
                            '--same-net-pad-clearance', str(SAME_NET_PAD_CLEAR),
                            *(['--keep-input-copper'] if KEEP_STUBS else []),
                            '--max-ripup', MAX_RIPUP,
                            *(['--ordering', ORDERING] if ORDERING else [])],
                           capture_output=True, text=True, cwd=KRT)
        if r.returncode or not os.path.exists(out):
            print((r.stdout + r.stderr)[-2000:]); raise SystemExit('KiCadRoutingTools failed')
        shutil.copy(out, PCB)
    if keep is not None: open(pro, 'w').write(keep)      # judged by our rules, never its rewrite
    summary = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith('JSON_SUMMARY_MIN')]
    board = pcbnew.LoadBoard(PCB)
    for z in list(board.Zones()): board.Remove(z)
    add_pours(board)
    board.Save(PCB)
    n = drc_score()
    if n[0] and fanout_orphan_islands(floor): n = drc_score()
    if n[0] and n[1] <= floor:
        n = finish_last_mile(floor)
    k = remove_dangling()
    if k: print(f'removed {k} dangling via(s)/stub(s)'); n = drc_score()
    return (n[0], max(0, n[1] - floor)), summary


def route_parallel(placed, floor):
    """Run ATTEMPTS routing attempts, PARALLEL at a time, each a child process on its own copy of
    the placed board. Stops everything on the first clean result. -> (score, board text, log)."""
    import time
    best, started, running = None, 0, {}
    pro = os.path.splitext(PCB)[0] + '.kicad_pro'
    with tempfile.TemporaryDirectory() as td:
        def launch(i):
            path = os.path.join(td, f'attempt{i}.kicad_pcb')
            open(path, 'w').write(placed)
            # the netclasses (Power: 0.3 mm tracks, 0.8 mm vias) live in the project file, which
            # pcbnew and kicad-cli look for beside the board - without it an attempt routes and is
            # checked against the wrong rules
            if os.path.exists(pro): shutil.copy(pro, os.path.join(td, f'attempt{i}.kicad_pro'))
            log = open(path + '.log', 'w')
            # own process group, so stopping an attempt also stops the freerouting JVM under it
            p = subprocess.Popen([sys.executable, '-u', os.path.abspath(__file__), '--attempt', path,
                                  '--threads', '1', '--floor', str(floor)],
                                 stdout=log, stderr=subprocess.STDOUT, cwd=HERE, start_new_session=True)
            running[p] = (i, path, log)

        while (started < ATTEMPTS or running) and not (best and best[0] == (0, 0)):
            while started < ATTEMPTS and len(running) < PARALLEL:
                launch(started); started += 1
            time.sleep(3)
            for p in [q for q in running if q.poll() is not None]:
                i, path, log = running.pop(p); log.close()
                out = open(path + '.log').read()
                res = [l for l in out.splitlines() if l.startswith('RESULT ')]
                if not res:
                    print(f'attempt {i + 1}: no result (exit {p.returncode})'); continue
                d = json.loads(res[-1][7:])
                if d is None:
                    print(f'attempt {i + 1}: timed out'); continue
                n = tuple(d['score'])
                print(f'attempt {i + 1} (core {d["core"]} seg): {n[0]} unconnected, {n[1]} DRC errors')
                if best is None or (n[1], n[0]) < (best[0][1], best[0][0]):
                    best = (n, open(path).read(), d['log'])
        for p, (i, path, log) in running.items():      # a clean result arrived: stop the rest
            try: os.killpg(p.pid, 9)
            except ProcessLookupError: pass
            log.close()
        for p in list(running): p.wait()
    return best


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


def pad_keepout(board):
    """Boxes where a via may not be placed: every SMD pad, grown by the via radius and
    SAME_NET_PAD_CLEAR.

    The router is told the same rule directly, but nothing else in this file was. The pours treat
    an SMD pad as solid copper of their own net, so a GND stitching via looking for 'solid pour on
    both layers' lands squarely in the middle of a GND pad - the same hole in the same solder
    joint as a router escape via, arriving a different way. Bounding boxes, so a rotated
    roundrect is over- rather than under-estimated.
    """
    m = pcbnew.FromMM(VIA / 2 + SAME_NET_PAD_CLEAR)
    boxes = []
    for f in board.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD: continue
            b = p.GetBoundingBox(); b.Inflate(m); boxes.append(b)
    return boxes


def vias_in_pads(board):
    """Every via whose barrel lands in or across an SMD pad -> [(ref.pad, (x, y), how)].

    The verification gate for SAME_NET_PAD_CLEAR. A via on the pad's own net is legal copper, so
    KiCad's DRC reports nothing and a board can check out perfectly clean with 33 drilled holes
    inside solder pads - which is how this one did. Measures the real via barrel against the real
    pad shape, so it catches the edge overlaps a pad-centre test misses.
    """
    out = []
    for i in range(board.Tracks().size()):
        t = board.Tracks()[i]
        if t.GetClass() != 'PCB_VIA': continue
        c = t.GetPosition(); rad = t.GetWidth() / 2
        for f in board.GetFootprints():
            for p in f.Pads():
                if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD: continue
                d = p.GetEffectiveShape(p.GetPrincipalLayer()).Distance(c)   # 0 = centre in pad
                if d < rad:
                    out.append((f'{f.GetReference()}.{p.GetNumber()}',
                                (pcbnew.ToMM(c.x), pcbnew.ToMM(c.y)),
                                'centre in pad' if d == 0 else f'overlaps by {pcbnew.ToMM(rad - d):.3f} mm'))
    return out


def stitch(board, net, pitch=2.5, r=0.55):
    """GND vias where both pours have copper with room around: ties pour islands top to bottom."""
    zones = [z for z in board.Zones() if z.GetNetname() == 'GND']
    keep = pad_keepout(board)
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
            if solid(p) and not any(b.Contains(p) for b in keep) \
                    and all(solid(pcbnew.VECTOR2I(p.x + pcbnew.FromMM(dx), p.y + pcbnew.FromMM(dy)))
                            for dx, dy in ((0.35, 0), (-0.35, 0), (0, 0.35), (0, -0.35))):
                v = pcbnew.PCB_VIA(board); v.SetPosition(p); v.SetNet(net)
                v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v); n += 1
            x += pitch
        y += pitch
    print(f'stitching vias: {n}')


def stitch_islands(board, net, step=0.25, r=0.5):
    """One GND via inside every pour island (either layer) where the other layer's pour is solid."""
    zones = {z.GetLayer(): z for z in board.Zones() if z.GetNetname() == 'GND'}
    keep = pad_keepout(board)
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
                            and not any(b.Contains(p) for b in keep) \
                            and solid(pcbnew.F_Cu, p) and solid(pcbnew.B_Cu, p):
                        v = pcbnew.PCB_VIA(board); v.SetPosition(p); v.SetNet(net); vias.append(p)
                        v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); board.Add(v)
                        added += 1; done = True
                    x += pcbnew.FromMM(step)
                y += pcbnew.FromMM(step)
    print(f'island stitching vias: {added}')


def fanout_orphan_islands(floor, net_name='GND'):
    """Tie down a pad whose only ground is a pour island that nothing joins to the other layer.

    stitch_islands() puts a via in every island that overlaps the far-side pour, but it may no
    longer put one inside an SMD pad - and around U3.3 and C9.1 the island IS that pad's
    surroundings, 2 mm of copper with no legal spot in it. The board that drilled through the pads
    reported 0 unconnected and hid this: U3's ground pin and C9 reached the ground plane only
    through a hole in their own solder joints. Forbidding that makes the gap visible, so close it
    properly - a short track out of the pad to a via that clears it. Each candidate is kept only
    if DRC says connectivity improved and no new error appeared, so a blocked direction is simply
    skipped.

    Edits the file text through pcbnew reloads, like remove_dangling(), for the same reason.
    """
    added = 0
    for _ in range(8):
        d = drc_items()
        n0 = len(d.get('unconnected_items', []))
        if not n0: break
        board = pcbnew.LoadBoard(PCB)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        zf = {z.GetLayer(): z for z in board.Zones() if z.GetNetname() == net_name}
        if pcbnew.F_Cu not in zf or pcbnew.B_Cu not in zf: break
        fpoly = zf[pcbnew.F_Cu].GetFilledPolysList(pcbnew.F_Cu)
        bpoly = zf[pcbnew.B_Cu].GetFilledPolysList(pcbnew.B_Cu)
        vias = [board.Tracks()[i].GetPosition() for i in range(board.Tracks().size())
                if board.Tracks()[i].GetClass() == 'PCB_VIA']
        keep = pad_keepout(board)
        orphans = []
        for i in range(fpoly.OutlineCount()):
            o = fpoly.Outline(i)
            if any(o.PointInside(v) for v in vias): continue
            for f in board.GetFootprints():
                for q in f.Pads():
                    if q.GetNetname() == net_name and o.PointInside(q.GetPosition()):
                        orphans.append((f.GetReference(), q.GetNumber(), q.GetPosition()))
        if not orphans: break
        progress = False
        for ref, num, at in sorted(orphans, key=lambda t: (t[0], t[1])):
            base = open(PCB).read()
            for r_mm in (0.8, 1.0, 1.25, 1.5, 1.8):
                for k in range(16):
                    a = math.radians(k * 360 / 16)
                    p = pcbnew.VECTOR2I(int(at.x + pcbnew.FromMM(r_mm) * math.cos(a)),
                                        int(at.y + pcbnew.FromMM(r_mm) * math.sin(a)))
                    if any(bx.Contains(p) for bx in keep): continue
                    if not any(bpoly.Outline(j).PointInside(p) for j in range(bpoly.OutlineCount())):
                        continue
                    open(PCB, 'w').write(base)
                    bd = pcbnew.LoadBoard(PCB)
                    pad = next((q for f in bd.GetFootprints() if f.GetReference() == ref
                                for q in f.Pads() if q.GetNumber() == num), None)
                    if pad is None: continue
                    t = pcbnew.PCB_TRACK(bd); t.SetLayer(pcbnew.F_Cu); t.SetNet(pad.GetNet())
                    t.SetStart(pad.GetPosition()); t.SetEnd(p); t.SetWidth(pcbnew.FromMM(0.3))
                    bd.Add(t)
                    v = pcbnew.PCB_VIA(bd); v.SetPosition(p); v.SetNet(pad.GetNet())
                    v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL)); bd.Add(v)
                    bd.Save(PCB)
                    dd = drc_items()
                    if sum(x['severity'] == 'error' for x in dd['violations']) <= floor \
                            and len(dd.get('unconnected_items', [])) < n0:
                        print(f'fanout: {ref}.{num} tied down by a via {r_mm} mm off the pad')
                        added += 1; progress = True; break
                    open(PCB, 'w').write(base)
                if progress: break
            if progress: break
        if not progress: break
    return added


def drc_items():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'd.json')
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--save-board', '--format', 'json',
                        '-o', out, PCB], capture_output=True)
        return json.load(open(out))


VIA_SETBACK = 1.0     # mm: how far off a track end the last-mile vias go


def finish_last_mile(floor=0):
    """Close remaining unconnected pairs with simple straight / L tracks (top, or bottom via
    vias); keep a candidate only if it adds no DRC error beyond `floor`, the error count the fixed
    geometry carries on its own (0 since J1's pads were given a scoped edge rule; 12 before).
    Without that allowance a nonzero floor rejects every candidate and the fixer is dead code.
    Returns the new (unconnected, errors), errors counted raw."""
    d = drc_items()
    for item in d.get('unconnected_items', []):
        a, b = item['items'][0], item['items'][1]
        pa = (a['pos']['x'], a['pos']['y']); pb = (b['pos']['x'], b['pos']['y'])
        base = open(PCB).read()
        ok = False
        # Ends that all but touch on opposite layers only need one via to join them. Three
        # candidate points (the two ends and the midpoint) is not many when the reason the router
        # gave up is that a 0.6 mm via does not fit, so try a small ring around each end too -
        # a quarter-millimetre sideways is often all the clearance it needs.
        if ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** .5 < 1.2:
            mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
            ring = [(q[0] + dx, q[1] + dy) for q in (pa, pb, mid)
                    for dx, dy in ((0.25, 0), (-0.25, 0), (0, 0.25), (0, -0.25),
                                   (0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5))]
            for at in [pa, pb, mid] + ring:
                open(PCB, 'w').write(base)
                board = pcbnew.LoadBoard(PCB)
                # pa and pb are often pad centres, and this is the one branch that would drop a
                # via straight onto one. Same rule as the router and the stitching.
                where = pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1]))
                if any(bx.Contains(where) for bx in pad_keepout(board)): continue
                net = next(p.GetNet() for f in board.GetFootprints() for p in f.Pads()
                           if p.GetNetname() and p.GetNetname() in a['description'] + b['description'])
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
                v.SetNet(net); v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DRILL))
                board.Add(v); board.Save(PCB)
                dd = drc_items()
                if sum(v2['severity'] == 'error' for v2 in dd['violations']) <= floor and \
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
                if errs <= floor and len(dd.get('unconnected_items', [])) < len(d.get('unconnected_items', [])):
                    print(f"last mile: {a['description'][:40]} <-> {b['description'][:40]} on {layer}")
                    ok = True; break
            if ok: break
        if not ok:
            open(PCB, 'w').write(base); print('last mile: could not close', a['description'][:40])
        d = drc_items()
    return (len(d.get('unconnected_items', [])), sum(v['severity'] == 'error' for v in d['violations']))


def _top_blocks(text, kinds):
    """(start, end, kind, body) of every top-level (kind ...) block, strings respected."""
    out, pat = [], re.compile(r'\n\t\((' + '|'.join(kinds) + r')\b')
    for m in pat.finditer(text):
        j, depth = m.start() + 2, 0
        while True:
            c = text[j]
            if c == '"':
                j += 1
                while text[j] != '"': j += 2 if text[j] == '\\' else 1
            elif c == '(': depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0: break
            j += 1
        out.append((m.start(), j + 1, m.group(1), text[m.start():j + 1]))
    return out


def stabilise_uuids(path):
    """Make every UUID in the saved board a function of what it belongs to, and footprints appear
    in reference order.

    Footprints come out of FootprintLoad with fresh random UUIDs and KiCad writes them in UUID
    order, so two runs with bit-identical placement still produced files listing the parts in a
    different order. The router works through the file in order, and that alone turned a clean
    route into one with an unconnected link on a re-run. Deterministic UUIDs, deterministic file."""
    import uuid as _uuid
    ns = _uuid.UUID('6f1c5c0e-3b7a-4e55-9d0a-5b2f0c7e9a11')
    text = open(path).read()
    blocks = _top_blocks(text, ('footprint',))
    if not blocks: return
    def ref_of(body):
        m = re.search(r'\(property "Reference" "([^"]+)"', body)
        return m.group(1) if m else ''
    def renumber(body, tag):
        k = iter(range(10 ** 6))
        return re.sub(r'\(uuid "[^"]*"\)', lambda m: f'(uuid "{_uuid.uuid5(ns, f"{tag}/{next(k)}")}")', body)
    fps = sorted(((ref_of(b), renumber(b, 'fp/' + ref_of(b))) for _, _, _, b in blocks))
    head, tail = text[:blocks[0][0]], text[blocks[-1][1]:]
    between = ''.join(text[blocks[i][1]:blocks[i + 1][0]] for i in range(len(blocks) - 1))
    out = renumber(head, 'head') + ''.join(b for _, b in fps) + renumber(between + tail, 'tail')
    open(path, 'w').write(out)


def remove_dangling():
    """Delete the vias and track stubs DRC reports as dangling - copper that connects nothing.
    Harmless electrically, but it is clutter on a board meant to look hand-laid, and a router pass
    leaves a few. One item at a time, each kept out only if connectivity is no worse: DRC calls a
    via "dangling" when no *track* reaches it, and some of those are carrying a pour across layers.

    Edits the file text rather than going through pcbnew: its SWIG proxies decay to bare
    SwigPyObjects after a few LoadBoard calls in one process, which broke the first version."""
    removed = 0
    while True:
        d = drc_items()
        n0 = len(d.get('unconnected_items', []))
        # a via "connected on only one layer" has a track ending on it; look for the kind DRC
        # named, or the track is found first, removed, put back, and the via is never tried
        spots = [(i['pos']['x'], i['pos']['y'], 'via' if v['type'] == 'via_dangling' else 'segment')
                 for v in d['violations'] if v['type'] in ('via_dangling', 'track_dangling')
                 for i in v['items'][:1]]
        progress = False
        for x, y, want in spots:
            before = open(PCB).read()
            hit = None
            for s, e, kind, body in _top_blocks(before, (want,)):
                for m in re.finditer(r'\((?:at|start|end) ([-\d.]+) ([-\d.]+)', body):
                    if abs(float(m.group(1)) - x) < 0.01 and abs(float(m.group(2)) - y) < 0.01:
                        hit = (s, e); break
                if hit: break
            if hit is None: continue
            open(PCB, 'w').write(before[:hit[0]] + before[hit[1]:])
            if drc_score()[0] > n0:                    # refills the zones, then counts
                open(PCB, 'w').write(before)           # it was load-bearing: put it back
            else:
                removed += 1; progress = True; break    # the refill moved things: rescan
        if not progress: return removed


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
