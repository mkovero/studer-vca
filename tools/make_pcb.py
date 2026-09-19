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
TRACK, CLEAR, VIA, DRILL = 0.25, 0.15, 0.6, 0.3   # JLC standard: 0.1 mm min
POWER = {'GND', '+15V', '-15V'}
# hand adjustments to the original-position placement (mm)
NUDGE = {}
PLACE = {}
AUTO = {'U4'}   # TO-92 (hand-soldered): nearest free spot to its original position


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
    ds.m_TrackMinWidth = pcbnew.FromMM(0.15)   # router necks down to ~0.19 mm; JLC does 0.1 mm
    ds.SetAuxOrigin(mm(0, H))                  # board bottom-left = fab/placement origin
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(pcbnew.FromMM(TRACK)); nc.SetClearance(pcbnew.FromMM(CLEAR))
    nc.SetViaDiameter(pcbnew.FromMM(VIA)); nc.SetViaDrill(pcbnew.FromMM(DRILL))
    pw = pcbnew.NETCLASS('Power')
    pw.SetTrackWidth(pcbnew.FromMM(0.4)); pw.SetClearance(pcbnew.FromMM(CLEAR))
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

    board.Save(PCB)
    print('placed', len([f for f in board.GetFootprints()]), 'footprints on', PCB)

    if args.no_route: return
    with tempfile.TemporaryDirectory() as td:
        dsn, ses = os.path.join(td, 'b.dsn'), os.path.join(td, 'b.ses')
        pcbnew.ExportSpecctraDSN(board, dsn)
        r = subprocess.run([FREEROUTING, '-de', dsn, '-do', ses, '-mp', '100', '--gui.enabled=false'],
                           check=True, capture_output=True, text=True, timeout=3600)
        log = [l for l in (r.stdout + r.stderr).splitlines()
               if 'could not be routed' in l or l.startswith('  Net ') or 'Auto-routing stage completed' in l]
        open(os.path.join(HERE, 'overlay', 'pcb_route.log'), 'w').write('\n'.join(log) + '\n')
        print('\n'.join(log))
        pcbnew.ImportSpecctraSES(board, ses)
    # GND pours (both layers) added after routing so the router treats GND as ordinary traces
    for layer in (pcbnew.B_Cu, pcbnew.F_Cu):
        z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(netobj['GND'])
        ol = z.Outline(); ol.NewOutline()
        for x, y in [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)]: ol.Append(mm(x, y))
        z.SetLocalClearance(pcbnew.FromMM(0.3)); z.SetMinThickness(pcbnew.FromMM(0.25))
        board.Add(z)
    filler = pcbnew.ZONE_FILLER(board); filler.Fill(board.Zones())
    board.Save(PCB)
    txt = open(PCB).read()
    print('routed:', txt.count('\n\t(segment'), 'segments,', txt.count('\n\t(via'), 'vias')


if __name__ == '__main__':
    main()
