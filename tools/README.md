# Tools

Python tooling that took this project from annotated photos to a verified KiCad schematic, a
simulation, and a manufacturable SMD board. Everything regenerates from the inputs in the repo root
(`pcb-*.xcf`, `studer-vca.jpeg`, the KiCad sheets) plus the probe data in this folder.

## Environment

| Need | Used for | Notes |
|---|---|---|
| KiCad 10 (`kicad-cli`, `pcbnew` Python module) | netlists, ERC/DRC, footprints, PCB | system Python (`python3`) for anything importing `pcbnew` |
| numpy, pillow, opencv-python-headless, scipy, scikit-image | photo registration and trace extraction | e.g. `uv venv && uv pip install numpy pillow opencv-python-headless scipy scikit-image` |
| ngspice (≥ 42) | simulation | runs in PSpice-compat mode (`overlay/sim/.spiceinit`) |
| KiCadRoutingTools | autorouting (default) | `/home/mui/src/KicadRoutingTools` (override `KRT=`), github.com/drandyhaas/KiCadRoutingTools, MIT. Own `.venv` (`--system-site-packages`, adds shapely); Rust core built with `.venv/bin/python build_router.py --from-source` — not the downloaded prebuilt. Update: `git pull` + rebuild |
| Freerouting 2.x | autorouting (`ROUTER=freerouting`) | default path `/home/mui/src/ha/.tools/freerouting-2.4.1-linux-x64/bin/freerouting`, override with `FREEROUTING=`; JVM heap capped via `JAVA_TOOL_OPTIONS=-Xmx1536m` |

`kicad-cli` on this machine has no global symbol/footprint library tables, so ERC/DRC always report
"library not in current configuration" warnings — harmless; they disappear in the KiCad GUI.

## Pipeline

```
pcb-*.xcf ──► pcb_overlay.py ──► pcb_nets.py ──► sch_apply.py ──► KiCad sheets
  (photos,      (register,         (copper nets,     (fix sheets      │
   strokes)      holes)             probes, compare)  to the board)   │
                                        ▲                             ├─► sim/gen_spice.py, sim/run_sim.py
            probe.csv, pinmap.csv ──────┘                             ├─► assign_parts.py (one-shot, done)
            probe_plan.py → overlay/probe.html (bench walkthrough)    └─► make_pcb.py ─► fab.py ─► production/
```

### Photo registration and copper extraction

| Script | What it does | Output |
|---|---|---|
| `xcf.py` | Minimal GIMP XCF reader (v0–v019, 8-bit, RLE/zlib, offsets, opacity, masks) | library |
| `pcb_overlay.py` | Registers the component photo, bottom photo and label layers onto the top-copper photo by drill-hole ICP (affine / homography); fuses hole detections from 4 photos + stroke end points; red strokes = top copper, blue = bottom copper | `overlay/overlay_*.png`, `holes.csv`, `registration.json` |
| `pcb_nets.py` | Stroke connectivity (crossing detection, gap bridging, pad capture radius), hole → pin map (`pinmap.csv`), continuity probes (`probe.csv`) override the drawing, orientation solver for R/C, compares with the schematic netlist | `overlay/compare.txt`, `pcb_nets.txt`, `pcb_netlist.json`, `netmap.png`, `holemap.png`, `review.html`, `probe.html` |
| `review_html.py` | Interactive review page (pan/zoom, layers, click a hole → its PCB net and schematic nets, issue list) | `overlay/review.html` |
| `pin_ohms.py` | Expected DC resistance between the J1 edge pins from the schematic's resistor network (caps/transistors/op-amps open), for checking an assembled module with a DMM and no power. Flags pairs where a junction can shunt the reading |
| `probe_volts.py` | Powered DC probe page (`overlay/probe_volts.html`): the core-rail measurement points drawn at every pad carrying each net, with a solder-side (mirrored) view and J1 landmarks |
| `probe_plan.py` | Continuity probe steps for the bare board from conflicts/gaps + `probe_extra.txt`; skips pairs already implied by measurements | `overlay/probe.html`, `probe_plan.txt` |

Data files:

- `pinmap.csv` — `ref,pin,hole,x,y,note`: every original part pin at its hole (x,y in the top-copper
  photo frame). Notes `auto-flip` (R/C) and older `guessed` let the orientation solver swap pin 1/last.
  All TO-92s are fixed from the photo (`photo+leg geometry`).
- `probe.csv` — `a,b,beep,note`: hole pairs measured on the bare board. `beep` = `1` / `0` /
  `visual` (trace visible by eye but the copper is broken — counts as connected).
- `probe_extra.txt` — ad-hoc probe steps (`anchor: t t t | title`, leading `!` = re-check even if implied).
- `trace_fixes.csv` — erase strokes in a disk (used for a hand-drawn "X" = not connected).
- `ref_alias.csv` — SMD symbol ref.pin → original board ref.pin (dual transistors, BC817/807 pin
  numbering), so board comparisons keep working after the part swap.

### Schematic

| Script | What it does |
|---|---|
| `kicad_net.py` | KiCad s-expression netlist reader; shortens sheet-prefixed net names (`/A-section "…"/CV` → `A/CV`); applies `ref_alias.csv` |
| `sch_model.py` | Schematic model: s-expression parse with text spans, pin tip positions (rotation, then mirror — KiCad order), wire/label/power connectivity. `check()` compares with kicad-cli; `PWR_FLAG` is not a net name |
| `sch_apply.py` | Brings the sheets in line with `overlay/pcb_netlist.json`: local → global labels, mirrors 3-pin symbols whose pins 1/3 are swapped, cuts wrong wire branches, joins nets with global labels (one unique name per net), removes power symbols its cuts orphaned; verifies with kicad-cli. Refuses to edit if its model disagrees with kicad-cli |
| `sch_redraw.py` | Redraws the four sub-sheets by function from layout tables (grid coordinates, pin-to-pin wires, global labels, power symbols); keeps every symbol block (UUID, fields, footprint, LCSC), then re-applies `RETUNE`, `REPACKAGE` and `RESOURCE` (core and replica part fields) and draws `noconnect` markers; symbols from the project library `studer-vca.kicad_sym` are looked up there. Refuses diagonal wires and pins lying inside wires. Verify afterwards: kicad-cli netlist pin groups vs the previous one, ERC, PCB schematic parity |
| `assign_parts.py` | **One-shot** (already applied; it converts BC337/BC327 symbols, so don't re-run on the current sheets): footprints, LCSC/MPN fields, dual matched pairs, BC817/807, `ref_alias.csv`, project edge-connector footprint |
| `bcm56_convert.py` | **One-shot** (applied 2026-09-24; refuses to run twice): writes `studer-vca.kicad_sym` (BCM56DS/BCM53DS, SOT-457 pinout) and `sym-lib-table`, moves Q1–Q7 onto them (Q3 becomes Q1 unit B, Q2 unit B added unused) and renumbers `ref_alias.csv` to match |
| `jlc_bom.py` | `production/bom_jlc.csv` (JLC format) and `bom_manual.csv` (parts without LCSC number) |

### Simulation (`sim/`)

| Script | What it does |
|---|---|
| `gen_spice.py` | Netlist → ngspice deck in two builds: `orig` (BC337-40/BC327-40, RC4559, TL072, R9 21.5 M) and `smd` (core and bias replica on BCM56DS/BCM53DS via Nexperia's subcircuit models - X instances, fetched with the rest; an unused dual half is skipped - Q12/Q13 BC817-40, RC4559 model for NJM4580, TL072, R9 22 M); adds the README bench rig (±15 V, 3 k input network, CV source + 10 k pulldown, 10 k on pin 2, I-to-V 3 k‖150 p, bias servo). Fetches vendor models into `overlay/sim/models` (not committed) |
| `run_sim.py` | DC fingerprint, servo DC and a CV sweep vs the bench data → `overlay/sim/report.txt` |

Model caveats (see the Gotchas below): the TI RC4559/TL072 macro-models return op-amp output current to
ground and the TL072 model draws 14 mA quiescent (real 1.4 mA) — correct for this before comparing
supply currents. All devices run at one temperature with identical models (perfect matching and
thermal coupling).

### PCB and fabrication

| Script | What it does |
|---|---|
| `make_pcb.py` | Builds `studer-vca.kicad_pcb`: 60.25 × 24.30 mm outline, J1 edge row at the original position, parts seeded at their original positions (photo → board mm via the J1 holes), 2 × 2 core cluster, overlap legalisation, then **placement relaxation** (simulated annealing for wirelength, `RELAX=0` to keep the original spots); routing per attempt = core/IN−/OUT/BIAS IN first, then the rest (+ continuation pass), GND pours both layers with island stitching, last-mile fixer; retries until DRC-clean. `--no-route` for placement only |
| `fab.py` | Gerbers + Excellon (origin = board bottom-left), zip, JLC CPL (SMD only), BOM, `kit.csv` (hand-assembly shopping list, `BOARDS=n`), `render.png` |
| `assembly_map.py` | `production/assembly.html`: one board drawing per BOM line, that line's parts highlighted, pin 1 marked - what the module is hand-assembled from, since its references are on F.Fab. Run by `fab.py` |

Typical runs:

```sh
python3 tools/make_pcb.py            # 10–40 min (Freerouting attempts), needs pcbnew
python3 tools/fab.py
<venv>/bin/python tools/pcb_nets.py  # after probes / pinmap edits
<venv>/bin/python tools/sch_apply.py # after pcb_nets.py, when the board netlist changed
python3 tools/sim/run_sim.py
```

Current working state, and what to do next: [`../state.md`](../state.md).

## Gotchas

Things that cost time once and should not cost it twice.

**KiCad / schematic**

- KiCad applies **mirror after rotation** — `mirror y` at rot 90 swaps a BJT's C/E in place.
- `PWR_FLAG` lives in the `power` library but must never be treated as a net name.
- `sch_redraw.py`'s `BUILD` table holds symbols the sheets do not carry: U4 (the TL431 shunt
  reference) and R51 (its upper divider leg). They are rebuilt from that table on every run, with
  fixed UUIDs, and the library symbol is pulled straight out of KiCad's `Reference_Voltage`.
- `sch_redraw.py` also owns the **package**: `REPACKAGE` retargets 0805 → 0603, `PARTS_0603` gives
  each value its LCSC part, and `KEEP_0805` pins R9/C1/C2 at 0805 (no proper 22 M in 0603). It is
  re-applied on every run, so `repackage()` must stay **idempotent** — an early version bailed out
  once the footprint was already 0603 and so never applied the part numbers, because the size
  change and the re-sourcing happened on different runs, leaving every repackaged part unsourced.
- **Check git history before sourcing anything.** The first iteration of this board was 0603
  throughout, so `git show beb19ff^:tools/assign_parts.py` (the commit before "PCB: all 0805")
  still carries 24 checked thin-film 0603 values and C3's 220 p. Recovering them took the manual
  BOM from 55 parts to four. It also records which parts were *deliberately* 0805 even then —
  R9 22 M, C1/C2 10 n C0G — which is a sourcing conclusion worth not re-deriving.
- `sch_redraw.py` rewrites all four sub-sheets from its layout tables, so hand edits to the sheets
  are lost on the next run. After changing a symbol by hand, either stop using it or port the change
  into its tables. It refuses a pin tip lying inside a wire unless the pin is listed in `tee_pins`.
- `assign_parts.py` is one-shot. Later part changes (0805, TL072, R46, R21/R22, core types) were
  edited into the sheets directly and mirrored into its tables for the record.

**ngspice**

- **Run ngspice from `overlay/sim/`** — that is where `.spiceinit` sets `ngbehavior=psa`. Without
  it the Philips BJT models fail to parse with "Undefined parameter [philips]", which names neither
  the file nor the cause.
- Needs `set ngbehavior=psa` for TI's OPA164x model. Node names containing `+`/`-` break
  expressions, so `gen_spice.py` sanitises them to `n_…p` / `n_…m`.
- The old TI macro-models (RC4559, TL072) return op-amp output current to ground, not to the rails —
  correct for that before comparing supply currents.
- **A failed DC operating point is silent.** When `op` cannot converge, ngspice falls back to a
  transient op and prints only a note; the numbers that follow look plausible but are an unsettled
  snapshot. This module needs seconds to settle (R9·C2 = 0.22 s, servo 10 µF/1 µF), so the fallback
  is nowhere near steady state. Check for `Transient op` in the output before trusting any `op` or
  `ac` result — this is what made the OPA1642 look broken for weeks.

**pcbnew / routing**

- pcbnew 10 on Python 3.14: iterating `board.Tracks()` / `GetTracks()` raises
  (`SwigPyIterator.next`) — index with `.size()` instead. Python objects are proxies, so compare
  footprints by reference, not with `is`. Courtyard caches need `BuildCourtyardCaches()` after a
  footprint moves.
- `GetCourtyard(F_CrtYd)` is empty for a flipped footprint — use `B_CrtYd`, and only compare
  courtyards between footprints on the same side, or back-side parts collide with front-side ones.
- Freerouting treats any net that has a zone as a plane, so add pours **after** routing. Its result
  varies run to run: retry from placement and score each attempt, preferring **0 DRC errors** over
  a lower unconnected count, since unconnected links can still be closed by hand but errors cannot.
  It has no time limit of its own — bound it with `FR_TIMEOUT` and let a timeout fail one attempt
  rather than the whole run. Default JVM heap is 1/4 of RAM; unconstrained multi-threaded runs were
  OOM-killed on a 22 GB machine, hence `-Xmx1536m` and at most 2 threads.
- Locking the stage-1 core routing before stage 2 was tried and is much worse (88–126 DRC errors):
  freerouting cannot move locked tracks and routes into them.
- **The original through-hole positions route fine - with the right router.** They were abandoned
  because freerouting left 3-26 links short on them; KiCadRoutingTools routes them clean in ~25 s,
  so `RELAX=0` is the default again and the board keeps the hand-laid Studer layout. Everything
  below about relaxing placement applies to `RELAX=1`, which is now opt-in. The lesson is that a
  layout was thrown away to work around a tool, and the tool was the thing to change.
- **The measured positions carry photo jitter.** Parts the original drew on one line land up to
  0.27 mm apart, which is enough to make a column look accidental. `snap_axes()` pulls each
  near-aligned group onto its average, iterating because snapping x re-forms the y groups; single
  link clustering could in principle drag a part a long way, so check the largest displacement
  (0.27 mm here, all within the 0.3 mm tolerance).
- **`place_decoupling()` must avoid J1 itself.** With `RELAX=0` there is no annealing pass to fix a
  collision afterwards, and C7/C9 parked on the connector's courtyard.
- **Placement is the lever, not track width.** Parts at their original through-hole positions left
  freerouting 3–26 links short every run: those positions were chosen when component leads did the
  routing, and they are a poor SMD placement. `relax_placement()` anneals position and orientation,
  keeping rigid the two arrangements that exist for electrical reasons — the common-centroid core
  block, and each decoupling cap under its op-amp's supply pin.
- **But wirelength alone is the wrong objective — spacing is what routes.** Same annealer, same
  seed, only `GAP` (the margin held between courtyards) changed:

  | placement | weighted wirelength | unconnected |
  |---|---|---|
  | original through-hole spots | 960 mm | 3 |
  | relaxed, `GAP` 0.15 | **600 mm** | 9 |
  | relaxed, `GAP` 0.5 | 685 mm | **0** |

  The tightest placement is the worst to route. Every failure in the 0.15 run was a *via drop* — an
  F.Cu and a B.Cu track on the same net that could not be joined because a 0.6 mm via had nowhere
  to land — and 8 of the 9 were core nets. Packing for wirelength closes exactly the channels the
  router needs. `GAP` defaults to 0.5; `CLUSTER_PITCH` is the same knob inside the core block.
- **Decoupling goes on the front.** It used to sit on the back directly under each supply pin —
  the shortest loop — but that made six 100 nF caps the only back-side parts, which buys a second
  assembly setup and reflow pass at the fab. On the front, 1.8–2.3 mm from the pin, it decouples
  just as well at op-amp bandwidths. Moving them cost enough front-side area that the board stopped
  autorouting, which is what forced the 0805 → 0603 change.
- **Clearance is not overlap.** `relax_placement()`'s `overlap()` inflates each box by `GAP` before
  intersecting, which is what pushes parts apart into routing channels — but it is *not* a legality
  test. Using it as one made `main()` run `legalize()` on placements that were already legal and
  merely tight, scattering them and costing links. Legality is `overlap(..., gap=0)`; the log now
  prints overlap, within-`GAP`, on-silkscreen and over-edge as four separate numbers, because one
  combined figure hid exactly this.
- **Overlap must be forbidden, not merely expensive.** The annealer's `PEN` multiplies the clash
  term; at 400 a fraction of a mm² cost less than the wirelength it saved, so the search bought it.
- **Silkscreen is a placement constraint.** J1's "1-6" / "17-22" legends are the only silk text on
  the board (every reference is on F.Fab) and they say which way the module seats, so they stay.
  `silk_boxes()` feeds them to the annealer, `place_decoupling()` and `place_free()` as obstacles;
  without that, parts land on them and the mask clips the legend.
- **KiCadRoutingTools must be held to our rules.** Pass `--fab-tier standard --escalation off`.
  Its default quietly shrinks vias to JLC's costlier advanced tier (0.35 mm / 0.2 mm drill here)
  where a 0.6 mm one will not fit, *and rewrites the project's DRC minimums* so the result still
  checks clean. `route_krt()` also restores our `.kicad_pro` afterwards and judges by that.
- **Take net names from pcbnew, never from the file text.** They are stored escaped, and
  `/C-section "log core"/CORE_BIAS` carries quotes. A regex over the file silently dropped that net
  from `--nets`; the router was never asked for it and still reported every net routed.
- **Route GND as well, then pour.** Leaving GND to the pour alone left the corner edge pin J1.12 with
  one thermal spoke per layer (DRC wants two) and the two pours joined only where stitching landed.
  Both routers route it as a 0.3 mm power net first; the pour goes on top.
- **A deterministic router needs a deterministic file.** Identical placement still produced a
  different file every run: footprints come out of `FootprintLoad` with random UUIDs and KiCad writes
  them in UUID order, and the router works through them in file order - which was enough to turn a
  clean route into one with an unconnected link on the re-run. `stabilise_uuids()` derives every
  UUID from its reference designator; two runs now give byte-identical boards and identical copper.
- **The annealer has a move budget, not a time budget** (`RELAX_MOVES`). With a time budget the
  result depended on machine load: same seed, 835 mm and 907 mm of wirelength, 3 and 13 unconnected.
- **"Dangling" vias can be load-bearing.** DRC flags a via dangling when no *track* reaches it, but
  some of those carry a pour across layers. `remove_dangling()` takes them out one at a time and puts
  each back if connectivity drops; removing three at once cost a GND island.
- **pcbnew SWIG proxies decay** to bare `SwigPyObject`s after several `LoadBoard` calls in one
  process (`'SwigPyObject' object has no attribute 'x'`). Edit the s-expressions instead
  (`_top_blocks()`), and let `kicad-cli pcb drc --refill-zones --save-board` refill and re-save.
- **Parallel freerouting attempts** run as child processes (`make_pcb.py --attempt`), each on its own
  copy of the board *with a copy of the `.kicad_pro` beside it* - the netclasses live there - and in
  their own process group, so stopping one stops its JVM. Never kill routers by name
  (`pkill freerouting`): other projects on this machine run freerouting too.
- **Via room (`--congestion`) is a diagnostic, not a gate.** It flags a grossly starved placement
  (GAP 0.15: 14 % of signal pads with no via site within 1.5 mm) but not a marginal one; a RUDY
  wire-demand estimate was tried first and separated nothing at all.
- **Score DRC against the unrouted board, not against zero.** J1's pads sit 0.2 mm from the board
  edge because it is an edge connector, so every board carries 12 `copper_edge_clearance` errors
  no router can fix. Two things quietly depended on that count being zero: the `n == (0, 0)` early
  exit never fired, so a run ground through all six attempts even after a perfect route, and
  `finish_last_mile()` rejected every candidate it tried (`errs == 0`), making it dead code on this
  board. Both now compare against the floor measured before routing. Since 2026-09-23 the floor is 0: J1's
  pads keep 0.30 mm to the edge and `studer-vca.kicad_dru` scopes that to J1 alone. The floor
  machinery stays, so a future fixed-geometry error is still scored fairly.
- `kicad-cli pcb drc --refill-zones --save-board` is the reliable way to get filled zones into the
  file.

**Measuring the hardware**

- The bare board has damaged copper in places — a pair that does not beep can still be a real trace.
- **An in-circuit resistance reading is bounded neither above nor below.** The rest of the network
  is in parallel with the part (pulling the reading down) and the probes add contact resistance in
  series (pushing it up). On this module contact was marginal enough to produce two impossible
  readings (1.1 MΩ across a 1.2 k part, 46 kΩ across a ~16 kΩ shunt). A reading only means
  something when it repeats. `pin_ohms.py` gives the expected edge-pin resistances, but treat them
  as order-of-magnitude checks, not evidence of a few per cent.
- **Disconnect the PSU and the rig before any ohmmeter work.** Supply capacitors and bleeders sit
  across the rails and corrupt the reading: the same measurement gave 680 Ω, 5.7 kΩ and 52 kΩ as it
  got progressively more isolated.
- **A 10 MΩ meter is a divider on a high-impedance node.** U2A's + input floats on 21 MΩ with the
  external servo disconnected; probing it read −320 mV where the node truly sat at −1.04 V, which
  looked exactly like a broken follower. Where a node's source impedance is within an order of
  magnitude of the meter's input, read the low-impedance side of the circuit instead — an op-amp
  output tells you its own input voltage far more reliably than probing that input does.
- Powering the module needs its four tie-downs (pads 1/2 to GND through 10 kΩ, pads 3/4 through
  3 kΩ) or U2B saturates to a rail and the CV node commands maximum gain. Nothing else is required
  for the DC fingerprint — the servo and I-to-V rigs are only needed for signal measurements.
