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
section 6. If the keys do not ratify that range, pass conditions that specify
RESTRICTED use all 15 points (five corners at −40, 27 and 125 °C). Row 3c
then uses the slowest read across all 15. Q6 (section 7) grades items 2
and 6 on the full grid. **The −40 °C read target is not met** on the
10 fF `C_RBL` baseline. The operator retained that target and assigned the
cold-read failures to design work. [Operator ruling and recovery work (#534)][cold-read]
Retention quantities are always evaluated at the worst-case corner, `sf`/125 C
(ratified section 2), in addition to the set.

| # | Item | Quantity | Corner / temperature set | Pass threshold | Status | Testbench that will produce the evidence |
|---|---|---|---|---|---|---|
| 2a | Sense amplifier | Column-wide signed read separation `min V(rbl\|0) - max V(rbl\|1)` at `t_sense`, every row, all stored-pattern combinations of the other rows, at both ages (fresh; aged to the refresh bound) | RESTRICTED, plus `sf`/125 C aged | >= 0.1 V at every point; 64/64 cases simulated | ASSUMPTION (0.1 V is the Phase 3 placeholder, [cold-corner README](../sim/loaded-column/cold-corner/README.md) "Pass criteria"; carried, not promoted) | `sim/loaded-column/` and `sim/loaded-column/cold-corner/` (committed); re-run with the real sense cell loaded (a schematic-level sense latch exists, `design/sense_latch.sch`, #109, but has no layout, so the committed decks' ideal drivers are still the state of the evidence) |
| 2b | Sense amplifier | Stored-'1' latency to the 0.1 V droop; read disturb | RESTRICTED | Latency <= 10 ns for every stored-'1' case; read disturb <= 0.1 V | ASSUMPTION (placeholders from the same study; 10 ns and 0.1 V) | same as 2a |
| 2c | Sense amplifier | Correct-sign latch decision, full swing, with a stored-level at the *achievable* written level (not an idealized level) aged to the refresh bound | RESTRICTED | `\|d\|` >= 0.9 V at full swing, correct sign, within 5 ns of enable, every point; negative control (stored '0' never read as '1') passes | ASSUMPTION (decision criterion as stated in [`sim/sense-stage/README.md`](../sim/sense-stage/README.md) "Inputs") | `sim/sense-stage/` (`request.json`, `analyze_sense_stage.py`, `test_sense_stage.py`) |
| 2d | Sense amplifier | Stored-'1' level after write and before read | RESTRICTED | >= 0.9 V, i.e. compatible with the ratified `delta_V` ASSUMPTION; otherwise `delta_V` must be re-ratified, not silently lowered | ASSUMPTION (a reading of the ratified `delta_V` = 0.9 V ASSUMPTION; `operating-range-decision-PROPOSED.md` section 3) | `sim/loaded-column/` (`v_sn1_preread`) |
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | All 15 Q6 points, both ages for row 2a and mismatch Monte Carlo for latch σ. RESTRICTED for the warm comparison. | **Full-separation rule (#391).** Smallest passing separation (2a) >= 6 x input-referred offset sigma, with σ taken at the worst corner (largest fitted σ over the grid). Report sample count, confidence interval on σ and unresolved tail. **Proposed per-decision rule (#466).** At the single committed reference, both the stored-zero and stored-one signed margins must reach 6 × that same worst-corner σ at every corner and age. The proposal awaits two-key ratification. | ASSUMPTION (2026-10-09 placeholder, retained by Q2). The conventional 6σ decision margin corresponds to about 1e-9 one-sided under a Gaussian model. Applying 6σ to the full separation gives a geometric margin of 3σ per state at equality with a centred reference. Reading that as Φ(−3) per decision also assumes zero mean offset; with mean offset μ the worse state has an effective margin of 3σ − \|μ\| under this model (the ss/-40 °C stored-zero fit gives μ = −3.347 mV, 95% CI −4.1084 to −2.587 mV). There is no array yield target. | **Proposed per-decision grade (#485): FAIL at all 30 points** at 0.825097 V, including both ages at −40 °C. [Committed grade](../sim/sense-mismatch/results/row2e_grade_20261203T195415Z.json) · [Threshold decision](row-2e-per-decision-threshold-decision-PROPOSED.md). **Design variant `rd_w_0p84` (#507, not adopted): FAIL at all 30 points.** With the read device `M_RD` widened from 0.42 to 0.84 µm and re-measured at the same reference with the same sampling, the worst-corner σ is 27.0815 mV at sf/−40 °C (95% CI 26.0712–28.1470 mV, 6σ = 162.489 mV), the 28 inside-window margins span 71.2041–72.7470 mV (1.2875–2.4076 mV below the baseline at every point), and fs/−40 °C stays wrong-sign at −31.1748 mV fresh and −33.7414 mV at the refresh bound. [Variant grade](../sim/sense-mismatch/row2e-variant/results/row2e_grade_rd_w_0p84_20261205T080141Z.json) · [Campaign, pre-registration and per-point table](../sim/sense-mismatch/row2e-variant/README.md). **Full-separation grade (#391): −40 °C target not met.** The 10 fF proxy fails row 2e on the Q6 grid. The smallest passing full separation is 147.4769 mV at ss/-40 °C at the refresh bound. At that corner the December stored-zero latch fit gives 6σ = 148.2006 mV (95% CI 142.6356–154.0626 mV). The interval spans the separation. Graded against the worst corner (the largest fitted σ on the 15-point grid, 26.928 mV at sf/-40 °C, 6σ = 161.568 mV, 95% CI 155.5968–167.8578 mV), the same 147.4769 mV separation falls **14.0911 mV short** and lies below the lower interval endpoint. The ss/-40 °C comparison is a same-corner diagnostic only; the worst-corner comparison is the grade. Both apply to the simulated storage-node capacitance of 0.672741 fF (an ASSUMPTION) with the 10 fF bitline load. **Restricted-range full-separation proxy passes at 10 fF.** The smallest separation over all ten warm points and both ages is 328.8502 mV (fs/27 °C aged). It is **2.18×** the worst December warm latch-only 6σ of 150.837 mV (sf/27 °C, 128 draws at each of ten points). The historical **2.72×** used the November 20 maximum of 121.12 mV across only four mismatch points (64 draws each, PDK stamps not comparable). The December centred-reference bench connected a four-row column to the latch and measured both stored states at all 15 Q6 points. At fs/27 °C it recorded 375/1536 stored-one errors at 0.8989448 V pre-read and 642/1536 at 0.8665059 V pre-read. The bench used those two levels at every point. They match the minimum aged pre-read levels at ss/−40 °C and fs/−40 °C, respectively. The other 13 points still lack a decision measurement from this bench at their own minimum aged level. At −40 °C its stored-zero control gave 2/1536 wrong bits at tt, 1/1536 at ff and 2/1536 at sf. The paired November UIC and December operating-point cell startup sweeps each cover only fs/27 °C (160 trials per setting). Both proxy grades are provisional. December has no `klt yield` report. Total offset remains ungraded. Latch σ excludes stored-one read-device spread and capacitor mismatch is unconfirmed. The Gaussian tail, array yield and extracted-macro margin remain unvalidated (`offset_yield_validated: false`). [Row 2e measurements](#row-2e-measurements) · [Cold-read design work (#534)][cold-read] |
| 3a | Refresh controller | Maximum time since last write or refresh of any row, in wall-clock time (clock cycles x clock period) | Behavioral: idle, saturating foreground traffic, seeded random traffic; clock period chosen so cycles map to time at the declared frequency | <= 5.03 us (about 5.029945 us) for every row under every scenario, including reset-to-first-refresh | **RATIFIED-CITED** ([`retention-refresh-budget.md`](retention-refresh-budget.md) section 7) | `digital/refresh-scheduler/` (`tb_refresh_sched.v`, `run_tests.sh`, mutation check `run_mutation.sh` must *fail* when the scheduler is broken) |
| 3b | Refresh controller | Foreground starvation: any request waiting while refresh is deferred, and refresh deferred by foreground | Behavioral traffic as in 3a. The scheduler has no PVT timing model. With the ASSUMED `N_ROWS` = 32 and `T_ROW` = `T_ACC` = 34 cycles, the longest request-to-accept wait (`max_stall`) in the [committed saturating run](../digital/refresh-scheduler/results/run_tests_2026-12-01_issue392_drain_accept.txt) spans one refresh burst after an external access. It measures `N_ROWS × (T_ROW + 1) + T_ACC − 1` = 1,153 cycles at both the 5,029-cycle ratified and 3,058-cycle extracted intervals. At the assumed 1 ns/cycle this is 1.153 us, with no timing-corner dependence in this example. The ratified 2T retention corner (`sf`, 125 C) sets the 5,029-cycle interval only. [`params.py`](../digital/refresh-scheduler/params.py) reads `retention_results.csv` and floors `t_retention / 2` in cycles | Zero starved refreshes; the worst-case foreground stall is **measured and reported** (in clock cycles; no operating clock is declared, so a wall-clock figure is given only at the repo's 1 ns/cycle time base, an ASSUMPTION that is not a clock-rate claim, and is restated once an operating clock exists) for the design's own `N_rows` and `t_row_refresh_op`. A macro-specific wall-clock figure is reported with the corner used for its row-refresh timing and the clock period used for the conversion stated next to it (the committed example's basis is in the corner column). The reported quantity is `max_stall`, the **maximum request-to-accept wait over every request issued in each declared scenario**, including the request outstanding when traffic stops: the bench stops issuing and drains it, or, if it is still unserved after the drain bound, reports its elapsed wait as a **lower bound** and the run is **INCOMPLETE and fails** (foreground service unresolved). An accepted-only maximum is not a pass. **No numeric latency bound is set** | ASSUMPTION (operator ruling 2026-11-23, option a, #392: report the measured bound; a numeric bound is deferred, see Q3) | `digital/refresh-scheduler/` |
| 3c | Refresh controller | Refresh bandwidth overhead `(N_rows * t_row_refresh_op) / refresh_interval`, evaluated with the *design's own* `N_rows` and the measured `t_row_refresh_op` at the slowest corner. **Graded restore criterion (operator ruling r33-q87, option a): 95 % of `SN_ref`, with the 90 % and 98 % figures reported beside it.** `SN_ref` is the in-deck reference write (SN from 0 V, ideal 1.8 V WBL, 20 ns WWL); restored '1' is a correct decision and SN(end) >= FRAC x `SN_ref`; restored '0' is a correct decision and SN(end) <= 50 mV; SN(end) is sampled 2 ns after the release edge (WWL fall + 2 ns guard). Sources and definitions: [decision record](macro-pass-conditions-restore-criterion-decision.md) | Slowest-read corner of the RESTRICTED set; `refresh_interval` = 5.03 us | <= 50 %. **Graded result at 128 illustrative rows, 10 ns sense (run `20261120T024342Z`): 55.98 % at 95 % (22 ns; ties at ss/27 C, ss/125 C, fs/27 C and fs/125 C), FAIL against the 50 % ceiling**; 48.35 % at 90 % (19 ns) and 68.71 % at 98 % (27 ns) are sensitivity only. The headline pairs the deck's 0.672741 fF `C_SN` with the interval derived from the assumed 1.106463 fF. At 22 ns per row the 5.029945 us interval gives 14.00 % at row 3b's assumed 32 rows and 27.99 % at 64 rows. Using the deck capacitance in the interval calculation gives 3.058260 us at unchanged testbench-geometry leakage, a capacitance-only sensitivity of 92.08 % at 128 rows and 46.04 % at 64. At 64 rows the 1.89 ns margin above the 22 ns release time assumes the next row can start during the 2 ns settling window. Burst overlap is untested. Serial settling gives 24 ns per row and **50.22 % (FAIL)** on that shorter interval. At the binding corners the nominal grid brackets release time between 20 ns (fails) and 22 ns (passes). The worst-cell array time is unmeasured. The generator measures the 0 V-start reference only at `REF_WB_S` = 20 ns (ASSUMPTION). The +3.00 % to +3.80 % increase from 20 to 50 ns belongs to the 0.9 V-start `op1` refresh sweep. It is a proxy for width dependence. The 50 ns `SN_ref` is unmeasured. With the searched-minimum sense (14 ns per row), 128 rows give 35.63 % at the assumed interval and 58.60 % on the capacitance-only sensitivity. The written level is below the 1.8 V assumed by the interval calculation. Its effect on retention remains unquantified. [Decision record](macro-pass-conditions-restore-criterion-decision.md) · [Capacitance proposal](c-sn-re-ratification-PROPOSED.md) | ASSUMPTION (rationale: leaves at least half of the bandwidth to foreground access; the formula is ratified, the limit is not; this is the cost the macro pays for density and is not hidden; the 50 % ceiling is kept per operator ruling 2026-11-23, option a, #392) | `sim/refresh-overhead/` (envelope, committed) fed by the macro's `t_row_refresh_op` once measured |
| 4a | SPI control | Function: single-address read, write, refresh-status read; first and last valid address; invalid opcode and invalid address rejected with a status/error; interrupted frame and reset recovery | Digital, behavioral (no temperature dependence) | Every self-checking test passes, and the deliberately-broken mutant fails | ASSUMPTION (command set, mode, clock limit, framing are provisional until checked against the published Challenge #4 brief) | Committed: #83 (closed), [`digital/spi-control/`](../digital/spi-control/README.md) — SPI-slave behavioral model and self-checking testbench; latest dated run 2026-11-11 (issue #273): 78 checks / 0 errors at both the `ratified` and `extracted` parameter bases and 8/8 mutation-check mutants killed; row remains **ungraded**: the ASSUMPTION (command set, mode, clock limit, framing versus the published Challenge #4 brief) is unresolved, and per-clause coverage of the quantity (interrupted frame, reset recovery, first/last valid address, invalid opcode and address rejection) is not assessed here |
| 4b | SPI control | Data preservation and refresh deadline during SPI traffic at the maximum SCK | Digital, behavioral, with the 3a scenarios overlapped | Zero corrupted data; 3a threshold (<= 5.03 us) still met while SPI is active | **RATIFIED-CITED** for the 5.03 us bound (section 7), ASSUMPTION for the SCK limit | #83 testbench combined with `digital/refresh-scheduler/` |
| 5a | Macro layout | Full-macro DRC | Corner-independent | `status: clean`, `violation_count: 0`, with the rule-deck coverage (layers checked, rules skipped) reported next to the result; a "clean" over a partial deck is reported as *informal*, not as a pass of this row | ASSUMPTION (the committed 4x4-array DRC report `layout/gain_cell_2t_array.drc.result.json` is `clean` but its `coverage` fields record `layers_checked` 10 of `deck_layers` 41, `rules_checked` 47, `rules_skipped` 106 and `unmodeled_rules` 347, so it is a partial-deck result; these counts are as produced by `klt` 0.9.2 with deck `sha256:36027b82...` (the report's `provenance`) and are tool- and deck-dependent: a later `klt` returns different totals, e.g. `deck_layers` 43 and `unmodeled_rules` 348 at `klt` 0.9.3.dev, so the report, not this cell, is the record; which deck counts as "full" is not settled here, and no deck is named as the full one. The pinned PDK (`docs/pdk-pin.md`, `open_pdks` `f6eeac7`) ships two sky130A KLayout DRC runsets that differ on gate rules: `sky130A_mr.drc` implements `poly.1a`, `poly.2`, `poly.3`, `licon.1`, `licon.6`, `licon.13` and `licon.17` but none of `poly.4`, `poly.7`, `licon.2`, `licon.5`, `licon.8`, `licon.11` or `licon.14`, while `sky130A.lydrc` implements all seven of those, and these rules bear on the floating storage-node gate; the report also records `layers_in_stream_without_rules` `67/5,68/5` (two layers present in the layout stream that the deck has no rules for) and `provenance.pdk` `null` (no PDK stamp on the record); choosing between the runsets is part of what is not settled here, and section 4 keeps the choice open; see the Q5 ruling in section 7) | Planned: committed macro GDS plus fresh `klt drc` result JSON under `layout/` (same format as `layout/gain_cell_2t_array.drc.result.json`) |
| 5b | Macro layout | Full-macro LVS and ERC | Corner-independent | LVS `match`, zero error-severity mismatches, 100 % of devices and nets matched; ERC clean; any warning-severity entries enumerated | ASSUMPTION (same reasoning; format as `layout/gain_cell_2t_array.lvs.result.json`, `layout/gain_cell_2t_array.erc.result.json`) | Planned: fresh LVS and ERC results for the macro GDS |
| 6a | Post-layout PVT | Write/read functional margin on the extracted macro | RESTRICTED (mismatch included for 6d) | Items 2a, 2b, 2c, 2d thresholds met on extracted views, every point; no "informal" substitution of ideal drivers | ASSUMPTION (inherits 2a-2d) | Planned: extracted-netlist `klt sim` request under a new `sim/` directory; not yet committed |
| 6b | Post-layout PVT | Retention/refresh margin: stored data survives a dwell equal to the ratified refresh interval, and the sense margin 6a still holds after that dwell | `sf`/125 C (worst case, ratified section 2) and the RESTRICTED set | Hold-and-read passes at dwell = 5.03 us at every point; the dwell at which the first failure occurs is reported and must be >= 5.03 us at `sf`/125 C | **RATIFIED-CITED** for 5.03 us (section 7); ASSUMPTION for "must hold at exactly the interval, i.e. no extra margin demanded here" (see Q1 on the 2x margin) | Planned: same as 6a |
| 6c | Post-layout PVT | Refresh closure on the extracted macro | RESTRICTED | 3a and 3c thresholds re-evaluated with extracted `t_row_refresh_op`, graded at 95 % of `SN_ref` with 90 % / 98 % beside it (r33-q87, option a; definitions in the [decision record](macro-pass-conditions-restore-criterion-decision.md)). **Open contract question: the committed controller waveform does not restore at any of the 10 corners (`sim/refresh-replay`, 0/10 at 0.90/0.95/0.98 for the unmodified RTL waveform; 10/10 only under the `rwl_late_hold` variant), so the 22 ns of the ideal analog sequence is not yet controller-achievable evidence.** Under the Q6 fallback ([decision](macro-pass-conditions-q6-fallback-decision.md)) item 6 grades on the full 15-point grid, so this criterion must also be evaluated at -40 C. **The 95 %-of-`SN_ref` criterion is graded only at the >= 27 C points of the committed run: no `SN_ref` is measured at -40 C, and a purely relative criterion certifies no absolute retention margin where `SN_ref` itself falls with temperature. Grading at -40 C waits on an `SN_ref` measurement there, or on an absolute SN floor ratified by decision record** | **RATIFIED-CITED** (5.03 us) / ASSUMPTION (50 %) | Planned: same as 6a plus `digital/refresh-scheduler/` |
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | RESTRICTED, mismatch Monte Carlo | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | Planned: extension of #81 |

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
the timing droop. Row 2d fails after write (0.869663–0.869714 V) and before
read (as low as 0.866506 V aged). At ss/-40 °C the aged group has the
smallest 2a-passing separation, 147.4769 mV, with a 73.7384 mV centred
half-window. It also fails 2d before read (0.898945–0.899000 V against
0.9 V), despite reaching 0.902289 V after write. The fresh ss group passes 2a, 2b and 2d with a 156.4954 mV
separation. Its own fresh stored-one level was outside the two levels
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
input capacitance to the assumed 10 fF, and its stored-zero fit excludes
the read-device spread seen on stored ones. Total offset is still ungraded.
The measured shortfall is part of the unmet −40 °C target. [Cold-read design work (#534)][cold-read] · [Centred-reference results](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

**Restricted-range proxy at 10 fF.** The smallest separation across all
ten RESTRICTED points and both ages is 328.8502 mV at fs/27 °C aged
(centred half-window 164.4251 mV). This corner passes 2a, 2b and 2d at
both ages. The column study alone cannot grade 2c. Across all ten warm
points in the December fit, the largest σ is 25.1395 mV at sf/27 °C
(95% CI 24.1992–26.1298 mV). The full separation clears the 150.837 mV
proxy threshold by a factor of 2.18. The 128 draws per point leave the
Gaussian tail unresolved. [December stored-zero fits](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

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

**Reference and cold decisions.** The latch-free per-group midpoints are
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
159/160 correct stored-one decisions (1/160 errors, 6.25e-3) and 126.6 mV spread
in delivered differential. In the December operating-point run, 0.90 V
*before read* fell to a mean of 0.7371 V at sense enable. It measured
114/160 correct (46/160 errors) at the same reference offset. Both cell
runs cover fs_mm/27 °C only. At equality the written full-separation test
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
| **Bitline capacitance** (`C_RBL` is a 10 fF ASSUMPTION; extraction is #80) | 2a, 2b, 2c, 2e, 3b, 3c, 6a, 6b, 6c, 6d | Every separation, latency and `t_row_refresh_op` figure depends on the read-bitline load. The 2e proxy assumes 10 fF. The ss/−40 °C result is sensitive to both `C_RBL` and `t_sense`. The four-row extraction gives 0.955559 fF. The macro load still needs extraction at the chosen row count. Row 3b inherits the load dependence through the macro's row-refresh time. |
| **Total offset and reference-generator offset at the applicable load** | 2e, 6d, indirectly 2a | All 15 Q6 points have a December stored-zero latch fit at the assumed 10 fF load. The December campaign lacks a seeded-degradation run and a `klt yield` report with a sample-size verdict and Clopper–Pearson yield bound. At the committed reference its stored-zero control returned a one in 2/1536, 1/1536 and 2/1536 trials at tt, ff and sf respectively, all at −40 °C. The summary records `row_2e_graded: false`. A total-offset comparison still needs the stored-one read-device spread and the physical reference generator's offset. The December deck simulates an ideal 0.825097 V source. The stored-zero sweep fits σ near 0.90 V input common mode. The fixed reference puts the nominal stored-zero common mode at 0.8625 V, where the trials measure decision probability. At the 0.8989448 V pre-read level, stored-one P(correct) is 0.662 at ss/−40 °C, 0.385 at fs/−40 °C and 0.756 at fs/27 °C. At 0.8665059 V it falls to 0.165 at fs/−40 °C. A sense-stage bench already uses the four-row extracted 0.955559 fF load. Mismatch characterization at the applicable extracted macro load remains outstanding (extension of #81, `offset_yield_validated: false`). [Four-row sense-stage bench](../sim/sense-stage/sense_stage_crbl_ext4row_p244_l293.spice) |
| **Centred mismatch campaign controls and systematic offset** | 2e | The centred campaign declares no mismatch-disabled control, no seeded-defect control and no row-scoped `klt yield` record, so deck or fit asymmetry could contribute to the inferred mean offset. The stored-'0' probit fit against the nominal probe differential (`probit_fit_nominal_d`) gives a mean of -4.3228 mV and a sigma of 26.928 mV at sf/-40 C. Across the grid its mean ranges from -4.32 to +4.15 mV and its 95 % interval excludes zero at 13 of 15 corners. A pass claim needs both controls and a row-scoped yield record before budgeting the mean. The per-decision grade uses dispersion alone. The #466 record and its two keys must decide whether to budget the mean as `m >= 6 sigma + abs(mu)` or in a companion row, following sky130-comparator DR-007. |
| **Gain-cell dispersion at the refresh bound** | 2a, 2e | The loaded-column bench writes and ages 16 patterns and reads each of four selected rows. The refresh-bound margins use the minimum stored-'0' and maximum stored-'1' bitline sense voltages across those 64 cases per corner. At fs/-40 C the stored-'1' pre-read node spans 0.8665059–0.8665560 V. The maximum stored-'1' bitline sense voltage is 0.8744372 V, giving a margin of 0.825097 V − 0.8744372 V = −49.3402 mV. The separate centred mismatch trials impose 0.8989448 V and 0.8665059 V as their two stored-'1' pre-read levels at every corner. The column bench uses one nominal `C_SN` of 0.672741 fF. Its pattern extrema leave the cell-to-cell contributions of write-device leakage and storage capacitance unquantified. The row 2e latch sigma excludes both sources of variation. This limitation also applies to the grade's `unresolved_tail.not_in_sigma` disclosure. [Loaded-column summary](../sim/loaded-column/results/summary_20261114T091445Z.json) · [Centred mismatch summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | Two-key range ratification is pending. Q6 grades items 2 and 6 on the full grid, including the unmet −40 °C target. |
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

## 7. Operator questions and rulings

- **Q1. Refresh margin versus the extracted `C_SN`.** The ratified 5.03 us
  interval is half of 10.06 us, which rests on the ASSUMED 1.106463 fF. The
  post-layout extracted `C_SN` (0.605354 fF) gives a single-cell retention of
  5.504 us at `sf`/125 C, so the ratified interval would carry about 1.09x
  margin, not 2x. Which governs the macro: re-derive and re-ratify the
  interval, or keep 5.03 us? Row 6b is written at exactly 5.03 us for that
  reason and may need a stricter dwell.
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
- **Q3a. Restore criterion for rows 3c and 6c (resolved 2026-12-09).** Operator
  ruling `r33-q87`, option a (#578): grade at 95 % of `SN_ref`, report 90 % and
  98 % beside it. The 0.95 is ruled, not derived. It does not make 3c pass
  (55.98 % at 128 rows against the 50 % ceiling). No threshold changes. See the
  [decision record](macro-pass-conditions-restore-criterion-decision.md).
- **Q4. Whether the 0.1 V, 10 fF, 10 ns, 0.9 V and 5 ns values stay as
  placeholders** or are replaced once #80 and #81 land. This record carries
  them forward only so something is gradable now.
  **Answered 2026-11-23 (#393): keep.** Operator ruling, option `a`: every
  placeholder stays exactly as written and results are graded against them,
  reporting pass or fail. The extracted 0.955559 fF `C_RBL` is evidence beside
  the 10 fF basis, not a threshold change; re-deriving thresholds at it
  remains a two-key ratification matter (section 1 rule). At fs/−40 °C the aged
  10 fF baseline reaches only 24.4799 mV against the 0.1 V threshold.
  Recovering the missing margin is design work under [#534][cold-read].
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
  **2026-12-03 operator ruling (`r24-gcedram-cold`, option 1).** Keep
  −40 °C as the target. Its status is **not met**. The operator assigned the
  cold-read failures to design work without granting a waiver or relaxing
  the operating range. [Ruling and cold-read recovery (#534)][cold-read]
- **Q7. Supply.** All committed grids are `VDD` = 1.8 V only. Is a supply
  tolerance band required before item 6 is graded?

[cold-read]: https://github.com/2AMLogic/sky130-gcedram/issues/534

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
`V_GS` 0..1.95 V validity range.

| Row | With the boost (conditional, not adopted) | Without it (baseline) |
|---|---|---|
| 2a | pass, 30/30 groups: minimum separation 432.3 mV (sf/125 C fresh); with the real latch loaded, >= 419.2 mV at the enable instant | fs/-40 C fails: 26.7 / 24.5 mV |
| 2b | pass, 30/30: maximum stored-'1' latency 1.24 ns, maximum read disturb 59.0 mV (sampled 24.5 ns after select) | fs/-40 C: 32/32 stored-'1' cases never reach the droop |
| 2c | pass, 30/30 groups, 1920/1920 cases at the achieved pre-read levels: stored '0' from \|`d_in`\| >= 74.2 mV in <= 0.315 ns, stored '1' from \|`d_in`\| >= 341 mV in <= 0.117 ns; negative control 30/30 | not graded (the baseline's cold levels are the failing input) |
| 2d | pass, 30/30: minimum pre-read stored '1' 1.0269 V (fs/-40 C, refresh bound) | fs/-40 C 0.8697 / 0.8665 V; ss/-40 C aged 0.8989 V: below 0.9 V |
| 2e | **Boosted mismatch ungraded.** The row specifies the smallest passing bitline separation (2a) versus six offset sigmas. The minimum boosted latch-free separation is 432.3 mV. | #507's first lever, the read-device sizing variant `rd_w_0p84` (not adopted), fails at all 30 points, 1.29–2.41 mV below the baseline margin at every inside-window point. The boosted variant's own mismatch campaign has not been run. |

For #507's per-decision diagnostic, the 30 boosted groups have latch-free
stored-zero minima of 73.61–74.02 mV (`V0_min − 0.825097 V`). With the
latch attached, group minima of stored-zero `V(rbl) − V(ref)` at enable
span 74.19–94.02 mV. The 161.6 mV comparison is six times the baseline
worst-corner offset sigma of 26.93 mV. The boosted path needs its own offset
characterization. [Baseline offset evidence](../sim/sense-mismatch/README.md)

Row 2d grades the absolute 0.9 V floor after write and before read. At
sf/125 °C the minimum after-write headroom to that floor is 0.3232 V in the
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

**Status of -40 C after this evidence: still not met.** Rows 2a to 2d pass
only with a variant that is not adopted, whose 2.0 V gate stress is
unresolved, with no extracted-load evidence, and row 2e is ungraded. The cost
estimate assumes the same 5.859/14.788 µm NMOS/PMOS driver on both rails.
The 1 ns loaded-edge target is unverified. For 4 × 1024 the estimate includes 11.9–87.1 µm² per row for the level shifter,
2863 µm² for the shared reservoir at 0.1 V ripple and 30.2 µm² for the flying
capacitor. Switching adds 0.919 pJ per write before conversion loss and
0.413–1.105 µW per row at refresh-only activity. At 1024 rows the 4.91 ns
row slot is shorter than the 20 ns write pulse.
