#!/usr/bin/env python3
"""Simulate both builds on the README bench rig and compare with the bench
measurements of the original module. Writes overlay/sim/report.txt.
"""
import math, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from gen_spice import SIMDIR, BUILDS, bench, fetch_models

# The 'opa' build (U2 = OPA1642) has no solvable DC operating point in ngspice, and the silent
# transient-op fallback misreports every op-based figure below - see docs/reconstruction.md, open question 4. Measure it
# with a settled transient instead (tran 5u 2.5s, read the last 2 ms); it matches 'smd' at every CV.
BUILDS = {b: v for b, v in BUILDS.items() if b != 'opa'}

# README bench data (original module)
BENCH_DC = {'pin5 BIAS OUT': -0.096, 'pin6 BIAS IN': -0.333, 'pin18 REF+': 9.19, 'pin19 REF-': -9.19}
BENCH_CV = {-2: -19.10, -1: -9.49, -0.5: -4.69, 0: 0.0, 0.484: 4.76, 0.986: 9.58, 1.99: 19.27}

# Session 1, CV 0 V, untrimmed, 3k I-to-V feedback: 100 mV source -> 48.54 mV at pin 4 -> 74.72 mV
# out. Source-to-output is the figure to compare against, because it is the whole measurement and
# does not divide by pin 4. Pin 4 -> out is kept only because the README tables quote it; it is the
# leg that carries the unresolved pin-4 impedance disagreement (open question 1), so a model/bench
# difference there is that disagreement restated, not an independent result.
BENCH_SRC, BENCH_PIN4, BENCH_OUT = 100.0, 48.54, 74.72
BENCH_IDLE_GAIN = 20 * math.log10(BENCH_OUT / BENCH_SRC)   # -2.53 dB, source -> I-to-V out
BENCH_PIN4_GAIN = 20 * math.log10(BENCH_OUT / BENCH_PIN4)  # +3.75 dB, pin 4 -> I-to-V out
BENCH_PIN4_ZIN = 3e3 * BENCH_PIN4 / (BENCH_SRC - BENCH_PIN4)   # ~2.8 kohm


def ngspice(deck, analysis, prints):
    path = os.path.join(SIMDIR, '_run.cir')
    ctl = f'.control\nset filetype=ascii\n{analysis}\n' + '\n'.join(f'print {p}' for p in prints) + '\n.endc\n.end\n'
    open(path, 'w').write(deck + ctl)
    r = subprocess.run(['ngspice', '-b', path], capture_output=True, text=True, cwd=SIMDIR, timeout=600)
    want = {p.lower() for p in prints}
    vals = {}
    for ln in r.stdout.splitlines():
        m = re.match(r'^\s*(\S+)\s*=\s*([-+\d.eE]+)\s*$', ln)
        if m and m.group(1).lower() in want: vals[m.group(1).lower()] = float(m.group(2))
    if len(vals) != len(want): raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
    return [vals[p.lower()] for p in prints]


def dc_fingerprint(build):
    deck, j1 = bench(build, cv='NONE', servo=False, ito_v=False)
    deck = deck.replace('Vcv cvsrc 0 DC NONE\n', '').replace(f'Rcv cvsrc {j1[0]} 1\n', '')
    v = ngspice(deck, 'op', [f'v({j1[4]})', f'v({j1[5]})', f'v({j1[6]})', f'v({j1[7]})', f'v({j1[8]})',
                             'i(vp)', 'i(vn)'])
    vals = v
    return {'pin5 BIAS OUT': vals[0], 'pin6 BIAS IN': vals[1], 'pin17 OUT (10M load)': vals[2],
            'pin18 REF+': vals[3], 'pin19 REF-': vals[4], 'I(+15V) mA': -vals[5] * 1e3,
            'I(-15V) mA': vals[6] * 1e3}


def gain_at(build, cv):
    """1 kHz small-signal figures at the CV operating point.

    Returns (source -> I-to-V out dB, pin 4 -> I-to-V out dB, Zin at pin 4 in ohms).

    The first is the one to report. An earlier version returned only the second, which divides by
    a node the model holds at a few ohms of virtual ground: that turns a near-zero denominator into
    +51 to +71 dB and hides the real transfer function. The source is the AC source itself, so
    source -> out is the same quantity the bench rig measures end to end.
    """
    deck, j1 = bench(build, cv=str(cv))
    nodes = [j1[3], 'ivout', 'sig']
    v = ngspice(deck, 'op\nac lin 1 1k 1k', [f'v{p}({n})' for n in nodes for p in ('r', 'i')])
    pin4, out, src = (complex(v[k], v[k + 1]) for k in (0, 2, 4))
    db = lambda n, d: 20 * math.log10(abs(n) / abs(d)) if abs(n) and abs(d) else float('nan')
    # Rinm is the 3k source resistor from sig to pin 4; the current through it is the pin-4 current.
    i_in = (src - pin4) / 3e3
    zin = abs(pin4 / i_in) if abs(i_in) else float('inf')
    return db(out, src), db(out, pin4), zin


def servo_dc(build):
    deck, j1 = bench(build, cv='0')
    v = ngspice(deck, 'op', [f'v({j1[5]})', 'v(ivout)', f'v({j1[4]})'])
    vals = v
    return {'pin6 BIAS IN (servo closed)': vals[0], 'I-to-V out DC': vals[1], 'pin5 BIAS OUT': vals[2]}


def main():
    fetch_models()
    out = []
    P = lambda s='': (out.append(s), print(s))
    P('# DC fingerprint, first power-up config (no servo, pin 17 into 10M)')
    res = {b: dc_fingerprint(b) for b in BUILDS}
    P(f'{"":28}{"bench":>10}' + ''.join(f'{b:>10}' for b in BUILDS))
    for k in res['orig']:
        P(f'{k:28}{BENCH_DC.get(k, float("nan")):>10.3f}' + ''.join(f'{res[b][k]:>10.3f}' for b in BUILDS))
    P('bench current draw: ~23 mA per rail')
    P()
    P('# DC with servo loop + I-to-V connected, CV = 0')
    sres = {b: servo_dc(b) for b in BUILDS}
    for k in sres['orig']:
        P(f'{k:28}' + ''.join(f'{sres[b][k]:>10.4f}' for b in BUILDS))
    P('bench pin 6 with servo closed: -0.0198 V')
    P()
    P('# 1 kHz gain source -> I-to-V out vs CV (small-signal at operating point)')
    P(f'{"CV (V)":>8}{"bench rel":>11}' + ''.join(f'{b + " abs":>11}{b + " rel":>11}' for b in BUILDS))
    g, gp4, zin = {b: {} for b in BUILDS}, {}, {}
    cvs = sorted(set(BENCH_CV) | {-4, -3, 1.5, 3, 4})
    for cv in cvs:
        for b in BUILDS:
            g[b][cv], p4, z = gain_at(b, cv)
            if cv == 0: gp4[b], zin[b] = p4, z
    for cv in cvs:
        bc = BENCH_CV.get(cv)
        P(f'{cv:>8.3f}{(f"{bc:.2f}" if bc is not None else "-"):>11}'
          + ''.join(f'{g[b][cv]:>11.2f}{g[b][cv] - g[b][0]:>11.2f}' for b in BUILDS))
    for b in BUILDS:
        s = (g[b][1.99] - g[b][-2]) / 3.99
        P(f'{b}: idle gain {g[b][0]:+.2f} dB (bench {BENCH_IDLE_GAIN:+.2f}), slope {s:.2f} dB/V '
          f'(bench 9.6-9.74)')
    P()
    P('# pin 4 (-IN) at CV 0 - reported separately, not folded into the gain above')
    P(f'{"":28}{"bench":>10}' + ''.join(f'{b:>10}' for b in BUILDS))
    P(f'{"pin 4 -> out (dB)":28}{BENCH_PIN4_GAIN:>10.2f}' + ''.join(f'{gp4[b]:>10.2f}' for b in BUILDS))
    P(f'{"Zin at pin 4 (ohm)":28}{BENCH_PIN4_ZIN:>10.0f}' + ''.join(f'{zin[b]:>10.1f}' for b in BUILDS))
    P('The Zin row is README open question 1, unresolved: the bench module loads the 3k source,')
    P('the model does not. The pin-4 gain row inherits that gap and is not an independent check.')
    open(os.path.join(SIMDIR, 'report.txt'), 'w').write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
