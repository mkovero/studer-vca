# Electronics to fab — the procedure

How a design gets from a schematic to boards you can order, as practised on this project. It is
written as a procedure, with the rules that were learned by getting them wrong; the worked numbers
are from the Studer VCA reproduction, and the reasoning transfers.

The three companion documents: [`README.md`](README.md) is the module itself — status and results, with bench data,
design decisions and open questions under [`docs/`](docs/). [`tools/README.md`](tools/README.md) is the toolchain and its gotchas.
[`state.md`](state.md) is where the project stands today. This file is the *method*.

Everything regenerates. No stage is a hand edit that a later stage would overwrite.

```
schematic (sch_redraw.py)  ->  netlist  ->  placement  ->  routing  ->  DRC  ->  production/
      ERC gate                    parity gate            floor gate       checked, then ordered
```

---

## 1. The schematic is the only source of truth

Everything downstream is generated from it, so it is the only file worth hand-editing — and even
there, the *generator's tables* are the real source (`tools/sch_redraw.py` rewrites all four sheets
on every run; hand edits to the sheets are lost).

- Symbols the sheets do not carry live in the generator's `BUILD` table with fixed UUIDs, so a
  re-run keeps their identity.
- Package changes belong in a `REPACKAGE` table applied on every run, never as a one-off pass. Make
  it **idempotent**: an early version here bailed out once the footprint was already the new size,
  so on the second run it never applied the part numbers and left everything unsourced.
- **Gate:** ERC clean apart from library-table warnings. Nothing proceeds past a real violation.

## 2. Parts and packages

Sourcing is where a board quietly becomes unbuildable.

- **A part number belongs to a package.** When a footprint changes size, its LCSC number cannot
  come with it — an 0805 part on a 0603 land is an assembly failure, not a tolerance. Blank it and
  let it fall through to the manual BOM rather than carrying a number that will be ordered.
- **Check the project's own history before sourcing anything.** This board's first iteration was
  0603 throughout; `git show <commit>^:tools/assign_parts.py` still held 24 checked values plus a
  capacitor. That took the manual BOM from 55 parts back to four. History also records what was
  *deliberately* the odd size — a conclusion worth not re-deriving.
- **Read the pin table, never the part name.** The JLC basic "CJ431" carries the **TL432** SOT-23
  pinout (1 REF, 2 K, 3 A), not the TL431 one, so the symbol has to be `TL432DBZ`. Fitting the
  other order would put the supply feed on REF. Vendors name parts after the family, not the
  pinout.
- **Derate before you shrink.** The only JLC *basic* 0402 100 nF is 16 V; on ±15 V rails a class-II
  ceramic at rated voltage loses much of its capacitance to DC bias. 0603 at 50 V kept the margin.
  Shrinking a package is a voltage decision as much as a space one.
- **Prefer one size across the board.** Three odd-sized parts among sixty read as an accident. If a
  value genuinely has no part in the chosen size (no thin-film 22 M in 0603), that is a decision to
  record, not to leave implied.
- **Basic vs extended drives the assembly decision** — see §7.

## 3. Placement

- **Start from the design's own layout if it has one.** The original through-hole positions were
  abandoned here because *freerouting* left 3–26 links short on them; a better router does them in
  25 s. A layout was thrown away to work around a tool, and the tool was the thing to change. Try
  the faithful placement against the current router before generating a new one.
- **Measured positions carry jitter.** Positions read off a photograph put parts that were drawn on
  one line up to 0.27 mm apart, which is enough to make a column look accidental. Snap near-aligned
  groups onto a shared axis, iterating (snapping x re-forms the y groups), and check the largest
  displacement afterwards — single-link clustering can in principle drag a part a long way.
- **Keep the electrically-meaningful arrangements rigid**: a common-centroid matched-pair block, a
  decoupling cap beside its supply pin. Move them as groups, never as individuals.
- **Immovable parts are obstacles at every stage.** Connectors and anchored parts must be avoided by
  the decoupling placer and by any optimiser, or parts land on them — with no later pass to notice.
- **Silkscreen is a placement constraint** where a legend has to stay readable.
- If you do optimise placement automatically:
  - **Wirelength alone is the wrong objective.** The tightest placement here was the worst to
    route: shorter wirelength, more unconnected links, because a 0.6 mm via had nowhere to land.
    Spacing between courtyards is what buys routing channels.
  - **Clearance is not overlap.** Inflating boxes by a spacing margin is right for the *cost*
    function and wrong for the *legality* test. Confusing the two made a legal-but-tight placement
    get "fixed" by scattering it.
  - **Overlap must be forbidden, not merely expensive**, or the search will buy a small one.
  - **Budget moves, not seconds.** A time budget makes the result depend on machine load: the same
    seed gave 835 mm and 907 mm of wirelength here, routing 3 and 13 links short.

Evidence, same annealer and seed, only the courtyard margin `GAP` changed:

| placement | weighted wirelength | unconnected |
|---|---|---|
| original through-hole spots | 960 mm | 3 |
| relaxed, `GAP` 0.15 | **600 mm** | 9 |
| relaxed, `GAP` 0.5 | 685 mm | **0** |

## 4. Routing

- **Pick the router on evidence, and re-test old conclusions when it changes.** On the same board:
  freerouting, 8 attempts, 24 min, best 2 unconnected; KiCadRoutingTools (grid A*, Rust core),
  0 unconnected in ~25–35 s, deterministic. Every "this placement cannot be routed" verdict was a
  verdict on the router.
- **Hold the router to your fab rules explicitly.** `--fab-tier standard --escalation off` here;
  the default shrank vias to a costlier process tier *and rewrote the project's DRC minimums* so
  the result still checked clean. Restore your own project file afterwards and judge by it.
- **Feed it net names from the EDA API, not from the file text.** They are stored escaped, and the
  one net whose name contained quotes was silently dropped from the list — the router was never
  asked to route it and still reported every net routed.
- **Route the ground net as tracks, then pour over it.** Leaving it to the pour alone starved a
  corner pin's thermal relief and left two pours joined only where stitching happened to land.
- **A deterministic router still needs a deterministic input file.** Identical placement produced a
  different file each run, because footprints get random UUIDs and are written in UUID order, and
  the router works in file order. Derive UUIDs from reference designators; then two runs give
  byte-identical boards. Without this, "it routed clean" is not a repeatable claim.
- **If the router is *not* deterministic, run attempts in parallel** — separate processes, each on
  its own copy of the board *with a copy of the project file beside it* (netclasses live there),
  each in its own process group so stopping one stops its child. Take the first clean result.
- **Clean up after routing**: close stragglers with simple tracks/vias, then remove dangling copper
  **one item at a time**, putting back anything whose removal costs connectivity — a via DRC calls
  dangling may be carrying a pour across layers.

## 5. Verification — the gates that actually catch things

Run these before believing any result:

| check | what it catches |
|---|---|
| unconnected = 0 | the obvious one |
| **DRC errors scored against the unrouted board** | a fixed-geometry error floor (an edge connector's pads sit close to the edge by design) that otherwise hides everything |
| schematic parity | the board drifting from the netlist |
| via/track sizes read back from the file | a router that quietly used a finer process than you can order |
| back-side footprint count | a part that turns a one-sided board into a two-sided assembly |
| silkscreen + dangling-copper warnings | legends over pads, stray copper |
| **run it twice and compare copper** | non-determinism anywhere in the chain |

The floor matters more than it sounds: with 12 permanent errors from the connector, a perfect route
still read as 12, so an early-exit on `(0, 0)` could never fire and a last-mile fixer that required
zero errors was dead code. Measure the floor on the unrouted board and score against it — without
relaxing any manufacturing rule.

Better still, get the floor to zero honestly: here J1's pads were reshaped to keep 0.30 mm from the
edge, and a design rule scoped to J1 alone (`studer-vca.kicad_dru`) holds them to that while the
board keeps 0.50 mm everywhere else. An accepted error count hides the next error of the same type;
a scoped rule does not.

## 6. Fab outputs

Generated by `tools/fab.py`: gerbers, Excellon drill, zip, CPL, BOM, kit list, render.

Check the outputs, do not just generate them:

- **Outline** measures what you think (60.25 × 24.30 mm here), with the origin where the fab
  expects it (board bottom-left).
- **Drill** holds the sizes you meant and nothing unexplained (118 vias at 0.3 mm, 12 connector
  pins at 1.0 mm, no NPTH).
- **CPL coordinates** match the board with Y flipped to the fab origin — spot-check a few parts
  across the board.
- **CPL rotations**: every part of a package family should carry the same angle. Then a wrong one
  is a single constant offset for that package, not a part-by-part fix. SOT-23, SOT-363 and SOIC
  are the usual suspects against JLC's convention.
- **Render** the board and look at it. Keep the render generated by the same script that makes the
  gerbers — a committed render that is three layouts out of date is worse than none. It needs the
  3D model package installed (`kicad-library-3d`) or the parts are missing from it.

## 7. Order, or build it yourself

The BOM's *shape* decides this, not its size.

A fab's per-unique-**extended**-part setup fee is flat — the same for 1 board or 20 — and extended
parts are billed at full reel. So count unique extended parts, not placements:

> This board: 35 unique parts for 72 placements, fourteen appearing once, eleven twice, ~30 of them
> extended. At a run of 5 those fees dominate everything else; above roughly 10–20 boards the
> arithmetic flips back to fab assembly.

Designing for one side is worth real money, and the cost of getting there is visible:

| board | weighted wirelength | unconnected |
|---|---|---|
| 0805, decoupling on the back | 685 mm | 0 — but two assembly sides |
| 0805, decoupling on the front | 732 mm | 6–12 |
| **0603, decoupling on the front** | **668 mm** | **0, single-sided** |

Moving six capacitors to the front cost enough area that the board stopped routing; shrinking every
passive bought it back and more. The second assembly setup those six caps would have required is
what the 0603 change paid for.

**Decided here: 5 boards, bare + stencil, assembled in-house.** What makes that practical:

- **Everything on one side** — one stencil, one reflow, no second setup. Worth designing for: six
  decoupling caps on the back were the only back-side parts and would have bought a whole second
  assembly pass.
- **`production/kit.csv`** is the shopping list: every part type with per-board, per-run and a
  suggested order quantity including spares (`BOARDS=n` to change). Small passives leave for the
  floor and do not come back.
- **Fine-pitch parts set the method.** 0.65 mm-pitch six-lead packages want a stencil and a reflow
  profile, not prolonged hot air — especially when they carry on-die matching that the circuit
  depends on.
- **Through-hole connectors go in after reflow.**
- **Hand-placing is itself the check** on the one part whose pinout could kill the board.

## 8. The short checklist

1. Schematic edited through the generator's tables; ERC clean.
2. Part numbers match the packages; unsourced values land in the manual BOM deliberately.
3. Placement: try the design's own layout first; snap to shared axes; groups rigid; obstacles respected.
4. Route with the fab floor enforced; ground routed then poured; net names from the API.
5. Verify: unconnected, DRC against the measured floor, parity, sizes, sides, silk, and a second run.
6. Fab outputs checked — outline, drill, CPL origin and rotations, render.
7. Assembly decided on unique extended parts, not placement count.
8. Before ordering: pinouts by pin table, manual-BOM parts sourced, mask/thickness/finish chosen.
