#!/usr/bin/env python3
"""Harmonic signature of the module in the testbed, from transient simulation.

For each gain / level / configuration point: a 1 kHz sine into the IN terminal, a transient run
from the settled operating point, and an FFT of 20 whole cycles at the OUT terminal. Reports
H2..H7 relative to the fundamental and THD, so the question is not just "how much distortion" but
"which harmonics, and how they move with gain reduction".

Configurations:

  build   the module model: 'orig' (BC337/BC327 core) or 'smd' (BCM56DS/BCM53DS pairs, Nexperia models)
  mm      a deliberate Vbe offset in mV on one core device (Q4, NPN), standing in for the
          NPN/PNP mismatch of a real hand-matched core. The model's core devices are identical,
          so without this the only even-order source is the circuit around them.
  adj     the CV ADJ wiper (TRV2, pin 2 through 330 k), 0..1

Caveat, as for every THD figure from these models: identical transistor models, TI/Philips
macro-models, 27 degC. Trust the trends and the ratios between harmonics more than the absolute
levels.

  python3 testbed/tools/harmonics.py            # the default sweep, into testbed/harmonics-report.txt
  python3 testbed/tools/harmonics.py --settle   # check that 40 ms of transient is settled
"""
import argparse, math, os, re, subprocess, sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sim_testbed as st                                       # noqa: E402
from gen_spice import SIMDIR                                   # noqa: E402

REPORT = os.path.join(os.path.dirname(HERE), 'harmonics-report.txt')
F0 = 1000.0
STEP = 2e-6                        # 500 samples per cycle
CYCLES = 20

# CV pot wiper -> roughly this gain, IN terminal to OUT terminal (sim-report.txt CV law:
# +0.31 dB at the centre, about -98 dB per unit of wiper). The measured gain is what gets reported.
GAINS = {-20: 0.708, -10: 0.605, 0: 0.503, 10: 0.401}
LEVELS = (0.03, 0.1, 0.3)          # Vrms at the IN terminal
# where a limiter works: hot input, gain reduced. H3 here is what the core's die size decides.
HOT = [(0, 1.0), (-10, 1.0), (-10, 2.45), (-20, 1.0), (-20, 2.45)]
CORE_DEVICE = ('QQ4_', 'XQQ4_')    # module_deck: Q<orig>_<ref><unit>, X-prefixed for subcircuit models


def deck(cv_wiper, level, build='smd', mm=0.0, adj=0.5):
    text, _ = st.deck(build=build, cv_wiper=cv_wiper, adj_wiper=adj)
    text = text.replace('SIN(0 0.1414 1k)', f'SIN(0 {level * math.sqrt(2):.6g} {F0:g})')
    if mm:
        lines = text.split('\n')
        hits = [i for i, ln in enumerate(lines) if ln.startswith(CORE_DEVICE)]
        if len(hits) != 1:
            raise RuntimeError(f'expected one {CORE_DEVICE} line, found {len(hits)}')
        name, c, b, e, model = lines[hits[0]].split()
        lines[hits[0]] = f'{name} {c} {b}_mm {e} {model}'
        lines.insert(hits[0] + 1, f'Vmm_{name} {b} {b}_mm DC {mm * 1e-3:g}')
        text = '\n'.join(lines)
    return text


def run(point):
    """One transient; returns the point with gain, THD and H2..H7 filled in."""
    tag = '_h_' + '_'.join(re.sub(r'[^0-9a-z]', '', str(v)) for v in point.values())
    start = point.get('start', 0.040)
    stop = start + CYCLES / F0
    ctl = (f'.control\nset filetype=ascii\ntran {STEP:g} {stop:g} 0 {STEP:g}\n'
           f'linearize v(t_out_t) v(t_in_t)\nwrdata {tag}.dat v(t_out_t) v(t_in_t)\n.endc\n.end\n')
    text = deck(point['cv_wiper'], point['level'], point['build'], point['mm'],
                point.get('adj', 0.5))
    path = os.path.join(SIMDIR, tag + '.cir')
    open(path, 'w').write(text + ctl)
    r = subprocess.run(['ngspice', '-b', path], capture_output=True, text=True, cwd=SIMDIR,
                       timeout=900)
    dat = os.path.join(SIMDIR, tag + '.dat')
    if not os.path.exists(dat):
        raise RuntimeError(f'{point}: ngspice wrote no data\n' + (r.stdout + r.stderr)[-2000:])
    d = np.loadtxt(dat)
    os.remove(dat)
    os.remove(path)
    t, vo, vi = d[:, 0], d[:, 1], d[:, 3]
    n = int(round(CYCLES / F0 / STEP))
    m = np.searchsorted(t, start - 1e-12)
    vo, vi = vo[m:m + n], vi[m:m + n]
    if len(vo) != n:
        raise RuntimeError(f'{point}: {len(vo)} samples, expected {n}')
    # Whole cycles in the window, so bin CYCLES*k is harmonic k exactly: no window function.
    X = np.abs(np.fft.rfft(vo)) * 2 / n
    Xi = np.abs(np.fft.rfft(vi)) * 2 / n
    h = [X[CYCLES * k] for k in range(1, 8)]
    out = dict(point)
    out['gain'] = 20 * math.log10(h[0] / Xi[CYCLES])
    out['out_vrms'] = h[0] / math.sqrt(2)
    out['thd'] = 100 * math.sqrt(sum(v * v for v in h[1:])) / h[0]
    out['h'] = [20 * math.log10(max(v, 1e-15) / h[0]) for v in h[1:]]
    return out


def table(rows, title):
    lines = [title,
             '  target  gain dB  in Vrms  out Vrms   THD %      H2     H3     H4     H5     H6     H7  (dBc)']
    for r in rows:
        hs = ' '.join(f'{v:6.1f}' for v in r['h'])
        lines.append(f'  {r["target"]:+5d}   {r["gain"]:+7.2f}   {r["level"]:6.3f}   {r["out_vrms"]:7.4f}'
                     f'  {r["thd"]:7.4f}  {hs}')
    return lines + ['']


def sweep(configs, jobs):
    points = [dict(target=g, cv_wiper=w, level=lv, **cfg)
              for cfg in configs for g, w in GAINS.items() for lv in LEVELS]
    with ProcessPoolExecutor(jobs) as ex:
        return list(ex.map(run, points))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--settle', action='store_true', help='compare a 40 ms and a 400 ms window')
    ap.add_argument('--jobs', type=int, default=os.cpu_count())
    a = ap.parse_args()
    st.fetch_models()

    if a.settle:
        base = dict(target=0, cv_wiper=GAINS[0], level=0.1, build='smd', mm=0.0)
        for start in (0.040, 0.400):
            r = run(dict(base, start=start))
            print(f'window at {start * 1e3:.0f} ms: gain {r["gain"]:+.3f} dB  THD {r["thd"]:.4f} %  '
                  + ' '.join(f'H{k + 2} {v:.1f}' for k, v in enumerate(r['h'])))
        return

    configs = [
        ('smd build (the new board), matched core', dict(build='smd', mm=0.0)),
        ('smd build, 1 mV Vbe offset on Q4 (NPN) - a poorly matched core',
         dict(build='smd', mm=1.0)),
        ('orig build (BC337/BC327 core, the old module), matched core', dict(build='orig', mm=0.0)),
    ]
    rows = sweep([cfg for _, cfg in configs], a.jobs)
    out = ['Harmonic signature, module in the testbed at default jumpers (testbed/tools/harmonics.py)',
           f'1 kHz, transient from the settled operating point, FFT of {CYCLES} cycles at the OUT terminal.',
           'Identical core transistor models: trends and harmonic ratios, not absolute levels.', '']
    per = len(GAINS) * len(LEVELS)
    for i, (title, _) in enumerate(configs):
        out += table(rows[i * per:(i + 1) * per], title)
    hot = [dict(target=g, cv_wiper=GAINS[g], level=lv, build=b, mm=0.0) for b in ('smd', 'orig') for g, lv in HOT]
    with ProcessPoolExecutor(a.jobs) as ex:
        hrows = list(ex.map(run, hot))
    for b, title in (('smd', 'Hot input under gain reduction - smd build'),
                     ('orig', 'Hot input under gain reduction - orig build')):
        out += table([r for r in hrows if r['build'] == b], title + ' (1.0 V = +2.2 dBu, 2.45 V = +10 dBu)')
    open(REPORT, 'w').write('\n'.join(out))
    print('\n'.join(out))


if __name__ == '__main__':
    main()
