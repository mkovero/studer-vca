# Working state — Studer 1.911.290.81 VCA

Handoff notes for picking this up in a fresh session. The reference documentation is
[`README.md`](README.md) (module, bench data, design decisions, open questions) and
[`tools/README.md`](tools/README.md) (toolchain and gotchas). **This file is only what you need to
know to continue** — the state of each artifact, what is in flight, and what to do next.

Written 2026-09-22 at commit `4f39f9f`.

## Artifact state

| Artifact | State |
|---|---|
| Schematic (`studer-vca.kicad_sch` + 4 sheets) | **Current and correct.** ERC clean apart from kicad-cli library-table warnings. Carries the 2026-09-21 corrections: R38/R39 junction → REF−, R36 1.8 k, R37 6.81 k, R38 9.31 k, plus C4–C9 decoupling |
| PCB (`studer-vca.kicad_pcb`) | **Placement only — 0 tracks, 0 zones.** Has the corrected outline (60.25 × 24.30 mm, pin 1 at 4.0 mm) and all 73 footprints placed. Needs a full route |
| `production/` | **Stale** (2026-09-19, old outline, old netlist). Do not order from it. Regenerate with `tools/fab.py` only after the board is routed |
| Simulation (`tools/sim/`) | Matches the bench on the bias loop, CV law, supply current and THD. Use `.options temp=45` to compare against a warm module |
| Hardware | Working module on the bench with the sessions 1–6 rig connected (servo on pads 5/6, 10 k on pads 1/2, pad 3 grounded, 3 k into pad 4). R36 may still have a lifted leg — check before believing any bias-chain reading |

## Next actions, in order

1. **Route the board.** `FR_TIMEOUT=7200 python3 tools/make_pcb.py` (1–2 h; it retries six times and
   keeps the best attempt). It regenerates placement from the schematic every time, so it must run
   *before* any hand-routing, never after.
2. **Hand-route whatever it leaves open**, in the pcbnew GUI. Every run so far has finished 3–26
   links short, always in the congested core area where a 0.6 mm via (the fab minimum) will not
   fit. Press **B** to refill the zones before running DRC.
3. **Commit immediately after hand-routing** and note it here, because `make_pcb.py` will overwrite
   that work on its next run.
4. **Regenerate production files**: `python3 tools/fab.py`.
5. Before ordering: check the JLC CPL rotations (SOT-23 / SOT-363 / SOIC are the likely ones to be
   off), review the autorouted signal paths (IN−, OUT, CV), and decide the edge-pin hardware for J1.
   Board thickness measured 1.4 mm; confirm against the fab's stock list (1.2 and 1.6 are usual).

## Open question — one left

**Pad 4 (−IN) is not a virtual ground on the bench.** It reads 48.5 mV AC from a 100 mV source
through 3 kΩ (Zin ≈ 2.8 kΩ); the model gives 0.0001–0.0011 of the source (Zin 0–3 Ω) at CV −2/0/+2
and at both 27 °C and 45 °C. The 2026-09-21 bias corrections did not change it. Meter loading
cannot explain it — that lowers a reading, it does not raise it.

**Next measurement:** with 1 kHz applied, AC volts at **U2 pin 6** (same node as pad 4) and **U2
pin 7** (BIAS OUT). If pin 6 shows ~48 mV while pin 7 barely moves, U2B's loop is not closed at
audio the way the schematic has it — which would be another connectivity difference, in the same
family as the R38/R39 one. Full detail in README, *Open questions*.

## Decisions pending

- **U4 (the only through-hole part).** An LM78L62ACZ in TO-92, measured at 6.0 V, and the only thing
  preventing a fully machine-assembled board. Proposal on the table: replace with a **TL431**
  (SOT-23, JLC basic) as a shunt reference — cathode to the VO node, anode to −15 V, divider from VO
  to its REF pin, `VO = 2.495 × (1 + Ru/Rl)`, e.g. Ru 14.7 k / Rl 10 k for 6.2 V. R40 is already the
  feed resistor (~6.6 mA, well above the TL431's 1 mA minimum) and R47 becomes a bleeder. Changes
  the topology from series regulator to shunt, so simulate before committing. Bonus: REF± becomes
  adjustable, which is useful since it sets the CV trim span.
- **0603 passives — rejected.** Considered for routing congestion, but the original board fits every
  part as *through-hole* on the same outline, so space is not the constraint. The difficulty is that
  the SMD parts are pinned to the original THT positions (chosen when component leads did the
  routing) and freerouting is not as good as Studer's hand layout. If routing proves impossible, the
  lever is relaxing placement for non-critical parts, not shrinking them.

## Watch out for

Full list in `tools/README.md` under *Gotchas*. The ones that cost the most time this week:

- **`make_pcb.py` regenerates everything** — placement, routing, pours. Hand edits do not survive.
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
- **The module self-heats and REF± drifts ~39 mV/°C.** Bench readings are only comparable once it
  has settled; the model solves at 27 °C by default.

## Tools worth knowing

| Script | Use |
|---|---|
| `tools/probe_volts.py` | Generates `overlay/probe_volts.html` — a powered-probe page showing each target net at every pad that carries it, solder-side view, J1 landmarks. This is how the bias network was traced |
| `tools/pin_ohms.py` | Expected edge-pin resistances from the netlist, for checking an assembled module with no power |
| `tools/sch_redraw.py` | Regenerates all four sub-sheets from layout tables. Hand edits to the sheets are lost on a re-run; port changes into its tables instead |
| `tools/sim/run_sim.py` | DC fingerprint, servo DC, CV sweep vs bench → `overlay/sim/report.txt`. Excludes the `opa` build deliberately, since its `op` path misreports that build |
| `tools/make_pcb.py` | Board generation; `--no-route` for placement only |
| `tools/fab.py` | Gerbers, drill, CPL, BOM into `production/` |

## What changed this week (2026-09-19 → 22)

Detail is in README; this is the index.

- **Schematic redrawn by function** into four sheets (A CV input, B input and bias, C log core,
  D references) with functional net names. Connectivity unchanged, verified against the old netlist.
- **Decoupling added**: C4–C9, 100 nF per op-amp supply pin, on the back under each IC.
- **Open question 1 (BIAS OUT) solved.** The R38/R39 junction returns to REF−, not to a floating
  node, and three values in that chain were wrong (R36, R37, R38 — R37 and R38 swapped). The model
  went from −3.904 V to −64 mV against −58 mV measured.
- **Open question 3 (THD) solved** by the same fix: 0.60 % → 0.0493 % against ~0.03 % measured.
- **Open question 4 (OPA1642)** was a macro-model convergence artefact, not a circuit fault. U2
  stays TL072 by the owner's decision until the bench work is finished.
- **The reference "discrepancy" was temperature**, not an error: REF± moves ~39 mV/°C and U4 sits at
  6.0 V rather than the nominal 6.2.
- **Board outline corrected** from calipers: 60.25 × 24.30 mm, pin 1 at 4.0 mm (was 60.96 × 25.0
  with pin 1 at 5.08 — a full pitch out, which would have stopped the board seating).
- **Part identifications**: Q1/Q3/Q12/Q13 all BC337; U2 is an LF353N on this unit (Studer lists the
  TL072 as its accepted alternate, so both are factory-correct).
- **The parent documentation** (`studer_component_1.915.700_info.pdf`) confirms the module part
  number, every external circuit value and the pin usage. Page 3 is the full parent schematic.
