"""Generate testbed/studer-vca-testbed.kicad_sch from the net tables below.

The tables *are* the schematic. Every part lists which net each of its pins lands on, and the
generator draws that: symbols laid out block by block, a short stub off every pin, and a net label
on the end of the stub. There are no long wires and no routing to maintain, so the drawing can
never disagree with the netlist — which is the whole point, since the netlist is what the board is
built from.

Run it, then check it:

    python3 testbed/tools/sch_gen.py           # writes the sheet, then verifies itself
    kicad-cli sch erc testbed/studer-vca-testbed.kicad_sch

The self-check exports a netlist with kicad-cli and compares KiCad's own pin grouping against the
tables. A mismatch is a hard failure: the sheet is not written twice, so a bad run leaves the
previous sheet in place.

Fixture designators carry a T prefix (TR1, TC1, TU1) so nothing collides with the parent Dual
Limiter's 200-series references, which README.md's tables use throughout. Where a part reproduces
a parent component, the parent's designator is in the comment beside it.

Layout and reasoning: ../plan.md. Parent schematic: ../../studer_component_1.915.700_info.pdf p.3.
"""
import os, re, subprocess, sys, uuid
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TESTBED = os.path.dirname(HERE)
ROOT = os.path.dirname(TESTBED)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from sch_model import Sheet, kid, kids, parse                                    # noqa: E402
import kicad_net                                               # noqa: E402

SCH = os.path.join(TESTBED, 'studer-vca-testbed.kicad_sch')
PRO = os.path.join(TESTBED, 'studer-vca-testbed.kicad_pro')
KICAD_SYMS = '/usr/share/kicad/symbols'
TITLE = 'Studer VCA testbed motherboard'
PROJECT = 'studer-vca-testbed'
NS = uuid.UUID('1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed')         # fixed, so re-runs are identical

# ---------------------------------------------------------------- part libraries
R = ('Device:R', 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal')
C_DISC = ('Device:C', 'Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm')
C_FILM = ('Device:C', 'Capacitor_THT:C_Rect_L7.2mm_W3.5mm_P5.00mm')
# 10 u film does not come in the 13 x 5 mm, 10 mm-pitch body this once assumed: WIMA's smallest
# 63 V MKS 4 10 u is MKS4C051004J, 18 x 9 x 16 mm on a 15 mm pitch
C_FILM_BIG = ('Device:C', 'Capacitor_THT:C_Rect_L18.0mm_W9.0mm_P15.00mm_FKS3_FKP3')
C_EL = ('Device:C_Polarized', 'Capacitor_THT:CP_Radial_D6.3mm_P2.50mm')
C_BP = ('Device:C', 'Capacitor_THT:CP_Radial_D8.0mm_P3.50mm')
DIODE = ('Device:D', 'Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal')
SCHOTTKY = ('Device:D_Schottky', 'Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal')
LED = ('Device:LED', 'LED_THT:LED_D3.0mm')
PTC = ('Device:Polyfuse', 'Fuse:Fuse_Bourns_MF-RG300')
POT = ('Device:R_Potentiometer_Trim', 'Potentiometer_THT:Potentiometer_Bourns_3296W_Vertical')
TP = ('Connector:TestPoint', 'TestPoint:TestPoint_Loop_D2.50mm_Drill1.0mm')
HDR2 = ('Connector_Generic:Conn_01x02', 'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical')
HDR3 = ('Connector_Generic:Conn_01x03', 'Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical')
# The module carries the pins (plain 2.54 mm header, soldered through its pads pointing down),
# so the fixture carries the sockets: a PinSocket footprint, not a PinHeader one.
SOCK6 = ('Connector_Generic:Conn_01x06', 'Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical')
TB2 = ('Connector_Generic:Conn_01x02',
       'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal')
TB3 = ('Connector_Generic:Conn_01x03',
       'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal')
TL072 = ('Amplifier_Operational:TL072', 'Package_DIP:DIP-8_W7.62mm')
NE5532 = ('Amplifier_Operational:NE5532', 'Package_DIP:DIP-8_W7.62mm')
FLAG = ('power:PWR_FLAG', '')

# Diode symbols number pin 1 = K (cathode), pin 2 = A (anode). Potentiometers: 1 and 3 are the
# ends, 2 is the wiper.

# ---------------------------------------------------------------- the design
# (ref, part, value, block, {pin: net})   unit given as ref+'.'+unit for multi-unit symbols.
PARTS = [
    # ---- power in, protection, rail sense, decoupling
    ('TJ1', TB3, 'PWR', 'power', {'1': 'N15_IN', '2': 'GND', '3': 'P15_IN'}),
    ('TD1', SCHOTTKY, '1N5819', 'power', {'2': 'P15_IN', '1': 'P15_A'}),     # anode to the supply
    ('TD2', SCHOTTKY, '1N5819', 'power', {'1': 'N15_IN', '2': 'N15_A'}),     # cathode to the supply
    ('TF1', PTC, '100mA', 'power', {'1': 'P15_A', '2': 'P15_B'}),
    ('TF2', PTC, '100mA', 'power', {'1': 'N15_A', '2': 'N15_B'}),
    ('TR1', R, '1R 1%', 'power', {'1': 'P15_B', '2': '+15V'}),               # rail current sense
    ('TR2', R, '1R 1%', 'power', {'1': 'N15_B', '2': '-15V'}),
    ('TC1', C_EL, '47u 25V', 'power', {'1': '+15V', '2': 'GND'}),
    ('TC2', C_EL, '47u 25V', 'power', {'1': 'GND', '2': '-15V'}),
    ('TD3', LED, 'green', 'power', {'2': 'LED_P', '1': 'GND'}),
    ('TR3', R, '2k2', 'power', {'1': '+15V', '2': 'LED_P'}),
    ('TD4', LED, 'red', 'power', {'2': 'GND', '1': 'LED_N'}),
    ('TR4', R, '2k2', 'power', {'1': 'LED_N', '2': '-15V'}),
    ('TC3', C_DISC, '100n', 'power', {'1': '+15V', '2': 'GND'}),             # TU1 rails
    ('TC4', C_DISC, '100n', 'power', {'1': 'GND', '2': '-15V'}),
    ('TC5', C_DISC, '100n', 'power', {'1': '+15V', '2': 'GND'}),             # TU2 rails
    ('TC6', C_DISC, '100n', 'power', {'1': 'GND', '2': '-15V'}),
    ('TU1.3', TL072, 'TL072', 'power', {'8': '+15V', '4': '-15V'}),
    ('TU2.3', NE5532, 'NE5532', 'power', {'8': '+15V', '4': '-15V'}),
    ('#FLG1', FLAG, 'PWR_FLAG', 'power', {'1': '+15V'}),
    ('#FLG2', FLAG, 'PWR_FLAG', 'power', {'1': '-15V'}),
    ('#FLG3', FLAG, 'PWR_FLAG', 'power', {'1': 'GND'}),

    # ---- the module socket: two 6-way strips at the fitted-pad positions
    ('TJ2', SOCK6, 'VCA 1-6', 'socket',
     {'1': 'CV', '2': 'CV_ADJ', '3': 'IN+', '4': 'IN-', '5': 'BIAS_OUT', '6': 'BIAS_IN'}),
    ('TJ3', SOCK6, 'VCA 17-22', 'socket',
     {'1': 'I_OUT', '2': 'REF+', '3': 'REF-', '4': '-15V', '5': '+15V', '6': 'GND'}),

    # ---- bias servo, pin 5 -> pin 6 (parent C203 R211 R213 R212 D201 R214 C204 R215)
    ('TC7', C_FILM_BIG, '10u film', 'servo', {'1': 'BIAS_OUT', '2': 'SRV_IN'}),      # C203
    ('TR5', R, '10k', 'servo', {'1': 'SRV_IN', '2': 'GND'}),                         # R211
    ('TU1.1', TL072, 'TL072', 'servo', {'3': 'SRV_IN', '2': 'SRV_FB', '1': 'SRV_OUT'}),
    ('TR6', R, '10k', 'servo', {'1': 'SRV_FB', '2': 'GND'}),                         # R213
    ('TR7', R, '33k', 'servo', {'1': 'SRV_OUT', '2': 'SRV_FB'}),                     # R212, gain 4.3
    ('TD5', DIODE, '1N4148', 'servo', {'1': 'SRV_OUT', '2': 'SRV_D'}),               # D201, K at the op-amp
    ('TR8', R, '4k7', 'servo', {'1': 'SRV_D', '2': 'BIAS_IN'}),                      # R214, attack 4.7 ms
    ('TC8', C_FILM, '1u film', 'servo', {'1': 'BIAS_IN', '2': 'GND'}),               # C204
    ('TR9', R, '680k', 'servo', {'1': 'BIAS_IN', '2': 'GND'}),                       # R215, recovery 680 ms

    # ---- I-to-V on pin 17 (parent R216 C205), JP_RF parallels 33k for the bench rig's 3k0
    ('TU2.1', NE5532, 'NE5532', 'iv', {'2': 'I_OUT', '3': 'GND', '1': 'AUDIO_OUT'}),
    ('TR10', R, '3k3', 'iv', {'1': 'I_OUT', '2': 'AUDIO_OUT'}),                      # R216
    ('TC9', C_DISC, '150p C0G', 'iv', {'1': 'I_OUT', '2': 'AUDIO_OUT'}),                 # C205
    ('TR11', R, '33k', 'iv', {'1': 'I_OUT', '2': 'RF_ALT'}),
    ('TJP1', HDR2, 'JP_RF', 'iv', {'1': 'RF_ALT', '2': 'AUDIO_OUT'}),
    ('TR12', R, '47R', 'iv', {'1': 'AUDIO_OUT', '2': 'OUT_T'}),
    ('TJ4', TB2, 'OUT', 'iv', {'1': 'OUT_T', '2': 'GND'}),
    # The spare NE5532 section is parked as a grounded follower, not used as an output buffer:
    # every extra active stage in the measurement chain shows up in the THD and noise figures,
    # and the parent drives its output straight off the I-to-V converter.
    ('TU2.2', NE5532, 'NE5532', 'iv', {'5': 'GND', '6': 'SPARE', '7': 'SPARE'}),

    # ---- CV: pot across the module's own references, buffer, series R, pulldown, filter
    ('TRV1', POT, '10k', 'cv', {'1': 'REF+', '2': 'CV_SET', '3': 'REF-'}),
    ('TU1.2', TL072, 'TL072', 'cv', {'5': 'CV_SET', '6': 'CV_BUF', '7': 'CV_BUF'}),
    ('TJP2', HDR3, 'JP_CV', 'cv', {'1': 'CV_BUF', '2': 'CV_SRC', '3': 'CV_EXT'}),
    ('TJ5', TB2, 'CV EXT', 'cv', {'1': 'CV_EXT', '2': 'GND'}),
    ('TR13', R, '10k', 'cv', {'1': 'CV_SRC', '2': 'CVR_A'}),      # parent-like node Z, null active
    ('TR14', R, '1k', 'cv', {'1': 'CV_SRC', '2': 'CVR_B'}),       # stiff, bench sessions 1-6
    ('TJP3', HDR3, 'JP_CVR', 'cv', {'1': 'CVR_A', '2': 'CV', '3': 'CVR_B'}),
    ('TR15', R, '10k', 'cv', {'1': 'CV', '2': 'GND'}),            # hardwired pulldown - see plan.md
    ('TC10', C_DISC, '150n', 'cv', {'1': 'CVF_A', '2': 'GND'}),   # parent C209
    ('TC11', C_FILM, '1u film', 'cv', {'1': 'CVF_B', '2': 'GND'}),
    ('TJP4', HDR3, 'JP_CVF', 'cv', {'1': 'CVF_A', '2': 'CV', '3': 'CVF_B'}),

    # ---- CV ADJ trim on pin 2 (parent R230 100k, R229 330k)
    ('TRV2', POT, '100k', 'cvadj', {'1': 'REF+', '2': 'CVADJ_W', '3': 'REF-'}),
    ('TR16', R, '330k', 'cvadj', {'1': 'CVADJ_W', '2': 'CV_ADJ'}),

    # ---- distortion null (parent C208 R227 R228 R231 R232 R233), injects into the CV node
    ('TC12', C_BP, '100u BP', 'null', {'1': 'AUDIO_OUT', '2': 'NULL_A'}),            # C208
    ('TR17', R, '10k', 'null', {'1': 'NULL_A', '2': 'CV'}),                          # R227
    ('TR18', R, '22k', 'null', {'1': 'REF-', '2': 'NULL_TOP'}),                      # R231
    ('TRV3', POT, '10k', 'null', {'1': 'NULL_TOP', '2': 'NULL_W', '3': 'NULL_BOT'}), # R232
    ('TR19', R, '680R', 'null', {'1': 'NULL_BOT', '2': 'GND'}),                      # R233
    # R228 is 100k here, not the parent's 10k. Simulation (sim_testbed.py) showed the parent
    # value puts a third 10k on the CV node from the wiper's low impedance: the buffer's share of
    # pin 1 drops to 0.373, the pot's centre sits at -0.43 V instead of 0, and the trim's span
    # reaches 653 mV at pin 1 - 6.3 dB of gain, so trimming distortion moves the level it is being
    # measured at. At 100k the node is 10k||10k again, the divider is 0.5, and the trim spans about
    # 1.3 dB. The audio feedforward through R227/C208 is untouched.
    ('TR20', R, '100k', 'null', {'1': 'NULL_W', '2': 'CV'}),                         # R228

    # ---- signal input. JP_P3 open = pin 3 through 3k to ground (the Dual Limiter case);
    #      1-2 shorts that 3k to ground; 2-3 brings pin 3 out for differential drive.
    ('TJ6', TB2, 'IN', 'input', {'1': 'IN_T', '2': 'GND'}),
    ('TR21', R, '3k', 'input', {'1': 'IN_T', '2': 'IN-'}),
    ('TR22', R, '3k', 'input', {'1': 'IN+', '2': 'GND'}),
    ('TJP5', HDR3, 'JP_P3', 'input', {'1': 'GND', '2': 'IN+', '3': 'IN2_T'}),
    ('TJ7', TB2, 'IN+', 'input', {'1': 'IN2_T', '2': 'GND'}),
]

# Test loops. Every module pin, both ends of each rail-sense resistor, and the two op-amp outputs.
TESTPOINTS = ['CV', 'CV_ADJ', 'IN+', 'IN-', 'BIAS_OUT', 'BIAS_IN', 'I_OUT', 'REF+', 'REF-',
              'SRV_OUT', 'AUDIO_OUT', 'P15_B', '+15V', 'N15_B', '-15V', 'GND', 'GND']
for i, net in enumerate(TESTPOINTS, 1):
    PARTS.append((f'TTP{i}', TP, net, 'test', {'1': net}))

BLOCKS = [('power', 'Power in, protection, rail sense, decoupling'),
          ('socket', 'Module socket (pads 1-6, 17-22)'),
          ('servo', 'Bias servo, pin 5 to pin 6'),
          ('iv', 'I-to-V converter on pin 17'),
          ('cv', 'CV source, series R, pulldown, filter'),
          ('cvadj', 'CV ADJ trim'),
          ('null', 'Distortion null'),
          ('input', 'Signal input'),
          ('test', 'Test loops')]

COLS, X0, Y0, DX, DY = 14, 30.48, 40.64, 25.4, 33.02      # A2, laid out block by block


# ---------------------------------------------------------------- emit
def uid(*parts):
    return str(uuid.uuid5(NS, '/'.join(map(str, parts))))


def mm(v):
    return f'{round(v, 4):g}'


def font(just=None, hide=False):
    j = f' (justify {just})' if just else ''
    h = ' (hide yes)' if hide else ''
    return f'(effects (font (size 1.27 1.27)){j}{h})'


def raw_symbol(lib, name):
    """The '\\t(symbol "NAME" ...)' block as it stands in KiCad's .kicad_sym."""
    text = open(os.path.join(KICAD_SYMS, lib + '.kicad_sym')).read()
    i = text.find(f'\t(symbol "{name}"\n')
    if i < 0:
        raise SystemExit(f'{lib}:{name}: not in {KICAD_SYMS}')
    j = text.find('\n\t(symbol "', i + 4)
    return text[i:j if j > 0 else text.rindex('\n)')].rstrip()


def lib_symbol(lib_id):
    """KiCad's own library symbol, indented for a sheet's lib_symbols block.

    A derived symbol (TL072 and NE5532 both `extends LM2904`) carries properties but no pins, and
    a schematic's lib_symbols has to be self-contained — so the parent's body is pulled in and its
    unit sub-symbols renamed, which is what KiCad itself writes when it saves such a sheet.
    """
    lib, name = lib_id.split(':')
    block = raw_symbol(lib, name)
    node = parse(block)
    ext = kid(node, 'extends')
    if ext:
        parent = raw_symbol(lib, ext[1])
        pnode = parse(parent)
        keep = [parent[c.start:c.end] for c in pnode
                if isinstance(c, list) and c[0] not in ('property', 'extends')]
        props = [block[c.start:c.end] for c in kids(node, 'property')]
        body = '\n'.join('\t\t' + b for b in props + keep)
        block = f'\t(symbol "{name}"\n{body}\n\t)'.replace(f'"{ext[1]}_', f'"{name}_')
    block = block.replace(f'\t(symbol "{name}"\n', f'\t(symbol "{lib_id}"\n', 1)
    return '\n'.join('\t' + l if l else l for l in block.rstrip().split('\n'))


# Orderable part numbers, where the value alone would let the wrong part be bought. They land in
# the MPN field, which jlc_bom.py carries into bom_manual.csv and kit.csv.
MPN = {
    'TC7': 'WIMA MKS4C051004J',        # 10 u 63 V PET, 15 mm pitch
    'TF1': 'Bourns MF-R010',           # 0.10 A hold / 0.20 A trip, 60 V, 5.1 mm pitch: the
    'TF2': 'Bourns MF-R010',           # MF-RG300 footprint is only the lead pattern, not the part
}


def symbol(ref, unit, lib_id, value, fp, x, y, pins, sheet_uuid):
    """One placed symbol. Reference above the body, value below, everything else hidden."""
    def prop(name, v, dx, dy, hide):
        return (f'\t\t(property "{name}" "{v}"\n\t\t\t(at {mm(x + dx)} {mm(y + dy)} 0)\n'
                f'\t\t\t{font(None, hide)}\n\t\t)')
    body = [prop('Reference', ref, 0, -8.89, False), prop('Value', value, 0, 8.89, False),
            prop('Footprint', fp, 0, 0, True), prop('Datasheet', '', 0, 0, True),
            prop('Description', '', 0, 0, True)]
    if ref in MPN: body.append(prop('MPN', MPN[ref], 0, 0, True))
    pinblocks = ''.join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{uid(ref, unit, "pin", n)}")\n\t\t)\n'
                        for n in pins)
    return ('\t(symbol\n'
            f'\t\t(lib_id "{lib_id}")\n\t\t(at {mm(x)} {mm(y)} 0)\n\t\t(unit {unit})\n'
            '\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n'
            '\t\t(in_pos_files yes)\n\t\t(dnp no)\n'
            f'\t\t(uuid "{uid(ref, unit)}")\n' + '\n'.join(body) + '\n' + pinblocks +
            f'\t\t(instances (project "{PROJECT}" (path "/{sheet_uuid}" '
            f'(reference "{ref}") (unit {unit}))))\n\t)')


def placements():
    """-> [(ref, unit, lib_id, value, fp, x, y, pins, block)] laid out block by block."""
    out, row = [], 0
    for block, _ in BLOCKS:
        col = 0
        for ref_unit, (lib_id, fp), value, b, pins in PARTS:
            if b != block:
                continue
            ref, _, u = ref_unit.partition('.')
            out.append((ref, int(u or 1), lib_id, value, fp,
                        X0 + col * DX, Y0 + row * DY, pins, block))
            col += 1
            if col == COLS:
                col, row = 0, row + 1
        row += 1
    return out


def sheet_text(sheet_uuid, placed, extras=''):
    libs = sorted({p[2] for p in placed})
    head = (f'(kicad_sch\n\t(version 20260306)\n\t(generator "eeschema")\n'
            f'\t(generator_version "10.0")\n\t(uuid "{sheet_uuid}")\n\t(paper "A2")\n'
            f'\t(title_block (title "{TITLE}") (date "2026-09-22") '
            f'(comment 1 "Generated by testbed/tools/sch_gen.py - edit the tables, not the sheet")'
            f' (comment 2 "Net labels carry the connectivity; there are no drawn wires"))\n')
    syms = [symbol(r, u, lid, v, fp, x, y, pins, sheet_uuid)
            for r, u, lid, v, fp, x, y, pins, _ in placed]
    return (head + '\t(lib_symbols\n' + '\n'.join(lib_symbol(l) for l in libs) + '\n\t)\n'
            + extras + '\n'.join(syms) + '\n)\n')


STUB = 2.54      # 5.08 reaches a neighbouring part's stub at this pitch and shorts the two
DELTA = {0: (STUB, 0), 90: (0, STUB), 180: (-STUB, 0), 270: (0, -STUB)}
LABEL_ANGLE = {0: 0, 90: 270, 180: 180, 270: 90}
JUSTIFY = {0: 'left bottom', 90: 'left bottom', 180: 'right bottom', 270: 'right bottom'}


def main():
    sheet_uuid = uid('sheet')
    placed = placements()
    tmp = SCH.replace('.kicad_sch', '.new.kicad_sch')   # kicad-cli insists on the extension

    # Pass 1: symbols only, so sch_model can tell us where every pin tip actually landed.
    open(tmp, 'w').write(sheet_text(sheet_uuid, placed))
    sh = Sheet(tmp)
    tips = {}
    for s, (ref, unit, *_rest) in zip(sh.symbols, placed):
        for num, (kx, ky), ang in sh.pins(s):
            tips[(ref, unit, num)] = (kx / 100.0, ky / 100.0, ang)

    # Pass 2: a stub and a net label off each pin. No wires between parts: the labels are the
    # connectivity, so the drawing cannot drift from the tables.
    body = []
    for ref, unit, lib_id, value, fp, x, y, pins, block in placed:
        for num, net in pins.items():
            px, py, ang = tips[(ref, unit, num)]
            dx, dy = DELTA[ang]
            lx, ly = px + dx, py + dy
            body.append(f'\t(wire (pts (xy {mm(px)} {mm(py)}) (xy {mm(lx)} {mm(ly)})) '
                        f'(stroke (width 0) (type default)) (uuid "{uid(ref, unit, "wire", num)}"))')
            body.append(f'\t(label "{net}"\n\t\t(at {mm(lx)} {mm(ly)} {LABEL_ANGLE[ang]})\n'
                        f'\t\t{font(JUSTIFY[ang])}\n\t\t(uuid "{uid(ref, unit, "label", num)}")\n\t)')
    for i, (block, caption) in enumerate(BLOCKS):
        ys = [p[6] for p in placed if p[8] == block]
        body.append(f'\t(text "{caption}"\n\t\t(at {mm(X0 - 12.7)} {mm(min(ys) - 22.86)} 0)\n'
                    f'\t\t(effects (font (size 2 2) (bold yes)) (justify left bottom))\n'
                    f'\t\t(uuid "{uid("caption", i)}")\n\t)')
    open(tmp, 'w').write(sheet_text(sheet_uuid, placed, '\n'.join(body) + '\n'))
    verify(placed, tmp)
    os.replace(tmp, SCH)

    if not os.path.exists(PRO):
        open(PRO, 'w').write('{\n  "board": {},\n  "meta": {"filename": "'
                             + PROJECT + '.kicad_pro", "version": 1},\n  "sheets": [],\n'
                             '  "text_variables": {}\n}\n')
    print(f'{os.path.relpath(SCH, ROOT)}: {len({p[0] for p in placed})} parts, '
          f'{len(placed)} symbols, {len({n for p in placed for n in p[7].values()})} nets')


def verify(placed, path):
    """Compare KiCad's own netlist against the tables. Any difference is fatal."""
    out = os.path.join('/tmp', PROJECT + '.net')
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr',
                    '-o', out, path], check=True, capture_output=True)
    _comps, nets = kicad_net.netlist(out, alias=False)
    # A flat sheet's net names come back as '/NAME', and power flags are not netlist components.
    theirs = defaultdict(set)
    for name, nodes in nets.items():
        for ref, pin, _fn in nodes:
            if not ref.startswith('#'):
                theirs[name.lstrip('/')].add((ref, pin))
    ours = defaultdict(set)
    for ref, unit, _lid, _v, _fp, _x, _y, pins, _b in placed:
        for num, net in pins.items():
            if not ref.startswith('#'):
                ours[net].add((ref, num))
    bad = []
    for net, group in ours.items():
        match = [n for n, g in theirs.items() if g == group]
        if not match:
            near = max(theirs.items(), key=lambda kv: len(kv[1] & group), default=('', set()))
            bad.append(f'{net}: expected {sorted(group)}, KiCad has {near[0]} = {sorted(near[1])}')
    extra = [n for n, g in theirs.items() if g and g not in ours.values()]
    if bad or extra:
        raise SystemExit('netlist does not match the tables:\n  ' + '\n  '.join(bad + extra))
    print(f'verified: {len(ours)} nets match kicad-cli\'s netlist exactly')


if __name__ == '__main__':
    main()
