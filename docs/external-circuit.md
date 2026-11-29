# External circuit and applications

What the module needs around it, as the parent Dual Limiter (SC 1.915.700) has it. Back to the [README](../README.md).


Values below are confirmed against the parent schematic —
[`studer_component_1.915.700_info.pdf`](../studer_component_1.915.700_info.pdf), page 3, SC 1.915.700
dated 3.3.83 / 16.7.84. VCA 1's support circuitry there reads: pin 5 → C103 10 µ → node with
R111 10 k to ground → LF353 (IC102.2) + input; − input with R113 10 k to ground and R112 33 k
feedback (gain 4.3); output → D101, cathode at the op-amp → R114 4k7 → node with C104 1 µ and
R115 680 k to ground → pin 6. The I-to-V is R146 3k3 with C105 150 p into an NE5532. The tables
below use the VCA 2 (200-series) designators; the two channels are identical.

### Bias servo loop (required for module operation)

Component values from the parent schematic. The servo must be closed for the module to operate correctly; without it, the log core's bias is undefined.

| Component | Value | Connection |
|---|---|---|
| C203 | 10 µF, 16 V | Between pin 5 of submodule and LF353 + input. **Negative terminal toward pin 5.** AC-couples the BIAS OUT, blocking its negative DC component. |
| R211 | 10 kΩ | LF353 + input to GND. Provides DC bias for the AC-coupled input. |
| R213 | 10 kΩ | LF353 − input to GND. Sets non-inverting gain reference. |
| R212 | 33 kΩ | LF353 output to LF353 − input. Feedback resistor; gain = 1 + 33k/10k = +4.3× (~+12.7 dB). |
| D201 | 1N4148 | LF353 output (cathode) to R214 (anode). One-sided rectification; only allows LF353 to pull pin 6 more negative. |
| R214 | 4.7 kΩ | D201 anode to pin 6 of submodule. Limits charge current to C204 during bias correction events. |
| C204 | 1 µF, 16 V | Pin 6 of submodule to GND. **Positive terminal toward GND.** Reservoir cap for the bias servo's integration. |
| R215 | 680 kΩ | Pin 6 of submodule to GND. Slow discharge path; sets the recovery time constant when D201 is not conducting. |

LF353 powered from ±15 V, with 100 nF ceramic decoupling on each rail.

**Time constants:** attack ~4.7 ms (R214 × C204 = 4.7k × 1µ), recovery ~680 ms (R215 × C204 = 680k × 1µ).

**Capacitor type recommendation:** film capacitors are preferred over electrolytics for both C203 and C204 in a measurement rig. Film caps are non-polarized (eliminating a class of build mistake), have negligible leakage (preserving the long recovery time constant), and are adequately stable over temperature. Physical size is larger but acceptable on perfboard.

### Signal output I-to-V converter (required for measurement)

Pin 17 is a current output and cannot be measured directly. External I-to-V conversion is required.

| Component | Value | Connection |
|---|---|---|
| NE5532 (or LF353) | — | Configured as inverting amp |
| Pin 17 of submodule | — | To opamp − input (virtual ground summing junction) |
| Opamp + input | — | To GND |
| R216 | 3.3 kΩ | Feedback resistor, opamp − input to opamp output |
| C205 | 150 pF | In parallel with R216, HF compensation |

Opamp output is the measurement point. NE5532 is the original parent choice; LF353 works for less demanding measurements.

### CV trim network (required for module bias)

| Component | Value | Connection |
|---|---|---|
| Trim pot | 100 kΩ | Between pin 18 and pin 19 of submodule |
| R129 | 330 kΩ | From trim wiper to pin 2 of submodule (CV ADJ) |

Set wiper to mechanical center for initial power-up. Adjust during calibration.

### R232 is the limiter threshold, not a distortion trim

**Corrected again 2026-11-26.** The card's assembly drawing (info PDF p4) prints the front-panel
labels: R207 = **PPM 2 GAIN**, R232 = **LIM 2 THRESHOLD**, R132 = LIM 1 THRESHOLD, R107 = PPM 1 GAIN.
The specification (p2) lists them as threshold −15…+3 dBu and PPM gain 2.5–27 dB, both adjustable.
R130/R230 are the internal unity trims, **and on the original modules they are also the H2 trim**
(found in the card 2026-11-29; see the update at the end of this section).
The wiper sweeps about −0.2 to −3.2 V and sets how far the audio must swing before the detector
conducts, so it sets the threshold. The hypothesis below about ripple is superseded. See
[in-card.md](in-card.md#the-trimmers-none-of-them-is-a-distortion-trim).

**Corrected 2026-09-24.** Earlier versions of this section (and the testbed built from them) read
C208/R227/R228/R232 as a passive network injecting a copy of the output audio straight into pin 1
to null the core's 2nd harmonic. A 400 dpi reading of the parent schematic (page 3, VCA 2),
confirmed by the owner, shows otherwise:

- C208 (100 µ) couples the I-to-V output into the **limiter's own level detector** — this is a
  feedback limiter sensing its output. R224 and the D202/D203 pair rectify it.
- The R227/R228 junction goes to the **R226/R234 node of the detector**, not to pin 1. R232's wiper
  (pin 19 → R231 22 k → R232 10 k → R233 680 R → GND) puts a small negative DC on that node.
- From there D205/R235/D206 charge **C209 (150 n), which sits on the timing node** with R236 and
  Q206 — not on pin 1.
- **Pin 1 is driven actively:** IC202.1 (LF353) with D208 and R243 forms an ideal-diode follower of
  the C209 node, and R245 (10 k) feeds pin 1. There is no passive CV bus.

So audio reaches pin 1 only as a rectified, time-constant-smoothed envelope. R232 biases the
detector. The owner recalls two service pots on the unit — one for 0 dB, one to "trim the
distortion away". R230 → R229 → pin 2 is the 0 dB one: inside the module pin 2 is U1B's summing
input into a single CV path, and simulation (`testbed/tools/harmonics.py`) shows it moves gain
±3 dB with no effect on H2. R232 is the limiter threshold (see the correction above).

**Update 2026-11-29: the "distortion" pot is R230 (R130 on VCA 1).** Pin 2 reaches only U1B, i.e.
the CV_NEG half of the core, so the trim shifts gain and the balance between the halves together.
The simulation's core is perfectly matched, so it shows no H2 change; real modules have a sharp H2
minimum at one setting. In the card, VCA 2's H2 went −85 / −69 / −80 dBc as its gain went
−0.03 / −0.16 / −0.01 dB, and the owner found the null by turning R230. The SMD rebuild has shown no
such null yet. See [in-card.md](in-card.md#the-unity-trim-nulls-h2-on-the-originals). When trimming
an original, set R130/R230 for minimum H2 with LIM on, not for exact unity.

Consequences:

- No external network nulls the core's H2; the pin 2 trim does, on the originals (update above).
  The bench figures (0.025–0.033 % at unity) were taken with pin 2 on a 10 k pulldown, i.e.
  untrimmed.
- The testbed tests the module alone — servo, I-to-V, CV source, CV ADJ — and carries no part of
  the detector. See [`testbed/plan.md`](../testbed/plan.md).

### Signal input network (matching Dual Limiter application)

| Component | Value | Connection |
|---|---|---|
| Pin 3 (+IN) | — | Tie to GND |
| Series resistor | ~3 kΩ | Between signal source and pin 4 (−IN) |

For initial testing, drive pin 4 directly with a low-impedance source through ~3 kΩ. Pin 3 grounded matches the Dual Limiter's single-ended input configuration.

## Application notes

### As used in the 1.915.700 Dual Limiter

- Two modules per board, one per channel
- Single-ended signal drive (pin 3 grounded, pin 4 active)
- Bias servo with values per the bias servo table
- CV (pin 1) driven by the limiter's detector chain (Q102/Q103 area, IC104.2 RC4559 rectifier, with C108/C208 100 µF reservoir)
- LINK function via parent's pins 28/18 (GRM 1 / LINK 1, GRM 2 / LINK 2) — passive summing of pin 1 nodes through internal 10 kΩ
- Threshold via parent's R107/R207 10 kΩ LIN potentiometers
- Limiter on/off via Q107/Q207 BC560 PNP switches

### As used in 900-series consoles

The same module is used in 900-series console boards (different application, possibly different drive mode). Worth comparing:
- Input drive mode (differential vs. single-ended)
- CV drive method
- Whether the same bias servo network is used or replaced with a console-appropriate variant

## Using it in a 500-series compressor

Written after bench session 6 for the original module; the SMD rebuild has the same pins and needs the same support.

This module is being characterized to enable its use in a 500-series format compressor PCB design.

### Verified design parameters

| Parameter | Value | Source |
|---|---|---|
| Power supply | ±15 V at ~25 mA per rail | Verified at idle |
| Reference outputs | ±9.92 V on pins 18/19 | Verified (bench session 7; earlier ±9.19 V superseded) |
| Audio input | Differential (pins 3, 4) or single-ended (pin 4 with pin 3 grounded) | Schematic + verified |
| Audio output | Current-mode on pin 17, requires external I-to-V converter | Verified |
| CV input | Pin 1, 9.74 dB/V slope, linear at least to +4 V (positive side); negative side characterised to −2 V | Measured (bench 2/3/5) |
| CV polarity | Positive CV = more gain | Measured |
| Bias servo | Required external support: LF353/TL072 + diode + RC network on pins 5, 6 | Verified per schematic |
| CV trim | External 100 kΩ pot between pins 18/19, wiper through 330 kΩ to pin 2 | Per schematic |

### Required support circuitry (mandatory for PCB design)

**Per VCA module:**

1. **Bias servo loop** between pins 5 and 6 (one half of an LF353 or equivalent JFET-input dual opamp, plus C203 10µF, R211 10k, R212 33k, R213 10k, D201 1N4148, R214 4.7k, C204 1µF, R215 680k). Must be physically close to module to minimize noise pickup on the high-impedance servo nodes.

2. **I-to-V converter** on pin 17 (one half of an NE5532 or equivalent low-noise dual opamp, plus R216 3.3 kΩ, C205 150 pF). Sets output level and bandwidth. Inverting topology with virtual-ground input.

3. **CV trim network** between pins 18, 19, and 2 (100 kΩ pot between 18 and 19, wiper through 330 kΩ to pin 2). Sets unity-gain calibration. Could be a service-accessible trim or a fixed divider once calibrated.

4. **Power supply considerations** for 500-series rack:
   - 500-series rack provides ±16 V regulated rails
   - Module needs ±15 V
   - Drop via simple LDO (e.g., 78L15/79L15 in TO-92, or LM317/LM337 with appropriate dropout) or even resistors if current is well-defined
   - Local decoupling: 10 µF + 100 nF per rail near the module

### Architecture options

**For a stereo compressor:** two VCA modules, optionally linked via pin 1 (the LINK/GRM node has internal 10 kΩ summing). 500-series stereo modules typically use 2 slots.

**For sidechain:** the bias servo's diode + RC network is internal to the module's required support. The compressor's separate sidechain (envelope detector, threshold, ratio, attack/release) drives pin 1 with the calculated CV. Can mirror Studer's original detector chain (Q102/Q103 + 4559 rectifier with C108/C208 100µF reservoir) or use a different topology.

**For metering:** pin 1 carries the CV, which is monotonically related to gain reduction. A simple buffer + LED bargraph driver (e.g., LM3915) on pin 1 gives gain reduction metering without affecting the audio path.

### Component count per channel (estimate)

For a basic 500-series compressor channel using this VCA:
- 1× Studer 1.911.290.81 module
- 1× LF353 (bias servo) — uses one half, second half available for other duties
- 1× NE5532 (I-to-V + audio output buffer)
- 1× detector opamp (sidechain)
- 1× envelope/timing opamp (attack/release)
- 5–10 small-signal transistors (sidechain rectifier, switch logic)
- ~20–30 passives (resistors, caps, the trim pots)
- LM3915 + 10 LEDs (GR meter)
- Threshold, ratio, attack, release pots (4 user controls)

Compact and feasible for single-slot mono or dual-slot stereo 500-series build.
