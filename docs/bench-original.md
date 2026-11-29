# The original module on the bench (sessions 1–6)

Measurements of the working original module on the first, hand-wired rig (Fireface + `ac` CLI, perfboard servo and I-to-V). The module has since degraded (see [bench session 8](bench-8.md)), so these are its only healthy figures. Data and plotting script: [`bench/original/`](../bench/original/). Back to the [README](../README.md).

## The rig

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
              (potted BC337/BC327 class-AB
              core + bias replica Q1–Q3)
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


       Sidechain detector and its R232 trim (parent only, corrected 2026-09-24):
       NE5532 audio output → C208 (100µ) → node A ─ R224 (22k) → D202/D203 rectifiers, R225
                                          node A → R227 (10k) → node B ← R228 (10k) ← R232 wiper
       Pin 19 → R231 (22k) → R232 (10k pot) → R233 (680R) → GND
       node B = R226/R234 junction → D205 → R235 → D206 → C209 (150n) timing node, R236, Q206
       C209 node → IC202.1 (+) → D208 ideal-diode follower (R243 feedback) → R245 (10k) → Pin 1
```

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

Symmetric to within measurement uncertainty, confirming clean log-domain behavior. **Refined in bench session 5 to 9.74 dB/V** with proper drive-level matching across +1 V → +4 V; the 9.6 dB/V figure here is an average across the full range that includes a small near-zero knee (see bench 5 for details).

**Active CV range:** approximately **−4 V to +4 V at pin 1** for usable gain control as initially observed. Outside this range:
- Negative side: gain falls below the bench measurement noise floor (~1.1 mV AC = roughly −40 dB referenced to baseline). The VCA itself probably continues to attenuate further; the noise floor masks it.
- Positive side: I-to-V converter clips at the rails (~12.9 V AC = ~13 V peak limit on ±15 V supply). **Bench session 5 confirmed there is no saturation at +4 V CV** — the gain extrapolates linearly to at least +39 dB; the original "+4 V active range" claim was rig-limited, not DUT-limited.

**Idle gain at 0 V CV:** approximately 0 dB referenced to today's baseline (104 mV in, 104 mV out at 1 kHz). Note the absolute idle gain depends on the CV ADJ trim setting (pin 2). With pin 2 grounded (no trim adjustment), the idle gain is whatever the module produces uncalibrated. Calibration to a specific reference would happen by setting CV = 0 V and adjusting the external trim pot for desired output level.

### Interpretation

The 9.6–9.74 dB/V slope is much shallower than the canonical Blackmer 6 mV/dB. This indicates Studer divided the external CV by approximately **17×** before reaching the internal log core's control port. Internal core probably runs at the standard 6 mV/dB; external interface sees ~103 mV/dB.

This division provides:
- Better noise immunity on the CV line (17× less sensitive to noise than direct drive)
- Easier external CV generation (volt-level swings instead of millivolt-level)
- Wider tolerance on external CV source quality

**Implication for compressor sidechain design:** a sidechain detector outputting roughly ±2 V swing gives ~40 dB of gain reduction range. Standard envelope-follower outputs in compressors are in this range, so the module interfaces naturally to typical sidechain topologies.

## Frequency response and THD characterization (bench session 3)

First frequency-domain dataset on the module. Four log-spaced sweeps (20 Hz – 20 kHz, 30 points per sweep) using the `ac` measurement CLI driving the rig through the RME Fireface; one sweep per fixed CV setting on pin 1. Source level −20 dBFS (constant), signal injected on pin 4 with pin 3 grounded (single-ended), I-to-V converter on pin 17 as the measurement tap.

> **CV label caveat (added retroactively after bench session 4).** The bench PSU used here has a constant **+227 mV DC offset**. Pin 1 voltages were therefore +0.23 V higher than the labels below indicate. The 9.6 dB/V slope and all relative measurements are unaffected; the CV-vs-gain absolute reference is shifted (e.g. "0 dB at CV = 0 V" was actually "0 dB at pin 1 ≈ +0.23 V"). Bench session 4 onward uses DMM-measured pin 1 voltage as the canonical CV value.

Raw data files (in `bench/original/`):

| File | CV at pin 1 (PSU command; actual ≈ +0.23 V higher) |
|---|---|
| `plot_20260508_193911.csv` | 0 V (baseline) |
| `plot_20260508_194002.csv` | −1 V |
| `plot_20260508_194057.csv` | −2 V |
| `plot_20260508_194158.csv` | +1 V (Fireface ADC at clipping) |

CSV columns: `freq_hz, drive_db, out_vrms, out_dbu, fundamental_dbfs, in_vrms, in_dbu, thd_pct, thdn_pct, noise_floor_dbfs`. `out_*` is the analyser source level (constant); `in_*` is the measurement input (DUT output via the I-to-V converter).

### Calibration caveat

Fireface I/O calibrated against a balanced reference; the bench rig grounds the cold side of both source and input (single-ended drive). The cold-grounding affects source and measurement legs symmetrically, so **gain ratios and THD percentages remain valid**; only absolute dBu numbers can be off by up to ~6 dB depending on output-stage topology. All numbers below are quoted as the analyser reports them.

### Gain cross-check vs. bench session 2

Sampled at the 904 Hz row of each sweep (closest log-bin to nominal 1 kHz):

| CV (V) | Gain at 904 Hz (dB) | Bench session 2 result | Δ (dB) |
|---|---|---|---|
| −2 | −19.42 | −19.10 | −0.32 |
| −1 | −9.62 | −9.49 | −0.13 |
|  0 | 0.0 (ref) | 0 | — |
| +1 | +10.30 | +9.58 | +0.72 (ADC near clipping) |

Slope across −2…+1 V: ≈9.7 dB/V — consistent with the previously measured 9.6 dB/V to within 1%. Reproducibility across rigs and methods is good; the log-domain transfer behaviour is robust.

### Frequency response

`in_dbu` varies less than ±0.5 dB across 100 Hz – 12 kHz at every CV setting. No bandwidth narrowing visible at higher gain in the 100 Hz – 20 kHz band — consistent with the parent datasheet's +0/−0.5 dB / 30 Hz – 15 kHz spec. The high end remains clean to 20 kHz at all measured CV settings.

Below 100 Hz the analyser's artefact floor dominates (see the THD note below) and the genuine LF rolloff of the DUT cannot be assessed from this batch.

### THD vs. frequency

**Corrected 2026-10-31: this column is the analyser's, at every frequency.** It was first read as
an artefact below 100 Hz and genuine DUT performance (< 0.1 %) above. The same THD-vs-frequency
curve appears in all four files here and all five of bench 5 (log-THD correlation 0.93–1.00), across
60 dB of gain and 30 dB of drive: ~50 % at 20 Hz, 1.1–1.4 % at 25–65 Hz, 0.19 % at 442 Hz,
0.005–0.02 % elsewhere, `−0.0` above 12 kHz. A curve that ignores both gain and level is not the
module's. The module's THD comes from bench session 6's fixed-frequency level sweeps.

### Noise floor

`noise_floor_dbfs` tracks gain 1:1 across CV settings. At the 904 Hz row:

| CV (V) | Noise floor (dBFS) | ΔdB vs. CV = 0 |
|---|---|---|
| −2 | −51.7 | −19.4 |
| −1 | −41.9 |  −9.6 |
|  0 | −32.3 |    0 |
| +1 | −22.0 | +10.3 |

The 1:1 tracking with gain says the analyser is reading **source-side noise (DAC + cabling) amplified by the DUT**, not DUT-intrinsic noise. To characterise the module's own noise contribution, a shorted-input sweep (pin 4 grounded through the source-side resistor, no signal) is needed — that's a follow-up.

### Rig headroom ceiling

At CV = +1 V the fundamental sits at `−1.28 dBFS` at peak. The +2 V / +4 V / +5 V CV points characterised in bench session 2 cannot be replicated with the present rig — Fireface ADC clips first. To extend the AC-domain characterisation into the high-gain region, either drop source level (e.g. to −30 dB) or insert a pad ahead of the Fireface input.

### Carry-forwards

- ~~**Shorted-input noise sweep** to separate DUT noise from source noise.~~ → done in bench session 4.
- **High-CV AC sweeps with attenuator/lower drive** to extend AC characterisation into the +2…+4 V CV region already mapped in bench session 2.
- **LF analyser improvements** before any genuine LF rolloff data on the DUT can be claimed.
- THD from these sweeps is not usable (above).

## Noise floor characterization (bench session 4)

DUT-intrinsic output noise measured with input physically shorted (Fireface DAC unplugged from the pin 4 source resistor; that resistor's free end jumpered to GND). Input impedance preserved (pin 4 still sees 3 kΩ to GND). Full sweep across CV operating range.

### Rig configuration

- Pin 4 (−IN): tied to GND through 3 kΩ. **DAC physically removed from the circuit.**
- Pin 3 (+IN): tied to GND directly.
- Pin 1 (CV): bench PSU drives directly, with 10 kΩ pulldown to GND. DMM (Keysight 34461A over SCPI) connected at this node, reading both DC and AC.
- Pin 2 (CV ADJ): 10 kΩ pulldown to GND (no trim network on this rig).
- Pins 5/6: bias servo loop unchanged from session 3.
- Pin 17: I-to-V converter (NE5532, R216 = 3 kΩ, C205 = 150 pF) → Fireface ADC.
- Pins 18/19: floating (no trim, no load).

### Method

```
ac plot 20hz 20khz -120dbfs 10ppd
```

Drive level is irrelevant since the DAC is physically disconnected; `-120dbfs` was chosen for safety. The `in_vrms` column gives DUT output noise directly. The `fundamental_dbfs`, `thd_pct`, and `thdn_pct` columns are nonsense in this context (no real fundamental) and are ignored.

Five CV settings, DMM-verified at every step. Files in working directory:

| File | PSU command | DMM pin 1 (V) |
|---|---|---|
| `cvminus2-runB-1p98962V.csv` | −2 V | −1.98962 |
| `cvminus1-runB-0p985V.csv` | −1 V | −0.98549 |
| `cv0-runB-227mV.csv` (drive −80) | 0 V | +0.227 |
| `cv0-runB-silent-227mV.csv` (drive −120) | 0 V | +0.227 |
| `cv1-runB-0p986V.csv` | +1 V | +0.98598 |
| `cv2-runB-1p990V.csv` | +2 V | +1.98998 |

The two `cv0-runB-*` files capture the same operating point at different drive levels — verifying drive-level invariance with the DAC unplugged (results within 0.5 % of each other).

### DUT output noise vs. CV

All values measured at the I-to-V converter output (= DUT pin 17 current × 3 kΩ feedback), 904 Hz row of each sweep. Spectrum is essentially flat across 20 Hz – 20 kHz at every CV (variation <±2 µV across all 30 frequency bins).

| DMM pin 1 (V) | Approx. gain (dB) | DUT-out noise RMS | dBu | dBFS |
|---|---|---|---|---|
| −1.990 | ~−19 | **39 µV** | −85.93 | −104.6 |
| −0.985 | ~−9 | 130 µV | −75.49 | −94.2 |
| +0.227 | ~+2 (with PSU offset) | 139 µV | −74.95 | −93.6 |
| +0.986 | ~+10 | 143 µV | −74.69 | −93.4 |
| +1.990 | ~+20 | **161 µV** | −73.62 | −92.3 |

Dynamic range across the full +20 to −19 dB gain span: **~12 dB** of noise variation, with most of that change concentrated in the lowest-gain region.

### Comparison with bench-3 −80 dBFS sweep at CV ≈ 0 V

| Source state | `in_vrms` at 904 Hz | `noise_floor_dbfs` |
|---|---|---|
| DAC connected, drive −80 dBFS (bench 3 noise reference) | 717 µV (mostly residual fundamental) | −85.94 |
| DAC unplugged, fully silent (bench 4 Run B) | 139 µV (pure noise) | −88.19 |

The 2.3 dB gap in `noise_floor_dbfs` is the contribution of DAC-amplified noise at unity gain. **DUT-intrinsic noise dominates**, but DAC noise is not negligible — within ~2 dB of the DUT floor.

### Noise on the CV line itself

Bench DMM in AC-V mode at the CV PSU node (= pin 1 directly) reads **2.94 mVrms residual AC** at idle with PSU set to 0 V. This is noise on the CV path that, through the 9.74 dB/V slope, modulates audio gain at any non-zero signal level:

- AM modulation depth ≈ (CV noise) × (slope in nat/V) = 2.94 mV × ln(10)/20 × 9.74 = 3.30 × 10⁻³ ≈ **−49.6 dBc**

So at typical signal levels, expect AM-noise sidebands at roughly −50 dBc from the CV PSU's residual AC. A simple RC low-pass on the CV input (e.g., 1 kΩ + 100 nF, fc ≈ 1.6 kHz — well above audio CV slewing requirements for compression) would cut this dramatically. A cleaner bench PSU would do the same job at the source.

### Interpretation

The output noise vs. CV curve is **not** classic Blackmer (where output noise tracks gain 1:1) and **not** classic class-A (where output noise is constant). It plateaus at ~130–160 µV across CV = −1 V to +2 V (a ~30 dB gain span where noise barely budges, ~1.5 dB), and only drops sharply (10 dB) at CV = −2 V where the gain attenuation finally pulls the gain-coupled noise below an apparent post-gain floor.

Most consistent with: a **fixed post-gain noise floor** (DUT output stage and/or I-to-V chain combined) that dominates across most of the operating range, plus a gain-coupled component that becomes visible only at deep attenuation.

### Practical implications for compressor design

1. **Output noise sets dynamic range.** Floor of ~140 µV at the I-to-V output, with a +4 dBu line driver downstream (max ~1.23 V RMS), gives an unweighted dynamic range of **~78.9 dB**. A-weighting and band-limiting will improve this by another ~3–5 dB.
2. **Gain-noise modulation is small.** Across the typical compressor working range (CV +1 → −1 V = +10 → −10 dB), output noise changes by <1 dB. Across deeper compression (down to −20 dB GR), modulation is still under 12 dB and concentrated at heaviest GR — exactly when masking is highest. Audibly, this is benign.
3. **CV path filtering is worth doing.** A small RC on pin 1 (or a battery-clean CV source) eliminates the −50 dBc AM-noise floor from the bench PSU, at no cost to compressor responsiveness.

## Extended high-CV gain characterization (bench session 5)

Stitched-drive AC sweep covering CV pin 1 = +0.25 V → +4 V to extend the bench-3 dataset (which was rig-limited to +1 V CV by ADC clipping). Each sweep uses a drive level chosen to keep the I-to-V output well below ADC clipping while staying clear of the noise floor. Frequency response (20 Hz – 20 kHz, 30 points/decade), 904 Hz row used for the gain numbers.

### Method

Same rig as bench session 3 (DAC reconnected). For each CV step, drive level is reduced 10 dB per +1 V CV step to compensate for the ~10 dB/V gain. Two overlap rows verify stitching consistency (same CV at two different drive levels should give the same gain).

| File | DMM pin 1 (V) | Drive (dBFS) | Source out (dBu) |
|---|---|---|---|
| `cv0-baseline-20dbfs-253mV.csv` | +0.253 | −20 | −1.34 |
| `cv1-30dbfs-985p93mV.csv` | +0.986 | −30 | −11.34 |
| `cv2-30dbfs-1p99023V.csv` | +1.990 | −30 | −11.34 |
| `cv3-40dbfs-2p99403V.csv` | +2.994 | −40 | −21.34 |
| `cv4-50dbfs-3p99570V.csv` | +3.996 | −50 | −31.34 |

### Results

Gain at 904 Hz (= `in_dbu` − `out_dbu`):

| Pin 1 (V) | Gain (dB) | THD% | `fund_dbfs` |
|---|---|---|---|
| +0.253 | +0.17 | 0.017 | −12 |
| +0.986 | +10.02 | 0.031 | −12 |
| +1.990 | +19.83 | 0.017 | −2 |
| +2.994 | +29.58 | 0.016 | −2 |
| +3.996 | +39.34 | 0.020 | +0 |

(Note: `fund_dbfs` reports with a constant ~+8 dB offset relative to `in_dbu`-derived dBFS in this `ac` build — interpret it as a relative clipping indicator, not an absolute level. Actual ADC dBFS is `in_dbu − 18.66`.)

### Slope analysis

Between adjacent CV points:

| Δ Pin 1 (V) | Δ gain (dB) | Slope (dB/V) |
|---|---|---|
| +0.253 → +0.986 | +9.85 | 13.4 (transitional, near-zero region nonlinearity) |
| +0.986 → +1.990 | +9.81 | 9.77 |
| +1.990 → +2.994 | +9.75 | 9.71 |
| +2.994 → +3.996 | +9.76 | 9.74 |

The first transition is steeper (~13 dB/V) because the +0.253 V baseline is within a few hundred mV of the curve's centre — there's a small nonlinearity around CV = 0 V that bench session 2 hinted at but didn't resolve. From +1 V onwards the slope is **9.74 ± 0.04 dB/V** — substantially flatter than the previously-published 9.6 dB/V (which was an average across the transitional region) and remarkably linear over the full +1 V → +4 V span.

### THD vs. CV

**Corrected 2026-10-31.** This once read "THD at 904 Hz drops from 0.17 % at low CV to 0.02 % at
high CV". The files say otherwise: the 904 Hz rows give 0.017, 0.031, 0.017, 0.016 and 0.020 % (table
above, now corrected), with no trend across 40 dB of gain; the 0.16/0.17 % were transcription errors.

More to the point, **these frequency sweeps do not measure the module's THD at all.** The THD-vs-frequency
column has the same shape in all five bench 5 files and the four bench 3 `plot_*` files (log-THD
correlation 0.93–1.00 between any two), across −20…+40 dB of gain and 30 dB of drive: ~1.2 % below 85 Hz,
0.19 % at 442 Hz, 0.005–0.02 % elsewhere, 0 above 12 kHz. A curve that ignores both gain and level is the
analyser's. The only THD-vs-gain evidence from the original is bench session 6's fixed-1 kHz level
sweeps (0.025–0.033 % at unity, 0.0055–0.013 % at +10 dB), which do differ with CV.

### Active range update

Session 2 published the active CV range as "approximately −4 V to +4 V at pin 1" based on observed I-to-V clipping and bench noise floor. With proper drive-level matching (this session), there is **no observable saturation at pin 1 = +4 V** — the gain extrapolates cleanly to higher CVs. The actual upper limit of linear operation lies above +4 V; we just stopped sweeping there because pin 1 = +4 V already gives +39.3 dB gain, well past anything a real compressor application would use.

The negative side remains characterised only to pin 1 = −2 V (bench 3) due to drive headroom — extending it would require either signal-source amplification or an alternative measurement topology.

### Practical implications for compressor design

1. **Effective gain range is at least +40 dB,** not the +30 dB suggested by "±4 V × 9.6 dB/V." For typical compressor applications (max GR ~30 dB) this is comfortable headroom.
2. **The 9.74 dB/V slope** is the better number to use for sidechain CV scaling. Sidechain output of ±2 V → ±19.5 dB GR, ±3 V → ±29 dB GR.
3. **The CV = 0 V "knee" exists.** A small (~0.5 dB) nonlinearity within ±0.3 V of pin 1 = 0 V means the trim-to-unity-gain calibration should be done at the actual operating bias point, not extrapolated from far-away points.

## THD vs. signal level (bench session 6)

`ac plot level` sweep at fixed frequency (1 kHz), 30 logarithmically-spaced drive levels per sweep. Two sweeps captured: at unity gain (CV pin 1 = +5.5 mV, essentially 0 V) and at +10 dB gain (CV pin 1 = +0.986 V). Same rig as session 5.

### Method

```
ac plot level -40dbfs 0dbfs 1khz 30steps   # CV = 0 V
ac plot level -50dbfs -10dbfs 1khz 30steps # CV = +1 V (drive range capped to keep output below ADC clip)
```

Output files: `level-cv0-1khz-5p5mV.csv`, `level-cv1-1khz-985p85mV.csv`. Note the column naming: `out_vrms` is the analyser source (DUT input), `in_vrms` the DUT output.

### Results

**CV = 0 V (unity gain).** Clean range from −40 dBFS source to +6 dBFS source (= source ≈ +6 dBu, output ≈ +6 dBu). THD floor essentially flat at 0.025–0.033 % across that 46 dB span. Knee at output +9 dBu (THD jumps to 0.57 %), hard rail-clip at output +10.5 dBu (NE5532 limit on ±15 V — DUT itself can produce more current than the I-to-V can swing).

**CV = +1 V (+10 dB gain).** Gain locked at +10.04 ± 0.05 dB across the entire 30 dB clean range. THD floor measurably **lower**: 0.0055 – 0.013 %, with the best point at 0.0055 % at output +7.7 dBu. Same hard ceiling at output +10.7 dBu.

| Setting | THD floor | Best-point THD | Output knee | Hard clip |
|---|---|---|---|---|
| CV = 0 V (unity) | 0.025–0.033 % | 0.022 % @ +8 dBu | +9 dBu | +10.5 dBu |
| CV = +1 V (+10 dB) | **0.0055–0.013 %** | **0.0055 % @ +7.7 dBu** | +9 dBu | +10.7 dBu |

### Headline finding: THD scales **inversely** with CV

At +10 dB gain, THD is **3–6× lower** than at unity. The translinear log-domain core's bias current scales with gain, so the cell operates at higher Vbe and runs more linearly when amplifying. By extrapolation, the module distorts *more* under attenuation — but at heavy GR the signal level itself is reduced, so absolute distortion power at the output remains low.

These are the module's own figures: the parent's R232 is the limiter's threshold trim, not a null on the module (see [external circuit](external-circuit.md#r232-is-the-limiter-threshold-not-a-distortion-trim)). They were taken with pin 2 on a 10 k pulldown; in the card the pin 2 unity trim also nulls H2 on the originals ([in-card.md](in-card.md#the-unity-trim-nulls-h2-on-the-originals)).

This is an unusually friendly characteristic for a compressor application: minimum distortion happens during make-up gain (when signal level is highest at the output) and during heavy attenuation the increased % THD is masked by signal-level reduction.

### Output ceiling is rig-limited, not DUT-limited

Both sweeps hit hard clip at output ≈ +10.5–10.7 dBu, which is the NE5532's output rail-clip on the ±15 V supplies powering the I-to-V converter (typical NE5532 swing is to within ~2 V of rails → ±13 V peak → 6.5 V RMS sine → +18.5 dBu absolute max, but real-world clean swing is closer to +10 dBu). The DUT's pin 17 can sink/source more current than what the 3 kΩ feedback turns into +10 dBu of voltage swing. To raise the ceiling on a final PCB, options are:

- **Higher I-to-V supply rails** (e.g. ±18 V) → adds ~+2 dB of headroom.
- **Smaller I-to-V feedback resistor** (e.g. 1.5 kΩ instead of 3 kΩ) → halves voltage gain, doubles current handling, but the resulting unity-gain point and THD characteristics need re-measurement.
- **Different op-amp with rail-to-rail output** (with low input voltage noise) → +2–3 dB headroom on the existing rails.

### Practical implications for compressor design

1. **Operating reference: −12 to −6 dBu output** (well into the THD-floor flat region) gives ~+18 to +24 dB peak headroom to soft knee and ≥+22 dB to hard clip. Comfortable for +4 dBu nominal pro-line operation with realistic peak content.
2. **THD performance is excellent** across the operating range: better than 0.03 % at unity, better than 0.013 % at +10 dB gain — both within the audibility threshold for harmonic distortion on most program material.
3. **Knee is sharp.** 2 dB above the knee point gives 5–10× THD increase. Compressor PCB design should target peak output ≤ +6 dBu to stay well clear.
4. **The minimum-noise operating point is at high gain**, not unity. If the compressor's downstream stage has a noise floor that benefits from higher signal at this VCA's output, designing for ≥0 dB gain at idle (with the trim) gives a measurably cleaner system.

## Plots

`bench/original/analyze_plots.py` (`uv run bench/original/analyze_plots.py`) reads every CSV in its own directory and writes the four PNGs below next to them. Bench 3's THD column is not plotted (analyser artefact, above). Self-contained (stdlib `csv` + matplotlib via `uv` script-header dependency declaration); rerun any time new CSVs are added.

### CV-to-gain transfer function

![CV-to-gain transfer function](../bench/original/fig_cv_vs_gain.png)

Bench 2 (DC, single-frequency sweep, PSU-commanded CV) and bench 5 (AC stitched-drive, DMM-verified pin 1) overlaid on a 9.74 dB/V reference line. The two methods agree everywhere except the small knee around CV ≈ 0 V. No saturation at +4 V CV.

### Frequency response across CV settings

![Frequency response](../bench/original/fig_freq_response.png)

Bench 3, four CV settings overlaid. Flat ±0.5 dB across 100 Hz – 12 kHz at every gain. The +1 V trace (red) is at the rig's ADC clipping ceiling, hence the slight low-frequency droop — that's the analyser, not the module.

### DUT-intrinsic output noise vs. CV

![Output noise vs CV](../bench/original/fig_noise_vs_cv.png)

Bench 4 (input shorted, DAC unplugged). Plateau at ~130–160 µV across CV = −1 V to +2 V (a 30 dB gain span where noise barely budges), cliff drop to 39 µV at CV = −2 V. Pattern indicates a fixed post-gain noise floor rather than Blackmer-class input-referred noise.

### THD vs. signal level

![THD vs level](../bench/original/fig_thd_vs_level.png)

Bench 6, log-y. CV = 0 V (blue) sits on a 0.025–0.033 % THD floor; CV = +1 V (orange) sits 3–6× lower at 0.005–0.013 %. Both spike up at output ≈ +9 to +10 dBu — the I-to-V's NE5532 hitting its ±15 V rails, not DUT clipping.
