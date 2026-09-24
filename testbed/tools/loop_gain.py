#!/usr/bin/env python3
"""Loop gain of the module's U2B loop, in the testbed, by Middlebrook's double injection.

The loop: U2B's output (BIAS OUT) -> R10/R11 -> the core rails -> the core -> Q5/Q6 collectors ->
U2B's inverting input, compensated by C3 + R12 across U2's inputs. The loop is broken at U2B's
output with a voltage injection and a current injection (two AC runs) and combined as
T = (Tv Ti - 1) / (Tv + Ti + 2), which holds whatever the impedances on either side - plain
voltage injection assumes the op-amp's output impedance is far below R10||R11, and near 1 MHz the
TL072 model's is not.

Each point is an AC analysis at an operating point: CV for -20 / 0 / +10 dB, and the input held
at 0 or +-3.46 V DC (the peak of +10 dBu) to stand in for the core currents at signal peaks.

Read the margins relatively. With the original's C3 of 220 p the orig build (BC337/BC327) comes
out at ~5 deg at -20 dB, yet the module works on the bench: either the macro-models are
pessimistic near 1 MHz or the original is genuinely marginal. C3 is on the schematic, so every
build here simulates with today's 1 nF (orig then reads ~37 deg). The 2026-09-24 choice of 1 nF
for the BCM56DS/BCM53DS core - unstable at 220 p, 18 deg at 470 p - was made to match the
BCM847BS build's ~25-35 deg, not an absolute target.

  python3 testbed/tools/loop_gain.py             # smd and orig at the schematic's C3
  python3 testbed/tools/loop_gain.py 220p 470p   # smd at other C3 values as well
"""
import math, os, re, subprocess, sys, uuid
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harmonics as h                                          # noqa: E402
from gen_spice import SIMDIR                                   # noqa: E402

REPORT = os.path.join(os.path.dirname(HERE), 'loop-report.txt')
POINTS = [(g, v) for g in (-20, 0, 10) for v in (0.0, 3.46, -3.46)]


def deck(build, gain, vin_dc, c3=None):
    text = h.deck(h.GAINS[gain], 0.1, build=build)
    if c3:
        t2 = re.sub(r'^(C3 \S+ \S+) \S+$', rf'\1 {c3}', text, flags=re.M)
        assert t2 != text or c3 in text
        text = t2
    t2 = text.replace('XU2B n_inp n_inm vp vn n_bias_out TL072',
                      'XU2B n_inp n_inm vp vn n_u2bo TL072\n'
                      'Vinj n_bias_out n_u2bo DC 0 AC 1\nIinj 0 n_bias_out DC 0 AC 0')
    if t2 == text: raise RuntimeError('U2B line not found - did the netlist change?')
    t3 = re.sub(r'^(Vsig \S+ 0) DC 0 AC \S+ SIN\([^)]*\)', rf'\1 DC {vin_dc} AC 0', t2, flags=re.M)
    if t3 == t2: raise RuntimeError('Vsig line not found')
    return t3


def cols(path, n):
    d = np.loadtxt(path)
    return d[:, 0], [d[:, 2 * k + 1] for k in range(n)]      # wrdata repeats x before each vector


def measure(a):
    build, c3, gain, vdc = a
    text = deck(build, gain, vdc, c3)
    tag = '_lg_' + uuid.uuid4().hex[:8]
    pv, pi = (os.path.join(SIMDIR, tag + s) for s in ('v.dat', 'i.dat'))
    ctl = (f'.control\nop\nac dec 40 1k 50Meg\nwrdata {tag}v.dat vr(n_bias_out) vi(n_bias_out) vr(n_u2bo) vi(n_u2bo)\n'
           f'alter @vinj[acmag]=0\nalter @iinj[acmag]=1\nac dec 40 1k 50Meg\n'
           f'wrdata {tag}i.dat real(i(vinj)) imag(i(vinj))\n.endc\n.end\n')
    path = os.path.join(SIMDIR, tag + '.cir')
    for attempt in (text, text.replace('rshunt=1e9', 'rshunt=1e8', 1)):
        open(path, 'w').write(attempt + ctl)
        subprocess.run(['ngspice', '-b', path], capture_output=True, text=True, cwd=SIMDIR, timeout=900)
        if all(os.path.exists(x) and os.path.getsize(x) > 0 for x in (pv, pi)): break
    else:
        return a, None
    try:
        f, (ar, ai, br, bi) = cols(pv, 4); _, (ir, ii) = cols(pi, 2)
    except (ValueError, IndexError):
        return a, None
    finally:
        for x in (pv, pi, path):
            if os.path.exists(x): os.remove(x)
    va, vb, ib = ar + 1j * ai, br + 1j * bi, ir + 1j * ii
    Tv = -vb / va                  # voltage injection: returned / forward
    Ti = ib / (1 - ib)             # current injection: into the op-amp side / into the load
    T = (Tv * Ti - 1) / (Tv + Ti + 2)
    mag = 20 * np.log10(np.abs(T)); ph = np.degrees(np.unwrap(np.angle(T)))
    if mag[0] < 20: return a, None  # not a closed loop at this operating point (rails, clipping)
    k = np.where((mag[:-1] > 0) & (mag[1:] <= 0))[0]
    if not len(k): return a, None
    k = k[0]
    fc = f[k] * (f[k + 1] / f[k]) ** (mag[k] / (mag[k] - mag[k + 1]))
    pm = 180 + np.interp(np.log(fc), np.log(f[k:k + 2]), ph[k:k + 2])
    j = np.where((ph[:-1] > -180) & (ph[1:] <= -180))[0]
    return a, dict(t1k=mag[0], fc=fc, pm=((pm + 180) % 360) - 180, gm=(-mag[j[0]] if len(j) else None))


def main():
    h.st.fetch_models()
    runs = [('smd', None), ('orig', None)] + [('smd', c) for c in sys.argv[1:]]
    jobs = [(b, c, g, v) for b, c in runs for g, v in POINTS]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(measure, jobs))
    out = ['U2B loop gain, Middlebrook double injection at U2B output (testbed/tools/loop_gain.py)',
           'Margins are for comparing builds: see the module docstring.', '']
    for b, c in runs:
        out += [f'{b} build, C3 = {c or "as drawn"}',
                '  gain  Vin DC    T(1 kHz)   crossover    phase margin   gain margin']
        worst = None
        for (bb, cc, g, v), r in res:
            if (bb, cc) != (b, c): continue
            if r is None:
                out.append(f'  {g:+4d}  {v:+5.2f}   no closed-loop crossover (operating point at a rail)'); continue
            gm = f'{r["gm"]:5.1f} dB' if r['gm'] is not None else '     -  '
            out.append(f'  {g:+4d}  {v:+5.2f}   {r["t1k"]:6.1f} dB   {r["fc"] / 1e6:5.2f} MHz   {r["pm"]:7.1f} deg    {gm}')
            worst = r['pm'] if worst is None else min(worst, r['pm'])
        out += [f'  worst phase margin {worst:.1f} deg' if worst is not None else '  no result', '']
    open(REPORT, 'w').write('\n'.join(out))
    print('\n'.join(out))


if __name__ == '__main__':
    main()
