# Testbed toolchain

Two scripts, run in this order. The schematic is the source of truth; the board is generated from
it, and neither file is ever hand-edited.

| Script | What it does |
|---|---|
| `sch_gen.py` | Net tables → `studer-vca-testbed.kicad_sch`. Verifies itself against kicad-cli's netlist before writing |
| `make_pcb.py` | Schematic → `studer-vca-testbed.kicad_pcb`. Placement, outline, pours; `--route` also routes with KiCadRoutingTools |
| `sim_testbed.py` | The fixture's net tables + the module model → ngspice → `../sim-report.txt` |
| `harmonics.py` | Transient + FFT of the module in the fixture: THD and H2–H7 against gain and level, for the `orig` and `smd` builds, plus hot input (+2 and +10 dBu) under gain reduction → `../harmonics-report.txt`. The simulated reference when comparing modules |
| `loop_gain.py` | U2B's loop gain by Middlebrook double injection at CV −20/0/+10 dB and ±3.46 V held at the input → `../loop-report.txt`; `loop_gain.py 220p 470p` adds C3 variants. Margins are for comparing builds (see its docstring) |
| `ad2thd.py` | Analog Discovery 2 (libdwf): W1 sine into the IN terminal, scope 1+ on IN, 2+ on AUDIO_OUT; coherent FFT → level, gain, H2–H6, THD, THD+N as JSON. `--cv` holds W2 DC into CV EXT (JP_CV on EXT; pin 1 ≈ W2/2). Floor ~0.03 %, clips above ~1.8 Vrms |
| `ad2_sweep.py` | Runs `ad2thd.py` over W2 −5…+5 V: gain law at 100 mVrms, then THD with the input set for ≥ 0.3 Vrms out |
| `ad2_dclog.py` | Slow two-channel DC log (500 S/s, 16 s) with W2 holding CV — servo and offset drift |
| `../../tools/fab.py --project testbed` | Gerbers, drill, render, manual BOM and `kit.csv` into `../production/` |

```
sch_gen.py  ->  netlist self-check  ->  make_pcb.py  ->  placement checks  ->  --route  ->  DRC
```

Both are borrowed in spirit from the module project's `../../tools/`, and `make_pcb.py` calls that
project's `stabilise_uuids` directly rather than keeping a second copy.

## Gotchas worth not repeating

**A footprint's origin is not its centre.** On `R_Axial_DIN0207…_Horizontal` the origin is pad 1,
so placing a part *by its position* hangs the body off to one side — the first packing pass put
four resistors half a body-length into the module's keep-out band and the check caught them. The
packer works in courtyard-box coordinates (`local_box`) and positions each part so its box lands
where the row wants it.

**Header strips run along +y at rotation 0, and +x at 90, not 270.** Rotation 270 put the socket's
pads *backwards* from pad 1, which `socket_geometry` caught by measuring TJ2.1 → TJ2.6. That check
stays: if the two strips are not 40.64 mm apart along +x, the module does not seat.

**Silkscreen reference text is 1 mm by default and that is wider than the packing margin.** Six
`silk_overlap` violations came from reference text touching the next part's outline. Shrinking the
text to **0.8 mm** fixes it; 0.7 mm does not, because KiCad's own `text_height` rule has a 0.8 mm
minimum and 75 new violations appear instead.

**Thermal spokes need help on a THT board.** With KiCad's defaults one GND pad got a single spoke
on F.Cu — a `starved_thermal` error. `SetThermalReliefGap(0.3)` and `SetThermalReliefSpokeWidth(0.6)`
on both pours fix it without giving up thermals, which are worth keeping for hand soldering.

**A region has to be taller than a part plus the margin.** Axial parts stand vertically (the packer
rotates anything wider than 1.8× its height), so a row is ~13 mm tall; a 12 mm region silently has
no room for one resistor. The failure is loud — `no room in (…) for ['TR15']` — but the fix is
always to resize the region, never to shrink the margin.

**The router looked nondeterministic and is not.** Two runs appeared to differ by ~2100 lines of
track, which sent a long way down the wrong road; both runs were writing the same `.kicad_pcb` at
the same time. Once they were serialized, every one of six attempts scored identically in every
configuration tried. `route_until_clean` is still there and still worth having — it is the gate
that refuses to write a board with DRC items — but the retries themselves buy nothing, so when a
run fails, change something rather than running it again.

**GND belongs to the pours, and the pours need stitching.** Two arrangements were measured:

| GND handling | Result |
|---|---|
| `--power-nets GND`, plane only, no stitching | 1 starved thermal — a pad on an isolated F.Cu island |
| Routed as an ordinary net | 123 GND tracks that cut the pour into islands: **5** starved thermals and a link left unrouted |
| Plane only **+ stitching vias** | clean |

Moving the offending part just moves the complaint to another pad; the fix is `stitch` and
`stitch_islands`, which tie the F.Cu islands to the solid B.Cu pour. The grid pitch is **3 mm**:
at 6 mm an island is left isolated again and the board comes back with a violation and an
unconnected item.

**Stitching vias have to clear every other hole.** The first version dropped them on pads and on
each other — 22 `holes_co_located` and 8 `hole_to_hole`. `drilled_holes` collects every drilled
point on the board, pads included, and `near_hole` keeps 1.6 mm away from all of them.

**The router does not treat a mounting hole as an obstacle.** With the two socket-flank support
holes at x = 20 and x = 100 a track ran 0.23 mm from one against the 0.25 mm rule. They now sit on
the board's edge line with the corner holes, out of the routing channel.

**Never run two `--route` passes at once.** Both write the same `.kicad_pcb`, so they race: the
board gets whichever finishes last, the run time goes from ~13 s to minutes under the load, and two
runs compared for reproducibility differ for reasons that have nothing to do with the router.

**KiCad's python prints assertion noise.** `assert "m_choices.GetCount() > 0" failed in
PROPERTY_ENUM()` on every pcbnew import is harmless; filter it with
`grep -v "property.h(607)"` when reading output.

## The gates

Nothing is written until it passes. In order:

1. `sch_gen.py` — KiCad's own pin grouping must equal the tables, net for net.
2. `make_pcb.py` — courtyard overlap, the 1 mm edge margin, and the band the standing module
   covers. Plus the socket geometry check above.
3. `kicad-cli pcb drc` — the board is clean: 0 violations, 0 unconnected. There is no floor to
   subtract here, unlike the module project's 12 edge-clearance errors at J1.
