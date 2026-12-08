# Studer 1.911.290.81 VCA — reverse-engineered and rebuilt in SMD

The Studer 1.911.290.81 is the VCA daughterboard in the 1.915.700 Dual Limiter and in 900-series
console boards. No schematic of it was ever published. This project traced one board to a
schematic, checked that schematic against the working module and against simulation, and rebuilt it
as a pin-compatible SMD board. There is also a testbed that carries everything the module needs to
run and be measured.

![SMD board render](production/render.png)

## Status (2026-12-08)

| Area | State |
|---|---|
| SMD boards | **#1 and #2 built and running in a Dual Limiter card**, one in each slot, now in the owner's console. #3–#5 still to build. 60.25 × 24.30 mm, single-sided 0603, BCM56DS/BCM53DS matched-pair core with a same-die bias replica |
| Post-PCB fix | R29/R32 left off, plus a resistor from R17 pad 2 to pin 19 (REF−), **selected per board** (≈ 500 k on #1, 330 k on #2). Without it H2 is ≈ −58 dBc |
| Measurements | **No comparable numbers yet.** The in-card runs up to 2026-12-08 were ad hoc, and the cards' threshold trimmers and pots have changed since, so none of them compares with another or with the datasheet. They stay in [docs/in-card.md](docs/in-card.md) as history. Every new run follows [docs/test-set.md](docs/test-set.md) |
| Listening | The owner: "they sound really good" |
| Next | The owner's master card through the full test set (`master-std`, on the rig now, linked). Then the bench card back on the rig: rebuilds (R1), its own originals in the same slots (O1), rebuilds again (R2) |
| Schematic | Matches the traced and probed original on every net (`overlay/compare.txt`) |

## Against the Dual Limiter's datasheet

Studer's datasheet (`studer_component_1.915.700_info.pdf`, *Technical Specifications*) specifies
the whole card, not the module. Each row is filled from runs R1 (rebuilds) and O1 (originals,
same card and slots) of [docs/test-set.md](docs/test-set.md); the last column names the step.

| Datasheet figure | Value | Originals (O1) | Rebuilds (R1) | Step |
|---|---|---|---|---|
| Input impedance | 5.4 kΩ balanced, 2.7 kΩ unbalanced | card: pending | (card) | 15 |
| Input overload point | +20 dBu (7.75 Vrms) | card: pending | (card) | 16 (rig max +18.95 dBu) |
| Output impedance | < 50 Ω, unbalanced | card: pending | (card) | 15 |
| Frequency response | +0/−0.5 dB 30 Hz–15 kHz | pending | pending | 4, 11 |
| | +0/−3 dB 2 Hz–200 kHz | pending | pending | 4 (rig 10 Hz–45 kHz) |
| Gain, limiter off | 0 dB | card: pending | (card) | 11 |
| Output noise, limiter on | −102 dBu | pending | pending | 7 (near the rig floor) |
| Output noise, limiter off | −106 dBu | card: pending | (card) | 11 (near the rig floor) |
| Limiting ratio | 20:1 | pending | pending | 12 |
| Threshold | −15…+3 dBu, adjustable | card: pending | (card) | 3, 12 |
| Limited output level | −14…+4 dBu, depending on threshold | pending | pending | 3, 12 |
| Attack time | 1 ms | pending | pending | 13 |
| Release time | 50 ms…5 s, program-dependent | pending | pending | 13 |
| Distortion | "negligible" | pending | pending | 5, 6, 12 |
| Stereo tracking | "perfect tracking" when linked | pending | pending | 9 |
| No pumping; regulation by energy content | — | pending | pending | 14 |
| Supply | ±15 V, 100 mA (card, both channels) | module: 23–24 mA per rail (benches 1, 8) | module: ≈ 29 mA per rail, ~2 mA of it the testbed's pots (bench 8) | testbed, not the card |
| PPM section | gain 2.5–27 dB, max +20 dBu, +0/−3 dB 2 Hz–200 kHz | card: pending | (card) | 18 (optional) |

"Card" rows don't depend on the module: with the limiter off, Q105/Q205 bypass the VCA. They get
one value per card. Every value will be a stated average with its spread
([docs/test-set.md](docs/test-set.md), *Averaging*).

Steps 3, 12, 13 and 14 also describe the limiting behaviour beyond the datasheet: the knee,
distortion against gain reduction, each module's dB/V law, release against overload length and
depth, overshoot, gain ripple from the detector, and whether the detector responds to RMS or peak.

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

- **The test set** ([docs/test-set.md](docs/test-set.md)) on the master card, then R1 / O1 / R2 on
  the bench card, to fill the table above.
- **Board #1:** its final leaded REF− resistor, fitted before R1.
- **The shared H2 wander** (±4 dB on 2 s readings, both channels at once): log ±15 V, REF±, pin 1
  and card 0 V against H2.
- **Boards #3–#5:** build them and select each one's REF− resistor in the card.
- **Not in the test set:** CV feedthrough and fully differential drive on the module alone.
- **A board revision** should drop R29/R32 and add a footprint for the select resistor.

## Documentation

| Document | Contents |
|---|---|
| [docs/reconstruction.md](docs/reconstruction.md) | Tracing and probing, DC fingerprints, bench 7 forensics (core rails, bias network faults, references drift), simulation against bench |
| [docs/design.md](docs/design.md) | SMD part choices, bias replica, BCM56DS core, layout, outline, sourcing |
| [docs/external-circuit.md](docs/external-circuit.md) | Servo, I-to-V, CV trim, the parent's R232 (limiter threshold), Dual Limiter usage, 500-series notes |
| [docs/test-set.md](docs/test-set.md) | The test plan: comparable runs, every datasheet figure, limiting behaviour, report output |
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
