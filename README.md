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
- 1× TL072 or LF353N (the photographed board has a Portugal-marked TL072 dated 41 4XB; the working
  unit has an LF353N — Studer's own parts list gives the TL072 as the accepted alternate for the
  LF353N position, so both are factory-correct): JFET-input dual opamp, likely used in the bias reference generator and/or high-impedance buffer for pin 5 (BIAS OUT).
- Several discrete BC-series transistors (TO-92), likely BC560 PNP and possibly BC337 NPN, in non-potted positions; serve as current sources, switches, and reference circuitry around the log core.
- Numerous 1% metal-film resistors (visible by 4-band color coding in green/blue body)
- Small ceramic and film capacitors for compensation
- 2× small red components (look like film caps or possibly zener diodes by package shape)

## Schematic reconstruction status

Toolchain and tooling gotchas: [`tools/README.md`](tools/README.md). Current working state and
next actions: [`state.md`](state.md). Design decisions, open questions and the bench record are
below.

The KiCad schematic (`studer-vca.kicad_sch`, sheets A CV input / B input and bias / C log core / D references) is reconciled against the traced PCB
(`pcb-*.xcf`, tools in `tools/`) and continuity probing of a bare board: `tools/pcb_nets.py` reports
all board nets equal to the schematic netlist (`overlay/compare.txt`).

- **Connectivity:** 123 continuity probes (`tools/probe.csv`). The J1.4 / U2.6 ↔ core-input
  (Q5.C/Q6.C/C3.2) trace is visible but its copper is broken on the bare board — recorded as a
  visual connection.
- **Transistor pinouts:** from the component photo (`studer-vca.jpeg`), flat face + bent middle leg,
  BC337/BC327 C-B-E. This corrected Q2 (C/E) and Q7 (B/C). Types confirmed by marking: Q2 BC327,
  Q4 BC337, and Q1 / Q3 / Q12 / Q13 all BC337 (read off the working board). Potted core rows (owner's recollection) BC337 / BC327 / BC337 / BC327:
  Q4/Q8 NPN, Q5/Q9 PNP, Q6/Q10 NPN, Q7/Q11 PNP — a complementary class-AB log core; the earlier
  guess (Q6/Q10 PNP, Q7/Q11 NPN) simulated as a half-wave rectifier (44 % THD).
- **Resistor values measured on the original parts:** R9 21.49 MΩ (fitted 22 M), R46 1.8 kΩ
  (had been read as 1.2 k), R21 = 68 Ω / R22 = 2.2 kΩ (had been swapped); R10, R11, R36–R43,
  R45, R47, R49, R50 as drawn.
- **Simulation** (`tools/sim/`, ngspice on the bench rig described below): with original parts,
  source → I-to-V gain −20.6 / −0.5 / +19.5 dB at CV −2 / 0 / +2 V (bench −21.6 / −2.5 / +16.8 dB),
  ~10 dB/V, pin 6 open-loop −0.32 V (bench −0.333 V), references ±9.87 V (bench ±9.92 V, agreeing).
  Supply current (first power-up config) simulates at **+15 V 23.4 mA / −15 V 23.1 mA vs bench ~23 / ~23 mA**
  (old macro-models corrected: TL072 quiescent 14 → 1.4 mA, op-amp output currents returned to the rails).
  That symmetric draw requires U2B to sink the ~6.5 mA REF+ feeds through R50 into the core (otherwise
  −15 V would read ~16.6 mA), which puts BIAS OUT several volts negative (sim −3.9 V).
  **That was wrong, and so was the schematic.** Bench session 7 traced it to the R38/R39 junction
  returning to REF− (the schematic had it floating) plus three wrong values in the same chain.
  Corrected, the simulation reproduces the measured bias loop — see *Where the project stands*.
  The same fix brought THD from 0.6 % down to 0.049 % against ~0.03 % measured (open question 3).
  The simulation uses identical 1980s BC337/BC327 models for all core devices, so its THD is less
  trustworthy than its gain and DC results.
- **SMD build:** footprints and part numbers assigned (`tools/assign_parts.py`,
  `tools/sch_redraw.py`); core and its bias replica on **BCM56DS/BCM53DS** matched pairs
  (SOT-457), Q3 folded into Q1's package, C3 1 nF (2026-09-24, see *Core bias is a replica* and
  *The core becomes BCM56DS*). Simulates within ~0.1 dB of the original's gain and at the
  original's THD and H3, including under gain reduction. Built in-house: bare boards and a
  top-side stencil from JLCPCB, parts from Mouser (`production/mouser_order.csv`), see
  *Sourcing and assembly*.
- **PCB** (`studer-vca.kicad_pcb`, generated by `tools/make_pcb.py`, outputs by `tools/fab.py`):
  60.25 × 24.30 mm with the original 22-position edge row (pins 1–6 / 17–22), 0603 passives
  throughout, and the parts at their original Studer positions, snapped to shared axes. Every part
  is on the front, so it needs only one assembly side. The matched pairs form a 2 × 2
  common-centroid block at 5.2 mm pitch (NPN pairs on one diagonal, each
  pair's mirror devices on one die, so the gain-setting Vbe differences are isothermal). Core, IN−,
  OUT and BIAS IN are routed first; GND poured on both layers. DRC clean, schematic parity clean,
  0 unconnected, and no via drilled inside an SMD pad. The caliper numbers under Design decisions
  are the ones built: 60.25 × 24.30 mm, J1 pin 1 at 4.00 mm from the left edge, pad row 1.00 mm
  above the bottom.

## Where the project stands

| Area | State |
|---|---|
| Schematic | Matches the traced + probed board on every net (`overlay/compare.txt`: 0 add / 0 conflict / 0 gap). ERC clean apart from kicad-cli library-table warnings |
| Simulation | Matches the bench on the signal path, CV law, pin 6, supply current, the whole bias loop and THD (0.049 % against ~0.03 %) since the 2026-09-21 fixes. The reference discrepancy was temperature, not the circuit (*The references drift with temperature*) |
| SMD parts | All 0603 passives, BCM56DS/BCM53DS matched-pair core with a same-die bias replica (Q1–Q3), C3 1 nF, U2 TL072, U4 a TL432-pinout shunt reference, C4–C9 decoupling on the front. Ordered from Mouser (`production/mouser_order.csv`, 5 modules + 1 testbed) |
| PCB | **Routed, single-sided, parts at their original positions, core centred; accepted 2026-09-24** — 836 segments, 148 vias, 75 footprints, 0 unconnected, 0 DRC, schematic parity clean, no via in any SMD pad. J1's pads keep 0.30 mm to the board edge under a scoped rule (`studer-vca.kicad_dru`). Outline from calipers (60.25 × 24.30 mm, pin 1 at 4.0 mm). **5 boards + stencil ordered from JLCPCB 2026-09-27**; details in [`state.md`](state.md) |
| Not done | Assembly and bring-up of the new boards; thermal/mismatch simulations |

### Open questions

1. **BIAS OUT — solved (2026-09-21).** Two faults, both inherited from the stripped board. The
   **R38/R39 junction returns to REF−**, not to a floating node between the two resistors, so the
   pair is a current sink into the negative reference (confirmed by a 0 Ω continuity reading to
   pad 9). And three values in that chain were wrong: **R36 1.5 k → 1.8 k, R37 9 k → 6.81 k,
   R38 4.7 k → 9.31 k**, the last two measured with R36's leg lifted. With all of it applied the
   simulation matches the module across the whole bias loop — BIAS OUT −64 mV against −58 to
   −87 mV measured, CORE_TOP +1.022 against +0.997 V, CORE_BOT −1.017 against −1.000 V, Q3's base
   −385 mV against −375 mV, U2A's output −71 mV against −70 mV, and the R10/R11/R50 currents to
   within 4 %. Before the fixes it put BIAS OUT at −3.904 V. The only residual is the older
   reference discrepancy (REF+ 9.865 V simulated against 10.19 V measured), which CORE_BIAS and
   NET3 inherit.

2. **Pin 4 AC reads 48.5 mV** with 100 mV through 3 kΩ — an input impedance of about 2.8 kΩ, where
   the model makes it a hard virtual ground. Its DC is confirmed near zero (+7.6 mV), and the
   2026-09-21 bias corrections did not change this: the model still gives v(pad 4)/source of
   0.0001–0.0011 (Zin 0–3 Ω) at CV −2/0/+2, at both 27 °C and 45 °C, against the bench's 0.485.
   Meter loading cannot explain it — that would lower the reading, not raise it. The implication is
   that U2B is not holding its inverting input at audio frequencies on the real module, leaving the
   node's impedance set by the core. **The last unexplained disagreement, and the only one of the
   original four still open.** Next: with 1 kHz applied, measure AC at U2 pin 6 (same node as pad 4)
   and U2 pin 7 (BIAS OUT) — if pin 6 shows ~48 mV while pin 7 barely responds, U2B's loop is not
   closed at audio the way the schematic has it.
3. **THD — resolved with issue 1 (2026-09-21).** It simulated at 0.60 % against ~0.03 % measured
   because the broken bias network starved the core (idling at ~33 µA). With the REF− correction
   and the R36/R37/R38 values applied it simulates at **0.0493 %**, within 1.6× of the bench. The
   residual is unremarkable for macro-models with identical devices standing in for a hand-matched
   core. The CV law is unchanged by the fixes — −20.57 / −0.54 / +19.49 dB at CV −2 / 0 / +2,
   slope 10.0 dB/V against the bench's 9.6 dB/V — so the bias corrections did not disturb what
   already matched.
4. **OPA1642 in U2 — resolved, and not a circuit fault.** ngspice cannot solve the DC operating
   point with TI's OPA164x macro-model in **U2B**: dynamic gmin, true gmin and source stepping all
   fail, seeding from the TL072 solution does not help, and neither do rshunt / gmin / itl / looser
   tolerances. It then falls back silently to a transient op that stops long before R9·C2 = 0.22 s
   and the servo's 10 µF/1 µF settle, so the reported operating point is an unsettled snapshot —
   which is what looked like a rail lock and a dead CV law. The same model in U2A converges fine.
   Read from a **settled transient** (`tran` to ~2.5 s) the OPA1642 matches the TL072 build exactly:
   gain −20.62 / −0.54 / +19.45 dB at CV −2 / 0 / +2, BIAS OUT within 3 mV, steady from 1.0 s to
   2.5 s. C3 stayed at 220 pF then (470 pF measured identically; it is 1 nF since the BCM56DS core). Cross-check: TLE2062, a 9.4 MHz JFET
   dual with a plain Boyle model that does converge, reproduces the TL072's CV law at C3 = 220 pF,
   so the core loop tolerates a fast JFET part. **Not being fitted**: U2 stays TL072 until issues 1
   and 3 are understood, rather than adding a variable to the measurements that do not yet add up.

### What is left to do

- Re-measure pin 4 AC on the bench (open question 2), the last unverified bench reading: AC at U2
  pin 6 and pin 7 with 1 kHz applied.
- Re-measure REF± after thermal settling and note the board temperature, so the bench figures and
  the model are compared at the same temperature.
- Assemble and bring up the ordered boards (stencil, reflow, J1 after reflow), then repeat the
  bench checks against the tables here: core idle across R16, the 10 kHz square-wave ringing
  check, and REF± at a known temperature.
- CPL rotations need checking only if assembly moves to the fab.
- Offered, not started: thermal/mismatch simulations — global temperature sweep (CV slope drift),
  intra-loop ΔT of 0.1 K (one die) against 1 K (separate TO-92s), top/bottom-half ΔT, Is mismatch.
- The parent's R232 "distortion trim" sits in the limiter's sidechain detector, not on the CV bus
  (see *Distortion trim (R232): part of the sidechain, not a CV-bus null*). The testbed does not
  carry it; it tests the module on its own.

### Simulation against bench

| | Bench | Simulation |
|---|---|---|
| Source → I-to-V, CV −2 / 0 / +2 V | −21.6 / −2.5 / +16.8 dB | −20.6 / −0.5 / +19.5 dB |
| Slope | 9.6–9.74 dB/V | ~10.0 dB/V |
| Pin 6 open loop | −0.333 V | −0.32 V |
| REF± | ±9.92 to ±10.43 V, drifting with warm-up | ±9.17 V at 27 °C, ±9.69 V at 40 °C (U4 = 6.0 V) |
| Supply (first power-up) | 26 / 24 mA (session 7), ~23 / ~23 (session 1) | 23.4 / 23.1 mA |
| BIAS OUT | +82 mV (session 7), −96 mV (session 1); −58 to −87 mV in the node-by-node probe | −64 mV (−3.9 V before the 2026-09-21 fixes) |
| THD @ 100 mV, CV 0 | ~0.03 % | 0.0493 % (was 0.60 % before the 2026-09-21 bias fixes) |

The SMD build (TL072 in U2) tracks the original within ~0.1 dB of gain, and since the 2026-09-24
replica fix its THD too: 0.056 % against 0.056 % at CV 0, 100 mV, in the testbed (*Core bias is a
replica*). The CV ADJ trim
(±9 V wiper through 330 k) moves the core idle current by only 28–40 µA, so it is not the bias
explanation.

## Design decisions

**Reconstruction**

- **The board is the truth and probes override the drawing.** 123 bare-board continuity probes
  (`tools/probe.csv`: 80 beep, 37 open, 6 "visual"). The J1.4/U2.6 ↔ core-input trace is visibly
  present but its copper is broken on the bare board; recorded as `visual`, i.e. connected.
- **Existing schematic connections were trusted where they existed** and changed only where probes
  proved otherwise: R19.2 on U1A's output (not U1B+), C3.2 on the core input node, Q12.1 / R48.2 /
  U3.5 as one net (neither on a supply), J1.9 = U3.6/U3.7 (U3B follower → REF−), the R24.2–R25.1
  link removed, R39.1 on the lower core rail (not NET2), and NET1 = old NET4 as one net.
- **Sheets are split by function** (`tools/sch_redraw.py`): A CV input (U1), B input amp and bias
  (U2, Q1–Q3, R7–R15, R50, C2, C3), C log core (Q4–Q7, R16–R18, R23–R39), D references (U3, U4,
  Q12, Q13, R40–R49). Inter-sheet nets carry functional names — CORE_TOP, CORE_BOT, CV_POS, CV_NEG,
  CORE_BIAS — replacing the earlier pin-derived labels (`Q1_B`, `NET1`, `NET5`, `Q6_B`, `R29_1`).
- **Local labels became global labels**: same-named local labels on different sheets (NET3/NET4/
  NET5) were meant to connect, and KiCad does not connect local labels across sheets.
- **TO-92 pinouts came from the component photo**: flat face with the middle leg bent to the round
  side, BC337/BC327 reading C-B-E at the flat face. The rule reproduced the known emitters of all 8
  core devices, U4's VI/VO and Q12/Q13, and it corrected Q2 (C/E swapped) and Q7 (B/C swapped).
- **Original resistor values** (measured on pulled parts): R9 21.493 MΩ (→ 21.5 M 1 %, fitted 22 M),
  R46 1.8 k (had been read as 1.2 k), R21/R22 swapped (68 R / 2.2 k), R7 4.7 k, R10/R11 1.2 k,
  R13 6.2 k, R14/R15 3.3 k, **R36 1.8 k** (was recorded 1.5 k; re-measured 2026-09-21),
  R37 9 k and R38 4.7 k (both suspect — see the bias network section; derived ~6.8 k and ~9.1 k),
  R39 1.5 k, R40 3.6 k (as R40+R52+R53, 1.2 k each), R41 3.6 k, R42 56 k,
  R43 910 R, R44/R48 10 k, R45 620 R, R47 10 k, R49 750 R, R50 1.5 k.
- **In-circuit re-check on the working module** (`tools/pin_ohms.py` + DMM, no power) found nothing
  that needs changing: R10, R11, R50, R29, R32, R39 match the schematic, and R36/R37/R38 were
  confirmed by colour code and by the removed parts. Readings that came out *above* nominal were
  contact resistance. See the measurement gotcha in `tools/README.md` before repeating this.

**Parts and board**

- **SMD parts**: thin-film 0.1 % **0603** throughout, **C3 1 nF C0G 0603** (220 p until
  2026-09-24; *The core becomes BCM56DS*); the core becomes **BCM56DS** (Q4 = Q4+Q8, Q6 = Q6+Q10)
  and **BCM53DS** (Q5 = Q5+Q9, Q7 = Q7+Q11), each dual holding one gain loop's mirror devices on a
  single die (BCM847BS/BCM857BS until 2026-09-24); the bias replica on the same parts, **Q1 a
  BCM56DS holding the original's Q1 and Q3** (Q3 is its unit B) and **Q2 a BCM53DS**, unit B unused
  (*Core bias is a replica*); Q12/Q13 BC817-40; U1/U3 NJM4580E
  (JRC's 4559 successor); U2 TL072; **U4 a TL432-pinout shunt reference in SOT-23** — CJ431 in the
  schematic, TI TL432BIDBZR as ordered — with R51/R47 setting the voltage (was an LM78L62ACZ in
  TO-92 — see *The reference becomes a shunt* below); J1 uses the project footprint
  `Studer_Edge_12of22_P2.54mm`.
- **Decoupling** (added 2026-09-20): C4–C9, 100 nF X7R 50 V 0603, one per op-amp supply pin —
  C4/C5 on U1, C6/C7 on U2, C8/C9 on U3, each 1.8–2.3 mm from its pin. The original board has none
  at all. They sat on the *back*, directly under the supply pin, until 2026-09-22: electrically the
  shortest loop, but it made these six caps the only back-side parts on the board and so bought a
  whole second assembly setup and reflow pass at the fab. At op-amp bandwidths a cap a couple of
  millimetres away on the same side decouples just as well.
- **Passives are 0603** (2026-09-22). The board moved 0805 → 0603 to buy routing room: with the
  decoupling brought round to the front, freerouting was finishing 6–12 links short, and shrinking
  every passive gives back far more area than those six caps ever cost. R9 (22 M), C1 and C2
  (10 n C0G) were the last 0805s and followed on 2026-09-22: R9 is a 0603 thick-film part, the
  only non-thin-film resistor on the board, since no thin-film 22 M exists in 0603 and it is the
  servo's DC feedback with almost no voltage across it. `sch_redraw.py` holds this in `REPACKAGE`
  and `PARTS_0603` and re-applies it on every run.
- **The 0603 part numbers came out of the project's own history**, not a fresh sourcing pass: the
  first iteration was 0603 throughout, so `git show beb19ff^:tools/assign_parts.py` still had 24
  checked thin-film values plus C3's 220 p. That took the manual BOM from 55 parts back to four.
- **0402 was considered and rejected for the decoupling.** The only JLC *basic* 0402 100 n is 16 V
  (C1525), and these caps sit across ±15 V rails — no margin, and class-II ceramic loses a large
  part of its capacitance under DC bias near rating. A 50 V 0402 exists but is extended stock.
  0603 at 50 V (C14663) keeps the margin and is basic.
- **One side, one stencil, one reflow.** Every SMD part is on the front; J1 (header pins through
  the edge pads) is the only through-hole part and goes in after reflow. U4 was the other
  through-hole part until the TL431 swap.
- **PCB layout — the original positions.** Parts sit where their through-hole originals sat: the
  hand-laid Studer layout, with U1/U2 stacked at the left, Q1–Q3 in a column and the core pairs in
  the middle — since 2026-09-24 centred on the board, with the edges re-packed into columns
  (*The core becomes BCM56DS*, floorplan). Routing is by **KiCadRoutingTools** (grid A*,
  deterministic, `inside_out` net order); GND is poured on both layers with stitching vias; rules
  are 0.2 mm signal / 0.127 mm clearance / 0.3 mm supplies, board minimums at the fab's standard
  process. The matched pairs form a rigid 2 × 2 common-centroid block (NPN pairs on one diagonal).
  An annealed placement (`RELAX=1`) and freerouting (`ROUTER=freerouting`) remain available; why
  they were set aside is in `tools/README.md` and `etofab.md`.
- **Board outline — the photo-derived numbers were wrong, and the calipered ones are what is
  built.** The measurements of the working board against the photo-derived geometry
  `make_pcb.py` used to build:

  | | photo-derived | measured, and built |
  |---|---|---|
  | outline | 60.96 × 25.0 mm | **60.25 × 24.30 mm** |
  | J1 pin 1 centre from left edge | 5.08 mm | **4.00 mm** |
  | pad row centre above bottom edge | 2.11 mm | **1.00 mm** |
  | pitch | 2.54 mm | 2.54 mm confirmed |
  | thickness | 1.6 mm in the PCB file | 1.4 mm — and it does not matter, see below |

  An early reading put pin 1 at 2.54 mm, which did not reconcile with the pitch: 60.25 − 2.54 −
  3.54 = 54.17 mm against 21 × 2.54 = 53.34 mm, 0.83 mm unaccounted. Re-measuring the pad 1 → pad
  22 span settled it at 4.00 mm, which closes to 0.11 mm, and that is the value `make_pcb.py`
  builds. **Thickness is settled at 1.6 mm**, the fab's standard and what the board file and
  gerbers already declare, even though the original measures 1.4 mm. An earlier note here had it
  as an open question on the grounds that thickness sets how the edge connector grips. It does
  not: J1 is not a card edge but twelve 1.0 mm plated holes with header pins soldered through
  them, so the socket grips the pins and never touches the laminate. The
  photo-derived geometry for the record: 60.83 × 24.92 mm, J1.1 4.94 mm from the left, J1.12
  2.73 mm from the right, pad row 2.11 mm above the bottom edge, photo scale 47.67 px = 2.54 mm.
  `Untitled.dxf` (640 × 175.5 mm) and `chassi.dxf` are not this module — they are chassis drawings.

### Core bias is a replica: Q1–Q3 must match the core's die (2026-09-24)

The SMD build simulated at **2–2.4× the original's THD** (0.133 % against 0.056 % at CV 0, 100 mV,
in the testbed). Bisected in simulation: swapping the core transistors between builds moves all of
it; Q1–Q3, Q12/Q13 and R9 move nothing. Within the core models only Is matters — and Is matters
because of how the core is biased.

**The mechanism.** Q1 (NPN) and Q2 (PNP) set the core rails, with Q3 regulating:
(CORE_TOP − CORE_BOT)/2 = Vbe(Q1) + Veb(Q2). Each core half is also one NPN plus one PNP junction
across the same voltage, so the core idles at Q1's current scaled by
√(Is_core,npn · Is_core,pnp / Is_Q1 · Is_Q2). The original used BC337/BC327 for all of them: a
ratio of 1, and about 48 µA per core device. The SMD assignment put big-die BC817-40/BC807-40 in
Q1/Q2 against small-die BC847/BC857 cores: a ratio of 0.17, and the core idled at **8.6 µA**. A
starved class-AB core distorts — the same mechanism as the R38 fault of 2026-09-21. Across an Is
sweep, THD tracks the idle current monotonically.

**The fix** (superseded the same day: the replica now sits on BCM56DS/BCM53DS with the core, see
*The core becomes BCM56DS*) was part numbers only: Q1/Q3 BC847B (C57668), Q2 BC857B (C59205), same SOT-23 land and
B-E-C pinout, applied by `sch_redraw.py`'s `RESOURCE` table. The core then idles at 46.5 µA, THD
and H2 match the original at every point of `testbed/harmonics-report.txt`'s grid (within ~10 %),
and the replica tracks temperature: core/Q1 current ratio 0.97–0.98 from 0 to 60 °C, against 0.17
before. Q3 carries 4.3 mA and dissipates ~10 mW, well inside the BC847B's rating. Changing Q1/Q2
alone reaches 33.5 µA; Q3 closes the rest. **Rule: whatever the core pairs become, Q1–Q3 follow.**

**Bench check.** R16 (1 Ω) is in Q4's collector, so the voltage across it is the core idle
current: ~48 µV for a healthy core, ~9 µV for a starved one.

**What the fix did not remove: H3 under gain reduction.** At unity gain the log and antilog sides
carry equal currents and the junctions' ohmic errors cancel. Away from unity they do not, and the
small BC847/857 die (RE 0.65 Ω against 0.12, IKF 0.08–0.11 A against 0.36–0.8, lower BF) bends
the log law. Where a limiter works — hot input, gain reduced — the BCM847BS build showed
H3 −58 dBc against −81 to −83 for the original, THD 0.13–0.15 % against 0.065–0.094 %, and ~0.8 dB
of level-dependent gain at +10 dBu in. At rest it was at parity. That is what the next section
replaced.

### The core becomes BCM56DS / BCM53DS (2026-09-24)

Candidates for a larger-die core, checked 2026-09-24:

| Part | Type | rBE / model | Package | Verdict |
|---|---|---|---|---|
| BCM847BS / BCM857BS (was fitted) | NPN / PNP matched, same die | not specified; model ≈ 0.68 Ω effective | SOT-363 | H3 −58 dBc under gain reduction |
| **Nexperia BCM56DS / BCM53DS** | NPN / PNP matched, 80 V / 1 A die | Nexperia subcircuit models, RE 0.115 / 0.091 Ω | SOT-457 | **chosen**: H3 −82…−87 dBc, ΔVBE ≤ 2 mV |
| ADI SSM2212 / SSM2220 | NPN / PNP matched duals (MAT02/MAT03 successors) | **0.3 Ω typ** | SOIC-8 | best on paper, ~$7.6 each and 6 × SOIC-8 with the replica; not modelled |
| Selected BC817-40 / BC807-40 | singles, hand-matched | Philips models ≈ BC337/BC327 | SOT-23 | closest to the original in simulation; needs screening at 10 µA–1 mA and thermal coupling |
| THAT 340 | 2 NPN + 2 PNP matched, one die | **2 Ω typ** | SO-14 | worse than the BCM847BS — rejected |
| Diodes DMMT5551 / DMMT5401 | NPN / PNP matched | — | SOT-26 | 150 V die, hFE ~80, matched only to 2 % on VBE(sat) — rejected |

Low rBE alone is not the requirement: the BCM847BS model with its RE cut to 0.27 Ω improves H3 only
from −58 to −66 dBc, because IKF and BF bend the law too. A large die does all three.

**Simulated with Nexperia's own models** (testbed, `testbed/tools/harmonics.py` →
`testbed/harmonics-report.txt`), H2 / H3 in dBc:

| Point | original BC337/327 | BCM847BS (was) | **BCM56DS/53DS** |
|---|---|---|---|
| 0 dB, 0.1 V | −65 / −115 | −65 / −106 | −66 / −109 |
| −10 dB, +10 dBu in | −61 / −81 | −61 / −58 | −59 / −87 |
| −20 dB, +10 dBu in | −64 / −83 | −65 / −59 | −60 / −82 |
| +10 dB, 0.3 V | −61 / −111 | −62 / −67 | −64 / −80 |

H3 under gain reduction is back at the original's; H2 there is 2–4 dB worse in the model, which
comes from the NPN and PNP models differing more than the BCM847/857 pair does. On real parts H2
is set by pair matching (1 mV of ΔVBE flips its sign in simulation; both families guarantee 2 mV).
The core idles at 55 µA (core/Q1 ratio 0.86 from the model's quasi-saturation network, constant to
±0.5 % over 0–60 °C), so the replica tracks.

**C3 goes from 220 p to 1 nF.** The 1 A die carries 68–86 pF of CJE inside U2B's loop. By
Middlebrook double injection (`testbed/tools/loop_gain.py` → `testbed/loop-report.txt`) the U2B
loop has −2.3° phase margin at CV −20 dB with 220 p — it oscillates, which is also where the
transient simulation failed — 18° at 470 p and 35° at 1 nF, the BCM847BS build's figure. Read the
margins relatively: with 220 p the original build models at ~5°, yet the module works on the
bench. The response is flat to 20 kHz (+0.02 dB) and +0.38 dB at 100 kHz; THD is unchanged.
**Bench check:** a 10 kHz square wave at CV −20 dB, scope on U2 pin 7 — ringing near 1 MHz shows
how much margin the real module has.

**What changed on the board.** The pinout is SOT-457 (1 B1, 2 B2, 3 C2, 4 E2, 5 E1, 6 C1), drawn by
the project symbols in `studer-vca.kicad_sym` (`tools/bcm56_convert.py`, one-shot, also rewrote
`tools/ref_alias.csv`). Nexperia's reflow land (0.95 mm pitch, 0.55 × 0.8 mm pads at ±1.35 mm)
lies inside KiCad's SOT-23-6 pads, so that footprint is used. The core block's pitch went 4.0 →
5.2 mm to keep the same via room between 4.1 × 3.5 mm courtyards; Q1's package takes the original
Q1 position and Q3's is left free. The core block and the decoupling caps are no longer snapped to
neighbouring lines: with the bigger block, snapping pulled a core row out of the common centroid,
and C5 into U1, which then moved 21 mm.

**Floorplan, same day (owner review).** The core block and its two resistor columns had stood
where Studer put them, 2.4 mm right of the board's centre, and the edges had grown parts the
through-hole spots could not hold. `make_pcb.py`'s `FLOOR` table and `centre_core()` now move the
centre block so the core's centre is on the board's centre line, re-pack the left half to make
room (U2's input column R5–R11 to x 14.5, the Q1/Q2 column with R13–R15 under Q2 to x 18.9,
R12/C3 upright below), put the edge parts in two columns (R1/R2/R4, C1/R3; R4 no longer alone by
J1 pin 1) and lay the reference group out in columns (R36–R39; R40–R46; U4 with R51/R47/R52/R53;
Q13/Q12/R48 with R49 between the bases). The arrangement is still Studer's; the spacing is new.
The denser left half needed the router's `inside_out` net ordering (now the default; `mps` left one
link open in every variant tried), and the dangling-via cleanup now looks for the kind DRC names
- it used to find the track ending on a one-layer via first, restore it, and never try the via.
Routed clean and reproducibly: 836 segments, 148 vias, 0 unconnected, 0 DRC, 0 parity issues,
0 vias in an SMD pad.

### Sourcing and assembly (2026-09-27)

**Boards:** 5 × 2-layer, 1.6 mm, black mask, HASL, from JLCPCB, with a 100 × 100 mm, 0.12 mm
top-side stencil — no fab assembly (the per-part setup fees of ~30 extended parts dominate a run of
five; `etofab.md` §7). **Parts:** `production/mouser_order.csv`, a Mouser BOM-tool upload for
5 modules, one testbed and Chip Quik TS391AX50 paste (Sn63/Pb37, T4). Where the schematic's LCSC
parts are not at Mouser it substitutes the same spec: U4 CJ431 → **TI TL432BIDBZR** (same
1 REF / 2 K / 3 A pinout — check the pin table of the part that arrives), 0.1 % thin film from
Viking/PTFR → YAGEO RT, Vishay TNPW or Panasonic ERA-3AEB, R2/R8 1 M → 1 % thick film (servo DC
path), R9 22 M → YAGEO RC. BCM56DSX and BCM53DSX both come from Mouser. Nexperia's PCN
CN-202505034F (Aug 2025) only moves the automotive qualification to "-Q" part numbers; the
standard parts are unchanged.

**Assembly:** stencil, place, reflow on a leaded profile — do not park hot air on the SOT-457
pairs, whose matching is on-die. J1 after reflow. Wash the flux off (R8 1 M and R9 22 M sit on
U2A's JFET input).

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
| 18 | Trim reference A (positive) | Output | Internal reference voltage. **Measured +9.92 V DC at idle** (bench session 7; session 1's +9.19 V superseded). Positive endpoint for external CV trim. |
| 19 | Trim reference B (negative) | Output | Internal reference voltage. **Measured −9.92 V DC at idle** (bench session 7; session 1's −9.19 V superseded). Negative endpoint for external CV trim. Symmetric ±9.92 V bipolar span. |
| 20 | −15 V | Power | Negative supply rail. |
| 21 | +15 V | Power | Positive supply rail. |
| 22 | GND | Power | Ground / signal common. |

### Pin numbering convention

The connector has 12 physical positions. Studer labels them 1–6 on one bank and 17–22 on the other, with positions 7–16 numerically skipped (not electrically present). This is presumably inherited from a larger standard Studer module connector footprint.

When probing it is often easier to count the 12 fitted pads consecutively from the pin-1 end. That
is also how the KiCad symbol numbers them, so it is the numbering used by `tools/pin_ohms.py`:

| Pad | 1 | 2 | 3 | 4 | 5 | 6 | *gap* | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Studer pin | 1 | 2 | 3 | 4 | 5 | 6 | *7–16 unfitted* | 17 | 18 | 19 | 20 | 21 | 22 |
| Function | CV | CV ADJ | +IN | −IN | BIAS OUT | BIAS IN | | OUT | REF+ | REF− | −15 V | +15 V | GND |

The last three pads are −15 V, +15 V, GND in that order, with GND at the board edge — the negative
rail comes first. That bank sits at the U4 / Q12 / Q13 end of the board. Before powering an
unknown module, confirm it: the 78L62's **GND pin (middle leg) ties to −15 V**, not to board
ground, because the regulator floats on the negative rail.

### Notes on pin direction (verified)

- **Pins 18/19 are confirmed outputs** delivering symmetric ±9.92 V references (re-measured in
  bench session 7; session 1 read ±9.19 V and that figure is superseded). Verified empirically during first power-up by measuring DC voltages with pins 18/19 disconnected externally — both pins produced stable, distinct DC values, confirming the references-output hypothesis.
- The actual reference voltages (±9.92 V) are close to the "±10 V" shorthand originally assumed. This is consistent with internal regulator dropout from the ±15 V rails. The symmetric design means external CV trim is centered at 0 V with bipolar adjustment range.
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

> **Superseded in part.** Bench session 7 (below) re-measured this fingerprint: the references are
> ±9.92 V, not ±9.19 V. BIAS OUT was confirmed near ground (+82 mV there, −96 mV here), which rules
> out the probing-slip theory and puts the error in the simulation instead.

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
| Idle output noise (no signal) | 1.1 mV AC | Bench noise floor with flying leads — mostly mains pickup, **not the DUT**. Bench session 4 with a proper rig measured the actual DUT-intrinsic output noise at ~140 µV (see noise floor characterisation section). |

### Caution observed: pin 1 floating

When pin 1 (CV) was disconnected from its 10 kΩ-to-ground tie-down without a replacement source, output rose to **12.9 V AC** (clipping at ±15 V supply rails of the I-to-V converter). Internal pull-up/down resistors at pin 1 floated the CV node to a value commanding maximum gain.

**Lesson:** never leave pin 1 floating during testing. Always have either the 10 kΩ pulldown OR a defined CV source connected. Ideally use both: keep the 10 kΩ pulldown in place AND drive pin 1 through a 1 kΩ series resistor from the CV source — this provides redundant safety against CV source disconnect. (Direct drive without series resistor is also acceptable as long as the 10 kΩ pulldown is in place — the pulldown alone provides the safety net.)

### Re-measurement on the working module (bench session 7, 2026-09-21)

Same first power-up configuration as session 1 (pads 1/2 to GND through 10 kΩ, pads 3/4 through
3 kΩ, nothing else connected), taken to settle the BIAS OUT disagreement between bench and
simulation. Each reading taken twice, ground lead parked on the GND pad.

| Pad (Studer pin) | Measured DC | Session 1 | Simulation | |
|---|---|---|---|---|
| 8 (18) REF+ | **+9.92 V** | +9.19 V | +9.87 V | session 1 figure superseded |
| 9 (19) REF− | **−9.92 V** | −9.19 V | −9.87 V | session 1 figure superseded |
| 5 (5) BIAS OUT | **+82 mV** | −96 mV | −3.90 V | **simulation is wrong** |
| 6 (6) BIAS IN | −320 mV | −333 mV | −0.32 V | agrees |
| 4 (4) −IN | **+7.6 mV** | not recorded | ~0 V | new |
| 7 (17) OUT | −13.2 mV | −200 mV, drifting | −0.47 V | drifts without a load; not meaningful |
| Supply | +26 mA / −24 mA | ~23 / ~23 mA | 23.4 / 23.1 mA | healthy |

**Two corrections come out of this.**

**The references are ±9.92 V, not ±9.19 V.** That matches the simulation's ±9.87 V to within 0.5 %.
The session 1 figure of ±9.19 V, quoted as "verified" throughout the earlier sections, is wrong —
every place it is used as a design fixed point (CV trim span, the parent's R231/R232 detector trim)
should use ±9.92 V. The supply voltage actually present at the pads during this session still needs
confirming, as that is the one thing that could scale the result.

**BIAS OUT really does sit near ground, so the simulation's −3.9 V is the error.** The working
theory until now was a probing slip — that −96 mV had been read one pin off, on the −IN pin which
sits at a virtual ground. That is now excluded: pad 4 reads +7.6 mV and pad 5 reads +82 mV in the
same sweep, on different pins. The simulation's claim that R50's ~6 mA can only leave through U2B
via R10/R11, which forces BIAS OUT several volts negative, does not describe this module. Where
that current actually goes is open; the next measurements are the core rails (R50/R10 junction and
the core-side end of R11/R39), U2 pin 1 and Q3's base.

Note the sign flip against session 1 (+82 mV against −96 mV). Both are within ~100 mV of ground and
both contradict the simulation equally, but the polarity difference is unexplained.

### Core rails: where R50's current actually goes (bench session 7, continued)

Probed on the assembled board with `overlay/probe_volts.html`, same configuration.

| Node | Measured | Simulation |
|---|---|---|
| BIAS OUT (pad 5) | +92 mV | −3.90 V |
| CORE_TOP (R50/R10 junction) | **+1.073 V** | +1.02 V |
| CORE_BOT (core-side R11/R39) | **+0.089 V** | −1.00 V |
| REF+ (pad 8) | +10.193 V | +9.87 V |
| Q3 base (R13/R7 junction) | −473 mV | — |
| U2A output (U2 pin 1) | −1.040 V | — |

Ohm's law over three of those settles the question, with no model involved:

| Path | Calculation | Current |
|---|---|---|
| R50, REF+ → CORE_TOP | (10.193 − 1.073) / 1.5 kΩ | **6.08 mA in** |
| R10, CORE_TOP → BIAS OUT | (0.092 − 1.073) / 1.2 kΩ | **0.82 mA out** |
| R11, BIAS OUT → CORE_BOT | (0.092 − 0.089) / 1.2 kΩ | **~2 µA, nothing** |

**R50 delivers the ~6 mA the simulation predicts, but only 0.82 mA of it leaves through U2B, and
R11 carries nothing.** The remaining ~5.3 mA goes into the core and returns through the bias
network. The simulation's premise — that this current can only exit via U2B through R10/R11, which
is what drives BIAS OUT to −3.9 V — does not hold on the real module. That is open question 1
answered: the module is right and the model's bias-loop topology is wrong.

Two further observations from the same sweep:

- **The core rails are not symmetric.** They sit at +1.073 V and +0.089 V, a 0.98 V spread perched
  just above BIAS OUT, where the simulation has them straddling ground at ±1 V.
- **Q3 is off.** Base −473 mV against an emitter at +89 mV is Vbe = −0.56 V, reverse-biased, so the
  rail spread is not being set by the Q3 spreader the way the model assumes.

### With the bias servo connected (bench session 7, closed loop)

The external servo from the parent schematic was reconnected (the rig from sessions 1-6). Pad 6
settling at −20 mV against session 1's −19.8 mV confirms the loop is regulating.

| Node | Measured | Simulation (after the fixes below) |
|---|---|---|
| BIAS OUT (pad 5) | −58 to −87 mV | −64 mV |
| BIAS IN (pad 6) | −20 mV | −19.5 mV |
| CORE_TOP (R10 core side) | **+0.997 V** | +1.022 V |
| CORE_BOT (R11 core side) | −1.000 V | −1.017 V |
| Q4 / Q8 collectors and bases | +1.011 V | +1.022 V |
| Q3 base (R13/R7) | −375 mV | −385 mV |
| U2A output (U2 pin 1) | −70 mV | −71 mV |
| CORE_BIAS | +0.511 V | +0.267 V |
| NET3 (R36/R37) | 8.185 V | 7.859 V |

Currents, from the measured voltages across known resistors:

| Path | Measured | Simulation |
|---|---|---|
| R10, CORE_TOP → BIAS OUT | 0.90 mA into U2B | 0.905 mA |
| R11, BIAS OUT → CORE_BOT | 0.76 mA out of U2B | 0.794 mA |
| R50, REF+ → CORE_TOP | 6.13 mA | 5.90 mA |

**A measurement trap worth recording.** CORE_TOP was first read as −0.994 V, which made the rails
look 6 mV apart instead of 2 V, and sent a long hunt through core transistor polarity (16
combinations), collector/emitter orientation (16 more), and R37's value — none of which changed the
simulation's 2.039 V rail spread by more than a few millivolts. That invariance was the clue: the
reading was CORE_BOT taken twice. R10 and R11 each have one lead on BIAS OUT and one on a rail, and
probing the wrong lead of each gives two nearly identical numbers that look like a collapsed rail
pair. Reading **both leads of one resistor in the same sweep** (−87 mV and +0.997 V) settles it
immediately. The remaining residuals — CORE_BIAS 244 mV, NET3 326 mV — track REF+'s own 325 mV
error, which is the older, separate reference discrepancy.

### The references drift with temperature (2026-09-22)

REF± was the last thing the simulation disagreed on — 9.865 V modelled against 9.92–10.43 V
measured, with the measurements themselves ranging over half a volt during the session. Both sides
were wrong in the same direction:

- **U4 puts out 6.0 V**, not the nominal 6.2 V (in spec: −5 % is 5.89 V). REF± scales at about
  **+3.45 V per volt** of reference output — the 0.2 V shortfall is the 0.69 V between the two rows
  of the table below. (An earlier draft of this paragraph read "+0.69 V per volt", which is the
  same number with the wrong divisor; the tables and every figure elsewhere use 3.45 V/V.) The
  sensitivity is why the TL431 divider below is quoted to three figures: it is what decides
  whether the references match this module or the design.
- **REF± moves ~39 mV/°C** — 0.4 %/°C — because the Q12/Q13 current source is Vbe-referenced and
  nothing compensates it. ngspice solves at 27 °C; the module self-heats to roughly 45–50 °C on
  ~0.7 W in a small potted package.

| U4 | 27 °C | 40 °C | 55 °C |
|---|---|---|---|
| 6.2 V | 9.865 | 10.377 | 10.970 |
| 6.0 V (measured) | 9.174 | 9.686 | 10.278 |

With 6.0 V, REF+ passes 9.7 V near 40 °C and 10.4 V near 51 °C, which is exactly the ramp seen on
the bench. So there is no reference error in the reconstruction — there was a 27 °C model being
compared against a warm module. `gen_spice.py` now uses 6.0 V; add `.options temp=45` to compare
against a warm module.

**This is a real characteristic of the design, not a fault.** REF± sets the CV trim span and feeds
R50 and R36/R37, so the core's standing bias current drifts as the module warms. Bench readings are
only comparable once it has settled, which is why REF+ read 9.92, 10.193 and 10.426 V at three
points in one session.

### The reference becomes a shunt: U4 is now a TL431 (2026-09-22)

U4 was the last through-hole part — an LM78L62ACZ in TO-92, hand-soldered because there is no 6.2 V
78L in SMD at JLC. Replacing it with a **TL431-class shunt reference in SOT-23** makes the board
fully machine-assembled apart from the edge pin row, and makes the reference adjustable by resistor
instead of by part number. (The build is now stencilled by hand, not fab-assembled; see *Sourcing
and assembly*.)

**Topology.** The series regulator becomes a shunt. R40 (3.6 k, unchanged) now feeds the cathode
node directly from +15 V; U4's anode sits on −15 V; R51 (new, 14.7 k) and R47 (10 k, which used to
preload the regulator's input) divide the cathode back to the REF pin:

> **The 3.6 k is built from three 1.2 k in series** — R40, R52, R53 — because the anode is on
> −15 V, so this resistor drops the whole 23.8 V rail-to-rail span and not the 8.8 V it looks
> like: 198 mW at +10 % supply, into an 0603 rated 100 mW. Split three ways each part sits at
> 66 mW. The *resistance* must stay 3.6 k: it is what holds the shunt at 4.35–6.01 mA, and the
> CJ431 guarantees regulation only down to `IKA(min)` **max 1.0 mA** (datasheet Rev 1.0, p. 2:
> typ 0.45, max 1.0), with `ZKA` specified only over 1–100 mA. 10 k would fit an 0603 and starve
> the shunt to 0.65 mA. 1.2 k was already on the board at R10/R11, so this costs no unique part.


> V(K,A) = 2.495 × (1 + R51/R47) + I_ref × R51 = 2.495 × 2.47 + 2 µA × 14.7 k = **6.192 V**

The 2 µA reference input current is worth carrying: through R51 it adds 29 mV, which at this
divider impedance is about half the term's tolerance. (The model reads 6.195 V — its error
amplifier needs ~1 mV of overdrive to sink 5 mA, where the real part's gain is high enough that
V_ref stays at its spec value. 3 mV on 6.2 V, against a ±0.5 % part.)

**Built to the nominal 6.2 V, not to this unit's 6.0 V.** The board follows Studer's design value
rather than the aged 78L62 in the module on the bench, which measures 6.0 V — well inside the
part's ±5 % but 0.2 V low. Because REF± follows U4 at 3.45 V/V, the references land ~0.67 V above
that module's: **expected, not an error**, and worth remembering when a new board is compared
against the bench tables in this document. A TL431 at ±0.5 % and 50 ppm/°C holds the nominal far
better than the original ever did. **R51 = 14.0 k reproduces the bench unit's 6.0 V** if a build
should ever match it instead; nothing else changes.

Worth noting: at 45 °C the nominal build models REF+ at 10.445 V, which sits right on the warm
bench readings (9.92 / 10.193 / 10.426 V across one session) — closer than the 6.0 V build is.

**The pinout is the one thing that can kill the board.** The JLC basic part is a **CJ431**
(LCSC **C3113**, SOT-23, ±0.5 %, 50 ppm/°C), and its datasheet (JCET, Oct 2017, p. 1) gives SOT-23
as **1 REF, 2 CATHODE, 3 ANODE** — the *TL432* pinout, despite the "431" in the name. The same
vendor's CD431 in SOT-23 uses the TL431 order. TI's TL431 and TL432 are electrically identical and
differ only in the DBV/DBZ/PK pinouts. So the schematic symbol is
`Reference_Voltage:**TL432DBZ**`, not `TL431DBZ`. Fitting a TL431-pinout part to this footprint
would put the R40 feed on REF and leave the cathode floating. **Check the pin table of whatever
part is actually ordered, not its name.** The Mouser order uses TI's **TL432BIDBZR**, whose DBZ
pinout is this same 1 REF / 2 K / 3 A.

**Numbers, from the model** (`tools/sim/gen_spice.py`, smd build):

| | 78L62 (old) | TL431 (new) |
|---|---|---|
| V(U4) | 6.000 V | **6.192 V** (nominal 6.2; 6.195 in the model) |
| REF+ @ 27 °C | 9.070 V | 9.744 V |
| REF+ @ 45 °C | 9.771 V | 10.445 V |
| cathode / quiescent current | ~3 mA quiescent | 5.18 mA sunk at ±15 V |
| +15 V rail draw | — | **+1.4 mA** (R40 now sees the full rail-to-cathode drop) |
| line regulation, ±15 V ±10 % | ~1–2 mV | **0.2 mV** |

Shunt current stays between 4.35 mA (±13.5 V) and 6.01 mA (±16.5 V), comfortably inside the part's
1–100 mA window — confirmed against the datasheet rather than assumed, and the reason R40's value
could not simply be raised — and dissipation is ~32 mW in a SOT-23 (≈7 °C rise). The CV law, bias points and
gain slope are unchanged to within 0.03 dB; REF± rises 0.67 V, which is exactly the 3.45 V/V
sensitivity applied to the 195 mV difference in U4, and is the intended move to nominal.

**What this does *not* fix.** The ~39 mV/°C drift of REF± is set by the Vbe-referenced Q12/Q13
current source, not by U4, so a 50 ppm/°C reference does not remove it. What it does remove is
U4's own ±5 % initial tolerance and its ~1 mV/°C contribution.

**Do not put 1–100 nF across the cathode.** A TL431 is unstable into capacitive loads in roughly
that decade. There is no cap on this node and none should be added; if one is ever needed for
noise, it has to be ≥ 10 µF, on the stable side of the curve.

### The bias network: R38/R39 return to REF−, not to each other (2026-09-21)

Probing the powered module node by node found a connectivity error in the reconstruction. The
R38/R39 junction measures **0 Ω to pad 9 (REF−)**. The schematic had the two resistors in series
between CORE_BIAS and CORE_BOT with their junction attached to nothing else, which left ~8 mA with
nowhere to go:

    I(R39) = (−10.117 + 1.0) / 1.5 kΩ = 6.08 mA into the junction from CORE_BOT
    I(R38) = ( 0.511 + 10.117) / 4.7 kΩ = 2.26 mA into the junction from CORE_BIAS

The real arrangement is a **current sink into the negative reference** — R38 from CORE_BIAS to REF−,
R39 from CORE_BOT to REF− — with U3B absorbing the current. Correcting it in the schematic moves
the simulation onto the measurement for the node that started all of this:

| | measured | sim before | sim after |
|---|---|---|---|
| BIAS OUT | −0.058 V | −3.904 V | **−0.079 V** |
| CORE_BOT | −1.000 V | −0.993 V | −1.025 V |
| I(R10) | 0.78 mA | 4.10 mA | **0.91 mA** |
| I(R11) | 0.78 mA | 2.43 mA | **0.79 mA** |

**Three values in the bias chain were wrong** — R36 1.5 k → **1.8 k**, R37 9 k → **6.81 k**,
R38 4.7 k → **9.31 k**, all applied. R36 was re-measured directly; R37 and R38 were first derived
from the node voltages and then confirmed on the board with **R36's leg lifted**, which is what
finally made an in-circuit reading trustworthy — it isolates the chain instead of fighting parallel
paths. Both land on E96 1 % values, and the "9 k" on record turned out to be R38's value written
against R37: the two were swapped when the pulled parts were read, the same error as R21/R22.
R37 and R38 now carry no LCSC number, so `jlc_bom.py` lists them in `bom_manual.csv` until parts
are chosen. The derivation, for the record: With R36 measured at 1.8 kΩ (applied to the
schematic, LCSC line changed to C351596) the chain current is fixed and the other two drop out of
the measured node voltages by Ohm's law alone, independently of any model:

    I(chain) = (10.19 − 8.185) / 1.8 kΩ            = 1.114 mA
    R37      = (8.185 − 0.511) / 1.114 mA          ≈ 6.89 kΩ  → 6.8 k
    R38      = (0.511 + 9.92)  / 1.164 mA          ≈ 8.96 kΩ  → 9.1 k

and the board gave 6.8 k and 9.3 k once R36 was lifted.

**With all three applied, the simulation matches the module everywhere except the top core rail:**

| node | measured | sim | diff |
|---|---|---|---|
| BIAS OUT | −0.058 V | −0.064 V | 6 mV |
| CORE_BOT | −1.000 V | −1.017 V | 17 mV |
| CORE_BIAS | +0.511 V | +0.267 V | 244 mV |
| NET3 | 8.185 V | 7.859 V | 326 mV |
| REF+ | 10.190 V | 9.865 V | 325 mV |
| **CORE_TOP** | **−0.994 V** | **+1.022 V** | **2.016 V** |

NET3's and CORE_BIAS's residuals track REF+'s own 325 mV error, so those nodes are right relative
to their source; the reference discrepancy is the older, separate issue. CORE_TOP is a clean,
isolated ~2.0 V offset with every surrounding node correct.

**CORE_TOP was not an anomaly.** It was first read as −0.994 V, which is CORE_BOT — see the
measurement trap noted above. Read correctly it is +0.997 V against +1.022 V simulated, so the core
sits as the model has it and no core-side error remains. The hunt it triggered did produce a useful
negative result: the simulated rail spread is invariant at 2.039 V across all 16 core transistor
polarity combinations and all 16 collector/emitter orientations, so those cannot be what sets it.

### The op-amps in this unit, and a suspect section

This module carries **RC4559 (U1, upper left) / LF353N (U2, lower left) / RC4559 (U3, right)**. The
component list earlier in this README says "2× RC4559 + 1× TL072" — that came from the photographed
board, so the TL072 belongs to the *other* unit. Both are JFET-input duals with the same pinout, so
the substitution is unremarkable in itself, but it is one more way the two boards differ.

U2's full pin sweep, which also confirms the pin numbering (rails on 4 and 8):

| Pin | Measured | Expected |
|---|---|---|
| 1, 2 (out A, −in A, tied) | −1.040 V | = pin 3 |
| 3 (+in A) | −320 mV | |
| 4 (V−) | −14.9 V | −15 V ✓ |
| 5 (+in B) | 0 V | IN+ through 3 k ✓ |
| 6 (−in B) | −7.8 mV | virtual ground ✓ (within the LF353's 10 mV offset) |
| 7 (out B) | +82 mV | BIAS OUT ✓ |
| 8 (V+) | +15 V | ✓ |

**Both sections are fine.** The A section first looked degraded — its output sits 0.72 V from the
pin 3 reading, against a 10 mV offset spec — but that comparison was invalid. With pads 5/6
floating, R8's far end goes nowhere, so U2A's + input is a **floating 21 MΩ node** (R9 alone), and
a 10 MΩ DMM on a 21 MΩ source reads a divider, not the node:

    true node (from the follower's own output) −1.040 V
    × 10 M / (10 M + 21 M) = −0.34 V, and pin 3 measured −320 mV

The follower is following; the output, being low-impedance, is the trustworthy reading of the two.
Holding that node at −1.04 V needs about 54 nA of leakage, which on a floating 21 MΩ node on a
forty-year-old board is unremarkable surface leakage and not evidence against the chip. **With the
external servo connected, pin 6 is driven through R214 and the node is defined, so the effect
disappears.** The same caution applies to the asymmetric rails: this is the open-loop state, and
session 1 already recorded pin 6 moving from −333 mV open-loop to −19.8 mV with the loop closed.

None of this touches the R50 / R10 / R11 currents above — those are three low-impedance nodes where
meter loading is irrelevant, and the arithmetic does not depend on the servo being connected.

The bias-path resistors were checked in circuit along the way and are all **as drawn**: R7 4.7 k
from U2A's output to Q3's base, R8 1 M from BIAS IN, R9 21 M to CORE_BOT (nominal 22 M, 21.493 M on
the pulled part), R10, R11, R50, R13. Three intermediate claims made while measuring — that R9 ran
output → + input, that a pulldown on pad 6 was missing, and that 780 nA of bias current implied a
bipolar op-amp — were all wrong, and all came from inferring topology out of voltages. Resistance
measurements settled each one. See the measurement gotcha in `tools/README.md`.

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

Raw data files (kept alongside this README):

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

Below 100 Hz the analyser noise/artefact floor dominates (see THD note below) and the genuine LF rolloff of the DUT cannot be assessed from this batch.

### THD vs. frequency

| Band | Behaviour | Interpretation |
|---|---|---|
| 20 Hz | ~50% THD in **every** file (uniform across CV) | FFT-bin / mains-harmonics artefact at the analyser's low end. Not DUT-attributable. |
| 25–65 Hz | 1.1–1.4% THD across all files | Plausibly mains-harmonic energy landing in the lower-order harmonic bins. Also not CV-dependent. |
| ≥100 Hz | <0.1% THD | Genuine DUT performance band. Clean. |
| ≥12 kHz | tool reports `−0.0` | Higher harmonics outside Nyquist; not measurable with this rig. |

**Caveat withdrawn (2026-09-24).** This once called the figures *untrimmed*, expecting a parent distortion-null network to lower them about tenfold. That network turned out to be the parent limiter's sidechain detector (see *Distortion trim (R232)*), so these are the module's own THD figures.

**Diagnostic for the LF artefact:** the 20 Hz / 25–65 Hz THD numbers are essentially identical across all four CV settings. If the LF distortion were the DUT, it would track CV-controlled gain. It doesn't, so the LF numbers should not be used to characterise the module until the analyser side can be improved (longer FFT window, mains-aware harmonic exclusion, or a different LF excitation method).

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
| +0.253 | +0.17 | 0.16 | −12 |
| +0.986 | +10.02 | 0.17 | −12 |
| +1.990 | +19.83 | 0.02 | −2 |
| +2.994 | +29.58 | 0.02 | −2 |
| +3.996 | +39.34 | 0.02 | +0 |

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

THD at 904 Hz drops from 0.17 % at low CV to **0.02 % at high CV**. This is consistent with log-domain VCA behaviour: at higher gain the bias current through the translinear core is higher, reducing distortion. The improvement is ~18 dB across the +1 V → +4 V range. Useful application note: this VCA distorts *less* when amplifying than when attenuating, opposite of the typical class-AB amplifier intuition.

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

Output files: `level-cv0-1khz-5p5mV.csv`, `level-cv1-1khz-985p85mV.csv`.

### Results

**CV = 0 V (unity gain).** Clean range from −40 dBFS source to +6 dBFS source (= source ≈ +6 dBu, output ≈ +6 dBu). THD floor essentially flat at 0.025–0.033 % across that 46 dB span. Knee at output +9 dBu (THD jumps to 0.57 %), hard rail-clip at output +10.5 dBu (NE5532 limit on ±15 V — DUT itself can produce more current than the I-to-V can swing).

**CV = +1 V (+10 dB gain).** Gain locked at +10.04 ± 0.05 dB across the entire 30 dB clean range. THD floor measurably **lower**: 0.0055 – 0.013 %, with the best point at 0.0055 % at output +7.7 dBu. Same hard ceiling at output +10.7 dBu.

| Setting | THD floor | Best-point THD | Output knee | Hard clip |
|---|---|---|---|---|
| CV = 0 V (unity) | 0.025–0.033 % | 0.022 % @ +8 dBu | +9 dBu | +10.5 dBu |
| CV = +1 V (+10 dB) | **0.0055–0.013 %** | **0.0055 % @ +7.7 dBu** | +9 dBu | +10.7 dBu |

### Headline finding: THD scales **inversely** with CV

At +10 dB gain, THD is **3–6× lower** than at unity. The translinear log-domain core's bias current scales with gain, so the cell operates at higher Vbe and runs more linearly when amplifying. By extrapolation, the module distorts *more* under attenuation — but at heavy GR the signal level itself is reduced, so absolute distortion power at the output remains low.

**Caveat withdrawn (2026-09-24).** This once called the figures *untrimmed*, expecting a parent distortion-null network to lower them about tenfold. That network turned out to be the parent limiter's sidechain detector (see *Distortion trim (R232)*), so these are the module's own THD figures.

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

## Design summary for 500-series compressor application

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

## Visualisation

The `analyze_plots.py` script (`uv run analyze_plots.py` from the working directory) consumes every CSV in this directory and emits the four PNGs below. Self-contained (stdlib `csv` + matplotlib via `uv` script-header dependency declaration); rerun any time new CSVs are added.

### CV-to-gain transfer function

![CV-to-gain transfer function](fig_cv_vs_gain.png)

Bench 2 (DC, single-frequency sweep, PSU-commanded CV) and bench 5 (AC stitched-drive, DMM-verified pin 1) overlaid on a 9.74 dB/V reference line. The two methods agree everywhere except the small knee around CV ≈ 0 V. No saturation at +4 V CV.

### Frequency response across CV settings

![Frequency response](fig_freq_response.png)

Bench 3, four CV settings overlaid. Flat ±0.5 dB across 100 Hz – 12 kHz at every gain. The +1 V trace (red) is at the rig's ADC clipping ceiling, hence the slight low-frequency droop — that's the analyser, not the module.

### DUT-intrinsic output noise vs. CV

![Output noise vs CV](fig_noise_vs_cv.png)

Bench 4 (input shorted, DAC unplugged). Plateau at ~130–160 µV across CV = −1 V to +2 V (a 30 dB gain span where noise barely budges), cliff drop to 39 µV at CV = −2 V. Pattern indicates a fixed post-gain noise floor rather than Blackmer-class input-referred noise.

### THD vs. signal level

![THD vs level](fig_thd_vs_level.png)

Bench 6, log-y. CV = 0 V (blue) sits on a 0.025–0.033 % THD floor; CV = +1 V (orange) sits 3–6× lower at 0.005–0.013 %. Both spike up at output ≈ +9 to +10 dBu — the I-to-V's NE5532 hitting its ±15 V rails, not DUT clipping.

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


       Sidechain detector and its R232 trim (parent only, corrected 2026-09-24):
       NE5532 audio output → C208 (100µ) → node A ─ R224 (22k) → D202/D203 rectifiers, R225
                                          node A → R227 (10k) → node B ← R228 (10k) ← R232 wiper
       Pin 19 → R231 (22k) → R232 (10k pot) → R233 (680R) → GND
       node B = R226/R234 junction → D205 → R235 → D206 → C209 (150n) timing node, R236, Q206
       C209 node → IC202.1 (+) → D208 ideal-diode follower (R243 feedback) → R245 (10k) → Pin 1
```

## External circuit requirements (per channel)

Values below are confirmed against the parent schematic —
[`studer_component_1.915.700_info.pdf`](studer_component_1.915.700_info.pdf), page 3, SC 1.915.700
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

### Distortion trim (R232): part of the sidechain, not a CV-bus null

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
±3 dB with no effect on H2. The working hypothesis for R232, **not verified**: it sets the
detector's idle bias so that rectified ripple does not reach the CV at rest — audio-rate ripple on
pin 1 modulates gain, which is distortion. That is a sidechain adjustment, not a core-symmetry
null.

Consequences:

- The bench THD figures (0.025–0.033 % at unity) are the **module's own** distortion, not an
  "untrimmed" worst case awaiting a trim that would improve them tenfold. No external network is
  known that nulls the core's H2.
- The testbed tests the module alone — servo, I-to-V, CV source, CV ADJ — and carries no part of
  the detector. See [`testbed/plan.md`](testbed/plan.md).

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

| Item | Status | Where documented |
|---|---|---|
| 1. DC operating point baseline | ✅ done | "Verified DC operating points" section |
| 2. CV-to-gain transfer function (coarse) | ✅ done bench 2 | "CV-to-gain transfer function (measured)" section |
| 3. CV-to-gain transfer function (fine, stitched-drive) | ✅ done bench 5 | "Extended high-CV gain characterization" section |
| 4. Frequency response at multiple CV settings | ✅ done bench 3 | "Frequency response and THD characterization" section |
| 5. THD vs. signal level at fixed CV | ✅ done bench 6 | "THD vs. signal level" section |
| 6. Output noise vs. CV | ✅ done bench 4 | "Noise floor characterization" section |
| 7. Control feedthrough (CV-to-output bleed at no-signal) | open | — |
| 8. ~~Distortion null trim adjustment~~ | withdrawn 2026-09-24 | the trim is in the parent's sidechain, see *Distortion trim (R232)* |

**Item 7 remaining:**

- **Control feedthrough.** Input grounded, modulate CV with low-frequency sine (10 Hz, ~100 mV pp). Measure CV signal appearing at output. Quantifies how much CV bleeds into audio. Bench 4 already gives a related number (−50 dBc AM from 2.94 mVrms CV-line residual at typical signal levels) but a dedicated low-frequency CV modulation test would directly characterise the bleed transfer function at idle.
- ~~Distortion null trim~~ — withdrawn: R232 belongs to the parent's sidechain detector, not to
  the module's support circuit. See *Distortion trim (R232)*.

### Phase 2: visual + netlist extraction

Goal: capture the topology of the visible (non-potted) circuitry on the daughter board so the README's "Visible components" descriptions can move from inferred to verified.

#### Next bench session — quick "complete the documentation" pass

Three small tasks that together convert the prose description into something a reader can audit. Module can stay on its current rig (no rewiring needed); power off the ±15 V before handling.

1. **Photographs of both sides.** Top and bottom views, square-on (camera parallel to board), consistent diffuse lighting (window or lightbox, no harsh single-source shadows), at least 1500 px on the long edge. Aim is "every component package and resistor band visible" — phone macro mode is fine. Save as e.g. `photo_top.jpg` / `photo_bot.jpg` in this directory and reference from this section. Useful diagnostic: includes any visible factory trim positions, which should be recorded before any further disturbance to the module.

2. **Resistor value table.** Read every resistor's 4-band colour code (or use a magnifier app on the photos from step 1). Number them R1, R2, … in some consistent scheme (e.g. by physical position top-left to bottom-right) and tabulate in this section as:

   | Tag | Value | Tolerance | Location / role (if obvious) |
   |---|---|---|---|

   This converts "numerous 1 % metal-film resistors" in the Visible Components section into actual numbers that anyone modelling the V-to-I divider, trim summing node, or bias regulator can use directly. ~15–30 min for the typical ~15–30 resistors.

3. **Identify the "2× small red components."** Currently the README hedges between film cap and zener diode. Out-of-circuit DMM diode-test would settle it (ratchet the test leads both ways: a zener shows ~0.6 V one way and reverse-breakdown above its rated voltage the other; a film cap shows OL both ways). If easier, an in-circuit capacitance reading will distinguish caps from non-caps even without lifting a leg. ~2 min.

After this session: edit this Phase-2 subsection with the photo filenames, the resistor table, and the red-component verdict. Then move on to (or defer) the deeper netlist-extraction tasks below.

#### Deeper netlist extraction (later sessions)

4. **Power-pin continuity check** for each visible opamp (RC4559 ×2, TL072). Verify each gets +15 V on its expected V+ pin, −15 V on V−, and ground reference where appropriate. Confirms our power-distribution assumption and catches any local regulation or decoupling we haven't accounted for. ~5 min with a beeper.
5. **Edge-connector → visible-opamp pin continuity trace.** Pin-by-pin from the 12-pin edge connector backwards into the visible circuitry. Identify which RC4559 channel sits on the differential input, which sits on the output / bias path, where the TL072 connects, and which TO-92 transistors are in series with which signals. ~30 min if methodical. Output: a hand-drawn or KiCad-captured schematic of the non-potted portion, with the potted block as a single labelled block.
6. **Potted-block lead naming.** Count exposed legs on the potted block, sketch their physical positions, and note which trace each connects to on the daughter board. Doesn't require decapsulation — just naming the leads (and inferring "this looks like a base, that looks like an emitter" from how they connect to bias resistors and the rest of the circuit) gives a topology hypothesis we can later test.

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

History-keeping list. Items already verified are kept (struck-through with a result note) so that anyone tracing the project can see what was originally hypothesised vs. measured. Items still open are at the bottom.

1. ~~**Pin 18/19 direction.**~~ **VERIFIED:** outputs at ±9.92 V symmetric (bench session 7).
2. **Internal topology of the potted block.** Hypothesis: Blackmer-class translinear cell with four matched BC337 NPN. Verification: requires netlist extraction of daughter board and possibly decapsulation of potting. **Not required for 500-series build use.**
3. **Function of the auxiliary RC4559 and TL072.** Hypotheses: differential input stage / I-to-V converter / bias generator / reference buffer. Verification: trace power, inputs, and outputs of each opamp on daughter board. **Not required for 500-series build use.**
4. **Whether the differential input is truly balanced or just provides single-ended access.** The Dual Limiter uses pin 4 only with pin 3 grounded. The 900-series console application may use both. Verification: test the module driven differentially vs. single-ended and compare CMRR/THD.
5. ~~**CV polarity.**~~ **VERIFIED:** positive CV = more gain.
6. ~~**Active CV range.**~~ **VERIFIED and EXTENDED (bench 5):** linear at least to pin 1 = +4 V (positive side, where it gives +39 dB gain). Negative side characterised to −2 V; deeper negative-CV characterisation needs source-amplification rig.
7. ~~**Control law slope (mV/dB).**~~ **VERIFIED:** 9.74 dB/V (refined in bench 5 from initial 9.6 dB/V). Linear ±0.04 dB/V from pin 1 = +1 V to +4 V; small CV-knee nonlinearity within ±0.3 V of zero.

### Still relevant for design quality / spec measurements

8. ~~**Audio quality measurements:** THD vs. signal level at fixed CV; THD vs. CV at fixed signal level.~~ **CHARACTERISED in bench session 6:** THD floor 0.025–0.033 % at unity, drops to 0.0055–0.013 % at +10 dB gain (translinear bias-current effect). Output ceiling +10.5 dBu (I-to-V rail-limited). Knee sharp; recommend peak output ≤ +6 dBu for transparent operation. THD spectrum at typical operating point not yet captured — defer to compressor-prototype testing.
9. ~~**Frequency response at multiple gain settings.**~~ **CHARACTERIZED in bench session 3:** flat ±0.5 dB across 100 Hz – 12 kHz at every CV setting; no bandwidth narrowing at high GR. (LF behaviour below 100 Hz still requires an analyser-side improvement.)
10. ~~**Noise floor referred to input.**~~ **CHARACTERIZED in bench session 4:** output noise floor ~140 µV across most of the operating range; not Blackmer-class. ~78.9 dB unweighted dynamic range with a +4 dBu line driver. CV-line itself contributes ~−50 dBc AM via 2.94 mVrms PSU residual — recommend RC filter on pin 1.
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
- Datasheet, schematic and parts list: `studer_component_1.915.700_info.pdf` — Studer Professional
  Audio System Components, Dual Limiter 1.915.700 (printed 11.12.2006). Page 3 is the full parent
  schematic SC 1.915.700 (3.3.83 / 16.7.84), page 4 the card layout, page 5 the parts list, which
  lists both VCA positions as **1.911.290.81 STUDER VCA-BOARD** — this module — and gives
  `IC..2 LF353N … TL072` as interchangeable. The schematic draws the VCA as a numbered box, so it
  confirms the module's pin usage and everything around it, but nothing of its internals.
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
| Bench session 7 | Core rails measured; U2 identified as LF353N with a suspect A section | R50 delivers 6.08 mA into CORE_TOP, only 0.82 mA leaves via U2B, R11 carries nothing. Rails +1.073/+0.089 V, Q3 reverse-biased. U2 is an LF353N here (not the photographed board's TL072); its A section shows 0.72 V follower error and ~20 nA input current while the B section is normal. |
| Bench session 7 | BIAS OUT disagreement settled against the simulation | Re-measured the first power-up fingerprint on the working module. References are ±9.92 V (session 1's ±9.19 V superseded). BIAS OUT +82 mV with −IN at +7.6 mV in the same sweep, excluding the probing-slip theory: the simulation's −3.90 V is the error. Supply 26/24 mA. |
| Bench session 2 | CV-to-gain transfer function characterized | Sweep from −10 V to +10 V via separate PSU. Linear region from −2 V to +2 V at 9.6 dB/V symmetric slope. Active range ±4 V. Polarity: positive CV = more gain. Saturation at high gain limited by I-to-V clipping (12.9 V AC); at low gain limited by 1.1 mV bench noise floor. |
| Bench session 2 | Goal reframed: 500-series compressor PCB build | Reverse-engineering complete enough for PCB design. Remaining work shifts to audio quality measurements (THD, frequency response, multi-module variance) for design refinement. |
| Bench session 3 | First AC sweeps with `ac` CLI via Fireface | Four log-spaced 20 Hz – 20 kHz sweeps at CV = 0 / −1 / −2 / +1 V. Gain at 1 kHz reproduces bench-2 transfer function within ≤0.7 dB; effective slope ≈9.7 dB/V. Frequency response flat ±0.5 dB / 100 Hz – 12 kHz at every CV. THD <0.1% above 100 Hz. LF (≤65 Hz) THD numbers are CV-independent → analyser artefact, not DUT. Noise floor scales 1:1 with gain → dominated by source-amplified noise, not DUT-intrinsic. Rig ceiling reached at CV = +1 V (ADC at −1.28 dBFS); higher CV requires source attenuation. Caveat: cold-side grounded → absolute dBu off by up to ~6 dB, ratios unaffected. |
| Bench session 4 | DUT-intrinsic noise floor characterized | Input physically shorted (DAC unplugged, pin 4 to GND through 3 kΩ). 5-point CV sweep with DMM-verified pin 1 voltage. Output noise plateaus at **130–160 µV** across CV = −1 to +2 V (a 30 dB gain span — only 1.5 dB noise variation), drops sharply to **39 µV** at CV = −2 V. Pattern indicates a fixed post-gain noise floor rather than Blackmer-class input-referred noise. DAC contribution measured at +2.3 dB above DUT-intrinsic at CV ≈ 0 V — significant but not dominant. Bench PSU revealed to have **+227 mV constant DC offset** (all bench-3 CV labels were therefore off by +0.23 V; 9.6 dB/V slope unaffected) and **2.94 mVrms residual AC** on the CV line (produces ~−50 dBc AM on audio at typical signal levels — flag for compressor PCB to filter). |
| Bench session 5 | High-CV gain extension via stitched drive sweeps | Five-point sweep with drive level reduced 10 dB per +1 V CV step to keep ADC out of clipping. CV pin 1 walked from +0.25 V to +4.00 V (DMM-verified). **Slope refined to 9.74 dB/V** (linear ±0.04 dB/V from +1 V to +4 V) — substantially flatter than the previously-published 9.6 dB/V. **No saturation at +4 V CV** — module tracks linearly to at least +39 dB gain. THD drops from 0.17 % to 0.02 % as CV rises (translinear core's bias current rising with gain). Small CV-knee nonlinearity (~13 dB/V transitional slope) within ±0.3 V of pin 1 = 0 V — recommend trim-to-unity calibration at the actual operating bias point. PSU offset drifted slightly (227 → 253 mV between sessions) — track with DMM, don't trust setpoint. |
| Bench session 6 | THD vs. signal level characterised | `ac plot level` sweeps at CV = 0 V and CV = +1 V, 1 kHz fixed, 30-point drive sweeps. **THD floor at unity gain: 0.025–0.033 %** (flat across 46 dB drive range). **THD floor at +10 dB gain: 0.0055–0.013 %** — 3–6× lower than unity. Confirms log-domain VCA characteristic: bias current scales with CV → higher gain = lower distortion. Friendly for compressor: minimum distortion at make-up-gain operating points. **Output ceiling: +10.5 dBu** at both CVs — confirmed I-to-V NE5532 rail-clip, not DUT clipping. PCB design recommendation: target peak output ≤ +6 dBu, optionally use ±18 V rails on I-to-V for +2 dB more headroom. Bench note: rig disconnect mid-sweep produced obvious bogus data (gain ≈ −90 dB) — re-running after reconnect gave clean numbers. |
| 2026-09-24 | SMD layout accepted | BCM56DS/BCM53DS core with same-die replica, centred; reviewed in the 3D view. Testbed board accepted the same day. |
| 2026-09-27 | Boards and parts ordered | 5 boards + top stencil from JLCPCB; parts, testbed and solder paste from Mouser (`production/mouser_order.csv`). |

(Use this section to log progress, measurements, and any deviations from the plan.)
