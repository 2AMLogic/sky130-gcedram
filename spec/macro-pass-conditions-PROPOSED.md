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
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | RESTRICTED, mismatch Monte Carlo, worst corners (committed σ study samples four of the fifteen grid points, none at -40 °C) | Smallest passing separation (2a) >= 6 x input-referred offset sigma (threshold applied to the *full* separation: at equality this is a 3 sigma margin per stored state at a centred reference, not a 6 sigma decision margin; the threshold value is unchanged); sample count and the confidence interval on sigma reported, an unresolved tail stated | ASSUMPTION (6 sigma is a placeholder yield proxy, about 1e-9 one-sided for a 6 sigma decision margin under a Gaussian model, which is 3 sigma per state when the threshold is applied to the full separation; chosen because it is a conventional margin and not derived from any array yield target, which does not exist) | Committed: #81 (closed), [`sim/sense-mismatch/`](../sim/sense-mismatch/README.md). **Latch-only 10 fF proxy, graded on the Q6 basis (the full 15-point grid, both ages, section 7). (a) fs/-40 °C fails row 2a (24.4799 mV refresh-bound, 26.7021 mV fresh, both below 0.1 V) and is reported as a failure (Q4, Q6), not relaxed; fs/-40 °C also fails row 2b (stored-'1' latency missing in 32/32 cases, the 0.1 V droop is never reached) and row 2d (stored-'1' level 0.869663-0.869714 V after write, 0.866506 V refresh-bound before read, below 0.9 V). (b) The smallest 2a-passing separation is 147.4769 mV at ss/-40 °C, refresh-bound. That point itself fails row 2d before read (stored-'1' level 0.898945-0.899000 V, below 0.9 V in every case, although 0.902289 V after write); ss/-40 °C, fresh, passes 2a, 2b and 2d with 156.4954 mV separation (2c is ungraded at this point: the cited study measures separation at the latch input, `sense_decision_implemented: false`, and no latch-decision result exists at -40 °C) (half-window 78.2477 mV, 0.65× of 6σ = 121.12 mV), and fs/27 °C (328.8502 mV) is the smallest restricted-set separation passing 2a, 2b and 2d at both ages (2c is ungraded here; no latch-decision result is cited that grades it under these conditions). The ratio 147.4769 mV / 121.12 mV = 1.22× (1.16× at the CI upper bound, 126.69 mV) is a cross-corner comparison only, against a σ taken from four warm corners that include no -40 °C point; σ at -40 °C is unmeasured, eleven of the fifteen grid points are unsampled, and no physical bound shows the warm latch-only bench covers them (cold raises the MOSFET threshold magnitude and the bench pre-sets a static differential onto 10 fF with no bitcell, whereas the cold read-device develops its swing slowly: latency 6.310 ns at ss/-40 °C against 0.111-2.320 ns across the warm groups). The 1.22× / 1.16× is also smaller than the 1.236× spread of σ already measured across those four corners (18.438 / 16.336 / 17.221 / 20.186 mV in the 2026-11-20 campaign). The written test (full separation >= 6σ) is therefore **ungraded: it is not shown to pass on the Q6 grid**. (c) On the per-decision (half-window) reading the centred half-window at that point is 73.7384 mV, 0.61× of 6σ, so the per-decision comparison does not hold at ss/-40 °C; that reading is not what the row's full-separation threshold tests and is reported as a separate finding, not as a failure of the written test (see (3)). The restricted ten-point result (minimum separation 328.8502 mV at fs/27 °C, refresh-bound, 2.72× of 6σ, independent of where the reference sits) is a proxy that does not satisfy Q6 and is not the grade. Row 2e is not graded as met for total input-referred offset.** (1) Separation: across all fifteen grid points and both ages (30 `column_all_rows` groups), the [loaded-column study](../sim/loaded-column/results/summary_20261114T091445Z.json) gives 24.4799 mV (refresh-bound) and 26.7021 mV (fresh) at fs/-40 °C, which fail row 2a, and a smallest 2a-passing full separation of 147.4769 mV at ss/-40 °C, refresh-bound, leaving a centred half-window of 73.7384 mV. Over the ten RESTRICTED points alone (the proxy set) the minimum is 328.8502 mV at fs/27 °C, refresh-bound, with a 164.4251 mV half-window. (2) σ: the [corrected-latch study](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) gives a worst nominal-differential fit of σ = 19.149 mV at sf_mm/125 °C (95% CI 18.0904–20.2901 mV), so 6σ = 114.894 mV. The row-2e-dedicated yield campaign of 2026-11-20 (issue #384; seed 20261120384, negative control detected on all six graded measurements, sample-size verdict sufficient; caveat: the report's `goodness_of_fit.reliable` is `false` at all four corners (an expected count is below 5; the chi-square reference is approximate) and ss_mm/125 °C records Pearson χ² = 41.73 (deviance 28.16, 23 dof, p = 0.0098; the other corners give p = 0.881, 0.520, 0.656), so the normal fit is not established as good; [`klt_yield_threshold_row2e_20261120T203548Z.json`](../sim/sense-mismatch/results/klt_yield_threshold_row2e_20261120T203548Z.json), [README](../sim/sense-mismatch/README.md) 'T1 item 6 yield evidence for spec row 2e') is the current and larger σ: 20.186 mV at sf_mm/125 °C (95% CI 19.311–21.115 mV), so 6σ = 121.12 mV (126.69 mV at the CI upper bound). The restricted-set 164.4251 mV half-window exceeds both 6σ figures; the grid's 73.7384 mV half-window at ss/-40 °C does not (0.64× of 114.894 mV, 0.61× of 121.12 mV). Both campaigns are cited: the 2026-11-15 fit is the one issue #391 names, and the 2026-11-20 one supersedes it as the worse σ. Both σ figures come from the same four mismatch corners only (tt_mm/27 °C, fs_mm/27 °C, ss_mm/125 °C, sf_mm/125 °C; 1.8 V). Sampling differs by campaign: the 2026-11-15 fit used 40 draws per corner, seed 2026100981; the 2026-11-20 campaign (the current σ) used 64 draws per population, 1536 samples in total (6 measurements at n = 256 pooled), seed 20261120384 ([README](../sim/sense-mismatch/README.md) 'Campaigns'); the σ = 20.186 mV fit itself rests on 9600 samples per corner (25 levels × 384) in the threshold report. Neither covers the fifteen grid points: eleven combinations are unsampled, namely all five -40 °C points (no σ measurement exists at -40 °C, where the separation collapses) and six at 27/125 °C (ff_mm/27, ff_mm/125, fs_mm/125, sf_mm/27, ss_mm/27, tt_mm/125 °C), and no bound on σ there is recorded. (3) Gaussian reading: the threshold is on *full* separation, so at equality an ideal centred reference gives each stored state only a 3σ decision margin; the ~1e-9 figure applies to a 6σ *decision* margin. Here the half-window is 164.4251 mV against 6σ = 121.12 mV (the current σ; 114.894 mV on the superseded 2026-11-15 fit), so on the restricted set the per-decision comparison holds at a centred reference, but on the Q6 grid it does not (73.7384 mV, 0.61× of 6σ at ss/-40 °C). The written test at equality implies a one-sided per-decision error of about Φ(-3) ≈ 1.3e-3 under a Gaussian model, against Φ(-6) ≈ 1e-9 for a 6σ decision margin. The Gaussian tail and bit-error rate are unvalidated. **Reference placement:** the committed decks ([`sense_mismatch.spice`](../sim/sense-mismatch/sense_mismatch.spice), [`sense_mismatch_cell.spice`](../sim/sense-mismatch/sense_mismatch_cell.spice)) fix the reference at 0.8 V (an ASSUMPTION; the cell deck also defines a 0.85 V reference, `vref_050`, alongside its 0.8 V `vref_100`), so the centred half-window is a geometric calculation, not a measured one. The centring level, 0.734503 V in the restricted set's minimizing group (fs/27 °C, refresh-bound; on the Q6 grid the binding 2a-passing group is ss/-40 °C, whose field reads 0.8252229 V), is carried in a summary field named `candidate_reference_v_UNVALIDATED`. A real column has one reference, not one per group, and `single_reference_exists: true` in the summary is a per-group feasibility flag (true for all 30 groups), not a grid-wide one. One reference serving the 28 2a-passing groups leaves a common half-window of 73.6121 mV (0.61× of 6σ = 121.12 mV; the per-group 73.7384 mV above is a fair proxy among 2a-passing points), but if the same reference must also serve the 2a-failing fs/-40 °C point the common half-window collapses to 12.1358 mV (0.10× of 6σ, 0.60σ). At 0.8 V, over the 20 restricted groups the stored-'0' side binds: the minimum stored-'0' sense level is 0.898735 V (ff/27 °C, refresh-bound), a 98.735 mV per-state margin, which is 5.16σ against 19.149 mV, 4.89σ against 20.186 mV and 4.68σ against 21.115 mV, all below the 6σ per-decision level. On the full grid the stored-'1' side binds at cold: ss/-40 °C, refresh-bound, has a 48.5156 mV margin (2.40σ against 20.186 mV), and at fs/-40 °C the stored-'1' sense level (0.8744372 V) sits above the 0.8 V reference, a -74.4372 mV margin (wrong side, not a margin). The grid's stored-'0' minimum is 98.7087 mV at ff/-40 °C. These are per-decision readings that the written full-separation threshold does not test. The per-decision proxy pass therefore depends on relocating the reference, which is an outstanding input (section 4). (4) **Not covered — read-path spread:** latch σ excludes read-device (M_RD) mismatch (`read_device_spread_folded_into_latch_sigma: false`). The [end-to-end cell study](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) (fs_mm/27 °C only) measures a delivered-differential spread of 121 mV (50 mV reference) / 126 mV (100 mV reference) at a 0.90 V stored '1', against 16.3 mV latch σ at that corner ([README](../sim/sense-mismatch/README.md) 'Results: read device and column'). The same study also measured an end-to-end decision error: at the 100 mV reference, a 0.90 V stored '1' resolved 159/160 at fs_mm/27 °C, a measured one-sided decision error of 6.25e-3 ([README](../sim/sense-mismatch/README.md) lines 223-224). This is a result, reported as measured, with its scope: fs_mm/27 °C only, 160 trials, 100 mV reference, and a sample too small to resolve rates much below the README's own caveat that "0 errors" there means at most 1.85 % per decision (one-sided 95 %, 160 trials; README line 234). It is 4.6× the ~1.3e-3 implied at equality by the written test and about six orders above the ~1e-9 in the ASSUMPTION cell, and it is not converted into a threshold. Dividing by a total σ of that order is *not* shown to pass: no total-offset comparison is made here and it is an outstanding input (section 4). (5) Freshness: these Monte Carlo records are classed Historical in [`docs/pdk-requalification-inventory.md`](../docs/pdk-requalification-inventory.md) (G3, freshness "none", owner #170, explicitly not re-run, per the inventory; the reports' own records carry the worker stamp `f6eeac7`, but their `pdk_stamp_comparison` is `not_comparable` (client stamp unavailable), so there is no stamp *match*); their `models_lib_sha256` (`48de7c67…`) equals that of the `f6eeac7`-stamped loaded-column run (read from the per-job report [`klt_report_lc_refresh_bound_sel0_20261114T091445Z.json.gz`](../sim/loaded-column/results/klt_report_lc_refresh_bound_sel0_20261114T091445Z.json.gz), `pdk_stamp_comparison` match; the summary file does not carry the field), and the netlist hashes match the cited summaries, but a re-run stamp is still outstanding. Recording this PROPOSED partial-evidence note does not promote `sim/sense-mismatch/` to a stamp-matched reference record: the inventory's entry for it (`docs/pdk-requalification-inventory.md` line 67: "Cited by: none", "re-run only if promoted to reference") predates #384 and the November worker-`f6eeac7` runs, and a stamp-matched `f6eeac7` re-run plus inventory reconciliation remain outstanding before row 2e can be graded as met or ratified. Capacitor-family mismatch is unconfirmed. Array yield, bit-error rate and extracted-macro margin remain unvalidated (`offset_yield_validated: false`). |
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
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | RESTRICTED, mismatch Monte Carlo | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | Planned: extension of #81 |

## 4. Which conditions depend on outstanding evidence

A condition marked here cannot be graded, or its threshold cannot be
finalized, until the named input exists. Until then the condition stays a
PROPOSED statement and any report against it is labelled provisional. Where a
row carries a partial-evidence note, the note is bounded to the evidence it
names and is not a grade of the row's full condition.

| Outstanding input | Conditions that depend on it | Why |
|---|---|---|
| **Bitline capacitance** (`C_RBL` is a 10 fF ASSUMPTION; extraction is #80) | 2a, 2b, 2c, 2e at extracted load, 3c, 6a, 6b, 6c, 6d | Every separation, latency and `t_row_refresh_op` figure scales with the read-bitline load; the ss/-40 C result was already shown sensitive to `C_RBL` and `t_sense` |
| **Offset statistics beyond the sampled set** | 2e, 6d; indirectly 2a | The latch fit in row 2e covers four of the fifteen grid points at the assumed 10 fF load; the eleven unsampled combinations (all five -40 °C points, plus ff_mm/27, ff_mm/125, fs_mm/125, sf_mm/27, ss_mm/27, tt_mm/125 °C) need mismatch measurements, or a physical bound showing the sampled corners cover them. The fs/-40 °C row-2a failures are reported as failures (Q4, Q6), as is the ss/-40 °C, refresh-bound row-2d failure (stored-'1' level before read 0.898945-0.899000 V, below 0.9 V, although 0.902289 V after write); that point is the smallest separation passing row 2a, so it is not a clean pass of rows 2a-2d. Total offset (latch plus read-device spread, measured end to end at fs_mm/27 °C only) is not compared with the separation. Reference placement is also open: the committed decks use a fixed 0.8 V reference, where the per-state margin is below the 6σ per-decision level (stored-'0' 98.735 mV on the restricted set; stored-'1' 48.5156 mV at ss/-40 °C and -74.4372 mV at fs/-40 °C on the grid; a reading row 2e's full-separation threshold does not test), and the centred level is unvalidated (about 0.7345 V, `candidate_reference_v_UNVALIDATED`, is the restricted-set fs/27 °C minimizing group's level; the Q6 grid's binding 2a-passing group, ss/-40 °C, reads 0.8252 V). Extracted-load mismatch evidence is outstanding (planned: extension of #81; `offset_yield_validated` is `false` in the committed summary) |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | RESTRICTED is a proposal; if rejected or changed, all sets change |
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

- **Q1. Refresh margin versus the extracted `C_SN`.** The ratified 5.03 us
  interval is half of 10.06 us, which rests on the ASSUMED 1.106463 fF. The
  post-layout extracted `C_SN` (0.605354 fF) gives a single-cell retention of
  5.504 us at `sf`/125 C, so the ratified interval would carry about 1.09x
  margin, not 2x. Which governs the macro: re-derive and re-ratify the
  interval, or keep 5.03 us? Row 6b is written at exactly 5.03 us for that
  reason and may need a stricter dwell.
- **Q2. Offset yield target (resolved 2026-11-23).** The operator retained
  the 2026-10-09 placeholder. Row 2e requires the smallest passing row 2a
  separation to be at least 6 × input-referred offset σ. Applied to the
  full separation, at equality against a centred reference this is a 3σ
  margin per stored state, i.e. a one-sided per-decision error of about
  1.3e-3 under a Gaussian model, not a 6σ decision margin (see row 2e);
  the threshold value is unchanged. No array yield or
  bit-error target was set. [Operator ruling #391](https://github.com/2AMLogic/sky130-gcedram/issues/391)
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
- It does not claim any row is met at the macro level. A partial-evidence
  note on a row (for example row 2e) applies only to the evidence it names and
  is not a grade of the row's full condition; macro sign-off still requires
  both keys under section 6.
- It does not describe the macro as an SRAM replacement. A gain cell is
  dynamic: retention and refresh are the centerpiece, not a footnote.
- It uses public sources only: the shipped sky130 models, the committed
  netlists and write-ups in this repo, and the public Chipalooza pages cited
  in `docs/chipalooza/challenge-4-proposal.md`.
