#!/usr/bin/env python3
# /// script
# dependencies = ["matplotlib"]
# ///
"""
SMD board #1 (bench 8) against the original module (benches 3, 5, 6) and the simulation.

    uv run testbed/bench/2026-10-31/plot_compare.py

Writes into docs/img/:

    cmp_gain_law.png       gain vs. pin 1 voltage, and the SMD board's deviation from a straight line
    cmp_thd_vs_level.png   THD vs. input level at unity gain
    cmp_thd_vs_gain.png    THD vs. gain at fixed output level
    cmp_harmonics.png      H2-H5 at unity gain, SMD vs. simulation

The original module's numbers come only from its healthy sessions (bench 3/5 gain law, bench 6
THD); it has degraded since. SMD THD below ~0.07 % is at the AD2's own floor, drawn as a band.
"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "docs" / "img"
ORIG = ROOT / "bench" / "original"

SMD, ORG, SIM, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#8a8a8a", "#1f1f1f", "#6b6b6b", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight", "lines.linewidth": 2, "lines.markersize": 6,
})

# --- data -------------------------------------------------------------------------------------
# Bench 8, SMD board #1: W2 -5..+5 V in 0.5 V steps, pin 1 = W2/2 (CV EXT divider)
smd_pin1 = [w / 2 for w in [x * 0.5 for x in range(-10, 11)]]
smd_gain = [-24.81, -22.36, -19.90, -17.41, -14.90, -12.40, -9.91, -7.43, -4.93, -2.45, 0.03,
            2.52, 5.01, 7.49, 9.97, 12.45, 14.94, 17.42, 19.91, 22.42, 24.93]
# Original: bench 3 (pin 1 = PSU + 0.227 V) and bench 5 (DMM on pin 1)
org_pin1 = [-1.773, -0.773, 0.227, 0.253, 0.986, 1.990, 2.994, 3.996]
org_gain = [-19.41, -9.61, 0.01, 0.17, 10.02, 19.83, 29.58, 39.34]

smd_tg_gain = [-19.85, -14.88, -9.90, -4.93, 0.02, 4.97, 9.92, 14.87, 19.84]
smd_tg_thd = [0.0677, 0.0724, 0.0902, 0.0823, 0.1032, 0.1050, 0.0931, 0.0890, 0.0936]
smd_tg_floor = [0.0440, 0.0424, 0.0395, 0.0306, 0.0288, 0.0430, 0.0674, 0.0602, 0.0665]
org_tg = ([0.52, 10.04], [0.0325, 0.0122])          # bench 6, mid-range points
sim_tg = ([-20, -10, 0, 10], [0.0678, 0.0835, 0.0719, 0.0565])

smd_tl = ([0.1, 0.3, 0.5, 1.0, 1.5], [0.0976, 0.1147, 0.1139, 0.1400, 0.1425])
sim_tl = ([0.03, 0.1, 0.3, 1.0], [0.0161, 0.0488, 0.0719, 0.0853])

harm = ["H2", "H3", "H4", "H5"]
smd_h = [-59.9, -75.9, -80.4, -83.0]
sim_h = [-62.9, -95.3, -97.4, -115.6]


def bench6(name, max_out_dbu=6.0):
    """Bench 6 level sweep: out_vrms is the analyser's source (= DUT input), in_dbu the DUT output."""
    xs, ys = [], []
    with open(ORIG / name) as f:
        for r in csv.DictReader(f):
            if float(r["in_dbu"]) <= max_out_dbu:
                xs.append(float(r["out_vrms"]))
                ys.append(float(r["thd_pct"]))
    return xs, ys


def fit(x, y):
    n = len(x); mx = sum(x) / n; my = sum(y) / n
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sum((a - mx) ** 2 for a in x)
    return b, my - b * mx


def label_end(ax, x, y, text, color, dx=4, dy=0, ha="left"):
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", color=INK,
                fontsize=9, va="center", ha=ha)


# --- gain law ---------------------------------------------------------------------------------
def gain_law():
    fig, (ax, rx) = plt.subplots(2, 1, figsize=(7.5, 6), height_ratios=[3, 1.3], sharex=True)
    xs = [-3, 4.2]
    ax.plot(xs, [0.31 + 10.02 * v for v in xs], color=SIM, ls="--", lw=1.5, label="Simulation")
    ax.plot(org_pin1, org_gain, "o", color=ORG, mec="white", mew=1.5, label="Original (bench 3/5)")
    ax.plot(smd_pin1, smd_gain, "o-", color=SMD, mec="white", mew=1.5, lw=1.5, label="SMD board #1 (bench 8)")
    ax.set_ylabel("Gain (dB)")
    ax.set_title("Gain law: gain vs. CV at pin 1", loc="left", color=INK)
    ax.legend(loc="upper left")
    bs, as_ = fit(smd_pin1, smd_gain)
    ax.text(0.98, 0.06, f"SMD {bs:.2f} dB/V (±2.5 V)\nOriginal 9.74 dB/V (+1…+4 V, bench 5)\nSimulation 10.02 dB/V",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=9, color=INK)
    rx.axhline(0, color=MUTED, lw=0.8)
    rx.plot(smd_pin1, [g - (as_ + bs * v) for v, g in zip(smd_pin1, smd_gain)], "o-", color=SMD, mec="white", mew=1.5, lw=1.5)
    rx.set_ylabel("SMD from its\nstraight line (dB)", fontsize=9)
    rx.set_xlabel("Pin 1 (V)")
    rx.set_ylim(-0.1, 0.1)
    fig.savefig(OUT / "cmp_gain_law.png"); plt.close(fig)


# --- THD vs. level ----------------------------------------------------------------------------
def thd_vs_level():
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.axhspan(0.03, 0.07, color=SMD, alpha=0.08, lw=0)
    ax.text(0.012, 0.031, "AD2 floor (bench 8)", color=MUTED, fontsize=8, va="bottom")
    ax.plot(*sim_tl, "--", color=SIM, lw=1.5, label="Simulation")
    ox, oy = bench6("level-cv0-1khz-5p5mV.csv")
    ax.plot(ox, oy, "o-", color=ORG, mec="white", mew=1.5, lw=1.5, ms=5, label="Original, bench 6")
    ax.plot(*smd_tl, "o-", color=SMD, mec="white", mew=1.5, lw=1.5, label="SMD board #1, bench 8 (AD2)")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Input (Vrms)"); ax.set_ylabel("THD (%)")
    ax.set_xlim(0.01, 3); ax.set_ylim(0.01, 0.3)
    ax.set_title("THD vs. input level at unity gain, 1 kHz", loc="left", color=INK)
    ax.legend(loc="upper left")
    ax.set_yticks([0.01, 0.02, 0.05, 0.1, 0.2])
    for a in (ax.xaxis, ax.yaxis):
        a.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
        a.set_minor_formatter(matplotlib.ticker.NullFormatter())
    fig.savefig(OUT / "cmp_thd_vs_level.png"); plt.close(fig)


# --- THD vs. gain -----------------------------------------------------------------------------
def thd_vs_gain():
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.fill_between(smd_tg_gain, 0.001, smd_tg_floor, color=SMD, alpha=0.08, lw=0)
    ax.plot(smd_tg_gain, smd_tg_floor, ":", color=SMD, lw=1.2)
    label_end(ax, smd_tg_gain[0], smd_tg_floor[0], "AD2 floor", SMD, dx=0, dy=-9, ha="left")
    ax.plot(*sim_tg, "--", color=SIM, lw=1.5, label="Simulation")
    ax.plot(*org_tg, "o", color=ORG, mec="white", mew=1.5, ms=8, label="Original, bench 6")
    ax.plot(smd_tg_gain, smd_tg_thd, "o-", color=SMD, mec="white", mew=1.5, lw=1.5, label="SMD board #1, bench 8 (AD2)")
    ax.set_yscale("log"); ax.set_ylim(0.005, 0.3)
    ax.set_yticks([0.005, 0.01, 0.02, 0.05, 0.1, 0.2])
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xlabel("Gain (dB)"); ax.set_ylabel("THD (%)")
    ax.set_title("THD vs. gain, 1 kHz", loc="left", color=INK)
    ax.legend(loc="upper right", ncols=3, fontsize=9)
    fig.savefig(OUT / "cmp_thd_vs_gain.png"); plt.close(fig)


# --- harmonics --------------------------------------------------------------------------------
def harmonics():
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    w = 0.36; xs = range(len(harm))
    floor = -120
    for off, vals, col, lab in ((-w / 2 - 0.01, smd_h, SMD, "SMD board #1"), (w / 2 + 0.01, sim_h, SIM, "Simulation")):
        bars = ax.bar([x + off for x in xs], [v - floor for v in vals], w, bottom=floor, color=col, label=lab)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.0f}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(list(xs), harm); ax.set_ylim(floor, -50); ax.set_ylabel("dBc")
    ax.grid(axis="x", visible=False)
    ax.set_title("Harmonics at unity gain, 0.3 Vrms, 1 kHz", loc="left", color=INK)
    ax.legend(loc="upper right")
    fig.savefig(OUT / "cmp_harmonics.png"); plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    gain_law(); thd_vs_level(); thd_vs_gain(); harmonics()
    print("wrote", *sorted(p.name for p in OUT.glob("cmp_*.png")))
