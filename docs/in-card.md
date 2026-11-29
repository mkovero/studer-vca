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

### The trimmers: the unity trim is also the distortion trim

| Trimmer | Front panel label | What it does |
|---|---|---|
| R107 / R207, 10 k LIN | PPM 1 / PPM 2 GAIN | Gain of the PPM output stage (IC101.2 / IC201.2 feedback); spec 2.5–27 dB |
| R132 / R232, 10 k | LIM 1 / LIM 2 THRESHOLD | Detector offset. Pin 19 (REF−) → R231 22 k → R232 → R233 680 Ω → 0 V; the wiper biases the rectifier input through R228. Spec −15…+3 dBu |
| R130 / R230, 100 k | internal | Unity gain **and H2 null**: module pin 2 (CV ADJ) via R129 330 k from a pot across REF± (pins 18/19) |

The owner remembered a "trim the distortion away" adjustment. **It is R130 / R230** (corrected
2026-11-29, see [The unity trim nulls H2 on the originals](#the-unity-trim-nulls-h2-on-the-originals)).
Pin 2 enters only U1B, i.e. only the CV_NEG half, so the trim moves gain and the balance between
the core halves together. [external-circuit.md](external-circuit.md) used to call R232 the
distortion trim; R232 is the threshold.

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

## Ch2 (VCA 2): H2 followed its trim, not a fault

**Resolved 2026-11-29.** This section first read as a steady fault. It is not one: ch2's H2 follows
R230 (see [The unity trim nulls H2 on the originals](#the-unity-trim-nulls-h2-on-the-originals)).
After a small R230 nudge, post1129 measured −79.6 dBc. The record below stands as what was tried.

On 11-23 ch2 measured H2 −85.3 dBc (1 kHz, −20 dBFS). On 11-26 it read −69…−72 dBc at every level
and frequency below threshold, with its gain −0.16 dB against −0.03 on 11-23.

| Swap (11-26) | ch2 H2, 1 kHz −20 dBFS | Verdict |
|---|---|---|
| none (h21126a) | −70.6 | — |
| IC203 ↔ IC103 (sw1126a) | −72.6 | not IC203 |
| + IC201 ↔ IC101 (sw1126b) | −71.7 | not IC201 |
| + IC202 ↔ IC102 (sw1126c) | −68.5 | not IC202 |

All six op-amps were then returned to their own sockets. The module's DC looks normal (pin 5
−71.2 mV, pin 6 −28.4 mV, pin 17 −1.2 mV).

## Baseline before the swap (pre1126, 11-26, ~50 min warm, chips in original sockets)

ch1 / ch2. pre1123 in brackets.

| Measurement | ch1 (VCA 1, good original) | ch2 (VCA 2, original, trim off its null) |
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

The intent was to replace the VCA 2 module, then thought faulty. The owner removed the good **VCA 1** original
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
the original's discrete pairs are much better balanced. The warm result below confirms the gap;
whether R130 can null it is still open (see the next sections).

### Warm result (trim1129 and post1129, 11-29)

**trim1129:** four R130 settings, gain −1.16…+0.02 dB, gave H2 −59…−62 dBc (1 kHz −20 dBFS), with
a shallow best near −0.13 dB. The owner left R130 at unity.

**post1129:** the pre1126 programme repeated, card warm, against pre1126 for the same slot. in6
(VCA 2, same original module) is the control.

| Measurement | in5: original (pre1126) → rebuild | in6: VCA 2, pre1126 → post1129 |
|---|---|---|
| Gain, 1 kHz −20 dBFS | −0.30 → +0.03 | −0.16 → −0.01 |
| H2, 1 kHz −20 dBFS | −79.7 → **−58.9** | −68.9 → −79.6 |
| H2, 100 Hz −20 dBFS | −74.2 → −58.2 | −68.0 → −76.9 |
| H3, 1 kHz −20 dBFS | −124.5 → −122.6 | — |
| THD in GR, −8 dBFS, 1 kHz | −69.5 → −58.1 | −66.0 → −72.0 |
| THD in GR, 100 Hz | −67.8 → −57.6 | −65.1 → −70.2 |
| THD in GR, 50 Hz | −66.7 → −57.7 | −64.6 → −68.3 |
| THD in GR, 45 Hz | −66.9 → −57.5 | −64.8 → −68.8 |
| GR depth at −8 dBFS | 5.84 → 5.89 dB | 5.85 → 5.95 dB |
| Noise 20 Hz–20 kHz | at the rig floor | at the rig floor |

- **The rebuild regulates like the original:** GR depth, H3, gain stability and noise all match.
- **Its H2 is ≈ −58 dBc, flat across level and frequency,** 10–21 dB above the original. Flat dBc
  is the signature of the two core halves running at slightly different gains: −58 dBc ≈ ±0.3 %.
- **The REF± shift did not move the threshold** enough to matter: GR depth is within 0.05 dB, so
  the in-GR THD compares directly.

## The unity trim nulls H2 on the originals

The simulation said pin 2 moves gain without touching H2. That holds only for a perfectly matched
core. The card data say otherwise:

| Module | Date | Gain, 1 kHz −20 dBFS | H2 |
|---|---|---|---|
| VCA 2 original | 11-23 | −0.03 dB | −85.3 dBc |
| VCA 2 original | 11-26 | −0.16 dB | −68.9 dBc |
| VCA 2 original | 11-29, after an R230 nudge | −0.01 dB | −79.6 dBc |
| VCA 1 original | 11-23 (cold) | −0.52 dB | −88.8 dBc |
| VCA 1 original | 11-26 (warm) | −0.30 dB | −79.7 dBc |

**The owner then confirmed a sharp H2 minimum on VCA 2 by turning R230** (11-29, own source and
meter; numbers not logged). So on the originals R130 / R230 is the distortion trim. Pin 2 shifts
only the CV_NEG half; with real device mismatch, H2 has a minimum at one setting, and the gain
lands wherever that minimum is. The null is narrow: about 0.13 dB of gain separates −85 from
−69 dBc. Studer's spec fixes gain only with LIM off (the bypass), so trimming for minimum H2 with
LIM on costs nothing on paper.

**The rebuild has shown no comparable minimum yet.** trim1129 was too coarse to rule out a null
that narrow and never went above unity. If the rebuild's halves differ in scale (the 1 Ω sense
resistors R16/R26 vs R25/R35, ratios inside the dual-transistor pairs) rather than by an offset, a
single DC trim cannot null H2, and the best setting would move with level.

## Still to run

1. Fine R130 sweep on the rebuild: gain −0.4…+0.6 dB in ≤ 0.02 dB steps held ~6 s, then coarse to
   ±2 dB, every point logged (H2, H3, gain). 1 kHz −20 dBFS, max −20 dBFS.
2. If no null: H2 at −35 / −30 / −25 / −20 dBFS at the best setting, LIM on, all below threshold.
   Flat dBc means an offset-type imbalance; a minimum that moves with level means a scale mismatch.
3. Repeat the R230 sweep on VCA 2 with logging: null depth, width, gain at the null, wiper DC.
4. Retrim VCA 2 for minimum H2 and re-take its baseline; consider the same for any original that is
   refitted.
