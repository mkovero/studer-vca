#!/usr/bin/env python3
# /// script
# dependencies = ["matplotlib"]
# ///
"""
Plot the bench session datasets for the Studer 1.911.290.81 VCA.

Run from anywhere (reads and writes next to this script):
    uv run bench/original/analyze_plots.py

Reads every plot_*.csv, cv*.csv, and level-*.csv in this directory. Writes four PNGs:

    fig_freq_response.png  - bench 3 freq sweeps overlaid by CV
    fig_cv_vs_gain.png     - bench 2 (DC) + bench 5 (AC stitched) on one axis
    fig_noise_vs_cv.png    - bench 4 noise floor vs CV
    fig_thd_vs_level.png   - bench 6 THD vs signal level at two CVs
"""
import csv
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CWD = Path(__file__).parent


def read_csv(path):
    with open(path) as f:
        rows = []
        for r in csv.DictReader(f):
            rows.append({k: float(v) for k, v in r.items()})
        return rows


def parse_cv_from_name(name):
    """Extract DMM-measured pin1 voltage from a filename suffix like '227mV', '0p985V', '1p98962V'."""
    sign = -1 if "minus" in name else 1
    m = re.search(r"-(\d+(?:p\d+)?)([mM]?)V(?:\.csv)?$", name)
    if not m:
        return None
    val = float(m.group(1).replace("p", "."))
    if m.group(2).lower() == "m":
        val /= 1000.0
    return sign * val


def fig_freq_response():
    files = [
        ("plot_20260508_193911.csv", "CV PSU = 0 V (pin1 ≈ +0.23 V)"),
        ("plot_20260508_194002.csv", "CV PSU = -1 V"),
        ("plot_20260508_194057.csv", "CV PSU = -2 V"),
        ("plot_20260508_194158.csv", "CV PSU = +1 V (ADC clipping)"),
    ]
    fig, ax = plt.subplots(figsize=(10, 6))
    for fname, label in files:
        path = CWD / fname
        if not path.exists():
            continue
        rows = read_csv(path)
        freqs = [r["freq_hz"] for r in rows]
        gain = [r["in_dbu"] - r["out_dbu"] for r in rows]
        ax.semilogx(freqs, gain, marker="o", markersize=3, label=label)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Gain (dB)")
    ax.set_title("Frequency response across CV settings (bench session 3)")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(loc="best")
    ax.set_xlim(20, 20000)
    fig.tight_layout()
    out = CWD / "fig_freq_response.png"
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def fig_cv_vs_gain():
    # Bench 2 — extracted from README (PSU command, gain dB). Note bench-2 used PSU
    # commanded values without correcting for offset; treat as approximate pin1 voltage.
    bench2 = [
        (-2.0, -19.10), (-1.0, -9.49), (-0.5, -4.69), (0.0, 0.0),
        (0.484, 4.76), (0.986, 9.58), (1.990, 19.27), (4.0, 38.53),
    ]
    # Bench 5 stitched-drive results (DMM-verified pin1 voltage, 904 Hz gain).
    bench5 = [
        (0.253, 0.17), (0.986, 10.02), (1.990, 19.83),
        (2.994, 29.58), (3.996, 39.34),
    ]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot([x[0] for x in bench2], [x[1] for x in bench2],
            "s--", alpha=0.55, label="Bench 2 (DC, single-freq sweep, PSU-commanded CV)")
    ax.plot([x[0] for x in bench5], [x[1] for x in bench5],
            "o-", linewidth=2, label="Bench 5 (AC stitched-drive, DMM-verified pin1)")
    # Reference slope line: 9.74 dB/V passing through (0,0)
    ax.plot([-2, 4], [-2 * 9.74, 4 * 9.74], ":", color="gray", alpha=0.5,
            label="9.74 dB/V reference")
    ax.axhline(0, color="gray", linestyle=":", alpha=0.3)
    ax.axvline(0, color="gray", linestyle=":", alpha=0.3)
    ax.set_xlabel("CV at pin 1 (V)")
    ax.set_ylabel("Gain (dB)")
    ax.set_title("CV-to-gain transfer function")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    out = CWD / "fig_cv_vs_gain.png"
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def fig_noise_vs_cv():
    # bench 4 Run B (DAC unplugged); skip the silent-drive duplicate.
    files = sorted([
        p for p in CWD.glob("cv*-runB-*.csv") if "silent" not in p.name
    ])
    pts = []
    for p in files:
        cv = parse_cv_from_name(p.stem)
        if cv is None:
            continue
        rows = read_csv(p)
        avg_uv = sum(r["in_vrms"] for r in rows) / len(rows) * 1e6
        pts.append((cv, avg_uv))
    pts.sort()
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot([p[0] for p in pts], [p[1] for p in pts], "o-", linewidth=2)
    for cv, n in pts:
        ax.annotate(f"{n:.0f} µV", (cv, n), textcoords="offset points",
                    xytext=(7, 5), fontsize=9)
    ax.set_xlabel("CV at pin 1 (V)")
    ax.set_ylabel("Output noise (µV RMS, 20 Hz – 20 kHz)")
    ax.set_title("DUT-intrinsic output noise vs. CV (bench session 4, input shorted)")
    ax.grid(True, alpha=0.3)
    ax.set_ylim(bottom=0)
    fig.tight_layout()
    out = CWD / "fig_noise_vs_cv.png"
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def fig_thd_vs_level():
    files = [
        ("level-cv0-1khz-5p5mV.csv", "CV ≈ 0 V (unity gain)", "C0"),
        ("level-cv1-1khz-985p85mV.csv", "CV = +1 V (+10 dB gain)", "C1"),
    ]
    fig, ax = plt.subplots(figsize=(10, 6))
    for fname, label, color in files:
        path = CWD / fname
        if not path.exists():
            continue
        rows = read_csv(path)
        # exclude the [CLIP] points where THD blows up (>1%)
        clean = [r for r in rows if r["thd_pct"] > 0 and r["thd_pct"] < 1]
        out_dbu = [r["in_dbu"] for r in clean]
        thd = [r["thd_pct"] for r in clean]
        ax.semilogy(out_dbu, thd, "o-", color=color, label=label, markersize=4)
    ax.axhline(0.1, color="gray", linestyle=":", alpha=0.5)
    ax.text(ax.get_xlim()[0] + 0.5, 0.105, "0.1 %", color="gray", fontsize=9)
    ax.set_xlabel("DUT output level (dBu)")
    ax.set_ylabel("THD (%)")
    ax.set_title("THD vs. signal level (bench session 6, 1 kHz)")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    out = CWD / "fig_thd_vs_level.png"
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


if __name__ == "__main__":
    for fn in (fig_freq_response, fig_cv_vs_gain, fig_noise_vs_cv, fig_thd_vs_level):
        out = fn()
        print(f"wrote {out.name}")
