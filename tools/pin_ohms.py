#!/usr/bin/env python3
"""Expected DC resistance between the J1 edge pins, from the schematic's resistor network.

For checking an assembled module against the netlist with nothing but a DMM: no power, no rig.
Capacitors, transistors and op-amps are treated as open, so these are the values a low-voltage
ohmmeter should see as long as no silicon junction turns on. Pairs whose path passes a transistor
or op-amp pin are flagged: there the reading can come out lower (a junction conducting) and is
only meaningful if your meter's test voltage stays below ~0.5 V.

The schematic carries the SMD build's values; R9 is 22M there against 21.493M measured on the
original part, so expect ~2 % on any reading through R9.

Usage: python3 tools/pin_ohms.py [--all]
"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kicad_net import netlist, parse, find, val

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCH = os.path.join(HERE, 'studer-vca.kicad_sch')
PINS = {'1': 'CV', '2': 'CV ADJ', '3': '+IN', '4': '-IN', '5': 'BIAS OUT', '6': 'BIAS IN',
        '7': 'OUT (17)', '8': 'REF+ (18)', '9': 'REF- (19)', '10': '-15V (20)', '11': '+15V (21)',
        '12': 'GND (22)'}


def ohms(v):
    """'4.7k' -> 4700.0"""
    v = v.split()[0].replace('Ω', '')
    mult = {'R': 1, '': 1, 'k': 1e3, 'K': 1e3, 'M': 1e6}
    for suf in ('k', 'K', 'M', 'R'):
        if v.endswith(suf):
            return float(v[:-len(suf)] or 0) * mult[suf]
        if suf in v and v[-1].isdigit():         # 4k7 style
            a, b = v.split(suf)
            return (float(a) + float(b) / 10 ** len(b)) * mult[suf]
    return float(v)


def main():
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, SCH],
                       check=True, capture_output=True)
        comps, nets = netlist(out, alias=False)

    pin_net, res, soft = {}, [], set()
    for name, nodes in nets.items():
        for ref, pin, _ in nodes:
            pin_net[(ref, pin)] = name
            if ref[0] in 'QU' and not ref.startswith('#'):
                soft.add(name)          # a junction can shunt anything on this net
    for ref, c in comps.items():
        if ref[0] == 'R':
            a, b = pin_net[(ref, '1')], pin_net[(ref, '2')]
            res.append((a, b, ohms(c['value'])))

    import numpy as np
    # the resistor network falls into islands; a Laplacian pseudo-inverse is only valid inside one
    adj = {}
    for a, b, _ in res:
        adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    comp, seen, islands = {}, set(), []
    for n in adj:
        if n in seen: continue
        stack, members = [n], []
        while stack:
            x = stack.pop()
            if x in seen: continue
            seen.add(x); members.append(x); stack += list(adj[x])
        for m in members: comp[m] = len(islands)
        islands.append(members)

    inv = {}
    for k, members in enumerate(islands):
        idx = {n: i for i, n in enumerate(members)}
        G = np.zeros((len(idx), len(idx)))
        for a, b, r in res:
            if comp[a] != k: continue
            ia, ib, g = idx[a], idx[b], 1.0 / r
            G[ia, ia] += g; G[ib, ib] += g; G[ia, ib] -= g; G[ib, ia] -= g
        inv[k] = (idx, np.linalg.pinv(G))

    def between(na, nb):
        if na not in comp or nb not in comp or comp[na] != comp[nb]: return None
        idx, Gp = inv[comp[na]]
        ia, ib = idx[na], idx[nb]
        return Gp[ia, ia] + Gp[ib, ib] - 2 * Gp[ia, ib]

    j1 = {p: pin_net.get(('J1', p)) for p in PINS}
    rows = []
    for i, a in enumerate(PINS):
        for b in list(PINS)[i + 1:]:
            r = between(j1[a], j1[b])
            if r is None or r > 40e6: continue
            flag = 'junction' if (j1[a] in soft or j1[b] in soft) else ''
            rows.append((r, a, b, flag))
    rows.sort()
    print(f'{"pin pair":28}{"expected":>12}   note')
    print('-' * 62)
    for r, a, b, flag in rows:
        pretty = f'{r:.1f} Ω' if r < 1e3 else (f'{r / 1e3:.2f} kΩ' if r < 1e6 else f'{r / 1e6:.3f} MΩ')
        print(f'{a + " - " + b:8}{PINS[a][:8]:>9}/{PINS[b][:8]:<10}{pretty:>12}   {flag}')
    live = {a for _, a, b, _ in rows} | {b for _, a, b, _ in rows}
    dead = [p for p in PINS if p not in live]
    print('\nOpen through the resistor network (> 40 MΩ): ' + ', '.join(f'pin {p} {PINS[p]}' for p in dead))
    print('Those pins reach the rest of the module only through a capacitor or a transistor, so an')
    print('ohmmeter should read open. A low reading there means the board is not what we think.')
    print('Pairs not listed are open for the same reason.')
    print('"junction": a transistor or op-amp pin sits on one of the two nets - a conducting')
    print('junction can read lower. Keep the meter below ~0.5 V test voltage, or cross-check in')
    print('diode mode. Readings are in-circuit: every parallel path is included.')


if __name__ == '__main__':
    main()
