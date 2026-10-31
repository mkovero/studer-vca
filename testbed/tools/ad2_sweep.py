"""CV sweep with ad2thd.py: gain law at 100 mVrms in, then THD with the input set for >= 0.3 Vrms out."""
import json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def run(amp, cv, avg=6):
    o = subprocess.run([sys.executable, os.path.join(HERE, 'ad2thd.py'), '--amp', f'{amp:.5f}', '--cv', f'{cv:.3f}',
                        '--avg', str(avg), '--settle', '1.5'], capture_output=True, text=True, check=True)
    return json.loads(o.stdout)


g = {}
print('pass 1: gain law, 100 mVrms in')
for w2 in np.arange(-5, 5.01, 0.5):
    r = run(0.1414, w2, avg=3)
    g[w2] = r['gain_db']
    print(f'  W2 {w2:+.1f} V  pin1~{w2/2:+.2f} V  gain {r["gain_db"]:+7.2f} dB  out {r["C2"]["vrms"]*1e3:7.1f} mV', flush=True)
print('pass 2: THD, input set for >=0.3 Vrms out (max 1 Vrms in)')
for w2 in np.arange(-4, 4.01, 1.0):
    vin = min(1.0, max(0.1, 0.3 / 10 ** (g[w2] / 20)))
    r = run(vin * 2 ** 0.5, w2, avg=8)
    a, b = r['C1'], r['C2']
    print(f'  pin1~{w2/2:+.1f} V gain {r["gain_db"]:+6.2f} dB in {a["vrms"]:.3f} out {b["vrms"]:.3f} Vrms | '
          f'THD out {b["thd_pct"]:.4f}% (in {a["thd_pct"]:.4f}%) H2..H5 {b["h_dbc"][:4]}', flush=True)
