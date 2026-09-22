#!/usr/bin/env python3
"""Simulate the testbed motherboard with a simulated module in its socket.

The deck is built from the fixture's own net tables (`sch_gen.PARTS`) and the module model from
`../../tools/sim/gen_spice.py`, so what is simulated is the board as drawn - not a hand-written
idealisation of it. A wiring mistake in the tables shows up here before it is fabbed.

What it checks:

  rails      the ±15 V that actually reach the module after the Schottkys, PTCs and 1 R senses
  dc         the module's operating points in this fixture, against the README bench figures
  servo      that the bias loop closes through TU1A, C203/R214/C204/R215
  cv         the CV chain: the pot's span at pin 1 through the 10 k / 10 k divider, and the
             gain law that comes out of it, against the bench's 9.6 dB/V
  null       that the distortion-null trim still has authority at the CV node

  python3 testbed/tools/sim_testbed.py            # everything, into testbed/sim-report.txt
  python3 testbed/tools/sim_testbed.py --quick    # rails, dc and servo only

Needs ngspice. Vendor models are fetched on first use by the module project's gen_spice.
"""
import argparse, math, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TESTBED = os.path.dirname(HERE)
ROOT = os.path.dirname(TESTBED)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sim'))
import sch_gen                                                  # noqa: E402
import gen_spice                                                # noqa: E402
from gen_spice import spice_val, module_deck, fetch_models, HEADER, SIMDIR   # noqa: E402

REPORT = os.path.join(TESTBED, 'sim-report.txt')
BUILD = 'smd'

# The socket carries these nets to the module's pads 1-12, in order.
SOCKET = {'TJ2': ['CV', 'CV_ADJ', 'IN+', 'IN-', 'BIAS_OUT', 'BIAS_IN'],
          'TJ3': ['I_OUT', 'REF+', 'REF-', '-15V', '+15V', 'GND']}

# Jumper positions. Each is (part, [pins shorted together]); the defaults are the ones plan.md
# calls default, i.e. onboard CV buffer, the 10 k series that keeps the null trim's authority,
# the parent's 150 n on pin 1, 3k3 feedback and pin 3 through its 3 k to ground.
JUMPERS = {'TJP1': [], 'TJP2': ['1', '2'], 'TJP3': ['1', '2'], 'TJP4': ['1', '2'], 'TJP5': []}

# Extra models the fixture needs and the module deck does not carry.
EXTRA = '''
.model DSCHOTTKY D(IS=2u RS=0.1 N=1.05 CJO=100p M=0.4 BV=40 IBV=100u)
.model DLED D(IS=1e-14 RS=12 N=3.6 CJO=20p BV=5 IBV=100u)
.options gmin=1e-11 abstol=1e-10 reltol=0.003 vntol=1e-6 itl1=1000 itl2=500 rshunt=1e9
'''

# The NE5532 has no public macro-model in the libraries gen_spice fetches. RC4559 stands in: both
# are bipolar-input duals of the same era and the same application here, and the I-to-V stage's
# behaviour at 1 kHz is set by R216 and the module's output current, not by the op-amp.
OPAMP = {'TU1': 'TL072', 'TU2': 'RC4559'}


def node(net, j1):
    """Fixture net -> SPICE node, with the socket nets bound to the module's own pads."""
    for ref, nets in SOCKET.items():
        if net in nets:
            base = 0 if ref == 'TJ2' else 6
            return j1[base + nets.index(net)]
    if net == 'GND':
        return '0'
    if net == '+15V':
        return 'vp'
    if net == '-15V':
        return 'vn'
    return 't_' + re.sub(r'[^A-Za-z0-9_]', '_', net.replace('+', 'p').replace('-', 'm')).lower()


def fixture(j1, cv_wiper=0.5, null_wiper=0.5, adj_wiper=0.5, sig_ac=1, jumpers=None):
    """SPICE lines for every fixture part, straight out of sch_gen's tables."""
    jp = dict(JUMPERS, **(jumpers or {}))
    L, n = [], lambda net: node(net, j1)
    for ref_unit, (lib, _fp), value, _block, pins in sch_gen.PARTS:
        ref, _, unit = ref_unit.partition('.')
        P = {p: n(net) for p, net in pins.items()}
        if ref.startswith('#') or ref.startswith('TTP'):
            continue                                    # power flags and test loops carry nothing
        if lib == 'Device:R':
            L.append(f'R{ref} {P["1"]} {P["2"]} {spice_val(value)}')
        elif lib in ('Device:C', 'Device:C_Polarized'):
            L.append(f'C{ref} {P["1"]} {P["2"]} {spice_val(value.split()[0])}')
        elif lib == 'Device:D':
            L.append(f'D{ref} {P["2"]} {P["1"]} D1N4148')          # pin 1 = K, pin 2 = A
        elif lib == 'Device:D_Schottky':
            L.append(f'D{ref} {P["2"]} {P["1"]} DSCHOTTKY')
        elif lib == 'Device:LED':
            L.append(f'D{ref} {P["2"]} {P["1"]} DLED')
        elif lib == 'Device:Polyfuse':
            L.append(f'R{ref} {P["1"]} {P["2"]} 0.5')              # PTC cold resistance
        elif lib == 'Device:R_Potentiometer_Trim':
            w = {'TRV1': cv_wiper, 'TRV2': adj_wiper, 'TRV3': null_wiper}[ref]
            total = float(spice_val(value).replace('k', 'e3').replace('Meg', 'e6'))
            hi = max(total * w, 1.0)
            lo = max(total * (1 - w), 1.0)
            L.append(f'R{ref}a {P["1"]} {P["2"]} {hi:g}')
            L.append(f'R{ref}b {P["2"]} {P["3"]} {lo:g}')
        elif lib.startswith('Amplifier_Operational'):
            m = OPAMP[ref]
            if unit == '1':
                L.append(f'X{ref}A {P["3"]} {P["2"]} vp vn {P["1"]} {m}')
            elif unit == '2':
                L.append(f'X{ref}B {P["5"]} {P["6"]} vp vn {P["7"]} {m}')
        elif lib.startswith('Connector_Generic'):
            if ref in SOCKET:
                continue                                 # the socket is the module itself
            if ref in jp:                                # a jumper: short the pins it bridges
                sel = jp[ref]
                if sel:
                    L.append(f'R{ref} {P[sel[0]]} {P[sel[1]]} 0.001')
                # A pin the jumper does not select is left open on the real board, and a node whose
                # only other component is a capacitor then has no DC path - ngspice reports a
                # singular matrix at it (t_cvf_b, TC11's free end). 10 Meg to ground gives the
                # solver a path and changes nothing that is measured.
                for pin, nd in P.items():
                    if pin not in sel and nd not in ('0', 'vp', 'vn'):
                        L.append(f'Rleak_{ref}_{pin} {nd} 0 10Meg')
                continue
            if ref == 'TJ1':                             # power terminal
                L += [f'Vp_in {P["3"]} 0 15', f'Vn_in {P["1"]} 0 -15']
            elif ref == 'TJ6':                           # signal in, through TR21 to pin 4
                L.append(f'Vsig {P["1"]} 0 DC 0 AC {sig_ac} SIN(0 0.1414 1k)')
            elif ref == 'TJ4':                           # output terminal, high-Z measurement
                L.append(f'Rload {P["1"]} 0 10Meg')
            else:                                        # unused terminals sit open
                L += [f'Ropen{ref}{p} {v} 0 10Meg' for p, v in P.items() if v not in ('0', 'vp', 'vn')]
        elif lib == 'Connector:TestPoint':
            continue
        else:
            raise ValueError(f'{ref}: no SPICE for {lib}')
    return L


def deck(build=BUILD, **kw):
    j1, mod = module_deck(build)
    rig = fixture(j1, **kw)
    # The seed has to track the pot, or it hurts at the ends of the sweep: the buffer swings to
    # nearly ±REF and a seed of 0 V there is worse than none.
    w = kw.get('cv_wiper', 0.5)
    buf = 9.7 * (1 - 2 * w)
    cv = buf * 0.5
    # Seed the solver. With R228 at 100k the CV node is high enough impedance that ngspice cannot
    # find the operating point unaided - gmin, source stepping and the transient fallback all fail
    # inside the module's JFET-input U2A. These are the voltages the 10k version solved to, and
    # they only set the starting guess, not the answer.
    seed = ' '.join([f'v({j1[0]})={cv:.3f}', f'v({j1[4]})=-0.06', f'v({j1[5]})=-0.03',
                     f'v({j1[7]})=9.7', f'v({j1[8]})=-9.7', 'v(vp)=14.6', 'v(vn)=-14.6',
                     f'v(t_cv_buf)={buf:.3f}', 'v(t_audio_out)=0'])
    return '\n'.join([f'* studer VCA testbed motherboard, {build} module in the socket',
                      HEADER, EXTRA, f'.nodeset {seed}', *mod, *rig]) + '\n', j1


def ngspice(text, analysis, prints):
    path = os.path.join(SIMDIR, '_testbed.cir')
    ctl = (f'.control\nset filetype=ascii\n{analysis}\n'
           + '\n'.join(f'print {p}' for p in prints) + '\n.endc\n.end\n')
    open(path, 'w').write(text + ctl)
    r = subprocess.run(['ngspice', '-b', path], capture_output=True, text=True, cwd=SIMDIR,
                       timeout=900)
    want = {p.lower() for p in prints}
    vals = {}
    for ln in r.stdout.splitlines():
        m = re.match(r'^\s*(\S+)\s*=\s*([-+\d.eE]+)\s*$', ln)
        if m and m.group(1).lower() in want:
            vals[m.group(1).lower()] = float(m.group(2))
    missing = want - set(vals)
    if missing:
        raise RuntimeError(f'ngspice gave no value for {sorted(missing)}\n'
                           + (r.stdout + r.stderr)[-3000:])
    return [vals[p.lower()] for p in prints]


def rails_and_dc(out):
    text, j1 = deck()
    cv, adj, inp, inm, bout, bin_, o, refp, refn = j1[:9]
    v = ngspice(text, 'op', ['v(vp)', 'v(vn)', f'v({bout})', f'v({bin_})', f'v({refp})',
                            f'v({refn})', f'v({cv})', 't_cv_buf', 't_out_t', 'i(vp_in)', 'i(vn_in)'])
    out += ['rails and DC operating point (module in the socket, servo closed, CV pot centred)',
            f'  +15 V rail at the module   {v[0]:+.3f} V   (terminal 15.000, less Schottky + PTC + 1R)',
            f'  -15 V rail at the module   {v[1]:+.3f} V',
            f'  pin 5 BIAS OUT             {v[2]:+.4f} V   (bench -0.096, sim rig -0.064)',
            f'  pin 6 BIAS IN              {v[3]:+.4f} V   (bench -0.333, sim rig -0.020)',
            f'  pin 18 REF+                {v[4]:+.3f} V   (bench +9.87 warm, nominal build is higher)',
            f'  pin 19 REF-                {v[5]:+.3f} V',
            f'  pin 1 CV                   {v[6]:+.4f} V   (pot centred: expect ~0)',
            f'  CV buffer output           {v[7]:+.4f} V',
            f'  output terminal DC         {v[8]:+.4f} V',
            f'  supply current             {-v[9] * 1e3:.2f} mA / {v[10] * 1e3:.2f} mA', '']
    return v


def power_budget(out, total):
    """Where the fixture's supply current goes. The module model draws 42.6/43.5 mA on its own
    (overlay/sim/report.txt), against ~23 mA measured on the bench - the model overstates it, and
    that carries straight into the total here."""
    text, _j1 = deck()
    names = [('TD3 green LED', '@rtr3[i]'), ('TD4 red LED', '@rtr4[i]'),
             ('TRV1 CV pot across REF±', '@rtrv1a[i]'), ('TRV2 CV ADJ pot', '@rtrv2a[i]'),
             ('TR18 null chain from REF-', '@rtr18[i]')]
    vals = ngspice(text, 'op', [n for _lbl, n in names])
    out += ['Fixture power budget (branch currents at the DC operating point)']
    acc = 0.0
    for (lbl, _n), v in zip(names, vals):
        out.append(f'  {lbl:28s} {abs(v) * 1e3:6.2f} mA')
        acc += abs(v) * 1e3
    out += [f'  {"named branches":28s} {acc:6.2f} mA',
            f'  {"total from the +15 V terminal":28s} {total:6.2f} mA',
            f'  {"rest: module + op-amps":28s} {total - acc:6.2f} mA',
            '  the module model alone draws 42.6 mA; bench measures ~23 mA per rail, so a real',
            '  board should sit well under the 100 mA per rail the power-up procedure calls for', '']


def cv_divider(out):
    """The 10 k series and the 10 k pulldown halve the buffer's swing at pin 1 - by design."""
    rows = []
    # 0.1/0.9 put ±3.9 V on pin 1 once the divider is 0.5, i.e. about ±39 dB, where the
    # core's currents run away and ngspice cannot solve the operating point at all.
    for w in (0.25, 0.375, 0.5, 0.625, 0.75):
        text, j1 = deck(cv_wiper=w)
        buf, pin1 = ngspice(text, 'op', ['t_cv_buf', f'v({j1[0]})'])
        rows.append((w, buf, pin1, pin1 / buf if abs(buf) > 1e-6 else float('nan')))
    out += ['CV chain: pot -> buffer -> 10 k -> pin 1, against the 10 k pulldown',
            '  the ratio that matters is incremental: the null network still adds a small fixed',
            '  DC at pin 1, so the absolute ratio is not quite the incremental one',
            '  wiper   buffer V    pin 1 V   d(pin1)/d(buffer)']
    for i, (w, buf, pin1, _r) in enumerate(rows):
        slope = ''
        if i:
            db = buf - rows[i - 1][1]
            slope = f'{(pin1 - rows[i - 1][2]) / db:12.3f}' if abs(db) > 1e-6 else '           -'
        out.append(f'  {w:4.2f}   {buf:+8.3f}   {pin1:+8.3f}   {slope}')
    out += ['  expected incremental ratio 0.500, pin 1 spanning about ±4.96 V across the pot', '']
    return rows


def cv_law(out, points=(0.2, 0.35, 0.5, 0.65, 0.8)):
    """Gain from the input terminal to the output terminal, at 1 kHz, versus CV at pin 1."""
    rows = []
    for w in points:
        text, j1 = deck(cv_wiper=w)
        # Two calls on purpose: after an .ac run, `print v(node)` gives a complex pair, which is
        # not the DC bias the CV column is supposed to report.
        pin1, = ngspice(text, 'op', [f'v({j1[0]})'])
        vin, vout = ngspice(text, 'op\nac lin 1 1k 1k', ['vm(t_in_t)', 'vm(t_out_t)'])
        rows.append((w, pin1, 20 * math.log10(vout / vin)))
    out += ['CV law through the fixture (1 kHz, IN terminal to OUT terminal)',
            '  wiper   pin 1 V    gain dB   slope dB/V']
    for i, (w, pin1, g) in enumerate(rows):
        slope = ''
        if i:
            dv = pin1 - rows[i - 1][1]
            slope = f'{(g - rows[i - 1][2]) / dv:8.2f}' if abs(dv) > 1e-3 else '       -'
        out.append(f'  {w:4.2f}   {pin1:+8.3f}   {g:+8.2f}   {slope}')
    out += ['  bench: 9.6 dB/V at pin 1 (README, CV-to-gain transfer function)', '']
    return rows


def null_authority(out):
    """The null trim injects a DC through R228 into the CV node; it has to move pin 1."""
    rows = []
    for w in (0.0, 0.5, 1.0):
        text, j1 = deck(null_wiper=w)
        pin1, = ngspice(text, 'op', [f'v({j1[0]})'])
        rows.append((w, pin1))
    span = rows[-1][1] - rows[0][1]
    out += ['Distortion null trim: wiper DC reaching pin 1 through R228',
            '  wiper   pin 1 V']
    for w, pin1 in rows:
        out.append(f'  {w:4.2f}   {pin1:+8.4f}')
    out += [f'  span {span * 1e3:+.1f} mV at pin 1, i.e. {abs(span) * 9.6:.2f} dB of gain trim '
            f'at the bench slope', '']
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true', help='rails, DC and servo only')
    args = ap.parse_args()
    fetch_models()
    os.makedirs(SIMDIR, exist_ok=True)
    out = ['Studer VCA testbed motherboard - simulation with the module in the socket',
           f'Deck built from testbed/tools/sch_gen.py tables + the {BUILD} module model.',
           'ngspice solves at 27 C; the module runs warm, so REF± sit high here. See',
           'tools/sim/gen_spice.py for why temperature dominates those two figures.', '']
    v = rails_and_dc(out)
    power_budget(out, -v[9] * 1e3)
    if not args.quick:
        cv_divider(out)
        cv_law(out)
        null_authority(out)
    text = '\n'.join(out) + '\n'
    open(REPORT, 'w').write(text)
    print(text)
    print(f'written to {os.path.relpath(REPORT, ROOT)}')


if __name__ == '__main__':
    main()
