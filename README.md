# Studer 1.911.290.81 VCA — reverse-engineered and rebuilt in SMD

The Studer 1.911.290.81 is the VCA daughterboard in the 1.915.700 Dual Limiter and in 900-series
console boards. No schematic of it was ever published. This project traced one board to a
schematic, checked that schematic against the working module and against simulation, and rebuilt it
as a pin-compatible SMD board. There is also a testbed that carries everything the module needs to
run and be measured.

![SMD board render](production/render.png)

## Status (2026-12-11)

| Area | State |
|---|---|
| SMD boards | **#1 and #2 built and running in the bench Dual Limiter card**, one in each slot, now in the owner's master rack with a 50k dual threshold pot (12k across each gang; [docs/in-card.md](docs/in-card.md)). #3–#5 still to build. 60.25 × 24.30 mm, single-sided 0603, BCM56DS/BCM53DS matched-pair core with a same-die bias replica |
| Post-PCB fix | R29/R32 left off, plus a resistor from R17 pad 2 to pin 19 (REF−), **selected per board** (≈ 500 k on #1, 330 k on #2). Without it H2 is ≈ −58 dBc |
| Measurements | **Testing closed 2026-12-11.** Final comparison, card to card: the bench card with the rebuilds (run R1, 12-10) against the owner's master card with its originals (run `master-std2`, 12-11), both through the full [test set](docs/test-set.md). Table below; full page [docs/report/cards.html](docs/report/cards.html). The in-card A-B-A (originals in the bench card's own slots) was not run |
| Listening | The owner: "they sound really good" |
| Schematic | Matches the traced and probed original on every net (`overlay/compare.txt`) |

## Against the Dual Limiter's datasheet

Studer's datasheet (`studer_component_1.915.700_info.pdf`, *Technical Specifications*) specifies
the whole card. **Two different cards:** rebuilds = the bench card (R1), originals = the owner's
master card (`master-std2`), so card and module differences are not separated. Step 11 (limiter
off, Q105/Q205 bypass the VCA) is each card's control: −0.17 / −0.13 dB against −0.23 / −0.20 dB.
Values are 60 s averages of 2 s blocks ([docs/test-set.md](docs/test-set.md), *Averaging*); ch1 /
ch2 where they differ; 0 dBFS = +18.95 dBu.

| Datasheet figure | Value | Rebuilds (bench card, R1) | Originals (master card) | Step |
|---|---|---|---|---|
| Input impedance | 5.4 kΩ balanced, 2.7 kΩ unbalanced | not measured | not measured | 15 |
| Input overload point | +20 dBu (7.75 Vrms) | not measured | not measured | 16 (rig max +18.95 dBu) |
| Output impedance | < 50 Ω, unbalanced | not measured | not measured | 15 |
| Frequency response | +0/−0.5 dB 30 Hz–15 kHz | within 0.05 dB, 10 Hz–45 kHz | within 0.06 dB, 10 Hz–45 kHz | 4 |
| | +0/−3 dB 2 Hz–200 kHz | beyond the rig's 10 Hz–45 kHz | beyond the rig's 10 Hz–45 kHz | 4 |
| Gain, limiter off | 0 dB | −0.17 / −0.13 dB | −0.23 / −0.20 dB | 11 |
| Output noise, limiter on | −102 dBu | ≤ rig floor (−91.8 unweighted, −93.9 A) | ≤ rig floor (−92.0, −94.1 A) | 7 |
| Output noise, limiter off | −106 dBu | ≤ rig floor (−91.9, −94.0 A) | ≤ rig floor (−91.9, −94.0 A) | 11 |
| Limiting ratio | 20:1 | 28:1 (ch1, low threshold) | 27:1 | 12 |
| Threshold | −15…+3 dBu, adjustable | −14.6…+5.1 dBu | −14.4…+5.1 dBu | 3, 12 |
| Limited output level | −14…+4 dBu, depending on threshold | −13.9…+4.5 / +4.7 dBu | −14.3…+4.3 / +4.1 dBu | 3, 12 |
| Attack time | 1 ms | 1.0–1.5 ms | 1.0–1.5 ms | 13 (8 kHz bursts) |
| Release time | 50 ms…5 s, program-dependent | 50 %: 35 ms (10 ms burst)…2.2 s (5 s burst); 90 %: 1.3…6.7 s | 50 %: 36 ms…2.2 s; 90 %: 1.4…6.9 s | 13 |
| Distortion, 1 kHz −20 dBFS | "negligible" | THD −84 / −77 dBc | −72 / −76 dBc | 6 |
| Distortion, 1 kHz in limiting (−8 dBFS) | | −75 / −78 dBc | −72 / −80 dBc | 6 |
| Distortion, 5 kHz −20 dBFS | | −82 / −76 dBc | −61 / −68 dBc | 5 |
| Stereo tracking | "perfect tracking" when linked | GR within 0.04 dB; link coupling 0.99 both ways | GR within 0.03 dB; coupling 0.99 | 9b, 12L |
| No pumping; regulation by energy content | — | peak-type: pink limits ~11 dB before a sine of the same RMS | the same | 14 |
| Supply | ±15 V, 100 mA (card, both channels) | module ≈ 29 mA per rail, ~2 mA of it the testbed's pots (bench 8) | module 23–24 mA per rail (benches 1, 8) | testbed, not the card |
| PPM section | gain 2.5–27 dB, max +20 dBu, +0/−3 dB 2 Hz–200 kHz | not measured | not measured | 18 |

**What the comparison shows:** the two cards limit alike. Threshold, ratio, knee, attack,
programme-dependent release, the detector type and each module's control law (−102 / −103 mV per
dB) match. The difference is distortion: the master card's ch1 original rises steeply with
frequency (−61 dBc at 5 kHz), while the rebuilds stay at −76…−84 dBc. On ch2 the two are close,
and the original is better at low frequencies (−90 dBc at 20 Hz). Both cards' noise sits at the
rig's floor, so the −102 / −106 dBu figures can't be checked here.

**Not done:** impedances, overload and the PPM section (15, 16, 18; not asked for), the gain-ripple
test (14; ac2 has no two-tone generator), and the power-on point (1).

## The module

- **Topology:** complementary class-AB log-domain VCA. The potted core holds Q4–Q11
  (BC337/BC327). Q1–Q3 are a bias replica that sets the core rails. U1 (RC4559) does CV input
  scaling. U2 (LF353N or TL072, which Studer lists as interchangeable) is the input V-to-I and the
  bias amplifier. U3 (RC4559), U4 (78L62) and Q12/Q13 form the ±9.9 V references.
- **Signal:** voltage in on pins 3/4, current out on pin 17 into an external I-to-V. The gain law
  is ~10 dB per volt on pin 1, and positive CV gives more gain.
- **Needs outside the module:** a bias servo between pins 5 and 6, an I-to-V on pin 17, and a CV
  trim pot across pins 18/19 with its wiper to pin 2. See
  [docs/external-circuit.md](docs/external-circuit.md).

### Pin map (12-pin edge connector)

| Pin | Pad | Function | Notes |
|---|---|---|---|
| 1 | 1 | CV | Gain control, internal 10 k series. Also the LINK/GRM node: tie two modules' pin 1 for stereo |
| 2 | 2 | CV ADJ | Trim input: wiper of a 100 k pot across pins 18/19, through 330 k |
| 3 | 3 | +IN | Grounded in the Dual Limiter (single-ended drive on pin 4) |
| 4 | 4 | −IN | Signal input. A virtual ground |
| 5 | 5 | BIAS OUT | Into the external servo (C203) |
| 6 | 6 | BIAS IN | From the external servo (R214, C204) |
| 17 | 7 | OUT | Signal current into an I-to-V virtual ground |
| 18 | 8 | REF+ | +9.92 V (drifts with temperature) |
| 19 | 9 | REF− | −9.92 V |
| 20 | 10 | −15 V | |
| 21 | 11 | +15 V | |
| 22 | 12 | GND | At the board edge |

Positions 7–16 are not fitted, so Studer's numbering skips them. "Pad" counts the 12 fitted
positions from the pin-1 end, which is how the KiCad symbol and `tools/pin_ohms.py` number them. On
the original, the 78L62's middle (GND) leg ties to −15 V, which is one way to confirm the
orientation of an unknown module.

**Never leave pin 1 floating.** The output clips at the rails.

## The SMD rebuild

- **Core:** Nexperia **BCM56DS / BCM53DS** matched pairs in SOT-457, each holding one gain loop's
  mirror devices on one die, laid out as a 2 × 2 common-centroid block. The bias replica Q1–Q3
  uses the same parts, so the core idles at the original's current
  ([why](docs/design.md#core-bias-is-a-replica-q1q3-must-match-the-cores-die-2026-09-24)).
  C3 is 1 nF to keep U2B stable with the larger die's capacitance.
- **References:** U4 is a TL432-pinout shunt (TL432BIDBZR) set by R51/R47, in place of the
  78L62 series regulator.
- **Passives:** 0.1 % thin-film 0603 throughout. R9 (22 M) is thick film.
  **Decoupling** (C4–C9) is added, which the original does not have.
- **Board:** 60.25 × 24.30 mm. Calipered outline, with J1 pin 1 at 4.00 mm. All parts are on the
  front with parts at Studer's original positions, so it takes one stencil and one reflow. J1 is
  header pins soldered through 1.0 mm plated holes.
- **Build:** stencil, hand placement and hotplate reflow in Sn63/Pb37. Don't park hot air on the
  matched pairs. Wash off the flux, because R8/R9 sit on a JFET input.
- **H2 fix (after the PCB):** R29 and R32 unfitted, plus a resistor from R17 pad 2 to pin 19
  (REF−), fitted by hand and selected per board (≈ 500 k on #1, 330 k on #2). It nulls a DC
  offset in the core that the card's unity trim cannot reach
  ([docs/in-card.md](docs/in-card.md#the-rebuilds-h2-a-core-offset-nulled-by-current-into-q41-11-29--12-07)).
  Clean the flux off that node: the Q41 base is high-impedance and residue there brought in 50 Hz
  hum.

Details and the reasoning behind each choice are in [docs/design.md](docs/design.md). The
toolchain is described in [tools/README.md](tools/README.md) and the fab procedure in
[etofab.md](etofab.md).

## Testbed

`testbed/` holds a through-hole motherboard with one module socket and the module's full external
circuit. It has the servo, the I-to-V, the CV trim, an EXT CV input with a ÷2 divider, and test
points on the main nodes. It carries none of the parent limiter's sidechain. The design notes are in
[testbed/plan.md](testbed/plan.md) and the scripts, including the AD2 measurement scripts, in
[testbed/tools/README.md](testbed/tools/README.md).

**Bring-up check for a new board:**
- supply around 29 mA per rail;
- ~50 µV across R16 (core idle current; ~9 µV means a starved core);
- pin 4 under 10 mV AC with 100 mV in;
- unity gain at CV 0 V.

## Open items

- **The shared H2 wander** (±4 dB on 2 s readings, both channels at once): log ±15 V, REF±, pin 1
  and card 0 V against H2.
- **Boards #3–#5:** build them and select each one's REF− resistor in the card.
- **Not measured:** CV feedthrough and fully differential drive on the module alone; impedances,
  overload and the PPM section on the card.
- **A board revision** should drop R29/R32 and add a footprint for the select resistor.

## Documentation

| Document | Contents |
|---|---|
| [docs/reconstruction.md](docs/reconstruction.md) | Tracing and probing, DC fingerprints, bench 7 forensics (core rails, bias network faults, references drift), simulation against bench |
| [docs/design.md](docs/design.md) | SMD part choices, bias replica, BCM56DS core, layout, outline, sourcing |
| [docs/external-circuit.md](docs/external-circuit.md) | Servo, I-to-V, CV trim, the parent's R232 (limiter threshold), Dual Limiter usage, 500-series notes |
| [docs/test-set.md](docs/test-set.md) | The test plan: comparable runs, every datasheet figure, limiting behaviour, report output |
| [docs/report/cards.html](docs/report/cards.html) | Final card-to-card report, R1 against `master-std2`, from `tools/report.py` |
| [docs/in-card.md](docs/in-card.md) | Original and SMD board in the Dual Limiter card on the Fireface rig: card pin map and trimmers, card faults, op-amp swaps, pre1126 baseline, install short, warm comparison, the unity trim as H2 null, the rebuild's H2 fix (R29/R32 off, per-board resistor to REF−), board #2, the owner's master card |
| [docs/bench-original.md](docs/bench-original.md) | Benches 1–6 on the original module: CV law, frequency response, noise, THD |
| [docs/bench-8.md](docs/bench-8.md) | Bench 8: SMD board #1 and the original on the testbed |
| [docs/build-log.md](docs/build-log.md) | Dated log of every session |
| [state.md](state.md) | Working state and next actions |

## Repository

| Path | What |
|---|---|
| `studer-vca.kicad_*`, `?-section.kicad_sch` | The module: schematic (sheets A CV input, B input and bias, C core, D references), PCB, rules |
| `tools/` | Schematic and PCB generators, part assignment, simulation (`tools/sim/`), fab outputs |
| `production/` | Gerbers, BOMs, placement, Mouser order, render |
| `overlay/`, `pcb-*.xcf`, `studer-vca.jpeg` | Board tracing and the netlist comparison |
| `testbed/` | Testbed schematic, PCB, simulation reports, bench data (`testbed/bench/`) |
| `bench/original/` | Bench 3–6 CSVs of the original module, `analyze_plots.py`, its plots |
| `docs/` | The detailed write-ups above and the comparison plots |
| `audit/` | Dated DRC/ERC snapshots |
| `chassi.dxf`, `Untitled.dxf`, `ac-main.zip` | Not this module: chassis drawings, and the source of the `ac` measurement CLI used in benches 3–6 |

## References

- `studer_component_1.915.700_info.pdf`: Studer Dual Limiter 1.915.700 datasheet, schematic
  SC 1.915.700 (3.3.83 / 16.7.84), card layout and parts list. The parts list gives both VCA
  positions as **1.911.290.81 STUDER VCA-BOARD** and `IC..2 LF353N … TL072` as interchangeable.
  The module itself is drawn as a box.
- Log-domain VCA background: Frey, "Log-Domain Filtering"; Blackmer, US 3,681,618 and 3,714,462;
  THAT 2180 datasheet.
- Nexperia PCN CN-202505034F (Aug 2025): BCM56DS/BCM53DS automotive qualification moves to "-Q"
  part numbers. The standard parts are unchanged.
