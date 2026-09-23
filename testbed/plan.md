# VCA testbed motherboard — plan

A bench fixture that receives one 1.911.290.81 VCA submodule on its edge pins and carries every
piece of external circuitry the module needs to run and be measured. It replaces the perfboard rig
used in bench sessions 1–7.

Companion documents: [`../README.md`](../README.md) is the module — pin map, bench data, the
external-circuit tables this plan is built from. [`../etofab.md`](../etofab.md) is the
design-to-fab procedure. [`../state.md`](../state.md) is where the whole project stands.

Decisions taken up front, so they are not re-opened by accident: **one socket**, **the
distortion-null trim fitted**, **screw terminals**, **through-hole, hand-built, two layers**. The
reasoning for each is below.

> **Revised 2026-09-22, after reading the parent schematic.** The first draft of this plan put an
> inverting summing amp and a unity inverter ahead of pin 1, on the strength of a README note that
> said a 500-series design "typically" uses one. The parent has no such thing: pin 1 sits on a
> **passive high-impedance CV bus** and the null network injects into it through two 10 k
> resistors. The amp is gone, the CV drive impedance is what now matters, and the README table has
> been corrected.

## What it is

120 × 100 mm, two layers, ground pour both sides, through-hole throughout. The module stands
vertical on the board, 24.3 mm proud. The first guess at the size was 100 × 80; packing the 57
non-pinned parts with room for silkscreen did not fit in it, and a fixture is not worth crowding.

Through-hole rather than the module's own 0603/JLC flow: a fixture gets probed, cut and rewired,
and its film caps, multiturn pots and sockets are through-hole parts anyway. Bare boards only, no
stencil.

Fixture designators take a `T` prefix — `TR1`, `TC1`, `TU1` — so nothing collides with the parent
schematic's `R2xx`/`C2xx` designators, which the README tables use throughout. Where a part is a
direct copy of a parent component this document names the parent designator so the two can be
matched by eye.

## The socket

Two 6-way female strips, 2.54 mm (`Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical`,
turned-pin part preferred), at x = 0…12.70 mm and x = 40.64…53.34 mm — the
fitted-pad positions from `../studer-vca.pretty/Studer_Edge_12of22_P2.54mm.kicad_mod`, a 53.34 mm
span with positions 7–16 absent. The module's J1 is plain 2.54 mm header pins pointing down, so the
fixture takes the sockets.

Two M3 holes flank the socket for a support bracket. A 60 mm board held only by twelve pins will
get knocked off the bench.

**The module fits either way round, and one of them is destructive.** The 1–6 / 17–22 pattern is
symmetric, so a module turned through 180° still seats — with CV ADJ (straight onto U1B's inverting
input) on +15 V and IN+ (straight onto U2B's non-inverting input) on −15 V, while the module's own
supply pins sit on signal nets and leave it unpowered. The silkscreen therefore draws the module's
outline, numbers pins 1, 6, 17 and 22 at the socket ends, and repeats the module's own `1-6` /
`17-22` legend between the strips: match the legend on the module to the legend on the board. There
is no mechanical key — a keying scheme depends on the pin hardware the module ends up with.

The schematic is generated: [`tools/sch_gen.py`](tools/sch_gen.py) holds the net tables and writes
`studer-vca-testbed.kicad_sch` from them. This document is the reasoning; that file is the design.
Fixture references there (`TR17`, `TC12`, …) carry the parent's designator in a comment where a
part reproduces one, which is how the two sets of names below stay matchable.

## Signal chain

```
IN(term) ─3k─ pin4 ─┐                      pin17 ─┬─ NE5532 I-to-V ─┬─ OUT(term)
       pin3 ─3k─ GND│  [DUT]                      │  R216 3k3 ∥150p │
                    │  pin5 ─ servo ─ pin6        └─────────────────┘
                                                                    │
     10k pot across 18/19 ─ CV buf ─10k─┬─ pin 1        C208 100µ ──┘
                                         │  (internal 10k)      │
                                    10k ─┴─ 150n               R227 10k
                                    GND    GND                  │
                          R232 wiper ─ R228 10k ────────────────┘
                     (pin19 ─ R231 22k ─ R232 10k ─ R233 680 ─ GND)
```

### Bias servo (pins 5 → 6)

Mandatory — without it the log core's bias is undefined. Parent values, from README *Bias servo
loop*: TL072 section A, `C203` 10 µ film (WIMA MKS4C051004J, 18 × 9 mm on a 15 mm pitch — 10 µ film does not come smaller), `R211`/`R213` 10 k, `R212` 33 k (gain 1 + 33k/10k =
4.3×), `D201` 1N4148 cathode at the op-amp, `R214` 4k7, `C204` 1 µ film, `R215` 680 k. Attack
4.7 ms, recovery 680 ms.

Film for both caps, not electrolytic: non-polarised, so a class of build mistake disappears, and
leakage-free, so the 680 ms constant is the one the resistor sets.

### I-to-V converter (pin 17)

Pin 17 is a current output and cannot be measured directly. NE5532 section A as an inverting amp,
pin 17 into the virtual-ground summing junction, `R216` 3.3 k with `C205` 150 p **C0G** across it —
a class-2 disc in the feedback path would add its own distortion to a fixture measuring ~0.03 %.

A second pad in parallel with `R216` takes a 33 k, giving 3.0 k — the bench rig's value. Fitting it
reproduces sessions 3–6 exactly, including their 0.83 dB offset from the parent.

### CV chain

One stage, non-inverting, so *positive CV means more gain* stays true — the polarity every bench
table and the 9.6 dB/V slope are written in.

A 10 k multiturn pot straight across pins 18/19, wiper into a TL072 section B buffer, buffer
output through **10 k** into pin 1. No end resistors on the pot: the ±9.92 V references span the
pot, the 10 k series and the 10 k pulldown halve it, and pin 1 lands at ±3.9 V (simulated; the
module's own internal 10 k takes the rest) — about 0.3 V per
turn on a 25-turn Bourns 3296W, which is the whole useful CV range at a resolution a panel 10-turn
would not beat. All three pots are the same 3296W part, so the fixture has one pot to stock.

**The series resistor is 10 k and not 1 k on purpose.** It sets the CV node impedance to
10 k ∥ 10 k = 5 k, which is the same order as the parent's passive bus (dominated by its R226 5k1
branch and the module's own internal 10 k). The null network injects through 10 k + 10 k, so its
authority depends entirely on that node being high-impedance — drive pin 1 from a stiff 1 k source
and the trim does nothing.

`JP_CVR` selects **10 k** (parent-like; the null trim works) or **1 k** (bench parity with sessions
1–6, where the trim has almost no authority). Two modes, both legitimate, and it is worth knowing
which one is in the socket.

`JP_CV` selects the buffer or the external CV terminal as the source. External-direct through
`JP_CVR` at 1 k is the sessions 1–6 topology exactly, so old data stays comparable whenever it
needs to be.

At pin 1, a jumper-selected capacitor to ground: **150 n** (the parent's C209), 1 µ, or open. The
parent's own value is not a gentle filter — at 1 kHz 150 n is about 1 k against a 5 k node, so it
shunts most of the injected audio copy as well. That is the parent's design and the default; the
open position exists for measuring what it costs. Either way this is the answer to bench session
4's finding that the CV supply's 2.94 mVrms of residual AC modulates gain at −50 dBc.

**The 10 k pulldown at pin 1 is hardwired, with no jumper to remove it.** Pin 1 left floating drove
the output to 12.9 V and clipped the I-to-V converter against its rails. It also forms the divider
described above, so the *test point at pin 1* is the canonical CV value, never the pot setting —
the same convention bench session 4 onward uses with a DMM.

### CV ADJ (pin 2)

100 k multiturn across pins 18/19, wiper through 330 k to pin 2. The module's own ±9.92 V
references drive it; no external precision regulator is needed, and the ~92 µA load does not pull
them out of regulation. Set to mechanical centre for first power-up.

### Distortion null trim

Read off the parent directly (`../studer_component_1.915.700_info.pdf`, page 3, VCA 2 section) and
built exactly as drawn, in the parent's own designators:

- I-to-V output → `C208` **100 µ** → `R227` 10 k → CV node.
- `R232` wiper → `R228` **100 k** → the same node. The parent uses 10 k; simulation
  (`tools/sim_testbed.py`) showed that value puts a third 10 k on the CV node from the wiper's low
  impedance, which drops the CV divider to 0.373, leaves the pot's centre at −0.43 V instead of 0,
  and gives the trim 653 mV of span at pin 1 — 6.3 dB of gain, so trimming distortion moves the
  level it is measured at. At 100 k the divider is 0.477, the centre is −0.077 V and the span is
  132 mV, about 1.3 dB. The audio feedforward through `R227`/`C208` is untouched.
- `R232` 10 k multiturn, with `R231` 22 k from pin 19 to end A and `R233` 680 R from end B to
  ground — so the wiper delivers a small negative DC.

`C208` is specified 100 µ 16 V electrolytic in the parent and sits with ~0 V DC on both terminals;
use a **bipolar** 100 µ here, since a fixture should not carry a polarised part across a node that
never develops a polarity.

So the trim is a *DC symmetry adjustment* while `R227` sets a *fixed* audio feedforward — not, as
the earlier README table implied, a scaling of the injected copy. That also explains why it needs
per-unit calibration: log-core matching varies between modules and over time. `R232` stays a
service-accessible multiturn, never a fixed divider. Calibrate with a clean 1 kHz tone at about
0 dBu out, CV set for ~10 dB of gain reduction, adjusting for minimum second harmonic.

Fitted rather than left as unstuffed footprints, because the bench THD figures (0.025–0.033 % at
unity) are untrimmed and the parent's trim is worth roughly an order of magnitude.

### Signal input

Input terminal through 3 k to pin 4 (−IN). `JP_P3` sets pin 3 (+IN): tied to ground directly, tied
through 3 k to ground, or brought out to its own terminal for differential drive. Default is 3 k to
ground, matching the Dual Limiter's single-ended configuration and the parent's source impedance.

## Power and instrumentation

Three-way 5.08 mm screw terminal for −15 V / GND / +15 V. Series Schottky and a 100 mA PTC (Bourns MF-R010) per
rail, a rail LED each, 47 µ bulk plus 100 n at each of the three ICs.

**A 1 R 1 % sense resistor sits in each rail with a test-point pair across it.** 40 mA reads as
40 mV on a DMM, so the "well under 50 mA per rail" check happens at every power-up for the price of
two resistors.

Test loops, 1 mm: pins 1, 2, 3, 4, 5, 6, 17, 18, 19; servo output; I-to-V output; both rails; two
grounds. The pin 6 and pin 17 loops matter beyond convenience — the one open question in
[`../state.md`](../state.md) is settled by measuring AC at U2 pin 6 against pin 7 with 1 kHz
applied, and on this board that is a clip-on rather than a rework.

## Jumpers

| Jumper | Positions | Default |
|---|---|---|
| `JP_CV` | Onboard buffer / external terminal | Buffer |
| `JP_CVR` | 10 k (parent-like, null active) / 1 k (bench parity) | 10 k |
| `JP_CVF` | 150 n (parent C209) / 1 µ / open | 150 n |
| `JP_P3` | GND direct / 3 k to GND / terminal (+IN) | 3 k to GND |
| `JP_RF` | 3k3 / 3k0 (bench parity) | 3k3 |

## Connectors

Five screw terminals: PWR (3-way), IN, +IN, OUT, CV EXT.

## Build order

1. ~~Confirm the null-network topology against the parent PDF, page 3.~~ **Done 2026-09-22** — it
   is a passive bus, `C208` is 100 µ, and there is no summing amp. Plan and README both corrected.
2. ~~Schematic in the KiCad GUI, hand-drawn.~~ **Done 2026-09-22** — `tools/sch_gen.py` generates
   `studer-vca-testbed.kicad_sch` from net tables: 78 parts, 82 symbols, 43 nets, byte-reproducible,
   ERC clean apart from the usual kicad-cli library-table warnings. The tables *are* the schematic —
   every pin names its net, the generator draws a stub and a label, and there are no drawn wires to
   drift out of step. It verifies itself by exporting a netlist with kicad-cli and comparing KiCad's
   own pin grouping against the tables; a mismatch is fatal and leaves the previous sheet in place.
   `../etofab.md` §1 still holds — edit the tables, never the sheet.
3. ~~Place and route by hand.~~ **Done 2026-09-22** — `tools/make_pcb.py` builds
   `studer-vca-testbed.kicad_pcb`: 120 × 100 mm (100 × 80 did not hold 57 packed parts), two
   layers, GND pours both sides, 75 footprints, 42 nets routed by KiCadRoutingTools,
   **0 unconnected and 0 DRC violations**. `route_until_clean` is the gate: it re-routes from the
   placed board until an attempt scores 0 violations and 0 unconnected, and fails loudly rather
   than writing a board with DRC items. Placement is declarative: the parts whose position
   matters are pinned by name — terminals on the top edge, the socket across the middle, the pots
   and jumpers on one reachable row, the test loops in a row along the bottom — and the rest are
   packed into their block's rectangle. Three placement checks are fatal: courtyard overlap, the
   1 mm edge margin, and the band the standing module covers.
4. ~~Fab outputs.~~ **Done 2026-09-22** — `python3 tools/fab.py --project testbed` writes
   `testbed/production/`: gerbers + drill (835 PTH, 6 NPTH), the zip, `render.png`,
   `bom_manual.csv` and `kit.csv` sized for 2 boards. Outline verified at 120.00 × 100.00 mm with
   the origin at bottom-left. No CPL and no JLC BOM: the board is through-hole and built by hand,
   and an empty assembly BOM beside a full manual one exists only to be uploaded by mistake.
5. **Order** bare boards only — no stencil, green mask, 1.6 mm — from
   `testbed/production/studer-vca-testbed-gerbers.zip`. Bundle with the module order if that one
   has not gone out yet. Everything needed to order is generated; the parts list is
   `testbed/production/kit.csv`, every line of it marked SOURCE ME because a hand build carries no
   LCSC numbers.

## Parts

All jellybean; nothing extended-part, nothing with a per-part fee.

**Two** dual op-amps — TL072 (servo A, CV buffer B) and NE5532 (I-to-V A, B parked). Dropping the
summing amp dropped a whole package. The spare NE5532 section is parked as a grounded follower
rather than used to buffer the output: every extra active stage lands in the THD and noise figures,
and the parent drives its output straight off the I-to-V converter.

About 22 resistors, about 12 capacitors — including 10 µ and 1 µ film for the servo and a bipolar
100 µ for `C208` — three Bourns 3296W multiturn pots (100 k for CV ADJ, 10 k for CV, 10 k for the null), two 6-way turned-pin sockets, five screw terminals, about 15 test loops, two Schottkys,
two PTCs, two LEDs, one 1N4148.
