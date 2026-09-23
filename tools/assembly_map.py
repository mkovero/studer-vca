#!/usr/bin/env python3
"""Hand-assembly map: production/assembly.html, one board drawing per BOM line with that line's
parts filled in and labelled, everything else in outline.

The module's silkscreen carries no reference designators (they are on F.Fab so the legend stays
clean on a full 0603 board), and its 0603 passives are unmarked. Placing 75 of them from a BOM
alone - 1 R / 10 R / 18 R / 20 R side by side in the core, 10 n next to 100 n - is where a hand
build goes wrong, so this is the sheet to work from: bag one line, place it, tick it off.

Lines run passives first and the tall or pin-sensitive parts last, which is the order they go on
the board. Pin 1 is marked on every multi-pin part.

  python3 tools/assembly_map.py [--project module|testbed]   # fab.py runs it for the module
"""
import argparse, csv, html, os, re
import pcbnew

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PX = 14                 # px per mm
M = 2.0                 # mm margin around the board


def natural(r):
    m = re.match(r'([A-Z]+)(\d+)', r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def bom_lines(out):
    lines = []
    for f, cols in (('bom_jlc.csv', ('Comment', 'Designator', 'Footprint', 'LCSC Part #')),
                    ('bom_manual.csv', ('Value', 'Designator', 'Footprint', None))):
        p = os.path.join(out, f)
        if not os.path.exists(p): continue
        for r in csv.DictReader(open(p)):
            refs = sorted((d.strip() for d in r['Designator'].split(',') if d.strip()), key=natural)
            lines.append(dict(what=r[cols[0]], refs=refs, fp=r[cols[2]],
                              lcsc=r[cols[3]] if cols[3] else 'hand-soldered'))
    rank = lambda l: ({'R': 0, 'C': 1, 'Q': 2, 'U': 3, 'J': 4}.get(natural(l['refs'][0])[0][:1], 5),
                      natural(l['refs'][0]))
    return sorted(lines, key=rank)


def rect(bb, ox, oy):
    return (pcbnew.ToMM(bb.GetLeft()) - ox, pcbnew.ToMM(bb.GetTop()) - oy,
            pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))


def board_svg(board, fps, ox, oy, w, h, on):
    s = [f'<svg viewBox="{-M} {-M} {w + 2 * M} {h + 2 * M}" width="{(w + 2 * M) * PX:.0f}" '
         f'height="{(h + 2 * M) * PX:.0f}" xmlns="http://www.w3.org/2000/svg">',
         f'<rect x="0" y="0" width="{w:.3f}" height="{h:.3f}" class="board"/>']
    for ref, f in fps.items():
        hot = ref in on
        cy = f.GetCourtyard(pcbnew.F_CrtYd)
        bb = cy.BBox() if cy.OutlineCount() else f.GetBoundingBox(False)
        x, y, bw, bh = rect(bb, ox, oy)
        s.append(f'<rect x="{x:.3f}" y="{y:.3f}" width="{bw:.3f}" height="{bh:.3f}" '
                 f'class="{"hot" if hot else "part"}"/>')
        for p in f.Pads():
            px, py, pw, ph = rect(p.GetBoundingBox(), ox, oy)
            first = p.GetNumber() == '1' and len(f.Pads()) > 2
            s.append(f'<rect x="{px:.3f}" y="{py:.3f}" width="{pw:.3f}" height="{ph:.3f}" '
                     f'class="{"pad1" if first and hot else "padhot" if hot else "pad"}"/>')
        if hot:
            fs = min(1.1, max(0.55, min(bw, bh) * 0.55))
            s.append(f'<text x="{x + bw / 2:.3f}" y="{y + bh / 2:.3f}" font-size="{fs:.2f}" '
                     f'class="lbl">{html.escape(ref)}</text>')
    s.append('</svg>')
    return '\n'.join(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', choices=('module', 'testbed'), default='module')
    a = ap.parse_args()
    d, name = (HERE, 'studer-vca') if a.project == 'module' else \
        (os.path.join(HERE, 'testbed'), 'studer-vca-testbed')
    out = os.path.join(d, 'production')
    board = pcbnew.LoadBoard(os.path.join(d, name + '.kicad_pcb'))
    bb = board.GetBoardEdgesBoundingBox()
    ox, oy = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
    w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    lines = bom_lines(out)
    placed = sum(len(l['refs']) for l in lines)
    missing = sorted(set(fps) - {r for l in lines for r in l['refs']}, key=natural)
    body = []
    for i, l in enumerate(lines, 1):
        body.append(f'<section><h2><span class="n">{i}</span> {html.escape(l["what"])}</h2>'
                    f'<p><b>{len(l["refs"])}×</b> {html.escape(" ".join(l["refs"]))} · '
                    f'{html.escape(l["fp"])} · {html.escape(l["lcsc"])} '
                    f'<label><input type="checkbox"> placed</label></p>'
                    + board_svg(board, fps, ox, oy, w, h, set(l['refs'])) + '</section>')
    page = f'''<!doctype html><html><head><meta charset="utf-8"><title>{name} assembly map</title>
<style>
:root {{ --bg:#fff; --fg:#111; --board:#e9efe6; --part:#b9c2b5; --hot:#e0561b; --pad:#c9a64a; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#15171a; --fg:#e8e8e8; --board:#22302a;
  --part:#56655c; --hot:#ff7a3d; --pad:#8c7a45; }} }}
body {{ background:var(--bg); color:var(--fg); font:14px/1.4 system-ui,sans-serif; margin:16px; }}
h1 {{ font-size:18px; }} h2 {{ font-size:15px; margin:18px 0 4px; }}
.n {{ display:inline-block; min-width:1.8em; color:var(--hot); }}
section {{ break-inside:avoid; page-break-inside:avoid; }}
svg {{ max-width:100%; height:auto; display:block; }}
.board {{ fill:var(--board); stroke:var(--fg); stroke-width:.1; }}
.part {{ fill:none; stroke:var(--part); stroke-width:.06; }}
.hot {{ fill:var(--hot); fill-opacity:.25; stroke:var(--hot); stroke-width:.12; }}
.pad {{ fill:var(--part); fill-opacity:.5; }} .padhot {{ fill:var(--pad); }}
.pad1 {{ fill:var(--hot); }}
.lbl {{ fill:var(--fg); text-anchor:middle; dominant-baseline:central; font-weight:600;
        font-family:system-ui,sans-serif; }}
label {{ margin-left:1em; }}
</style></head><body>
<h1>{name}: hand-assembly map</h1>
<p>Top side, as it lies on the bench, J1 along the bottom edge. {len(lines)} lines, {placed}
placements. Orange = the parts of this line; a solid orange pad is pin 1.
{"<b>Not on any BOM line: " + ", ".join(missing) + "</b>" if missing else ""}</p>
{"".join(body)}
</body></html>
'''
    open(os.path.join(out, 'assembly.html'), 'w').write(page)
    print('assembly map:', len(lines), 'lines,', placed, 'placements ->', os.path.join(out, 'assembly.html'))
    if missing: raise SystemExit('footprints on no BOM line: ' + ', '.join(missing))


if __name__ == '__main__':
    main()
