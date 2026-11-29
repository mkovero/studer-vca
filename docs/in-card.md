# In the Dual Limiter card (2026-11-23 … 11-29)

The original module and the SMD rebuild measured in a real Studer 1.915.700 Dual Limiter card on the
Fireface 400 rig. The plan was simple: measure the card as found, solder the rebuild into one channel
in place of its original, and compare the two in the same slot, with the other channel as the
control. Back to the [README](../README.md).

## Rig

- RME Fireface 400 on host pupu, driven by the ac2 measurement sessions. Outputs on High:
  0 dBFS = +18.95 dBu.
- Mapping, by card channel:

  | Path | Card channel | Card pins (in a/b → out) | Module position |
  |---|---|---|---|
  | out3 → in5 | ch1 | 29/30 → 22 | VCA 1 |
  | out4 → in6 | ch2 | 2/3 → 9 | VCA 2 |
  | out5 → in7 | loopback | — | — |

- LIM ON jumpered on both channels, LINK off.
- Levels:
  - The pilot is 1 kHz at −39 dBFS.
  - −20 dBFS sits below threshold.
  - −8 dBFS gives ~5.8 dB of gain reduction.
  - The threshold as set is ≈ −14 dBFS at the output (≈ +4.8 dBu).
  - About −100 mV on the GRM pin per dB of gain reduction.
- Data:
  - The 11-23 baseline: ketunkolo `~/ac2-test/studer/pre1123/` (`studer-pre.sh`, `tone.py`,
    `noise.py`).
  - Later runs: host ai, `~/.cache/studer-data/<run>/`.
  - Recordings: pupu `~/.local/share/ac2/recordings/`.
- **Warm-up matters.** Ch1's H2 moved 7 dB with temperature (−86.7 dBc cold → −79.7 dBc warm, while
  its gain went −0.53 → −0.30 dB). Runs to be compared need the same warm-up: ~50 min powered, or
  a pilot soak until both paths drift < 0.02 dB/min.

## What the card turned out to be

From the info PDF (p2 specification, p3 schematic, p4 assembly drawing and front panel).

### Edge pins

| Function | ch1 (VCA 1) | ch2 (VCA 2) |
|---|---|---|
| Input a / b / 0 V | 29 / 30 / 31 | 2 / 3 / 4 |
| Output / 0 V | 22 / 24 | 9 / 11 |
| LIM ON / return | 21 / 25 | 13 / 7 |
| GRM (gain-reduction CV) | 28 | 8 |
| LINK | 18 | 17 |
| PPM out / 0 V | 27 / 26 | 5 / 6 |
| Supply | +15 V 16, 0 V 15, −15 V 14 (5.6 Ω PTCs, C1/C2 220 µ) | |

The schematic's font draws 1 like 4: "Q 404" is Q104, "LIM 2 ON 43" is pin 13.

### Where each module sits

- **VCA 2 (ch2)** is on the connector pin 1 side. Beside it: R230, IC201–IC204, C203, C206,
  C208. Nearest front-panel trimmers: R207 and R232.
- **VCA 1 (ch1)** is on the pin 32 side. Beside it: R130, IC101–IC104, C108. Nearest trimmers:
  R132 and R107.
- Lying on the bench with the components up and the front panel toward you, VCA 2 is on the left.
  "Upper" and "lower" depend on how the card is held, and caused one mix-up during this session.
  Identify a module by the R130 / R230 next to it.

### The trimmers: none of them is a distortion trim

| Trimmer | Front panel label | What it does |
|---|---|---|
| R107 / R207, 10 k LIN | PPM 1 / PPM 2 GAIN | Gain of the PPM output stage (IC101.2 / IC201.2 feedback); spec 2.5–27 dB |
| R132 / R232, 10 k | LIM 1 / LIM 2 THRESHOLD | Detector offset. Pin 19 (REF−) → R231 22 k → R232 → R233 680 Ω → 0 V; the wiper biases the rectifier input through R228. Spec −15…+3 dBu |
| R130 / R230, 100 k | internal | Unity gain: module pin 2 (CV ADJ) via R129 330 k from a pot across REF± (pins 18/19) |

The owner remembered a "trim the distortion away" adjustment. Neither Studer's documentation nor
the module has one. [external-circuit.md](external-circuit.md) used to call R232 the distortion
trim; it is the threshold.

### Other circuit notes

- **The series switch in each signal path is Q104 / Q204** (J112), not Q101 / Q201:
  - IC103.2 (I-to-V) out → Q104 → R117 → IC103.1 → C106 → R120 → output.
  - The gate is bootstrapped by C107 100 n, with R123 10 M, D110 and R152 1 M to the LIM ON line.
- **Q105 / Q205** bypass the VCA when LIM is off. That makes LIM off a quick test: it isolates
  the module from the rest of the signal path.
- **The LIM ON line is the edge pin itself,** pulled to −15 V by R149 47 k. Its 0.32 mA flows
  through the switch or connector, so contact resistance shifts Q104's gate.
- **IC102.1 / IC202.1** (LF353) is an ideal-diode follower that drives module pin 1 through R145
  10 k. IC102.2 / IC202.2 is the bias servo.
- **The servo coupling caps C103 / C203 are 1980s tantalums,** negative toward module pin 5.
  Originals put −58…−96 mV on pin 5, so the cap sees the right polarity. Leakage measured at
  IC202 pin 5: 0.9 mV across R211 10 k, i.e. ≈ 0.09 µA, fine.

## Card faults found before the swap

- **AD2 scope ground clip on pin 8.** It clamped GRM2 and made ch2 look faulty. Probe grounds go
  on card 0 V only.
- **The edge connector's −15 V pin was loose and pulled out.** The connector was rebuilt. The
  mains fuse then blew on inrush at 50 mA T; 100 mA T is right.
- **Ch1 slid down a fraction of a dB after silence,** with occasional dips. Gone after an
  overnight dry: wet trimmers or residue from an IPA clean. Dry with hot air.
- **The owner replaced** C104, the 100 µ electrolytics and the 1 µ tantalums. Nothing obvious was
  wrong with them.

## Ch2 (VCA 2): a steady H2 fault, cause not found

On 11-23 ch2 measured H2 −85.3 dBc (1 kHz, −20 dBFS). From 11-26 it reads −69…−72 dBc, steady,
at every level and frequency below threshold. Ch2's gain is unchanged, so the switch and the
coupling caps are not open.

| Swap (11-26) | ch2 H2, 1 kHz −20 dBFS | Verdict |
|---|---|---|
| none (h21126a) | −70.6 | — |
| IC203 ↔ IC103 (sw1126a) | −72.6 | not IC203 |
| + IC201 ↔ IC101 (sw1126b) | −71.7 | not IC201 |
| + IC202 ↔ IC102 (sw1126c) | −68.5 | not IC202 |

All six op-amps were then returned to their own sockets. Still in ch2 and still suspect:
- the VCA 2 module itself
- Q204 and its bootstrap (C207, R223, D240, R252)
- the passives around the I-to-V

The module's DC looks normal (pin 5 −71.2 mV, pin 6 −28.4 mV, pin 17 −1.2 mV). The card's
timeline also changed around then: connector rebuild, capacitor replacement.

Cheapest test still to do: with 1 kHz running, compare the AC on Q204's gate with Q104's. Use a
10× probe; the gate sits behind 10 M.

## Baseline before the swap (pre1126, 11-26, ~50 min warm, chips in original sockets)

ch1 / ch2. pre1123 in brackets.

| Measurement | ch1 (VCA 1, good original) | ch2 (VCA 2, faulty original) |
|---|---|---|
| Pilot gain | −0.30 (−0.52) | −0.16 (−0.03) |
| H2 / H3, 1 kHz −20 dBFS | −79.7 / −124.5 (−88.8) | −68.9 / −116.8 (−85.3) |
| H2, 100 Hz −20 dBFS | −74.2 (−79.2) | −68.0 (−80.6) |
| THD in GR, −8 dBFS, 1 kHz | −69.5 (−71.7) | −66.0 (−73.3) |
| THD in GR, 100 Hz | −67.8 (−69.4) | −65.1 (−70.2) |
| THD in GR, 50 Hz | −66.7 (−68.5) | −64.6 (−69.0) |
| THD in GR, 45 Hz (new) | −66.9 | −64.8 |
| GR depth at −8 dBFS | 5.84 dB (5.71) | 5.85 dB (5.93) |
| Noise 20 Hz–20 kHz | −107.8 dBFS | −107.7 dBFS (rig floor −107.9) |

- **H2 is the same at 45 Hz and 50 Hz,** so it is not mains-related. H3 at 50 Hz is 6 dB higher
  than at 45 Hz on both channels and on the loopback: a 150 Hz hum component in the rig.
- **pre1123's ch1 figure of −88.8 dBc was probably a cold card.**
- **Ch1's DC before the swap,** DMM against card 0 V:
  - R130 wiper −384.6 mV
  - R230 wiper −21 mV
  - pin 8 +0.1 mV
- **The AD2's absolute GRM readings carry an offset** of ≈ −40 mV: −46 mV at −20 dBFS, where the
  gain shows no gain reduction. Use only its steps (≈ −600 mV for −8 dBFS).

## The rebuild in VCA 1

The intent was to replace the faulty VCA 2 module. The owner removed the good **VCA 1** original
instead (see *Where each module sits*). The comparison is still clean: pre1126 has the good
original measured in that same slot.

### Install fault: pin 2 shorted to ground under the pin separator

- **Symptom:**
  - The module passed signal and its DC looked normal.
  - With LIM on, the gain sat high: +6.7 dB, later more.
  - IC102.1 railed the CV: −11.3 V on pin 1, which should mean > 100 dB of attenuation.
  - Pins 2 and 3 read the same DC (0.152 / 0.153 mV), and 2 ↔ 3 read nearly 0 Ω with the power
    off.
- **Mechanism:**
  - Module pin 2 (CV ADJ) is the summing junction of the rebuild's CV inverter: U1 pin 6, R6 20 k
    from the pin 1 buffer, R5 20 k feedback, R2 1 M offset.
  - The card grounds pin 3. A pin 2 short to ground takes away U1B's feedback, so its output goes
    wherever its offset sends it and the core ignores pin 1.
- **Found:** solder under the plastic pin separator. On the carrier the pin 2 net also passes
  within 0.67 mm of ground at U1 pins 5/6, and within 0.3 mm of the ground pours at J1 pad 2 and at
  pad 1 of R2, R5 and R6.
- **Lesson:**
  - On the module, pin 3 is IN+, not ground; module ground is pin 22.
  - Before powering a newly fitted module in the card, check pin 2 ↔ pin 3 and pin 2 ↔ pin 22
    with the power off. They should read kilohms or more.

### Rebuild DC in the card (after the fix, card warm, no signal)

| Node | Rebuild in VCA 1 | Originals |
|---|---|---|
| Pins 18 / 19 | ±10.73 V | ±10.2–10.27 V (VCA 2 original), ±9.92 V (bench module) |
| Pin 5 (BIAS OUT) | −72 mV (+310 mV while shorted) | −58…−96 mV |
| Pin 6 (BIAS IN) | −21 mV | −19.8…−28.4 mV |
| Pin 17 | −1 mV | −1.2 mV |
| CORE_TOP / CORE_BOT | +1.010 / −1.010 V | +0.997 / −1.000 V (bench module) |
| R16 | 0.0–0.1 mV on the Fluke (≈ 48 µV expected; below its resolution) | — |

REF± is ~5 % higher than on the originals. Pin 19 also feeds the threshold divider R131/R132, so
VCA 1's threshold sits a few tenths of a dB from where it was. Check the GR depth at −8 dBFS
against pre1126's 5.84 dB before comparing THD in gain reduction. If it is off by more than
0.2 dB, retrim R132.

### First result (chk1129a, pilot 1 kHz −39 dBFS, card cold, R130 untouched)

| | Rebuild, VCA 1 | Good original, VCA 1 (pre1126) |
|---|---|---|
| Gain | −1.01 dB, steady to 0.01 | −0.36 dB |
| H2 | **−68.1 dBc** | **−86.5 dBc** |
| H3 | ≈ −103 dBc | — |

The rebuild's H2 is **~18 dB worse** than the good original in the same slot. Not an install
fault:
- **The core rails are symmetric to the millivolt** (midpoint 0 mV) with a normal spread, so the
  bias point is right.
- **Bench 8 measured** −58…−65 dBc on the testbed, partly the AD2's floor, and the simulation
  gives ≈ −65.
- **The good original's −86.5** matches its bench 6 figure (0.006 % ≈ −84 dBc).

This looks like the core devices: NPN/PNP or log/antilog mismatch within the SOT-457 pairs, where
the original's discrete pairs are much better balanced. There is no trim for it. Pin 2 moves gain,
not H2, in both the simulation and on bench 8.

### Still to run

1. Warm-up soak until both paths drift < 0.02 dB/min.
2. R130 so in5 reads −0.30 dB (pre1126's value for this slot), logging H2 against the trimmer.
3. post1126: the pre1126 programme repeated, including 45 Hz and the in-GR points. Report by path
   against pre1126, with in6 (VCA 2, unchanged) as the day-to-day control.
4. Optional: fit the removed good original into VCA 2. If in6 then still shows ≈ −70 dBc, VCA 2's
   fault is on the card (Q204 and its bootstrap), not in its module.
