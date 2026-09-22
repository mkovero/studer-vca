#!/usr/bin/env python3
"""JLCPCB fabrication + assembly outputs from studer-vca.kicad_pcb:

  production/gerbers/*          Gerbers + Excellon drill (2 layers)
  production/studer-vca-gerbers.zip
  production/cpl_jlc.csv        pick-and-place (Designator, Mid X, Mid Y, Layer, Rotation)
  production/bom_jlc.csv        (from tools/jlc_bom.py)
  production/render.png         top-side 3D render of what was just exported

J1 (the edge pin row) is left out of the CPL: hand-solder. It is the only one left - U4 was a
TO-92 78L62 until the TL431 swap, so every part on the board except the connector is now placed
by machine.
JLC's rotation convention differs from KiCad's for some packages; check the
part preview in JLC's order page (SOT-23 / SOT-363 / SOIC most often need it).
"""
import csv, os, shutil, subprocess, tempfile, zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(HERE, 'studer-vca.kicad_pcb')
OUT = os.path.join(HERE, 'production')
HAND = {'J1'}


def run(*a): subprocess.run(['kicad-cli', *a], check=True, capture_output=True)


def main():
    g = os.path.join(OUT, 'gerbers')
    shutil.rmtree(g, ignore_errors=True); os.makedirs(g)
    run('pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts',
        '--subtract-soldermask', '--no-protel-ext', '--use-drill-file-origin', '-o', g, PCB)
    run('pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th', '--generate-map', '--drill-origin', 'plot',
        '--map-format', 'gerberx2', '-o', g + '/', PCB)
    z = os.path.join(OUT, 'studer-vca-gerbers.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(g)): zf.write(os.path.join(g, f), f)
    with tempfile.TemporaryDirectory() as td:
        pos = os.path.join(td, 'pos.csv')
        run('pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '--side', 'both', '--use-drill-file-origin',
            '-o', pos, PCB)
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
    subprocess.run(['python3', os.path.join(HERE, 'tools', 'jlc_bom.py')], check=True, capture_output=True)
    print('gerbers:', len(os.listdir(g)), 'files ->', z)
    print('cpl:', sum(1 for r in rows if r['Ref'] not in HAND), 'placements; hand-solder:', ', '.join(sorted(HAND)))


if __name__ == '__main__':
    main()
