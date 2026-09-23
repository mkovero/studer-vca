#!/usr/bin/env python3
"""JLCPCB fabrication + assembly outputs from a board in this repo:

  <project>/production/gerbers/*          Gerbers + Excellon drill (2 layers)
  <project>/production/<name>-gerbers.zip
  <project>/production/cpl_jlc.csv        pick-and-place, machine-assembled boards only
  <project>/production/bom_jlc.csv        (from tools/jlc_bom.py)
  <project>/production/render.png         top-side 3D render of what was just exported
  <project>/production/assembly.html      hand-assembly map, one drawing per BOM line (module)

  python3 tools/fab.py                    # the module
  python3 tools/fab.py --project testbed  # the testbed motherboard

The module's CPL lists only what a machine can actually place. Two things keep it off: J1 (the
edge pin row) is hand-soldered by choice, and anything that reached bom_manual.csv is hand-soldered
by necessity - it has no LCSC number, so there is nothing to place. That set is read back from the
BOM rather than written here, because the hardcoded version drifted: it said J1 was the only one
while R37/R38/R51 sat unsourced in the CPL, i.e. listed for a machine with no part to feed it.
Sourcing those three moves them into the CPL again with no edit here.

JLC's rotation convention differs from KiCad's for some packages; check the part preview in JLC's
order page (SOT-23 / SOT-363 / SOIC most often need it).

The testbed is through-hole and built by hand, so it gets no CPL at all - a pick-and-place file
for a board nobody machine-assembles is a file that will go stale and mislead. It still gets
gerbers, drill, render, a manual BOM and kit.csv.
"""
import argparse, csv, os, shutil, subprocess, tempfile, zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# project -> where its board lives, which refs are hand-soldered, whether a CPL is meaningful,
# and how many boards the kit list is sized for.
PROJECTS = {
    'module': dict(dir=HERE, name='studer-vca', hand={'J1'}, cpl=True, boards=5, assembly=True),
    'testbed': dict(dir=os.path.join(HERE, 'testbed'), name='studer-vca-testbed',
                    hand=None, cpl=False, boards=2, assembly=False),
}


def run(*a): subprocess.run(['kicad-cli', *a], check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', choices=sorted(PROJECTS), default='module')
    ap.add_argument('--boards', type=int)
    args = ap.parse_args()
    P = PROJECTS[args.project]
    PCB = os.path.join(P['dir'], P['name'] + '.kicad_pcb')
    SCH = os.path.join(P['dir'], P['name'] + '.kicad_sch')
    OUT = os.path.join(P['dir'], 'production')
    HAND = P['hand']
    boards = args.boards or P['boards']
    g = os.path.join(OUT, 'gerbers')
    shutil.rmtree(g, ignore_errors=True); os.makedirs(g)
    run('pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts',
        '--subtract-soldermask', '--no-protel-ext', '--use-drill-file-origin', '-o', g, PCB)
    run('pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th', '--generate-map', '--drill-origin', 'plot',
        '--map-format', 'gerberx2', '-o', g + '/', PCB)
    z = os.path.join(OUT, P['name'] + '-gerbers.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(g)): zf.write(os.path.join(g, f), f)
    # BOM first: the CPL's hand-solder set is derived from it, so a part with no orderable number
    # cannot be listed for the machine to place.
    subprocess.run(['python3', os.path.join(HERE, 'tools', 'jlc_bom.py'), '--sch', SCH,
                    '--out', OUT, '--boards', str(boards)], check=True, capture_output=True)
    manual = os.path.join(OUT, 'bom_manual.csv')
    if os.path.exists(manual):
        HAND = set(HAND or ()) | {d.strip() for r in csv.DictReader(open(manual))
                                  for d in r['Designator'].split(',') if d.strip()}
    # the module's references are on F.Fab, not silk, so a hand build needs this map to place from;
    # the testbed carries its references on the silkscreen and does not
    if P['assembly']:
        subprocess.run(['python3', os.path.join(HERE, 'tools', 'assembly_map.py'),
                        '--project', args.project], check=True, capture_output=True)
    rows = []
    if P['cpl']:
        with tempfile.TemporaryDirectory() as td:
            pos = os.path.join(td, 'pos.csv')
            run('pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '--side', 'both',
                '--use-drill-file-origin', '-o', pos, PCB)
            rows = list(csv.DictReader(open(pos)))
        with open(os.path.join(OUT, 'cpl_jlc.csv'), 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
            for r in rows:
                if r['Ref'] in HAND: continue
                w.writerow([r['Ref'], f"{float(r['PosX']):.3f}mm", f"{float(r['PosY']):.3f}mm",
                            'Top' if r['Side'] == 'top' else 'Bottom', f"{float(r['Rot']):.0f}"])
    # render.png alongside the outputs: it was committed once and then sat three layouts out of
    # date, which is worse than not having one
    run('pcb', 'render', '--side', 'top', '--width', '1600', '--height', '900', '--quality', 'high',
        '-o', os.path.join(OUT, 'render.png'), PCB)
    print('gerbers:', len(os.listdir(g)), 'files ->', z)
    if P['cpl']:
        print('cpl:', sum(1 for r in rows if r['Ref'] not in HAND), 'placements; hand-solder:',
              ', '.join(sorted(HAND)))
    else:
        print('no cpl: built by hand')


if __name__ == '__main__':
    main()
