# Bench session 8: SMD board #1 on the testbed (2026-10-31)

Back to the [README](../README.md).


SMD board #1 (hand-placed, stencil, hotplate reflow in Sn63/Pb37, J1 hand-soldered) on the
testbed, at default jumpers unless noted. Analog Discovery 2 driven remotely
(`testbed/tools/ad2thd.py`, `ad2_sweep.py`, `ad2_dclog.py`): W1 into the IN terminal, scope 1+ on
the IN terminal, 2+ on AUDIO_OUT; for CV sweeps JP_CV on EXT and W2 into CV EXT. Raw output in
`testbed/bench/2026-10-31/`. `plot_compare.py` there draws the plots against the original and the simulation (not kept in the repo; run it to regenerate).

**Testbed build deviations.** TC7 is a Vishay BC 2527 10 µ axial electrolytic (negative to pad 1,
BIAS_OUT) in place of the WIMA MKS4C051004J film part the board was drawn for. TR3/TR4 (LED
resistors) were missed in assembly and fitted after the first power-up showed dark LEDs at 8/6 mA.

### Bring-up

| Check | Measured | Expected |
|---|---|---|
| Testbed alone, LEDs lit | 13 / 12 mA | ICs + ~6 mA per LED |
| With the module | 42 / 41 mA → module ≈ 29 / 29 mA | 23.4 / 23.1 mA simulated; the pots across REF± add ~2 mA |
| Hottest IC | ~44 °C | NJM4580 in SOIC-8 at ~0.18 W |
| REF±, BIAS_OUT, BIAS_IN, CV, I-to-V out | all as `testbed/sim-report.txt` | |
| R16 (core idle) | **~50 µV** | 48–55 µV; ~9 µV would be a starved core |
| Pin 4 (IN−) AC with 100 mV in | **< 10 mVrms** | a virtual ground |

**[Open question 2](reconstruction.md#questions-the-reconstruction-raised) does not apply to the new board.** Pin 4 is a virtual ground on the SMD build, as
the model has it; the 48.5 mV the original showed stays the original's.

### Gain law

100 mVrms in, W2 −5…+5 V in 0.5 V steps (pin 1 ≈ W2/2):

| pin 1 | −2.5 | −2.0 | −1.0 | 0 | +1.0 | +2.0 | +2.5 V |
|---|---|---|---|---|---|---|---|
| Gain | −24.81 | −19.90 | −9.91 | **+0.03** | +9.97 | +19.91 | +24.93 dB |

Every 0.5 V step of W2 is 2.48–2.51 dB: **straight within ±0.05 dB over 50 dB**. 4.97 dB per W2
volt is 9.95 dB/V if pin 1 is exactly W2/2; a pot sweep read at the CV test loop gave 9.46 dB/V
(±1 V), so the divider sits a little under ½ — read pin 1 with a DMM at a fixed W2 to pin it down.
Unity at CV 0 V is +0.03 dB (−0.09 dB with the 33250A earlier), so **CV ADJ needed no trim**.
Polarity: positive CV, more gain.

### Distortion

1 kHz, CV 0 V, out = in:

| In (Vrms) | THD | H2 | H3 | Simulated H2 (smd) |
|---|---|---|---|---|
| 0.1 | 0.098 % | −61.7 | −70.2 | −66.2 |
| 0.3 | 0.115 % | −58.9 | −76.8 | −62.9 |
| 1.0 | 0.140 % | −57.2 | −72.8 | −61.4 |
| 1.5 | 0.143 % | −57.0 | −82.9 | — |

Against CV, input set for ≥ 0.3 Vrms out:

| Gain | In | THD | H2 | Simulated H2 |
|---|---|---|---|---|
| −20 dB | 1.0 V | 0.068 % | −64.6 | −63.4 |
| −10 dB | 0.94 V | 0.090 % | −61.1 | −61.6 |
| 0 dB | 0.30 V | 0.103 % | −59.9 | −62.9 |
| +10 dB | 0.10 V | 0.093 % | −61.7 | −65.0 |

H2-dominated, rising slowly with level, as `harmonics.py` predicts. **On the simulation under gain
reduction, 3–4 dB above it at unity and above**, where the AD2's own floor (0.03–0.07 % in, mostly
H3) is part of the figure. The AD2 cannot read below ~0.03 % or above ~1.8 Vrms (5 V input range),
so these numbers do not test [bench session 6](bench-original.md#thd-vs-signal-level-bench-session-6)'s 0.03 % / 0.006 % figures; that needs a real audio analyser.

### The original module on the same testbed

Run through the same scripts, for a like-for-like comparison, it does not reproduce its own bench
6 figures:

- On its own (worn) pins it **flipped between two DC states** between runs (output DC −12 mV or
  −0.8 V at the same CV, gain jumping up to 1.6 dB with it), and moving it in the socket cut its
  supply. The supply current dropped to 16/24 mA once from contact alone. R36's lifted leg was
  re-soldered and the module re-pinned with new header pins.
- Re-pinned and stable, it draws ~24 mA per rail and gives **H2 −36…−40 dBc (1.1–1.7 %)**,
  almost independent of level and CV, with output DC following the level (−16 mV at 0.1 V in,
  −217 mV at 1 V). The SMD board on the same rig: −58…−65 dBc.
- Ruled out as the cause: pin 3 grounded directly instead of 3 k (no change), CV ADJ ±5 turns
  (moves gain only), audio on the CV node (< 0.1 mVpk at pin 1, where ~30 mVpk would be needed to
  make this H2 through the CV slope), the rig and the servo (the SMD board is clean on both).
- The servo comparison (`servo_*.txt`) shows the same audio level on BIAS OUT in both modules — the
  servo following the signal is by design — but the original's is distorted (SRV_OUT 2 kHz at −23
  dB at 0.3 V in, against −67 dB on the SMD board) and sits at a +65…+260 mV DC offset instead of
  0 mV. The asymmetry is inside the module.

So the original **has degraded since bench 6**, or bench 6's analyser read optimistically; the
two cannot be separated without opening it. U2 is not the obvious suspect: bench session 7 found
both of its LF353N sections fine (the A section's apparent 0.72 V error was a 10 MΩ DMM on a
floating 21 MΩ node; see [reconstruction](reconstruction.md#the-op-amps-in-this-unit)).

### Rig notes

- **Agilent 33250A, 62.3 kHz spur: mostly the Siglent's, not the generator's.** On the Siglent
  (probe straight on the generator) it showed ~10 mVpk at 62.3 kHz, independent of frequency and
  amplitude, present with the output on and gone with it off, with the board, the DP832A, the
  soldering station and the monitor ruled out. The AD2's differential input on the same output
  (1 kHz, 100 mVrms) sees the line at only **~0.05 mVpk (−69 dBc)**, ~200× less, so the generator
  does put out a trace of it but almost all of what the Siglent showed is a ground-loop/common-mode
  path through the scope's earthed probe ground. The generator itself on the AD2: 99.0 mVrms, THD
  0.046 % (H2 −72 dBc, H3–H7 −71…−77 dBc), which is the AD2's own floor, so the 33250A is at least
  that clean. Above 90 kHz the largest lines are 0.26 mVpk at 192 kHz and 0.9 mVpk at 808 kHz,
  both out of band. The 33250A is fine as a source; measure with the AD2's differential inputs, not
  the Siglent.
- The Siglent SDS1204X-E answers SCPI on port 5025; a `PAVA?` query hung its LAN interface until a
  power cycle. Read waveforms (`C1:WF? DAT2`) and compute instead.
