# Project state — Studer 1.911.290.81 VCA

Working notes that aren't in `README.md` (module, bench data, status summary) or `tools/README.md`
(toolchain). Written 2026-09-19 at commit `9195f2d`; newest first where it matters.

## Where things stand

| Area | State |
|---|---|
| Schematic | Matches the traced + probed board on every net (`overlay/compare.txt`: 0 add / 0 conflict / 0 gap). ERC: no errors; only kicad-cli library-table warnings |
| Simulation | Signal path, CV law, pin 6, references and supply current match the bench. **BIAS OUT and THD do not** (see Open issues) |
| SMD parts | Assigned (JLC/LCSC), all passives 0805, matched-pair core, U2 TL072, C4-C9 decoupling |
| PCB | Decoupling added; **3 unconnected items left, DRC 0 errors**, schematic parity clean. Needs the last 3 links hand-routed in the GUI, and the outline redone from the caliper numbers. `production/` is stale - do not order from it |
| Not done | Outline correction from the caliper numbers, JLC rotation check, visual review of autorouted tracks, thermal/mismatch simulations |

## Decisions and why

- **U2 stays TL072** (2026-09-20, owner's call): the OPA1642 is a verified drop-in *in simulation*
  (issue 4), but open issues 1 (BIAS OUT) and 3 (THD) are still unexplained. Swapping the op-amp
  would add a variable to the very measurements that do not yet add up. Revisit once the bench
  re-measurement explains BIAS OUT and THD; the OPA1642 findings are kept for that day.

- **Caliper measurements of the working board** (2026-09-21) vs the photo-derived design:

  | | design | measured |
  |---|---|---|
  | outline | 60.96 x 25.0 mm | **60.25 x 24.30 mm** |
  | J1 pin 1 centre from left edge | 5.08 mm | **2.54 mm** (a full pitch out) |
  | last fitted pad from right edge | 2.73 mm (photo) | 3.54 mm |
  | pad row centre above bottom edge | 2.11 mm | **1.0 mm** |
  | pitch | 2.54 mm | 2.54 mm confirmed |
  | thickness | 1.6 mm assumed | **1.4 mm** |

  The photo scale was off; pin 1 being 2.54 mm out alone would stop the board seating. **Not yet
  applied to `make_pcb.py`**: the two edge margins do not reconcile with the pitch (60.25 - 2.54 -
  3.54 = 54.17 mm against 21 x 2.54 = 53.34 mm, 0.83 mm unaccounted), so the pad 1 -> pad 22 centre
  span still needs measuring. Also check 1.4 mm against the fab's stock thicknesses - it sets how
  the edge connector grips, and 1.2/1.6 are the usual options.

- **In-circuit resistance check of the working module** (2026-09-21, `tools/pin_ohms.py` + DMM,
  no power): **found nothing that needs changing.** R10, R11, R50, R29, R32, R39 match the
  schematic. Readings that came out *above* the drawn value (R36 1.66 k vs 1.5 k, R38 5.4 k vs
  4.7 k, edge-pin pairs 5-12 / 8-12 some 20 % high) were first taken as real differences; they are
  explained by **contact resistance** - the owner's colour codes and the removed parts confirm
  R36 1.5 k, R37 9 k, R38 4.7 k as recorded. Two readings on this board were outright impossible
  (R10 1.1 M, R37 46 k), so probe contact here is marginal and readings need repeating.
  **Gotcha**: an in-circuit reading is the part in parallel with the rest of the network *plus*
  whatever the probes add in series, so it is bounded neither above nor below. A reading only means
  something when it repeats. `tools/pin_ohms.py` prints the expected edge-pin resistances, but read
  them as order-of-magnitude checks, not as evidence of a few per cent.
  Issue 1 is untouched by any of this: with R36/R37/R38 perturbed, the simulation moves BIAS OUT
  from -3.886 V to at most -3.691 V, against the bench's -0.096 V.

- **Decoupling added 2026-09-20**: C4-C9, 100 nF X7R 0805 (JLC basic C49678), one per op-amp supply
  pin (C4/C5 U1, C6/C7 U2, C8/C9 U3). Each sits on the **back**, directly under its op-amp, one pad
  by the supply pin (short via) and the other in the B.Cu GND pour; `tools/make_pcb.py` `DECOUPLE`
  places them and now compares courtyards per board side. The board had none at all, and any modern
  op-amp (see issue 4) is less forgiving about that than the TL072.

- **Board = connectivity truth, probes override drawing.** 123 bare-board continuity probes
  (`tools/probe.csv`: 80 beep, 37 open, 6 "visual"). The J1.4/U2.6 ↔ core-input trace is visibly
  present but its copper is broken on the bare board; recorded as `visual` (connected).
- **Existing schematic connections were trusted where they existed** (owner's instruction), and
  changed only where probes proved otherwise: R19.2 on U1A output (not U1B+), C3.2 on the core input
  node, Q12.1 / R48.2 / U3.5 one net (neither on a supply), J1.9 = U3.6/U3.7 (U3B follower → REF−),
  R24.2–R25.1 link removed, R39.1 on NET1 (not NET2), NET1 = old NET4 (one net).
- **Sheets redrawn by function** (2026-09-19, `tools/sch_redraw.py`): A CV input (U1), B input amp +
  bias (U2, Q1–Q3, R7–R15, R50, C2, C3), C log core (Q4–Q7, R16–R18, R23–R39), D references (U3, U4,
  Q12, Q13, R40–R49); B had been empty and bias/reference parts were spread over A/C/D. Connectivity
  unchanged (pin groups compared with the previous netlist). Net renames: `Q1_B` → `CORE_TOP`,
  `NET1` → `CORE_BOT`, `NET5` → `CV_POS`, `Q6_B` → `CV_NEG`, `R29_1` → `C/CORE_BIAS`; the other
  pin-named labels (`Q4_C`, `NET2`, `R19_2`, …) are now plain wires with KiCad's auto names. PCB nets
  renamed in place (no re-route), parity clean. Older notes below use the old names.
- **Local labels → global labels**: same-named labels on different sheets (NET3/NET4/NET5) were meant
  to connect; KiCad doesn't connect local labels across sheets.
- **Transistor pinouts from the component photo** (`studer-vca.jpeg`): TO-92 flat face + middle leg
  bent to the round side; BC337/BC327 C-B-E looking at the flat face. Rule reproduced the known
  emitters of all 8 core devices, U4 VI/VO and Q12/Q13. It corrected Q2 (C/E swapped → symbol
  mirrored, `mirror y` at 90° rotation) and Q7 (B/C swapped).
- **Core types**: owner recalls the potted rows BC337 / BC327 / BC337 / BC327 from the Q4 end →
  Q4/Q8 NPN, Q5/Q9 PNP, Q6/Q10 NPN, Q7/Q11 PNP (complementary class-AB). The earlier guess (Q6/Q10
  PNP, Q7/Q11 NPN) simulated as a half-wave rectifier (44 % THD). Confirmed by marking: Q2 BC327,
  Q4 BC337, and (read off the working board 2026-09-21) Q1 / Q3 / Q12 / Q13 all BC337. That closes
  the last unknown: Q12 had only been inferred NPN from the circuit (grey body, different make).
  No design change — all four are BC817-40 in the SMD build and BC337-40 in the simulation.
- **Measured original values** (pulled parts): R9 21.493 MΩ (→ 21.5 M 1 %, fitted 22 M), R46 1.8 k
  (read as 1.2 k), R21/R22 swapped (now 68 R / 2.2 k), R7 4.7 k, R10/R11 1.2 k, R13 6.2 k,
  R14/R15 3.3 k, R36 1.5 k, R37 9 k, R38 4.7 k, R39 1.5 k, R40/R41 3.6 k, R42 56 k, R43 910 R,
  R44/R48 10 k, R45 620 R, R47 10 k, R49 750 R, R50 1.5 k.
- **Parts** (`tools/assign_parts.py` docstring has the table): thin film 0.1 % 0805 everywhere (R49
  750 R only 1 % in 0805), C1/C2 10 n C0G 0805 (were film), C3 220 p C0G 0805; core → BCM847BS
  (Q4 = Q4+Q8, Q6 = Q6+Q10) and BCM857BS (Q5 = Q5+Q9, Q7 = Q7+Q11) — each dual holds a gain loop's
  mirror devices on one die; Q1/Q3/Q12/Q13 BC817-40, Q2 BC807-40; U1/U3 NJM4580E (no 4559 at JLC);
  U2 **TL072** (kept — issue 4 and the decision above); U4 LM78L62ACZ
  TO-92 hand-solder (no 6.2 V 78L in SMD; L78L06 SOT-89 would be 6.0 V); J1 project footprint
  `Studer_Edge_12of22_P2.54mm` (1.6 mm pads, 1.0 mm drill, split courtyard).
- **No part is a JLC basic part** — every line is extended (~30 unique × JLC loading fee).
- **PCB geometry** from the registered photos in the connector frame: measured 60.83 × 24.92 mm,
  J1.1 4.94 mm from left, J1.12 2.73 mm from right, pad row 2.11 mm above the bottom edge; rounded to
  60.96 (2.4") × 25.0 mm, pin 1 at 5.08 mm. Connector pitch confirmed 2.53 mm (22 positions, 7–16
  unfitted). Photo scale: 47.67 px = 2.54 mm. `Untitled.dxf` (640 × 175.5 mm) and `chassi.dxf` are
  not this module (chassis/panel drawings).
- **PCB layout choices**: parts at their original positions; U4 back at its original top-right spot
  with the body over the top edge (as on the original); matched pairs as a 2 × 2 common-centroid
  cluster (NPN pairs on one diagonal, top half above bottom half, 4 mm pitch); core, IN−, OUT and
  BIAS IN routed first on a clear board; GND pours both layers (SMD solid, THT thermal, floating
  islands removed) + stitching vias; rules 0.2 mm signal / 0.127 mm clearance / 0.3 mm supplies,
  board minimums set to JLC standard (0.1 mm track, 0.2 mm hole clearance). A no-tracks area under
  the core cluster was tried and dropped (congested the bottom layer, marginal thermal gain).

## Open issues

1. **BIAS OUT (pin 5) −0.096 V on the bench vs −3.9 V simulated.** R50 feeds ~6 mA from REF+ into the
   core's top rail; with the probed wiring that current can only leave through U2B via R10/R11.
   Bench supply current (~23 mA/rail) matches the simulation (23.4 / 23.1 mA) only if U2B does sink
   it — so the bench BIAS OUT reading is the suspect. Every bias-loop connection is probed and every
   value measured. Ruled out: second DC state, R14/R15 ratio, 1 Ω → 1 k core resistors, R50 on other
   nets, all 8 core type combinations, Q1/Q3 as PNP, CV ADJ trim position.
2. **Pin 4 AC 48.5 mV on the bench** (100 mV through 3 k): a complementary core makes pin 4 a virtual
   ground (~0 V). Also suspect; re-measure together with BIAS OUT on the working module.
3. **THD** 0.6 % simulated (SMD build 1.3 %) vs ~0.03 % measured; simulated core idles at ~33 µA.
   Likely tied to issue 1; the simulation's THD is less trustworthy than its gain/DC results.
4. **OPA1642 in U2: resolved 2026-09-20 - it was a simulation artifact, not a circuit fault.**
   ngspice cannot solve the DC operating point with TI's OPA164x macro-model in **U2B** (dynamic
   gmin, true gmin and source stepping all fail; seeding from the TL072 solution does not help, nor
   do rshunt / gmin / itl / looser tolerances). It then falls back silently to a transient op, which
   stops long before R9*C2 = 0.22 s and the servo's 10u/1u settle - so the reported op point is an
   unsettled snapshot, which is what looked like a rail lock and a dead CV law. The same model in
   U2A converges fine. Read from a **settled transient** (tran to ~2.5 s) the OPA1642 matches the
   TL072 build exactly: gain -20.62 / -0.54 / +19.45 dB at CV -2 / 0 / +2, BIAS OUT within 3 mV,
   steady from 1.0 s to 2.5 s. C3 stays at 220 pF (470 pF measures identically; the settled IN-
   swing is < 0.1 mV either way). Cross-check: TLE2062 (9.4 MHz JFET dual, a plain Boyle model that
   does converge) reproduces the TL072's CV law at C3 = 220 pF, so the core loop tolerates a fast
   JFET part. Not yet verified on hardware, **and not being fitted**: U2 stays TL072 until issues 1
   and 3 are understood (see Decisions).
5. References simulate ±9.87 V vs ±9.19 V — within 78L62 / Vbe tolerance of the Q12/Q13 source.

## Next steps (not started)

- Re-measure on the working module in the bench rig: BIAS OUT DC, pin 4 AC; ideally the core rails
  (R50/R10 junction, R11/R39 core-side end), U2 pin 1, Q3 base (R13/R7 junction).
- Offered, awaiting a yes: thermal/mismatch simulations — global temperature sweep (CV slope drift),
  intra-loop ΔT 0.1 K (one die) vs 1 K (separate TO-92s), top/bottom-half ΔT, Is mismatch knob.
- Before ordering: caliper-check outline, J1 pin 1 offset and row height; review autorouted tracks
  (IN−, OUT, CV paths); check JLC CPL rotations (SOT-23 / SOT-363 / SOIC most likely off); decide
  the edge-pin hardware for J1.
- `tools/sim/run_sim.py` still reports gain relative to pin 4; the meaningful comparison turned out
  to be source → I-to-V output (bench: −21.6 / −2.5 / +16.8 dB at CV −2 / 0 / +2 V). Update it —
  and note its `op` + `ac` path silently misreports the `opa` build (issue 4): that build has to be
  measured with a settled transient (`tran 5u 2.5s`, read the last 2 ms).
- Bench-check the OPA1642 in U2 — **only after** issues 1 (BIAS OUT) and 3 (THD) are resolved; socket
  it and A/B against the TL072. Simulation says drop-in, but the real loop has board parasitics the
  models do not carry.
- Optional: distortion-null trim network (README) is external; not on this board.

## Simulation reference numbers (original parts, current schematic)

| | Bench | Sim |
|---|---|---|
| Source → I-to-V, CV −2 / 0 / +2 V | −21.6 / −2.5 / +16.8 dB | −20.6 / −0.5 / +19.5 dB |
| Slope | 9.6–9.74 dB/V | ~10.0 dB/V |
| Pin 6 open loop | −0.333 V | −0.32 V |
| REF± | ±9.19 V | ±9.87 V |
| Supply (first power-up) | ~23 / ~23 mA | 23.4 / 23.1 mA (corrected) |
| BIAS OUT | −0.096 V | −3.9 V |
| THD @ 100 mV, CV 0 | ~0.03 % | 0.60 % |

SMD build (TL072 in U2) tracks the original within ~0.1 dB in gain; THD 1.27 %.
CV ADJ trim (±9 V wiper through 330 k) moves core idle only 28–40 µA; not the bias explanation.

## Gotchas learned (tooling)

- KiCad applies **mirror after rotation** (`mirror y` at rot 90 swaps a BJT's C/E in place).
- `PWR_FLAG` lives in the `power` library but must not be treated as a net name.
- ngspice needs `set ngbehavior=psa` for TI's OPA164x model; node names with `+`/`-` break
  expressions (gen_spice sanitises them to `n_…p/m`).
- The old TI macro-models (RC4559, TL072) return output current to ground, not the rails.
- pcbnew 10 on Python 3.14: iterating `board.Tracks()` / `GetTracks()` raises (`SwigPyIterator.next`);
  index with `.size()` instead. Python objects are proxies — compare footprints by reference, not `is`.
  Courtyard caches must be rebuilt (`BuildCourtyardCaches()`) after moving a footprint.
- Freerouting treats nets that have a zone as planes; add pours **after** routing. Its result varies
  run to run — retry from placement and score (unconnected, DRC errors). Default JVM heap is 1/4 of RAM;
  unconstrained multi-threaded runs were OOM-killed on this 22 GB machine → `-Xmx1536m`, ≤ 2 threads.
- `kicad-cli pcb drc --refill-zones --save-board` is the reliable way to get filled zones into the file.
- `tools/sch_redraw.py` rewrites all four sub-sheets from its layout tables; hand edits in the sheets
  are lost on a re-run. After changing symbols by hand, either stop using it or port the change into
  its tables. It refuses a pin tip lying inside a wire unless listed in `tee_pins`.
- `tools/assign_parts.py` is one-shot; later part changes (0805, TL072, R46, R21/R22, core types) were
  edited into the sheets directly and mirrored into its tables for the record.
- The bare board has damaged copper in places — a non-beeping pair can still be a real trace.
