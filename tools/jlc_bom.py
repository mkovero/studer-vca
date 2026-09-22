#!/usr/bin/env python3
"""Export a JLCPCB assembly BOM (Comment, Designator, Footprint, LCSC Part #)
to <out>/bom_jlc.csv; parts without an LCSC number go to <out>/bom_manual.csv
(hand-solder / consign).

Defaults are the module; --sch and --out point it at another board, which is how the testbed
fixture gets its BOM and kit list. A hand-built board simply has no LCSC numbers, so everything
lands in bom_manual.csv and kit.csv, which is exactly what is wanted there."""
import argparse, csv, os, subprocess, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument('--sch', default=os.path.join(HERE, 'studer-vca.kicad_sch'))
ap.add_argument('--out', default=os.path.join(HERE, 'production'))
ap.add_argument('--boards', type=int, default=int(os.environ.get('BOARDS', 5)))
args = ap.parse_args()
with tempfile.TemporaryDirectory() as td:
    raw = os.path.join(td, 'bom.csv')
    subprocess.run(['kicad-cli', 'sch', 'export', 'bom', '-o', raw,
                    '--fields', 'Reference,Value,Footprint,LCSC,MPN,Note',
                    '--group-by', 'LCSC,Value,Footprint', '--ref-range-delimiter', '',
                    args.sch], check=True, capture_output=True)
    rows = list(csv.DictReader(open(raw)))
os.makedirs(args.out, exist_ok=True)
with open(os.path.join(args.out, 'bom_jlc.csv'), 'w', newline='') as f, \
     open(os.path.join(args.out, 'bom_manual.csv'), 'w', newline='') as g:
    a = csv.writer(f); a.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    b = csv.writer(g); b.writerow(['Designator', 'Value', 'MPN', 'Footprint', 'Note'])
    for r in rows:
        fp = r['Footprint'].split(':')[-1]
        if r['LCSC']: a.writerow([f"{r['Value']} {r['MPN']}".strip(), r['Reference'], fp, r['LCSC']])
        else: b.writerow([r['Reference'], r['Value'], r['MPN'], fp, r['Note']])

# A board with no LCSC numbers on it is a hand build, and an empty assembly BOM beside a full
# manual one is only there to be uploaded by mistake.
if not any(r['LCSC'] for r in rows):
    os.remove(os.path.join(args.out, 'bom_jlc.csv'))

# kit.csv: the shopping list for building by hand. 35 unique parts for 70 placements, most of them
# one- or two-offs, is the worst shape for JLC's per-unique-extended-part fee, which is flat no
# matter how many boards - so a small run is assembled here with a stencil and the parts are bought
# outright. Quantities include spares, because 0603 parts leave for the floor and never come back.
BOARDS = args.boards
SPARE_MIN, SPARE_FRAC = 5, 0.25        # whichever is larger, rounded up to a sane order quantity
STEPS = (10, 20, 25, 50, 100)


def order_qty(n):
    want = n + max(SPARE_MIN, round(n * SPARE_FRAC))
    return next((s for s in STEPS if s >= want), want)


with open(os.path.join(args.out, 'kit.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['LCSC', 'Value', 'MPN', 'Footprint', 'Per board', f'For {BOARDS}', 'Order', 'Designators'])
    for r in sorted(rows, key=lambda r: (r['Footprint'], r['Value'])):
        refs = [x for x in r['Reference'].split(',') if x]
        per = len(refs)
        w.writerow([r['LCSC'] or 'SOURCE ME', r['Value'], r['MPN'], r['Footprint'].split(':')[-1],
                    per, per * BOARDS, order_qty(per * BOARDS), ' '.join(refs)])
print(f"kit.csv: {len(rows)} part types for {BOARDS} boards")
print(open(os.path.join(args.out, 'bom_manual.csv')).read())
