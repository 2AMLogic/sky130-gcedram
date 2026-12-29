# PROPOSED record: macro-level pass conditions for epic #24 items 2-6 (issue #82)

> **STATUS: PROPOSED. NOT RATIFIED.** This document ratifies nothing and
> changes no ratified value. It writes down, in gradable form, what "done"
> would mean for each of epic #24 items 2-6, so results can be graded rather
> than merely reported. Two-key ratification (`ratification/ee-key/`,
> `ratification/market-key/`) is outside the authority of issue #82 and of any
> agent that wrote this file. Until both keys sign, nothing here may be quoted
> as a macro specification, and no result may be described as "passing the
> macro spec".

Epic #24 (parent), issue #82. Pattern follows
[`operating-range-decision-PROPOSED.md`](operating-range-decision-PROPOSED.md).
Epic #24 item 6 calls for post-layout PVT simulation "against a ratified
macro-level spec"; the only ratified spec,
[`retention-refresh-budget.md`](retention-refresh-budget.md), is
device/cell-level (its section 5: "not an array-level or macro-level spec").
**No new simulation was run to write this record.**

## 1. Provenance of the thresholds, and when this was written

Written **2026-10-09**, on `main` at `f677f26`. State of the evidence at that
time, so a reader can tell which conditions were fixed before results and
which were not:

| Item | Evidence existing on 2026-10-09 | Consequence for this record |
|---|---|---|
| 2 sense amplifier | Loaded-column study (run `20261005T102906Z`), cold-corner study (`20261005T145658Z`), sense-stage characterization (#60, `sim/sense-stage/results/`, 2026-10-09) | **Item 2 is graded retrospectively in part.** The record cannot claim its item-2 thresholds precede all results. They are carried unchanged from texts that predate this record (the epic #24 revision of 2026-10-04 and the Phase 3 study criteria), not chosen here. The author read the per-corner table already quoted in `operating-range-decision-PROPOSED.md` section 4 and did **not** open the sense-stage result files while choosing any number |
| 3 refresh controller | Refresh-overhead envelope (#59), behavioral scheduler and testbench (#74, `digital/refresh-scheduler/`) | Interval threshold is the ratified section 7 value (cited, not chosen). Overhead and stall thresholds are new ASSUMPTIONs, set without reading the scheduler's measured stall. (The 3b stall was later changed from a threshold to a reported measurement with pending-request accounting, #392) |
| 4 SPI | None (#83 is open) | Thresholds precede results |
| 5 macro layout | 4x4 array DRC/LVS reports only (#34); no macro GDS | Thresholds precede results |
| 6 post-layout PVT | None | Thresholds precede results |

Rules applied to every threshold below: it is either (a) **RATIFIED-CITED**,
copied from a named section of a ratified file, or (b) an **ASSUMPTION** with
a stated rationale. None was fitted to an existing result. If a later result
fails a threshold, the response is to report the failure; relaxing the
threshold is a decision-record change under section 6, never an edit made to
make a result pass.

### Dated update, 2026-11-20 (issue #386): evidence that landed after the thresholds were fixed

Nothing in this update is an input to any threshold in section 3. The table
above remains the record of what the authors knew on 2026-10-09; this note
exists so the later evidence below cannot be mistaken for an input to the
original choices. Two inputs the 2026-10-09 record listed as outstanding have
since landed on `main`:

- **Read-bitline load.** The 4-row extraction is committed
  (#80, #88, #261): worst total
  **0.955559 fF** on net `rbl_2`
  ([`layout/gain_cell_2t_array.parasitics.summary.json`](../layout/gain_cell_2t_array.parasitics.summary.json)),
  against the 10 fF ASSUMPTION (ratio 0.0956). The sense-stage studies were
  re-run at that load on the #293-corrected latch (#357): design card
  [`sense_summary_20261118T194931Z.json`](../sim/sense-stage/results/sense_summary_20261118T194931Z.json)
  and layout card
  [`sense_summary_20261118T194901Z.json`](../sim/sense-stage/results/sense_summary_20261118T194901Z.json),
  10 corners each; both raw reports carry the executed worker stamp
  `open_pdks f6eeac7` (`klt_report_*.json`,
  `environment.remote.worker_environment.pdk.stamp_text`). The 10 fF baseline
  and the 2 fF sensitivity run remain ASSUMPTIONs, not measurements.
- **Offset statistics.** The mismatch studies are committed (#81; re-run on
  the regenerated decks, #249): stage-only latch offset
  [`mismatch_summary_20261115T115508Z.json`](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json)
  and the separate end-to-end cell study
  [`mismatch_cell_summary_20261115T115950Z.json`](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json);
  both raw reports carry the same executed stamp. The row-2e consequence is
  recorded in the row itself and in section 4. The November 20 campaign used 64 draws at each of four corners.
  Its largest fitted σ was 20.19 mV at `sf_mm`/125 °C. [Offset fits](../sim/sense-mismatch/README.md)
  The separate #384 yield report pools output-swing samples across those corners.
  The worst-corner offset tail remains unresolved. [Pooled yield report](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.txt) Q2 retains the full-separation proxy (#391, PR #429).

### Cold-read target and evidence, 2026-12-03

**The −40 °C read target is not met.** The operator retained −40 °C as the
target and assigned recovery to [design issue #534](https://github.com/2AMLogic/sky130-gcedram/issues/534).
The failures below remain on the 15-point grading grid for items 2 and 6.
The 27/125 °C subset cannot establish a cold pass or waive the target.
[Operator ruling on #397](https://github.com/2AMLogic/sky130-gcedram/pull/397#issuecomment-7370929032)

At `fs`/−40 °C, row 2a requires at least 100 mV of separation and row 2b
allows at most 10 ns for a stored '1' to reach the 100 mV bitline droop.
For the 0.1 V disturb grade, the column bench takes the absolute change in
each storage-node voltage from immediately before the read to after the read
tail, including selected and unselected rows. Each pair below gives the
**fresh / aged** column results at 1.8 V with ideal periphery. The two 10 fF
runs used different storage-node capacitances.

The October and November column benches write rows 0–3 in order, 25 ns
apart, and read at one time per age setting. In the `refresh_bound` group,
the selected-row ages were **5.029845, 5.004845, 4.979845 and 4.954845 µs**
for rows 0–3 respectively, with 16 stored patterns per selected row. Ages run
from the end of each row's own write, when its write wordline completes its
fall (21.1 ns for row 0, [section 4](#writeholdread-coverage-for-rows-2a2d-and-6a)),
to the start of read select. No row was sampled at the 5.03 µs bound: row 0,
the oldest, is 0.155 ns short. In the fresh group the corresponding ages
were 88.9, 63.9, 38.9 and 13.9 ns. Each corner has 64 fresh cases and 64 aged cases.
Testing all four rows at the deadline remains open.
[Column timing](../sim/loaded-column/README.md#test-bench-step-by-step) ·
[Disturb measurement](../sim/loaded-column/README.md#sign-conventions) ·
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[November column cases](../sim/loaded-column/results/loaded_column_results.csv)

| Column run and read-bitline load | Row 2a separation (mV) | Row 2b worst latency (ns) | Result at the sampled row ages |
|---|---:|---:|---|
| November baseline, 10 fF | 26.7021 / 24.4799 | Droop never reached in 32/32 stored-'1' cases at each age | 2a and 2b fail |
| October control, 10 fF (`ref_crbl_10f`) | 18.384 / 16.733 | Droop never reached in 32/32 at each age | 2a and 2b fail |
| October sensitivity, 2 fF (`crbl_2f`) | 81.126 / 74.869 | 12.164 / 13.305 | 2a and 2b fail |
| October four-row extraction, 0.955559 fF (`crbl_ext4row`, design card) | 110.545 / 102.376 | 8.360 / 9.145 | Separation, latency and end-of-read disturb meet the 2a/2b limits at the sampled ages. **Provisional** (off the project pin) |
| October four-row extraction, 0.955559 fF (`crbl_ext4row_layoutcard`, layout card) | 147.895 / 138.397 | 5.999 / 6.505 | Meets the campaign limits in 30/30 points. **Provisional** (off the project pin) |

In all 128 fresh and aged four-row design-card cases at `fs`/−40 °C, the
selected node moved **119.142–150.105 mV** from pre-read to the sense
instant (10 ns after select). After the read tail, the largest absolute
residual in those same cases was **14.690 mV** on a selected node and
**14.693 mV** on an unselected node, both below the 100 mV limit.
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz)

The November baseline's minimum separation on the 27/125 °C subset was
328.8502 mV in the staggered aged group at `fs`/27 °C. In October the extracted
design-card and layout-card variants each met the campaign checks in all 30 groups (15 corners × two
read times). At 2 fF on
the same design card and storage capacitance, only 28/30 cleared. The
eight-row extraction already measures 2.115901 fF of wiring alone. The
row-scaling fit reaches 10 fF of **wiring** at about 35 rows if the same
geometry is extrapolated. At the illustrative 32 rows the same bitline fit
gives **9.077937 fF** of wiring, against 0.955559 fF at four rows. The
extraction's `convention` excludes device junction and gate capacitance, and
each row's read-device drain also loads the bitline in the deck, so the
total-load crossover is unmeasured. No 2a–2d grade is
stated at 32 rows: no committed column run uses that load, so the **32-row
grade is open**. The 10 fF and 2 fF loads remain ASSUMPTIONs; the measured
macro load stays with the macro-bitline-capacitance row of section 4. Neither
measurement establishes the macro load.
[November column summary](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[October variants and per-point criteria](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json) ·
[Extracted wiring and row-scaling fit](../layout/gain_cell_2t_array.parasitics.summary.json)

**Provisional evidence.** Two October runs clear rows 2a and 2b at cold, both
with `n_points_pass` = 30 of 30: the design card (`crbl_ext4row`, 102.376 mV
and 9.145 ns at aged `fs`/−40 °C) and the layout card
(`crbl_ext4row_layoutcard`, 138.397 mV, 6.505 ns maximum stored-'1' latency,
with maximum selected and unselected residuals of 16.732 and 16.741 mV at that
point). Both raw worker reports identify `open_pdks c6d73a3` and ngspice 46,
which is off the pin required by
[`docs/pdk-pin.md`](../docs/pdk-pin.md) (`open_pdks f6eeac7`, ngspice-47).
The design card's own 7.747 mV inter-pin shift (below) exceeds its 2.376 mV
clearance, so **both** cold 2a/2b clearances are **provisional** until
verified on the project pin; the shift was not measured for the layout card.

The October worker ran `open_pdks c6d73a3` and ngspice 46 (the raw
`klt_report_*.json.gz` files' worker field
`environment.remote.worker_environment.pdk.stamp_text`; their client-side
`provenance.pdk.version` reads `f6eeac7`). Its 10 fF control keeps the Phase 2
`C_SN` of 0.605354 fF, whereas the four-row and 2 fF variants use
0.672741 fF. The 85.643 mV difference between the aged control and four-row
results therefore includes changes in both `C_SN` and `C_RBL`. The November
baseline used 0.672741 fF, `open_pdks f6eeac7` and ngspice 47. The two
aged 10 fF results differ by 7.747 mV of bitline separation across those three
changes, more than the four-row result's 2.376 mV clearance. That is a
separation difference between benches, not a storage-node error bar. The studies do not isolate the
cause or establish that clearance on the newer pin. The October case CSV supplies the voltage samples cited below. Its
`c_sn_ff` column repeats 0.605354 fF for every variant (#462). The executed
decks and the summary's `c_sn_note` give the storage capacitance for each. [Four-row deck](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_refresh_bound.spice) · [October summary](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json)

**Row 2d is not passed at cold.** The October campaign's `PASS` flag covers
separation, latency and end-of-read disturb. It omits the 0.9 V stored-'1' floor.

**Post-write measurements.** The macro post-write grade awaits Q9(a), which
asks when to sample relative to each selected row’s write-wordline fall. The October deck's
`after_write` sample is one common instant, 99.5 ns, for every row, not a time
relative to each row's own write release. The 0.9 V floor stays the threshold
(Q4, [#393](https://github.com/2AMLogic/sky130-gcedram/issues/393)). At that
sample, `crbl_ext4row`, fresh, `fs`/−40 °C reads **0.869663 V** for selected
row 0, pattern `0001`, and **0.869679 V** for selected row 1, pattern `0010`
(case CSV). Both miss the 0.9 V floor. They are recorded here as **misses at
their measured instant, 99.5 ns**, and row 2d is not passed on this bench.
Row 0's wordline completes its fall at 21.1 ns and reads 1.009340 V at 21 ns,
so the node is still falling early in the window. Each October row's wordline
falls 25 ns after the previous row's (row 1 completes at 46.1 ns, row 2 at
71.1 ns, row 3 at 96.1 ns), so the common 99.5 ns sample is 78.4, 53.4, 28.4
and 3.4 ns after rows 0–3's own falls. Row 0 also reads 0.869658 V and row 1
0.869674 V at 107.5 ns. The November aged-read bench samples 96.7 ns, 0.5 ns
after the selected row’s wordline falls. [October wordline pulses](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_fresh.spice) · [November sample definitions](../sim/aged-read/gen_aged_read.py)

**A 50 ns post-write instant is a Q9 option, not the current rule.** One
option for Q9 (section 7) is to grade the post-write sample at **50 ns after
that row's own write wordline reaches its fall**, with a companion
write-and-hold trace (section 4). That would be a **change of sampling rule,
not a measured settling time**: the 50 ns value is an ASSUMPTION and this
record derives no settling criterion for it. Until a ruling adopts it, no
grade in this record uses a 50 ns sample. No committed sample is taken 50 ns after
a row's own fall, so this record makes no prediction of how that option would
grade; the measured 99.5 ns misses above stand at their measured instant.

**What the evidence supports about settling.** At `fs`/−40 °C, row 0, pattern
`0001`, the fresh node reads 1.009340 V at 21 ns, 0.869663 V at 99.5 ns and
0.869658 V at 107.5 ns (precharge-held). The 5 µV change over those 8 ns is a
two-point slope of about 0.625 µV/ns. That figure describes the 99.5–107.5 ns
interval only and is not an error bound at 50 ns, because the node falls by
about 140 mV between 21 and 99.5 ns. The 0.899997 V reading at 109.8 ns
measures the **bitline**, not the storage node. Nothing committed bounds the
storage-node voltage at 50 ns or during precharge release. If Q9 adopts the
50 ns rule, its endpoint stays ungraded until the sample is captured; the
capture also records the node at 50 ns and at the end of the hold, so the
settling between them is reported beside the grade.

**Pre-read sample phase.** The graded pre-read sample is the storage-node
voltage after precharge release and immediately before read select (the
November aged-read bench samples it 0.2 ns before select). The October,
November baseline and December boosted loaded-column decks do not sample that
phase. For row 0, pattern `0001`, their storage-node sample is the
**precharge-held sample**: 107.5 ns fresh and 5048.445 ns aged, 0.5 ns before
precharge release begins (108 and 5048.945 ns), 2.5 ns before read select
(110 and 5050.945 ns). Their later measurement reads the bitline, not the
storage node. This spec does not treat the precharge-held sample as
equivalent to the post-release sample, because no committed run shows the
two agree. The precharge-held sample is, however, **bounded against the
post-release sample**, and the bound is small against the floor distance:

- Drift across the 2.5 ns from the precharge-held instant to select:
  0.625 µV/ns (the two-point slope above) × 2.5 ns = **1.56 µV**. The slope is
  measured on the fresh `fs`/−40 °C, row 0, pattern `0001` case only. It is
  adequate across 2.5 ns there and is not adequate at 50 ns, where the node is
  still falling.
- Release coupling: the bitline moves 0.9 → 0.899997 V across precharge
  release, **3.0 µV**, which bounds the gate-drain kick on the storage node
  (an ASSUMPTION that the bitline step bounds the node step).
- Total bound: **≈ 4.6 µV** between the precharge-held and post-release
  samples, **valid for that one case (fresh, `fs`/−40 °C, row 0, pattern
  `0001`) and not carried to other corners, patterns or benches.**

**Scope of the bound, by corner.** Fresh stored-'1' cases in the October
`crbl_ext4row` CSV give, per corner, the largest change of the selected node
between its 99.5 and 107.5 ns samples and the largest bitline offset from
0.9 V at the floating-bitline sample (`v_rbl_preread_float_v`). At all five
−40 °C corners these are at most 0.010 mV over 8 ns and at most 0.004 mV, so
the same two-term construction gives at most about 3.1 µV + 4 µV ≈ **7 µV**
(4.87–7.13 µV across the five corners) at any −40 °C corner. It is computed
from **fresh, design-card, 0.955559 fF** samples only, on the off-pin October
worker (`open_pdks c6d73a3`, ngspice 46), so it is **provisional**; it is not
computed for the layout card, and applying it to aged cases is an inference.
It would carry the fresh cold precharge-held reading to the pre-read endpoint
(design-card, 0.955559 fF); because it is off-pin, that endpoint stays ungraded. It is **not** used as a bound on aged cases: the aged design-card
grade below rests on those cases' own release step and is an inference. **It does not extend to the hot corners.** Fresh `sf`/125 °C,
row 0, pattern `1111` reads the storage node at 1.227100 V (99.5 ns) and
1.226660 V (107.5 ns), a 55 µV/ns change, and its floating bitline reads
0.905050 V, 5.05 mV from the 0.9 V precharge; both inputs exceed the 0.625 µV/ns
and 3 µV used above (the same construction would give about 0.14 mV + 5.05 mV
≈ 5.2 mV there). Any grade at `sf`/125 °C or another hot corner that depends on
a precharge-held-to-post-release bound must use that corner's own measured
bound; none is established here. The measured readings at the precharge-held
sample are: fresh `sf`/125 °C, row 0, pattern `1111`, 1.226660 V (326.660 mV
above the floor); aged `sf`/125 °C (`crbl_ext4row`, row 0, pattern `0001`),
**0.973363 V**, 73.363 mV above the floor, with a floating bitline at
0.899974 V. Those distances are measured voltages, not a bound on the
post-release sample: the post-release endpoint stays **open** at the hot
corners until a matching sample or a justified bound exists. The aged groups' after-write sample (for
example 0.869663 V at `fs`/−40 °C, row 0, pattern `0001`) precedes their
precharge-held sample by about 4.95 µs (aged `T_READ` = 5050.945 ns against 110 ns
fresh), so it yields no local drift slope at the pre-read instant and their
post-release drift is **not measured**. The fresh cold bound is **not**
carried to aged cases. The aged cold October design-card cases are graded on
their own readings, as set out next.

The fresh `fs`/−40 °C precharge-held reading on the design card at 0.955559 fF
is 0.869658 V, 30 342 µV below the floor. The −40 °C bound (about 7 µV) comes
from off-pin October samples, so the **fresh pre-read endpoint of row 2d is
provisional and ungraded** until that bound is reproduced on the project pin or
the post-release sample is measured. The aged cold readings on the same card and load are
also a **FAIL, graded by inference**: 0.866505 V at `fs`/−40 °C (33 495 µV
below) and the October design-card `ss`/−40 °C range below (1000 µV or more
below). Their floating bitline reads 0.899997 V, the same 3 µV release step.
Lifting any of them to the floor before select would need an upward
storage-node step of at least 1000 µV after the precharge-held instant. The
write wordline is already off, and the deck has no identified source for such a
step (an ASSUMPTION). No post-release storage-node sample or aged drift slope
is measured, and this inference covers no other card, load or corner.
At `ss`/−40 °C aged the reading depends on the
cell card, load and tool pin. Each range below is the 32 stored-'1' precharge-held readings of the selected node
(row 0 at 5.029845 µs is the minimum) in the named run:

| Run | Card | Load | Worker | Aged `ss`/−40 °C stored-'1' range | Against 0.9 V |
|---|---|---|---|---|---|
| October `crbl_ext4row` | design | 0.955559 fF | `c6d73a3`, ngspice 46 (off pin) | 0.898944–0.899000 V | 1000–1056 µV below |
| October `crbl_ext4row_layoutcard` | layout | 0.955559 fF | `c6d73a3`, ngspice 46 (off pin) | 0.906466–0.906518 V | 6.466–6.518 mV above |
| November baseline | design | 10 fF | `f6eeac7`, ngspice 47 (pin) | 0.8989448–0.8990004 V | 999.6–1055.2 µV below |

The design-card readings sit below the floor in both the October (off-pin)
and November (pinned) runs. The October 0.955559 fF readings are graded FAIL by
the inference above. The November 10 fF readings are a different load: they are
recorded as measured, and their post-release endpoint is not graded. The layout-card readings are **above** the
floor at that sample, so its post-release endpoint stays open, as at other
above-floor readings. The
October rows are provisional until reproduced on the project pin; the
November row is the pinned evidence but is a different load.
A reading above 0.9 V, or short of it by less than 1000 µV, is not graded by
this argument and stays open until the post-release sample is captured. The
99.5 ns post-write misses remain measured at the row-specific dwells above.
A comparable macro post-write grade awaits the Q9(a) timing rule and evidence
at that endpoint. The aged cold design-card pre-read FAIL above is an inference pending a
post-release sample.
The overall cold-target disposition rests on the measured cold failures in
rows 2a and 2b. On the four-row design card the minimum reading at 99.5 ns
was 0.869663 V at `fs`/−40 °C. The precharge-held minima were 0.869658 V fresh and 0.866505 V
aged there, and 0.898944 V aged at `ss`/−40 °C; all fall below the floor. Both aged minima came
from row 0 at 5.029845 µs. Even the four-row layout
card falls to 0.874427 V at the precharge-held sample at `fs`/−40 °C aged. The November
10 fF baseline also reads below the floor at `fs` at both ages and at `ss` aged.
The four-row design-card minimum on the restricted set was 0.934665 V
at the precharge-held sample.
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[November column summary](../sim/loaded-column/results/summary_20261114T091445Z.json)

**Row 2e, full-separation proxy at 10 fF.** The November latch-free column
sampled ten warm corner/temperature points. The November stage study fitted
offset at **four** of those ten points. Its largest σ was 19.149 mV, giving
114.894 mV at 6σ. The 328.8502 mV column minimum clears that historical Q2 proxy. The December deck
sampled all ten warm points with the latch attached. Its largest warm
stored-'0' nominal-differential σ was 25.1395 mV at `sf_mm`/27 °C, giving
150.837 mV at 6σ. The same column minimum clears this warm proxy by a factor of 2.1802.

On the Q6 grid, 28 of the 30 November `column_all_rows` groups meet the row
2a separation limit at the sampled ages. The smallest of those separations is
**147.4769 mV** in the staggered aged group at `ss`/−40 °C. The Q2 proxy is
computed on those 28 passing groups, as ruled. **All-group diagnostic (not a
substitute for the rule):** across all 30 groups the minimum separation is the
24.4799 mV aged `fs`/−40 °C result, and against the same 161.568 mV (6σ) it
leaves a deficit of **161.568 − 24.4799 = 137.0881 mV**, beside the 14.0911 mV
deficit on the passing subset. The December
centred-reference column-and-latch deck sampled 128 draws at each of 15 points.
Its worst stored-'0' nominal-differential probit fit gives σ = **26.928 mV**
at `sf_mm`/−40 °C (95% CI 25.9328–27.9763 mV). The smallest passing separation **falls short of
161.568 mV** (6σ) by **14.0911 mV** in this proxy comparison. Both decks
specify a nominal 10 fF bitline capacitor. The November column measures
separation with the latch absent. In the December deck the latch connects
directly to the bitline. The 2.18× warm ratio and the 14.0911 mV cold
shortfall are comparisons between the two benches. The committed boosted
grades show why added capacitance alone cannot give the direction of the
difference: at fresh `ss`/125 °C the latch-free column separates by
598.581 mV, and the latch replay gives 610.222 mV at enable. Neither figure
is graded as an upper bound or a lower bound. A physical 2e pass also requires matched latch-loaded separation and
stored-one mismatch trials at each graded pre-read level with the read
device varying. Report the delivered differential and decision errors at
the implemented reference alongside the stored-zero fit, controls and yield
report specified in row 2e.
[Boosted column groups](../sim/loaded-column/cold-read/results/grades_20261203T100915Z.json) ·
[Boosted latch replay](../sim/sense-stage/cold-latch/results/grades_2c_20261203T122309Z.json)
[November column deck](../sim/loaded-column/klt/lc_refresh_bound_sel0.spice) ·
[December column-and-latch deck](../sim/sense-mismatch/sense_mismatch_centred_ref.spice) ·
[November column groups](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[November stage fit](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) ·
[December centred-reference fit](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

At exactly 6σ of full separation, a midpoint reference gives each state
3σ of decision margin. For zero-mean Gaussian offset, the one-sided tail is
about 1.35 × 10⁻³ at 3σ and about 10⁻⁹ at 6σ **per state**. The fitted offset
means vary by corner, so these ideal tails are illustrative. At the committed
0.825097 V reference, the November baseline's highest stored-'1' bitline level is on
the wrong side at `fs`/−40 °C by 47.1181 mV fresh and 49.3402 mV aged.
[Centred-reference summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

**Cold latch decisions (2c/2e).** The December mismatch deck imposed the
stored-'1' voltage before read and connected the latch to the nominal 10 fF
bitline. At the committed 0.825097 V reference (zero reference offset), the
CSV records these correct stored-'1' decisions at −40 °C. Each count covers
128 mismatch draws with 12 replicas per draw.
[December decision trials](../sim/sense-mismatch/results/centred_points_20261202T030351Z.csv)

| Imposed pre-read voltage | `ss_mm` correct / trials | `fs_mm` correct / trials |
|---|---:|---:|
| 0.8989448 V | 1,017 / 1,536 | 592 / 1,536 |
| 0.8665059 V | 688 / 1,536 | 253 / 1,536 |

The November four-row layout-card bench resolved 320/320 warm cases after a
write and 5.03 µs hold (80/80 per selected row on a lumped bitline, section 4).
The cold 10 fF failures above stand. Grading rows 2a–2d across Q6 requires
the [latch-connected write–hold–read campaign](#writeholdread-coverage-for-rows-2a2d-and-6a)
in section 4. The cold write–hold–read results remain open under #507 and
#534. Issue #485 tracks the per-decision re-grade.
[Proposed per-decision criterion](row-2e-per-decision-threshold-decision-PROPOSED.md)

**Row 2d applies the 0.9 V floor after write and just before read following precharge release.** The macro post-write grade awaits Q9(a).
At `fs`/27 °C, row 0 in the aged-read bench sampled 0.935909 V at 96.7 ns
(0.5 ns after the selected wordline falls; above the floor at that instant)
and held 0.935935 V before read at 5.03 µs. The pre-read
endpoint clears the 0.9 V floor in that case; row 2d is not passed on this bench.
On the matching 0.955559 fF layout-card sweep at 100 mV reference offset,
the latch failed at the 0.80 V pre-read setting and first resolved at
0.85 V. The sweep brackets the decision boundary between the two settings.
Subtracting that first passing setting from the written voltage (about 86 mV)
is an illustrative comparison only: the aged-read deck declares `C_SN` =
0.538402 fF, and the sweep deck initializes all four storage nodes to the same
level with `C_SN` = 0.672741 fF, so the two benches differ.
[Aged-read cases](../sim/aged-read/results/aged_points_20261118T201556Z.csv) ·
[Layout-card pre-read sweep](../sim/sense-opstart/results/opstart_crbl_ext4row_layoutcard_p244_l293_points_20261202T050328Z.csv)

The dwell model assumes **0.9 V of usable droop** from the written level to
the minimum resolvable pre-read level. The reducer imports the minimum written
level for each corner from the Phase 2 baseline and subtracts the decision
level from a separate sweep. It reports `violated` for both corrected-latch
four-row variants at all ten warm points at 100 mV reference offset. The later
pre-read sweeps give the same cross-bench result at every swept reference.
Q4 retains the absolute floor. Q1 needs the written voltage and minimum
resolvable pre-read voltage measured on the same write–hold–read path under
matched conditions. Their difference is the usable `delta_V` in the dwell
model `C_SN × delta_V / I_leak`. Revising the dwell budget requires
re-ratification.
[Sense-stage results](../sim/sense-stage/README.md) ·
[Operating-point rerun](../sim/sense-opstart/README.md)

### Refresh margin evidence, 2026-12-03 (Q1 and row 6b)

Rows 3a and 4b test the scheduler deadline during traffic. Row 6b tests whether
the extracted macro can hold and read data at that deadline. All three cite
the same ratified 5.03 µs scheduling interval.

At `sf`/125 °C the 2026-08-25 single-cell extraction gave 0.605354 fF and
a modelled 5.503841 µs dwell (1.09× the 5.03 µs interval). On 2026-10-28
the regenerated layout gave **0.672741 fF** and **6.116519 µs** (1.22×).
Both estimates use the same constant leakage and assumed 0.9 V usable
droop. Both extractions are wiring-only (M_RD gate and junction excluded), so the 1.09× and 1.22× ratios are lower bounds on the margin against the gate-inclusive assumption, **from capacitance alone at fixed 0.9 V usable swing and fixed leakage** (usable swing and leakage also enter the physical margin; see the swing-sensitivity paragraph below). They describe the model's capacitance
dependence. The written cell's usable droop remains unmeasured.
Row 6b needs a measured macro dwell.

**Array-context sensitivity beside the single-cell figure.** The 6.116519 µs
single-cell figure (1.22×) is not the array result. With the same leakage and
usable swing, the committed array sensitivity spans **4.8951–5.1649 µs**
across its 16 storage nodes, and six of the 16 fall below the 5.03 µs
interval (a capacitance-only result at fixed 0.9 V usable swing and fixed
leakage; at the 0.6668 V and 0.7168 V swing endpoints below, all 16 fall
below it). The single-cell and array numbers answer different questions and
neither is a macro dwell; row 6b stays open under its measured-dwell
requirement.

**Usable-swing sensitivity beside the 1.22× figure (conditional cross-bench
estimate).** Both figures above assume 0.9 V of usable droop. The reducer's
bracket from the November pre-read sweep is 0.6668–0.7168 V (below). Holding
leakage fixed, the dwell scales with usable swing, so substituting that
bracket for 0.9 V scales the single-cell 6.116519 µs by 0.6668/0.9 to
0.7168/0.9 and gives **4.5317–4.8715 µs**, below 5.03 µs at both ends. The
same scaling over the 16 array capacitances (4.8951–5.1649 µs) gives
**3.6267–4.1136 µs** overall. These are conditional estimates, not a macro
dwell: the bracket comes from a different bench (the +100 mV reference-offset
sweep at the four-row layout-card load, all four nodes initialised alike) than
the leakage and capacitance, the leakage is held constant, and the written
cell's usable droop remains unmeasured. They are stated beside the 1.22×
ratio because that ratio rests on the 0.9 V assumption the bracket does not
support. [Array retention sensitivity](../sim/retention/results/array_c_sn_comparison_20261028T070954Z.json) ·
[Retention derivations](../sim/retention/results/retention_results.csv) ·
[Single-cell extraction record](c-sn-re-ratification-PROPOSED.md)

The November isolated write–hold–read bench resolved all 32 main cases
at `sf`/125 °C after 5.03 µs. Each stored one fell from 1.221180 V to
0.947511 V, a measured loss of 0.273669 V. At the same corner and four-row
layout-card load, the +100 mV reference-offset sweep failed at 0.50 V
pre-read and resolved at 0.55 V. That separate sweep (`C_SN` = 0.672741 fF,
all four nodes initialized to one level) supplies the decision bracket.
The reducer subtracts that bracket from the Phase 2 baseline's 1.216843 V
and reports 0.6668–0.7168 V of usable droop (`violated`). Using the aged-read
bench's 1.221180 V in the same subtraction gives 0.67–0.72 V, also a
cross-bench estimate. Q1 (#208, PR #223) still needs
the matched usable-swing measurement and the extracted-macro dwell sweep
specified for row 6b in section 4.
[Reducer](../sim/sense-stage/analyze_sense_stage.py) · [Pre-read sweep summary](../sim/sense-opstart/results/opstart_crbl_ext4row_layoutcard_p244_l293_summary_20261202T050328Z.json) · [Isolated aged-read cases](../sim/aged-read/results/aged_points_20261118T201556Z.csv) · [Layout-card pre-read sweep](../sim/sense-opstart/results/opstart_crbl_ext4row_layoutcard_p244_l293_points_20261202T050328Z.csv)

At the same dwell and corner, the ideal-driver closed-loop bench **misread
6 of 32 main pattern/row cases** on cycle 1. Each failing row held a one
(0.965–0.970 V before read), sensed a zero and wrote it back, leaving about
−0.0603 V (restore fraction −0.039). This is a sense and write-back failure.
It supplies no measurement of the isolated cell's retention limit.
[Closed-loop cases](../sim/closed-loop-refresh/results/closed_loop_points_d5030_20261118T220449Z.csv) · [Neighbour-clamp diagnostic](../sim/closed-loop-refresh/README.md)

Chun et al. measured a 110 µs refresh period at 99.9% bit yield (65 nm 2T,
1.1 V, 85 °C). Giterman et al. measured a 77 µs retention time at 0.6 V
(16 nm 3T, operated over −40 to 125 °C). Those times are about 22× and 15×
the 5.03 µs scheduling deadline, respectively. The sky130
2T model uses 1.8 V at 125 °C and assumes a 2× scheduling margin. Its
5.03 µs deadline has no measured array bit yield. [Retention literature and test conditions](retention-literature-crosscheck.md)

## 2. Ratified values this record consumes (not touched)

From [`retention-refresh-budget.md`](retention-refresh-budget.md) (RATIFIED):
2T topology (section 6); refresh-interval upper bound ~5.03 us at `sf`/125 C
(section 7, 2x margin ASSUMPTION); bandwidth formula
`(N_rows * t_row_refresh_op) / refresh_interval` (section 7); `delta_V` =
`VDD`/2 = 0.9 V remains an ASSUMPTION (section 8). Not ratified, and so not
fixed here either: `N_rows`, `t_row_refresh_op`, sense-derived margin.

## 3. Pass conditions, one row per item

Legend. **Status**: `RATIFIED-CITED (file section)` or `ASSUMPTION`.
**Corner sets.** Grade items 2 and 6 on the Q6 grid (section 7). Its 15 points
cover tt, ss, ff, sf and fs at −40, 27 and 125 °C, all at 1.8 V.
RESTRICTED denotes the ten 27/125 °C points in the proposed operating range.
If the keys do not ratify that range, pass conditions that specify RESTRICTED
use all 15 points (five corners at −40, 27 and 125 °C). For row 3c, use the
maximum complete successful refresh duration on the applicable grid under
the [restore criterion for grading](#restore-criterion-for-rows-3c-and-6c).
An incorrect read or restore at any required point fails refresh closure.
[Operating-range proposal, section 6](operating-range-decision-PROPOSED.md)

The −40 °C target is **not met**. Section 1 gives the measured failures of
2a and 2b by load and age; 2d's fresh pre-read endpoint on the design card is **provisional and ungraded** (precharge-held 0.869658 V at `fs`/−40 °C) and its aged cold cases in the October 0.955559 fF run **fail by inference** (precharge-held 0.866505 V aged at `fs`; section 1, "Pre-read sample phase"); the 99.5 ns post-write readings of 0.869663–0.869714 V miss the floor at their measured instant; the macro post-write grade awaits Q9(a). The December latch also read a stored zero
as one at three cold corners. The operator assigned cold-read recovery to
#534 and granted no waiver. [Row 2c control measurements](#reference-and-cold-decisions) · [Cold-read design work (#534)][cold-read]
Retention quantities are always evaluated at the worst-case corner, `sf`/125 C
(ratified section 2), in addition to the set.

**Row 2a coverage.** The 64/64 cases apply per Q6 point and per age to the
four-row bench (four selected rows × 16 patterns). In the aged group row 0
is 0.155 ns short of the 5.03 µs refresh bound and rows 1–3 are a further
25–75 ns younger, so no aged count is at the bound. Use the
[implemented column depth and per-row hold times](#writeholdread-coverage-for-rows-2a2d-and-6a)
for the macro campaign. Q9(b) governs acceptance of sampled pattern coverage.

**Statistical rows.** Rows **2e** and **6d** are statistical: their evidence
is mismatch Monte Carlo, graded on sample statistics (sigma fits with
confidence intervals and sample counts reported, unresolved tails stated),
not on single deterministic sweeps. Of the item-6 rows 6a-6d, 6d is the only
one graded on mismatch Monte Carlo. Three kinds of variation are kept apart:

1. **What the committed latch fit measures.** The December centred-reference
   fit is a stored-'0' probit fit. With a stored '0' the read device is off, so
   the fitted sigma is the sense latch's own input-referred offset on an ideal
   reference and ideal drivers. It excludes the read-device Vth spread (about
   55 mV per instance by the model formula), write-device leakage and
   storage-capacitance variation. The same campaign also records stored-'1'
   decisions at two fixed pre-read levels with every FET drawn, but those are
   descriptive and are not folded into the sigma.
2. **State coverage for a physical 2e or 6d pass.** At the applicable load,
   report the stored-'0' latch fit and the stored-'1' delivered differential
   and decision errors with read-device Vth mismatch at each graded pre-read
   level. Use the same latch, load and reference for the two states. Row 6d
   requires these measurements on the extracted macro. Row 6a's mismatch reference covers exactly
   these two sources and no more.
3. **Per-cell retention variation is graded nowhere yet.** Rows 2a, 2b, 6a and
   6b are deterministic grades at nominal device and storage-node values, and
   6d does not draw write-device leakage or storage capacitance. The
   committed capacitance-only array sensitivity already puts **6 of 16**
   modelled dwells below the 5.03 µs interval (range 4.8951–5.1649 µs,
   section 1), so neither a latch fit nor a nominal 6b dwell can establish
   retention yield. Whether 6b gets a statistical companion row is **left
   open for a decision**. Settling it needs a measured per-cell write-device
   leakage distribution and a storage-capacitance spread from the extracted
   array, plus a hold-and-read dwell campaign over those draws. This
   statement does not declare the Monte Carlo row set for item 6 complete.
The 6d declaration is also
incomplete without the seed, the
mismatch-disabled and seeded-defect controls and the row-scoped yield report
that 6d requires (row 6d below; section 4, "Centred mismatch campaign controls
and systematic offset").

**Rows 3a, 4b and 6b share the 5.03 µs deadline.** Meeting it in a scheduler
or SPI test leaves the physical retention margin open. For the modelled 1.22×
dwell ratio versus the assumed 2× (and its conditional 3.6267–4.8715 µs
usable-swing estimates, below 5.03 µs), the six closed-loop write-back failures
and the outstanding macro dwell measurement, see [Q1 refresh margin evidence](#refresh-margin-evidence-2026-12-03-q1-and-row-6b).

| # | Item | Quantity | Corner / temperature set | Pass threshold | Status | Testbench that will produce the evidence |
|---|---|---|---|---|---|---|
| 2a | Sense amplifier | Column-wide signed read separation `min V(rbl\|0) - max V(rbl\|1)` at `t_sense`, every row, all stored-pattern combinations of the other rows, at both ages (fresh; aged to the refresh bound) | Q6, all 15 points at −40/27/125 °C and 1.8 V, including `sf`/125 °C aged | >= 0.1 V at every point; 64/64 cases simulated. At macro depth the all-pattern requirement stands. A sampled campaign can satisfy it only with evidence that the tested patterns bound every graded quantity or a Q9(b) ruling accepting that coverage (section 4). | ASSUMPTION (0.1 V is the Phase 3 placeholder, [cold-corner README](../sim/loaded-column/cold-corner/README.md) "Pass criteria"; carried, not promoted) | `sim/loaded-column/` and `sim/loaded-column/cold-corner/` (committed); re-run with the real sense cell loaded (a schematic-level sense latch exists, `design/sense_latch.sch`, #109, but has no layout, so the committed decks' ideal drivers are still the state of the evidence) **Achieved age coverage:** rows 0–3 were 5.029845, 5.004845, 4.979845 and 4.954845 µs old, from the end of each row's own write, at the shared aged read; the threshold still requires every row, and the deadline result for all four rows is **ungraded**. The aged 64/64 is not at the bound: row 0 is read 0.155 ns before it and rows 1–3 a further 25–75 ns earlier (section 1). |
| 2b | Sense amplifier | Stored-'1' latency to the 0.1 V droop; read disturb | Q6, all 15 points at −40/27/125 °C and 1.8 V | Latency <= 10 ns for every stored-'1' case; read disturb <= 0.1 V. | ASSUMPTION (placeholders from the same study; 10 ns and 0.1 V) | same as 2a. **Achieved age coverage:** rows 0–3 were 5.029845, 5.004845, 4.979845 and 4.954845 µs old, from the end of each row's own write, at the shared aged read; the threshold still requires every row, and the deadline result for all four rows is **ungraded**. The aged 64/64 is not at the bound: row 0 is read 0.155 ns before it and rows 1–3 a further 25–75 ns earlier (section 1). |
| 2c | Sense amplifier | Correct-sign latch decision, full swing, with a stored-level at the *achievable* written level (not an idealized level) aged to the refresh bound | Q6, all 15 points at −40/27/125 °C and 1.8 V | `\|d\|` >= 0.9 V at full swing, correct sign, within 5 ns of enable, every point; negative control (stored '0' never read as '1') passes | ASSUMPTION (decision criterion as stated in [`sim/sense-stage/README.md`](../sim/sense-stage/README.md) "Inputs") | `sim/sense-stage/` (`request.json`, `analyze_sense_stage.py`, `test_sense_stage.py`). The December stored-zero control failed at −40 °C, with 2/1,536 wrong bits at tt, 1/1,536 at ff and 2/1,536 at sf. The integrated write–hold–read grade remains open. [Cold decision measurements](#reference-and-cold-decisions) |
| 2d | Sense amplifier | Stored-'1' level after write and before read | Q6, all 15 points at −40/27/125 °C and 1.8 V | >= 0.9 V, the ratified `delta_V` ASSUMPTION (a level below it requires `delta_V` to be re-ratified, not silently lowered), after write and immediately before read select following precharge release. The macro post-write grade awaits a Q9(a) ruling on sampling relative to each row’s own write-wordline fall and evidence at the ruled instant. A reading below 0.9 V at either graded endpoint fails row 2d. A missing sample leaves that endpoint ungraded unless section 1 records a graded inference from that case's own readings. | ASSUMPTION (a reading of the ratified `delta_V` = `VDD`/2 = 0.9 V ASSUMPTION in [`retention-refresh-budget.md`](retention-refresh-budget.md); `operating-range-decision-PROPOSED.md` section 3 retains the floor under Q4 but does not define it, so the floor is tied to the ratified value and does not move with that PROPOSED file). Q1 separately measures usable swing from the achieved written voltage to the minimum resolvable voltage on the same path (0.6668–0.7168 V, `violated` at the 100 mV reference, section 1). That result is a trigger to re-ratify `delta_V` and the dwell budget; it does not lower this floor. | `sim/loaded-column/` stored-'1' voltages after write and after precharge release immediately before read. The October column sampled at 99.5 ns, or 78.4, 53.4, 28.4 and 3.4 ns after the write-wordline falls of rows 0–3. The November aged-read bench sampled at 96.7 ns, 0.5 ns after the selected row’s fall. The cold October readings, 0.869663 V (row 0) and 0.869679 V (row 1) at `fs`/−40 °C fresh, miss the floor at that instant (section 1). The column decks sample the storage node only at the precharge-held instant, 0.5 ns before release (October runs are off the project pin). **Fresh design card (0.955559 fF):** the precharge-held minimum, 0.869658 V at `fs`/−40 °C, is 30 342 µV below the floor. The −40 °C bound of about 7 µV that would carry it to the post-release sample comes from off-pin October samples, so the fresh pre-read endpoint is **provisional and ungraded** until the bound is reproduced on the project pin or the sample is measured. **Aged, October 0.955559 fF design card:** the precharge-held minimum, 0.866505 V at `fs`/−40 °C (33 495 µV below the floor), is preserved as a measured reading; the October post-release endpoint **fails by inference**, from its own 3 µV release step and a shortfall of 1000 µV or more (section 1: no post-release sample is measured). **Aged, November 10 fF:** its post-release endpoint is **ungraded**. Otherwise a missing post-release sample leaves an endpoint ungraded. Two benches sample the storage node after precharge release: the November aged-read bench (0.2 ns before select) and the closed-loop refresh bench, which samples row 0 at 5050.9 ns, between precharge release (5049.1 ns) and select (5051.1 ns). [Closed-loop request](../sim/closed-loop-refresh/request_d5030.json) Neither is a graded 2d result here. |
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | All 15 Q6 points, both ages for row 2a and mismatch Monte Carlo for latch σ. RESTRICTED for the warm comparison. | **Full-separation rule (#391).** Smallest passing separation (2a) >= 6 x input-referred offset sigma, with σ taken at the worst corner (largest fitted σ over the grid). Report sample count, confidence interval on σ and unresolved tail, plus the seed, mismatch-disabled and seeded-defect controls and a row-scoped `klt yield` report, as row 6d requires. **σ sources.** A stored-'0' latch fit covers latch input-referred offset only; the physical pass below also requires the stored-'1' distribution (measured values in Status). **Physical pass.** Alongside the stored-'0' fit, measure the stored-'1' delivered-differential distribution and decision errors with read-device mismatch at the achievable pre-read level for each graded corner and age. Measure the full separation with the latch connected at the same load and use the implemented reference for the decision trials. Report the mismatch sources exercised and any omitted capacitor variation. Row 6d requires the same evidence at the extracted macro load. **Proposed per-decision rule (#466).** At the single committed reference, both the stored-zero and stored-one signed margins must reach 6 × that same worst-corner σ at every corner and age. The proposal awaits two-key ratification. | ASSUMPTION (2026-10-09 placeholder, retained by Q2). **σ sources.** The committed worst-corner σ (26.928 mV) is a stored-'0' latch fit: it covers latch input-referred offset only. With the read device active (model σ(Vth) about 55 mV), the fs_mm/27 °C cell trials measured stored-'1' delivered-differential standard deviations at 50 and 100 mV reference offsets, respectively. November, 0.90 V **during read**, gave 121.6241 and 126.6020 mV (stored '0' gave 1.2899 and 1.0376 mV). December, 0.90 V **before read**, gave 186.1557 and 164.8907 mV. At 100 mV the correct stored-'1' counts were 159/160 and 114/160, respectively. [November cell summary](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) · [December cell summary](../sim/sense-opstart/results/opstart_cell_summary_20261202T050617Z.json). At equality the 6σ full separation gives 3σ to each state at a midpoint reference. The one-sided decision-error probability is then Φ(−3) ≈ 1.35 × 10⁻³ for zero-mean Gaussian offset. The separate #466 proposal requires 6σ from each state to the reference (Φ(−6) ≈ 10⁻⁹ under the same assumptions). It awaits two-key ratification. The 10⁻⁹ figure is a Gaussian-model value, not a measured one: the distribution-free evidence bounds the stored-zero decision error only to ≤ 1.95 × 10⁻³ at the 12 error-free corners (0/1,536, exact one-sided 95%). The rule grades the worst corner, and stored-'0' errors were measured at tt/ff/sf −40 °C (2/1/2 of 1,536), whose exact one-sided 95% bounds are 4.10 × 10⁻³, 3.09 × 10⁻³ and 4.10 × 10⁻³, so the worst-corner bound is **4.10 × 10⁻³**, and the fs/−40 °C fit's Pearson χ² = 29.29 on 11 degrees of freedom (p ≈ 0.002) rejects normality at that corner. No row-scoped `klt yield` report exists for the matched, latch-connected two-state voltage-margin campaign (the physical pass in this row); one is a requirement for a 2e pass, not an optional limitation. That required report grades the applicable voltage margin and states its sample size, confidence bound and unresolved tail, with the measured error counts alongside the model estimate. It is not required to establish a 10⁻⁹ error probability. The [November report](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.txt), assigned to row 2e in [`block-manifest.json`](../block-manifest.json), is partial evidence: it tests six end-of-decision output swings against 0.9 V, pooled across four corners. Its confidence intervals describe that swing event, not the input voltage margin, which it does not grade. With mean offset μ the worse state has an effective margin of 3σ − \|μ\| under this model (the ss/-40 °C stored-zero fit gives μ = −3.347 mV, 95% CI −4.1084 to −2.587 mV). Q2 sets no shipped bit-error or array-yield target. These are raw decisions with no credit for repair or ECC. | **Proposed per-decision grade (#485): FAIL at all 30 points** at 0.825097 V, including both ages at −40 °C. [Committed grade](../sim/sense-mismatch/results/row2e_grade_20261203T195415Z.json) · [Threshold decision](row-2e-per-decision-threshold-decision-PROPOSED.md). **Design variant `rd_w_0p84` (#507, not adopted): FAIL at all 30 points.** With the read device `M_RD` widened from 0.42 to 0.84 µm and re-measured at the same reference with the same sampling, the worst-corner σ is 27.0815 mV at sf/−40 °C (95% CI 26.0712–28.1470 mV, 6σ = 162.489 mV), the 28 inside-window margins span 71.2041–72.7470 mV (1.2875–2.4076 mV below the baseline at every point), and fs/−40 °C stays wrong-sign at −31.1748 mV fresh and −33.7414 mV at the refresh bound. [Variant grade](../sim/sense-mismatch/row2e-variant/results/row2e_grade_rd_w_0p84_20261205T080141Z.json) · [Campaign, pre-registration and per-point table](../sim/sense-mismatch/row2e-variant/README.md). **Full-separation grade (#391): −40 °C target not met.** The 10 fF proxy fails row 2e on the Q6 grid. The smallest passing full separation is 147.4769 mV in the staggered aged group at ss/−40 °C. At that corner the December stored-zero latch fit gives 6σ = 148.2006 mV (95% CI 142.6356–154.0626 mV). The interval spans the separation. Graded against the worst corner (the largest fitted σ on the 15-point grid, 26.928 mV at sf/-40 °C, 6σ = 161.568 mV, 95% CI 155.5968–167.8578 mV), the same 147.4769 mV separation falls **14.0911 mV short** and lies below the lower interval endpoint. The worst-corner fit determines the cold proxy failure. The ss/−40 °C fit gives the same-corner diagnostic. Both apply to the simulated storage-node capacitance of 0.672741 fF (an ASSUMPTION) with the 10 fF bitline load. **The warm 10 fF stored-'0' latch-only proxy clears numerically; this is not a warm pass of row 2e. Physical row 2e remains ungraded.** The proxy folds in no stored-'1' spread. The December summary's warm stored-'1' delivered-differential standard deviation reaches 208.9373 mV (ss_mm/27 °C, committed reference, 0.8989448 V imposed pre-read, below the warm column's own minimum level). It is not an input-referred offset σ, so no graded ratio is formed from it, but six times that value exceeds the 328.8502 mV separation: the 2.1802× below is not margin for the stored-'1' state. The latch-free column's minimum separation over ten warm points and both ages is 328.8502 mV (fs/27 °C aged). Dividing by the December warm 6σ of 150.837 mV (sf/27 °C, 128 draws per point) gives **2.1802×**. The historical Q2 comparison also clears its November four-point 6σ estimate of 114.894 mV. Both compare a latch-free separation with a latch-only fit. The physical pass requires the matched two-state measurements above. The latch-free and latch-loaded circuits need not deliver the same charge, and the boosted grades show added capacitance alone does not fix the direction (section 1). The historical **2.72×** used the November 20 maximum of 121.12 mV across only four mismatch points (64 draws each, PDK stamps not comparable). The December centred-reference bench connected a four-row column to the latch and measured both stored states at all 15 Q6 points. At fs/27 °C it recorded 375/1536 stored-one errors at 0.8989448 V pre-read and 642/1536 at 0.8665059 V pre-read. The bench used those two levels at every point. They match the minimum aged pre-read levels at ss/−40 °C and fs/−40 °C, respectively. The other 13 points still lack a decision measurement from this bench at their own minimum aged level. At −40 °C its stored-zero control gave 2/1536 wrong bits at tt, 1/1536 at ff and 2/1536 at sf. The paired November UIC and December operating-point cell startup sweeps each cover only fs/27 °C (160 trials per setting). The matched physical campaign also requires mismatch-disabled and seeded-defect controls and its own row-scoped `klt yield` report (section 4). The November yield report is partial evidence from a different campaign. Total offset remains ungraded. Latch σ excludes stored-one read-device spread and capacitor mismatch is unconfirmed. The Gaussian tail, array yield and extracted-macro margin remain unvalidated (`offset_yield_validated: false`). [Row 2e measurements](#row-2e-measurements) · [Cold-read design work (#534)][cold-read] |
| 3a | Refresh controller | Maximum time since last write or refresh of any row, in wall-clock time (clock cycles x clock period) | Behavioral: idle, saturating foreground traffic, seeded random traffic; clock period chosen so cycles map to time at the declared frequency | <= 5.03 us (about 5.029945 us) for every row under every scenario, including reset-to-first-refresh | **RATIFIED-CITED** ([`retention-refresh-budget.md`](retention-refresh-budget.md) section 7). **Margin caveat:** the 5.03 µs keeps its 2× margin only at the ASSUMED `C_SN` = 1.106463 fF. Extraction gives 0.672741 fF (1.22×, 6.116519 µs), but that figure is **wiring-only** (M_RD gate and junction excluded, [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md) section 2) and is set against the gate-inclusive assumed 1.106463 fF (2 × `C_gate` = 0.553231 fF). Since `t_ret = C·ΔV/I` is linear in C, 1.22× is a lower bound on the margin **from capacitance alone, at fixed 0.9 V usable swing and fixed leakage**, and the 6-of-16 count below 5.03 µs (4.8951–5.1649 µs, capacitance-only array sensitivity at the same fixed 0.9 V and fixed leakage) is an upper bound on the short nodes **from capacitance alone**. Usable swing and leakage also enter the physical margin: at the 0.6668 V and 0.7168 V swing endpoints (section 1) the single cell gives 4.5317 and 4.8715 µs and all 16 array nodes fall below 5.03 µs. The geometry-matched, gate-inclusive extraction is deferred and decides the margin. A scheduler or SPI pass here does not establish retention (section 1, Q1). | `digital/refresh-scheduler/` (`tb_refresh_sched.v`, `run_tests.sh`, mutation check `run_mutation.sh` must *fail* when the scheduler is broken) |
| 3b | Refresh controller | Foreground starvation: any request waiting while refresh is deferred, and refresh deferred by foreground | Behavioral traffic as in 3a. The scheduler has no PVT timing model. With the ASSUMED `N_ROWS` = 32 and `T_ROW` = `T_ACC` = 34 cycles, the longest request-to-accept wait (`max_stall`) in the [committed saturating run](../digital/refresh-scheduler/results/run_tests_2026-12-01_issue392_drain_accept.txt) spans one refresh burst after an external access. It measures `N_ROWS × (T_ROW + 1) + T_ACC − 1` = 1,153 cycles at both the 5,029-cycle ratified and 3,058-cycle extracted intervals. At the assumed 1 ns/cycle this is 1.153 us, with no timing-corner dependence in this example. The ratified 2T retention corner (`sf`, 125 C) sets the 5,029-cycle interval only. [`params.py`](../digital/refresh-scheduler/params.py) reads `retention_results.csv` and floors `t_retention / 2` in cycles | Zero starved refreshes; the worst-case foreground stall is **measured and reported** (in clock cycles; no operating clock is declared, so a wall-clock figure is given only at the repo's 1 ns/cycle time base, an ASSUMPTION that is not a clock-rate claim, and is restated once an operating clock exists) for the design's own `N_rows` and `t_row_refresh_op`. A macro-specific wall-clock figure is reported with the corner used for its row-refresh timing and the clock period used for the conversion stated next to it (the committed example's basis is in the corner column). The reported quantity is `max_stall`, the **maximum request-to-accept wait over every request issued in each declared scenario**, including the request outstanding when traffic stops: the bench stops issuing and drains it, or, if it is still unserved after the drain bound, reports its elapsed wait as a **lower bound** and the run is **INCOMPLETE and fails** (foreground service unresolved). An accepted-only maximum is not a pass. **No numeric latency bound is set** | ASSUMPTION (operator ruling 2026-11-23, option a, #392: report the measured bound; a numeric bound is deferred, see Q3) | `digital/refresh-scheduler/` |
| 3c | Refresh controller | Refresh bandwidth overhead `(N_rows * t_row_refresh_op) / refresh_interval`, evaluated with the *design's own* `N_rows` and the maximum complete successful `t_row_refresh_op` from precharge through correct write-back, restore and release | RESTRICTED if the operating range is ratified, otherwise all 15 Q6 points. Use the maximum across rows and points on that grid at `refresh_interval` = 5.03 us | <= 50 % | ASSUMPTION (rationale: leaves at least half of the bandwidth to foreground access; the formula is ratified, the limit is not; this is the cost the macro pays for density and is not hidden; the 50 % ceiling is kept per operator ruling 2026-11-23, option a, #392) | `sim/refresh-overhead/` (envelope, committed). **Ungradable pending Q8 ([#578](https://github.com/2AMLogic/sky130-gcedram/issues/578)):** the quantity rests on the open restore criterion, and the committed 10 ns-sense timings give 48.35%, 55.98% and 68.71% at an illustrative 128 rows for the 90%, 95% and 98% candidates, so two of three breach this row's own 50% ceiling. The breach is specific to the illustrative 128 rows: overhead is linear in `N_rows`, so the same timings give 12.09%, 13.99% and 17.18% at 32 rows (arithmetic scaling, not a committed 32-row run), and the 50% ceiling holds up to 132, 114 and 93 rows at the 90%, 95% and 98% candidates (rounded down). **These timings and row-count ceilings cover only the ten warm points (27/125 °C) of the refresh-operation run; no −40 °C refresh timing is committed, so on the 15-point grid a cold refresh that takes longer, or fails, lowers the ceilings and the 15-point maximum is ungraded.** The design's own `N_rows` decides. Use measured macro timings as in 6c once the [restore criterion](#restore-criterion-for-rows-3c-and-6c) is fixed. Any incorrect read or restore fails closure. A missing point leaves the maximum unverified. |
| 4a | SPI control | Function: single-address read, write, refresh-status read; first and last valid address; invalid opcode and invalid address rejected with a status/error; interrupted frame and reset recovery | Digital, behavioral (no temperature dependence) | Every self-checking test passes, and the deliberately-broken mutant fails | ASSUMPTION (command set, mode, clock limit, framing are provisional until checked against the published Challenge #4 brief) | Committed: #83 (closed), [`digital/spi-control/`](../digital/spi-control/README.md) — SPI-slave behavioral model and self-checking testbench; latest dated run 2026-11-11 (issue #273): 78 checks / 0 errors at both the `ratified` and `extracted` parameter bases and 8/8 mutation-check mutants killed; row remains **ungraded**: the ASSUMPTION (command set, mode, clock limit, framing versus the published Challenge #4 brief) is unresolved, and per-clause coverage of the quantity (interrupted frame, reset recovery, first/last valid address, invalid opcode and address rejection) is not assessed here |
| 4b | SPI control | Data preservation and refresh deadline during SPI traffic at the maximum SCK | Digital, behavioral, with the 3a scenarios overlapped | Zero corrupted data; 3a threshold (<= 5.03 us) still met while SPI is active | **RATIFIED-CITED** for the 5.03 us bound (section 7), ASSUMPTION for the SCK limit. **Margin caveat:** the 5.03 µs keeps its 2× margin only at the ASSUMED `C_SN` = 1.106463 fF. Extraction gives 0.672741 fF (1.22×, 6.116519 µs), but that figure is **wiring-only** (M_RD gate and junction excluded, [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md) section 2) and is set against the gate-inclusive assumed 1.106463 fF (2 × `C_gate` = 0.553231 fF). Since `t_ret = C·ΔV/I` is linear in C, 1.22× is a lower bound on the margin **from capacitance alone, at fixed 0.9 V usable swing and fixed leakage**, and the 6-of-16 count below 5.03 µs (4.8951–5.1649 µs, capacitance-only array sensitivity at the same fixed 0.9 V and fixed leakage) is an upper bound on the short nodes **from capacitance alone**. Usable swing and leakage also enter the physical margin: at the 0.6668 V and 0.7168 V swing endpoints (section 1) the single cell gives 4.5317 and 4.8715 µs and all 16 array nodes fall below 5.03 µs. The geometry-matched, gate-inclusive extraction is deferred and decides the margin. A scheduler or SPI pass here does not establish retention (section 1, Q1). | #83 testbench combined with `digital/refresh-scheduler/` |
| 5a | Macro layout | Full-macro DRC | Corner-independent | `status: clean`, `violation_count: 0`, with the rule-deck coverage (layers checked, rules skipped) reported next to the result; a "clean" over a partial deck is reported as *informal*, not as a pass of this row | ASSUMPTION (the committed 4x4-array DRC report `layout/gain_cell_2t_array.drc.result.json` is `clean` but its `coverage` fields record `layers_checked` 10 of `deck_layers` 41, `rules_checked` 47, `rules_skipped` 106 and `unmodeled_rules` 347, so it is a partial-deck result; these counts are as produced by `klt` 0.9.2 with deck `sha256:36027b82...` (the report's `provenance`) and are tool- and deck-dependent: a later `klt` returns different totals, e.g. `deck_layers` 43 and `unmodeled_rules` 348 at `klt` 0.9.3.dev, so the report, not this cell, is the record; which deck counts as "full" is not settled here, and no deck is named as the full one. The pinned PDK (`docs/pdk-pin.md`, `open_pdks` `f6eeac7`) ships two sky130A KLayout DRC runsets that differ on gate rules: `sky130A_mr.drc` implements `poly.1a`, `poly.2`, `poly.3`, `licon.1`, `licon.6`, `licon.13` and `licon.17` but none of `poly.4`, `poly.7`, `licon.2`, `licon.5`, `licon.8`, `licon.11` or `licon.14`, while `sky130A.lydrc` implements all seven of those, and these rules bear on the floating storage-node gate; the report also records `layers_in_stream_without_rules` `67/5,68/5` (two layers present in the layout stream that the deck has no rules for) and `provenance.pdk` `null` (no PDK stamp on the record); choosing between the runsets is part of what is not settled here, and section 4 keeps the choice open; see the Q5 ruling in section 7) | Planned: committed macro GDS plus fresh `klt drc` result JSON under `layout/` (same format as `layout/gain_cell_2t_array.drc.result.json`) |
| 5b | Macro layout | Full-macro LVS and ERC | Corner-independent | LVS `match`, zero error-severity mismatches, 100 % of devices and nets matched; ERC clean; any warning-severity entries enumerated | ASSUMPTION (same reasoning; format as `layout/gain_cell_2t_array.lvs.result.json`, `layout/gain_cell_2t_array.erc.result.json`) | Planned: fresh LVS and ERC results for the macro GDS |
| 6a | Post-layout PVT | Write/read functional margin on the extracted macro | Q6, all 15 points at −40/27/125 °C and 1.8 V (latch offset and stored-'1' read-device mismatch covered by 6d; per-cell retention variation is not, see the statistical-rows legend) | Items 2a, 2b, 2c, 2d thresholds met on extracted views, every point; no "informal" substitution of ideal drivers | ASSUMPTION (inherits 2a-2d, including the stated cold FAIL by inference of the 2d pre-read endpoint for the aged cases of the October 0.955559 fF ideal-driver column; the fresh endpoint is provisional and ungraded; the 2d post-write grade is pending, as in row 2d: it awaits a Q9(a) ruling and evidence at the ruled instant, and each measured post-write voltage is reported at its actual dwell) | Planned: extracted-netlist `klt sim` request with the [latch-connected campaign](#writeholdread-coverage-for-rows-2a2d-and-6a) in section 4. |
| 6b | Post-layout PVT | Retention/refresh margin: stored data survives a dwell equal to the ratified refresh interval, and the sense margin 6a still holds after that dwell | Q6, all 15 points at −40/27/125 °C and 1.8 V, including the worst retention corner `sf`/125 °C (ratified section 2) | Hold-and-read passes at 5.03 µs for every row at every required point. At `sf`/125 °C the first-failure dwell must be >= 5.03 µs. Report the tested dwells, the last pass before the first *observed* failure and any missing bracket endpoint. A continuous bound needs evidence covering the gaps between tested dwells, such as a justified monotonic margin for every case; without it the longest passing dwell is a tested point, not a bound. | **RATIFIED-CITED** for 5.03 us (section 7); ASSUMPTION for "must hold at exactly the interval, i.e. no extra margin demanded here" (see Q1 on the 2x margin). **Margin caveat:** the 5.03 µs keeps its 2× margin only at the ASSUMED `C_SN` = 1.106463 fF. Extraction gives 0.672741 fF (1.22×, 6.116519 µs), but that figure is **wiring-only** (M_RD gate and junction excluded, [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md) section 2) and is set against the gate-inclusive assumed 1.106463 fF (2 × `C_gate` = 0.553231 fF). Since `t_ret = C·ΔV/I` is linear in C, 1.22× is a lower bound on the margin **from capacitance alone, at fixed 0.9 V usable swing and fixed leakage**, and the 6-of-16 count below 5.03 µs (4.8951–5.1649 µs, capacitance-only array sensitivity at the same fixed 0.9 V and fixed leakage) is an upper bound on the short nodes **from capacitance alone**. Usable swing and leakage also enter the physical margin: at the 0.6668 V and 0.7168 V swing endpoints (section 1) the single cell gives 4.5317 and 4.8715 µs and all 16 array nodes fall below 5.03 µs. The geometry-matched, gate-inclusive extraction is deferred and decides the margin. A scheduler or SPI pass here does not establish retention (section 1, Q1). | Use the extracted 6a bench. A read error at exactly 5.03 µs fails 6b. Use the [dwell sweep and reporting rule](#retention-reporting-for-row-6b) in section 4. |
| 6c | Post-layout PVT | Refresh closure on the extracted macro | Q6, all 15 points at −40/27/125 °C and 1.8 V | 3a and 3c thresholds re-evaluated with extracted `t_row_refresh_op` | **RATIFIED-CITED** (5.03 us) / ASSUMPTION (50 %) | At each Q6 point, time a complete successful row refresh on the extracted macro under the [restore criterion](#restore-criterion-for-rows-3c-and-6c), from precharge through sensing, correct write-back, restore and release for the next access. Use the **maximum complete duration across all 15 points** as `t_row_refresh_op` in the scheduler deadline check and in `N_rows × t_row_refresh_op / 5.03 µs` with the macro's row count. Report the limiting row and corner. Record any incorrect read or restore as a failure, using the 10-cycle, row 0 to 3 sequence in the [retention reporting rule](#retention-reporting-for-row-6b) and failing at the first corruption. A missing point leaves the maximum unverified. |
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | Q6, all 15 points at −40/27/125 °C and 1.8 V, mismatch Monte Carlo at the extracted macro load | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | **Statistical row.** Row 6d inherits the 2e full-separation proxy. At equality a midpoint reference gives 3σ per state, with a one-sided tail of about 1.35 × 10⁻³ for zero-mean Gaussian offset. A tail near 10⁻⁹ requires 6σ per state, a Gaussian-model figure (measured bound: see 2e). The σ must name its sources as in 2e: the latch-only fit omits the stored-'1' read device. Grading awaits mismatch Monte Carlo with the latch connected at the extracted macro load. At the implemented reference, report the stored-'0' margin (bitline minus reference) and the stored-'1' margin (reference minus bitline) at sense time. Measure the stored-'1' distribution with read-device mismatch at the achievable pre-read level for each graded corner and age. The #466 per-decision proposal awaits two-key ratification. Report decision errors for each state, both campaign controls and a row-scoped yield report at the macro load before grading 6d. The deterministic four-row runs used the design card [`sense_summary_20261118T194931Z.json`](../sim/sense-stage/results/sense_summary_20261118T194931Z.json) and layout card [`sense_summary_20261118T194901Z.json`](../sim/sense-stage/results/sense_summary_20261118T194901Z.json) at 0.955559 fF. The December mismatch deck uses a nominal 10 fF capacitor plus the latch input capacitance (2e, Q2 #391). |

### Row 2e measurements

**Proposed per-decision grade (#485).** At the committed reference of
0.825097 V, the smaller of the two signed margins must reach 161.568 mV
(6 × 26.928 mV) at every point. This uses the largest stored-zero probe-sweep
σ, fitted at sf/−40 °C from 128 mismatch draws and 10,752 decisions.
All 30 points fail on the point estimate and on both 95% σ bounds. The 28
inside-window margins span 73.6117–74.0345 mV. At fs/−40 °C the margin is
−47.1181 mV fresh and −49.3402 mV at the refresh bound. At each group's own midpoint the per-state margin would be half the
full separation. This upper bound reaches 6σ at 26 of 30 points. Both ages at fs/−40 °C and ss/−40 °C fall short even there.
[Threshold decision](row-2e-per-decision-threshold-decision-PROPOSED.md) · [Committed per-decision grade](../sim/sense-mismatch/results/row2e_grade_20261203T195415Z.json)

The sweep estimates latch dispersion. Inferring a decision error rate also
requires a bound on the change in σ at the fixed-reference operating point,
a signed offset budget and a tail model. At sf/−40 °C the nominal probe
differential fit (`probit_fit_nominal_d`) gives μ = −4.3228 mV (95% CI
−5.1376 to −3.5112 mV). At fs/−40 °C the fit gives Pearson χ² = 29.29
on 11 degrees of freedom. At the fixed reference, 12 of 15 corners saw zero
stored-zero errors in 1,536 trials apiece, an exact one-sided 95% upper bound
of 1.95e-3 at each corner. The grade reports a Wilson interval for each
observed count. Section 4 records the controls and cell variation still
outstanding. [Centred summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) · [Grade reproduction and assumptions](../sim/sense-mismatch/CORRECTION-0485-probe-sweep.md)

**Design variant `rd_w_0p84` (issue #507, 2026-12-05).** The first design
lever issue #507 scopes was written down before it was measured and is graded
with the same rule, reference and sampling: the read device `M_RD` widened
from 0.42 to 0.84 µm, nothing else changed, and nothing is adopted. It fails
at all 30 points on the point estimate and on both 95 % σ bounds. The
worst-corner σ is 27.0815 mV at sf/−40 °C (95% CI 26.0712–28.1470 mV),
0.14–0.63 mV above the baseline fit at every corner: the latch is unchanged.
The 28 inside-window margins span 71.2041–72.7470 mV and are 1.2875–2.4076 mV
below the baseline's at the same point, because the stored-zero bitline level
is the binding edge at the committed reference and the wider, off read device
droops it further (0.87–1.29 mV at baseline, 2.16–3.70 mV with the variant).
`m / 6σ` is 0.4382–0.4477. fs/−40 °C is still wrong-sign (−31.1748 mV fresh,
−33.7414 mV at the refresh bound). The stored-one `d_in` spread narrows at
every corner; at ss/−40 °C 1333 of 1536 decisions are correct against 1017.
Those trials sit at the variant's own pre-read levels (0.9201808 V and
0.8884207 V, 21–22 mV above the baseline's), so they are not at level parity
with the baseline's. The same campaign measured the selected-node read
disturb rising from 0.0606 V to 0.1118 V at most, above row 2b's 0.1 V bound
at sf/125 °C fresh. The variant's campaign, like the baseline's, declares no
negative control; its fitted mean at sf/−40 °C is −6.8825 mV (95% CI
−7.7091 to −6.0626 mV). [Variant grade](../sim/sense-mismatch/row2e-variant/results/row2e_grade_rd_w_0p84_20261205T080141Z.json) · [Pre-registration, both campaigns and the per-point table](../sim/sense-mismatch/row2e-variant/README.md)

**Separation at 10 fF.** The latch-free column study covers all 15 Q6 points
at both ages, with 64/64 simulated cases per group. The baseline misses the
−40 °C target at fs. Row 2a fails at both ages (26.7021 mV fresh and
24.4799 mV aged, against 100 mV).
Row 2b fails because none of the 32 stored-one cases at either age reaches
the timing droop. Row 2d is not passed: its aged precharge-held pre-read reading falls as low as 0.866506 V, below the floor, and this November 10 fF post-release endpoint is **ungraded**. The inferred FAIL belongs to the October 0.955559 fF run (aged 0.866505 V at `fs`/−40 °C, section 1); the fresh design-card endpoint is provisional and ungraded; its 99.5 ns
after-write readings of 0.869663–0.869714 V miss the floor at that measured instant (section 1). At ss/-40 °C the aged group has the
smallest 2a-passing separation, 147.4769 mV, with a 73.7384 mV centred
half-window. Its design-card precharge-held pre-read readings (0.955559 fF, off-pin October worker, **provisional**), 0.898944–0.899000 V against
0.9 V, are below the floor by 1000 µV or more as measured readings; the post-release endpoint of that October run **fails by inference** (the layout card reads 0.906466–0.906518 V, above the floor, and the pinned November 10 fF design-card run reads 0.8989448–0.8990004 V; table in section 1) (the 0.902289 V reading at 99.5 ns after write is above the floor at that instant). The fresh ss group passes 2a and 2b with a 156.4954 mV
separation, and its precharge-held pre-read reading is above the floor; no corner-specific bound for the aged or warm cases is established (section 1), so the post-release endpoint is not graded from it. Its own fresh stored-one level was outside the two levels
tested in the December latch run. [Cold-read grades for rows 2a, 2b and 2d](../sim/loaded-column/cold-read/results/grades_20261203T100124Z.json) · [Loaded-column results](../sim/loaded-column/results/summary_20261114T091445Z.json)

**Full-grid latch comparison under the full-separation rule (#391).** The December 2 column-attached latch run
obtained a stored-zero nominal-differential probit fit at every Q6 point
(128 mismatch draws per point, seed 20261202484). At ss/-40 °C, σ is
24.7001 mV (95% CI 23.7726–25.6771 mV). The aged latch-free separation
falls 0.7237 mV below the same-corner 6σ point estimate (same-corner
diagnostic). The largest fitted σ on the grid is 26.928 mV at sf/-40 °C
(95% CI 25.9328–27.9763 mV), giving 6σ = 161.568 mV (95% CI
155.5968–167.8578 mV). Applying that worst-corner σ to the same 147.4769 mV
separation, as the full-separation rule requires, leaves it 14.0911 mV
short, below the interval's lower endpoint. The shortfalls apply to the
simulated storage-node capacitance of 0.672741 fF (ASSUMPTION; Q1 discusses
1.106463 fF and 0.605354 fF) with the 10 fF bitline load. These comparisons use two benches. The latch adds
input capacitance to the assumed 10 fF, but the direction of the resulting
difference in separation is not established for the baseline (see the boosted
comparison in the full-separation proxy above), so the cold shortfall is a
cross-bench figure, not a bound. The stored-zero fit excludes the read-device spread on
stored ones. At fs_mm/−40 °C its Pearson χ² is 29.2857 on 11 degrees of
freedom (2.66 per degree), calling the normal offset model into question there.
Total offset is still ungraded.
The measured shortfall is part of the unmet −40 °C target. [Cold-read design work (#534)][cold-read] · [Centred-reference results](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

**Restricted-range proxy at 10 fF.** The smallest separation across all
ten RESTRICTED points and both ages is 328.8502 mV at fs/27 °C aged
(centred half-window 164.4251 mV). This corner passes 2a and 2b at
both ages. Its precharge-held pre-read readings are above the floor (minimum 0.934665 V, 34.665 mV above it) and its 99.5 ns after-write readings are at or above it. No bound for the warm post-release sample is established (section 1), so that endpoint stays open. The column study alone cannot grade 2c. Across all ten warm
points in the December fit, the largest σ is 25.1395 mV at sf/27 °C
(95% CI 24.1992–26.1298 mV). The warm 10 fF stored-'0' latch-only proxy clears numerically (328.8502 / 150.837 = 2.1802); it is not a warm pass of row 2e, because it omits the stored-'1' spread (row 2e). A physical warm pass awaits matched latch-loaded separation, stored-one
differentials and decision errors with read-device mismatch at each graded
pre-read level, both controls and a row-scoped yield report.
The 128 draws per point leave the Gaussian tail unresolved. [December stored-zero fits](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

The historical November latch-only comparison at 10 fF sampled four warm
mismatch points (tt_mm/27, fs_mm/27, ss_mm/125 and sf_mm/125 °C). The November
15 fit used 40 draws per point, seed 2026100981. Its largest σ was 19.149 mV at sf_mm/125 °C (95% CI
18.0904–20.2901 mV), giving 6σ = 114.894 mV. The November 20 campaign
used 64 draws per population, seed 20261120384, and 9,600 decisions per
corner for the fit. Each of the six replica measurements pooled 64 draws
from each of the four corners (256 per measurement), had its own 95%
Clopper–Pearson yield interval, and detected the seeded +130 mV reference
shift. The largest fitted σ was 20.186 mV at sf_mm/125 °C (95% CI
19.311–21.115 mV), giving 6σ = 121.12 mV (126.69 mV at the upper
bound). The restricted minimum is 2.72× that campaign’s 6σ. All four fits flag the goodness-of-fit test as unreliable
because of small expected counts (Pearson χ² = 41.73 on 23 degrees of
freedom at ss_mm/125 °C, p = 0.0098). Comparing the cold 147.4769 mV
separation with the warm maximum gave the historical **1.22×** (1.16×
at the CI upper bound), within the 1.236× spread among the four warm σ
estimates. The corresponding half-window comparison was 0.61×. The Q6 grid includes the unmet −40 °C target. [November 15 fit](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) · [November 20 fit](../sim/sense-mismatch/results/klt_yield_threshold_row2e_20261120T203548Z.json) · [Yield controls](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.json)

#### Reference and cold decisions

The latch-free per-group midpoints are
0.734503 V at fs/27 °C aged and 0.8252229 V at ss/-40 °C aged. The
November 0.8 V reference leaves only 98.735 mV on the limiting stored-zero
side of the restricted set, below either November 6σ. It leaves a
stored-one margin of 48.5156 mV at ss/-40 °C aged and −74.4372 mV at
fs/-40 °C aged. The December deck drives one ideal source at
`VREF_C = 0.825097` V, the midpoint of the common window of the 28
2a-passing groups (73.6121 mV common half-window). Including the two failing fs
groups gives a best common half-window of only 12.1358 mV. At the
committed reference the aged fs stored-one margin is −49.3402 mV. With the aged pre-read levels from the column study,
the latch resolved 1017/1536 stored ones correctly at ss/-40 °C
(0.8989448 V) and 253/1536 at fs/-40 °C (0.8665059 V).
**This bench also failed the row 2c negative control.**
At the committed reference, a stored zero (zero offset) was read as one in
2/1536 trials at tt/-40 °C, 1/1536 at ff/-40 °C and 2/1536 at sf/-40 °C.
Those are the only three of the 15 points with a wrong-polarity zero
decision. On each of them the zero-offset population has zero
indeterminate decisions, so the errors are wrong-sign decisions, not
unresolved ones. Recovering correct reads of both states at −40 °C is
design work under [#534][cold-read]. A full 2c grade still needs timed,
full-swing decisions at each point's achievable aged level, with the
stored-zero control repeated on that bench. The deck tests two fixed stored-one
levels across the grid. [Centred deck](../sim/sense-mismatch/sense_mismatch_centred_ref.spice) · [Decisions and reference margins](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

**Read-device spread and the voltage axis.** At fs_mm/27 °C and the 100 mV
reference offset (0.8 V), the November cell deck labels 0.90 V *during
read*. Its UIC startup suppresses the select-edge disturbance. It measured
159/160 correct stored-one decisions (1/160 errors, 6.25e-3) and 126.6020 mV standard deviation
in delivered differential. In the December operating-point run, 0.90 V
*before read* fell to a mean of 0.7371 V at sense enable. It measured
114/160 correct (46/160 errors) with a 164.8907 mV standard deviation at the
same reference offset. At 50 mV offset the corresponding standard deviations
were 121.6241 mV during read and 186.1557 mV for the imposed pre-read level.
Both cell runs cover fs_mm/27 °C only. At equality the written full-separation test
gives a centred one-sided Gaussian estimate of Φ(−3) ≈ 1.3e-3 per decision,
which assumes zero mean offset. With mean offset μ the worse state has an
effective margin of 3σ − \|μ\| under that model. The stored-zero fit at
ss/-40 °C gives μ = −3.347 mV (95% CI −4.1084 to −2.587 mV), so the
zero-mean estimate is not a bound. The observed fractions describe their respective voltage axes. Neither
sample resolves the Gaussian tail or establishes an array bit-error rate.
[November cell results](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) · [December operating-point results](../sim/sense-opstart/results/opstart_cell_summary_20261202T050617Z.json)

**Provenance.** Inventory G3 lists the November 15 and 20 mismatch runs
as cited, declared-only references. Their workers recorded `open_pdks
f6eeac7`, with `pdk_stamp_comparison = not_comparable` because the client
stamp was unavailable. The loaded-column run used the same model-library
hash (`48de7c67…`) and recorded a stamp match. Its refresh-bound row-0
job used deck SHA-256 `c2612f6e…`. Commit `942443ac` changed one
provenance comment, giving the current deck SHA-256 `4b609de4…`. The
parent commit contains the exact job input. [Deck used by the job](https://github.com/2AMLogic/sky130-gcedram/blob/4abe4cb88224851cd3def30fb943e73e1db4ed2c/sim/loaded-column/klt/lc_refresh_bound_sel0.spice)

The December centred-reference summary records
`worker_pdk_stamp_comparisons = ["match"]` for that PDK, and its netlist
SHA-256 (`74d58fa7…`) matches the committed centred deck. The December
operating-point cell report also records a worker/client stamp match.
Capacitor-family mismatch remains unconfirmed. The summary retains
`offset_yield_validated: false`. [PDK inventory, G3](../docs/pdk-requalification-inventory.md) · [Loaded-column job](../sim/loaded-column/results/klt_report_lc_refresh_bound_sel0_20261114T091445Z.json.gz) · [Operating-point cell job](../sim/sense-opstart/results/klt_report_opstart_cell_20261202T050617Z.json.gz) · [December summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

## 4. Which conditions depend on outstanding evidence

A condition marked here cannot be graded, or its threshold cannot be
finalized, until the named input exists. Until then the condition stays a
PROPOSED statement and any report against it is labelled provisional. Where a
row carries a partial-evidence note, the note is bounded to the evidence it
names and is not a grade of the row's full condition.

| Outstanding input | Conditions that depend on it | Why |
|---|---|---|
| **Four-row bitline capacitance** (#80/#88/#261) | **2a and 2b.** The extracted worst total is 0.955559 fF on `rbl_2`. The latch-free design-card column (`C_SN` = 0.672741 fF, ideal periphery, October worker `c6d73a3`) met the campaign limits in all 30 groups with staggered row ages. Only row 0 reached the nominal deadline. Minimum separation was 102.376 mV and worst stored-'1' latency was 9.145 ns, both in the aged group at `fs`/−40 °C. The layout-card variant (`crbl_ext4row_layoutcard`) also cleared 30/30 (138.397 mV, 6.505 ns at that point). Both results are **provisional** pending verification on the project pin (`open_pdks f6eeac7`, ngspice-47). The largest absolute end-of-read residual across those 30 points was **0.060185 V**, below the 0.1 V row 2b limit. Section 1 compares the sense-time excursion and residual in the same cold cases. The 10 fF baseline fails cold separation and latency at both ages (section 1). | The 10 fF baseline and 2 fF sensitivity load remain assumptions under Q4. [Extraction](../layout/gain_cell_2t_array.parasitics.summary.json) · [October column results](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json) |
| **Direct aged read at the same 0.955559 fF load** | **2b and 2c.** The November layout-card bench (`C_SN` = 0.538402 fF array wiring, corrected latch, worker `f6eeac7`) wrote through the access transistor and held for 5.03 µs. At latch enable, 10 ns after select, the absolute selected-node excursion from pre-read exceeded 0.1 V in **320/320 main cases** and reached **0.308122 V** at `sf`/27 °C. Row 2b remains ungraded on this bench. Its storage-node samples stop at enable, and its timing measurement starts at enable to measure latch decision time. Grading 2b requires the end-of-read residual and the stored-'1' time from select to a 0.1 V bitline droop. For 2c, **320/320 resolved** with correct sign, at least 0.9 V differential swing and decision within 5 ns of enable, including every stored '0'. Section 1 gives the cold latch counts at nominal 10 fF with imposed pre-read voltages. A cold write–hold–read grade remains open. | Provisional warm-grid decision result at 1.8 V. The ten 27/125 °C points cover both values, four selected row indices sharing a lumped bitline, and four of eight neighbour patterns per value. A separate comparison to an imposed pre-read level uses the operating-point sweep at the matching card and corner. The older sweeps label the during-read level. [Aged-read cases](../sim/aged-read/results/aged_points_20261118T201556Z.csv) · [Bench and coverage](../sim/aged-read/README.md) · [Operating-point sweeps](../sim/sense-opstart/README.md) |
| **Stored-'1' floor at the four-row load** | **2d.** The October design-card column's 640 warm stored-'1' cases were at or above the 0.9 V floor at the precharge-held sample (minimum 0.934665 V, aged, `fs`/27 °C), which is not the post-release pre-read sample. The minimum 99.5 ns after-write reading was 0.938086 V (fresh, `fs`/27 °C), above the floor at that instant. No warm bound for the post-release sample is established (section 1), so the pre-read endpoint stays open and row 2d is not passed for these cases. Among the 320 cold cases the corresponding minima were 0.869663 V (a 99.5 ns reading, below the floor at that measured instant, Q4) and 0.866505 V (precharge-held, aged, `fs`/−40 °C), a measured below-floor reading; the October 0.955559 fF aged post-release endpoint **fails by inference** (section 1), and the fresh design-card pre-read endpoint is provisional and ungraded. | Both aged pre-read minima occurred on row 0 at 5.029845 µs. Rows 1–3 were younger at the shared read time. Grading 2d on the macro requires its bitline extraction and real periphery. [October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) |
| **Macro bitline capacitance and periphery** | **6a–6d remain ungraded.** Each requires a reproducible bench with the extracted macro netlist, its periphery, the simulation request and per-point results on all 15 Q6 points. Report every row's write–hold–read margins (6a), complete refresh time (6c) and both mismatch decision margins (6d). For 6b, use the [single-dwell and sweep reporting rule](#retention-reporting-for-row-6b) below. | The 2-, 4- and 8-row wiring extractions omit macro periphery. The ideal-driver runs and the 10 fF cross-bench offset proxy cannot supply these grades. Row 3b's foreground stall and row 3c's overhead also depend on the macro bitline load through the row-refresh time. |
| **Offset statistics at nominal 10 fF** (#81/#249/#384/#484) | **2e.** The minimum separation over ten warm column points at the sampled row ages (328.8502 mV) exceeds 6σ from the worst of four November stage fits (114.894 mV). That historical Q2 proxy clears. Against the December stored-zero fit over all ten warm points it also clears (328.8502 / 150.837 = 2.1802). Both are stored-'0' latch-only comparisons, not a row 2e pass. A physical pass awaits matched latch-loaded separation, stored-one decisions and spread with read-device mismatch at each graded pre-read level, both controls and a row-scoped yield report. Across those four points the alternative `probit_fit_din` reaches σ = 19.6296 mV and 6σ = 117.778 mV, also below the warm minimum. With the December 15-corner centred-reference fit the Q6 proxy **fails** by 14.0911 mV (147.4769 vs 161.568 mV). See row 2e and section 1 for sample counts, intervals and the per-state interpretation. **6d** awaits mismatch Monte Carlo at extracted-macro load. | The separate November cell study covers fs_mm/27 °C. The #384 yield report pooled 64 draws per corner across four corners (worst fitted σ = 20.19 mV). The worst-corner tail and array yield remain unvalidated. [November stage fit](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) · [November cell study](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) · [December centred-reference fit](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) |
| **Total offset and reference-generator offset at the applicable load** | 2e, 6d, indirectly 2a | All 15 Q6 points have a December stored-zero latch fit at the assumed 10 fF load. The December campaign lacks a seeded-degradation run and a `klt yield` report with a sample-size verdict and Clopper–Pearson yield bound. At the committed reference its stored-zero control returned a one in 2/1536, 1/1536 and 2/1536 trials at tt, ff and sf respectively, all at −40 °C. The summary records `row_2e_graded: false`. A total-offset comparison still needs the stored-one read-device spread and the physical reference generator's offset. The December deck simulates an ideal 0.825097 V source. The stored-zero sweep fits σ near 0.90 V input common mode. The fixed reference puts the nominal stored-zero common mode at 0.8625 V, where the trials measure decision probability. At the 0.8989448 V pre-read level, stored-one P(correct) is 0.662 at ss/−40 °C, 0.385 at fs/−40 °C and 0.756 at fs/27 °C. At 0.8665059 V it falls to 0.165 at fs/−40 °C. A sense-stage bench already uses the four-row extracted 0.955559 fF load. Mismatch characterization at the applicable extracted macro load remains outstanding (extension of #81, `offset_yield_validated: false`). [Four-row sense-stage bench](../sim/sense-stage/sense_stage_crbl_ext4row_p244_l293.spice) |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | Items 2 and 6 use the 15-point grid under Q6. The −40 °C target remains unmet (#534); range ratification is tracked in #385 |
| **Chipalooza Challenge #4 rules** (`https://opencircuitdesign.com/chipalooza/rules-4.html` is published — Rule 2: "The official start date for the Chipalooza Challenge #4 is Monday, November 9, 2026." — checked and fetched 2026-11-23, HTTP 200; see [`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md)) | **4a, 4b (command set, mode, SCK limit)**: not defined on the page (`SPI` and `SCK` do not appear on `rules-4.html`, fetched 2026-11-23; Rule 7 lists "Up to 24 digital controls (inputs) and 12 digital test signals (outputs) as needed", and Rule 20 states "The slot size and I/O configuration (TBD) will be specified in the harness repository"). **5a, 5b (which deck counts as full)**: not defined on the page (`rules-4.html`, fetched 2026-11-23, states in Rule 16 "Sign-off data is required (i.e., final DRC and LVS results)." and in Rule 18 "Every design should follow the repository template (once it has been made available)." and "The repository template will contain scripts for running basic sign-off verification"; `ERC` and which DRC/LVS rule deck or coverage threshold counts as full are not named on the page). **6 as a whole (supply and corner definitions the harness uses)**: defined on the page (fetched 2026-11-23) — nominal supplies in Rule 7 ("Supply voltages at 1.8V (digital) and 3.3V (analog)") and the corner-verification requirement and 110 °C ceiling in Rule 19 ("Post-layout designs must be verified over PVT corners for commercial spec (maximum 110°C is acceptable; a wider spec is obviously preferred)."); not defined on the page — any supply tolerance band (Rule 7 states nominal values only, with no +/- percentage or min/max rails), an enumerated process/temperature corner list or lower temperature bound (Rule 19 names only the 110 °C upper acceptability ceiling), and slot size / I/O configuration or test specifics in Rules 20 and 27 ("The slot size and I/O configuration (TBD) will be specified in the harness repository", "There will be updates regarding specifics of layout and test which have yet to be determined"). Whether the harness repository referenced by Rule 20 exists or defines any TBD item was not checked | SPI, sign-off deck and unenumerated PVT/supply details here remain assumed from earlier rounds' rules or repo proposals where `rules-4.html` (fetched 2026-11-23) leaves them unstated or TBD (the repo's proposed 125 C ceiling is hotter than Rule 19's 110 °C acceptability ceiling; no item's grading, pass threshold or Q7 ruling changes). This record makes no rules-compliance claim |
| **Storage-node capacitance and refresh margin** | 6b; also the refresh-bound sense levels of 2a and 2e | The 2a summary, and so the row 2e margins, use 0.672741 fF, the value PROPOSED in [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md) (not ratified). The ratified 5.03 µs interval uses the 1.106463 fF assumption. The regenerated single-cell extraction gives 0.672741 fF and 1.22× modelled dwell assuming 0.9 V of usable swing. Under the reducer's 0.6668–0.7168 V bracket the same model gives conditional cross-bench estimates of 4.5317–4.8715 µs (single cell) and 3.6267–4.1136 µs (16 array capacitances), below 5.03 µs; the macro dwell is unmeasured. At the 5.03 µs interval the isolated read resolves. In the closed loop six cycle-1 sense errors write a zero back into a stored-one row at `sf`/125 °C. Section 1 gives the observed write-to-hold loss and the cross-bench calculation that reports `violated`. The written cell's usable swing still needs a matched measurement. Q1 and extracted-macro closure remain open. |
| **`N_rows` and the real `t_row_refresh_op`** | 3b, 3c, 6c | Row 3c's arithmetic overhead envelope spans 4 to 1,024 rows as an ASSUMPTION. Row 3b's request-to-accept wait depends on the number of rows refreshed back-to-back and the duration of each refresh. The committed example assumes 32 rows and 34 cycles per row refresh. To run the [scheduler](../digital/refresh-scheduler/refresh_sched.v), `N_ROWS × T_ROW + T_ACC + GUARD ≤ INTERVAL` must hold. This admits at most `floor((INTERVAL − T_ACC − GUARD) / T_ROW)` rows, or 146 at `INTERVAL` = 5,029, `T_ROW` = `T_ACC` = 34 and `GUARD` = 2. Each configuration still has to meet row 3a's refresh deadline and demonstrate foreground service in row 3b. Row 3c uses the maximum complete successful refresh on its applicable grid (section 3). Row 6c requires extracted timings over all 15 Q6 points. Both grades require the macro row count and the [restore decision](#restore-criterion-for-rows-3c-and-6c) below. |
| **Centred mismatch campaign controls and systematic offset** | 2e and, at extracted macro load, 6d | The centred campaign declares no mismatch-disabled control, no seeded-defect control and no row-scoped `klt yield` record, so deck or fit asymmetry could contribute to the inferred mean offset. The stored-'0' probit fit against the nominal probe differential (`probit_fit_nominal_d`) gives a mean of -4.3228 mV and a sigma of 26.928 mV at sf/-40 C. Across the grid its mean ranges from -4.32 to +4.15 mV and its 95 % interval excludes zero at 13 of 15 corners. Before either row can pass, the mismatch-disabled control must establish the deterministic baseline and a predeclared seeded defect must be detected. The matching row-scoped `klt yield` report must give the yield confidence bound, sample-size verdict and sigma-to-spec or Cpk at the stated limit. The pooled November #384 report cannot validate the December fits. The per-decision grade uses dispersion alone. The #466 record and its two keys must decide whether to budget the mean as `m >= 6 sigma + abs(mu)` or in a companion row, following sky130-comparator DR-007. |
| **Gain-cell dispersion at the refresh bound** | 2a, 2e | The loaded-column bench writes and ages 16 patterns and reads each of four selected rows. The refresh-bound margins use the minimum stored-'0' and maximum stored-'1' bitline sense voltages across those 64 cases per corner. At fs/-40 C the stored-'1' pre-read node spans 0.8665059–0.8665560 V. The maximum stored-'1' bitline sense voltage is 0.8744372 V, giving a margin of 0.825097 V − 0.8744372 V = −49.3402 mV. The separate centred mismatch trials impose 0.8989448 V and 0.8665059 V as their two stored-'1' pre-read levels at every corner. The column bench uses one nominal `C_SN` of 0.672741 fF. Its pattern extrema leave the cell-to-cell contributions of write-device leakage and storage capacitance unquantified. The row 2e latch sigma excludes both sources of variation. This limitation also applies to the grade's `unresolved_tail.not_in_sigma` disclosure. [Loaded-column summary](../sim/loaded-column/results/summary_20261114T091445Z.json) · [Centred mismatch summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) |
| **A sense cell design** (sizes are first pass) | 2a to 2e on the real cell | Sense-stage topology and sizes are an ASSUMPTION |

### Write–hold–read coverage for rows 2a–2d and 6a

The implemented number of cells per bitline is an outstanding design input.
Record that depth for the column being graded. At each Q6 point, select
each row in turn and test both stored states. The proposed macro campaign
uses the neighbour patterns below plus a seeded random sample. Exhaustive
enumeration is 2^(N−1) patterns per selected row and is unreachable at macro
depth. One committed four-row case shows V(rbl) at sense falling with the count of
unselected stored ones (0.8947530 → 0.8947460 V for 0 → 3 ones). **The
uniform patterns do not bound the sense voltage in general.** In the November
column CSV (`run_id` 20261114T091445Z), `tt`, 125 °C, fresh, selected row 2
storing zero, the uniform neighbour patterns `000` and `111` give 0.8990220 V
and 0.8990339 V. Mixed patterns `100` and `011` give 0.8990188 V and
0.8990359 V, outside both ends. Grouping the 240 groups of eight patterns by
corner, temperature, age, selected row and stored value finds **six** whose
sense voltage lies outside the uniform endpoints (`ff`/27 °C fresh row 1 storing
zero; `fs`/27 °C fresh rows 1 and 2 storing one; `tt`/125 °C fresh rows 0, 1 and 2
storing zero). The excursions are small (at most about 3.2 µV past an endpoint in these
groups), but they show that the all-'0' and all-'1' extremes do not bound the
sense voltage, so the sampled set still needs validation at macro depth under
Q9. [November column CSV](../sim/loaded-column/results/loaded_column_results.csv)
Position independence is not shown by the October data: aged `fs`/−40 °C with
only the selected bit set gives 0.792370 V (row 0) and 0.792244 V (row 3) at
sense time, but the rows' ages differ (5.029845 versus 4.954845 µs). The
extremes also do not bound every graded quantity: at fresh `ff`/125 °C,
selected row 0 storing one, the largest absolute unselected-node disturb is
13.47 mV at the two uniform neighbour patterns and 17.49 mV at pattern `001`
(which the set below includes). Test all unselected rows at '0', all at '1', and each single-'1' and
single-'0' neighbour pattern. Record the seed and size of the additional
random sample. The four-row run enumerates all eight neighbour patterns per
selected state. At macro depth, report the margins observed for rows 2a–2d
and 6a as sampled results. Row 2a's all-pattern requirement remains open
unless an analysis shows that these patterns bound each graded quantity
(including position effects at equal row age and worst-case disturb), or
Q9(b) accepts the sampled campaign for macro grading.

Write through the implemented write path with the sense latch connected to
the bitline throughout. Time each selected row from the end of its own
write to read select. The end of a write is the instant the row's write
wordline completes its fall. This edge governs every row's age in this record,
including row 6b. Run each case at the earliest supported read after
the write (record the fresh dwell) and again at 5.03 µs. For those same
cases, measure separation at sense time, droop latency from select,
end-of-read disturb and latch sign, swing and decision time. For 2d,
capture the selected stored-one node after its own write (record the sample
time and the row's wordline fall time) and again after precharge release,
immediately before read select (not the precharge-held instant before
release). Grade the post-release sample against 0.9 V. Report the measured
post-write voltage and dwell for each row. Its macro grade remains pending
until Q9(a) defines the timing and a matching measurement exists.
If Q9(a) selects 50 ns after the row's own wordline fall, a fresh read that
starts earlier (the committed control selects after 5 ns) disturbs the node
before that endpoint. Pair each such fresh read with a companion write-and-hold trace: same
netlist, point, row, stored pattern, neighbour ages and write timing,
differing only in that read select is deferred past the 50 ns sample, with the
sense path otherwise identical. Take the 50 ns sample from the companion and
grade it against 0.9 V. Take the post-release pre-read sample, and the
separation, latch and disturb measurements, from the early-read case. Without
a companion the 50 ns endpoint would remain ungraded for those early reads.

The grade for the integrated path remains open. A latch replay with
imposed pre-read voltages, including the boosted run in section 9,
supplies latch-decision evidence at those voltages. Row 6a requires this
campaign on the extracted macro with its implemented periphery.

### Retention reporting for row 6b

Read back both states at exactly 5.03 µs from each selected row's own write
at every required Q6 point, using the row and pattern coverage of 6a. Read
errors at that dwell fail 6b. At `sf`/125 °C, sweep through the deadline
and beyond. Report the last tested passing dwell before the first observed
failure and the first failing dwell, and list every tested dwell. Explicitly
state any missing bracket endpoint. A sweep can miss a failure between
sampled dwells, so a passing sweep supports no continuous lower bound on the
first-failure dwell unless the evidence covers the gaps (for example a
justified monotonic margin for every case). Otherwise report the longest
tested passing dwell as a tested point only. Keep repeated-refresh readback
results with the macro evidence.

Repeated-refresh closure (rows 6b and 6c) uses a finite campaign: **10
refresh cycles per row at 5.03 µs, rows refreshed in order 0 to 3 (then in
index order for the implemented row count)**, as in the
[closed-loop bench](../sim/closed-loop-refresh/README.md). Check every read
and every restore in that sequence and **fail closure at the first
corruption**, including a zero sensed from a stored-one row and written
back. Isolated-read success does not substitute: at `sf`/125 °C and 5.03 µs
the isolated reads resolved 32/32, while 6 of 32 closed-loop cases sensed
zero on cycle one and wrote it back into a stored-one row.

### Restore criterion for rows 3c and 6c

Before grading, the decision record in section 6 must fix the reference
write, both state limits and the post-release sampling instant for the
macro. Choose the criterion before evaluating overhead. The 50% ceiling
and the 5.03 µs deadline remain in force. The numerical overhead grade
awaits that decision and complete macro timings. A wrong read or a restore
failure under the chosen criterion fails refresh closure.

For the November four-row sensitivity run, the same-corner reference
`SN_ref` comes from a 20 ns write-wordline pulse with the storage node
initialized to 0 V and the write bitline driven at 1.8 V. The bench checks
the latch differential immediately before write-back (≤ −0.9 V for a
stored one, ≥ +0.9 V for a stored zero). It samples the storage node 2 ns
after releasing the latch, write-bitline connection and read wordline. A
correctly read one must reach the trial fraction of `SN_ref` and a correctly
read zero must be at or below 50 mV. The operation timing runs from the start
of precharge through release. [Bench definitions](../sim/refresh-op/README.md#restore-criterion-and-definitions-all-assumption) ·
[Sampling timing](../sim/refresh-op/gen_refresh_op.py)

At the 10 ns sense setting, the worst complete times across the ten warm
points are 19, 22 and 27 ns at 90%, 95% and 98% restore, respectively. For
the same illustrative 128 rows at 5.03 µs, the resulting overheads are
48.35%, 55.98% and 68.71%. The bench uses 95% for its headline result.
The range spans the 50% ceiling, so the choice of restore fraction can
change the verdict. No committed document gives an independent design basis
for any of the three fractions; the bench's 95% headline is an ASSUMPTION.
This record therefore does not choose one. The choice is routed for an
explicit operator decision (Q8, [#578](https://github.com/2AMLogic/sky130-gcedram/issues/578)),
and rows 3c and 6c are **ungraded** until it is ruled. [Measured timings](../sim/refresh-op/results/refresh_op_summary_20261120T024342Z.json)

## 5. Overlap with issue #74

#74 (refresh scheduler behavioral model) owns the *scheduler-level deadline
invariant* "no row's time-since-last-write exceeds `refresh_interval`".
Condition 3a only *grades* that invariant at the ratified 5.03 us; it adds no
new refresh model, and the invariant's definition and mutation check live with
#74's testbench. The rows that go beyond #74 are 3b (measured foreground stall, reported with the pending request accounted for; no numeric bound), 3c
(overhead limit), 4b (SPI overlap) and 6c (extracted timing).

## 6. Ratification path (the only route to RATIFIED)

Nothing in this file becomes a specification by any other route. This PR does
not ratify, and no agent, label or merge changes the status line above.

1. A decision record (this file, or a successor that cites it) is reviewed by
   the `ee-key` (`ratification/ee-key/`) and the `market-key`
   (`ratification/market-key/`) independently.
2. `ee-key`: accept or reject each threshold and the evidence basis for it;
   rule on every ASSUMPTION (keep, replace, or demand evidence); confirm that
   no threshold was fitted to a result (section 1).
3. `market-key`: accept or reject the claim consequences, in particular that
   the macro is a dynamic gain-cell memory with a refresh requirement, is
   not full-range, and is not a drop-in replacement for SRAM.
4. Both keys sign, the outcome is recorded in `spec/` and the status line is
   flipped. Until then conditions stay PROPOSED and results against them are
   reported as provisional.
5. After ratification, a threshold change is a new decision record with its
   own two-key pass. A failing result is reported as failing.

## 7. Operator questions and rulings

Q2–Q7 were filed with ranked options in #391–#396. The 2026-11-23
operator rulings on Q2 through Q6 are recorded below. PR #424 carries
the Q7 reporting change. Q1's refresh budget remains with the operator
in #208 and PR #223.
Q8 (the restore criterion for rows 3c and 6c) is open in #578. Q9 (row 2d
sampling rule, macro pattern coverage) is open.

- **Q1. Refresh margin versus the extracted `C_SN`.** The ratified 5.03 us
  interval is half of 10.06 us, which rests on the ASSUMED 1.106463 fF. The
  original question used the August single-cell extraction (1.09× modelled
  dwell). The October extraction gives 1.22× under the same model. Section 1
  records both estimates and the isolated and closed-loop reads at 5.03 µs.
  Should the macro keep that interval or use a re-derived, re-ratified one?
  Under the reducer's 0.6668–0.7168 V usable-swing bracket the conditional
  cross-bench estimates fall below 5.03 µs (4.5317–4.8715 µs single-cell,
  3.6267–4.1136 µs over the 16 array capacitances); the actual macro dwell is
  unmeasured.
  Row 6b tests 5.03 µs pending that decision. *With the operator: #208, PR #223.*
- **Q2. Offset yield target (resolved 2026-11-23).** The operator retained
  the 2026-10-09 placeholder. The rule in force compares the smallest
  passing full row 2a separation with 6 × input-referred offset σ. At
  equality, a centred reference gives a geometric margin of 3σ per state
  and, assuming zero mean offset, a Gaussian one-sided error estimate of
  about 1.3e-3. With mean offset μ the worse state has an effective margin
  of 3σ − \|μ\| under that model (ss/-40 °C stored-zero fit: μ = −3.347 mV,
  95% CI −4.1084 to −2.587 mV). The operator set no array
  yield or bit-error target. Q2 retains the pre-existing margin to avoid
  choosing a threshold after observing the results.
  The gf180-sram decision reports Cpk, sigma-to-spec and an exact empirical
  yield lower bound. Here the 6σ comparison answers only whether the
  measured separation clears the original design margin. [gf180-sram yield decision](https://github.com/2AMLogic/gf180-sram/blob/41f5f337d7548373e1792aa8b64db2c4ccfe5a2b/spec/target-yield-decision.md) · [November 23 ruling #391](https://github.com/2AMLogic/sky130-gcedram/issues/391)
  On December 1 the operator directed a separate proposal for a 6σ margin
  per decision at one committed centred reference (12σ full separation
  when centred). Adopting that threshold requires its own two-key
  ratification under section 6. [December 1 direction #466](https://github.com/2AMLogic/sky130-gcedram/issues/466) · [Proposed threshold decision](row-2e-per-decision-threshold-decision-PROPOSED.md)
  The December 2 provisional grade (#485) finds all 30 corner/age points
  below the proposed threshold. Inside the window the margins reach 0.456
  to 0.458 of the required 161.568 mV. At fs/−40 °C they are negative.
  The December 3 ruling (`r24-gcedram-cold`) retains −40 °C as the target.
  Issues #507 and #534 track the sense-path and cold-read design work.
  [Per-decision grade](../sim/sense-mismatch/results/row2e_grade_20261203T195415Z.json)
- **Q3. Foreground latency bound and overhead limit. RESOLVED by operator
  ruling 2026-11-23 (option a, [#392](https://github.com/2AMLogic/sky130-gcedram/issues/392)).** Row 3c stays at the 50 % ASSUMPTION
  ceiling. Row 3b is graded as *report the measured bound*: zero starved
  refreshes plus the measured worst-case stall (`max_stall` in
  `digital/refresh-scheduler/`, see #74), defined as the maximum
  request-to-accept wait over every issued request per scenario, with the
  request outstanding at the end of the run drained and counted, or reported as
  a lower bound and the run failed as INCOMPLETE (an accepted-only maximum can
  omit the longest wait). A numeric latency bound is
  **deferred, not dropped**: it is revisitable once `N_rows`,
  `t_row_refresh_op`, an operating clock and a traffic model exist. Q1 (#208)
  may move the refresh interval and with it the overhead (#59). This ruling
  does not ratify this record. The macro has no published foreground latency
  bound, operating clock or maximum SPI SCK. The 1 ns scheduler time base
  cannot establish those interface ratings.

  The density criterion in #100 is drawn cell area ≤ 2.070 µm² (the sky130
  6T SRAM comparator). The baseline cell is 2.793× that area. Compact
  variant `v2` reaches 0.676× at cell pitch and 1.37× per bit in its 4×4
  array with a tap ring. Neither establishes a macro density gain at the
  50% overhead ceiling in rows 3c and 6c. [Density measurements](density-vs-sram.md)
- **Q4. Whether the 0.1 V, 10 fF, 10 ns, 0.9 V and 5 ns values stay as
  placeholders** or are replaced once #80 and #81 land. This record carries
  them forward only so something is gradable now.
  **Answered 2026-11-23 ([#393](https://github.com/2AMLogic/sky130-gcedram/issues/393)): keep.** Operator ruling, option `a`: every
  placeholder stays exactly as written and results are graded against them,
  reporting pass or fail. The extracted 0.955559 fF `C_RBL` is evidence beside
  the 10 fF basis, not a threshold change; re-deriving thresholds at it
  remains a two-key ratification matter (section 1 rule). At fs/−40 °C the aged
  10 fF baseline reaches only 24.4799 mV against the 0.1 V threshold.
  Recovering the missing margin is design work under [#534][cold-read].
- **Q5. What counts as a "full" DRC/LVS pass** (rows 5a, 5b) while the
  rule deck is partial. **Ruled 2026-11-23, option `a`:** "Keep the current
  rule: coverage reported beside every result; partial-deck clean is
  informal; 5a/5b pass only over a stated-coverage deck". Source: issue [#394](https://github.com/2AMLogic/sky130-gcedram/issues/394),
  operator ruling from the attended `/fleet:decide` session, round
  `20261121-r19`, `r19-q291`. This is an operator ruling, not an
  `ee-key`/`market-key` ratification, so the status of this record stays
  PROPOSED, NOT RATIFIED. A partial-deck clean is never reported as "passing
  5a/5b", and a full-deck pass needs a deck whose coverage is stated. The
  ruling does not define which deck is "full": that stays open (section 4,
  Chipalooza #4 row), and no deck is named here. Rows
  5a and 5b keep their current pass conditions. Row 5b inherits row 5a's
  stated-coverage requirement; this record states no coverage for it (the
  committed LVS result has no `coverage` key). The Chipalooza #4 dependency
  (the Chipalooza #4 row of section 4) stays open: the ruling does not adopt that
  harness's deck.
- **Q6. Fallback if the restricted range is not ratified.** Should items 2 and
  6 then be graded against the full 15-point grid, where the 10 fF baseline
  fails at fs/-40 C?
  **RULED 2026-11-23, option a** (issue [#395](https://github.com/2AMLogic/sky130-gcedram/issues/395), operator decision r19-q292):
  grade on the full 15-point grid and report the fs/-40 C failures as
  failures. No threshold, corner set or waiver changes; the ruling only fixes
  the fallback grading rule. Options b (re-open the range) and c (grade on the
  restricted set regardless) were rejected. This record stays PROPOSED and NOT
  RATIFIED, and ratifying the range remains with #385. See
  [`macro-pass-conditions-q6-fallback-decision.md`](macro-pass-conditions-q6-fallback-decision.md).
  **2026-12-03 operator ruling (`r24-gcedram-cold`, option 1).** Keep
  −40 °C as the target. Its status is **not met**. The operator assigned the
  cold-read failures to design work without granting a waiver or relaxing
  the operating range. [Ruling and cold-read recovery (#534)][cold-read]
- **Q7. Supply.** All committed grids are `VDD` = 1.8 V only. Is a supply
  tolerance band required before item 6 is graded? The operator chose 1.8 V
  only, with supply coverage stated beside each graded result (PR #424).
  Any resulting operating claim is limited to that single supply point.
  Supply tolerance remains unspecified.
  [Q7 ruling, #396](https://github.com/2AMLogic/sky130-gcedram/issues/396)

- **Q8. Restore criterion for rows 3c and 6c.** Which fraction of the
  reference written level (90%, 95% or 98%) counts as a restored stored one?
  The retention-derived minimum is requested alongside the preference: a
  restored one must survive one refresh interval, so the restored level must
  satisfy `V_restore >= V_min-resolvable + droop`, with the measured
  0.273669 V droop at `sf`/125 °C (the operator's choice is checked against
  that floor, not made as a bare preference).
  The committed 10 ns-sense timings (ten warm points at 27/125 °C only; no
  −40 °C refresh timing is committed) give 48.35%, 55.98% and 68.71% overhead
  at 128 rows and 5.03 µs, so the choice changes the verdict against the 50%
  ceiling (section 4, "Restore criterion for rows 3c and 6c"). Open.
  [Decision, #578](https://github.com/2AMLogic/sky130-gcedram/issues/578)

- **Q9. Row 2d sampling rule and macro pattern coverage.** (a) Adopt a
  fixed 50 ns dwell after each row’s own write-wordline fall, derive a settling
  criterion from the write path, or accept measurements at each bench’s
  stated dwell? The macro post-write grade awaits this ruling. Section 1
  records the 99.5 ns misses at the measured dwells. The companion trace in
  section 4 applies if the 50 ns option is chosen. (b) Read row 2a's "all stored-pattern combinations" at
  macro depth as the sampled set in section 4, or require evidence that the
  set bounds every graded quantity? Neither is ruled. Open; no issue number
  is assigned in this record.

**Next step once the operator has answered.** This record then goes to the
`ee-key` and `market-key` reviews per section 6. That two-key pass is not run
by the update that added these links (issue #386): it follows the operator's
answers, Q1 included.

[cold-read]: https://github.com/2AMLogic/sky130-gcedram/issues/534

## 8. What this record does not do

- It does not edit `retention-refresh-budget.md` or any other ratified file,
  nor `operating-range-decision-PROPOSED.md`.
- Results here are provisional grades on the stated load, card and grid.
  Macro-level sign-off follows section 6.
- It does not claim any row is met at the macro level. A partial-evidence
  note on a row (for example row 2e) applies only to the evidence it names and
  is not a grade of the row's full condition; macro sign-off still requires
  both keys under section 6.
- It does not describe the macro as an SRAM replacement. A gain cell is
  dynamic: retention and refresh are the centerpiece, not a footnote.
- It uses public sources only: the shipped sky130 models, the committed
  netlists and write-ups in this repo, and the public Chipalooza pages cited
  in `docs/chipalooza/challenge-4-proposal.md`.

## 9. Cold-read design recovery: evidence with the proposed write-wordline boost (issue #534, 2026-12-03)

Operator ruling 2026-12-03 (attended `/fleet:decide` round 20261203-r24,
question r24-gcedram-cold, option 1): keep -40 C as the target and treat the
cold read failures as design work. **The spec states -40 C as not met; it is
neither waived nor relaxed.** Nothing in this section changes a threshold, a
corner set or a status line. It records, beside the rows of section 3, what
the committed design experiment shows, so the rows can cite it. Conditions on
every number below, stated once: **`VDD` = 1.8 V only (supply tolerance not
studied); the selected row's write wordline is boosted to 2.0 V (`vwl_2p0`, a
PROPOSED variant that is NOT adopted); the read-bitline load is the 10 fF
schematic ASSUMPTION; there is no extracted-load evidence for this variant
(row 6a stays ungraded); ideal drivers and precharge; global corners, no
mismatch.** The 2.0 V write-gate stress has no public reliability basis, and
the boosted-write results are model extrapolations outside the documented
`V_GS` 0..1.95 V validity range. The 30/30 sampled-group results below carry the
same row-age qualification as the baseline column benches: in the
`refresh_bound` group the selected rows 0–3 were aged 5.029845, 5.004845,
4.979845 and 4.954845 µs respectively, so no row reached the nominal
5.03 µs bound.

| Row | With the boost (conditional, not adopted) | Without it (baseline) |
|---|---|---|
| 2a | pass, 30/30 groups: minimum separation 432.3 mV (sf/125 C fresh); with the real latch loaded, >= 419.2 mV at the enable instant | fs/-40 C fails: 26.7 / 24.5 mV |
| 2b | pass, 30/30: maximum stored-'1' latency 1.24 ns, maximum read disturb 59.0 mV (sampled 24.5 ns after select) | fs/-40 C: 32/32 stored-'1' cases never reach the droop |
| 2c | Latch-decision replay passed at the supplied pre-read levels, with 1,920/1,920 correct decisions in 30 groups. For stored '0' and '1', respectively, the minimum input magnitudes were 74.2 and 341 mV and the maximum decision times were 0.315 and 0.117 ns. The stored-zero control passed in all 30 groups. | The [December stored-zero control](#reference-and-cold-decisions) failed at three cold corners. Integrated write–hold–read remains open. |
| 2d | precharge-held pre-read reading above the floor, 30/30: minimum 1.0269 V (fs/-40 C, refresh bound); post-write 99.5 ns readings at or above the floor; the post-release endpoint stays open (no matching sample or justified bound on the boosted grid, section 1) | **Baseline pre-read endpoint: fresh design card provisional and ungraded (0.8697 V); October 0.955559 fF aged cold design card FAILS by inference:** fs/-40 C aged precharge-held reading 0.8665 V (33 495 µV below the floor, preserved as measured; the 0.8697 V 99.5 ns after-write reading misses the floor at that measured instant; the 50 ns rule is a Q9 option); ss/-40 C aged design-card precharge-held reading 0.8989 V (October off-pin 0.955559 fF run, provisional; the pinned November 10 fF run reads 0.8989448 V): 1000 µV or more below 0.9 V, preserved as measured (the October 0.955559 fF readings FAIL by inference; the November 10 fF readings are not graded); the layout card reads 0.9065 V, above the floor |
| 2e | **Boosted mismatch ungraded.** The row specifies the smallest passing bitline separation (2a) versus six offset sigmas. The minimum boosted latch-free separation is 432.3 mV. | #507's first lever, the read-device sizing variant `rd_w_0p84` (not adopted), fails at all 30 points, 1.29–2.41 mV below the baseline margin at every inside-window point. The boosted variant's own mismatch campaign has not been run. |

For #507's per-decision diagnostic, the 30 boosted groups have latch-free
stored-zero minima of 73.61–74.02 mV (`V0_min − 0.825097 V`). With the
latch attached, group minima of stored-zero `V(rbl) − V(ref)` at enable
span 74.19–94.02 mV. The 161.6 mV comparison is six times the baseline
worst-corner offset sigma of 26.93 mV. The boosted path needs its own offset
characterization. [Baseline offset evidence](../sim/sense-mismatch/README.md)

Row 2d applies the absolute 0.9 V floor after write and just before read
following precharge release. The comparable post-write grade awaits Q9(a). At sf/125 °C the minimum headroom to that floor at the 99.5 ns
after-write reading is 0.3232 V in the
baseline and 0.4835 V with the boost. A voltage-floor pass supplies no
independent validation of the retention model’s assumed 0.9 V allowable
decay from a 1.8 V write. [Retention derivation](../sim/retention/README.md)

Runs (ngspice-47, open_pdks `f6eeac7`, worker PDK stamp `match` on every
unit): rows 2a, 2b, 2d
[`sim/loaded-column/cold-read/results/grades_20261203T100915Z.json`](../sim/loaded-column/cold-read/results/grades_20261203T100915Z.json)
(run `20261203T100915Z`); row 2c
[`sim/sense-stage/cold-latch/results/grades_2c_20261203T122309Z.json`](../sim/sense-stage/cold-latch/results/grades_2c_20261203T122309Z.json)
(run `20261203T122309Z`). The physical limit, the separate 2.0 V write-gate
stress assessment and the area/power estimate of the boost are the operator
finding
[`sim/loaded-column/cold-read/COLD_READ_FINDING.md`](../sim/loaded-column/cold-read/COLD_READ_FINDING.md).

**The −40 °C target remains unmet.** The proposed boost clears the sampled
column checks for 2a and 2b, and its precharge-held 2d reading is above the floor;
the post-release endpoint stays open until a matching sample or justified bound exists (section 1). The boosted 99.5 ns readings document the sampled dwells. Q9(a) remains open for the macro post-write grade. For 2c, the replay deck grounds the write
gates and initializes all four storage nodes from the separate column run.
Its latch-decision pass applies to those supplied levels. The integrated
write–hold–read grade remains open, including a full 5.03 µs hold from
each row's own write for all four rows. The boost has unresolved 2.0 V gate
stress, no extracted-load result and no mismatch grade for 2e.
[Latch replay deck](../sim/sense-stage/cold-latch/klt/latch_fs_m40.spice)

The cost estimate assumes the same 5.859/14.788 µm NMOS/PMOS driver on both rails.
The 1 ns loaded-edge target is not met by this geometry: the cited driver check measured 10–90% rises of 1.101 ns at 1.8 V and 0.943 ns at 2.0 V at `ss`/−40 °C, so the reuse assumption carries a measured baseline miss at 1.8 V. For 4 × 1024 the estimate includes 11.9–87.1 µm² per row for the level shifter,
2863 µm² for the shared reservoir at 0.1 V ripple and 30.2 µm² for the flying
capacitor. Switching adds 0.919 pJ per write before conversion loss, which is
0.183 µW per row at one write per 5.03 µs. The incremental switching power drawn from
the 1.8 V supply is `(E_boost / η − E_baseline) / T`, with E_boost = 4.638634 pJ and
E_baseline = 3.719177 pJ per write ([rail-cost result](../sim/loaded-column/cold-read/rail-cost/rail_cost.py))
and T = 5.03 µs. At η = 0.8 it is (5.798293 − 3.719177) pJ / 5.03 µs = 0.413 µW per row;
at η = 0.5 it is (9.277268 − 3.719177) pJ / 5.03 µs = 1.105 µW per row. These are the
0.413–1.105 µW per row at assumed pump efficiencies of 80% to 50%,
at refresh-only activity. The efficiency η is an ASSUMPTION; the η-free difference is
the 0.183 µW above. At 1024 rows the 4.91 ns
row slot is shorter than the 20 ns write pulse.
