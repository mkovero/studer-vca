#!/usr/bin/env python3
"""Simulate both builds on the README bench rig and compare with the bench
measurements of the original module. Writes overlay/sim/report.txt.
"""
import math, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from gen_spice import SIMDIR, BUILDS, bench, fetch_models

# The 'opa' build (U2 = OPA1642) has no solvable DC operating point in ngspice, and the silent
# transient-op fallback misreports every op-based figure below - see README.md, open question 4. Measure it
# with a settled transient instead (tran 5u 2.5s, read the last 2 ms); it matches 'smd' at every CV.
BUILDS = {b: v for b, v in BUILDS.items() if b != 'opa'}

# README bench data (original module)
BENCH_DC = {'pin5 BIAS OUT': -0.096, 'pin6 BIAS IN': -0.333, 'pin18 REF+': 9.19, 'pin19 REF-': -9.19}
BENCH_CV = {-2: -19.10, -1: -9.49, -0.5: -4.69, 0: 0.0, 0.484: 4.76, 0.986: 9.58, 1.99: 19.27}
BENCH_IDLE_GAIN = 3.75   # dB, pin 4 -> I-to-V out, CV 0 V, bench rig (3k feedback)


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
    deck, j1 = bench(build, cv=str(cv))
    v = ngspice(deck, 'op\nac lin 1 1k 1k', [f'vm({j1[3]})', 'vm(ivout)'])
    pin4, out = v
    return 20 * math.log10(out / pin4), v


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
    P('# 1 kHz gain pin 4 -> I-to-V out vs CV (small-signal at operating point)')
    P(f'{"CV (V)":>8}{"bench rel":>11}' + ''.join(f'{b + " abs":>11}{b + " rel":>11}' for b in BUILDS))
    g = {b: {} for b in BUILDS}
    cvs = sorted(set(BENCH_CV) | {-4, -3, 1.5, 3, 4})
    for cv in cvs:
        for b in BUILDS: g[b][cv] = gain_at(b, cv)[0]
    for cv in cvs:
        bc = BENCH_CV.get(cv)
        P(f'{cv:>8.3f}{(f"{bc:.2f}" if bc is not None else "-"):>11}'
          + ''.join(f'{g[b][cv]:>11.2f}{g[b][cv] - g[b][0]:>11.2f}' for b in BUILDS))
    for b in BUILDS:
        s = (g[b][1.99] - g[b][-2]) / 3.99
        P(f'{b}: idle gain {g[b][0]:+.2f} dB (bench {BENCH_IDLE_GAIN:+.2f}), slope {s:.2f} dB/V '
          f'(bench 9.6-9.74)')
    open(os.path.join(SIMDIR, 'report.txt'), 'w').write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
