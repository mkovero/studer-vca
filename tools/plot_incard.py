#!/usr/bin/env python3
# /// script
# dependencies = ["matplotlib"]
# ///
"""Plots for the Dual Limiter in-card runs (docs/in-card.md, README).

Numbers come from the ac2 run summaries in ~/.cache/studer-data/<run>/tones.txt,
settled5.txt and curve-unl.txt (the wavs are not in the repo). Writes
docs/img/master_curve.png (history: master1208, before the test set).
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[1] / "docs" / "img"
SMD, ORG, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#1f1f1f", "#6b6b6b", "#e6e6e6"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight", "lines.linewidth": 2, "lines.markersize": 6,
})

# master1208 unlinked 1 kHz curve: input dBFS, gain ch1 (in5), gain ch2 (in6), H2 ch1, H2 ch2
CURVE = [
    (-45, -0.55, -0.49, -91.4, -89.3), (-42, -0.55, -0.49, -93.1, -87.3),
    (-39, -0.55, -0.49, -84.4, -85.4), (-36, -0.55, -0.49, -83.1, -85.2),
    (-33, -0.55, -0.49, -80.3, -81.9), (-30, -0.56, -0.50, -77.6, -77.8),
    (-27, -0.56, -0.50, -75.3, -80.6), (-24, -0.57, -0.50, -73.8, -79.7),
    (-21, -0.57, -0.50, -73.8, -78.2), (-18, -0.57, -0.51, -74.7, -80.3),
    (-15, -0.57, -0.51, -77.1, -80.7), (-12, -1.99, -2.18, -82.3, -88.4),
    (-9, -4.99, -5.18, -79.4, -87.0), (-8, -5.98, -6.17, -77.0, -82.5),
]


def master():
    fig, (ax, hx) = plt.subplots(2, 1, figsize=(7.5, 6.2), height_ratios=[3, 1.6], sharex=True)
    x = [c[0] for c in CURVE]
    ax.plot([-46, -7], [-46, -7], ":", color=MUTED, lw=1.2)
    ax.text(-33, -31.2, "unity", color=MUTED, fontsize=8, rotation=37)
    # both channels are originals: channel hues, not the original/rebuild pair
    for i, (col, ms, name) in enumerate((("#1a9e77", 9, "ch1 (VCA 1, trimmer at end stop)"),
                                         ("#7b4fd0", 5, "ch2 (VCA 2, fixed mod)"))):
        ax.plot(x, [c[0] + c[1 + i] for c in CURVE], "o-", color=col, mec="white", mew=1.5,
                lw=1.5, ms=ms, label=name)
        hx.plot(x, [c[3 + i] for c in CURVE], "o-", color=col, mec="white", mew=1.5, lw=1.5, ms=5)
    ax.axhline(-14.1, color=MUTED, lw=0.8, ls="--")
    ax.text(-45, -13.4, "limited output ≈ −14 dBFS (≈ +5 dBu)", color=INK, fontsize=8)
    ax.set_ylabel("Output (dBFS)")
    ax.set_title("Master Dual Limiter (originals), static curve, 1 kHz, unlinked",
                 loc="left", color=INK)
    ax.legend(loc="lower right")
    hx.set_ylabel("H2 (dBc)")
    hx.set_xlabel("Input (dBFS; 0 dBFS = +18.95 dBu)")
    fig.savefig(OUT / "master_curve.png")
    plt.close(fig)


if __name__ == "__main__":
    master()
