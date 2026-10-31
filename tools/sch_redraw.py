"""Redraw the four sub-sheets by function, keeping every symbol (UUID, fields, footprint, LCSC)
and the connectivity; only placement, wiring, labels and net names change.

  A "CV input"        U1, CV buffer / inverter, CV_POS / CV_NEG dividers
  B "input and bias"  U2B input amp (BIAS OUT), U2A bias servo buffer, Q1-Q3 rail spreader, R50
  C "log core"        Q4-Q7 matched pairs, base/collector networks, CORE_BIAS from REF+
  D "references"      U4 / Q12 / Q13 current sink, U3 REF+ / REF- outputs

Global labels carry the inter-sheet nets (CORE_TOP, CORE_BOT, CV_POS, CV_NEG, IN-, REF+, ...)
and the edge-connector nets on the root sheet; everything else is wired.

Coordinates below are in units of 1.27 mm. Usage: python3 tools/sch_redraw.py
(then check: kicad-cli sch export netlist, compare pin groups with the previous netlist).
"""
import os, re, sys, uuid
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__))
from sch_model import Sheet, kid, kids, parse

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U = 1.27
SHEETS = {  # file: (sheet name, title-block comment)
    'a-section.kicad_sch': ('A-section "CV input"', 'CV buffer and inverter, core base drive (CV_POS / CV_NEG)'),
    'b-section.kicad_sch': ('B-section "input and bias"', 'Input amplifier (BIAS OUT), bias servo buffer, core rail spreader'),
    'c-section.kicad_sch': ('C-section "log core"', 'Complementary log-antilog core, matched pairs Q4-Q7'),
    'd-section.kicad_sch': ('D-section "references"', 'Current sink (U4, Q12, Q13) and REF+ / REF- outputs'),
}
TITLE = 'Studer 1.911.290.81 VCA'

# ---------------------------------------------------------------- new parts
KICAD_SYMS = '/usr/share/kicad/symbols'
PROJECT_LIB = 'studer-vca'     # studer-vca.kicad_sym: symbols KiCad does not ship (tools/bcm56_convert.py)

# Decoupling: 100 nF X7R 0805 per op-amp supply pin (JLC basic C49678). UUIDs are fixed so
# re-runs keep the same symbol identity (symbol, pin 1, pin 2).
DECOUPLE_VALUE = '100nF X7R'
NEW = {
    'C4': ('2e9b3cee-27bb-4213-ae21-d219b5d9c4f8', '4f49fa1e-707d-428d-b837-41025653d1f9', '9f778469-b29f-45e5-ad7c-c2d633829325'),
    'C5': ('e1d0e566-2639-41da-8989-06bcb242bd27', '698a40b3-2509-4f34-89df-de27f1e5f69f', '46031a7b-6dd6-4a14-8b78-23d05ed9c958'),
    'C6': ('27396ad5-2542-4a9f-8c1f-b5faa72d0ef1', '608064e6-5b26-4d20-8708-5fe690e4c6fc', 'e7f9a555-d977-4879-9e7e-1f0600011b90'),
    'C7': ('a006fb4b-c58b-406e-bd87-40c67dc73616', '82290ff1-f1f6-4464-92bb-2bcf507a7ab0', '444bdc28-2d1e-4fce-a473-314bb1994df1'),
    'C8': ('d72ccd8d-428f-4120-9c0c-712b2f580444', 'e25e4c7b-3390-4e79-ac6a-0bb36db0889a', 'bebf4468-bd70-4977-8cd1-a9f579e27892'),
    'C9': ('cf58b6db-4350-485d-8d2a-53a718c00d56', 'b1670178-4532-4a3b-bc9d-67c60952b137', 'ac28a67c-16ea-482d-aff6-544d8e542e99'),
}


# U4: the TO-92 LM78L62 series regulator becomes a TL431-class shunt reference in SOT-23, so the
# board is fully machine-assembled. The symbol is TL432DBZ, *not* TL431DBZ: the JLC basic part
# (CJ431, LCSC C3113) carries the TL432 SOT-23 pinout - 1 REF, 2 CATHODE, 3 ANODE - despite the
# "431" in its name (JCET CJ431/CD431 datasheet, Oct 2017, p. 1; the same vendor's CD431 uses the
# TL431 order). The two devices are electrically identical; only the 3- and 5-pin SOT pinouts
# differ. Getting this backwards puts the R40 feed on REF and leaves the cathode floating.
#
# R51 is the new upper divider leg, so it has no symbol to carry over either; both are built from
# this table, which is what keeps them through a re-run.
BUILD = {   # ref -> (lib id, value, [(field, value)], symbol uuid, [pin uuids in pin order])
    # 14.7 k sets V(K,A) = 2.495 (1 + 14.7/10) + 2 uA x 14.7 k = 6.19 V: Studer's nominal 6.2 V,
    # built to the design rather than to the aged 78L62 in the unit on the bench, which measures
    # 6.0. REF+- follows U4 at about 3.45 V/V, so the references sit ~0.67 V above that module's -
    # expected, not an error. 14.0 k would reproduce the bench unit's 6.0 V instead.
    # The LCSC/MPN below are left blank deliberately: repackage() fills them in from PARTS_0603 by
    # value on every run, which is also how R37 and R38 got theirs. All three were unsourced until
    # 2026-09-23.
    'R51': ('Device:R', '14.7k',
            [('Footprint', 'Resistor_SMD:R_0805_2012Metric'), ('LCSC', ''),
             ('MPN', ''), ('Datasheet', ''), ('Description', 'Resistor')],
            'b6c4f2a1-38d7-4e05-9c6a-51f0b2d84e93',
            ['4a19c7d2-0b63-4f81-92ae-7d3c5061fb28', '9c72e458-d1a0-4b36-85f7-2e604a9cd317']),
    # R40 is a 3.6 k feed from +15 V to U4's cathode, and U4's anode sits on -15 V, so it drops the
    # whole 23.8 V rail-to-rail span: 198 mW at +10 % supply, into a part rated 100 mW. The value
    # is right and must not change - it is inherited from the original board and is what holds the
    # shunt at 4.35-6.01 mA, against the CJ431's guaranteed IKA(min) of 1.0 mA (datasheet Rev 1.0
    # p. 2: typ 0.45, max 1.0; ZKA is specified only over 1-100 mA). Raising R40 to 10 k would
    # bring the dissipation inside an 0603 and starve the shunt to 0.65 mA.
    #
    # So the resistance is built from three 1.2 k in series instead: 65.9 mW each worst case, 66 %
    # of an 0603's 100 mW, and the circuit is untouched. 1.2 k is already on the board (R10/R11),
    # so this adds no unique part and no per-part assembly fee - repackage() picks the number up
    # from PARTS_0603 by value. Two 1.8 k would sit at 99 % of rating, which is not margin.
    'R52': ('Device:R', '1.2k',
            [('Footprint', 'Resistor_SMD:R_0805_2012Metric'), ('LCSC', ''),
             ('MPN', ''), ('Datasheet', ''), ('Description', 'Resistor')],
            'fe7c57c9-7d0f-4333-a833-b5e4265cdd67',
            ['ca520766-2104-4f7e-a521-c5699bfa0f78', '9228ed60-944c-4cef-a610-9f459fa8b035']),
    'R53': ('Device:R', '1.2k',
            [('Footprint', 'Resistor_SMD:R_0805_2012Metric'), ('LCSC', ''),
             ('MPN', ''), ('Datasheet', ''), ('Description', 'Resistor')],
            '608f26b6-7adf-4c2a-a28c-d39f6113fb6f',
            ['068278c8-03b7-4c3f-a9e5-8d79cda88d69', '0870a92b-3101-4dac-b2d9-2b6b3f151592']),
    'U4': ('Reference_Voltage:TL432DBZ', 'CJ431',
           [('Footprint', 'Package_TO_SOT_SMD:SOT-23'), ('LCSC', 'C3113'), ('MPN', 'CJ431'),
            ('Note', 'TL432 SOT-23 pinout (1 REF, 2 K, 3 A) - check the pin table, not the name'),
            ('Datasheet', 'https://datasheet.lcsc.com/datasheet/pdf/dca1b312f3e4467c9202db2f691d7926.pdf'),
            ('Description', 'Shunt voltage reference, 2.495 V, SOT-23')],
           '58ac3066-580a-4f9f-aa7a-e34b6c58420f',
           ['a7d4c1e0-6b55-4f3a-9d21-0c8e5b47f102', 'c31b9f68-2a47-4d90-8e55-6f1a3c9d0b74',
            'f0e2a856-91c3-44b7-a0d8-27b5e4c61a39']),
}


# The whole board moved from 0805 to 0603 (2026-09-22). With the decoupling caps brought round to
# the front for single-sided assembly, the board was too tight for freerouting to finish - it kept
# 6-12 links short - and shrinking every passive buys back far more room than those six caps cost.
# Applied on every run, so it survives a redraw.
#
# The LCSC numbers cannot come along: assign_parts.py's table is 0805 parts, and ordering an 0805
# against a 0603 land is an assembly failure, not a tolerance. Anything repackaged therefore loses
# its LCSC/MPN and falls through to production/bom_manual.csv, except where a 0603 part has
# actually been checked - see VERIFIED_0603.
REPACKAGE = {
    'Resistor_SMD:R_0805_2012Metric': 'Resistor_SMD:R_0603_1608Metric',
    'Capacitor_SMD:C_0805_2012Metric': 'Capacitor_SMD:C_0603_1608Metric',
}
# 0603 parts. Almost all of these are recovered from the project's own first iteration, which was
# 0603 throughout - `git show beb19ff^:tools/assign_parts.py`, the commit before "PCB: all 0805".
# They were chosen and checked then, so they are reused rather than sourced again. Thin film 0.1 %
# unless noted.
PARTS_0603 = {
    '1R': ('C861215', 'RT0603BRD071RL'), '10R': ('C861082', 'RT0603BRD0710RL'),
    '18R': ('C861178', 'RT0603BRD0718RL'), '20R': ('C136969', 'RT0603BRD0720RL'),
    '68R': ('C351632', 'PTFR0603B68R0P9'), '82R': ('C543682', 'ERA-3VEB82R0V'),
    '560R': ('C860442', 'RT0603BRB07560RL'), '620R': ('C861501', 'RT0603BRD07620RL'),
    '750R': ('C351629', 'PTFR0603B750RP9'), '910R': ('C861598', 'RT0603BRD07910RL'),
    '1.2k': ('C2984430', 'ARG03BTC1201'), '1.5k': ('C705741', 'RT0603BRD071K5L'),
    '1.8k': ('C705745', 'RT0603BRD071K8L'), '2.2k': ('C861295', 'RT0603BRD072K2L'),
    '3.3k': ('C309653', 'RT0603BRD073K3L'), '3.6k': ('C351647', 'PTFR0603B3K60P9'),
    '4.7k': ('C513565', 'RT0603BRD074K7L'), '6.2k': ('C319500', 'AR03BTCX6201'),
    '6.81k': ('C861538', 'RT0603BRD076K81L'), '9.31k': ('C861613', 'RT0603BRD079K31L'),
    # R51's divider value. YAGEO's AT series, not RT: LCSC carries no RT 14.7 k at all - C861132
    # is 14.5 k and C861133 is 14.9 k, adjacent with nothing between. Same 0603 / 0.1 % / 25 ppm /
    # 100 mW thin film. Sourced 2026-09-23 and OUT OF STOCK at LCSC that day, as were 14.3 k,
    # 14.5 k and 14.9 k; the part number is right, the stock is a purchasing question. If it has
    # to be built from stock instead, 10 k + 4.7 k in series is exactly 14.7 k and both are
    # already on this board - at the cost of one more footprint on a full board.
    '14.7k': ('C855620', 'AT0603BRD0714K7L'),
    '10k': ('C95204', 'RT0603BRD0710KL'), '20k': ('C723637', 'RT0603BRD0720KL'),
    '22k': ('C469656', 'RT0603BRD0722KL'), '47k': ('C326725', 'RT0603BRD0747KL'),
    '56k': ('C705785', 'RT0603BRD0756KL'), '1M': ('C335092', 'ARG03BTC1004'),
    # capacitors: C3 was already 0603 in that iteration; the decoupling caps postdate it and were
    # checked on JLC (YAGEO, 50 V X7R, basic - the only basic 0402 is 16 V, which these rails would
    # sit right on top of).
    '220pF C0G': ('C106210', 'CC0603JRNPO9BN221'),
    '1nF C0G': ('C106246', 'CC0603JRNPO9BN102'),
    '100nF X7R': ('C14663', 'CC0603KRX7R9BB104'),
    # the last three 0805s, sourced 2026-09-22 so the board is one size throughout. Both are
    # extended stock rather than basic. The 22 M is thick film where the rest of the board is thin
    # film 0.1 %: it is the servo's DC feedback resistor, almost no voltage across it, and no thin
    # film 22 M exists in 0603 - which is why the first iteration left R9 at 0805.
    '22M': ('C2906496', 'VO 0603 22M 1%'),
    '10nF C0G': ('C389113', 'CC0603JRNPO9BN103'),
}
# Everything on the board now has a 0603 part number. 6.81k, 9.31k and 14.7k were the last three
# without one - the 2026-09-21 bias corrections and R51, none of them ever sourced in any package -
# and were looked up on 2026-09-23, so production/bom_manual.csv holds only J1, which is
# hand-soldered by choice rather than for want of a part.
VERIFIED_0603 = {(v, 'Resistor_SMD:R_0603_1608Metric'): p for v, p in PARTS_0603.items()}
VERIFIED_0603.update({(v, 'Capacitor_SMD:C_0603_1608Metric'): p for v, p in PARTS_0603.items()})

# Nothing stays 0805 any more: R9 (22 M) and C1/C2 (10 n C0G) were the last three, kept at 0805
# because the first iteration had no 0603 part for them. Both values were sourced on 2026-09-22
# (see PARTS_0603), so the board is 0603 throughout - three odd-sized parts among sixty looked
# like an accident rather than a decision.
KEEP_0805 = {}   # ref -> (footprint, LCSC, MPN)

# ref -> value, re-asserted on every run like REPACKAGE, for a part whose value changes after the
# sheets were first drawn. R40 goes 3.6 k -> 1.2 k because its resistance is now built from R40,
# R52 and R53 in series (see BUILD): same 3.6 k, a third of the dissipation each. Applied before
# repackage(), so the new value picks up its own LCSC number from PARTS_0603.
# C3 220 p -> 1 n (2026-09-24): with the BCM56DS/BCM53DS core the U2B loop simulates at -2.3 deg phase
# margin with 220 p (it oscillates at CV -20 dB), 18 deg at 470 p and 35 deg at 1 n - the fitted
# BCM847BS build's figure. Flat to 20 kHz; +0.38 dB at 100 kHz. docs/design.md, *The core becomes BCM56DS*.
RETUNE = {'R40': '1.2k', 'C3': '1nF C0G'}

# The core and its bias replica are BCM56DS / BCM53DS (2026-09-24). Q1 (NPN) and Q2 (PNP) set the
# core rails - (CORE_TOP - CORE_BOT)/2 = Vbe(Q1) + Veb(Q2), Q3 regulating - and each core half is one
# NPN plus one PNP junction across the same voltage, so the core idles at Q1's current scaled by
# sqrt(Is_core_npn Is_core_pnp / Is_Q1 Is_Q2): the replica has to be the core's own die family, or
# the core starves (8.6 uA against ~48 when BC817/BC807 biased a BCM847BS core). Q3 is unit B of Q1's
# package and Q2 has a BCM53DS to itself, its unit B unused. The large 1 A die keeps the log law
# straight at signal current: H3 under gain reduction -82..-87 dBc against -58 for the BCM847BS
# pairs. Pinout is SOT-457 (1 B1, 2 B2, 3 C2, 4 E2, 5 E1, 6 C1), drawn by studer-vca.kicad_sym.
# docs/design.md, *Core bias is a replica* and *The core becomes BCM56DS*.
_SOT457 = 'Package_TO_SOT_SMD:SOT-23-6'
_BCM56DS = (_SOT457, 'BCM56DS', '', 'BCM56DSX',
            'https://assets.nexperia.com/documents/data-sheet/BCM56DS.pdf',
            'Matched double NPN transistor, 80 V, 1 A, SOT-457 (TSOP6)')
_BCM53DS = (_SOT457, 'BCM53DS', 'C549553', 'BCM53DSX',
            'https://assets.nexperia.com/documents/data-sheet/BCM53DS.pdf',
            'Matched double PNP transistor, 80 V, 1 A, SOT-457 (TSOP6)')
RESOURCE_FIELDS = ('Footprint', 'Value', 'LCSC', 'MPN', 'Datasheet', 'Description')
RESOURCE = {'Q1': _BCM56DS, 'Q4': _BCM56DS, 'Q6': _BCM56DS,     # ref -> RESOURCE_FIELDS
            'Q2': _BCM53DS, 'Q5': _BCM53DS, 'Q7': _BCM53DS}


def set_prop(block, name, value):
    return re.sub(rf'(\(property "{name}" )"[^"]*"', lambda m: m.group(1) + f'"{value}"', block, count=1)


def repackage(block, ref):
    """Retarget a symbol block's footprint and set the LCSC/MPN that goes with the new size.

    Idempotent: it re-asserts the part number on every run, not only on the run that changes the
    footprint. Bailing out once the footprint was already 0603 left every repackaged part with a
    blank LCSC, because the size change and the re-sourcing happened on different runs.
    """
    if ref in KEEP_0805:                      # never repackaged; pinned size and part
        fp, lcsc, mpn = KEEP_0805[ref]
        block = set_prop(block, 'Footprint', fp)
        return set_prop(set_prop(block, 'LCSC', lcsc), 'MPN', mpn)
    m = re.search(r'\(property "Footprint" "([^"]*)"', block)
    if not m: return block
    fp = m.group(1)
    if fp in REPACKAGE:
        fp = REPACKAGE[fp]
        block = block[:m.start(1)] + fp + block[m.end(1):]
    if fp not in set(REPACKAGE.values()): return block     # not a size we manage here
    v = re.search(r'\(property "Value" "([^"]*)"', block)
    lcsc, mpn = VERIFIED_0603.get((v.group(1) if v else None, fp), ('', ''))
    for name, val_ in (('LCSC', lcsc), ('MPN', mpn)):
        block = set_prop(block, name, val_)
    return block


def symbol_block(lib_id, value, ref, fields, su, pin_uuids, pins=('1', '2')):
    """A schematic symbol block, built from scratch (UUIDs fixed so re-runs keep identity)."""
    def prop(name, v, hide=True):
        h = '\n\t\t\t(hide yes)' if hide else ''
        return (f'\t\t(property "{name}" "{v}"\n\t\t\t(at 0 0 0){h}\n\t\t\t(show_name no)\n'
                f'\t\t\t(do_not_autoplace no)\n\t\t\t{font(None, hide)}\n\t\t)')
    body = [prop('Reference', ref, False), prop('Value', value, False)]
    body += [prop(n, v) for n, v in fields]
    return ('\t(symbol\n' + f'\t\t(lib_id "{lib_id}")\n' + '\t\t(at 0 0 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n'
            '\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n'
            f'\t\t(dnp no)\n\t\t(uuid "{su}")\n' + '\n'.join(body) + '\n'
            + ''.join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{u}")\n\t\t)\n' for n, u in zip(pins, pin_uuids))
            + '\t\t(instances)\n\t)')


def new_cap(ref):
    """A Device:C symbol block for one of the NEW decoupling caps (placed later like any other)."""
    su, p1, p2 = NEW[ref]
    return symbol_block('Device:C', DECOUPLE_VALUE, ref,
                        [('Footprint', 'Capacitor_SMD:C_0805_2012Metric'), ('LCSC', 'C49678'),
                         ('MPN', 'CL21B104KBCNNNC'), ('Datasheet', ''),
                         ('Description', 'Unpolarized capacitor')], su, (p1, p2))


def kicad_lib_symbol(lib_id):
    """Pull a library symbol out of KiCad's own .kicad_sym, indented for a sheet's lib_symbols.
    Returns (block text, pin table in Sheet.lib's shape)."""
    lib, name = lib_id.split(':')
    path = (os.path.join(HERE, lib + '.kicad_sym') if lib == PROJECT_LIB
            else os.path.join(KICAD_SYMS, lib + '.kicad_sym'))
    text = open(path).read()
    i = text.find(f'\t(symbol "{name}"\n')
    if i < 0: raise SystemExit(f'{lib_id}: not found in {path}')
    j = text.find('\n\t(symbol "', i + 4)
    block = text[i:j if j > 0 else text.rindex('\n)')]
    block = block.replace(f'\t(symbol "{name}"\n', f'\t(symbol "{lib_id}"\n', 1)
    block = '\n'.join('\t' + l if l else l for l in block.rstrip().split('\n'))
    pins = defaultdict(list)
    sym = parse(block)
    for sub in kids(sym, 'symbol'):
        m = re.match(re.escape(name) + r'_(\d+)_(\d+)$', sub[1])
        unit = int(m.group(1)) if m else 0
        for p in kids(sub, 'pin'):
            at = kid(p, 'at')
            pins[unit].append((kid(p, 'number')[1], float(at[1]), float(at[2]), float(at[3])))
    return block, pins


# ---------------------------------------------------------------- layout
# parts: (ref, unit, x, y, rot, mirror, text side)   text side: R/L (beside), U/D (above/below)
# wires: polylines of (x, y) or 'REF.PIN'
# labels: (name, point, direction the label points: L/R/U/D)
# power: (value, point[, 'U'|'D' = which way the symbol points; default up for the rails,
#         down for GND/PWR_FLAG])

A = dict(
    offset=(12, 14),
    parts=[
        ('R3', 1, 38, 38, 90, None, 'U'), ('C1', 1, 46, 44, 180, None, 'L'),
        ('U1', 1, 60, 40, 0, None, 'U'),
        ('R19', 1, 80, 40, 270, None, 'U'), ('R20', 1, 98, 46, 0, None, 'R'),
        ('R6', 1, 72, 52, 180, None, 'R'),
        ('U1', 2, 84, 62, 0, 'x', 'D'), ('R5', 1, 84, 56, 90, None, 'U'),
        ('R2', 1, 66, 66, 0, None, 'R'), ('R1', 1, 58, 72, 90, None, 'U'), ('R4', 1, 66, 78, 0, None, 'R'),
        ('R22', 1, 100, 62, 270, None, 'U'), ('R21', 1, 108, 68, 180, None, 'R'),
        ('U1', 3, 130, 50, 0, None, 'R'),
        ('C4', 1, 142, 44, 0, None, 'R'), ('C5', 1, 142, 61, 0, None, 'R'),
    ],
    wires=[
        [(30, 38), 'R3.1'], ['R3.2', 'U1.3'], [(46, 38), 'C1.2'],
        ['U1.1', 'R19.2'], ['R19.1', (116, 40)], [(98, 40), 'R20.1'],
        [(68, 40), (68, 46), (54, 46), 'U1.2'],
        [(72, 40), 'R6.2'], ['R6.1', (72, 60)],
        [(60, 60), 'U1.6'], [(76, 60), (76, 56), 'R5.1'], ['R5.2', (94, 56), (94, 62)],
        [(66, 60), 'R2.1'], ['R2.2', 'R4.1'], [(52, 72), 'R1.1'], ['R1.2', (66, 72)],
        ['U1.5', (76, 64), (76, 66)],
        ['U1.7', 'R22.2'], ['R22.1', (116, 62)], [(108, 62), 'R21.2'],
    ],
    labels=[('CV', (30, 38), 'L'), ('CV_POS', (116, 40), 'R'), ('CV ADJ', (60, 60), 'L'),
            ('CV_NEG', (116, 62), 'R')],
    power=[('GND', 'C1.1'), ('GND', 'R20.2'), ('+15V', (52, 72)), ('-15V', 'R4.2'), ('GND', (76, 66)),
           ('GND', 'R21.1'), ('+15V', 'U1.8'), ('-15V', 'U1.4'),
           ('+15V', 'C4.1'), ('GND', 'C4.2'), ('GND', 'C5.1', 'U'), ('-15V', 'C5.2')],
)

B = dict(
    offset=(12, 0),
    parts=[
        ('R12', 1, 20, 74, 0, None, 'L'), ('C3', 1, 20, 82, 0, None, 'L'),
        ('U2', 2, 36, 72, 0, None, 'U'),
        ('R10', 1, 46, 50, 180, None, 'R'), ('R11', 1, 46, 94, 180, None, 'R'),
        ('Q1', 2, 62, 72, 0, 'y', 'L'), ('R13', 1, 68, 80, 0, None, 'R'),
        ('R8', 1, 84, 90, 90, None, 'U'), ('C2', 1, 90, 96, 180, None, 'L'), ('R9', 1, 96, 96, 0, None, 'R'),
        ('U2', 1, 108, 88, 0, 'x', 'D'), ('R7', 1, 118, 80, 180, None, 'R'),
        ('Q1', 1, 128, 52, 0, 'y', 'L'), ('Q2', 1, 128, 64, 180, None, 'L'),
        ('Q2', 2, 164, 72, 0, None, 'R'),     # BCM53DS unit B: unused, pins no-connected
        ('R14', 1, 138, 50, 180, None, 'R'), ('R15', 1, 138, 76, 180, None, 'R'),
        ('R50', 1, 146, 34, 0, None, 'R'),
        ('U2', 3, 30, 108, 0, None, 'R'),
        ('C6', 1, 40, 102, 0, None, 'R'), ('C7', 1, 40, 119, 0, None, 'R'),
    ],
    wires=[
        [(14, 70), 'U2.5'], [(20, 70), 'R12.1'], ['R12.2', 'C3.1'],
        [(14, 88), (26, 88), (26, 74), 'U2.6'], ['C3.2', (20, 88)],
        ['U2.7', (46, 72)], [(44, 72), (44, 66)],
        [(46, 40), 'R10.2'], ['R10.1', 'R11.2'], ['R11.1', (46, 104)],
        [(46, 40), (152, 40)], [(46, 104), (152, 104)],
        ['Q1.3', (60, 40)], ['Q1.4', (60, 104)],
        ['Q1.2', (126, 72), 'Q2.6'], [(68, 72), 'R13.1'], ['R13.2', (68, 104)],
        [(80, 90), 'R8.1'], ['R8.2', 'U2.3'], [(90, 90), 'C2.2'], ['C2.1', (90, 104)],
        [(96, 90), 'R9.1'], ['R9.2', (96, 104)],
        ['U2.2', (100, 86), (100, 82), (116, 82), (116, 88)], ['U2.1', (118, 88), 'R7.1'],
        ['R7.2', (118, 72)],
        ['Q1.5', 'Q2.5'], ['Q1.1', (132, 40)],
        ['R14.2', (138, 40)], ['R14.1', 'R15.2'], ['Q2.1', (138, 64)], ['R15.1', (138, 104)],
        ['R50.2', (146, 40)],
    ],
    labels=[('IN+', (14, 70), 'L'), ('IN-', (14, 88), 'L'), ('BIAS OUT', (44, 66), 'U'),
            ('BIAS IN', (80, 90), 'L'), ('REF+', 'R50.1', 'U'),
            ('CORE_TOP', (152, 40), 'R'), ('CORE_BOT', (152, 104), 'R')],
    noconnect=['Q2.2', 'Q2.3', 'Q2.4'],
    power=[('+15V', 'Q1.6'), ('+15V', 'U2.8'), ('-15V', 'U2.4'),
           ('+15V', 'C6.1'), ('GND', 'C6.2'), ('GND', 'C7.1', 'U'), ('-15V', 'C7.2')],
)

C = dict(
    offset=(0, 0),
    tee_pins=('R29.2', 'R32.2'),
    parts=[
        # column A (bases face right)
        ('R16', 1, 60, 34, 180, None, 'L'),
        ('Q4', 1, 62, 48, 0, 'y', 'L'), ('Q5', 1, 62, 58, 180, None, 'L'),
        ('Q6', 1, 62, 72, 0, 'y', 'L'), ('Q7', 1, 62, 82, 180, None, 'L'),
        ('R25', 1, 60, 98, 0, None, 'L'),
        # column B
        ('R26', 1, 140, 34, 0, None, 'R'),
        ('Q4', 2, 138, 48, 0, None, 'R'), ('Q5', 2, 142, 58, 180, None, 'L'),
        ('Q6', 2, 142, 72, 0, 'y', 'L'), ('Q7', 2, 138, 82, 0, 'x', 'R'),
        ('R35', 1, 140, 98, 0, None, 'R'),
        # top cross-coupling
        ('R17', 1, 72, 34, 0, None, 'R'), ('R27', 1, 128, 34, 0, None, 'R'),
        ('R28', 1, 100, 40, 90, None, 'U'), ('R18', 1, 100, 48, 270, None, 'U'),
        # bottom cross-coupling
        ('R24', 1, 72, 98, 0, None, 'R'), ('R34', 1, 128, 98, 0, None, 'R'),
        ('R23', 1, 100, 82, 90, None, 'U'), ('R33', 1, 100, 90, 90, None, 'D'),
        # Q5B / Q6B bases, CORE_BIAS
        ('R29', 1, 150, 61, 180, None, 'R'), ('R32', 1, 150, 69, 0, None, 'R'),
        ('R30', 1, 158, 52, 180, None, 'R'), ('R31', 1, 158, 78, 180, None, 'R'),
        ('R37', 1, 166, 59, 0, None, 'R'), ('R36', 1, 166, 50, 0, None, 'R'),
        ('R38', 1, 180, 71, 180, None, 'R'), ('R39', 1, 180, 80, 180, None, 'R'),
    ],
    wires=[
        [(52, 28), (140, 28)], [(52, 106), (180, 106)],
        # column A
        [(60, 28), 'R16.2'], ['R16.1', 'Q4.6'], ['Q4.5', 'Q5.5'], ['Q5.6', 'Q6.6'], [(60, 65), (52, 65)],
        ['Q6.5', 'Q7.5'], ['Q7.6', 'R25.1'], ['R25.2', (60, 106)],
        # column B
        [(140, 28), 'R26.1'], ['R26.2', 'Q4.3'], ['Q4.4', 'Q5.4'], ['Q5.3', 'Q6.3'], [(140, 65), (132, 65)],
        ['Q6.4', 'Q7.4'], ['Q7.3', 'R35.1'], ['R35.2', (140, 106)],
        # top
        [(72, 28), 'R17.1'], ['R17.2', (72, 48)], ['Q4.1', 'R18.2'], ['R18.1', (116, 48), (116, 42), (140, 42)],
        [(60, 40), 'R28.1'], ['R28.2', (122, 40), (122, 48), 'Q4.2'],
        [(128, 28), 'R27.1'], ['R27.2', (128, 48)],
        # bottom
        ['R24.2', (72, 106)], ['R24.1', (72, 82)], ['Q7.1', 'R23.1'], ['R23.2', (116, 82), (116, 88), (140, 88)],
        [(60, 90), 'R33.1'], ['R33.2', (122, 90), (122, 82), 'Q7.2'],
        ['R34.2', (128, 106)], ['R34.1', (128, 82)],
        # Q5B / Q6B bases
        ['Q5.2', (158, 58), 'R30.1'], [(150, 58), 'R29.2'],
        ['Q6.2', (158, 72), 'R31.2'], [(150, 72), 'R32.2'],
        ['R29.1', 'R32.1'], [(150, 65), (180, 65)],
        ['R37.2', (166, 65)], ['R36.2', 'R37.1'],
        [(180, 65), 'R38.2'], ['R38.1', 'R39.2'], ['R39.1', (180, 106)],
        # R38/R39 junction is REF- on the board (probed 2026-09-21: 0 R to J1 pad 9), making the
        # pair a sink into the negative reference rather than a floating divider
        [(180, 76), (188, 76)],
    ],
    labels=[('CORE_TOP', (52, 28), 'L'), ('CORE_BOT', (52, 106), 'L'),
            ('IN-', (52, 65), 'L'), ('OUT', (132, 65), 'L'),
            ('CV_POS', 'Q5.1', 'R'), ('CV_NEG', 'Q6.1', 'R'),
            ('CV_NEG', 'R30.2', 'U'), ('CV_POS', 'R31.1', 'D'), ('REF+', 'R36.1', 'U'),
            ('~CORE_BIAS', (168, 65), 'R'), ('REF-', (188, 76), 'R')],
    power=[],
)

D = dict(
    offset=(10, 8),
    parts=[
        # U4 shunt reference: R40 feeds the cathode node from +15 V, R51/R47 divide it back to REF,
        # the anode sits on -15 V. Mirrored in x, the symbol's pins land A left, K right, REF down.
        # R40 + R52 + R53 in series = the 3.6 k feed, split three ways for dissipation (see BUILD)
        ('R53', 1, 56, 22, 180, None, 'R'), ('R52', 1, 56, 36, 180, None, 'R'),
        ('R40', 1, 56, 50, 180, None, 'R'),
        ('U4', 1, 50, 60, 0, 'x', 'U'),
        ('R51', 1, 60, 66, 180, None, 'R'), ('R47', 1, 60, 80, 180, None, 'R'),
        ('R41', 1, 64, 60, 270, None, 'U'),
        ('Q12', 1, 80, 60, 0, None, 'R'), ('R49', 1, 72, 68, 180, None, 'L'),
        ('Q13', 1, 80, 76, 0, None, 'R'),
        ('R42', 1, 64, 86, 0, None, 'L'), ('R43', 1, 72, 86, 0, None, 'L'),
        ('R45', 1, 82, 88, 180, None, 'L'), ('R46', 1, 90, 88, 180, None, 'R'),
        ('U3', 2, 112, 36, 0, None, 'U'),
        ('R48', 1, 92, 50, 270, None, 'U'), ('R44', 1, 116, 50, 90, None, 'U'),
        ('U3', 1, 116, 58, 0, 'x', 'D'),
        ('U3', 3, 140, 80, 0, None, 'R'),
        ('C8', 1, 150, 74, 0, None, 'R'), ('C9', 1, 150, 91, 0, None, 'R'),
    ],
    wires=[
        [(44, 100), (90, 100)],
        # cathode node: +15 V through R40, out through R41, and down R51/R47 to -15 V. That
        # divider sets V(K,A) = 2.495 (1 + R51/R47); the anode returns to -15 V on the left.
        ['U4.3', (44, 60), (44, 100)], ['R40.1', (56, 60)], ['U4.2', 'R41.2'],
        ['R53.1', 'R52.2'], ['R52.1', 'R40.2'],
        [(60, 60), 'R51.2'], ['R51.1', (60, 72)], [(60, 72), 'R47.2'], ['R47.1', (60, 100)],
        ['U4.1', (50, 72), (60, 72)],
        ['R41.1', 'Q12.1'], [(72, 60), 'R49.2'], ['R49.1', (72, 76), 'Q13.1'],
        [(64, 76), (72, 76)], [(64, 76), 'R42.1'], [(72, 76), 'R43.1'], ['R42.2', (64, 100)], ['R43.2', (72, 100)],
        ['Q12.2', 'Q13.3'], ['Q13.2', 'R45.2'], [(82, 82), (90, 82), 'R46.2'],
        ['R45.1', (82, 100)], ['R46.1', (90, 100)],
        ['Q12.3', (82, 34), 'U3.5'], [(82, 50), 'R48.2'], ['R48.1', 'R44.1'], [(106, 50), (106, 56), 'U3.2'],
        ['R44.2', (124, 50), (124, 58)], ['U3.1', (130, 58)],
        ['U3.6', (104, 38), (104, 42), (120, 42), (120, 36)], ['U3.7', (126, 36)],
        ['U3.3', (108, 60), (108, 62)],
    ],
    labels=[('REF+', (130, 58), 'R'), ('REF-', (126, 36), 'R')],
    # the D sheet's old PWR_FLAG is gone with the 78L62: it was there to drive that symbol's VI
    # power-input pin, and the TL431's three pins are all passive. The root sheet flags the rails.
    power=[('+15V', 'R53.2'), ('-15V', (44, 100)), ('GND', (108, 62)),
           ('+15V', 'U3.8'), ('-15V', 'U3.4'),
           ('+15V', 'C8.1'), ('GND', 'C8.2'), ('GND', 'C9.1', 'U'), ('-15V', 'C9.2')],
)

LAYOUT = {'a-section.kicad_sch': A, 'b-section.kicad_sch': B, 'c-section.kicad_sch': C, 'd-section.kicad_sch': D}


# ---------------------------------------------------------------- helpers
def uid(): return str(uuid.uuid4())
def mm(v): return f'{round(v, 4):g}'


def block_span(text, node):
    s = text.rfind('\n', 0, node.start) + 1
    return text[s:node.end]


def font(just=None, hide=False):
    j = f' (justify {just})' if just else ''
    h = ' (hide yes)' if hide else ''
    return f'(effects (font (size 1.27 1.27)){j}{h})'


def field_spots(lib_id, x, y, rot, mirror, side, pins):
    """-> ((rx, ry), (vx, vy), angle, displayed justify) in mm for Reference / Value."""
    X, Y = x * U, y * U
    if lib_id in ('Device:R', 'Device:C'):
        w = 2.8 if lib_id == 'Device:C' else 2.0
        if rot in (0, 180):
            dx = w if side == 'R' else -w
            return (X + dx, Y - 1.27), (X + dx, Y + 1.27), 0, 'left' if side == 'R' else 'right'
        d = 1.27 if lib_id == 'Device:R' else 2.3
        if side == 'U': return (X, Y - d - 2.8), (X, Y - d - 0.8), 90, None
        return (X, Y + d + 0.8), (X, Y + d + 2.8), 90, None
    if lib_id.startswith('Transistor_BJT') or lib_id in ('studer-vca:BCM56DS', 'studer-vca:BCM53DS'):
        if side in ('R', 'L'):
            dx = 4.6 if side == 'R' else -4.6
            return (X + dx, Y - 1.27), (X + dx, Y + 1.27), 0, 'left' if side == 'R' else 'right'
        return (X, Y + 7.3), (X, Y + 9.6), 0, None
    if lib_id.startswith('Amplifier_Operational'):
        if len(pins) == 2:      # power unit
            return (X + 0.5, Y - 1.27), (X + 0.5, Y + 1.27), 0, 'left'
        if side == 'U': return (X, Y - 9.0), (X, Y - 6.6), 0, None
        return (X, Y + 6.6), (X, Y + 9.0), 0, None
    if lib_id.startswith('Regulator_Linear'):
        return (X, Y - 6.35), (X, Y - 3.81), 0, None
    if lib_id.startswith('Reference_Voltage'):    # K/A left-right, REF out of the top or bottom
        if side == 'U': return (X, Y - 6.35), (X, Y - 3.81), 0, None
        return (X, Y + 3.81), (X, Y + 6.35), 0, None
    raise ValueError(lib_id)


def stored_justify(disp, rot, mirror):
    """KiCad applies the symbol's orientation to field justification; undo it."""
    if disp is None: return None
    flip = (rot == 180) != (mirror == 'y')
    if flip: return {'left': 'right', 'right': 'left'}[disp]
    return disp


def place(block, x, y, rot, mirror, path, ref, unit, fields):
    """Rewrite a symbol block: position, orientation, field spots, instance path."""
    X, Y = x * U, y * U
    b = block
    b = re.sub(r'^(\t\t\(at )[^)]*\)', lambda m: f'{m.group(1)}{mm(X)} {mm(Y)} {rot})', b, count=1, flags=re.M)
    b = re.sub(r'^\t\t\(mirror [xy]\)\n', '', b, flags=re.M)
    if mirror:
        b = re.sub(r'^(\t\t\(at [^)]*\)\n)', lambda m: m.group(1) + f'\t\t(mirror {mirror})\n', b, count=1, flags=re.M)
    b = re.sub(r'^\t\t\(fields_autoplaced yes\)\n', '', b, flags=re.M)

    def fix_prop(m):
        name, body = m.group(1), m.group(0)
        hidden = '(hide yes)' in body
        if name in fields:
            (fx, fy), ang, just = fields[name]
            at = f'(at {mm(fx)} {mm(fy)} {ang})'
            eff = font(just, hidden)
        else:
            at = f'(at {mm(X)} {mm(Y)} 0)'
            eff = font(None, True)
        body = re.sub(r'\(at [^)]*\)', at, body, count=1)
        body = re.sub(r'\(effects(?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)', eff, body, count=1)
        return body
    b = re.sub(r'\(property "([^"]*)"(?:[^()]|\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*\))*\)', fix_prop, b)
    b = re.sub(r'\(instances(?:[^()]|\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*\))*\)',
               f'(instances (project "studer-vca" (path "{path}" (reference "{ref}") (unit {unit}))))', b)
    return b


# ---------------------------------------------------------------- main
def main():
    root_path = os.path.join(HERE, 'studer-vca.kicad_sch')
    root = Sheet(root_path)
    root_uuid = kid(root.root, 'uuid')[1]
    sheet_uuid = {}
    for sh in kids(root.root, 'sheet'):
        f = [p[2] for p in kids(sh, 'property') if p[1] == 'Sheetfile'][0]
        sheet_uuid[f] = kid(sh, 'uuid')[1]

    # every symbol block and library symbol, from all sheets
    blocks, libs, lib_pins, pwr_tpl = {}, {}, {}, {}
    file_uuid = {}
    for f in SHEETS:
        sh = Sheet(os.path.join(HERE, f))
        file_uuid[f] = kid(sh.root, 'uuid')[1]
        ls = kid(sh.root, 'lib_symbols')
        for s in (kids(ls, 'symbol') if ls else []):
            libs[s[1]] = block_span(sh.text, s)
        lib_pins.update(sh.lib)
        for s in sh.symbols:
            txt = block_span(sh.text, s['node'])
            if s['ref'].startswith('#'):
                pwr_tpl.setdefault(s['lib_id'], txt)
            else:
                blocks[(s['ref'], s['unit'])] = (s, txt)
    for s in root.symbols:
        if s['ref'].startswith('#'): pwr_tpl.setdefault(s['lib_id'], block_span(root.text, s['node']))
    ls = kid(root.root, 'lib_symbols')
    for s in kids(ls, 'symbol'): libs.setdefault(s[1], block_span(root.text, s))

    used = set()
    pwr_n = {'#PWR': 100, '#FLG': 100}   # above the root sheet's numbers
    probe = Sheet(os.path.join(HERE, 'c-section.kicad_sch'))  # borrowed for its pin maths
    probe.lib = lib_pins

    outputs = {}
    for f, L in LAYOUT.items():
        ox, oy = L['offset']
        path = f'/{root_uuid}/{sheet_uuid[f]}'
        pins, out_syms, lib_ids = {}, [], set()

        def pin_list(lib_id, unit, x, y, rot, mirror):
            d = dict(lib_id=lib_id, unit=unit, x=x * U, y=y * U, rot=rot, mirror=mirror)
            return [(n, (round(p[0] / 100 / U, 3), round(p[1] / 100 / U, 3)), a) for n, p, a in probe.pins(d)]

        for ref, unit, x, y, rot, mir, side in L['parts']:
            x += ox; y += oy
            if (ref, unit) not in blocks and ref in NEW:
                blocks[(ref, unit)] = (dict(lib_id='Device:C'), new_cap(ref))
            if ref in BUILD:        # built here, so the swap survives a re-run of this script
                lib_id, value, fields, su, pu = BUILD[ref]
                if lib_id not in libs:
                    libs[lib_id], lib_pins[lib_id] = kicad_lib_symbol(lib_id)
                nums = tuple(str(i + 1) for i in range(len(pu)))
                blocks[(ref, unit)] = (dict(lib_id=lib_id),
                                       symbol_block(lib_id, value, ref, fields, su, pu, nums))
            s, txt = blocks[(ref, unit)]
            if ref in RETUNE: txt = set_prop(txt, 'Value', RETUNE[ref])
            txt = repackage(txt, ref)
            if ref in RESOURCE:
                for name, v in zip(RESOURCE_FIELDS, RESOURCE[ref]):
                    txt = set_prop(txt, name, v)
            used.add((ref, unit))
            pl = pin_list(s['lib_id'], unit, x, y, rot, mir)
            for n, p, _ in pl: pins[f'{ref}.{n}'] = p
            (rx, ry), (vx, vy), ang, just = field_spots(s['lib_id'], x, y, rot, mir, side, pl)
            sj = stored_justify(just, rot, mir)
            fields = {'Reference': ((rx, ry), ang, sj), 'Value': ((vx, vy), ang, sj)}
            out_syms.append(place(txt, x, y, rot, mir, path, ref, unit, fields))
            lib_ids.add(s['lib_id'])

        def pt(p):
            if isinstance(p, str): return pins[p]
            return (p[0] + ox, p[1] + oy)

        segs = []
        for poly in L['wires']:
            ps = [pt(p) for p in poly]
            for a, b in zip(ps, ps[1:]):
                if a[0] != b[0] and a[1] != b[1]:
                    raise ValueError(f'{f}: diagonal wire {poly}')
                if a != b: segs.append((a, b))

        # power symbols
        for item in L['power']:
            val, p = item[0], item[1]
            want = item[2] if len(item) > 2 else ('D' if val in ('GND', '-15V') else 'U')
            lib_id = 'power:' + val
            p = pt(p)
            # every power symbol draws upward at rot 0 except GND, which draws down
            up_at_0 = val != 'GND'
            rot = 0 if (want == 'U') == up_at_0 else 180
            key = '#FLG' if val == 'PWR_FLAG' else '#PWR'
            pwr_n[key] += 1
            ref = f'{key}0{pwr_n[key]}'
            txt = pwr_tpl[lib_id]
            txt = re.sub(r'\(uuid "[^"]*"\)', lambda m: f'(uuid "{uid()}")', txt)
            txt = re.sub(r'(\(property "Reference" )"[^"]*"', rf'\1"{ref}"', txt)
            dy = {'+15V': -3.556, '-15V': -3.556, 'GND': 3.81, 'PWR_FLAG': -3.81}[val]
            if rot == 180: dy = -dy
            X, Y = p[0] * U, p[1] * U
            fields = {'Reference': ((X, Y), 0, None), 'Value': ((X, Y + dy), 0, None)}
            t = place(txt, p[0], p[1], rot, None, path, ref, 1, fields)
            out_syms.append(t)
            lib_ids.add(lib_id)
            pins[f'{ref}.1'] = p

        # labels
        lab_txt, lab_pts = [], []
        for name, p, d in L['labels']:
            p = pt(p)
            ang, just = {'R': (0, 'left'), 'L': (180, 'right'), 'U': (90, 'left'), 'D': (270, 'right')}[d]
            lab_pts.append(p)
            if name.startswith('~'):
                lab_txt.append(f'\t(label "{name[1:]}" (at {mm(p[0] * U)} {mm(p[1] * U)} {ang % 180}) '
                               f'{font("left bottom" if ang in (0, 90) else "right bottom")} (uuid "{uid()}"))')
                continue
            lab_txt.append(
                f'\t(global_label "{name}"\n\t\t(shape passive)\n\t\t(at {mm(p[0] * U)} {mm(p[1] * U)} {ang})\n'
                f'\t\t(fields_autoplaced yes)\n\t\t{font(just)}\n\t\t(uuid "{uid()}")\n'
                f'\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {mm(p[0] * U)} {mm(p[1] * U)} 0) '
                f'{font(just, True)})\n\t)')

        # junctions: 3+ connections at a point
        def on_interior(p, a, b):
            return (a[0] == b[0] == p[0] and min(a[1], b[1]) < p[1] < max(a[1], b[1])) or \
                   (a[1] == b[1] == p[1] and min(a[0], b[0]) < p[0] < max(a[0], b[0]))
        pin_pts = list(pins.values())
        cand = {q for s in segs for q in s} | set(pin_pts)
        junc = []
        for p in sorted(cand):
            n = sum((a == p) + (b == p) for a, b in segs) + 2 * sum(on_interior(p, a, b) for a, b in segs)
            n += pin_pts.count(p)
            if n >= 3: junc.append(p)
        # a pin tip inside a wire connects in KiCad: allowed only where the layout says so
        for name, p in pins.items():
            if name[0] != '#' and any(on_interior(p, a, b) for a, b in segs) and name not in L.get('tee_pins', ()):
                raise ValueError(f'{f}: pin {name} lies inside a wire')

        body = []
        body.append('\t(lib_symbols\n' + '\n'.join(libs[l] for l in sorted(lib_ids)) + '\n\t)')
        for p in junc:
            body.append(f'\t(junction (at {mm(p[0] * U)} {mm(p[1] * U)}) (diameter 0) (color 0 0 0 0) (uuid "{uid()}"))')
        for a, b in segs:
            body.append(f'\t(wire (pts (xy {mm(a[0] * U)} {mm(a[1] * U)}) (xy {mm(b[0] * U)} {mm(b[1] * U)})) '
                        f'(stroke (width 0) (type default)) (uuid "{uid()}"))')
        for p in L.get('noconnect', ()):      # 'REF.PIN' of pins deliberately left open
            q = pt(p)
            body.append(f'\t(no_connect (at {mm(q[0] * U)} {mm(q[1] * U)}) (uuid "{uid()}"))')
        body += lab_txt
        body += out_syms
        name, comment = SHEETS[f]
        page = {'a': 2, 'b': 3, 'c': 4, 'd': 5}[f[0]]
        head = (f'(kicad_sch\n\t(version 20260306)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
                f'\t(uuid "{file_uuid[f]}")\n\t(paper "A4")\n'
                f'\t(title_block (title "{TITLE}") (date "2026-09-19") '
                f'(comment 1 "{name.replace(chr(34), chr(92) + chr(34))}") (comment 2 "{comment}"))\n')
        outputs[f] = head + '\n'.join(body) + '\n)\n'
        print(f'{f}: {len(L["parts"])} parts, {len(segs)} wires, {len(junc)} junctions')

    missing = set(blocks) - used
    if missing: raise SystemExit(f'symbols not placed: {sorted(missing)}')
    for f, text in outputs.items():
        open(os.path.join(HERE, f), 'w').write(text)

    # root: sheet names
    t = open(root_path).read()
    for f, (name, _) in SHEETS.items():
        esc = name.replace('"', '\\"')
        t = re.sub(r'(\(property "Sheetname" )"(?:[^"\\]|\\.)*"(\s*\(at [^)]*\)(?:(?!\(property).)*?\(property "Sheetfile" "'
                   + re.escape(f) + '")', lambda m: m.group(1) + f'"{esc}"' + m.group(2), t, flags=re.S)
    if '(title_block' not in t:
        t = t.replace('\t(paper "A4")\n', f'\t(paper "A4")\n\t(title_block (title "{TITLE}") (date "2026-09-19") '
                      '(comment 1 "Edge connector J1 and sheet index"))\n', 1)
    open(root_path, 'w').write(t)


if __name__ == '__main__':
    main()
