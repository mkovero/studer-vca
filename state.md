# Working state — Studer 1.911.290.81 VCA

Handoff notes for picking this up in a fresh session. The reference documentation is
[`README.md`](README.md) (module, bench data, design decisions, open questions) and
[`tools/README.md`](tools/README.md) (toolchain and gotchas). **This file is only what you need to
know to continue** — the state of each artifact, what is in flight, and what to do next.

Written 2026-09-22, after the TL431 reference swap and the placement relaxation.

## Artifact state

| Artifact | State |
|---|---|
| Schematic (`studer-vca.kicad_sch` + 4 sheets) | **Current and correct.** ERC clean apart from kicad-cli library-table warnings. Carries the 2026-09-21 corrections (R38/R39 junction → REF−, R36 1.8 k, R37 6.81 k, R38 9.31 k, C4–C9 decoupling) and the 2026-09-22 reference swap: **U4 is a CJ431 shunt reference in SOT-23**, with new **R51 14.7 k** and R47 10 k as its divider |
| PCB (`studer-vca.kicad_pcb`) | **Fully routed, single-sided, parts at their original Studer positions** — 0 unconnected, 0 DRC errors above the fixed-geometry floor, 807 segments, 136 vias (all 0.6/0.3 mm), 74 footprints all 0603, schematic parity clean, no silkscreen or dangling-copper warnings. Routed by KiCadRoutingTools in ~25 s. The only DRC errors are J1's 12 `copper_edge_clearance`, inherent to the edge connector. Never reviewed by eye; see *Next actions* |
| `production/` | **Stale** (2026-09-19, old outline, old netlist, no R51). Do not order from it. Regenerate with `tools/fab.py` only after the board is routed |
| Simulation (`tools/sim/`) | Matches the bench on the bias loop, CV law, supply current and THD, and now models the TL431. Use `.options temp=45` to compare against a warm module |
| Hardware | Working module on the bench with the sessions 1–6 rig connected (servo on pads 5/6, 10 k on pads 1/2, pad 3 grounded, 3 k into pad 4). Still has the **original 78L62**, so it is the 6.0 V reference the model is tuned to. R36 may still have a lifted leg — check before believing any bias-chain reading |

## What changed on 2026-09-22

**U4: 78L62 series regulator → TL431 shunt reference.** Full detail in README, *The reference
becomes a shunt*. The short version:

- R40 (3.6 k) now feeds the cathode straight from +15 V; the anode is on −15 V; **R51 14.7 k** (new
  part) and R47 10 k divide the cathode back to REF. V(K,A) = **6.192 V** (6.195 in the model).
- Built to **Studer's nominal 6.2 V**, not to the 6.0 V the aged 78L62 in the bench module puts
  out. REF± follows U4 at **3.45 V/V**, so the references sit ~0.67 V above that module's —
  expected, not an error, but remember it when comparing a new board against the bench tables.
  R51 = 14.0 k reproduces the bench unit's 6.0 V if a build should ever match it.
- The board is now **fully machine-assembled except J1** — U4 was the last hand-soldered part.
- Model vs the old one: CV law, bias and gain slope unchanged to within 0.03 dB; REF+ goes
  9.070 → 9.744 V at 27 °C and 9.771 → 10.445 V at 45 °C; +15 V draw rises ~1.4 mA; line
  regulation improves from ~1–2 mV to 0.2 mV. Shunt current 4.35–6.01 mA over ±10 % rails
  (part minimum 1 mA), ~32 mW in a SOT-23.

**Placement relaxed — and the board routed completely for the first time.** `relax_placement()` in
`make_pcb.py` anneals position and orientation instead of reproducing the original through-hole
spots. The core's 2 × 2 common-centroid block and each decoupling cap beside its op-amp's supply
pin stay rigid; J1 is fixed; positions snap to 0.25 mm and orientations to 90°. `RELAX=0` restores
the old behaviour.

The lesson is that wirelength is the wrong objective on its own — spacing is what routes. Same
annealer, same seed, only `GAP` (the margin held between courtyards) changed:

| placement | weighted wirelength | unconnected |
|---|---|---|
| original through-hole spots | 960 mm | 3 (best ever) |
| relaxed, `GAP` 0.15 | **600 mm** | 9 |
| relaxed, `GAP` 0.5 | 685 mm | **0** |

The *tightest* placement is the *worst* to route: all 9 failures at `GAP` 0.15 were via drops — an
F.Cu and a B.Cu track on one net that could not be joined because a 0.6 mm via had nowhere to go —
and 8 of 9 were core nets. `GAP` now defaults to 0.5.

**Then the decoupling came round to the front** (six caps on the back were buying a second assembly
setup at the fab), which cost enough front-side area that the board stopped routing — 6–12 links
short. **Moving the passives to 0603** bought it back and more:

| board | weighted wirelength | unconnected |
|---|---|---|
| 0805, decoupling on the back | 685 mm | 0 — but two assembly sides |
| 0805, decoupling on the front | 732 mm | 6–12 |
| **0603, decoupling on the front** | **668 mm** | **0, single-sided** |

**Then the original placement came back, and it is what ships.** The relaxation existed to get
*freerouting* through the board; with KiCadRoutingTools the original through-hole positions route
clean in ~25 s, 0 unconnected. They are the hand-laid Studer layout — U1 and U2 stacked on the
left, Q1–Q3 in a column, the core pairs symmetric in the middle, resistors in tidy columns — and
they are prettier than anything the annealer produced. `snap_axes()` then pulls parts that nearly
share a line onto it: the positions come from measuring a photograph, so parts Studer drew on one
axis sat up to 0.27 mm apart. 118 nudges, none over 0.3 mm, and the columns read as columns.
`SNAP=0` keeps the measured positions. `RELAX=0` is now the default. The only
thing they needed was keeping the decoupling caps off J1: those are parts the original board never
had, and with no annealing pass nothing else moves them (C7/C9 sat on the connector).

Also 2026-09-22: **R9, C1 and C2 went 0603 too**, so the board is one size throughout — three
odd-sized parts among sixty read as an accident. R9 22 M is `C2906496` (0603, ±1 %, thick film,
extended: no thin-film 22 M exists in 0603), C1/C2 10 n C0G are `C389113` (YAGEO
CC0603JRNPO9BN103, 50 V, same family as C3).

**The structured layout is still there** under `RELAX=1 STRUCTURE=1`, because wirelength alone produces organic
scatter and this is a board that should look hand-laid. `STRUCTURE=1` (default) in `make_pcb.py`:
every part centre on one of eight rows 2.5 mm apart; U1, U2 and U3 on one axis row, one per
schematic block, all lying the same way; the core 2 × 2 block square and centred on the board;
each schematic sheet in its own x band, left to right in signal order (A CV in, B input/bias,
C core, D references), which also matches the connector - CV/IN on pins 1-6 at the left, OUT/REF/
supplies on 17-22 at the right; passives all horizontal. The annealer starts from a seed that
already fills each block row by row: it can only move parts a few mm at a time, so a part seeded
in the wrong block could never escape (Q12 sat 24 mm outside its band for 160k moves). Wirelength
rises 668 → 842 mm; that is the price of order. It routes clean too (945 segments, 153 vias), but
the original placement is both faithful and better looking, so it is not the default.

**And the router changed.** Freerouting on the structured layout: 8 attempts, 24 min, best 2
unconnected. **KiCadRoutingTools** (installed at `/home/mui/src/KicadRoutingTools`, used when
present, `ROUTER=freerouting` for the old path): 0 unconnected in ~35 s, deterministic. Getting
there took three fixes, all in our pipeline rather than the router - see `tools/README.md`: a net
name with quotes dropped from `--nets`, GND left unrouted, and a board file whose footprint order
changed every run.

**Two bugs this exposed**, both hidden by J1's 12 permanent `copper_edge_clearance` errors (its
pads sit 0.2 mm from the edge because it is an edge connector, by design):

- the `n == (0, 0)` early exit could never fire, so every run ground through all six attempts even
  after a perfect route;
- `finish_last_mile()` accepted a fix only when `errs == 0`, so it was **dead code on this board**.

Both now score against the error floor measured on the unrouted board. No manufacturing rule was
relaxed to do it.

## Next actions, in order

1. **Review the routed board in pcbnew** — `studer-vca.kicad_pcb` is **fully routed, 0 unconnected**
   (2026-09-22: original Studer placement, routed by KiCadRoutingTools). No human has looked at it yet. Check the signal paths by eye: IN−, OUT, CV, and the core nets. Press **B** to
   refill the zones before running DRC. Expect exactly **12 `copper_edge_clearance` errors** — J1's
   pads against the board edge, by design, and the floor every score is measured against.
   Re-running `make_pcb.py` regenerates placement *and* routing from scratch, so it must run
   *before* any hand-routing, never after. Silkscreen is clean: `silk_boxes()` makes J1's "1-6"
   and "17-22" legends obstacles to placement, so nothing lands on them.
2. **Commit the routed board** before touching it by hand, because `make_pcb.py` overwrites that
   work on its next run.
3. **Regenerate production files**: `python3 tools/fab.py`.
4. Before ordering, see *Before ordering* below.

## Before ordering

- **Verify U4's pinout against the part actually ordered.** The JLC basic CJ431 (C3113) uses the
  **TL432** SOT-23 order — 1 REF, 2 K, 3 A — which is why the symbol is `TL432DBZ`. A part with the
  TL431 order in the same footprint would put the +15 V feed on REF. Check the pin table, not the
  name.
- **Source the four parts in `production/bom_manual.csv`**: **R37 6.81 k, R38 9.31 k, R51 14.7 k**
  (E96 0603 thin film) and J1. Everything else — 70 of 74 — carries an LCSC number. The 0603 parts
  were recovered from the project's own first iteration (`git show beb19ff^:tools/assign_parts.py`),
  which was 0603 throughout, so they are values that were already checked once.
- Check the JLC CPL rotations (SOT-23 / SOT-363 / SOIC are the likely ones to be off).
- Review the autorouted signal paths (IN−, OUT, CV) and decide the edge-pin hardware for J1.
- Board thickness measured 1.4 mm; confirm against the fab's stock list (1.2 and 1.6 are usual).
- **Soldermask: matte black** — the owner's choice. An order-time option at JLC, not in the gerbers.

## Open question — one left

**Pad 4 (−IN) is not a virtual ground on the bench.** It reads 48.5 mV AC from a 100 mV source
through 3 kΩ (Zin ≈ 2.8 kΩ); the model gives 0.0001–0.0011 of the source (Zin 0–3 Ω) at CV −2/0/+2
and at both 27 °C and 45 °C. The 2026-09-21 bias corrections did not change it, and neither does
the TL431 swap. Meter loading cannot explain it — that lowers a reading, it does not raise it.

**Next measurement:** with 1 kHz applied, AC volts at **U2 pin 6** (same node as pad 4) and **U2
pin 7** (BIAS OUT). If pin 6 shows ~48 mV while pin 7 barely moves, U2B's loop is not closed at
audio the way the schematic has it — which would be another connectivity difference, in the same
family as the R38/R39 one. Full detail in README, *Open questions*.

## Decisions still pending

- **0603 passives — adopted 2026-09-22**, reversing the earlier rejection. That rejection argued
  space was never the constraint because the original board fits every part as through-hole. True
  of the original, but not of this one: with the decoupling moved to the front for single-sided
  assembly, the board would not autoroute, and shrinking the passives is what bought the room.
  R9 (22 M), C1 and C2 (10 n C0G) stay 0805 — no proper 22 M exists in 0603.
- **REF± target — decided 2026-09-22: build to nominal.** R51 = 14.7 k, V(U4) = 6.192 V. The bench
  module's own 78L62 sits at 6.0 V, so its REF± runs ~0.67 V lower than a new board will. Change
  R51 to 14.0 k only if the goal changes from "build the design" to "reproduce this unit".

## Watch out for

Full list in `tools/README.md` under *Gotchas*. The ones that cost the most time:

- **`make_pcb.py` regenerates everything** — placement, routing, pours. Hand edits do not survive.
- **`sch_redraw.py` rebuilds all four sheets** from its layout tables, including U4 and R51 from
  its `BUILD` table. Hand edits to the sheets do not survive either; port them into the tables.
- **`pcb_nets.py`'s board comparison will now flag U4** and that is correct: the photo-derived board
  netlist is the 78L62 wiring (VI / GND / VO) and the schematic is the shunt (K / A / REF). There is
  no alias that can reconcile them, because the VI node no longer exists. It is the one place the
  reconstruction deliberately departs from the original board.
- **An in-circuit resistance reading is bounded neither above nor below.** The network pulls it
  down, probe contact pushes it up. R37 read 4.8 k, 46 k and 107 k on different attempts before
  lifting R36's leg gave a clean 6.8 k. Lift a lead when it matters.
- **Read both leads of a resistor in the same sweep.** R10 and R11 each have one lead on BIAS OUT
  and one on a core rail; probing the wrong lead of each gives two near-identical numbers that look
  exactly like a collapsed rail pair. That cost several hours and a lot of wrong theorising.
- **Disconnect the PSU and the rig before any ohmmeter work** — supply capacitors and bleeders sit
  across the rails and corrupt the reading. The same measurement gave 680 Ω, 5.7 kΩ and 52 kΩ as it
  got progressively more isolated.
- **ngspice's failed operating point is silent.** It substitutes an unsettled transient op and
  prints only a note. Check for `Transient op` in the output before trusting any `op` or `ac`
  result. This is what made the OPA1642 look broken for weeks.
- **Run ngspice from `overlay/sim/`** — that is where `.spiceinit` sets `ngbehavior=psa`, and
  without it the Philips BJT models fail to parse with "Undefined parameter [philips]".
- **The module self-heats and REF± drifts ~39 mV/°C.** Bench readings are only comparable once it
  has settled; the model solves at 27 °C by default. The TL431 does not change this — the drift is
  Vbe-referenced in Q12/Q13, not in U4.

## Tools worth knowing

| Script | Use |
|---|---|
| `tools/probe_volts.py` | Generates `overlay/probe_volts.html` — a powered-probe page showing each target net at every pad that carries it, solder-side view, J1 landmarks. This is how the bias network was traced |
| `tools/pin_ohms.py` | Expected edge-pin resistances from the netlist, for checking an assembled module with no power |
| `tools/sch_redraw.py` | Regenerates all four sub-sheets from layout tables, and builds U4/R51 from its `BUILD` table |
| `tools/sim/run_sim.py` | DC fingerprint, servo DC, CV sweep vs bench → `overlay/sim/report.txt`. Excludes the `opa` build deliberately, since its `op` path misreports that build |
| `tools/make_pcb.py` | Board generation, ~3 min end to end and byte-reproducible. `--no-route` for placement only; `--congestion [board]` for the one-second via-room check; `ROUTER=krt\|freerouting` (default krt when `KRT=/home/mui/src/KicadRoutingTools` exists), `KRT_GRID=0.05`; `PARALLEL` / `ATTEMPTS` for the freerouting path; `RELAX=1` to anneal off the original spots (`STRUCTURE=0` for the unstructured annealer), `RELAX_MOVES` / `RELAX_SEED` to tune the annealer |
| `tools/fab.py` | Gerbers, drill, CPL, BOM into `production/` |
