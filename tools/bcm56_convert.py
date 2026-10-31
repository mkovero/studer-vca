#!/usr/bin/env python3
"""One-shot: move the core and its bias replica to BCM56DS / BCM53DS (2026-09-24).

The core pairs were BCM847BS / BCM857BS (SOT-363, pinout E1 B1 C2 E2 B2 C1) and the bias replica
Q1/Q2/Q3 single SOT-23 BC847B/BC857B. The small BC847/857 die bends the log law at signal current
(H3 -58 dBc under gain reduction against ~-82 for the original); the 1 A BCM56DS/BCM53DS die does
not. The replica has to follow the core's die family (docs/design.md, *Core bias is a replica*), so Q1 and
Q3 share one BCM56DS (Q3 becomes Q1 unit B) and Q2 takes a BCM53DS to itself, unit B unused.

What it does, once, on the current sheets:
  studer-vca.kicad_sym   project symbols BCM56DS / BCM53DS: KiCad's Q_Dual_*_E1B1C2E2B2C1 drawing
                         renumbered to the SOT-457 pinout 1 B1, 2 B2, 3 C2, 4 E2, 5 E1, 6 C1
  sym-lib-table          registers that library for the KiCad GUI
  c-section.kicad_sch    Q4..Q7 blocks: lib_id and pin numbers (1->5, 2->1, 5->2)
  b-section.kicad_sch    Q1 -> BCM56DS unit A, Q3 -> Q1 unit B, Q2 -> BCM53DS unit A, plus a
                         Q2 unit B block (placed and no-connected by sch_redraw.py)
  tools/ref_alias.csv    the same renumbering, so pcb_nets.py still compares against the traced board

Fields (value, footprint, part numbers) are set by sch_redraw.py's RESOURCE table on every run,
and the wiring by its layout tables, so run sch_redraw.py afterwards. Refuses to run twice.
"""
import csv, os, re, sys, uuid
sys.path.insert(0, os.path.dirname(__file__))
from assign_parts import span_end

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KICAD = '/usr/share/kicad/symbols/Transistor_BJT.kicad_sym'
NS = uuid.UUID('6f1c5a0e-2b77-4b43-9d8e-bcf56d5a0001')
SOT457 = {'1': 'B1', '2': 'B2', '3': 'C2', '4': 'E2', '5': 'E1', '6': 'C1'}
DUAL_RENUMBER = {'1': '5', '2': '1', '3': '3', '4': '4', '5': '2', '6': '6'}   # SOT-363 -> SOT-457
SYMBOLS = {  # name: (KiCad base symbol, description, datasheet)
    'BCM56DS': ('Q_Dual_NPN_NPN_E1B1C2E2B2C1', 'Matched double NPN transistor, 80 V, 1 A, SOT-457 (TSOP6)',
                'https://assets.nexperia.com/documents/data-sheet/BCM56DS.pdf'),
    'BCM53DS': ('Q_Dual_PNP_PNP_E1B1C2E2B2C1', 'Matched double PNP transistor, 80 V, 1 A, SOT-457 (TSOP6)',
                'https://assets.nexperia.com/documents/data-sheet/BCM53DS.pdf'),
}
# (sheet, old ref, old unit) -> (lib symbol, new ref, new unit, {old pin: new pin}, note)
SINGLE = {'1': '1', '2': '5', '3': '6'}          # BC817/BC807 B E C -> unit A B1 E1 C1
SINGLE_B = {'1': '2', '2': '4', '3': '3'}        # -> unit B B2 E2 C2
CONVERT = {
    ('c', 'Q4', 1): ('BCM56DS', 'Q4', 1, DUAL_RENUMBER, None),
    ('c', 'Q4', 2): ('BCM56DS', 'Q4', 2, DUAL_RENUMBER, None),
    ('c', 'Q6', 1): ('BCM56DS', 'Q6', 1, DUAL_RENUMBER, None),
    ('c', 'Q6', 2): ('BCM56DS', 'Q6', 2, DUAL_RENUMBER, None),
    ('c', 'Q5', 1): ('BCM53DS', 'Q5', 1, DUAL_RENUMBER, None),
    ('c', 'Q5', 2): ('BCM53DS', 'Q5', 2, DUAL_RENUMBER, None),
    ('c', 'Q7', 1): ('BCM53DS', 'Q7', 1, DUAL_RENUMBER, None),
    ('c', 'Q7', 2): ('BCM53DS', 'Q7', 2, DUAL_RENUMBER, None),
    ('b', 'Q1', 1): ('BCM56DS', 'Q1', 1, SINGLE, 'bias replica, unit A (was Q1 on the original board)'),
    ('b', 'Q3', 1): ('BCM56DS', 'Q1', 2, SINGLE_B, 'bias replica, unit B (was Q3 on the original board)'),
    ('b', 'Q2', 1): ('BCM53DS', 'Q2', 1, SINGLE, 'bias replica, unit A (was Q2 on the original board); unit B unused'),
}


def project_symbol(name):
    base, desc, ds = SYMBOLS[name]
    t = open(KICAD).read()
    i = t.find(f'\n\t(symbol "{base}"\n') + 1
    j = t.find('\n\t(symbol "', i + 5)
    blk = t[i:j]
    blk = blk.replace(f'(symbol "{base}"', f'(symbol "{name}"')           # top symbol
    blk = blk.replace(f'(symbol "{base}_', f'(symbol "{name}_')           # unit sub-symbols
    def renum(m):
        body = m.group(0)
        old = re.search(r'\(number "(\d)"', body).group(1)
        new = DUAL_RENUMBER[old]
        body = re.sub(r'\(number "\d"', f'(number "{new}"', body, count=1)
        return re.sub(r'\(name "[^"]*"', f'(name "{SOT457[new]}"', body, count=1)
    blk = re.sub(r'\(pin \w+ \w+.*?\(number "\d".*?\n\t\t\t\)', renum, blk, flags=re.S)
    props = {'Value': name, 'Footprint': 'Package_TO_SOT_SMD:SOT-23-6', 'Datasheet': ds, 'Description': desc,
             'ki_keywords': 'matched pair transistor dual', 'ki_fp_filters': 'SOT?23*6* SOT?457*'}
    for k, v in props.items():
        if f'(property "{k}"' in blk:
            blk = re.sub(rf'(\(property "{k}" )"(?:[^"\\]|\\.)*"', lambda m: m.group(1) + f'"{v}"', blk, count=1)
    return blk.rstrip() + '\n'


def main():
    lib = os.path.join(HERE, 'studer-vca.kicad_sym')
    if os.path.exists(lib) and 'BCM56DS' in open(lib).read():
        raise SystemExit('already converted (studer-vca.kicad_sym has BCM56DS)')
    open(lib, 'w').write('(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "bcm56_convert")\n'
                         + ''.join(project_symbol(n) for n in SYMBOLS) + ')\n')
    open(os.path.join(HERE, 'sym-lib-table'), 'w').write(
        '(sym_lib_table\n\t(version 7)\n\t(lib (name "studer-vca")(type "KiCad")'
        '(uri "${KIPRJMOD}/studer-vca.kicad_sym")(options "")(descr "project symbols"))\n)\n')

    sys.path.insert(0, os.path.dirname(__file__))
    import sch_redraw
    embed = {n: sch_redraw.kicad_lib_symbol(f'studer-vca:{n}')[0] for n in SYMBOLS}

    for sheet in ('b', 'c'):
        path = os.path.join(HERE, f'{sheet}-section.kicad_sch')
        t = open(path).read()
        extra = []
        for (sh, ref, unit), (sym, new_ref, new_unit, pmap, note) in CONVERT.items():
            if sh != sheet: continue
            blocks = [m.start() for m in re.finditer(r'\n\t\(symbol\n', t)]
            hit = None
            for b in blocks:
                s = b + 1; e = span_end(t, s); blk = t[s:e]
                if f'(property "Reference" "{ref}"' in blk and re.search(rf'\n\t\t\(unit {unit}\)', blk):
                    hit = (s, e, blk); break
            if hit is None: raise SystemExit(f'{sheet}: {ref} unit {unit} not found')
            s, e, blk = hit
            blk = re.sub(r'\(lib_id "[^"]*"\)', f'(lib_id "studer-vca:{sym}")', blk, count=1)
            blk = re.sub(r'\n\t\t\(unit \d+\)', f'\n\t\t(unit {new_unit})', blk, count=1)
            blk = re.sub(r'(\(property "Reference" )"[^"]*"', rf'\1"{new_ref}"', blk, count=1)
            blk = re.sub(r'\(reference "[^"]*"\) \(unit \d+\)', f'(reference "{new_ref}") (unit {new_unit})', blk)
            blk = re.sub(r'\(pin "(\d)"', lambda m: f'(pin "@{pmap[m.group(1)]}"', blk)
            blk = blk.replace('(pin "@', '(pin "')
            if note:
                if '(property "Note"' in blk:
                    blk = re.sub(r'(\(property "Note" )"[^"]*"', rf'\1"{note}"', blk, count=1)
                else:
                    at = re.search(r'\n\t\t\(at ([-\d.]+) ([-\d.]+)', blk)
                    prop = (f'\n\t\t(property "Note" "{note}"\n\t\t\t(at {at.group(1)} {at.group(2)} 0)\n'
                            '\t\t\t(hide yes)\n\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n\t\t)')
                    k = blk.index('\n\t\t(pin "')
                    blk = blk[:k] + prop + blk[k:]
            t = t[:s] + blk + t[e:]
            if (sheet, ref) == ('b', 'Q2'):         # Q2 unit B: same package, left unused
                b2 = re.sub(r'\n\t\t\(unit 1\)', '\n\t\t(unit 2)', blk, count=1)
                n = iter(range(100))
                b2 = re.sub(r'\(uuid "[^"]*"\)', lambda m: f'(uuid "{uuid.uuid5(NS, f"Q2B-{next(n)}")}")', b2)
                b2 = re.sub(r'(\t\t\(pin "\d"\n\t\t\t\(uuid "[^"]*"\)\n\t\t\)\n)+',
                            ''.join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{uuid.uuid5(NS, "Q2B-pin" + p)}")\n\t\t)\n'
                                    for p in ('2', '3', '4')), b2, count=1)
                b2 = re.sub(r'\(reference "Q2"\) \(unit 1\)', '(reference "Q2") (unit 2)', b2)
                b2 = re.sub(r'(\(property "Note" )"[^"]*"', r'\1"bias replica package, unit B: unused"', b2, count=1)
                extra.append(b2)
        if extra:
            k = t.rindex('\n)')
            t = t[:k] + ''.join('\n\t' + b for b in extra) + t[k:]
        i = t.index('\t(lib_symbols\n') + len('\t(lib_symbols\n')
        t = t[:i] + ''.join(embed[n] + '\n' for n in SYMBOLS) + t[i:]
        open(path, 'w').write(t)
        print(f'{sheet}-section.kicad_sch converted')

    # ref_alias: renumber the core, fold Q3 into Q1 unit B, Q2 onto unit A's pins
    ap = os.path.join(HERE, 'tools', 'ref_alias.csv')
    rows = list(csv.DictReader(open(ap)))
    out = []
    for r in rows:
        ref, pin = r['ref'], r['pin']
        if ref in ('Q4', 'Q5', 'Q6', 'Q7'): pin = DUAL_RENUMBER[pin]
        elif ref in ('Q1', 'Q2'): pin = SINGLE[pin]
        elif ref == 'Q3': ref, pin = 'Q1', SINGLE_B[pin]
        out.append(dict(r, ref=ref, pin=pin))
    out.sort(key=lambda r: (r['ref'], r['pin']))
    with open(ap, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['ref', 'pin', 'orig_ref', 'orig_pin'], lineterminator='\n')
        w.writeheader(); w.writerows(out)
    print('ref_alias.csv renumbered')


if __name__ == '__main__':
    main()
