# SMD rebuild: design decisions

Why the rebuild uses the parts, footprints and layout it does. Back to the [README](../README.md).

## Parts and board

- **SMD parts**: thin-film 0.1 % **0603** throughout, **C3 1 nF C0G 0603** (220 p until
  2026-09-24; *The core becomes BCM56DS*); the core becomes **BCM56DS** (Q4 = Q4+Q8, Q6 = Q6+Q10)
  and **BCM53DS** (Q5 = Q5+Q9, Q7 = Q7+Q11), each dual holding one gain loop's mirror devices on a
  single die (BCM847BS/BCM857BS until 2026-09-24); the bias replica on the same parts, **Q1 a
  BCM56DS holding the original's Q1 and Q3** (Q3 is its unit B) and **Q2 a BCM53DS**, unit B unused
  (*Core bias is a replica*); Q12/Q13 BC817-40; U1/U3 NJM4580E
  (JRC's 4559 successor); U2 TL072; **U4 a TL432-pinout shunt reference in SOT-23** — CJ431 in the
  schematic, TI TL432BIDBZR as ordered — with R51/R47 setting the voltage (was an LM78L62ACZ in
  TO-92 — see [the reference becomes a shunt](reconstruction.md#the-reference-becomes-a-shunt-u4-is-now-a-tl431-2026-09-22)); J1 uses the project footprint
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
  they were set aside is in [`tools/README.md`](../tools/README.md) and `etofab.md`.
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

## Core bias is a replica: Q1–Q3 must match the core's die (2026-09-24)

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

## The core becomes BCM56DS / BCM53DS (2026-09-24)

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

## Sourcing and assembly (2026-09-27)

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
