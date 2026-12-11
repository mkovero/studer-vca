#!/usr/bin/env python3
# /// script
# dependencies = ["matplotlib"]
# ///
"""Comparison report from docs/test-set.md runs.

Reads two or more run directories, each holding the summary.json that ac2 writes, and writes one
self-contained HTML file (plots embedded) plus a CSV of every compared value. No number in the
report is typed by hand: everything comes from the summaries.

    uv run tools/report.py --out report.html R1 O1 R2 --repeat R1 R2
    uv run tools/report.py --selftest          # synthetic runs, to check the script

Run arguments are directories (or summary.json paths); the label is the directory name unless
given as LABEL=PATH. The first run is the reference for the delta columns. --repeat names two runs
of the same configuration (R1, R2): their difference joins the spread that a delta must beat.

summary.json may be nested or flat; keys are flattened to dotted paths ("6.ch1.thd_1k_-8"). A value
is a number, or an averaged value {"mean", "n", "window_s", "min", "max", "sd", "t0_min"}.
"""
import argparse
import base64
import csv
import html
import io
import json
import math
import random
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DBU = 18.95  # 0 dBFS = +18.95 dBu on the rig
CHANNELS = ("ch1", "ch2")
COLORS = ["#2a78d6", "#eb6834", "#1a9e77", "#7b4fd0"]
INK, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.dpi": 130, "savefig.bbox": "tight", "lines.linewidth": 1.6, "lines.markersize": 4,
})


# ---------------------------------------------------------------- data

def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict) and "mean" not in v:
            out.update(flatten(v, key))
        else:
            out[key] = v
    return out


def val(x):
    if isinstance(x, dict):
        return x.get("mean")
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def sd(x):
    return x.get("sd") or 0.0 if isinstance(x, dict) else 0.0


class Run:
    def __init__(self, label, data):
        self.label, self.d = label, flatten(data)

    def get(self, key):
        return self.d.get(key)

    def v(self, key):
        return val(self.d.get(key))

    def rows(self, key):
        """Table-valued key ([[...], ...]) with averaged cells reduced to their means."""
        r = self.d.get(key)
        if not isinstance(r, list):
            return []
        return [[val(c) if isinstance(c, dict) else c for c in row] for row in r]


def load(arg):
    label, _, path = arg.partition("=") if "=" in arg else ("", "", arg)
    p = Path(path)
    f = p / "summary.json" if p.is_dir() else p
    data = json.loads(f.read_text())
    return Run(label or (p.name if p.is_dir() else p.parent.name), data)


# ---------------------------------------------------------------- spread and deltas

def floor_for(key):
    k = key.split(".")[-1]
    if k == "ratio":
        return 3.0
    return 0.05 if any(t in k for t in ("gain", "gr", "out", "threshold", "limited", "dev_")) else 1.0


def spread(key, runs, repeat):
    s = floor_for(key)
    for r in runs:
        s = max(s, sd(r.get(key)))
        if key.startswith("6.") and r.v("6b." + key[2:]) is not None and r.v(key) is not None:
            s = max(s, abs(r.v(key) - r.v("6b." + key[2:])))
    if repeat:
        a, b = repeat
        if a.v(key) is not None and b.v(key) is not None:
            s = max(s, abs(a.v(key) - b.v(key)))
    return s


def scalar_keys(runs):
    keys = set()
    for r in runs:
        keys |= {k for k, x in r.d.items() if val(x) is not None and not k.startswith("0.") and ".spread" not in k}
    def order(k):
        head = k.split(".")[0]
        return (int(head) if head.isdigit() else 99, head, k)
    return sorted(keys, key=order)


# ---------------------------------------------------------------- datasheet table

def burst_stat(run, ch, col):
    rows = run.rows(f"13.{ch}.bursts")
    xs = [r[col] for r in rows if len(r) > col and r[col] is not None]
    return (min(xs), max(xs)) if xs else None


def fmt(x, unit="", nd=1):
    if x is None:
        return "—"
    if isinstance(x, tuple):
        return f"{fmt(x[0], '', nd)}…{fmt(x[1], unit, nd)}"
    s = f"{x:.{nd}f}".replace("-", "−")
    return f"{s} {unit}".strip()


RIG_LO, RIG_HI = 10, 45000


def hz(x, side):
    """Band edge; None or the rig's own edge means the response held past the rig band."""
    if side == "lo" and (x is None or x <= RIG_LO):
        return f"<{RIG_LO} Hz"
    if side == "hi" and (x is None or x >= RIG_HI):
        return f">{RIG_HI // 1000} kHz"
    return f"{x / 1000:.1f} kHz" if x >= 1000 else f"{x:.0f} Hz"


def fitted_ratio(run, ch):
    """Ratio from the deep sweep's own points, 6 dB over threshold upward (cross-check on ac2's)."""
    thr = run.v(f"12.{ch}.threshold_in")
    pts = [(row[0], row[1]) for row in run.rows(f"12.{ch}.steps")
           if thr is not None and row[0] is not None and row[1] is not None and row[0] >= thr + 6]
    if len(pts) < 3:
        return None
    n = len(pts)
    mx, my = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    return 1 / slope if slope > 0 else math.inf


def datasheet(runs):
    def ch1only(fn):
        # step 12 runs R132 (ch1) at the low end; R232 stays high, so ch2 is not a low-end figure
        return ["ch1: " + fn(r, "ch1") for r in runs]

    def per(fn):
        return ["ch1: " + fn(r, "ch1") + "\nch2: " + fn(r, "ch2") for r in runs]

    def k(key, unit="", nd=1, off=0.0):
        return lambda r, ch: fmt(None if r.v(key.format(ch=ch)) is None
                                 else r.v(key.format(ch=ch)) + off, unit, nd)

    rows = [
        ("Frequency response, −0.5 dB points", "30 Hz–15 kHz",
         per(lambda r, ch: f"{hz(r.v(f'4.{ch}.lo_0.5_-20'), 'lo')}–{hz(r.v(f'4.{ch}.hi_0.5_-20'), 'hi')}")),
        ("Frequency response, −3 dB points", "2 Hz–200 kHz",
         per(lambda r, ch: f"{hz(r.v(f'4.{ch}.lo_3_-20'), 'lo')}–{hz(r.v(f'4.{ch}.hi_3_-20'), 'hi')}")),
        ("Deviation at 30 Hz / 15 kHz", "≥ −0.5 dB",
         per(lambda r, ch: f"{fmt(r.v(f'4.{ch}.dev_30_-20'), 'dB', 2)}, {fmt(r.v(f'4.{ch}.dev_15k_-20'), 'dB', 2)}")),
        ("Gain, limiter off", "0 dB", per(k("11.{ch}.gain_db", "dB", 2))),
        ("Output noise, limiter on (unweighted / A)", "−102 dBu",
         per(lambda r, ch: f"{fmt(r.v(f'7.{ch}.unw_dbu'), '', 1)}, {fmt(r.v(f'7.{ch}.a_dbu'), 'dBu', 1)}")),
        ("Output noise, limiter off (unweighted / A)", "−106 dBu",
         per(lambda r, ch: f"{fmt(r.v(f'11.{ch}.unw_dbu'), '', 1)}, {fmt(r.v(f'11.{ch}.a_dbu'), 'dBu', 1)}")),
        ("Limiting ratio (deep sweep, ch1 at R132 low)", "20:1",
         ch1only(lambda r, ch: ("—" if r.v(f"12.{ch}.ratio") is None else f"{r.v(f'12.{ch}.ratio'):.0f}:1")
             + ("" if fitted_ratio(r, ch) is None else f" (fit {fitted_ratio(r, ch):.0f}:1)"))),
        ("Threshold, high end (input)", "+3 dBu", per(k("3.unlinked.{ch}.threshold_in", "dBu", 1, DBU))),
        ("Threshold, low end (input; R132, ch1)", "−15 dBu",
         ch1only(k("12.{ch}.threshold_in", "dBu", 1, DBU))),
        ("Limited output, high end", "+4 dBu", per(k("3.unlinked.{ch}.limited_out", "dBu", 1, DBU))),
        ("Limited output, low end (ch1)", "−14 dBu", ch1only(k("12.{ch}.limited_out", "dBu", 1, DBU))),
        ("Attack time (90 % of GR)", "1 ms", per(lambda r, ch: fmt(burst_stat(r, ch, 2), "ms", 1))),
        ("Release, 50 % recovered (shortest…longest burst)", "50 ms…5 s",
         per(lambda r, ch: fmt(burst_stat(r, ch, 4), "ms", 0))),
        ("Release, 90 % recovered", "—", per(lambda r, ch: fmt(burst_stat(r, ch, 5), "ms", 0))),
        ("THD, 1 kHz below threshold / in limiting", "“negligible”",
         per(lambda r, ch: f"{fmt(r.v(f'6.{ch}.thd_1k_-20'), '', 1)}, {fmt(r.v(f'6.{ch}.thd_1k_-8'), 'dBc', 1)}")),
        ("Stereo link: pilot GR / driven GR (9b; 1 = linked)", "linked",
         [f"ch1 drives: {fmt(r.v('9b.A.coupling'), '', 2)}\nch2 drives: {fmt(r.v('9b.B.coupling'), '', 2)}"
          for r in runs]),
    ]
    return rows


# ---------------------------------------------------------------- plots

def png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


NRUNS = 1


def style(i, ch):
    if NRUNS == 1:  # one card: the channels get their own hues
        return dict(color=COLORS[0 if ch == "ch1" else 1], ls="-")
    return dict(color=COLORS[i % len(COLORS)], ls="-" if ch == "ch1" else "--")


def plot_lines(runs, title, key_fmt, xcol, ycol, xlabel, ylabel, logx=False, diag=False):
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    drawn = False
    for i, r in enumerate(runs):
        for ch in CHANNELS:
            rows = r.rows(key_fmt.format(ch=ch))
            pts = [(row[xcol], row[ycol]) for row in rows
                   if len(row) > max(xcol, ycol) and row[xcol] is not None and row[ycol] is not None]
            if logx:  # sweeps: drop the fade-out past the rig band
                pts = [p for p in pts if p[0] <= RIG_HI]
            if pts:
                ax.plot(*zip(*pts), marker="o" if len(pts) < 60 else None,
                        label=f"{r.label} {ch}", **style(i, ch))
                drawn = True
    if not drawn:
        plt.close(fig)
        return None
    if diag:
        lo, hi = ax.get_xlim()
        ax.plot([lo, hi], [lo, hi], ":", color=MUTED, lw=1)
    if logx:
        ax.set_xscale("log")
    ax.set_title(title, loc="left", color=INK)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend(ncol=2, fontsize=8)
    return png(fig)


def plot_thd_freq(runs):
    # 10 kHz left out: its THD in the 20 kHz band is H2 alone, not comparable with the rest
    freqs = [("20", 20), ("50", 50), ("100", 100), ("1k", 1e3), ("5k", 5e3)]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.4), sharey=True)
    drawn = False
    for ax, lvl, name in zip(axs, ("-20", "-8"), ("−20 dBFS (below threshold)", "−8 dBFS (limiting)")):
        for i, r in enumerate(runs):
            for ch in CHANNELS:
                pts = [(f, r.v(f"5.{ch}.thd_{t}_{lvl}")) for t, f in freqs]
                pts = [p for p in pts if p[1] is not None]
                if pts:
                    ax.plot(*zip(*pts), marker="o", label=f"{r.label} {ch}", **style(i, ch))
                    drawn = True
        ax.set_xscale("log")
        ax.set_title(name, loc="left", color=INK)
        ax.set_xlabel("Frequency (Hz)")
    if not drawn:
        plt.close(fig)
        return None
    axs[0].set_ylabel("THD (dBc)")
    axs[1].legend(fontsize=8)
    return png(fig)


def plot_release(runs):
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    drawn = False
    for i, r in enumerate(runs):
        for ch in CHANNELS:
            rows = [row for row in r.rows(f"13.{ch}.bursts") if len(row) > 5 and row[0] is not None]
            for over in sorted({round(row[0]) for row in rows}):
                for col, mk, ls, what in ((4, "o", ":", "50 %"), (5, "s", "-", "90 %")):
                    by_len = {}
                    for row in rows:  # mean over the repeats
                        if round(row[0]) == over and row[col] is not None:
                            by_len.setdefault(row[1], []).append(row[col])
                    pts = sorted((k, sum(v) / len(v)) for k, v in by_len.items())
                    if pts:
                        st = style(i, ch)
                        st["ls"] = ls
                        ax.plot(*zip(*pts), marker=mk, alpha=1 if over > 9 else 0.55,
                                label=f"{r.label} {ch} +{over} dB, {what}", **st)
                        drawn = True
    if not drawn:
        plt.close(fig)
        return None
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_title("Programme-dependent release: time to 50 % (dotted) and 90 % (solid) recovery",
                 loc="left", color=INK, fontsize=9)
    ax.set_xlabel("Overload length (ms)")
    ax.set_ylabel("Recovery time (ms)")
    ax.legend(ncol=2, fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.18), frameon=False)
    return png(fig)


def plot_detector(runs):
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    drawn = False
    for i, r in enumerate(runs):
        for ch in CHANNELS:
            for sig, mk, ls in (("sine", "o", "-"), ("pink", "s", ":")):
                pts = [(row[0], row[2]) for row in r.rows(f"14.{ch}.detector.{sig}")
                       if len(row) > 2 and row[0] is not None and row[2] is not None
                       and row[0] > -60]  # drop silent/failed points
                if pts:
                    ax.plot(*zip(*pts), marker=mk, ls=ls, color=style(i, ch)["color"],
                            label=f"{r.label} {ch} {sig}")
                    drawn = True
    if not drawn:
        plt.close(fig)
        return None
    ax.set_title("GR against RMS input: sine vs pink noise (same curve = RMS detector, "
                 "pink ~9 dB earlier = peak)", loc="left", color=INK, fontsize=9)
    ax.set_xlabel("Input RMS (dBFS)")
    ax.set_ylabel("GR (dB)")
    ax.legend(ncol=2, fontsize=7)
    return png(fig)


def plot_12l(runs):
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    drawn = False
    for i, r in enumerate(runs):
        for n, (key, name, ls, mk) in enumerate((("12L.both.ch1.steps", "both driven, ch1", "-", "o"),
                                  ("12L.both.ch2.steps", "both driven, ch2", "--", "o"),
                                  ("12L.ch2only.ch2.steps", "ch2 alone", ":", "s"))):
            pts = [(row[0], row[1]) for row in r.rows(key)
                   if len(row) > 1 and row[0] is not None and row[1] is not None]
            if pts:
                # one card: a hue per trace; several runs: a hue per run, traces by line style
                color = COLORS[i % len(COLORS)] if NRUNS > 1 else COLORS[n]
                ax.plot(*zip(*pts), marker=mk, ls=ls, color=color, label=f"{r.label} {name}")
                drawn = True
    if not drawn:
        plt.close(fig)
        return None
    lo, hi = ax.get_xlim()
    ax.plot([lo, hi], [lo, hi], ":", color=MUTED, lw=1)
    ax.set_title("Output against input, LINK on: ch2 should follow ch1 only when ch1 is driven",
                 loc="left", color=INK, fontsize=9)
    ax.set_xlabel("Input (dBFS)")
    ax.set_ylabel("Output (dBFS)")
    ax.legend(ncol=2, fontsize=7)
    return png(fig)


def plots(runs):
    out = [
        ("Static curve, high threshold (step 3)",
         plot_lines(runs, "Output against input, 1 kHz, unlinked", "3.unlinked.{ch}.steps", 0, 1,
                    "Input (dBFS)", "Output (dBFS)", diag=True)),
        ("Deep curve, low threshold (step 12)",
         plot_lines(runs, "Output against input, 1 kHz, low threshold", "12.{ch}.steps", 0, 1,
                    "Input (dBFS)", "Output (dBFS)", diag=True)),
        ("Distortion against input level, low threshold (step 12)",
         plot_lines(runs, "THD against input, 1 kHz, low threshold", "12.{ch}.steps", 0, 6,
                    "Input (dBFS)", "THD (dBc)")),
        ("Control law (step 12)",
         plot_lines(runs, "GR against GRM voltage (pins 28/8)", "12.{ch}.steps", 8, 3,
                    "GRM (mV)", "GR (dB)")),
        ("Frequency response below threshold (step 4)",
         plot_lines(runs, "Magnitude at −20 dBFS, rel. 1 kHz", "4.{ch}.fr_-20", 0, 1,
                    "Frequency (Hz)", "dB", logx=True)),
        ("Frequency response in limiting (step 4)",
         plot_lines(runs, "Magnitude at −8 dBFS, absolute (threshold against frequency)",
                    "4.{ch}.fr_-8_abs", 0, 1, "Frequency (Hz)", "dB", logx=True)),
        ("Linked, R132 low and R232 high (step 12L)", plot_12l(runs)),
        ("Distortion against frequency (step 5)", plot_thd_freq(runs)),
        ("Release (step 13)", plot_release(runs)),
        ("Detector type (step 14)", plot_detector(runs)),
    ]
    return [(t, p) for t, p in out if p]


# ---------------------------------------------------------------- html

CSS = """body{font:14px/1.5 system-ui,sans-serif;color:#1f1f1f;max-width:1000px;margin:24px auto;padding:0 16px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:13px}
th,td{padding:5px 8px;border-bottom:1px solid #ddd;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
td.wrap{white-space:normal}td.sig{font-weight:600}td.no{color:#6b6b6b}.note{color:#6b6b6b;font-size:12px}
.warn{background:#fff3cd;padding:8px 12px;border-radius:4px}img{max-width:100%}"""


def build(runs, repeat, synthetic=False, note=None):
    e = html.escape
    ref = runs[0]
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Dual Limiter test-set report</title>"
             f"<style>{CSS}</style></head><body>"]
    parts.append(f"<h1>Dual Limiter test-set report: {' · '.join(e(r.label) for r in runs)}</h1>")
    if note:
        parts.append(f"<p class='warn'>{e(note)}</p>")
    if synthetic:
        parts.append("<p class='warn'><b>SYNTHETIC DATA.</b> Made by <code>report.py --selftest</code> "
                     "to check the script. No value here is a measurement.</p>")
    parts.append("<p class='note'>Generated by tools/report.py from each run's summary.json "
                 "(docs/test-set.md). 0 dBFS = +18.95 dBu. Values are averages; a delta is marked only "
                 "when it exceeds the spread (largest of: per-value SD, step 6 against 6b, the repeat pair, "
                 "and a floor of 0.05 dB for gain/levels, 1 dB for harmonics and noise).</p>")

    parts.append("<h2>Runs</h2><table><tr><th>Field</th>" + "".join(f"<th>{e(r.label)}</th>" for r in runs) + "</tr>")
    fields = sorted({k for r in runs for k in r.d if k.startswith("0.")})
    for f in fields:
        parts.append(f"<tr><td>{e(f[2:])}</td>" + "".join(f"<td>{e(str(r.get(f)))}</td>" for r in runs) + "</tr>")
    parts.append("</table>")

    parts.append("<h2>Against the datasheet</h2><p class='note'>Rig limits: 10 Hz–45 kHz, output ≤ +18.95 dBu; noise near the FF400 floor.</p>"
                 "<table><tr><th>Figure</th><th>Datasheet</th>"
                 + "".join(f"<th>{e(r.label)}</th>" for r in runs) + "</tr>")
    for name, spec, cells in datasheet(runs):
        parts.append(f"<tr><td>{e(name)}</td><td>{e(spec)}</td>"
                     + "".join(f"<td class='wrap'>{e(c).replace(chr(10), '<br>')}</td>" for c in cells) + "</tr>")
    parts.append("</table>")

    for title, img in plots(runs):
        parts.append(f"<h2>{e(title)}</h2><img alt='{e(title)}' src='data:image/png;base64,{img}'>")

    parts.append(f"<h2>Every value, against {e(ref.label)}</h2><table><tr><th>Key</th>"
                 + "".join(f"<th>{e(r.label)}</th>" for r in runs)
                 + "".join(f"<th>Δ {e(r.label)}</th>" for r in runs[1:]) + "<th>Spread</th></tr>")
    rows = []
    for key in scalar_keys(runs):
        s = spread(key, runs, repeat)
        vals = [r.v(key) for r in runs]
        deltas = [None if v is None or vals[0] is None else v - vals[0] for v in vals[1:]]
        rows.append([key, *vals, *deltas, s])
        cells = "".join(f"<td>{fmt(v, '', 2)}</td>" for v in vals)
        for d in deltas:
            cls = "" if d is None else ("sig" if abs(d) > s else "no")
            txt = fmt(d, "", 2) if d is None or abs(d) > s else "no difference"
            cells += f"<td class='{cls}'>{txt}</td>"
        parts.append(f"<tr><td>{e(key)}</td>{cells}<td>{s:.2f}</td></tr>")
    parts.append("</table></body></html>")
    return "".join(parts), rows


# ---------------------------------------------------------------- selftest

def synthetic_run(label, seed, h2_off, thr=-13.5):
    """A made-up run with the test-set keys, for checking the script only."""
    rnd = random.Random(seed)
    avg = lambda m, s=0.5: {"mean": m + rnd.gauss(0, s / 3), "n": 30, "window_s": 60,
                            "min": m - s, "max": m + s, "sd": s / 2, "t0_min": 40}
    d = {"0": {"run": {"card": "bench (synthetic)", "modules": label, "link": "per step",
                       "warmup_min": 32, "trim": "b", "rate_hz": 96000, "ref": "in7"}}}

    def curve(t, lo, hi, step):
        out, x = [], lo
        while x <= hi + 1e-9:
            over = max(0.0, x - t)
            gr = over - over / 20 if over > 0 else 0.0
            out.append([x, x - 0.5 - gr, -0.5 - gr, gr, -80 + h2_off + gr / 3, -100, -78 + h2_off + gr / 3,
                        -74, -40 * gr])
            x += step
        return out

    for ch in CHANNELS:
        d[f"3.unlinked.{ch}.steps"] = curve(thr, -45, -6, 3)
        d[f"3.unlinked.{ch}.threshold_in"] = thr
        d[f"3.unlinked.{ch}.limited_out"] = thr - 0.5 + 0.05
        d[f"12.{ch}.steps"] = curve(-32, -45, -1, 1)
        d[f"12.{ch}.ratio"] = 19 + rnd.random() * 2
        d[f"12.{ch}.threshold_in"] = -32
        d[f"12.{ch}.limited_out"] = -32.5
        d[f"12L.both.{ch}.steps"] = curve(-32, -40, -8, 4)
        d[f"4.{ch}.fr_-20"] = [[f, -0.02 * (30 / f) ** 2 - 0.02 * (f / 20000) ** 2, 0] for f in
                               (10, 20, 30, 50, 100, 1e3, 5e3, 10e3, 15e3, 20e3, 40e3)]
        d[f"4.{ch}.fr_-8_abs"] = [[f, -6 - 0.1 * (30 / f), 0] for f in (10, 20, 50, 100, 1e3, 10e3, 20e3)]
        for k, x in (("lo_0.5_-20", 8), ("hi_0.5_-20", 45000), ("dev_30_-20", -0.03), ("dev_15k_-20", -0.05)):
            d[f"4.{ch}.{k}"] = x
        for t in ("20", "50", "100", "1k", "5k", "10k"):
            d[f"5.{ch}.thd_{t}_-20"] = avg(-80 + h2_off)
            d[f"5.{ch}.thd_{t}_-8"] = avg(-74 + h2_off - (8 if t in ("20", "50") else 0))
        for lvl in ("-20", "-8"):
            d[f"6.{ch}.thd_1k_{lvl}"] = avg(-78 + h2_off, 2)
            d[f"6b.{ch}.thd_1k_{lvl}"] = avg(-78 + h2_off, 2)
        d[f"7.{ch}.unw_dbu"] = avg(-99)
        d[f"7.{ch}.a_dbu"] = avg(-102)
        d[f"11.{ch}.gain_db"] = avg(0.02, 0.02)
        d[f"11.{ch}.unw_dbu"] = avg(-101)
        d[f"11.{ch}.a_dbu"] = avg(-104)
        d[f"13.{ch}.bursts"] = [[o, L, 1.2, 0.8, 30 + L / 10, 80 + L / 4] for o in (6, 12)
                                for L in (10, 100, 1000, 5000)]
        d[f"14.{ch}.detector.pink"] = [[x, x - 1, max(0, x - thr) * 0.95] for x in range(-20, -5, 3)]
        d[f"14.{ch}.detector.sine"] = [[x, x - 1, max(0, x - thr) * 0.95] for x in range(-20, -5, 3)]
    d["12L.ch2only.ch2.steps"] = curve(thr, -40, -8, 4)
    d["9b.A.coupling"] = 0.99
    d["9b.B.coupling"] = 0.98
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="*", help="run directories or summary.json files, LABEL=PATH allowed")
    ap.add_argument("--out", default="report.html")
    ap.add_argument("--repeat", nargs=2, metavar=("A", "B"), help="labels of a same-configuration pair")
    ap.add_argument("--note", help="caveat shown at the top of the page")
    ap.add_argument("--selftest", action="store_true", help="synthetic runs, to check the script")
    a = ap.parse_args()

    if a.selftest:
        runs = [Run("R1", synthetic_run("SMD #1 / SMD #2", 1, 0)),
                Run("O1", synthetic_run("original / original", 2, 6)),
                Run("R2", synthetic_run("SMD #1 / SMD #2", 3, 0))]
        a.repeat = ["R1", "R2"]
    else:
        if len(a.runs) < 1:
            ap.error("give at least one run")
        runs = [load(x) for x in a.runs]
    global NRUNS
    NRUNS = len(runs)
    by = {r.label: r for r in runs}
    repeat = None
    if a.repeat:
        missing = [x for x in a.repeat if x not in by]
        if missing:
            ap.error(f"--repeat: no run labelled {', '.join(missing)}")
        repeat = (by[a.repeat[0]], by[a.repeat[1]])

    page, rows = build(runs, repeat, synthetic=a.selftest, note=a.note)
    out = Path(a.out)
    out.write_text(page)
    with out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["key", *[r.label for r in runs], *[f"delta_{r.label}" for r in runs[1:]], "spread"])
        w.writerows(rows)
    print(f"wrote {out} and {out.with_suffix('.csv')} ({len(rows)} values)", file=sys.stderr)


if __name__ == "__main__":
    main()
