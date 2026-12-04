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
2 and 6 on that full grid and report the fs/-40 C failures of the 10 fF
`C_RBL` baseline (section 4) as failures.
Retention quantities are always evaluated at the worst-case corner, `sf`/125 C
(ratified section 2), in addition to the set.

| # | Item | Quantity | Corner / temperature set | Pass threshold | Status | Testbench that will produce the evidence |
|---|---|---|---|---|---|---|
| 2a | Sense amplifier | Column-wide signed read separation `min V(rbl\|0) - max V(rbl\|1)` at `t_sense`, every row, all stored-pattern combinations of the other rows, at both ages (fresh; aged to the refresh bound) | RESTRICTED, plus `sf`/125 C aged | >= 0.1 V at every point; 64/64 cases simulated | ASSUMPTION (0.1 V is the Phase 3 placeholder, [cold-corner README](../sim/loaded-column/cold-corner/README.md) "Pass criteria"; carried, not promoted) | `sim/loaded-column/` and `sim/loaded-column/cold-corner/` (committed); re-run with the real sense cell loaded (a schematic-level sense latch exists, `design/sense_latch.sch`, #109, but has no layout, so the committed decks' ideal drivers are still the state of the evidence) |
| 2b | Sense amplifier | Stored-'1' latency to the 0.1 V droop; read disturb | RESTRICTED | Latency <= 10 ns for every stored-'1' case; read disturb <= 0.1 V | ASSUMPTION (placeholders from the same study; 10 ns and 0.1 V) | same as 2a |
| 2c | Sense amplifier | Correct-sign latch decision, full swing, with a stored-level at the *achievable* written level (not an idealized level) aged to the refresh bound | RESTRICTED | `\|d\|` >= 0.9 V at full swing, correct sign, within 5 ns of enable, every point; negative control (stored '0' never read as '1') passes | ASSUMPTION (decision criterion as stated in [`sim/sense-stage/README.md`](../sim/sense-stage/README.md) "Inputs") | `sim/sense-stage/` (`request.json`, `analyze_sense_stage.py`, `test_sense_stage.py`) |
| 2d | Sense amplifier | Stored-'1' level after write and before read | RESTRICTED | >= 0.9 V, i.e. compatible with the ratified `delta_V` ASSUMPTION; otherwise `delta_V` must be re-ratified, not silently lowered | ASSUMPTION (a reading of the ratified `delta_V` = 0.9 V ASSUMPTION; `operating-range-decision-PROPOSED.md` section 3) | `sim/loaded-column/` (`v_sn1_preread`) |
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | RESTRICTED, mismatch Monte Carlo, worst corners; graded on the Q6 15-point grid (5 corners x -40/27/125 C, `VDD` = 1.8 V), fresh and refresh-bound, per the Q6 ruling (section 7) | **Per-decision form** (operator ruling `r23-gcedram466`, 2026-12-01, [`row-2e-per-decision-threshold-decision-PROPOSED.md`](row-2e-per-decision-threshold-decision-PROPOSED.md), PROPOSED): at the ONE committed centred reference `V_REF`, `min V(rbl\|0) - V_REF` and `V_REF - max V(rbl\|1)` each >= 6 x the worst-corner input-referred latch offset sigma at every grid point (equivalently separation >= 12 sigma where `V_REF` is that point's own midpoint); sample count and the confidence interval on sigma reported, an unresolved tail stated. The earlier full-separation reading, smallest passing separation (2a) >= 6 sigma (Q2 ruling, #391), is also reported. At equality under that earlier #391 rule, the two signed margins sum to 6 sigma. Each is 3 sigma only when `V_REF` is that group's midpoint | ASSUMPTION (The signed margins at one reference are compared with six times the stored-'0' probe-sweep estimate of latch dispersion. That fit excludes stored-'1' read-device spread and post-enable droop. Even a passing margin would leave the stored-'1' error rate unbounded by this fit. Inferring an error rate also requires budgeting systematic offset, bounding the change in dispersion between the probe and fixed reference operating points, and establishing the tail model. The macro has no array-yield target). The per-decision form is a PROPOSED tightening that awaits the two keys | **Graded FAIL, 2026-12-02 (issue #485; provisional, against a PROPOSED criterion):** [`row2e_grade_20261203T195415Z.json`](../sim/sense-mismatch/results/row2e_grade_20261203T195415Z.json), reduced from #484's centred-reference campaign [`centred_summary_20261202T030351Z.json`](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) (128 mismatch samples per corner, 10752 stored-'0' decisions per sigma fit) and the 2a summary. The signed margins use the fixed `V_REF` = 0.825097 V (ASSUMPTION, not validated). **0 of 30 grid points pass**, on the point estimate and on both 95 % sigma bounds. The largest stored-'0' probe-sweep sigma is 26.928 mV (95 % CI 25.9328 to 27.9763 mV) at sf/-40 C. The sweep crosses the decision transition near 0.90 V input common mode. All points use 6 sigma = 161.568 mV. The 28 inside-window margins are 73.6117 to 74.0345 mV (0.456 to 0.458 of the requirement). At fs/-40 C the stored-'1' level is above the reference by 47.1181 mV fresh and 49.3402 mV refresh-bound. **Evidence disclosures (grade `storage_node_capacitance`, `negative_control`):** every margin, fresh and refresh-bound, descends from the 2a summary's storage-node capacitance `C_SN` = 0.672741 fF, the single-cell extraction PROPOSED (not ratified) in [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md); it is neither the ratified retention budget's 1.106463 fF ASSUMED nor the 0.605354 fF in `retention-refresh-budget.md`, and it is not the 10 fF bitline load. The centred campaign (seed 20261202484, 128 samples per corner) has `negative_control: not_declared`: no seeded-defect control, mismatch-disabled determinism check or row-specific `klt yield` report; the control cited elsewhere belongs to the earlier four-corner stage-only campaign (run 20261120T203548Z). This grade covers row 2e. The separate [baseline cold-read grades](../sim/loaded-column/cold-read/results/grades_20261203T100124Z.json) record failures of 2a, 2b and 2d at fs/-40 C at both ages and of 2d at ss/-40 C, refresh-bound. Row 2c has its own full-swing and timing criteria. **Worst-case temperature -40 C.** The fit covers latch mismatch with an ideal reference. Stored-'1' read-device spread and post-enable droop are measured end to end. At fs/-40 C, 253/1536 stored-'1' decisions are correct at the 0.8665059 V pre-read level and 592/1536 at 0.8989448 V. At that corner the fit gives Pearson χ² = 29.29 on 11 degrees of freedom, limiting any Gaussian tail extrapolation. At sf/-40 C the fit against the nominal probe differential (`probit_fit_nominal_d`) gives a mean of -4.32 mV (95 % CI -5.14 to -3.51 mV). At the committed reference, 12 of 15 corners had 0/1536 stored-'0' errors, an exact one-sided 95 % upper error bound of 1.95e-3 apiece. At -40 C, tt and sf each had 2/1536 errors and ff had 1/1536. The grade gives the Wilson interval for each observed count. The midpoint upper bound, separation >= 12 worst-corner sigma, passes at 26 of 30 points. The earlier #391 rule also **fails** on this campaign: the smallest 2a-passing separation, 147.4769 mV at ss/-40 C refresh-bound, falls below 161.568 mV. The earlier four-corner proxy used 121.12 mV for that comparison (#429). The threshold is not lowered and the grid is not narrowed; the sense-path / bitcell design work is #507. **-40 C is a FAIL, not met** (operator ruling 2026-12-03, `r24-gcedram-cold`, option 1: -40 C stays the target; the -40 C read failures are design work, #534, not a spec relaxation), never accepted or relaxed. `offset_yield_validated` stays `false`. Earlier evidence: #81 (closed) stage-only at four corners (tt/27, fs/27, ss/125, sf/125 C); #384 yield evidence; see [`sim/sense-mismatch/README.md`](../sim/sense-mismatch/README.md) "Row 2e re-grade" |
| 3a | Refresh controller | Maximum time since last write or refresh of any row, in wall-clock time (clock cycles x clock period) | Behavioral: idle, saturating foreground traffic, seeded random traffic; clock period chosen so cycles map to time at the declared frequency | <= 5.03 us (about 5.029945 us) for every row under every scenario, including reset-to-first-refresh | **RATIFIED-CITED** ([`retention-refresh-budget.md`](retention-refresh-budget.md) section 7) | `digital/refresh-scheduler/` (`tb_refresh_sched.v`, `run_tests.sh`, mutation check `run_mutation.sh` must *fail* when the scheduler is broken) |
| 3b | Refresh controller | Foreground starvation: any request waiting while refresh is deferred, and refresh deferred by foreground | Behavioral traffic as in 3a. The scheduler has no PVT timing model. With the ASSUMED `N_ROWS` = 32 and `T_ROW` = `T_ACC` = 34 cycles, the longest request-to-accept wait (`max_stall`) in the [committed saturating run](../digital/refresh-scheduler/results/run_tests_2026-12-01_issue392_drain_accept.txt) spans one refresh burst after an external access. It measures `N_ROWS × (T_ROW + 1) + T_ACC − 1` = 1,153 cycles at both the 5,029-cycle ratified and 3,058-cycle extracted intervals. At the assumed 1 ns/cycle this is 1.153 us, with no timing-corner dependence in this example. The ratified 2T retention corner (`sf`, 125 C) sets the 5,029-cycle interval only. [`params.py`](../digital/refresh-scheduler/params.py) reads `retention_results.csv` and floors `t_retention / 2` in cycles | Zero starved refreshes; the worst-case foreground stall is **measured and reported** (in clock cycles; no operating clock is declared, so a wall-clock figure is given only at the repo's 1 ns/cycle time base, an ASSUMPTION that is not a clock-rate claim, and is restated once an operating clock exists) for the design's own `N_rows` and `t_row_refresh_op`. A macro-specific wall-clock figure is reported with the corner used for its row-refresh timing and the clock period used for the conversion stated next to it (the committed example's basis is in the corner column). The reported quantity is `max_stall`, the **maximum request-to-accept wait over every request issued in each declared scenario**, including the request outstanding when traffic stops: the bench stops issuing and drains it, or, if it is still unserved after the drain bound, reports its elapsed wait as a **lower bound** and the run is **INCOMPLETE and fails** (foreground service unresolved). An accepted-only maximum is not a pass. **No numeric latency bound is set** | ASSUMPTION (operator ruling 2026-11-23, option a, #392: report the measured bound; a numeric bound is deferred, see Q3) | `digital/refresh-scheduler/` |
| 3c | Refresh controller | Refresh bandwidth overhead `(N_rows * t_row_refresh_op) / refresh_interval`, evaluated with the *design's own* `N_rows` and the measured `t_row_refresh_op` at the slowest corner | Slowest-read corner of the RESTRICTED set; `refresh_interval` = 5.03 us | <= 50 % | ASSUMPTION (rationale: leaves at least half of the bandwidth to foreground access; the formula is ratified, the limit is not; this is the cost the macro pays for density and is not hidden; the 50 % ceiling is kept per operator ruling 2026-11-23, option a, #392) | `sim/refresh-overhead/` (envelope, committed) fed by the macro's `t_row_refresh_op` once measured |
| 4a | SPI control | Function: single-address read, write, refresh-status read; first and last valid address; invalid opcode and invalid address rejected with a status/error; interrupted frame and reset recovery | Digital, behavioral (no temperature dependence) | Every self-checking test passes, and the deliberately-broken mutant fails | ASSUMPTION (command set, mode, clock limit, framing are provisional until checked against the published Challenge #4 brief) | Committed: #83 (closed), [`digital/spi-control/`](../digital/spi-control/README.md) — SPI-slave behavioral model and self-checking testbench; latest dated run 2026-11-11 (issue #273): 78 checks / 0 errors at both the `ratified` and `extracted` parameter bases and 8/8 mutation-check mutants killed; row remains **ungraded**: the ASSUMPTION (command set, mode, clock limit, framing versus the published Challenge #4 brief) is unresolved, and per-clause coverage of the quantity (interrupted frame, reset recovery, first/last valid address, invalid opcode and address rejection) is not assessed here |
| 4b | SPI control | Data preservation and refresh deadline during SPI traffic at the maximum SCK | Digital, behavioral, with the 3a scenarios overlapped | Zero corrupted data; 3a threshold (<= 5.03 us) still met while SPI is active | **RATIFIED-CITED** for the 5.03 us bound (section 7), ASSUMPTION for the SCK limit | #83 testbench combined with `digital/refresh-scheduler/` |
| 5a | Macro layout | Full-macro DRC | Corner-independent | `status: clean`, `violation_count: 0`, with the rule-deck coverage (layers checked, rules skipped) reported next to the result; a "clean" over a partial deck is reported as *informal*, not as a pass of this row | ASSUMPTION (the committed 4x4-array DRC report `layout/gain_cell_2t_array.drc.result.json` is `clean` but its `coverage` fields record `layers_checked` 10 of `deck_layers` 41, `rules_checked` 47, `rules_skipped` 106 and `unmodeled_rules` 347, so it is a partial-deck result; these counts are as produced by `klt` 0.9.2 with deck `sha256:36027b82...` (the report's `provenance`) and are tool- and deck-dependent: a later `klt` returns different totals, e.g. `deck_layers` 43 and `unmodeled_rules` 348 at `klt` 0.9.3.dev, so the report, not this cell, is the record; which deck counts as "full" is not settled here, and no deck is named as the full one. The pinned PDK (`docs/pdk-pin.md`, `open_pdks` `f6eeac7`) ships two sky130A KLayout DRC runsets that differ on gate rules: `sky130A_mr.drc` implements `poly.1a`, `poly.2`, `poly.3`, `licon.1`, `licon.6`, `licon.13` and `licon.17` but none of `poly.4`, `poly.7`, `licon.2`, `licon.5`, `licon.8`, `licon.11` or `licon.14`, while `sky130A.lydrc` implements all seven of those, and these rules bear on the floating storage-node gate; the report also records `layers_in_stream_without_rules` `67/5,68/5` (two layers present in the layout stream that the deck has no rules for) and `provenance.pdk` `null` (no PDK stamp on the record); choosing between the runsets is part of what is not settled here, and section 4 keeps the choice open; see the Q5 ruling in section 7) | Planned: committed macro GDS plus fresh `klt drc` result JSON under `layout/` (same format as `layout/gain_cell_2t_array.drc.result.json`) |
| 5b | Macro layout | Full-macro LVS and ERC | Corner-independent | LVS `match`, zero error-severity mismatches, 100 % of devices and nets matched; ERC clean; any warning-severity entries enumerated | ASSUMPTION (same reasoning; format as `layout/gain_cell_2t_array.lvs.result.json`, `layout/gain_cell_2t_array.erc.result.json`) | Planned: fresh LVS and ERC results for the macro GDS |
| 6a | Post-layout PVT | Write/read functional margin on the extracted macro | RESTRICTED (mismatch included for 6d) | Items 2a, 2b, 2c, 2d thresholds met on extracted views, every point; no "informal" substitution of ideal drivers | ASSUMPTION (inherits 2a-2d) | Planned: extracted-netlist `klt sim` request under a new `sim/` directory; not yet committed |
| 6b | Post-layout PVT | Retention/refresh margin: stored data survives a dwell equal to the ratified refresh interval, and the sense margin 6a still holds after that dwell | `sf`/125 C (worst case, ratified section 2) and the RESTRICTED set | Hold-and-read passes at dwell = 5.03 us at every point; the dwell at which the first failure occurs is reported and must be >= 5.03 us at `sf`/125 C | **RATIFIED-CITED** for 5.03 us (section 7); ASSUMPTION for "must hold at exactly the interval, i.e. no extra margin demanded here" (see Q1 on the 2x margin) | Planned: same as 6a |
| 6c | Post-layout PVT | Refresh closure on the extracted macro | RESTRICTED | 3a and 3c thresholds re-evaluated with extracted `t_row_refresh_op` | **RATIFIED-CITED** (5.03 us) / ASSUMPTION (50 %) | Planned: same as 6a plus `digital/refresh-scheduler/` |
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | RESTRICTED, mismatch Monte Carlo | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | Planned: extension of #81 |

## 4. Which conditions depend on outstanding evidence

A condition marked here cannot be graded, or its threshold cannot be
finalized, until the named input exists. Until then the condition stays a
PROPOSED statement and any report against it is labelled provisional.

| Outstanding input | Conditions that depend on it | Why |
|---|---|---|
| **Bitline capacitance** (`C_RBL` is a 10 fF ASSUMPTION; extraction is #80) | 2a, 2b, 2c, 2e, 3b, 3c, 6a, 6b, 6c, 6d | Every separation, latency and `t_row_refresh_op` figure scales with the read-bitline load. The ss/-40 C result was already shown sensitive to `C_RBL` and `t_sense`. Row 3b inherits the load dependence through the macro's row-refresh time |
| **Offset statistics** (latch offset fitted at all 15 Q6 corners, #484; graded #485) and **reference placement** (ONE committed level, #484, ASSUMPTION, not validated) | 2e, 6d; indirectly 2a | The stored-'0' probe sweep precharges the bitline to 0.9 V and varies the reference. The largest fitted latch sigma is 26.928 mV near 0.90 V input common mode at sf/-40 C. With the reference fixed at 0.825097 V, the nominal stored-'0' common mode is 0.8625 V and the trials measure decision probability. The signed margins at that fixed reference fall below six times the sweep estimate at all 30 points. Still outstanding: the reference generator's offset (the reference is an ideal source); the read-device spread of the stored-'1' read, measured end to end at two fixed pre-read storage levels across the grid (at 0.8989448 V, P(correct) is 0.662 at ss/-40 C, 0.385 at fs/-40 C and 0.756 at fs/27 C; at 0.8665059 V it falls to 0.165 at fs/-40 C); an extracted `C_RBL`; and the two-key ratification of the per-decision form (#466). `offset_yield_validated` is `false` in every committed summary and in the grade |
| **Row 2e campaign controls, systematic offset and gain-cell dispersion** (EE ratification key, request-changes at `33be7424`, findings F1-F3; none of them is resolved by the committed grade) | 2e; the refresh-bound half of 2a | (F1) The centred campaign declares no mismatch-disabled control, no seeded-defect control and no row-scoped `klt yield` record, so deck or fit asymmetry could contribute to the inferred mean offset. The stored-'0' probit fit against the nominal probe differential (`probit_fit_nominal_d`) gives a mean of -4.3228 mV and a sigma of 26.928 mV at sf/-40 C. Across the grid its mean ranges from -4.32 to +4.15 mV and its 95 % interval excludes zero at 13 of 15 corners. A pass claim needs both controls and a row-scoped yield record before budgeting the mean. (F2) The loaded-column bench writes and ages 16 patterns and reads each of four selected rows. The refresh-bound margins use the minimum stored-'0' and maximum stored-'1' bitline sense voltages across those 64 cases per corner. At fs/-40 C the stored-'1' pre-read node spans 0.8665059–0.8665560 V. The maximum stored-'1' bitline sense voltage is 0.8744372 V, giving a margin of 0.825097 V − 0.8744372 V = −49.3402 mV. The separate centred mismatch trials impose 0.8989448 V and 0.8665059 V as their two stored-'1' pre-read levels at every corner. The column bench uses one nominal `C_SN` of 0.672741 fF. Its pattern extrema leave the cell-to-cell contributions of write-device leakage and storage capacitance unquantified. The row 2e latch sigma excludes both sources of variation. (F3) The per-decision form grades dispersion only and leaves the mean in prose; whether to carry `m >= 6 sigma + abs(mu)` or a companion systematic-offset row (the sky130-comparator DR-007 precedent) is a decision for the #466 record and the two keys, not made here. The committed grade artifacts are append-only and are not edited; these are disclosures on the PROPOSED record, and the grade's `unresolved_tail.not_in_sigma` list is read together with this row |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | RESTRICTED is a proposal; if rejected or changed, all sets change |
| **Chipalooza Challenge #4 rules** (`https://opencircuitdesign.com/chipalooza/rules-4.html` is published — Rule 2: "The official start date for the Chipalooza Challenge #4 is Monday, November 9, 2026." — checked and fetched 2026-11-23, HTTP 200; see [`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md)) | **4a, 4b (command set, mode, SCK limit)**: not defined on the page (`SPI` and `SCK` do not appear on `rules-4.html`, fetched 2026-11-23; Rule 7 lists "Up to 24 digital controls (inputs) and 12 digital test signals (outputs) as needed", and Rule 20 states "The slot size and I/O configuration (TBD) will be specified in the harness repository"). **5a, 5b (which deck counts as full)**: not defined on the page (`rules-4.html`, fetched 2026-11-23, states in Rule 16 "Sign-off data is required (i.e., final DRC and LVS results)." and in Rule 18 "Every design should follow the repository template (once it has been made available)." and "The repository template will contain scripts for running basic sign-off verification"; `ERC` and which DRC/LVS rule deck or coverage threshold counts as full are not named on the page). **6 as a whole (supply and corner definitions the harness uses)**: defined on the page (fetched 2026-11-23) — nominal supplies in Rule 7 ("Supply voltages at 1.8V (digital) and 3.3V (analog)") and the corner-verification requirement and 110 °C ceiling in Rule 19 ("Post-layout designs must be verified over PVT corners for commercial spec (maximum 110°C is acceptable; a wider spec is obviously preferred)."); not defined on the page — any supply tolerance band (Rule 7 states nominal values only, with no +/- percentage or min/max rails), an enumerated process/temperature corner list or lower temperature bound (Rule 19 names only the 110 °C upper acceptability ceiling), and slot size / I/O configuration or test specifics in Rules 20 and 27 ("The slot size and I/O configuration (TBD) will be specified in the harness repository", "There will be updates regarding specifics of layout and test which have yet to be determined"). Whether the harness repository referenced by Rule 20 exists or defines any TBD item was not checked | SPI, sign-off deck and unenumerated PVT/supply details here remain assumed from earlier rounds' rules or repo proposals where `rules-4.html` (fetched 2026-11-23) leaves them unstated or TBD (the repo's proposed 125 C ceiling is hotter than Rule 19's 110 °C acceptability ceiling; no item's grading, pass threshold or Q7 ruling changes). This record makes no rules-compliance claim |
| **Storage-node capacitance for the array** | 6b; also the refresh-bound sense levels of 2a and 2e | The 2a summary, and so the row 2e margins, use 0.672741 fF, the value PROPOSED in [`c-sn-re-ratification-PROPOSED.md`](c-sn-re-ratification-PROPOSED.md) (not ratified). The ratified retention uses the 1.106463 fF ASSUMED `C_SN` (section 3); the post-layout extraction is 0.605354 fF and gives 5.504 us at `sf`/125 C ([`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md) section 4.1). The two are not reconciled (Q1) |
| **`N_rows` and the real `t_row_refresh_op`** | 3b, 3c, 6c | Row 3c's arithmetic overhead envelope spans 4 to 1,024 rows as an ASSUMPTION. Row 3b's request-to-accept wait depends on the number of rows refreshed back-to-back and the duration of each refresh. The committed example assumes 32 rows and 34 cycles per row refresh. To run the [scheduler](../digital/refresh-scheduler/refresh_sched.v), `N_ROWS × T_ROW + T_ACC + GUARD ≤ INTERVAL` must hold. This admits at most `floor((INTERVAL − T_ACC − GUARD) / T_ROW)` rows, or 146 at `INTERVAL` = 5,029, `T_ROW` = `T_ACC` = 34 and `GUARD` = 2. Each configuration still has to meet row 3a's refresh deadline and demonstrate foreground service in row 3b |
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

## 7. Open questions for the operator

Not decided here; each needs a ruling or a key decision.

- **Q1. Refresh margin versus the extracted `C_SN`.** The ratified 5.03 us
  interval is half of 10.06 us, which rests on the ASSUMED 1.106463 fF. The
  post-layout extracted `C_SN` (0.605354 fF) gives a single-cell retention of
  5.504 us at `sf`/125 C, so the ratified interval would carry about 1.09x
  margin, not 2x. Which governs the macro: re-derive and re-ratify the
  interval, or keep 5.03 us? Row 6b is written at exactly 5.03 us for that
  reason and may need a stricter dwell.
- **Q2. Offset yield target.** Is 6 sigma (row 2e) the intended proxy, or is a
  different yield or bit-error target to be set? No array yield target exists.
  **Answered 2026-11-23 (#391): keep 6 sigma**; no array yield or bit-error
  target is set. **Re-directed 2026-12-01 (#466, operator ruling
  `r23-gcedram466`, option `b`): the multiplier stays; what it applies to is
  the per-decision margin at a committed centred reference** (equivalent to
  separation >= 12 sigma at a group's own midpoint), per
  [`row-2e-per-decision-threshold-decision-PROPOSED.md`](row-2e-per-decision-threshold-decision-PROPOSED.md)
  (PROPOSED, awaiting the two keys). **Graded 2026-12-02 (#485): row 2e
  FAILS** at all 30 grid points of the Q6 15-point grid (0.456 to 0.458 x the common 161.568 mV
  requirement inside the window and negative at fs/-40 C, with the largest
  stored-'0' probe-sweep sigma at sf/-40 C). The threshold is not lowered and the range is
  not narrowed; the response is design work on the sense path or the cell
  (#507), or a new decision record under section 6 with its own two-key pass.
  **Ruled 2026-12-03 (`r24-gcedram-cold`, option 1): keep -40 C as the
  target; the -40 C read failures are design work (#534), not a spec
  relaxation.** Row 2e at -40 C is reported as FAIL, not met.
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
  tolerance band required before item 6 is graded?

## 8. What this record does not do

- It does not edit `retention-refresh-budget.md` or any other ratified file,
  nor `operating-range-decision-PROPOSED.md`.
- It does not claim any row is met; it gives no result, only conditions.
- It does not describe the macro as an SRAM replacement. A gain cell is
  dynamic: retention and refresh are the centerpiece, not a footnote.
- It uses public sources only: the shipped sky130 models, the committed
  netlists and write-ups in this repo, and the public Chipalooza pages cited
  in `docs/chipalooza/challenge-4-proposal.md`.
