#!/usr/bin/env python3
"""Assign SMD footprints and JLCPCB/LCSC parts to the schematic.

Choices (stock/basic status checked against JLC's catalogue, Sept 2026):
  resistors   thin film 0.1 % 10-25 ppm/K, 0805 (hand-solderable) - low excess
              noise and voltage coefficient, tight tempco for the core
  C1, C2      10 nF C0G 0805 (originals were film caps)
  C3          220 pF C0G 0805 (compensation; unchanged if U2 is swapped for an
              OPA1642 - see docs/reconstruction.md, open question 4)
  C4-C9       100 nF X7R 0805 decoupling, one per op-amp supply pin (JLC basic)
  core        Q4/Q8, Q6/Q10 -> BCM847BS matched NPN pairs; Q5/Q9, Q7/Q11 ->
              BCM857BS matched PNP pairs (SOT-363): mirror-image devices of the
              translinear core share a die, replacing the hand-matched potted set
  Q1,Q3,Q12,Q13  BC817-40, Q2 BC807-40 (SOT-23; BC337/BC327 equivalents)
  U1, U3      NJM4580E: JRC's successor to the 4559 (no 4559 at JLC)
  U2          TL072CDT (original part; kept until BIAS OUT/THD are understood - docs/reconstruction.md, open question 4)
  U4          CJ431 SOT-23 shunt reference (was LM78L62ACZ TO-92); R51/R47 set the voltage
  J1          project footprint: 22-position 2.54 mm edge row, pins 1-6 and
              17-22 fitted (the Studer module pin-out)

Core pairs become one dual symbol each (KiCad BC847BS/BC857BS, same pin
geometry as the BJT symbols, so wiring is untouched):
  Q4 = A:Q4 B:Q8   Q5 = A:Q5 B:Q9   Q6 = A:Q6 B:Q10   Q7 = A:Q7 B:Q11
One-shot: it converts the original BC337/BC327 symbols, so run it on the
pre-conversion sheets only (commit 3b8cf7a state).
tools/ref_alias.csv maps new ref.pin -> original board ref.pin so pcb_nets /
sch_apply keep comparing against the traced board.
"""
import csv, os, re, sys, uuid
sys.path.insert(0, os.path.dirname(__file__))
from sch_model import Design, parse, kids, kid

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(HERE, 'studer-vca.kicad_sch')
LIBDIR = '/usr/share/kicad/symbols'
R0603 = 'Resistor_SMD:R_0805_2012Metric'   # all 0805 now (hand-solderable)
R0805 = 'Resistor_SMD:R_0805_2012Metric'

# value -> (LCSC, MPN) thin film 0.1 %
THIN = {  # 0805 thin film 0.1 % (750R: 1 %)
    '1R': ('C2828753', 'ARG05BTC0010'),
    '10R': ('C865142', 'RT0805BRD0710RL'),
    '18R': ('C784584', 'RT0805BRD0718RL'),
    '20R': ('C2828741', 'ARG05BTC0200'),
    '68R': ('C351552', 'PTFR0805B68R0N9'),
    '82R': ('C351544', 'PTFR0805B82R0N9'),
    '560R': ('C374648', 'AR05BTB5600'),
    '620R': ('C351557', 'PTFR0805B620RN9'),
    '750R': ('C136905', 'RT0805FRD07750RL'),
    '910R': ('C351542', 'PTFR0805B910RN9'),
    '1.2k': ('C351600', 'PTFR0805B1K20N9'),
    '1.5k': ('C126687', 'RT0805BRD071K5L'),
    '1.8k': ('C351596', 'PTFR0805B1K80N9'),
    '2.2k': ('C706201', 'RT0805BRB072K2L'),
    '3.3k': ('C2989690', 'TC0525B3301T5G'),
    '3.6k': ('C351568', 'PTFR0805B3K60N9'),
    '4.7k': ('C2988931', 'TC0525B4701T5G'),
    '6.2k': ('C351551', 'PTFR0805B6K20N9'),
    '9k': ('C2828721', 'ARG05BTC9001N'),
    '10k': ('C110775', 'RT0805BRD0710KL'),
    '20k': ('C469660', 'RT0805BRD0720KL'),
    '22k': ('C374726', 'AR05BTS2202'),
    '47k': ('C2989281', 'TC0525B4702T5G'),
    '56k': ('C351560', 'PTFR0805B56K0N9'),
    '1M': ('C706228', 'RT0805BRD071ML'),
}

PARTS = {  # ref -> (value, footprint, LCSC, MPN, note)
    'C1': ('10nF C0G', 'Capacitor_SMD:C_0805_2012Metric', 'C97905', 'GRM2195C1H103JA01D', ''),
    'C2': ('10nF C0G', 'Capacitor_SMD:C_0805_2012Metric', 'C97905', 'GRM2195C1H103JA01D', ''),
    'R9': ('22M', 'Resistor_SMD:R_0805_2012Metric', 'C3013338', 'FRG0805F2205TS',
           'orig. 21.5M 1% (measured 21.493M); 21.5M not stocked, 22M 1% +2.4%'),
    'C3': ('220pF C0G', 'Capacitor_SMD:C_0805_2012Metric', 'C61747', 'CL21C221JBANNNC', ''),
    **{c: ('100nF X7R', 'Capacitor_SMD:C_0805_2012Metric', 'C49678', 'CL21B104KBCNNNC',
           'decoupling, on the back under its op-amp')
       for c in ('C4', 'C5', 'C6', 'C7', 'C8', 'C9')},
    'U1': ('NJM4580E', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'C3000516', 'NJM4580E-TE1',
           'orig. RC4559; 4580 is its JRC successor'),
    'U3': ('NJM4580E', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'C3000516', 'NJM4580E-TE1',
           'orig. RC4559; 4580 is its JRC successor'),
    'U2': ('TL072', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'C6961', 'TL072CDT',
           'original part (JLC basic); kept over the OPA1642 for now, see README.md open question 4'),
    # superseded 2026-09-22: U4 is a TL431-class shunt reference in SOT-23 (CJ431, LCSC C3113,
    # JLC basic), with R51/R47 setting the voltage. sch_redraw.py's BUILD table is what actually
    # makes that symbol now; this entry is kept for the record, like the other later part changes.
    'U4': ('CJ431', 'Package_TO_SOT_SMD:SOT-23', 'C3113', 'CJ431',
           'shunt reference, TL432 SOT-23 pinout (1 REF, 2 K, 3 A) - see sch_redraw.py BUILD'),
    'J1': ('Studer edge 1-6/17-22', 'studer-vca:Studer_Edge_12of22_P2.54mm', '', '',
           'module pins 1-6, 17-22 on 2.54 mm'),
}
SINGLE = {  # ref -> (lib symbol, value, LCSC, MPN)
    'Q1': ('BC817', 'BC817-40', 'C52801', 'BC817-40,215'),
    'Q3': ('BC817', 'BC817-40', 'C52801', 'BC817-40,215'),
    'Q12': ('BC817', 'BC817-40', 'C52801', 'BC817-40,215'),
    'Q13': ('BC817', 'BC817-40', 'C52801', 'BC817-40,215'),
    'Q2': ('BC807', 'BC807-40', 'C57316', 'BC807-40,215'),
}
DUAL = {  # old ref -> (new ref, unit, lib symbol, value, LCSC, MPN)
    'Q4': ('Q4', 1, 'BC847BS', 'BCM847BS', 'C396099', 'BCM847BS,115'),
    'Q8': ('Q4', 2, 'BC847BS', 'BCM847BS', 'C396099', 'BCM847BS,115'),
    'Q7': ('Q7', 1, 'BC857BS', 'BCM857BS', 'C105887', 'BCM857BS,115'),
    'Q11': ('Q7', 2, 'BC857BS', 'BCM857BS', 'C105887', 'BCM857BS,115'),
    'Q5': ('Q5', 1, 'BC857BS', 'BCM857BS', 'C105887', 'BCM857BS,115'),
    'Q9': ('Q5', 2, 'BC857BS', 'BCM857BS', 'C105887', 'BCM857BS,115'),
    'Q6': ('Q6', 1, 'BC847BS', 'BCM847BS', 'C396099', 'BCM847BS,115'),
    'Q10': ('Q6', 2, 'BC847BS', 'BCM847BS', 'C396099', 'BCM847BS,115'),
}
# BC337/BC327 symbols: 1=C 2=B 3=E
PINMAP = {'BC817': {'1': '3', '2': '1', '3': '2'}, 'BC807': {'1': '3', '2': '1', '3': '2'},
          ('dual', 1): {'1': '6', '2': '2', '3': '1'}, ('dual', 2): {'1': '3', '2': '5', '3': '4'}}


def span_end(text, i):
    """Index just past the s-expression starting at text[i] == '('."""
    depth, q = 0, False
    while True:
        c = text[i]
        if c == '"' and text[i - 1] != '\\': q = not q
        elif not q and c == '(': depth += 1
        elif not q and c == ')':
            depth -= 1
            if depth == 0: return i + 1
        i += 1


def flat_lib_symbol(libfile, name):
    """Schematic-embedded (flattened) copy of a library symbol."""
    text = open(os.path.join(LIBDIR, libfile + '.kicad_sym')).read()
    root = parse(text)
    syms = {s[1]: s for s in kids(root, 'symbol')}
    s = syms[name]
    ext = kid(s, 'extends')
    base = syms[ext[1]] if ext else s
    btxt = text[base.start:base.end]
    btxt = btxt.replace(f'(symbol "{base[1]}"', f'(symbol "{libfile}:{name}"', 1)
    btxt = re.sub(rf'\(symbol "{re.escape(base[1])}_(\d+_\d+)"', rf'(symbol "{name}_\1"', btxt)
    if ext:   # derived symbol: take its properties over the base's
        for p in kids(s, 'property'):
            ptxt = text[p.start:p.end]
            m = re.search(rf'\(property "{re.escape(p[1])}" "(?:[^"\\]|\\.)*"', btxt)
            if m:
                btxt = btxt[:m.start()] + ptxt + btxt[span_end(btxt, m.start()):]
    return '\t\t' + btxt.replace('\n\t', '\n\t\t') + '\n'


def set_prop(block, name, value, hide=True, at=None):
    m = re.search(rf'\(property "{re.escape(name)}" "(?:[^"\\]|\\.)*"', block)
    if m:
        return block[:m.start()] + f'(property "{name}" "{value}"' + block[m.end():]
    at = at or '(at 0 0 0)'
    prop = (f'\n\t\t(property "{name}" "{value}"\n\t\t\t{at}\n'
            + ('\t\t\t(hide yes)\n' if hide else '')
            + '\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)')
    i = block.index('\n\t\t(property "Datasheet"') if '(property "Datasheet"' in block else block.index('\n\t\t(pin ')
    return block[:i] + prop + block[i:]


def main():
    d = Design(ROOT)
    alias = []
    for sname, sh in d.sheets.items():
        ops, need = [], set()
        for s in sh.symbols:
            ref = s['ref']
            if not ref or ref.startswith('#'): continue
            n = s['node']; blk = sh.text[n.start:n.end]
            at = kid(n, 'at'); atxt = f'(at {at[1]} {at[2]} 0)'
            fp, lcsc, mpn, note, value = None, None, None, '', None
            newref, unit, pmap = ref, None, None
            if ref.startswith('R') and ref not in PARTS:
                v = s['value']
                if v in THIN:
                    lcsc, mpn = THIN[v]; fp = R0805 if v == '9k' else R0603
                    note = 'thin film 0.1% 25ppm'
                else:
                    fp, lcsc, mpn = R0603, '', ''
                    note = f'value {v!r} unconfirmed - check original part'
            elif ref in PARTS:
                value, fp, lcsc, mpn, note = PARTS[ref]
            elif ref in SINGLE:
                sym, value, lcsc, mpn = SINGLE[ref]
                fp = 'Package_TO_SOT_SMD:SOT-23'
                blk = blk.replace(kid(n, 'lib_id')[1], f'Transistor_BJT:{sym}', 1)
                need.add(sym); pmap = PINMAP[sym]
            elif ref in DUAL:
                newref, unit, sym, value, lcsc, mpn = DUAL[ref]
                fp = 'Package_TO_SOT_SMD:SOT-363_SC-70-6'
                note = f'matched pair, unit {"AB"[unit - 1]} (was {ref} on the original board)'
                blk = blk.replace(kid(n, 'lib_id')[1], f'Transistor_BJT:{sym}', 1)
                blk = re.sub(r'\(unit \d+\)', f'(unit {unit})', blk)
                need.add(sym); pmap = PINMAP[('dual', unit)]
            else:
                continue
            if pmap:
                blk = re.sub(r'\(pin "(\d+)"\n(\t+)\(uuid "[^"]*"\)',
                             lambda m: f'(pin "{pmap[m.group(1)]}"\n{m.group(2)}(uuid "{uuid.uuid4()}")', blk)
                for o, nw in pmap.items(): alias.append((newref, nw, ref, o))
            if newref != ref:
                blk = blk.replace(f'(property "Reference" "{ref}"', f'(property "Reference" "{newref}"', 1)
                blk = blk.replace(f'(reference "{ref}")', f'(reference "{newref}")')
            if value: blk = set_prop(blk, 'Value', value)
            blk = set_prop(blk, 'Footprint', fp)
            blk = set_prop(blk, 'LCSC', lcsc or '', at=atxt)
            blk = set_prop(blk, 'MPN', mpn or '', at=atxt)
            if note: blk = set_prop(blk, 'Note', note, at=atxt)
            ops.append((n.start, n.end, blk))
        ls = kid(sh.root, 'lib_symbols')
        have = {s[1] for s in kids(ls, 'symbol')}
        add = ''.join(flat_lib_symbol('Transistor_BJT', nm) for nm in sorted(need)
                      if f'Transistor_BJT:{nm}' not in have)
        if add: ops.append((ls.end - 1, ls.end - 1, add + '\t'))
        text = sh.text
        for a, b, t in sorted(ops, reverse=True): text = text[:a] + t + text[b:]
        open(sh.path, 'w').write(text)
        print(f'{os.path.basename(sh.path)}: {len(ops)} edits')
    with open(os.path.join(HERE, 'tools', 'ref_alias.csv'), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['ref', 'pin', 'orig_ref', 'orig_pin'])
        w.writerows(sorted(set(alias)))
    write_edge_footprint()


def write_edge_footprint():
    lib = os.path.join(HERE, 'studer-vca.pretty'); os.makedirs(lib, exist_ok=True)
    pads = []
    for n, pos in enumerate(list(range(1, 7)) + list(range(17, 23)), 1):
        x = (pos - 1) * 2.54
        shape = 'rect' if n == 1 else 'circle'
        pads.append(f'\t(pad "{n}" thru_hole {shape}\n\t\t(at {x:.2f} 0)\n\t\t(size 1.6 1.6)\n\t\t(drill 1)\n'
                    f'\t\t(layers "*.Cu" "*.Mask")\n\t\t(uuid "{uuid.uuid4()}")\n\t)')
    w = 21 * 2.54
    fp = f'''(footprint "Studer_Edge_12of22_P2.54mm"
	(version 20240108)
	(generator "studer-vca")
	(layer "F.Cu")
	(descr "Studer daughter-module edge row: 22 positions at 2.54 mm, pins 1-6 and 17-22 fitted (pads 1-12)")
	(tags "Studer module edge connector")
	(property "Reference" "REF**"
		(at 0 -2.5 0)
		(layer "F.SilkS")
		(effects (font (size 1 1) (thickness 0.15)))
	)
	(property "Value" "Studer_Edge_12of22"
		(at {w / 2:.2f} 2.5 0)
		(layer "F.Fab")
		(effects (font (size 1 1) (thickness 0.15)))
	)
	(fp_text user "1-6" (at 6.35 -2.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
	(fp_text user "17-22" (at {w - 6.35:.2f} -2.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
	(fp_rect (start -1.27 -1.27) (end 13.97 1.27) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))
	(fp_rect (start 39.37 -1.27) (end {w + 1.27:.2f} 1.27) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))
	(fp_rect (start -1.5 -1.5) (end 14.2 1.5) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))
	(fp_rect (start 39.14 -1.5) (end {w + 1.5:.2f} 1.5) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))
''' + '\n'.join(pads) + '\n)\n'
    open(os.path.join(lib, 'Studer_Edge_12of22_P2.54mm.kicad_mod'), 'w').write(fp)
    tbl = os.path.join(HERE, 'fp-lib-table')
    if not os.path.exists(tbl):
        open(tbl, 'w').write('(fp_lib_table\n\t(version 7)\n\t(lib (name "studer-vca")(type "KiCad")'
                             '(uri "${KIPRJMOD}/studer-vca.pretty")(options "")(descr "project footprints"))\n)\n')


if __name__ == '__main__':
    main()
