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
| Schematic | Matches the traced and probed board on every net (`overlay/compare.txt`: 0 add / 0 conflict / 0 gap) |
| Simulation | Matches the bench on gain law, the whole DC bias loop, supply current and THD (0.049 % against ~0.03 %) |
| SMD board | 60.25 × 24.30 mm, single-sided, 0603. BCM56DS/BCM53DS matched-pair core with a same-die bias replica. 5 boards and a stencil from JLCPCB, parts from Mouser; boards #1 and #2 built |
| Testbed | Built 2026-10-31, works. One socket, bias servo, I-to-V, CV trim and external CV input |
| Board #1 | **Brought up 2026-10-31 (bench session 8).** Core idles as designed. Gain law is straight within ±0.05 dB over ±25 dB, unity at CV 0 V with no trim. THD 0.07–0.14 %, H2-dominated, 0–4 dB above the simulation and partly the AD2's own floor |
| Original module | Degraded since bench 6: H2 −36…−40 dBc on the same testbed. Its healthy-session data is kept for comparison |
| In the Dual Limiter card | **Boards #1 and #2 in both slots since 2026-12-08** ([docs/in-card.md](docs/in-card.md)). As built the rebuild's H2 was ≈ −58 dBc, from a DC offset in the core. **Fixed** with R29/R32 left off and a resistor from R17 pad 2 to pin 19 (REF−), selected per board (≈ 500 k on #1, 330 k on #2). Repeatable result, 1 kHz: H2 below threshold −80 dBc settled, THD in limiting −74…−75 dBc. That beats the bench card's untrimmed originals (−66…−70) and sits a few dB behind the owner's master card (−77 / −83). The owner's listening verdict: they sound really good |
| Waiting on | A real audio analyser for frequency response, noise, overload and THD below ~0.05 %. Boards #3–#5 |

## Results

SMD board #1 (bench 8, Analog Discovery 2) against the original module from its healthy sessions
(benches 3, 5 and 6) and against the simulation. The plots are made by
`testbed/bench/2026-10-31/plot_compare.py`, and an
[interactive version](https://claude.ai/artifact/ANZ38FY5FP1uak1VuYgaXD) is online.

![Gain law](docs/img/cmp_gain_law.png)

**Gain law.** 9.95 dB/V, straight within ±0.05 dB from −25 to +25 dB. The simulation predicts
10.02 dB/V. The original measured 9.74 dB/V (+1…+4 V). Its points sit ~0.25 V to the right because, with its
trim as set, its unity point was at pin 1 ≈ +0.23 V.

![THD vs. level](docs/img/cmp_thd_vs_level.png)

![THD vs. gain](docs/img/cmp_thd_vs_gain.png)

**Distortion.** The SMD board follows the simulation's shape: H2-dominated, rising slowly with
level, and lowest under gain reduction. It reads 0–4 dB above the simulation, and the AD2's own
floor (0.03–0.07 %) is part of that. The original read 0.025–0.033 % at unity and 0.0055–0.013 %
at +10 dB on the Fireface rig in bench 6. Whether the SMD board reaches that cannot be measured
with the AD2.

![Harmonics](docs/img/cmp_harmonics.png)

**Harmonics.** H2 is within 3 dB of the model. H3–H5 sit at −76…−83 dBc. That is at or near the
AD2's own floor (the 33250A alone reads −71…−77 dBc), so they cannot be put on the board.

### In the Dual Limiter card (Fireface rig, 2026-11-26 … 12-08)

Both SMD boards now run in a 1.915.700 card on the RME Fireface rig, against the originals that
came out of the same slots and against the owner's master-section card, which still has its
originals. The plots are made by `tools/plot_incard.py`; the runs and the fix are in
[docs/in-card.md](docs/in-card.md).

![In-card steps](docs/img/incard_steps.png)

**The H2 fix.** As built, the rebuild's H2 was ≈ −58 dBc in the card, from a DC offset in the core
that the card's unity trim cannot reach. With R29/R32 off and current fed into the Q41 base from
REF−, both boards settle near −80 dBc below threshold and −74…−75 dBc in limiting. The resistor
is a per-board select: 2 × 1 M (≈ 500 k) is right for board #1, but on board #2 it gave −68.7 in
limiting and 330 k was needed. The −91.8 dBc reading on board #1 (r17ref1207c) was one
17-second capture and has not been repeated; H2 here wanders ±4 dB on 2-second readings, so only
5-minute averages count. The two boards' GR depth differs by 0.16 dB, linked or not (module scale,
not the card).

![Master card transfer curve](docs/img/master_curve.png)

**The owner's master card (originals).** Both channels start limiting at −15…−12 dBFS in and hold
the output at ≈ −14 dBFS (≈ +5 dBu), the top of the card's −15…+3 dBu threshold range. Below
threshold the gain is −0.55 / −0.49 dB. Its originals measure better in limiting (−77 / −82.5 dBc)
than the bench card's originals did (−69.5 / −66), so module-to-module and trim-to-trim spread is
as large as the gap between original and rebuild.

### Against the Dual Limiter card's specification

Studer's datasheet (`studer_component_1.915.700_info.pdf`) specifies the whole limiter card, not
the module. It is the only published target:

| Card spec | Value | SMD board #1 | Original (bench 1–6) |
|---|---|---|---|
| Frequency response | +0/−0.5 dB 30 Hz–15 kHz; −3 dB 2 Hz–200 kHz | not measured | ±0.5 dB 100 Hz–12 kHz (rig-limited below 100 Hz) |
| Noise | −102 dBu (−106 dBu weighted) | not measured | ~140 µV (−75 dBu) at the I-to-V output, module alone |
| Overload | +20 dBu | not measured | +10.5 dBu, limited by the rig's I-to-V, not the module |
| Distortion | "negligible" | 0.07–0.14 % (AD2 floor ~0.05 %) | 0.025–0.033 % at unity |
| Supply | ±15 V, 100 mA (card) | ~29 mA per rail (module) | ~24 mA per rail |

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

- **Needs an audio analyser:** frequency response, noise, overload, and THD below ~0.05 % on the
  SMD board. The aim is to compare against bench 6 and the card spec.
- **Board #1:** the 10 kHz square-wave ringing check on U2 pin 7 at CV −20 dB (C3 margin), and
  REF± at a known board temperature. Also confirm the EXT CV divider ratio with a DMM.
- **In the card:** fit a leaded part for board #1's 2 × 1 M, find the ±4 dB H2 wander shared by
  both channels, and the linked run on the master card. Then the bench card goes into the console.
- **Boards #3–#5:** build them, with the select resistor tuned per board in the card. Boards #1/#2
  track within 0.16 dB of GR linked.
- **Original module:** find what degraded it. This needs it opened up. The pin 4 AC question
  ([open question 2](docs/reconstruction.md#questions-the-reconstruction-raised)) belongs to it
  alone.
- **Not yet measured on any board:** CV feedthrough, behaviour under fast CV steps, and fully
  differential drive on pins 3/4.
- **Offered, not started:** thermal and mismatch simulations (CV slope drift with temperature,
  intra-loop ΔT, Is mismatch).

## Documentation

| Document | Contents |
|---|---|
| [docs/reconstruction.md](docs/reconstruction.md) | Tracing and probing, DC fingerprints, bench 7 forensics (core rails, bias network faults, references drift), simulation against bench |
| [docs/design.md](docs/design.md) | SMD part choices, bias replica, BCM56DS core, layout, outline, sourcing |
| [docs/external-circuit.md](docs/external-circuit.md) | Servo, I-to-V, CV trim, the parent's R232 (limiter threshold), Dual Limiter usage, 500-series notes |
| [docs/in-card.md](docs/in-card.md) | Original and SMD board in the Dual Limiter card on the Fireface rig: card pin map and trimmers, card faults, op-amp swaps, pre1126 baseline, install short, warm comparison, the unity trim as H2 null, the rebuild's H2 fix (R29/R32 off, per-board resistor to REF−), board #2, the master card |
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
