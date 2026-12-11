# Test plan: comparable runs and the reports they feed

Every run of a Dual Limiter card on the Fireface rig uses this set, so that any two runs compare
directly. Runs from before 2026-12-08 (pre1126 … link1208, master1208) were ad hoc, and the cards'
threshold trimmers and pots changed between and after them; they stay in docs/in-card.md as history
and no report compares against them.

ac2 owns the rig and the method (hookup, software, analysis). This file sets what is measured,
under which conditions, and in what form it is reported. Reviewed by a second model (Fable) on
2026-12-08; its findings are folded in.

## The reports this plan exists for

1. **Original against rebuild.** The bench card's own originals against SMD boards #1/#2, in the
   same card, same slots, same settings. Only the modules change. This is the main report.
2. **Rebuild against rebuild.** Board-to-board spread and stereo match, as boards #3–#5 arrive.
3. **Card against Studer's datasheet.**
4. **How the limiter behaves:** static curve and knee, ratio, attack, programme-dependent release,
   detector type, gain ripple, the stereo link.

The owner's master card is measured with the same set, and the bench card is compared with it
card to card on its own page (owner, 12-10: comparing the two cards is what this plan is for). It
is never mixed into report 1, the rebuild-against-original comparison inside the bench card.

## Datasheet figures and the step that measures each

From `studer_component_1.915.700_info.pdf`, *Technical Specifications*. "Card" rows don't depend on
the module (LIM off bypasses the VCA through Q105/Q205), so they get one value per card, not one
per module.

| Datasheet figure | Value | Per | Step |
|---|---|---|---|
| Input impedance | 5.4 kΩ balanced, 2.7 kΩ unbalanced | card | 15 |
| Input overload point | +20 dBu (7.75 Vrms) | card | 16 |
| Output impedance | < 50 Ω, unbalanced | card | 15 |
| Frequency response | +0/−0.5 dB 30 Hz–15 kHz; +0/−3 dB 2 Hz–200 kHz | module (LIM on), card (LIM off) | 4, 11 |
| Gain, limiter off | 0 dB | card | 11 |
| Output noise, limiter on | −102 dBu | module | 7 |
| Output noise, limiter off | −106 dBu | card | 11 |
| Limiting ratio | 20:1 | module | 12 |
| Threshold | −15…+3 dBu, adjustable | card | 12 |
| Limited output level | −14…+4 dBu, by threshold | module | 3, 12 |
| Attack time | 1 ms | module | 13 |
| Release time | 50 ms…5 s, program-dependent | module | 13 |
| "Free of pumping", regulation by energy content | — | module | 14 |
| "Perfect tracking" of the two VCAs | — | module pair | 9 |
| Distortion | "negligible" | module | 5, 6, 12 |
| Supply | ±15 V, 100 mA | module | from the testbed: originals 23–24 mA, rebuild ≈ 29 mA per rail (benches 1, 8) |
| PPM section: gain 2.5–27 dB, max +20 dBu, +0/−3 dB 2 Hz–200 kHz | — | card | 18 (optional) |

**Rig limits, stated in every report:** 96 kHz (sweeps 10 Hz–45 kHz); output peaks at 0 dBFS =
+18.95 dBu; the noise specs (−121 and −125 dBFS) are at or below the FF400's input floor. Rows the
rig can't reach read "beyond the rig, flat to X" or "≤ rig floor", never a guess. The datasheet
gives no bandwidth or weighting for noise; we report both unweighted 20 Hz–20 kHz and A-weighted.

## Averaging: every number is a stated average

H2 on these cards wanders ±4 dB on 2-second readings, on both channels at once, and drifts for the
first ~10 minutes after power-on. A single capture can land anywhere in that range, so no value in a
report comes from one.

- **Block:** 2 s captures, back to back, logged with their time since power-on.
- **Dwell:** discard ≥ 2 s after a level rise and ≥ 10 s after a fall (release) before the first
  block.
- **Value:** the power mean of the blocks (dB to power, averaged, back to dB). Gain and levels: the
  plain mean in dB.
- **Spread, reported with every value:** N, window, block interval, min, max and standard deviation,
  and the window's start time since power-on.
- **Windows:**

  | What | Window | N |
  |---|---|---|
  | Headline distortion (step 6) | 300 s | 150 |
  | Each level-sweep point (steps 3, 11, 12) | 60 s | 30 |
  | Each frequency point (step 5) | 60 s | 30 |
  | Noise (steps 7, 11) | 60 s | 30 |
  | Frequency response (steps 4, 11) | 3 sweeps, averaged | 3 |
  | Bursts (step 13) | each burst repeated 3 times | 3 |

- **What counts as a difference:** larger than the spread, where the spread is the largest of
  |R1 − R2|, the step 6 start-against-end difference, and a floor of 0.05 dB for gain and 1 dB for
  harmonics and noise. Anything smaller is reported as "no difference".

## Fairness rules

- **Same card, same slots.** A module is compared only with what ran in the same slot of the same
  card.
- **Card control every run:** step 11 (LIM off, VCA bypassed) measures the card alone. A change
  there between runs is the card or rig, not the modules.
- **Threshold fixed mechanically:** R132/R232 at the high-threshold end stop (limited output ≈ −14
  dBFS) for every step except 12. The measured threshold is reported.
- **Trim, two passes for originals:** the originals' H2 null is narrow (about 0.13 dB of gain
  separates −85 from −69 dBc), so a unity trim puts their H2 at an arbitrary point. Every module
  is measured (a) trimmed with R130/R230 for unity at 1 kHz −39 dBFS (±0.02 dB) and (b) trimmed
  for minimum H2 at 1 kHz −20 dBFS, with the resulting gain reported. Steps 3–14 run at (b); step 6
  runs at both. The rebuilds' H2 doesn't follow R130, so (a) and (b) coincide for them. The master
  card is measured as found, untrimmed.
- **Rebuild configuration frozen** before report 1: each board's REF− resistor fitted in its final
  form, flux cleaned. No changes between the runs that are compared.
- **A-B-A order:** rebuilds (R1), originals (O1), rebuilds again (R2).
- **Bench card threshold pot changed after R1** (12-11): R132/R232 replaced by one 50k dual pot,
  12k across each gang (docs/in-card.md). The end points move by about 0.2 dB against the stock
  trimmers' end stops, so R1 is not the A of the A-B-A any more. Run **R1b** (rebuilds, dual pot)
  before O1. R1 stays as the stock-trimmer reference. With the dual pot, "high end stop" and "low
  end stop" mean the pot's end stops, and both channels move together.
- **Linked steps first,** then the operator unlinks, so LINK changes once per run.

## Conditions, recorded with every run

- Card (bench / master), module per slot (original, or SMD #n with its REF− resistor), op-amps,
  mods. LIM ON. LINK state per step. Trim pass per step.
- Power-on time, warm-up length, room temperature if known.
- 0 dBFS = +18.95 dBu. Every channel referenced to the loopback (in7).
- Wavs kept in `~/.cache/studer-data/<run>/`, never in the repo.

## Run order: one operator window

The operator is on site for one known period per run, not called back across the hours. Every
physical action falls in that window; everything else runs unattended.

1. **Unattended:** warm-up (1), then the linked steps (2, 3 linked, 9 linked).
2. **Operator window** (~65 min, clock times announced by ac2 when the warm-up ends): unlink; LIM
   off and step 11; LIM on, R132 to the low end (R232 stays at the high end stop) and step 12;
   LINK on and 12L; R132 back to the high end. For the comparison runs the window opens right
   after the warm-up with the trim passes, and the linked steps run inside it (~85 min in all).
3. **Unattended:** 9 unlinked, 3, 5, 4, 6, 7, 13, 14, 6b.

Module swaps between runs (R1 → O1 → R2) are their own site visit, with the card off.

## Steps

Per run, in this order. Steps marked *once per card* run in the first run of a card only.

1. **Warm-up.** One 1 kHz −8 dBFS reading at power-on (limited output and GR cold), then 1 kHz −39
   dBFS, both channels, ≥ 30 min and until gain moves < 0.01 dB and H2 < 1.5 dB per 5 min. Log gain,
   H2, H3 every 2 s. Then the trim passes.
2. **GRM DC.** Card pins 28 / 8 (the GR meter outputs, where the AD2 sits), at no signal and at
   −8 dBFS 1 kHz. Reported as deltas from idle, because the AD2 carries about −40 mV of offset.
3. **Level sweep, 1 kHz, high threshold.** Unlinked: −45 to −6 dBFS in 3 dB steps, plus 1 dB steps
   from −15 to −6 (the knee). Linked: −20 and −8 dBFS only. Per point: output level, gain, GR, H2,
   H3, THD, THD+N. Report the threshold (GR > 0.1 dB, interpolated), the knee width and the limited
   output level.
4. **Frequency response.** Magnitude and phase, 10 Hz–45 kHz, at −20 dBFS and at −8 dBFS. Keep the
   −8 curve both normalised to 1 kHz and absolute (the absolute one shows threshold against
   frequency). Report −0.5 dB and −3 dB points and the deviation at 20 Hz, 30 Hz, 15 kHz and
   20 kHz. Below ~20 Hz the −8 curve carries detector ripple; flag it.
5. **Distortion against frequency.** 20, 50, 100, 1k, 5k and 10 kHz at −20 and −8 dBFS: H2, H3,
   THD, THD+N (20 Hz–20 kHz band; at 10 kHz only H2 falls inside).
6. **Settled distortion, headline.** 300 s at 1 kHz −20 and −8 dBFS: H2, H3, THD, ±50 Hz sidebands,
   plus limited output level and GR (threshold drift). Repeated at the end of the run (step 6b).
   In R1 only, step 6b follows a power cycle and a new warm-up.
7. **Noise, LIM on.** No input (rig output muted), per channel: unweighted 20 Hz–20 kHz and
   A-weighted, in dBFS and dBu, plus the 50/100/150 Hz lines. The in7 floor in the same capture.
   Report "≤ rig floor" unless the card reads ≥ 3 dB above it.
8. *(merged into 13)*
9. **Stereo link.** With equal drive LINK shows nothing, so: drive ch1 only at 1 kHz −8 dBFS, ch2's input silent, linked and then unlinked.
   Read ch2's control voltage as the pin 8 delta on the AD2 (and ch1's on pin 28); linked, ch2's
   should follow ch1's. Then the reverse. Plus the GR difference with both driven at −8 dBFS (this
   is the modules' scale mismatch, not the link) and the magnitude/phase difference from step 4.
   - **9b, link test with a pilot:** ac2 plays one signal on all outs, so the pilot comes from the
     FF400 output fader: one channel's out trimmed ~22 dB (output-volume 2603 of 32768; never the
     loopback's out), 1 kHz at −8 dBFS gen, so the driven channel sits in ~6 dB GR and the pilot
     ~16 dB below threshold. Points: P0 (no trim, −30, unlinked, pilot reference), then pilot = ch2
     and pilot = ch1, each linked and unlinked; 60 s windows. Coupling = pilot GR linked / driven
     GR: ≈1 means the link works, ≈0 means no link. GRM on both pins as a cross-check. Fader back
     to unity in a trap, read back.
   - **Check the link wiring first.** On 12-10 the LINK switch wire was found broken at the switch
     (LINK then made by a hand short). R1 linked: coupling 0.99 both ways. master-std's "linked"
     steps showed zero coupling, so they were most likely unlinked; the master card's link is
     unmeasured.
10. *(merged into 6)*
11. **LIM off, the card control.** Gain at 1 kHz −20 dBFS (spec 0 dB), frequency response at
    −20 dBFS, THD at 1 kHz −20 and −8 dBFS, noise as step 7 (spec −106 dBu). Every run.
12. **Deep sweep, low threshold.** *Bench card from R1b on:* the dual pot to its low end stop
    puts both channels at the low threshold; both driven, unlinked, then 12L linked as below
    (12L ch2-alone now limits at the same low threshold). *Cards with separate trimmers (R1,
    master):* use case (owner, 12-10): R232 stays at the high end stop and
    the threshold is set with R132, linked. So R132 goes to the low end stop and R232 stays high;
    both channels are driven, unlinked, and ch2 is the high-threshold reference sweep. 1 kHz from −45 dBFS to the
    threshold in 3 dB steps (to 2 dB below it), 1 dB steps through the knee (to 5 dB over), then 2 dB steps up to −1 dBFS (about 30 dB of GR, ~24 points). Per point: as step 3,
    plus GRM mV on pins 28/8. Report:
    - ratio, from the slope from 6 dB over threshold upward (spec 20:1), and the knee width;
    - H2, H3, THD against GR (the modules compared deep in limiting, not just at 6 dB);
    - GRM mV against GR: each module's dB/V law;
    - threshold and limited output at this end (spec −15 dBu and −14 dBu). *Once per card:* the
      same two numbers at the high end from step 3 complete the datasheet range.

    - **12L, linked deep block:** R132 low, R232 high, LINK on. Both channels driven at a few
      levels, then ch2 alone at the same levels. Expected: with both driven, ch2 follows ch1's
      low threshold; ch2 alone limits only at R232's high threshold (a check that the link does
      not pull the high side down on its own).

    R132 back to the high end stop afterwards. O1 and R2 repeat exactly this.
13. **Attack and programme-dependent release.** From −20 dBFS, 8 kHz bursts (starting at a zero
    crossing, so the envelope resolves 1 ms; ac2's burst carrier stops at fs/12 = 8 kHz at 96 kHz) at +6 and +12 dB over threshold, each lasting 10 ms,
    100 ms, 1 s and 5 s: eight bursts, one ac2 call, each repeated 3 times. Per burst: attack time
    (to 90 % of the settled GR in dB), overshoot (output peak above the limited level), and release
    as the time to recover 50 % and 90 % of the GR in dB, plus the release curve. Cross-check
    attack and release on GRM (pins 28/8) with the AD2. Spec: attack 1 ms, release 50 ms…5 s,
    program-dependent.
14. **Pumping and the detector.**
    - *Gain ripple:* 1 kHz at −30 dBFS plus 40 Hz driving ~6 dB GR. Report the 1 kHz sidebands at
      ±40 and ±80 Hz, against the same tones with the 40 Hz below threshold.
    - *Detector type* (once per card): limited output and GR with a 1 kHz sine against pink noise
      at the same RMS, −20…−6 dBFS in 3 dB steps, 60 s windows. ac2's pink tops out at about −19 dBFS
      RMS, so the pink points stop there; plot both against the measured RMS. Pink's crest factor is ~12 dB, the
      sine's 3 dB. GR at the same RMS input means an RMS ("energy") detector; pink limiting ~9 dB
      earlier means a peak detector. (ac2's generator has sine and pink, no two-tone or multitone.)
    - Without a two-tone generator the gain-ripple test is "not done"; step 5's 20 and 50 Hz in
      limiting show the same effect as distortion.
15. **Impedances** *(once per card; needs a known resistor at the rig)*: input impedance from the
    level drop with a series resistor, output impedance from the drop under a known load.
16. **Overload, LIM off** *(once per card)*: 1 kHz to the rig's maximum, THD at the top, and
    whether the card clips before the rig does (spec +20 dBu).
17. *(dropped: the card runs from the rig, no meter. The modules' testbed figures stand: originals
    23–24 mA, rebuild ≈ 29 mA per rail.)*
18. **PPM outputs** *(once per card, optional, if wired to the rig)*: gain range and frequency
    response.

A step that can't be done is marked "not done" with the reason, never substituted.

## Output

Each run writes, in its data directory:
- `summary.md`: conditions plus one table per step, the same layout every time;
- `summary.json`: the same numbers, machine-readable, with the keys agreed with ac2 on 2026-12-08
  (`step.channel.quantity`, e.g. `"6.ch1.thd_1k_-8"`). Every averaged value carries its spread:
  `{"mean": …, "n": …, "window_s": …, "min": …, "max": …, "sd": …, "t0_min": …}`. Channels use
  the card's names (ch1 = VCA 1 = in5, ch2 = VCA 2 = in6).

A report is made by one script from two or more `summary.json` files: overlay plots (static curve,
deep curve, frequency response, THD against frequency, level and GR, release curves, noise
spectrum) and a delta table that marks each difference as inside or outside the spread. No number
in a report is typed by hand.

## Sequence

**Closed 12-11 (owner): `master-std2` is the last run.** Steps 3 and 4 (O1, R2) and the R1b
rerun with the dual pot were not run; the bench card does not come back to the rig. The final
comparison is R1 (bench card, SMD rebuilds) against `master-std2` (master card, originals): two
different cards, so card and module differences are not separated. Step 11 (LIM off, the VCA
bypassed) on each card is the only measure of how much is the card.


1. **Master card (on the rig now, linked):** the full set as `master-std`, also the dry run of the
   plan and the scripts. Its VCA 2 threshold is fixed wiring, so step 12 runs on ch1 only.
   Not comparable as it stands: the LINK wire was broken (its linked steps were unlinked; no 9b,
   no 12L) and step 13 got no data (10 kHz carrier refused; ac2's limit is fs/12 = 8 kHz).
2. **Bench card back on the rig, rebuilds in both slots, frozen:** run `R1`, with the once-per-card
   steps.
3. **The bench card's originals into the same slots:** run `O1`.
4. **Rebuilds back:** run `R2`.
5. **Master card again, after the bench card's runs:** the full set as `master-std2`, with the
   link wiring checked first and the current steps (9b, 12 with both channels driven, 12L, 13 at
   8 kHz). Its fixed 10k in R232's place equals the bench card's R232 at the high end stop, so
   steps 12/12L compare directly. master-std stays as the dry run only.
6. **Reports 1, 3 and 4** from R1, O1 and R2. The card-to-card page from R1 (or R2) and
   `master-std2`.

Rig time per run is about 4 h with the warm-up and averaging; the once-per-card steps add about
1 h to R1.
