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
  recorded in the row itself and in section 4. The later #384 yield campaign
  is committed too
  ([`klt_yield_report_row2e_20261120T203548Z.txt`](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.txt),
  64 draws per corner, 4 corners; worst fitted sigma 20.19 mV at `sf_mm`/125 C,
  [`sim/sense-mismatch/README.md`](../sim/sense-mismatch/README.md)). It pools
  samples across corners, so it does not establish a worst-corner six-sigma
  tail. Q2 retains the full-separation proxy (#391, PR #429).

### Cold-read target and evidence, 2026-12-03

**The −40 °C read target is not met.** The operator retained −40 °C as the
target and assigned recovery to [design issue #534](https://github.com/2AMLogic/sky130-gcedram/issues/534).
The failures below remain on the 15-point grading grid for items 2 and 6.
The 27/125 °C subset cannot establish a cold pass or waive the target.
[Operator ruling on #397](https://github.com/2AMLogic/sky130-gcedram/pull/397#issuecomment-7370929032)

At `fs`/−40 °C, row 2a requires at least 100 mV of separation and row 2b
allows at most 10 ns for a stored '1' to reach the 100 mV droop. Values in
each pair are **fresh / aged to the refresh bound**, at 1.8 V with ideal
periphery. The two 10 fF runs used different storage-node capacitances.

| Column run and read-bitline load | Row 2a separation (mV) | Row 2b worst latency (ns) | Result at both ages |
|---|---:|---:|---|
| November baseline, 10 fF | 26.7021 / 24.4799 | Droop never reached in 32/32 stored-'1' cases at each age | 2a and 2b fail |
| October control, 10 fF (`ref_crbl_10f`) | 18.384 / 16.733 | Droop never reached in 32/32 at each age | 2a and 2b fail |
| October sensitivity, 2 fF (`crbl_2f`) | 81.126 / 74.869 | 12.164 / 13.305 | 2a and 2b fail |
| October four-row extraction, 0.955559 fF (`crbl_ext4row`, design card) | 110.545 / 102.376 | 8.360 / 9.145 | 2a and 2b clear at this load |

The November baseline's minimum separation on the 27/125 °C subset was
328.8502 mV at `fs`/27 °C, refresh-bound. In October the extracted design-card
variant cleared the campaign checks at 30/30 corner-age points. At 2 fF on
the same design card and storage capacitance, only 28/30 cleared. The
eight-row extraction already measures 2.115901 fF of wiring alone. The
row-scaling fit reaches 10 fF at about 35 rows if the same geometry is
extrapolated. Neither measurement establishes the macro load.
[November column summary](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[October variants and per-point criteria](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json) ·
[Extracted wiring and row-scaling fit](../layout/gain_cell_2t_array.parasitics.summary.json)

The October worker ran `open_pdks c6d73a3` and ngspice 46 (the raw
`klt_report_*.json.gz` files' worker field
`environment.remote.worker_environment.pdk.stamp_text`; their client-side
`provenance.pdk.version` reads `f6eeac7`). Its 10 fF control keeps the Phase 2
`C_SN` of 0.605354 fF, whereas the four-row and 2 fF variants use
0.672741 fF. The 85.643 mV difference between the aged control and four-row
results therefore includes changes in both `C_SN` and `C_RBL`. The November
baseline used 0.672741 fF, `open_pdks f6eeac7` and ngspice 47. The two
aged 10 fF results differ by 7.747 mV across those three changes, more than
the four-row result's 2.376 mV clearance. The studies do not isolate the
cause or establish that clearance on the newer pin.

**Row 2d also fails at cold.** The October campaign's `PASS` flag covers
separation, latency and disturb. It omits the 0.9 V stored-'1' floor. On
the four-row design card the minimum after write was 0.869663 V at
`fs`/−40 °C. Before read the minima were 0.869658 V fresh and 0.866505 V
aged there, and 0.898944 V aged at `ss`/−40 °C. Even the four-row layout
card falls to 0.874427 V before read at `fs`/−40 °C aged. The November
10 fF baseline also misses the floor at `fs` at both ages and at `ss` aged.
The four-row design-card minimum on the restricted set was 0.934665 V.
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[November column summary](../sim/loaded-column/results/summary_20261114T091445Z.json)

The later centred-reference mismatch study (#484) also exposes the cold
read failure. At the committed 0.825097 V reference, the November baseline's
highest stored-'1' bitline level lies on the wrong side at `fs`/−40 °C by
47.1181 mV fresh and 49.3402 mV aged. The study sampled all 15 corners at
10 fF (128 draws per corner) and found its worst fitted latch sigma at
`sf_mm`/−40 °C, 26.928 mV (95% CI 25.9328–27.9763 mV). The four-corner
proxy in row 2e predates this run. The separate per-decision proposal and
its re-grade (#485) track margin at the committed reference. Cold-read
recovery (#534) is coordinated with that sense-path design work (#507).
[Centred-reference summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) ·
[Proposed per-decision criterion](row-2e-per-decision-threshold-decision-PROPOSED.md)

Separately, both corrected-latch variants at the four-row load violate the
usable-droop assumption of `VDD`/2 at the 100 mV reference at all ten
27/125 °C points. The later pre-read sweeps also find a violation at every
swept reference there. The 0.9 V assumption stands (row 2d, Q4).
[Sense-stage results](../sim/sense-stage/README.md) ·
[Operating-point rerun](../sim/sense-opstart/README.md)

## 2. Ratified values this record consumes (not touched)

From [`retention-refresh-budget.md`](retention-refresh-budget.md) (RATIFIED):
2T topology (section 6); refresh-interval upper bound ~5.03 us at `sf`/125 C
(section 7, 2x margin ASSUMPTION); bandwidth formula
`(N_rows * t_row_refresh_op) / refresh_interval` (section 7); `delta_V` =
`VDD`/2 = 0.9 V remains an ASSUMPTION (section 8). Not ratified, and so not
fixed here either: `N_rows`, `t_row_refresh_op`, sense-derived margin.

## 3. Pass conditions, one row per item

Legend. **Status**: `RATIFIED-CITED (file section)` or `ASSUMPTION`.
**Corner set** "RESTRICTED" means 5 process corners (tt, ss, ff, sf, fs) at
27 C and 125 C, `VDD` = 1.8 V, which is the interval *proposed* in
[`operating-range-decision-PROPOSED.md`](operating-range-decision-PROPOSED.md)
section 6; if the keys do not ratify it, the fallback is the existing 15-point
grid (5 corners x -40/27/125 C). Per the Q6 ruling (section 7), grade items
2 and 6 on that full grid. The −40 °C target is **not met**. Section 1
gives the measured failures of rows 2a, 2b and 2d by load and age. The
operator assigned the cold-read fix to #534 and granted no waiver.
Retention quantities are always evaluated at the worst-case corner, `sf`/125 C
(ratified section 2), in addition to the set.

**Statistical rows.** Rows **2e** and **6d** are statistical: their evidence
is mismatch Monte Carlo, graded on sample statistics (sigma fits with
confidence intervals and sample counts reported, unresolved tails stated),
not on single deterministic sweeps. The item-6 row set is 6a-6d, of which 6d
is the statistical row; the Monte Carlo row set for item 6 may be declared
from this statement.

| # | Item | Quantity | Corner / temperature set | Pass threshold | Status | Testbench that will produce the evidence |
|---|---|---|---|---|---|---|
| 2a | Sense amplifier | Column-wide signed read separation `min V(rbl\|0) - max V(rbl\|1)` at `t_sense`, every row, all stored-pattern combinations of the other rows, at both ages (fresh; aged to the refresh bound) | RESTRICTED, plus `sf`/125 C aged | >= 0.1 V at every point; 64/64 cases simulated | ASSUMPTION (0.1 V is the Phase 3 placeholder, [cold-corner README](../sim/loaded-column/cold-corner/README.md) "Pass criteria"; carried, not promoted) | `sim/loaded-column/` and `sim/loaded-column/cold-corner/` (committed); re-run with the real sense cell loaded (a schematic-level sense latch exists, `design/sense_latch.sch`, #109, but has no layout, so the committed decks' ideal drivers are still the state of the evidence) |
| 2b | Sense amplifier | Stored-'1' latency to the 0.1 V droop; read disturb | RESTRICTED | Latency <= 10 ns for every stored-'1' case; read disturb <= 0.1 V | ASSUMPTION (placeholders from the same study; 10 ns and 0.1 V) | same as 2a |
| 2c | Sense amplifier | Correct-sign latch decision, full swing, with a stored-level at the *achievable* written level (not an idealized level) aged to the refresh bound | RESTRICTED | `\|d\|` >= 0.9 V at full swing, correct sign, within 5 ns of enable, every point; negative control (stored '0' never read as '1') passes | ASSUMPTION (decision criterion as stated in [`sim/sense-stage/README.md`](../sim/sense-stage/README.md) "Inputs") | `sim/sense-stage/` (`request.json`, `analyze_sense_stage.py`, `test_sense_stage.py`) |
| 2d | Sense amplifier | Stored-'1' level after write and before read | RESTRICTED | >= 0.9 V, i.e. compatible with the ratified `delta_V` ASSUMPTION; otherwise `delta_V` must be re-ratified, not silently lowered | ASSUMPTION (a reading of the ratified `delta_V` = 0.9 V ASSUMPTION; `operating-range-decision-PROPOSED.md` section 3) | `sim/loaded-column/` (`v_sn1_preread`) |
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | RESTRICTED, mismatch Monte Carlo, worst corners | Smallest passing separation (2a) >= 6 x input-referred offset sigma; sample count and the confidence interval on sigma reported, an unresolved tail stated | ASSUMPTION (6 sigma is a placeholder yield proxy, about 1e-9 one-sided per decision under a Gaussian model; chosen because it is a conventional margin and not derived from any array yield target, which does not exist) | Committed: #81 (closed), re-run on the corrected latch (#293, #249) — stage study [`mismatch_summary_20261115T115508Z.json`](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) (n=40 samples per corner, seed 2026100981, corners tt_mm/27, fs_mm/27, ss_mm/125, sf_mm/125 C — not the RESTRICTED set) and end-to-end cell study [`mismatch_cell_summary_20261115T115950Z.json`](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) (fs_mm/27 C only); both raw reports carry executed stamp `open_pdks f6eeac7`. Worst latch sigma 19.149 mV (95% CI 18.0904-20.2901) at sf_mm/125 C, so 6 sigma = 114.894 mV, against the measured minimum restricted-set `column_all_rows` separation 328.8502 mV at fs/27 C, refresh-bound age, on the same 10 fF load basis ([`sim/loaded-column/results/summary_20261114T091445Z.json`](../sim/loaded-column/results/summary_20261114T091445Z.json)): the numerical proxy **clears**, as the row's written threshold specifies (full separation, row 2a's quantity). That is not a six-sigma decision margin: a latch sees each population's distance to its reference, and the evidence's own single-reference half-window `candidate_reference_half_window_v` is 164.4251 mV (about 1.43x the 114.894 mV), for this particular warm group. This restricted-set comparison does not grade the full Q6 grid (see section 1 and PR #429). Row remains **ungraded**: `offset_yield_validated: false`, the Gaussian tail beyond 40 samples is unresolved, capacitor-family mismatch is unconfirmed in the PDK, read-device spread is not folded into the latch sigma, and this November fit covers only four mismatch corners. Section 1 cites the later 15-corner centred-reference study. Yield report and manifest entry: #384. Q2 keeps the placeholder (#391); PR #429 carries its full-grid assessment |
| 3a | Refresh controller | Maximum time since last write or refresh of any row, in wall-clock time (clock cycles x clock period) | Behavioral: idle, saturating foreground traffic, seeded random traffic; clock period chosen so cycles map to time at the declared frequency | <= 5.03 us (about 5.029945 us) for every row under every scenario, including reset-to-first-refresh | **RATIFIED-CITED** ([`retention-refresh-budget.md`](retention-refresh-budget.md) section 7) | `digital/refresh-scheduler/` (`tb_refresh_sched.v`, `run_tests.sh`, mutation check `run_mutation.sh` must *fail* when the scheduler is broken) |
| 3b | Refresh controller | Foreground starvation: any request waiting while refresh is deferred, and refresh deferred by foreground | Same as 3a | Zero starved refreshes; the worst-case foreground stall is **measured and reported** (in clock cycles; no operating clock is declared, so a wall-clock figure is given only at the repo's 1 ns/cycle time base, an ASSUMPTION that is not a clock-rate claim, and is restated once an operating clock exists) for the design's own `N_rows` and `t_row_refresh_op`. The reported quantity is `max_stall`, the **maximum request-to-accept wait over every request issued in each declared scenario**, including the request outstanding when traffic stops: the bench stops issuing and drains it, or, if it is still unserved after the drain bound, reports its elapsed wait as a **lower bound** and the run is **INCOMPLETE and fails** (foreground service unresolved). An accepted-only maximum is not a pass. **No numeric latency bound is set** | ASSUMPTION (operator ruling 2026-11-23, option a, #392: report the measured bound; a numeric bound is deferred, see Q3) | `digital/refresh-scheduler/` |
| 3c | Refresh controller | Refresh bandwidth overhead `(N_rows * t_row_refresh_op) / refresh_interval`, evaluated with the *design's own* `N_rows` and the measured `t_row_refresh_op` at the slowest corner | Slowest-read corner of the RESTRICTED set; `refresh_interval` = 5.03 us | <= 50 % | ASSUMPTION (rationale: leaves at least half of the bandwidth to foreground access; the formula is ratified, the limit is not; this is the cost the macro pays for density and is not hidden; the 50 % ceiling is kept per operator ruling 2026-11-23, option a, #392) | `sim/refresh-overhead/` (envelope, committed) fed by the macro's `t_row_refresh_op` once measured |
| 4a | SPI control | Function: single-address read, write, refresh-status read; first and last valid address; invalid opcode and invalid address rejected with a status/error; interrupted frame and reset recovery | Digital, behavioral (no temperature dependence) | Every self-checking test passes, and the deliberately-broken mutant fails | ASSUMPTION (command set, mode, clock limit, framing are provisional until checked against the published Challenge #4 brief) | Committed: #83 (closed), [`digital/spi-control/`](../digital/spi-control/README.md) — SPI-slave behavioral model and self-checking testbench; latest dated run 2026-11-11 (issue #273): 78 checks / 0 errors at both the `ratified` and `extracted` parameter bases and 8/8 mutation-check mutants killed; row remains **ungraded**: the ASSUMPTION (command set, mode, clock limit, framing versus the published Challenge #4 brief) is unresolved, and per-clause coverage of the quantity (interrupted frame, reset recovery, first/last valid address, invalid opcode and address rejection) is not assessed here |
| 4b | SPI control | Data preservation and refresh deadline during SPI traffic at the maximum SCK | Digital, behavioral, with the 3a scenarios overlapped | Zero corrupted data; 3a threshold (<= 5.03 us) still met while SPI is active | **RATIFIED-CITED** for the 5.03 us bound (section 7), ASSUMPTION for the SCK limit | #83 testbench combined with `digital/refresh-scheduler/` |
| 5a | Macro layout | Full-macro DRC | Corner-independent | `status: clean`, `violation_count: 0`, with the rule-deck coverage (layers checked, rules skipped) reported next to the result; a "clean" over a partial deck is reported as *informal*, not as a pass of this row | ASSUMPTION (the committed 4x4-array DRC report `layout/gain_cell_2t_array.drc.result.json` is `clean` but its `coverage` fields record `layers_checked` 10 of `deck_layers` 41, `rules_checked` 47, `rules_skipped` 106 and `unmodeled_rules` 347, so it is a partial-deck result; these counts are as produced by `klt` 0.9.2 with deck `sha256:36027b82...` (the report's `provenance`) and are tool- and deck-dependent: a later `klt` returns different totals, e.g. `deck_layers` 43 and `unmodeled_rules` 348 at `klt` 0.9.3.dev, so the report, not this cell, is the record; which deck counts as "full" is not settled here, and no deck is named as the full one. The pinned PDK (`docs/pdk-pin.md`, `open_pdks` `f6eeac7`) ships two sky130A KLayout DRC runsets that differ on gate rules: `sky130A_mr.drc` implements `poly.1a`, `poly.2`, `poly.3`, `licon.1`, `licon.6`, `licon.13` and `licon.17` but none of `poly.4`, `poly.7`, `licon.2`, `licon.5`, `licon.8`, `licon.11` or `licon.14`, while `sky130A.lydrc` implements all seven of those, and these rules bear on the floating storage-node gate; the report also records `layers_in_stream_without_rules` `67/5,68/5` (two layers present in the layout stream that the deck has no rules for) and `provenance.pdk` `null` (no PDK stamp on the record); choosing between the runsets is part of what is not settled here, and section 4 keeps the choice open; see the Q5 ruling in section 7) | Planned: committed macro GDS plus fresh `klt drc` result JSON under `layout/` (same format as `layout/gain_cell_2t_array.drc.result.json`) |
| 5b | Macro layout | Full-macro LVS and ERC | Corner-independent | LVS `match`, zero error-severity mismatches, 100 % of devices and nets matched; ERC clean; any warning-severity entries enumerated | ASSUMPTION (same reasoning; format as `layout/gain_cell_2t_array.lvs.result.json`, `layout/gain_cell_2t_array.erc.result.json`) | Planned: fresh LVS and ERC results for the macro GDS |
| 6a | Post-layout PVT | Write/read functional margin on the extracted macro | RESTRICTED (mismatch included for 6d) | Items 2a, 2b, 2c, 2d thresholds met on extracted views, every point; no "informal" substitution of ideal drivers | ASSUMPTION (inherits 2a-2d) | Planned: extracted-netlist `klt sim` request under a new `sim/` directory; not yet committed |
| 6b | Post-layout PVT | Retention/refresh margin: stored data survives a dwell equal to the ratified refresh interval, and the sense margin 6a still holds after that dwell | `sf`/125 C (worst case, ratified section 2) and the RESTRICTED set | Hold-and-read passes at dwell = 5.03 us at every point; the dwell at which the first failure occurs is reported and must be >= 5.03 us at `sf`/125 C | **RATIFIED-CITED** for 5.03 us (section 7); ASSUMPTION for "must hold at exactly the interval, i.e. no extra margin demanded here" (see Q1 on the 2x margin) | Planned: same as 6a |
| 6c | Post-layout PVT | Refresh closure on the extracted macro | RESTRICTED | 3a and 3c thresholds re-evaluated with extracted `t_row_refresh_op` | **RATIFIED-CITED** (5.03 us) / ASSUMPTION (50 %) | Planned: same as 6a plus `digital/refresh-scheduler/` |
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | RESTRICTED, mismatch Monte Carlo | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | **Statistical row** (see legend). Waiting on a named input that still does not exist: a mismatch Monte Carlo study at the extracted-macro bitline load (extension of the #81 decks). The deterministic extracted-load variants — design card [`sense_summary_20261118T194931Z.json`](../sim/sense-stage/results/sense_summary_20261118T194931Z.json), layout card [`sense_summary_20261118T194901Z.json`](../sim/sense-stage/results/sense_summary_20261118T194901Z.json), C_RBL = 0.955559 fF — and the 10 fF mismatch study answer different parts of this row; neither is that input. Target basis: Q2 (#391) |

## 4. Which conditions depend on outstanding evidence

A condition marked here cannot be graded, or its threshold cannot be
finalized, until the named input exists. Until then the condition stays a
PROPOSED statement and any report against it is labelled provisional.

| Outstanding input | Conditions that depend on it | Why |
|---|---|---|
| **Bitline capacitance** (4-row extraction landed: worst total 0.955559 fF on `rbl_2`, [`layout/gain_cell_2t_array.parasitics.summary.json`](../layout/gain_cell_2t_array.parasitics.summary.json), #80/#88/#261; the 10 fF baseline and the 2 fF sensitivity run remain ASSUMPTIONs — Q4, #393) | 2a, 2b have extracted-load evidence: the committed `crbl_ext4row` column campaign ([`summary.json`](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json), #88; 15 PVT points x 2 ages, 30/30 pass; min separation 0.102376 V and worst stored-'1' latency 9.145 ns, both at `fs`/-40 C refresh-bound age; max read disturb 0.060185 V), with `baseline_periphery: IDEAL` and the lightest-load bounding caveat (section 1), alongside the 10 fF baseline ([`sim/loaded-column/results/summary_20261114T091445Z.json`](../sim/loaded-column/results/summary_20261114T091445Z.json)), which fails 2a and 2b at fs/−40 °C at both ages (section 1); 2c is **not yet gradable**, and 2d is graded provisionally (below): the corrected-latch re-runs at the extracted load ([design card](../sim/sense-stage/results/sense_summary_20261118T194931Z.json), [layout card](../sim/sense-stage/results/sense_summary_20261118T194901Z.json), executed stamp `open_pdks f6eeac7`) sweep the storage node directly ("sweep, not a measurement", [`sim/sense-stage/README.md`](../sim/sense-stage/README.md)), so they bound the minimum resolvable level but do not establish the achieved aged level; grading 2c needs the column study's measured aged level mapped onto that sweep at the matching corner and card (the sense-stage `phase3_stored1_after_write_min_v` is imported from the older Phase 3 study, so that sweep cannot grade 2d). **2d is gradable provisionally, from the column campaign itself**: its `cases.csv.gz` ([`20261029T203633Z`](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz)) carries `v_sn_r{0..3}_after_write_v` and `v_sn_r{0..3}_preread_v` in the same cases (select `stored_value` = 1 and use `sel_row` to choose the selected row's fields). For variant `crbl_ext4row`, this design card, this 0.955559 fF load, executed worker stamp `c6d73a3` (section 1) and `IDEAL` periphery: RESTRICTED set (27/125 C, 640 stored-'1' cases) minimum after-write **0.938086 V** (`fs`/27 C, fresh) and minimum preread **0.934665 V** (`fs`/27 C, refresh-bound age), both **pass** the 0.9 V floor; the fallback grid adds -40 C (320 stored-'1' cases) with minimum after-write **0.869663 V** (`fs`/-40 C, fresh) and minimum preread **0.866505 V** (`fs`/-40 C, refresh-bound age), both **fail** it, reported as a failure (Q6, #395). The 0.9 V threshold is untouched. Full-macro grading of 2d stays open: it waits on a macro-sized bitline extraction and real periphery. 2c is the only row of the pair whose "not yet gradable" reason holds, because the column-to-sweep mapping does not exist; 2e still evidenced only on the 10 fF baseline (including the centred-reference study in section 1); 3c, 6a, 6b, 6c, 6d wait on a macro-sized bitline extraction, which does not exist (the 2-, 4- and 8-row wiring extractions do not include macro periphery) | Every separation, latency and `t_row_refresh_op` figure scales with the read-bitline load; the ss/-40 C result was already shown sensitive to `C_RBL` and `t_sense` |
| **Offset statistics** (landed at the 10 fF baseline: stage study [`mismatch_summary_20261115T115508Z.json`](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) — worst latch sigma 19.149 mV from `probit_fit_nominal_d` (the same file's `probit_fit_din` worst-corner sigma is larger, 19.6296 mV, 6 sigma = 117.778 mV, which leaves the 2e conclusion unchanged), 95% CI 18.0904-20.2901, n=40 x 4 corners — and end-to-end cell study [`mismatch_cell_summary_20261115T115950Z.json`](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json); #81, #249) | 2e gradable now as a provisional numerical comparison (6 sigma = 114.894 mV vs measured minimum restricted-set separation 328.8502 mV; see the row); the committed #384 yield report (64 draws per corner, pooled across 4 corners, worst fitted sigma 20.19 mV; not a worst-corner tail) is distinct from this 40-draw study, and full grading is still open; Q2 retains the placeholder (#391, PR #429); 6d waits on mismatch evidence at the extracted-macro load, which does not exist; 2a indirectly | `offset_yield_validated` stays `false` in the committed summaries: the tail beyond 40 samples is unresolved, the capacitor mismatch family is unconfirmed for the PDK, and read-device spread is not folded into the latch sigma |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | Items 2 and 6 use the 15-point grid under Q6. The −40 °C target remains unmet (#534); range ratification is tracked in #385 |
| **Chipalooza Challenge #4 rules** (`https://opencircuitdesign.com/chipalooza/rules-4.html` is published — Rule 2: "The official start date for the Chipalooza Challenge #4 is Monday, November 9, 2026." — checked and fetched 2026-11-23, HTTP 200; see [`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md)) | **4a, 4b (command set, mode, SCK limit)**: not defined on the page (`SPI` and `SCK` do not appear on `rules-4.html`, fetched 2026-11-23; Rule 7 lists "Up to 24 digital controls (inputs) and 12 digital test signals (outputs) as needed", and Rule 20 states "The slot size and I/O configuration (TBD) will be specified in the harness repository"). **5a, 5b (which deck counts as full)**: not defined on the page (`rules-4.html`, fetched 2026-11-23, states in Rule 16 "Sign-off data is required (i.e., final DRC and LVS results)." and in Rule 18 "Every design should follow the repository template (once it has been made available)." and "The repository template will contain scripts for running basic sign-off verification"; `ERC` and which DRC/LVS rule deck or coverage threshold counts as full are not named on the page). **6 as a whole (supply and corner definitions the harness uses)**: defined on the page (fetched 2026-11-23) — nominal supplies in Rule 7 ("Supply voltages at 1.8V (digital) and 3.3V (analog)") and the corner-verification requirement and 110 °C ceiling in Rule 19 ("Post-layout designs must be verified over PVT corners for commercial spec (maximum 110°C is acceptable; a wider spec is obviously preferred)."); not defined on the page — any supply tolerance band (Rule 7 states nominal values only, with no +/- percentage or min/max rails), an enumerated process/temperature corner list or lower temperature bound (Rule 19 names only the 110 °C upper acceptability ceiling), and slot size / I/O configuration or test specifics in Rules 20 and 27 ("The slot size and I/O configuration (TBD) will be specified in the harness repository", "There will be updates regarding specifics of layout and test which have yet to be determined"). Whether the harness repository referenced by Rule 20 exists or defines any TBD item was not checked | SPI, sign-off deck and unenumerated PVT/supply details here remain assumed from earlier rounds' rules or repo proposals where `rules-4.html` (fetched 2026-11-23) leaves them unstated or TBD (the repo's proposed 125 C ceiling is hotter than Rule 19's 110 °C acceptability ceiling; no item's grading, pass threshold or Q7 ruling changes). This record makes no rules-compliance claim |
| **Storage-node capacitance for the array** | 6b | The ratified retention uses the 1.106463 fF ASSUMED `C_SN` (section 3); the post-layout extraction is 0.605354 fF and gives 5.504 us at `sf`/125 C ([`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md) section 4.1). The two are not reconciled (Q1) |
| **`N_rows` and the real `t_row_refresh_op`** | 3c, 6c | Neither is ratified; the committed envelope covers `N_rows` 4 to 1024 as ASSUMPTION only |
| **A sense cell design** (sizes are first pass) | 2a to 2e on the real cell | Sense-stage topology and sizes are an ASSUMPTION |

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
operator rulings on Q3 through Q6 are recorded below. PR #429 carries the
Q2 grade and PR #424 carries the Q7 reporting change. Q1's refresh budget
remains with the operator in #208 and PR #223.

- **Q1. Refresh margin versus the extracted `C_SN`.** The ratified 5.03 us
  interval is half of 10.06 us, which rests on the ASSUMED 1.106463 fF. The
  post-layout extracted `C_SN` (0.605354 fF) gives a single-cell retention of
  5.504 us at `sf`/125 C, so the ratified interval would carry about 1.09x
  margin, not 2x. Which governs the macro: re-derive and re-ratify the
  interval, or keep 5.03 us? Row 6b is written at exactly 5.03 us for that
  reason and may need a stricter dwell. *With the operator: #208, PR #223.*
- **Q2. Offset yield target.** Is 6 sigma (row 2e) the intended proxy, or is a
  different yield or bit-error target to be set? The operator kept the 6 sigma
  placeholder on 2026-11-23. [Q2 ruling, #391](https://github.com/2AMLogic/sky130-gcedram/issues/391)
- **Q3. Foreground latency bound and overhead limit. RESOLVED by operator
  ruling 2026-11-23 (option a, #392).** Row 3c stays at the 50 % ASSUMPTION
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
  does not ratify this record.
- **Q4. Whether the 0.1 V, 10 fF, 10 ns, 0.9 V and 5 ns values stay as
  placeholders** or are replaced once #80 and #81 land. This record carries
  them forward only so something is gradable now.
  **Answered 2026-11-23 (#393): keep.** Operator ruling, option `a`: every
  placeholder stays exactly as written and results are graded against them,
  reporting pass or fail. The extracted 0.955559 fF `C_RBL` is evidence beside
  the 10 fF basis, not a threshold change; re-deriving thresholds at it
  remains a two-key ratification matter (section 1 rule). Failures against the
  placeholders (e.g. the fs/-40 C fallback point at 24.4799 mV on the 10 fF
  baseline, below 0.1 V) are reported as failures, not relaxed.
- **Q5. What counts as a "full" DRC/LVS pass** (rows 5a, 5b) while the
  rule deck is partial. **Ruled 2026-11-23, option `a`:** "Keep the current
  rule: coverage reported beside every result; partial-deck clean is
  informal; 5a/5b pass only over a stated-coverage deck". Source: issue #394,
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
  **RULED 2026-11-23, option a** (issue #395, operator decision r19-q292):
  grade on the full 15-point grid and report the fs/-40 C failures as
  failures. No threshold, corner set or waiver changes; the ruling only fixes
  the fallback grading rule. Options b (re-open the range) and c (grade on the
  restricted set regardless) were rejected. This record stays PROPOSED and NOT
  RATIFIED, and ratifying the range remains with #385. See
  [`macro-pass-conditions-q6-fallback-decision.md`](macro-pass-conditions-q6-fallback-decision.md).
- **Q7. Supply.** All committed grids are `VDD` = 1.8 V only. Is a supply
  tolerance band required before item 6 is graded? The operator chose 1.8 V
  only, with supply coverage stated beside each graded result (PR #424).
  [Q7 ruling, #396](https://github.com/2AMLogic/sky130-gcedram/issues/396)

**Next step once the operator has answered.** This record then goes to the
`ee-key` and `market-key` reviews per section 6. That two-key pass is not run
by the update that added these links (issue #386): it follows the operator's
answers, Q1 included.

## 8. What this record does not do

- It does not edit `retention-refresh-budget.md` or any other ratified file,
  nor `operating-range-decision-PROPOSED.md`.
- Results here are provisional grades on the stated load, card and grid.
  Macro-level sign-off follows section 6.
- It does not describe the macro as an SRAM replacement. A gain cell is
  dynamic: retention and refresh are the centerpiece, not a footnote.
- It uses public sources only: the shipped sky130 models, the committed
  netlists and write-ups in this repo, and the public Chipalooza pages cited
  in `docs/chipalooza/challenge-4-proposal.md`.
