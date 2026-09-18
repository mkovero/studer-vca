#!/usr/bin/env python3
"""Bring the KiCad schematic in line with the board netlist
(overlay/pcb_netlist.json from pcb_nets.py: traced copper + continuity probes).

Keeps the hand-drawn wiring wherever it is right:
  1. local labels become global labels (NET3/NET4/NET5 etc. span sheets)
  2. pins that sit on a schematic net with pins of a *different* board net
     are detached: the wire branch from the pin tip up to the first
     junction/branch point is deleted
  3. every board net is joined with a global label placed on one pin tip of
     each schematic fragment that doesn't already carry the net's name
Then re-exports the netlist with kicad-cli and verifies it equals the board.

Usage: sch_apply.py [--dry-run]
"""
import argparse, json, os, re, subprocess, sys, tempfile, uuid
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from sch_model import Design, on_segment
from kicad_net import netlist

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(HERE, 'studer-vca.kicad_sch')
POWER = {'GND', '+15V', '-15V'}
# module edge-connector functions (README pin map); J1.n -> module pin
J1_NAMES = {'1': 'CV', '2': 'CV ADJ', '3': 'IN+', '4': 'IN-', '5': 'BIAS OUT', '6': 'BIAS IN',
            '7': 'OUT', '8': 'REF+', '9': 'REF-', '10': '-15V', '11': '+15V', '12': 'GND'}


def glabel(name, x, y, ang):
    just = 'right' if ang in (180, 270) else 'left'
    return f'''	(global_label "{name}"
		(shape passive)
		(at {x:g} {y:g} {ang})
		(fields_autoplaced yes)
		(effects
			(font
				(size 1.27 1.27)
			)
			(justify {just})
		)
		(uuid "{uuid.uuid4()}")
		(property "Intersheetrefs" "${{INTERSHEET_REFS}}"
			(at {x:g} {y:g} 0)
			(show_name no)
			(do_not_autoplace no)
			(effects
				(font
					(size 1.27 1.27)
				)
				(justify {just})
				(hide yes)
			)
		)
	)
'''


class Editor:
    """Collect span deletions / replacements / insertions per sheet file."""
    def __init__(self, design):
        self.d = design
        self.ops = defaultdict(list)   # path -> [(start, end, text)]

    def replace(self, sheet, node, text): self.ops[sheet.path].append((node.start, node.end, text))
    def delete(self, sheet, node):
        # swallow the line's leading tab and trailing newline
        t, s, e = sheet.text, node.start, node.end
        while s > 0 and t[s - 1] in '\t ': s -= 1
        if e < len(t) and t[e] == '\n': e += 1
        self.ops[sheet.path].append((s, e, ''))
    def insert(self, sheet, text):
        pos = sheet.root.end - 1   # before the root node's closing paren
        self.ops[sheet.path].append((pos, pos, text))

    def write(self):
        for path, ops in self.ops.items():
            text = open(path).read()
            for s, e, t in sorted(ops, key=lambda o: (o[0], o[1]), reverse=True):
                text = text[:s] + t + text[e:]
            open(path, 'w').write(text)
        self.ops.clear()


def load_design():
    d = Design(ROOT)
    pin_net, names = d.connectivity()
    where = {}
    for sname, sh in d.sheets.items():
        for s in sh.symbols:
            if not s['ref'] or s['ref'].startswith('#'): continue
            for num, p, ang in sh.pins(s): where[(s['ref'], num)] = (sh, p, ang)
    return d, pin_net, names, where


CUT_ENDS = set()   # wire endpoints freed by detach(); orphaned power symbols there get removed


def detach(sh, tip, ed, log, ref):
    """Delete the wire branch from a pin tip to the first branch point."""
    wires = {w['uuid']: w for w in sh.wires}
    def stop_at(p, came_from):
        at = [w for w in wires.values() if p in (w['a'], w['b']) and w['uuid'] != came_from]
        busy = (p in sh.junctions
                or any(p == q for s in sh.symbols for _, q, _ in sh.pins(s)) and p != tip
                or any(on_segment(p, w['a'], w['b']) and p not in (w['a'], w['b']) for w in wires.values()))
        return at, busy
    at, _ = stop_at(tip, None)
    labels_here = [l for l in sh.labels if l['p'] == tip]
    if not at:
        if labels_here:
            for l in labels_here: ed.delete(sh, l['node'])
            log.append(f'{ref}: removed label {labels_here[0]["name"]!r} on pin tip')
            return True
        log.append(f'{ref}: MANUAL - pin tip touches a wire interior, cannot cut')
        return False
    if len(at) > 1:
        log.append(f'{ref}: MANUAL - wires branch right at the pin tip')
        return False
    p, came, cut = tip, None, []
    while True:
        at, busy = stop_at(p, came)
        if p != tip and (busy or len(at) != 1 or any(l['p'] == p for l in sh.labels)):
            if not at and not busy:
                for l in sh.labels:
                    if l['p'] == p: ed.delete(sh, l['node']); log.append(f'{ref}: removed dangling label {l["name"]!r}')
            break
        if not at: break
        w = at[0]; cut.append(w); came = w['uuid']
        p = w['b'] if w['a'] == p else w['a']
    for w in cut:
        ed.delete(sh, w['node'])
        CUT_ENDS.update((w['a'], w['b']))
    log.append(f'{ref}: cut {len(cut)} wire segment(s)')
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    board = json.load(open(os.path.join(HERE, 'overlay', 'pcb_netlist.json')))['nets']
    func = {}   # (ref, pin) -> pin function (C/B/E, VO, ...) for readable net names
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, ROOT],
                       check=True, capture_output=True)
        for nodes in netlist(out)[1].values():
            for r, p, f in nodes:
                if f and not f.startswith('Pin_'): func[(r, p)] = f.rsplit('_', 1)[0]
    want = {}
    for i, net in enumerate(board):
        for pin in net: want[tuple(pin.split('.'))] = i
    log = []

    # 1. local labels -> global labels
    d, *_ = load_design()
    ed = Editor(d)
    for sh in d.sheets.values():
        for l in sh.labels:
            if l['kind'] == 'label':
                t = sh.text[l['node'].start:l['node'].end]
                t = re.sub(r'^\(label ("(?:[^"\\]|\\.)*")', r'(global_label \1\n\t\t(shape passive)', t)
                ed.replace(sh, l['node'], t)
                log.append(f'label {l["name"]!r} in {os.path.basename(sh.path)} -> global')
    if not args.dry_run: ed.write()

    # 2. detach pins sitting on the wrong schematic net
    d, pin_net, names, where = load_design()
    ed = Editor(d)
    groups = defaultdict(list)
    for k, n in pin_net.items():
        if k in want: groups[n].append(k)
    def net_name(i, cur_names=()):
        pins = board[i]
        cands = [n for n in cur_names if n in POWER]
        if cands: return cands[0]
        for p in pins:
            r, n = p.split('.')
            if r == 'J1': return J1_NAMES[n]
        return None
    for n, ks in groups.items():
        part = defaultdict(list)
        for k in ks: part[want[k]].append(k)
        if len(part) < 2: continue
        cur = names.get(n, set())
        def score(item):
            i, v = item
            nm = net_name(i)
            return (nm in cur if nm else False, any(x in POWER for x in cur) and len(v) > 1, len(v))
        keep = max(part.items(), key=score)[0]
        for i, v in part.items():
            if i == keep: continue
            for k in v:
                sh, tip, _ = where[k]
                detach(sh, tip, ed, log, f'{k[0]}.{k[1]} (off {"/".join(sorted(cur)) or "unnamed"})')
    if not args.dry_run: ed.write()

    # 2b. drop power symbols the cuts left dangling (pre-existing ones stay)
    d, *_ = load_design()
    ed = Editor(d)
    for sh in d.sheets.values():
        for s in sh.symbols:
            if not s['lib_id'].startswith('power:'): continue
            tip = sh.pins(s)[0][1]
            if tip not in CUT_ENDS: continue
            used = (any(tip in (w['a'], w['b']) or on_segment(tip, w['a'], w['b']) for w in sh.wires)
                    or any(q == tip for o in sh.symbols if o is not s for _, q, _ in sh.pins(o))
                    or any(l['p'] == tip for l in sh.labels))
            if not used:
                ed.delete(sh, s['node'])
                log.append(f'removed dangling {s["value"]} power symbol ({os.path.basename(sh.path)})')
    if not args.dry_run: ed.write()

    # 3. join every board net with global labels
    d, pin_net, names, where = load_design()
    ed = Editor(d)
    for i, pins in enumerate(board):
        if len(pins) < 2: continue
        ks = [tuple(p.split('.')) for p in pins]
        frags = defaultdict(list)
        for k in ks: frags[pin_net[k]].append(k)
        allnames = set().union(*(names.get(f, set()) for f in frags))
        nm = (next((x for x in sorted(allnames) if x in POWER), None) or net_name(i)
              or (Counter(x for f in frags for x in names.get(f, ())).most_common(1) or [[None]])[0][0]
              or f'{ks[0][0]}_{func.get(ks[0], ks[0][1])}')
        if len(frags) == 1 and nm in names.get(next(iter(frags)), set()) or len(frags) == 1 and not \
                any(k[0] == 'J1' for k in ks):
            continue
        for f, fk in frags.items():
            if nm in names.get(f, set()): continue
            k = sorted(fk, key=lambda k: (k[0] != 'J1', k))[0]
            sh, (x, y), ang = where[k]
            ed.insert(sh, glabel(nm, x / 100, y / 100, ang))
            log.append(f'label {nm!r} on {k[0]}.{k[1]} ({os.path.basename(sh.path)})')
    if not args.dry_run: ed.write()

    print('\n'.join(log))
    if args.dry_run: return

    # 4. verify with kicad-cli
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, ROOT],
                       check=True, capture_output=True)
        _, nets = netlist(out)
    got = {}
    for name, nodes in nets.items():
        for r, p, _ in nodes: got[(r, p)] = name
    bad = []
    for pins in board:
        ks = [tuple(p.split('.')) for p in pins]
        gn = {got.get(k) for k in ks}
        if len(pins) > 1 and len(gn) > 1: bad.append(f'split: {" ".join(pins)} -> {gn}')
        extra = [f'{r}.{p}' for n in gn if n for r, p, _ in nets[n]
                 if not r.startswith('#') and (r, p) not in ks]
        if len(pins) > 1 and extra: bad.append(f'extra on {" ".join(pins)}: {extra}')
    print(f'\nverify: {len(bad)} problem(s)')
    print('\n'.join(bad))


if __name__ == '__main__':
    main()
