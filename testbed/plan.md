# VCA testbed motherboard — plan

A bench fixture that receives one 1.911.290.81 VCA submodule on its edge pins and carries every
piece of external circuitry the module needs to run and be measured. It replaces the perfboard rig
used in bench sessions 1–7.

Companion documents: [`../README.md`](../README.md) is the module — pin map, bench data, the
external-circuit tables this plan is built from. [`../etofab.md`](../etofab.md) is the
design-to-fab procedure. [`../state.md`](../state.md) is where the whole project stands.

Decisions taken up front, so they are not re-opened by accident: **one socket**, **full summing amp
with the distortion-null trim fitted**, **screw terminals**, **through-hole, hand-built, two
layers**. The reasoning for each is below.

## What it is

Roughly 100 × 80 mm, two layers, ground pour, through-hole throughout. The module stands vertical
on the board, 24.3 mm proud.

Through-hole rather than the module's own 0603/JLC flow: a fixture gets probed, cut and rewired,
and its film caps, multiturn pots and sockets are through-hole parts anyway. Bare boards only, no
stencil.

Fixture designators take a `T` prefix — `TR1`, `TC1`, `TU1` — so nothing collides with the parent
schematic's `R2xx`/`C2xx` designators, which the README tables use throughout. Where a part is a
direct copy of a parent component this document names the parent designator so the two can be
matched by eye.

## The socket

Two 6-way turned-pin female strips, 2.54 mm, at x = 0…12.70 mm and x = 40.64…53.34 mm — the
fitted-pad positions from `../studer-vca.pretty/Studer_Edge_12of22_P2.54mm.kicad_mod`, a 53.34 mm
span with positions 7–16 absent. The module's J1 is plain 2.54 mm header pins pointing down, so the
fixture takes the sockets.

Two M3 holes flank the socket for a support bracket. A 60 mm board held only by twelve pins will
get knocked off the bench.

## Signal chain

```
IN(term) ─3k─ pin4 ─┐                      pin17 ─┬─ NE5532 I-to-V ─┬─ OUT(term)
       pin3 ─3k─ GND│  [DUT]                      │  R216 3k3 ∥150p │
                    │  pin5 ─ servo ─ pin6        └─────────────────┘
                                                                    │
     pin1 ◄─1k─ INV ◄─ SUM ◄─10k─ CV buf ◄ 10-turn pot across 18/19 │
       │                 ▲                                          │
      10k               10k ── R135 ◄─ 1µ film ◄────────────────────┘
      GND                    (null tap, R133/R132/R131/R134)
```

### Bias servo (pins 5 → 6)

Mandatory — without it the log core's bias is undefined. Parent values, from README *Bias servo
loop*: TL072 section A, `C203` 10 µ film, `R211`/`R213` 10 k, `R212` 33 k (gain 1 + 33k/10k =
4.3×), `D201` 1N4148 cathode at the op-amp, `R214` 4k7, `C204` 1 µ film, `R215` 680 k. Attack
4.7 ms, recovery 680 ms.

Film for both caps, not electrolytic: non-polarised, so a class of build mistake disappears, and
leakage-free, so the 680 ms constant is the one the resistor sets.

### I-to-V converter (pin 17)

Pin 17 is a current output and cannot be measured directly. NE5532 section A as an inverting amp,
pin 17 into the virtual-ground summing junction, `R216` 3.3 k with `C205` 150 p across it.

A second pad in parallel with `R216` takes a 33 k, giving 3.0 k — the bench rig's value. Fitting it
reproduces sessions 3–6 exactly, including their 0.83 dB offset from the parent.

### CV chain

Three stages, because the summing amp inverts:

1. **Source.** A 10-turn 10 k pot across pins 18/19 with 4k7 at each end, giving a ±5.05 V span.
   The pot alone across the ±9.92 V references would span ±9.92 V — far past the ±4 V useful range
   and a waste of the resolution. Wiper into a TL072 section B buffer, then 1 k series with a
   jumper-selected capacitor to ground: 1 µ (160 Hz), 100 n (1.6 kHz), or open. This RC is the
   answer to bench session 4's finding that the CV supply's 2.94 mVrms of residual AC modulates
   gain at −50 dBc.
2. **Summer.** A second TL072, section A, inverting, 10 k in and 10 k feedback. Three inputs: the
   CV buffer, the external CV terminal, and the null tap through `R135`.
3. **Inverter.** Same package, section B, unity gain, into 1 k to pin 1. It exists so that
   *positive CV means more gain* stays true — the polarity every bench table and the 9.6 dB/V slope
   are written in.

`JP_CV` selects **SUM** or **DIRECT**. Direct bypasses stages 2 and 3 and takes the external CV
terminal straight through 1 k to pin 1, which is the sessions 1–6 topology exactly. Old data stays
comparable whenever it needs to be.

**The 10 k pulldown at pin 1 is hardwired, with no jumper to remove it.** Pin 1 left floating drove
the output to 12.9 V and clipped the I-to-V converter against its rails. With the 1 k series it
also forms a 10/11 divider, so the *test point at pin 1* is the canonical CV value, never the pot
setting — the same convention bench session 4 onward uses with a DMM.

### CV ADJ (pin 2)

100 k multiturn across pins 18/19, wiper through 330 k to pin 2. The module's own ±9.92 V
references drive it; no external precision regulator is needed, and the ~92 µA load does not pull
them out of regulation. Set to mechanical centre for first power-up.

### Distortion null trim

I-to-V output → 1 µ film → `R135` 10 k → summing node. `R133` 10 k from the `R132` wiper to the
same node. `R132` is a 10 k multiturn, end A through `R131` 22 k to pin 19, end B through `R134`
680 R to ground.

Fitted rather than left as unstuffed footprints, because the bench THD figures (0.025–0.033 % at
unity) are untrimmed and the parent's trim is worth roughly an order of magnitude. `R132` needs
per-unit calibration — log-core matching varies between modules and over time — so it stays a
service-accessible multiturn, never a fixed divider. Calibrate with a clean 1 kHz tone at about
0 dBu out, CV set for ~10 dB of gain reduction, adjusting for minimum second harmonic.

> **Verify before layout.** These values are a transcription of the parent schematic
> (`../studer_component_1.915.700_info.pdf`, page 3). The mechanism does not read cleanly from the
> table: `R135` sets a *fixed* audio feedforward while the `R132` wiper injects a *DC* offset, so
> the trim appears to be a symmetry adjustment rather than a scaling of the injected copy. Re-read
> page 3 against the tap node before committing it to copper. It is cheap to check and expensive to
> lay out wrong.

### Signal input

Input terminal through 3 k to pin 4 (−IN). `JP_P3` sets pin 3 (+IN): tied to ground directly, tied
through 3 k to ground, or brought out to its own terminal for differential drive. Default is 3 k to
ground, matching the Dual Limiter's single-ended configuration and the parent's source impedance.

## Power and instrumentation

Three-way 5.08 mm screw terminal for −15 V / GND / +15 V. Series Schottky and a 100 mA PTC per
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
| `JP_CV` | SUM / DIRECT | SUM |
| `JP_CVF` | 1 µ / 100 n / open | 1 µ |
| `JP_P3` | GND direct / 3 k to GND / terminal (+IN) | 3 k to GND |
| `JP_RF` | 3k3 / 3k0 (bench parity) | 3k3 |

## Connectors

Five screw terminals: PWR (3-way), IN, +IN, OUT, CV EXT.

## Build order

1. **Confirm the null-network topology** against the parent PDF, page 3. See the warning above.
2. **Schematic** in the KiCad GUI, hand-drawn. Scripting a one-off fixture costs more than it
   saves; `../etofab.md` §1 still holds — the schematic is the only source of truth, and everything
   downstream comes from it.
3. **Place and route** by hand. Two layers, ground pour, through-hole.
4. **Fab outputs.** `../tools/fab.py` hardcodes `studer-vca.kicad_pcb` at line 19; give it a
   project argument and point it at `testbed/production/`.
5. **Order** bare boards only — no stencil, green mask, 1.6 mm. Bundle with the module order if
   that one has not gone out yet.

## Parts

All jellybean; nothing extended-part, nothing with a per-part fee.

Three dual op-amps (2 × TL072, 1 × NE5532), about 25 resistors, about 12 capacitors — including
10 µ and 1 µ film — three pots (100 k multiturn, 10 k 10-turn, 10 k multiturn), two 6-way
turned-pin sockets, five screw terminals, about 15 test loops, two Schottkys, two PTCs, two LEDs,
one 1N4148.
