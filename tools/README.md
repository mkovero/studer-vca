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
| Freerouting 2.x | autorouting | default path `/home/mui/src/ha/.tools/freerouting-2.4.1-linux-x64/bin/freerouting`, override with `FREEROUTING=`; JVM heap capped via `JAVA_TOOL_OPTIONS=-Xmx1536m` |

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
| `sch_redraw.py` | Redraws the four sub-sheets by function from layout tables (grid coordinates, pin-to-pin wires, global labels, power symbols); keeps every symbol block (UUID, fields, footprint, LCSC). Refuses diagonal wires and pins lying inside wires. Verify afterwards: kicad-cli netlist pin groups vs the previous one, ERC, PCB schematic parity |
| `assign_parts.py` | **One-shot** (already applied; it converts BC337/BC327 symbols, so don't re-run on the current sheets): footprints, LCSC/MPN fields, dual matched pairs, BC817/807, `ref_alias.csv`, project edge-connector footprint |
| `jlc_bom.py` | `production/bom_jlc.csv` (JLC format) and `bom_manual.csv` (parts without LCSC number) |

### Simulation (`sim/`)

| Script | What it does |
|---|---|
| `gen_spice.py` | Netlist → ngspice deck in two builds: `orig` (BC337-40/BC327-40, RC4559, TL072, R9 21.5 M) and `smd` (BC817-40/BC807-40, BC847B/BC857B for the matched duals, RC4559 model for NJM4580, TL072, R9 22 M); adds the README bench rig (±15 V, 3 k input network, CV source + 10 k pulldown, 10 k on pin 2, I-to-V 3 k‖150 p, bias servo). Fetches vendor models into `overlay/sim/models` (not committed) |
| `run_sim.py` | DC fingerprint, servo DC and a CV sweep vs the bench data → `overlay/sim/report.txt` |

Model caveats (see `state.md`): the TI RC4559/TL072 macro-models return op-amp output current to
ground and the TL072 model draws 14 mA quiescent (real 1.4 mA) — correct for this before comparing
supply currents. All devices run at one temperature with identical models (perfect matching and
thermal coupling).

### PCB and fabrication

| Script | What it does |
|---|---|
| `make_pcb.py` | Builds `studer-vca.kicad_pcb`: 60.96 × 25 mm outline, J1 edge row at the original position, parts at their original positions (photo → board mm via the J1 holes), U4 anchored top-right overhanging the edge, 2 × 2 core cluster, overlap legalisation; routing per attempt = core/IN−/OUT/BIAS IN first, then the rest (+ continuation pass), GND pours both layers with island stitching, last-mile fixer; retries until DRC-clean. `--no-route` for placement only |
| `fab.py` | Gerbers + Excellon (origin = board bottom-left), zip, JLC CPL (SMD only), BOM |

Typical runs:

```sh
python3 tools/make_pcb.py            # 10–40 min (Freerouting attempts), needs pcbnew
python3 tools/fab.py
<venv>/bin/python tools/pcb_nets.py  # after probes / pinmap edits
<venv>/bin/python tools/sch_apply.py # after pcb_nets.py, when the board netlist changed
python3 tools/sim/run_sim.py
```
