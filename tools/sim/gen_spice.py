#!/usr/bin/env python3
"""Build ngspice decks of the module from the KiCad schematic, in two builds:

Temperature matters more than anything else here: REF+- moves ~39 mV/degC (0.4 %/degC), because
the Q12/Q13 current source is Vbe-referenced and nothing compensates it. ngspice solves at 27 degC
by default, while the module self-heats to roughly 45-50 degC (0.7 W in a small potted package) -
which is the whole of what used to look like a reference discrepancy. Add `.options temp=45` to
compare against a warm module; the bench figures in docs/ were taken warm.


Both builds are the *current* schematic. They differ only in the models listed below - every deck
is built from the one netlist, so U4 is the CJ431 shunt reference in all of them (see HEADER).
`orig` is therefore "the original semiconductors on today's reference circuit", not the original
module: it does not reproduce the TO-92 78L62 series regulator, and no deck here does. Reading a
difference between `orig` and `smd` as original-vs-reproduction overstates it by that much.

  orig  - original parts: BC337-40/BC327-40, RC4559, TL072, R9 = 21.5M
  smd   - SMD build as assigned: core pairs and the Q1/Q3 + Q2 bias replica on BCM56DS /
          BCM53DS, Nexperia's own subcircuit models (docs/design.md, *Core bias is a replica* and
          *The core becomes BCM56DS*), Q12/Q13 BC817-40, NJM4580 (RC4559 macro-model, none
          public), TL072, R9 = 22M. C3 is 1 nF in every build: it is on the schematic.
  opa   - smd build with U2 = OPA1642, everything else as drawn. Matches the
          TL072 build at every CV; see docs/reconstruction.md, open question 4. Its op point must be
          read from a settled transient: ngspice cannot solve the DC operating
          point with TI's OPA164x macro-model in U2B (gmin/source stepping all
          fail, and the transient-op fallback stops long before R9*C2 = 0.22 s
          and the servo's 10u/1u have settled, which looks like a dead CV law).

around the bench-1–6 rig (docs/bench-original.md): +-15 V, pin 3 -> 3k -> GND, pin 4 -> 3k -> source,
pin 1 = CV source with 10k pulldown, pin 2 -> 10k -> GND, pin 17 -> inverting
I-to-V (3k || 150p), bias servo on pins 5/6 (C203 10u, 4.3x TL072, 1N4148,
R214 4.7k, C204 1u, R215 680k).

Models are fetched on first use into overlay/sim/models (vendor files, not
committed): Philips BJT models from the KiCad community SPICE library and
TI's RC4559/TL072/OPA164x macro-models.
"""
import os, re, subprocess, sys, tempfile, urllib.request
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from kicad_net import netlist, load_alias

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SIMDIR = os.path.join(HERE, 'overlay', 'sim')
MODELS = os.path.join(SIMDIR, 'models')
KSL = 'https://raw.githubusercontent.com/kicad-spice-library/KiCad-Spice-Library/master/Models'
FETCH = {
    'BJT.lib': f'{KSL}/Transistor/BJT/BJT.lib',
    'rc4559.mod': f'{KSL}/Manufacturer/Texas%20Instruments/rc4559.mod',
    'tl072.mod': f'{KSL}/Manufacturer/Texas%20Instruments/tl072.mod',
    'opa1642.zip': 'https://www.ti.com/lit/zip/sbom627',
    # Nexperia's own models of the matched pairs: subcircuits (split-area transistor, quasi-
    # saturation resistor, B-C diode), so their instances are X lines - see SUBCKT
    'BCM56DS.txt': 'https://assets.nexperia.com/documents/spice-model/BCM56DS.txt',
    'BCM53DS.txt': 'https://assets.nexperia.com/documents/spice-model/BCM53DS.txt',
}
SUBCKT = {'BCM56DS', 'BCM53DS'}        # models that are .SUBCKT C B E, not .model
# core rows (user, from the potted module): Q4/Q8 BC337, Q5/Q9 BC327, Q6/Q10 BC337, Q7/Q11 BC327
ORIG_Q = {'Q1': 'BC337-40', 'Q2': 'BC327-40', 'Q3': 'BC337-40', 'Q4': 'BC337-40', 'Q5': 'BC327-40',
          'Q6': 'BC337-40', 'Q7': 'BC327-40', 'Q8': 'BC337-40', 'Q9': 'BC327-40', 'Q10': 'BC337-40',
          'Q11': 'BC327-40', 'Q12': 'BC337-40', 'Q13': 'BC337-40'}
BUILDS = {
    'orig': dict(q=lambda orig, val: ORIG_Q[orig],
                 opamp={'U1': 'RC4559', 'U2': 'TL072', 'U3': 'RC4559'}, r9='21.5M'),
    'smd': dict(q=lambda orig, val: {'BC817-40': 'BC817-40', 'BC807-40': 'BC807-40',
                                     'BCM56DS': 'BCM56DS', 'BCM53DS': 'BCM53DS'}[val],
                opamp={'U1': 'RC4559', 'U2': 'TL072', 'U3': 'RC4559'}, r9='22M'),
}
BUILDS['opa'] = dict(BUILDS['smd'], opamp={'U1': 'RC4559', 'U2': 'OPA164x', 'U3': 'RC4559'})


def fetch_models():
    os.makedirs(MODELS, exist_ok=True)
    for f, url in FETCH.items():
        p = os.path.join(MODELS, f)
        if not os.path.exists(p):
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            open(p, 'wb').write(urllib.request.urlopen(req, timeout=60).read())
    if not os.path.exists(os.path.join(MODELS, 'OPA164x.LIB')):
        import zipfile
        with zipfile.ZipFile(os.path.join(MODELS, 'opa1642.zip')) as z:
            open(os.path.join(MODELS, 'OPA164x.LIB'), 'wb').write(z.read('OPA164x.LIB'))
    # only the models used, so ngspice doesn't parse 300 kB of BJTs
    want = {'BC337-40', 'BC327-40', 'BC817-40', 'BC807-40', 'BC847B', 'BC857B'}
    out, keep = [], False
    for ln in open(os.path.join(MODELS, 'BJT.lib'), errors='replace'):
        m = re.match(r'\.model\s+(\S+)', ln, re.I)
        if m: keep = m.group(1) in want
        elif not ln.startswith('+'): keep = False
        if keep: out.append(ln)
    open(os.path.join(MODELS, 'bjt_used.lib'), 'w').writelines(out)
    open(os.path.join(SIMDIR, '.spiceinit'), 'w').write('set ngbehavior=psa\n')


def spice_val(v):
    v = v.split()[0].replace('Ω', '')
    m = re.match(r'^([\d.]+)([RkKMmunp]?)(F|)$', v) or re.match(r'^([\d.]+)([RkKMmunp])([\d]*)$', v)
    if not m: raise ValueError(v)
    num, suf = m.group(1), m.group(2)
    if len(m.groups()) == 3 and m.group(3) and m.group(3).isdigit():   # 4k7 style
        num = f'{num}.{m.group(3)}'
    mult = {'R': '', '': '', 'k': 'k', 'K': 'k', 'M': 'Meg', 'm': 'm', 'u': 'u', 'n': 'n', 'p': 'p'}[suf]
    return num + mult


def export_netlist():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out,
                        os.path.join(HERE, 'studer-vca.kicad_sch')], check=True, capture_output=True)
        comps, nets = netlist(out, alias=False)
    return comps, nets


def node_name(n):
    n = n.strip('/').replace(' ', '_')
    if n in ('GND', '+15V', '-15V'): return {'GND': '0', '+15V': 'vp', '-15V': 'vn'}[n]
    n = n.replace('+', 'p').replace('-', 'm')
    return 'n_' + re.sub(r'[^A-Za-z0-9_]', '_', n).lower()


def module_deck(build):
    """Subcircuit lines for the module; ports = J1 pins 1..12."""
    comps, nets = export_netlist()
    alias = load_alias()
    B = BUILDS[build]
    pins = defaultdict(dict)   # ref -> {pin: (node, function)}
    for name, nodes in nets.items():
        nn = node_name(name)
        for r, p, f in nodes: pins[r][p] = (nn, f or '')
    L = []
    j1 = [pins['J1'][str(i)][0] for i in range(1, 13)]
    for ref in sorted(pins, key=lambda r: (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0))):
        if ref.startswith('#') or ref == 'J1': continue
        c = comps[ref]; val = c['value']; P = pins[ref]
        if ref[0] in 'RC':
            v = B['r9'] if ref == 'R9' else (B.get('c3') if ref == 'C3' and B.get('c3') else val)
            L.append(f'{ref} {P["1"][0]} {P["2"][0]} {spice_val(v)}')
        elif ref.startswith('Q'):
            # group pins by unit via function names (C/B/E or C1/B1/E1, C2/B2/E2)
            units = defaultdict(dict)
            for p, (n, f) in P.items():
                m = re.match(r'([CBE])(\d?)', f); units[m.group(2)][m.group(1)] = (n, p)
            for u, t in units.items():
                if all(n.startswith('n_unconnected') for n, _p in t.values()):
                    continue            # an unused half of a dual (Q2 unit B): nothing to simulate
                orig = alias.get((ref, t['C'][1]), (ref, t['C'][1]))[0]
                model = B['q'](orig, val)
                x = 'X' if model in SUBCKT else ''
                L.append(f'{x}Q{orig}_{ref}{u} {t["C"][0]} {t["B"][0]} {t["E"][0]} {model}')
        elif ref in ('U1', 'U2', 'U3'):
            m = B['opamp'][ref]; n = lambda p: P[p][0]
            L.append(f'X{ref}A {n("3")} {n("2")} {n("8")} {n("4")} {n("1")} {m}')
            L.append(f'X{ref}B {n("5")} {n("6")} {n("8")} {n("4")} {n("7")} {m}')
        elif ref == 'U4':
            fn = {f.split('_')[0]: n for n, f in P.values()}
            L.append(f'XU4 {fn["K"]} {fn["A"]} {fn["REF"]} TL431')
        else:
            raise ValueError(ref)
    return j1, L


HEADER = f'''.include {MODELS}/bjt_used.lib
.include {MODELS}/BCM56DS.txt
.include {MODELS}/BCM53DS.txt
.include {MODELS}/rc4559.mod
.include {MODELS}/tl072.mod
.include {MODELS}/OPA164x.LIB
.model D1N4148 D(IS=2.52n RS=0.568 N=1.752 CJO=4p M=0.4 TT=20n BV=100 IBV=100u)
* U4 is a TL431-class shunt reference (CJ431, SOT-23) replacing the original TO-92 78L62 series
* regulator. The cathode sinks whatever current holds V(REF,A) at 2.495 V, so the reference is
* set by R51/R47 instead of by the part number: V(K,A) = 2.495 (1 + R51/R47) + Iref*R51.
* An exponential output stage - the real part is an error amp into an open-collector NPN - keeps
* the model smooth and one-quadrant, so it cannot source current and never fights the DC solver.
* The gain gives ~1 mV of reference movement per decade of cathode current, i.e. a dynamic
* impedance well under the real 0.2 ohm; both are negligible against the 3.6 k feed resistor.
* Iref is the 2 uA reference input current, which through R51 lifts V(K,A) by about 30 mV - the
* one datasheet parasitic large enough to matter at this divider impedance.
.subckt TL431 K A REF
Bk K A I = 1e-9*exp(min(max(15460*(v(REF,A)-2.495), -50), 20))
Iref REF A 2u
Rka K A 100Meg
.ends
'''


def bench(build, cv='0', pin2='10k', servo=True, ito_v=True, sig_ac=1):
    """Full deck: module + bench rig. cv/pin2 are SPICE values/strings."""
    j1, mod = module_deck(build)
    cv_, adj, inp, inm, bout, bin_, out, refp, refn = j1[:9]
    rig = [
        'Vp vp 0 15', 'Vn vn 0 -15',
        f'Vcv cvsrc 0 DC {cv}', f'Rcv cvsrc {cv_} 1', f'Rcvpd {cv_} 0 10k',
        f'Radj {adj} 0 {pin2}',
        f'Rinp {inp} 0 3k',
        f'Vsig sig 0 DC 0 AC {sig_ac} SIN(0 0.1414 1k)', f'Rinm sig {inm} 3k',
        f'Rref1 {refp} 0 10Meg', f'Rref2 {refn} 0 10Meg',
    ]
    if ito_v:
        rig += [f'XIV 0 {out} vp vn ivout RC4559', f'R216 ivout {out} 3k', f'C205 ivout {out} 150p']
    else:
        rig += [f'Rout {out} 0 10Meg']
    if servo:
        rig += [f'C203 {bout} sp 10u', 'R211 sp 0 10k', 'R213 sm 0 10k', 'R212 so sm 33k',
                'XSV sp sm vp vn so TL072', f'D201 da so D1N4148', f'R214 da {bin_} 4.7k',
                f'C204 {bin_} 0 1u', f'R215 {bin_} 0 680k']
    else:
        rig += [f'Rb5 {bout} 0 10Meg', f'Rb6 {bin_} 0 10Meg']
    return '\n'.join([f'* studer VCA module, {build} build, bench rig', HEADER, *mod, *rig]) + '\n', j1


if __name__ == '__main__':
    fetch_models()
    for b in BUILDS:
        deck, _ = bench(b)
        open(os.path.join(SIMDIR, f'module_{b}.cir'), 'w').write(deck)
        print('wrote', os.path.join(SIMDIR, f'module_{b}.cir'))
