# Response to the 2026-09-23 second audit

All six findings in [2026-09-23-b.md](2026-09-23-b.md) are fixed. Each fix went into the generator
that owns the file, not into the generated output, and both boards were regenerated from them.

## 1. Testbed: module insertable back to front · **fixed on the silkscreen**

`testbed/tools/make_pcb.py` now draws `socket_legend()` on F.SilkS: the module's outline, pins 1,
6, 17 and 22 numbered at the socket ends, and `<- 1-6  MODULE  17-22 ->` between the strips, which
matches the legend on the module itself. The reasoning is in `testbed/plan.md` under *The socket*.

**There is no mechanical key.** Any keying scheme depends on the pin hardware the module ends up
with (straight or right-angle pins, which way they face), and that is still open.

This work turned up a second fault. `MODULE_PIN1_FROM_EDGE` was still **2.54 mm**, from before the
calipers put pin 1 at 4.00 mm, so the keep-out band under the module fell 1.46 mm short on the left.
It is now 4.00 mm.

## 2. Module: no assembly drawing · **fixed**

New script `tools/assembly_map.py` writes `production/assembly.html`: one board drawing per BOM
line, 39 lines covering 76 placements. Each drawing highlights that line's parts with their
references and marks pin 1. Passives come first and ICs last, and each line has a "placed"
checkbox. `fab.py` runs it for the module. The script fails if any footprint is missing from every
BOM line.

## 3. Module: J1 copper 0.20 mm from the edge · **fixed**

- **Pads:** in `Studer_Edge_12of22_P2.54mm` the pads are now 1.6 × 2.0 mm, with the copper offset
  0.3 mm away from the edge (`(drill 1 (offset 0 -0.3))`). The holes stay on the caliper-measured
  row. Copper now keeps **0.30 mm** to the edge, and the ring on that side is 0.20 mm.
- **Rule:** new file `studer-vca.kicad_dru` holds J1 alone to a 0.30 mm edge clearance. The rest of
  the board keeps 0.50 mm. **The DRC floor is 0**, down from 12.
- **Placement:** unchanged. Every part is at the same position and angle as the accepted layout.
- **Copper:** changed, because the taller pads take room the tracks used before. It is now 913
  segments and 118 vias, against 928 and 121.
- **This re-route was reviewed and accepted** by the owner in the 3D view on 2026-09-23, along with
  the testbed. That acceptance supersedes the one for the previous copper.

## 4. Testbed parts that would not fit · **fixed**

- **TC7:** WIMA MKS4C051004J (10 µ 63 V, 18 × 9 mm, 15 mm pitch) on
  `C_Rect_L18.0mm_W9.0mm_P15.00mm`. This is the smallest 10 µ in WIMA's MKS 4 63 V table. It lies
  flat (`FLAT` in `make_pcb.py`). Standing up, it no longer fit the servo region.
- **TF1/TF2:** MPN Bourns MF-R010, via a new `MPN` table in `sch_gen.py`. The MPN reaches the
  schematic, the footprints, `bom_manual.csv` and `kit.csv`.
- **TC9:** now `150p C0G`.
- **TR5:** nudged 1.5 mm down. The repacking had left its GND pad on an island with one spoke.
- **Parity:** the testbed footprints now carry their library in the FPID, which removes 75
  parity warnings. The testbed's DRC count skips `lib_footprint_issues`, which is library-table
  configuration, as `tools/README.md` explains.

## 5. Module: stale LCSC fields on the PCB · **fixed**

Regenerating the board copied R37, R38 and R51's part numbers across. Schematic parity is now 0.

## 6. Module: no board identification · **fixed**

`STUDER VCA 1.911.290.81 REPRO  REV A  2026-09` is on B.SilkS, set by `BOARD_ID` in `make_pcb.py`.

## Notes

- **Do not add a cap on U4's cathode.** This is now in `state.md` under Assembly.
- **Wash the flux off** after soldering. Also in `state.md` under Assembly.
- **Stale documents:** README *Where the project stands* and *What is left to do* were rewritten,
  and the via count in `etofab.md` §6 was corrected.

## Verification

| gate | module | testbed |
|---|---|---|
| DRC, refilled, all track errors, full libraries | **0** violations of any severity, 0 unconnected | 0 violations, 0 unconnected |
| schematic parity (KiCad) | **0** | 161 net-name-prefix + 6 mounting-hole warnings (pre-existing, cosmetic) |
| independent net-partition parity | 52/52 nets | 43/43 nets |
| J1 copper to edge | 0.30 mm | — |
| vias in SMD pads | 0 | — |
| sizes | tracks 0.2/0.3, vias 0.6/0.3 only | — |
| two runs | identical segments, vias and fills | — |
| CPL / BOM | byte-identical to before (placement unchanged) | MPNs in `bom_manual.csv` / `kit.csv` |
| drill | 118 × 0.3 + 12 × 1.0 = 130 PTH | 837 PTH + 6 NPTH |
