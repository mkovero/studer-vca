#!/usr/bin/env python3
"""Export a JLCPCB assembly BOM (Comment, Designator, Footprint, LCSC Part #)
to production/bom_jlc.csv; parts without an LCSC number go to
production/bom_manual.csv (hand-solder / consign)."""
import csv, os, subprocess, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with tempfile.TemporaryDirectory() as td:
    raw = os.path.join(td, 'bom.csv')
    subprocess.run(['kicad-cli', 'sch', 'export', 'bom', '-o', raw,
                    '--fields', 'Reference,Value,Footprint,LCSC,MPN,Note',
                    '--group-by', 'LCSC,Value,Footprint', '--ref-range-delimiter', '',
                    os.path.join(HERE, 'studer-vca.kicad_sch')], check=True, capture_output=True)
    rows = list(csv.DictReader(open(raw)))
os.makedirs(os.path.join(HERE, 'production'), exist_ok=True)
with open(os.path.join(HERE, 'production', 'bom_jlc.csv'), 'w', newline='') as f, \
     open(os.path.join(HERE, 'production', 'bom_manual.csv'), 'w', newline='') as g:
    a = csv.writer(f); a.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    b = csv.writer(g); b.writerow(['Designator', 'Value', 'MPN', 'Footprint', 'Note'])
    for r in rows:
        fp = r['Footprint'].split(':')[-1]
        if r['LCSC']: a.writerow([f"{r['Value']} {r['MPN']}".strip(), r['Reference'], fp, r['LCSC']])
        else: b.writerow([r['Reference'], r['Value'], r['MPN'], fp, r['Note']])
print(open(os.path.join(HERE, 'production', 'bom_manual.csv')).read())
