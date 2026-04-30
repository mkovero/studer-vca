# Studer 1.911.290.81 VCA Submodule — Reverse-Engineering Reference

Reference document compiled from analysis of parent schematic SC 1.915.700 (Dual Limiter, Studer Regensdorf, dated 3.3.83 / 16.7.84, edition 19. April 1993) combined with physical inspection and pin tracing of the submodule.

The submodule itself has no published schematic. All information below combines what is visible in the parent Dual Limiter schematic (1.915.700) with traced connections on the physical module. Internal topology of the potted block is inferred, not verified.

---

## Module overview

- **Studer part number:** 1.911.290.81
- **Function:** Voltage-controlled amplifier (VCA) submodule, used in the 1.915.700 Dual Limiter and in 900-series console boards
- **Form factor:** Small daughterboard with 12-pin edge connector (pin numbers 1–6 and 17–22, with 7–16 unpopulated)
- **Era:** Schematic dated 1983–84
- **Topology class:** Log-domain (Blackmer-class) translinear VCA with self-contained bias regulation, signal input differential stage, and integrated CV trim references

## Visible components on the daughter board

- 1× potted block (epoxy/compound encapsulated): contains matched transistor array, almost certainly four hand-matched BC337 NPN transistors forming the translinear core. Three TO-92 cases are partially visible at the edges of the potting; additional devices are buried inside.
- 2× RC4559 dual opamps (Texas Instruments / Raytheon): one acts as the differential input stage and V-to-I converter; the other is associated with the output current path and bias generation.
- 1× TL072 (Portugal-marked, dated 41 4XB): JFET-input dual opamp, likely used in the bias reference generator and/or high-impedance buffer for pin 5 (BIAS OUT).
- Several discrete BC-series transistors (TO-92), likely BC560 PNP and possibly BC337 NPN, in non-potted positions; serve as current sources, switches, and reference circuitry around the log core.
- Numerous 1% metal-film resistors (visible by 4-band color coding in green/blue body)
- Small ceramic and film capacitors for compensation
- 2× small red components (look like film caps or possibly zener diodes by package shape)

## Pin map (12-pin edge connector)

| Pin | Function | Direction | Notes |
|---|---|---|---|
| 1 | CV (control voltage) | I/O | Internal 10 kΩ series resistor visible on tracing. Used for both gain control input and as the LINK/GRM (gain reduction meter) tap. The 10 kΩ acts as summing/isolation resistor when two modules' pin 1 nodes are tied together for stereo linking. |
| 2 | CV ADJ | Input | CV trim adjustment input. Driven by external trim network wiper. |
| 3 | +IN | Input | Non-inverting (positive) signal input of the differential input stage. In the Dual Limiter application, this pin is grounded (single-ended operation on pin 4 only). |
| 4 | −IN | Input | Inverting (negative) signal input. In the Dual Limiter, this is the active signal input. |
| 5 | BIAS OUT | Output | Internal bias reference output. Sits at a stable **negative DC voltage** relative to ground at idle (confirmed from C203 polarity in schematic). Drives the external bias servo loop. |
| 6 | BIAS IN | Input | External bias servo input. Receives regulated bias from external LF353 + diode + RC network. Also sits at a **negative DC voltage** at idle (confirmed from C204 polarity in schematic). |
| 17 | Signal output | Output | Current-mode output. Drives a virtual-ground summing junction of an external I-to-V converter (NE5532 in the parent application). |
| 18 | Trim reference A (positive) | Output | Internal reference voltage. **Verified: +9.19 V DC at idle.** Used as positive endpoint for external CV trim. |
| 19 | Trim reference B (negative) | Output | Internal reference voltage. **Verified: −9.19 V DC at idle.** Used as negative endpoint for external CV trim. Together with pin 18, provides symmetric ±9.19 V bipolar reference span. |
| 20 | −15 V | Power | Negative supply rail. |
| 21 | +15 V | Power | Positive supply rail. |
| 22 | GND | Power | Ground / signal common. |

### Pin numbering convention

The connector has 12 physical positions. Studer labels them 1–6 on one bank and 17–22 on the other, with positions 7–16 numerically skipped (not electrically present). This is presumably inherited from a larger standard Studer module connector footprint.

### Notes on pin direction (verified)

- **Pins 18/19 are confirmed outputs** delivering symmetric ±9.19 V references. Verified empirically during first power-up by measuring DC voltages with pins 18/19 disconnected externally — both pins produced stable, distinct DC values, confirming the references-output hypothesis.
- The actual reference voltages (±9.19 V) are slightly less than the previously assumed "±10 V" shorthand. This is consistent with internal regulator dropout from the ±15 V rails. The symmetric design means external CV trim is centered at 0 V with bipolar adjustment range.
- **Implication for test rig:** no external precision regulator needed. Just a 100 kΩ trim pot between pins 18/19 with wiper through 330 kΩ to pin 2.
- The references can drive the modest loads required by the trim network (~92 µA through 100 kΩ pot) without dropping out of regulation.

## Verified DC operating points

Measurements taken from a healthy module on the bench during initial characterization. Use these as a fingerprint for diagnostics.

### First power-up (DC verification only, no bias loop, no signal)

Configuration: pins 3 and 4 grounded through 3 kΩ each; pin 1 grounded through 10 kΩ; pin 2 grounded through 10 kΩ; pins 5, 6, 17, 18, 19 floating but probed.

| Pin | Measured DC | Notes |
|---|---|---|
| 5 (BIAS OUT) | −96 mV | Stable. Negative DC reference, AC-coupled to external servo. |
| 6 (BIAS IN) | −333 mV | Stable. Open-loop value set by internal pulldown. Will change when servo loop is closed. |
| 17 (signal out) | −200 mV, slowly drifting toward 0 V | Drifts because output is current-mode and lacks a defined load (high-Z DMM is wrong load). |
| 18 (+ ref) | +9.19 V | Stable. Confirms output direction. |
| 19 (− ref) | −9.19 V | Stable. Confirms output direction. |
| Current draw | ~23 mA per rail | Consistent with module's share of dual limiter's 100 mA total. Nothing warm. |

### After bias servo loop closed (TL072-based, no signal)

Configuration: as above, plus the bias servo loop connected between pins 5 and 6, with 1 kHz AC injection at C203 stopped (idle).

| Pin | Measured DC | AC | Notes |
|---|---|---|---|
| 5 (BIAS OUT) | −96 mV | 1.1 mV residual | Unchanged DC. AC is internal bias reference's residual ripple/noise. |
| 6 (BIAS IN) | −19.8 mV | quiet | Moved from open-loop −333 mV to −19.8 mV. R215 (680 kΩ) pulls toward ground; submodule's internal pulldown loses the tug-of-war at idle (no AC drive on pin 5). |
| 17 (signal out) | +350 mV, slowly drifting | — | Still drifting with no I-to-V load. Defined operating point only achieved after I-to-V converter is connected. |
| TL072 pin 7 (servo opamp output) | 23.5 mV | quiet | Idle. Diode firmly off (would need ~−620 mV to conduct given pin 6 sits at −19.8 mV). |
| TL072 pin 6 (servo − input) | 5.4 mV | — | Matches expected feedback divider value (output × 10k/(10k+33k) = 0.233 × output). |
| C204/R215 junction | −19.8 mV | — | Identical to pin 6 (no current through R214 at idle). |
| Pins 18, 19 | ±9.19 V | — | Unchanged by servo loop. |

### After I-to-V converter connected on pin 17 (signal applied)

Configuration: as above, plus NE5532-equivalent I-to-V converter on pin 17 (R216 = 3 kΩ used on bench rig instead of schematic's 3.3 kΩ; introduces ~0.83 dB measurement offset vs. parent), 1 kHz sine at 100 mV RMS source level into pin 4 (through 3 kΩ series), pin 1 (CV) grounded through 10 kΩ.

| Measurement point | Value | Notes |
|---|---|---|
| Pin 4 voltage (input) | 48.54 mV AC | Source 100 mV after divider with submodule's input impedance. |
| I-to-V output | 74.72 mV AC | Output of bench I-to-V converter. Clean sine. |
| Voltage gain (pin 4 → I-to-V out) | +3.75 dB | Idle gain at 0 V CV with untrimmed CV ADJ. **Note: this is bench-rig gain; with 3.3 kΩ I-to-V feedback (per parent), absolute number would be 0.83 dB higher.** |
| Idle output noise (no signal) | 1.1 mV AC | Bench noise floor with flying leads. Mostly mains pickup. |

### Caution observed: pin 1 floating

When pin 1 (CV) was disconnected from its 10 kΩ-to-ground tie-down without a replacement source, output rose to **12.9 V AC** (clipping at ±15 V supply rails of the I-to-V converter). Internal pull-up/down resistors at pin 1 floated the CV node to a value commanding maximum gain.

**Lesson:** never leave pin 1 floating during testing. Always have either the 10 kΩ pulldown OR a defined CV source connected. Ideally use both: keep the 10 kΩ pulldown in place AND drive pin 1 through a 1 kΩ series resistor from the CV source — this provides redundant safety against CV source disconnect. (Direct drive without series resistor is also acceptable as long as the 10 kΩ pulldown is in place — the pulldown alone provides the safety net.)

## CV-to-gain transfer function (measured)

Measured during bench session 2 with full rig in operation: 1 kHz sine on pin 4 (75 mV AC at pin 4), CV applied via separate PSU directly to pin 1, output measured at I-to-V converter.

### Measured data

| PSU (V) | I-to-V output (mV AC) | Gain vs. baseline (dB) |
|---|---|---|
| −10 | 1.060 | −39.84 (noise floor) |
| −5 | 1.129 | −39.30 (noise floor) |
| −2 | 11.53 | −19.10 |
| −1 | 34.9 | −9.49 |
| −0.5 | 60.7 | −4.69 |
| 0 | 104 | 0 (reference) |
| +0.5 (V_pin1 = +0.484) | 179.65 | +4.76 |
| +1 (V_pin1 = +0.986) | 313 | +9.58 |
| +2 (V_pin1 = +1.990) | 956 | +19.27 |
| +4 | 8771 | +38.53 |
| +5 (V_pin1 = +4.998) | 12145 | +41.35 (I-to-V clipping) |
| +6 | 12750 | +41.78 (clipping) |
| +7 | 12875 | +41.86 (clipping) |
| +10 | 12938 | +41.90 (clipping) |

### Key findings

**Control polarity:** Positive CV at pin 1 increases gain. Negative CV decreases gain.

**Control law slope:** **9.6 dB/V at pin 1** (≈104 mV/dB), measured in the linear region from −2 V to +2 V. Extracted slopes:
- 0 → −2 V: 9.55 dB/V
- 0 → +2 V: 9.63 dB/V
- −1 → +1 V: 9.54 dB/V

Symmetric to within measurement uncertainty, confirming clean log-domain behavior.

**Active CV range:** approximately **−4 V to +4 V at pin 1** for usable gain control. Outside this range:
- Negative side: gain falls below the bench measurement noise floor (~1.1 mV AC = roughly −40 dB referenced to baseline). The VCA itself probably continues to attenuate further; the noise floor masks it.
- Positive side: I-to-V converter clips at the rails (~12.9 V AC = ~13 V peak limit on ±15 V supply). The VCA itself might continue to amplify further; the I-to-V conversion limits the measurement.

**Idle gain at 0 V CV:** approximately 0 dB referenced to today's baseline (104 mV in, 104 mV out at 1 kHz). Note the absolute idle gain depends on the CV ADJ trim setting (pin 2). With pin 2 grounded (no trim adjustment), the idle gain is whatever the module produces uncalibrated. Calibration to a specific reference would happen by setting CV = 0 V and adjusting the external trim pot for desired output level.

### Interpretation

The 9.6 dB/V slope is much shallower than the canonical Blackmer 6 mV/dB. This indicates Studer divided the external CV by approximately **17×** before reaching the internal log core's control port. Internal core probably runs at the standard 6 mV/dB; external interface sees ~104 mV/dB.

This division provides:
- Better noise immunity on the CV line (17× less sensitive to noise than direct drive)
- Easier external CV generation (volt-level swings instead of millivolt-level)
- Wider tolerance on external CV source quality

**Implication for compressor sidechain design:** a sidechain detector outputting roughly ±2 V swing gives ~40 dB of gain reduction range. Standard envelope-follower outputs in compressors are in this range, so the module interfaces naturally to typical sidechain topologies.

## Design summary for 500-series compressor application

This module is being characterized to enable its use in a 500-series format compressor PCB design.

### Verified design parameters

| Parameter | Value | Source |
|---|---|---|
| Power supply | ±15 V at ~25 mA per rail | Verified at idle |
| Reference outputs | ±9.19 V on pins 18/19 | Verified |
| Audio input | Differential (pins 3, 4) or single-ended (pin 4 with pin 3 grounded) | Schematic + verified |
| Audio output | Current-mode on pin 17, requires external I-to-V converter | Verified |
| CV input | Pin 1, 9.6 dB/V slope, ±4 V active range | Measured |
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

## Bench rig component deviations from schematic

For documentation when comparing bench measurements to parent-board behavior:

| Component | Schematic value | Bench rig value | Effect |
|---|---|---|---|
| R216 (I-to-V feedback) | 3.3 kΩ | 3 kΩ | Bench measurements read 0.83 dB lower than parent for same CV/input. Constant offset; doesn't affect relative measurements. |
| LF353 (bias servo opamp) | LF353 | TL072 | Functional equivalent. No measurable difference in this application. |
| R215 (servo recovery) | 680 kΩ | 680 kΩ (or 510k/820k as available) | Sets recovery time constant. ±25% variation in resistor value gives ±25% in time constant (~510 ms to ~820 ms vs. nominal 680 ms). Doesn't affect characterization measurements. |
| C203, C204 | electrolytic | film (recommended) | Film caps preferred for measurement rig: non-polarized (no orientation mistakes), no leakage to perturb long time constants. |

```
       Differential signal input
                 │
       Pin 3 (+IN) ──┐
                     ├── differential input stage (RC4559, internal)
       Pin 4 (−IN) ──┘
                     │
                     │ [V-to-I conversion]
                     ▼
              Translinear log core
              (potted BC337 quad +
              surrounding bias circuitry)
                     │
                     │ gain controlled by CV at pin 1 / pin 2
                     │ thermal stability via bias loop pins 5/6
                     │
                     │ [I-to-V conversion external on parent]
                     ▼
              Pin 17 (signal output, current)


       Bias regulation loop (external):
       Pin 5 (BIAS OUT, negative DC) → C203 → LF353 +
                                       LF353 amplifies AC by 4.3×
                                       LF353 output → D201 (cathode toward LF353)
                                       → R214 → Pin 6 (BIAS IN, negative DC)
                                       Pin 6 → C204 to GND, R215 (680k) to GND


       CV trim (external):
       Pin 18 (ref) ── R130 (100k pot) ── Pin 19 (ref)
                       wiper → R129 (330k) → Pin 2 (CV ADJ)


       Distortion null trim (external, parent only):
       NE5532 audio output → cap → R135 (10k) → tap → R133 (10k) → R132 (10k pot)
                                                                     wiper
       R132 end A ← R131 (22k) ← Pin 19
       R132 end B → R134 (680R) → GND
       Tap connects to active CV summing circuitry
```

## External circuit requirements (per channel)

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

### Signal input network (matching Dual Limiter application)

| Component | Value | Connection |
|---|---|---|
| Pin 3 (+IN) | — | Tie to GND |
| Series resistor | ~3 kΩ | Between signal source and pin 4 (−IN) |

For initial testing, drive pin 4 directly with a low-impedance source through ~3 kΩ. Pin 3 grounded matches the Dual Limiter's single-ended input configuration.

## Power-up procedure

### First power-up: DC verification only (no signal, no bias loop)

Purpose: verify the module is alive, observe quiescent operating points, confirm pin 18/19 hypothesis.

1. **Photograph any existing trim positions** on the submodule before any disturbance. Document them in case of need to revert.
2. **Tie input pins 3 and 4 to GND** through 3 kΩ resistors (matching parent's input source impedance).
3. **Tie pin 1 (CV) to GND** through 10 kΩ (defined CV input).
4. **Tie pin 2 (CV ADJ) to GND** through 10 kΩ (defined trim input).
5. **Leave pins 5, 6, 17, 18, 19 floating but probed with high-impedance DMM** (e.g., Keysight 34461A on V mode, 10 MΩ input).
6. **Apply ±15 V supply with current limit set to 100 mA per rail.**
7. **Measure and record:**
   - Current draw on +15 V and −15 V rails (expected: well under 50 mA each)
   - DC voltage on pin 5 (expected: stable negative DC, possibly a few volts)
   - DC voltage on pin 6 (expected: stable negative DC, possibly close to pin 5's value but offset)
   - DC voltage on pin 17 (expected: near 0 V)
   - DC voltage on pin 18 (expected: stable DC, hypothesized as positive reference)
   - DC voltage on pin 19 (expected: stable DC, hypothesized as negative reference)
8. **Verify nothing is warm to the touch.**

### Second power-up: bias servo closed

Purpose: bring the module to designed operating state.

1. Power down.
2. Build bias servo loop on perfboard per component table above.
3. Verify LF353 stage works standalone (apply test signal at LF353 + input, verify ~4.3× gain at LF353 output).
4. Verify diode + RC stage works standalone (apply square wave at LF353 input, scope pin-6 side of network for asymmetric attack/recovery).
5. Connect bias loop to submodule pins 5 and 6 with correct cap polarities.
6. Power up.
7. Re-measure all DC voltages from step 7 above. Pin 5 should be similar to before; pin 6 should now sit at a defined value set by the loop.
8. Inject small test signal at pin 4 (e.g., 1 kHz at −20 dBu through 3 kΩ). With a scope on pin 17 (current output, will need a small load resistor to ground for visibility, or build the I-to-V converter), verify signal pass-through.

### Third power-up: full characterization rig

Purpose: enable measurement.

1. Add I-to-V converter on pin 17.
2. Add CV trim network (100 kΩ pot between pins 18/19, wiper to pin 2 via 330 kΩ).
3. Add stiff DC source on pin 1 for CV sweeps (Analog Discovery 2 or bench supply with mV resolution).
4. Proceed to characterization measurements (see below).

## Characterization plan

### Phase 1: black-box electrical characterization

Goal: measure the module's behavior without disturbing the potted block. Reproducible from external pins only.

1. **DC operating point baseline.** Record all pin voltages at idle, as a fingerprint of healthy operation. Compare across modules to identify any unit-to-unit variation. **Done** — see "Verified DC operating points" section above.

2. **CV-to-gain transfer function — coarse exploratory sweep.** Find the active range and polarity of CV control before committing to fine resolution.

   Setup:
   - 1 kHz sine at moderate level (100 mV RMS source) into pin 4 through 3 kΩ series, pin 3 grounded
   - Pin 1 driven by DC source through 1 kΩ series resistor, with 10 kΩ pulldown to ground left in place (redundant safety against source disconnect)
   - Measure output at I-to-V converter
   
   Procedure:
   - Quick scan: CV = 0, ±0.1 V, ±0.5 V, ±1 V, ±5 V (9 points)
   - Identify: polarity (which sign reduces gain), saturation points, approximate active range
   - Refine sweep over the active region with 100 mV steps

3. **CV-to-gain transfer function — automated sweep with 33250A + 34461A.**

   Hardware setup:
   - Agilent 33250A function generator drives pin 1 through 1 kΩ series resistor (10 kΩ pulldown still in place)
   - 33250A: triangle waveform, very slow (e.g., 0.001 Hz = 500-second period), ±10 V amplitude, 0 V offset, high-Z output mode
   - 33250A Sync Out → 34461A external trigger (optional, for phase-locked sampling)
   - 34461A: AC V mode, range to suit (start 1 V), NPLC = 1 (20 ms aperture) or higher for stability
   - 34461A in data logger mode, capturing readings continuously through the ramp
   - 1 kHz, 100 mV RMS sine continuously applied to pin 4 throughout
   
   Stepped alternative for cleaner data: 33250A in arbitrary waveform mode with staircase profile, dwelling at each CV level for 1 s, 50 levels covering ±10 V. DMM readings during dwell periods give clean per-level data.
   
   Output: CSV from 34461A → plot output level (dB) vs. CV → extract V/dB slope, range, polarity.

4. **Frequency response at multiple CV settings.** Sweep frequency 10 Hz – 100 kHz with `thd_tool` at 0 dB, −10 dB, −20 dB, −30 dB gain reduction. Look for bandwidth narrowing at higher GR (typical of log-domain VCAs).
   - Expected: +0/−0.5 dB 30 Hz to 15 kHz at unity gain (per parent datasheet)

5. **THD vs. signal level at fixed CV.** Sweep input level −40 dBu to +20 dBu in 6 dB steps. Record THD and harmonic distribution. Repeat at several CV settings.
   - Class-A behavior: THD relatively constant vs. CV
   - Class-AB/B behavior: THD changes with CV (often improves at higher CV due to higher idle current)
   - 2nd harmonic dominant → log core asymmetry; 3rd harmonic dominant → bandwidth or feedback-related

6. **Output noise vs. CV.** Input grounded, sweep CV, measure output noise floor (A-weighted and unweighted). Distinguishes class:
   - Class-A: noise floor approximately constant vs. CV
   - Blackmer-class (THAT2180-style): noise scales with gain (lower noise at attenuation, higher at unity)

7. **Control feedthrough.** Input grounded, modulate CV with low-frequency sine (10 Hz, ~100 mV pp). Measure CV signal appearing at output. Quantifies how much CV bleeds into audio.

8. **Distortion null trim adjustment.** With moderate signal level (e.g., +10 dBu) and modest gain reduction (~10 dB), adjust R132 (distortion null trim, on parent or replicated externally) for minimum 2nd harmonic. Document trim setting.

### Phase 2: visual + netlist extraction

Goal: capture the topology of the visible (non-potted) circuitry on the daughter board.

1. High-resolution photographs of both sides of the daughter board, with consistent lighting and orthogonal angles.
2. Manual netlist extraction using continuity testing or visual trace following. Document each visible component and its connections.
3. Identify the function of each visible opamp (RC4559 ×2, TL072) and discrete transistor by tracing inputs and outputs.

### Phase 3: characterizing the matched array

Goal: understand the matched transistor characteristics inside the potted block, without (initially) disturbing the potting.

1. Identify the connection pattern from the potted block's exposed leads to the rest of the daughter board. The matched array typically has 12 leads (4 transistors × 3 leads) but routing on the daughter board will combine some (e.g., bases of two pairs commoned).
2. From the netlist, infer the topology: classic Blackmer cell, Frey cell, or other variant.
3. If decapsulation is required (only if a transistor in the array fails), proceed mechanically. Studer's potting compound is typically a soft epoxy or polyurethane that can be picked away with care. Document the layout before disturbing.

### Phase 4: documentation and SPICE model

Goal: produce a reusable artifact for the audio-engineering community.

1. Assemble a complete schematic of the daughter board (visible portion) and a black-box behavioral model of the potted block.
2. Build a SPICE model that reproduces the measured CV-to-gain law, THD, and noise behavior. Validate against measurements.
3. Document trim procedure, calibration values, expected operating-point voltages, and matching tolerances across multiple modules.

## Open questions / verification needed

These items remain inferred from the parent schematic and architectural reasoning, but not yet directly verified:

1. ~~**Pin 18/19 direction.**~~ **VERIFIED:** outputs at ±9.19 V symmetric.
2. **Internal topology of the potted block.** Hypothesis: Blackmer-class translinear cell with four matched BC337 NPN. Verification: requires netlist extraction of daughter board and possibly decapsulation of potting. **Not required for 500-series build use.**
3. **Function of the auxiliary RC4559 and TL072.** Hypotheses: differential input stage / I-to-V converter / bias generator / reference buffer. Verification: trace power, inputs, and outputs of each opamp on daughter board. **Not required for 500-series build use.**
4. **Whether the differential input is truly balanced or just provides single-ended access.** The Dual Limiter uses pin 4 only with pin 3 grounded. The 900-series console application may use both. Verification: test the module driven differentially vs. single-ended and compare CMRR/THD.
5. ~~**CV polarity.**~~ **VERIFIED:** positive CV = more gain.
6. ~~**Active CV range.**~~ **VERIFIED:** approximately ±4 V at pin 1 for usable gain control.
7. ~~**Control law slope (mV/dB).**~~ **VERIFIED:** 9.6 dB/V (~104 mV/dB) at pin 1.

### Still relevant for design quality / spec measurements

8. **Audio quality measurements:** THD vs. signal level at fixed CV; THD vs. CV at fixed signal level; THD spectrum at typical compressor operating point. Determines audio character.
9. **Frequency response at multiple gain settings.** Bandwidth narrowing at high gain reduction is typical of log-domain VCAs and is part of the character.
10. **Noise floor referred to input.** Determines dynamic range spec.
11. **Stereo tracking via pin 1 LINK function.** Verify two modules track within acceptable tolerance when CV nodes are tied.
12. **Multi-module variance.** Compare measurements across multiple modules to characterize manufacturing tolerance.
13. **Dynamic CV response.** With fast CV transitions, are there transients or artifacts? Determines compressor timing behavior.

## Application notes

### As used in the 1.915.700 Dual Limiter

- Two modules per board, one per channel
- Single-ended signal drive (pin 3 grounded, pin 4 active)
- Bias servo with values per the table above
- CV (pin 1) driven by the limiter's detector chain (Q102/Q103 area, IC104.2 RC4559 rectifier, with C108/C208 100 µF reservoir)
- LINK function via parent's pins 28/18 (GRM 1 / LINK 1, GRM 2 / LINK 2) — passive summing of pin 1 nodes through internal 10 kΩ
- Threshold via parent's R107/R207 10 kΩ LIN potentiometers
- Limiter on/off via Q107/Q207 BC560 PNP switches

### As used in 900-series consoles

The same module is used in 900-series console boards (different application, possibly different drive mode). Worth comparing:
- Input drive mode (differential vs. single-ended)
- CV drive method
- Whether the same bias servo network is used or replaced with a console-appropriate variant

## References

- Parent schematic: Studer 1.915.700 Dual Limiter, edition 19. April 1993, BOM dated August 1994
- Datasheet: Studer Professional Audio System Components, Dual Limiter 1.915.700 (date printed 11.12.2006)
- General reference for log-domain VCA topology: Frey, "Log-Domain Filtering"; Blackmer, US Patents 3,681,618 and 3,714,462; THAT Corporation 2180 datasheet (later commercial implementation of similar topology)

## Build status / log

| Date | Status | Notes |
|---|---|---|
| Initial | Pin map established | Confirmed by physical tracing combined with parent schematic |
| Initial | Bias servo design captured | Component values from parent schematic, polarities confirmed |
| Bench session 1 | First DC power-up successful | Module powered safely at 23 mA per rail. Pins 18/19 confirmed as ±9.19 V outputs (matching hypothesis). Pin 17 drift observed (expected without I-to-V load). |
| Bench session 1 | Bias servo loop built and verified | TL072-based servo on perfboard. Standalone test (4.3× gain, asymmetric integration) passed. Connected to module: pin 6 settled at −19.8 mV with loop closed, all DC voltages stable. |
| Bench session 1 | I-to-V converter built (3 kΩ feedback used instead of 3.3 kΩ) | Module signal path verified: 1 kHz, 48.54 mV at pin 4 → 74.72 mV at I-to-V output. Idle gain +3.75 dB at 0 V CV, untrimmed. Idle noise floor 1.1 mV AC. |
| Bench session 1 | Pin 1 floating caution noted | Disconnecting 10 kΩ pulldown without replacement source caused output to clip at 12.9 V AC. Always maintain defined CV. |
| Bench session 2 | CV-to-gain transfer function characterized | Sweep from −10 V to +10 V via separate PSU. Linear region from −2 V to +2 V at 9.6 dB/V symmetric slope. Active range ±4 V. Polarity: positive CV = more gain. Saturation at high gain limited by I-to-V clipping (12.9 V AC); at low gain limited by 1.1 mV bench noise floor. |
| Bench session 2 | Goal reframed: 500-series compressor PCB build | Reverse-engineering complete enough for PCB design. Remaining work shifts to audio quality measurements (THD, frequency response, multi-module variance) for design refinement. |
| | | |

(Use this section to log progress, measurements, and any deviations from the plan.)
