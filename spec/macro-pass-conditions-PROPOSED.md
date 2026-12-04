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
  re-run with that explicit bitline capacitor on the #293-corrected latch (#357): design card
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
  both raw reports carry the same executed stamp. These November studies and
  the November 20 stage-only fit (#384) are historical. The latter used 64
  draws at each of four warm corners (seed 20261120384), detected its seeded
  defect, and found a worst fitted σ of 20.19 mV at `sf_mm`/125 °C (95% CI
  19.31–21.11 mV). At an imposed +150 mV input, each of six replicas reached
  a final differential of at least +0.9 V (a stored-'0' decision) in 256/256
  draws pooled across the four corners. The 95% lower confidence bound for
  that event is 98.57% **per replica**. The December fit below covers 128
  draws at each of 15 points.
  [November campaign](../sim/sense-mismatch/results/klt_report_row2e_20261120T203548Z.json) ·
  [Pooled yield report](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.json)

### Cold-read target and evidence, 2026-12-03

**The −40 °C read target is not met.** The operator retained −40 °C as the
target and assigned recovery to [design issue #534](https://github.com/2AMLogic/sky130-gcedram/issues/534).
The failures below remain on the 15-point grading grid for items 2 and 6.
The 27/125 °C subset cannot establish a cold pass or waive the target.
[Operator ruling on #397](https://github.com/2AMLogic/sky130-gcedram/pull/397#issuecomment-7370929032)

At `fs`/−40 °C, row 2a requires at least 100 mV of separation and row 2b
allows at most 10 ns from select for the stored-'1' bitline to fall 100 mV
below its sampled pre-read voltage. October timed that crossing separately
for each floating bitline. November timed a fixed 0.800 V crossing
(`VRBL − DV_LAT`, from the nominal 0.900 V precharge).
For each selected and unselected storage node, both column benches report
the change between two recorded samples. In the aged runs the first is at
5048.445 ns, before precharge release at 5048.945 ns and read select at
5050.945 ns. The second is at 5075.445 ns, 0.5 ns before the end of the
20 ns read pulse plus 5 ns tail. The reported change therefore includes
any coupling at precharge release. To grade fixed-pulse
disturb, compare each node immediately before select with the same node
at select + 25 ns. Sample both endpoints or bound the voltage error at
each missing endpoint. The committed difference leaves that grade open.
Values in each pair are **fresh / aged** at 1.8 V with ideal periphery. Both column
campaigns wrote rows 0–3 at 25 ns intervals. In the `refresh_bound` cases,
both benches measured from the start of the selected write wordline's fall
to the start of read select. The ages were **5.029945, 5.004945, 4.979945 and
4.954945 µs** for rows 0–3, respectively. Only row 0 reached the campaign
bound on that convention. In the fresh group the four row ages were 89, 64,
39 and 14 ns. Measured from wordline fully low, row 0's aged dwell was
**5.029845 µs** (100 ps shorter). On these equal 100 ps linear ramps,
the two falling half-supply crossings used for row 6b give row 0 a dwell
of 5.029945 µs. The two 10 fF runs used different
storage-node capacitances.
[Row 2b latency definition](../sim/loaded-column/README.md) ·
[November timers and node samples](../sim/loaded-column/klt/request_lc_refresh_bound_sel0.json) ·
[October timers and node samples](../sim/loaded-column/extracted-crbl/gen_column_klt.py) ·
[October aged deck timing](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_refresh_bound.spice) ·
[November per-row ages](../sim/loaded-column/results/loaded_column_results.csv) ·
[October per-row ages](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz)

| Column run and read-bitline load | Row 2a separation (mV) | Row 2b worst latency (ns) | Result at both ages |
|---|---:|---:|---|
| November baseline, 10 fF | 26.7021 / 24.4799 | Fixed 0.800 V never reached in 32/32 stored-'1' cases at each age | 2a and 2b fail |
| October control, 10 fF (`ref_crbl_10f`) | 18.384 / 16.733 | 100 mV fall from pre-read never reached in 32/32 stored-'1' cases at each age | 2a and 2b fail |
| October sensitivity, 2 fF (`crbl_2f`) | 81.126 / 74.869 | 12.164 / 13.305 | 2a and 2b fail |
| October four-row extraction, 0.955559 fF (`crbl_ext4row`, design card) | 110.545 / 102.376 | 8.360 / 9.145 | Meets separation and latency on the four-row October worker (`c6d73a3`, ngspice 46) only. Both are ungraded on the project pin (`f6eeac7`, ngspice 47). The recorded node changes are below 100 mV. Disturb between the specified endpoints remains ungraded. |

In all 128 fresh and aged four-row design-card cases at `fs`/−40 °C, the
selected node moved **119.142–150.105 mV** from pre-read to the sense
instant (10 ns after select). At 24.5 ns after select, the largest absolute
changes from the early baseline were **14.690 mV** on a selected node and **14.693 mV**
on an unselected node. Both are below 100 mV at that sample.
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz)

The November baseline's minimum separation on the 27/125 °C subset was
328.8502 mV at `fs`/27 °C in the aged group. On this write schedule the
October four-row design-card variant met the older worker’s campaign checks at 30/30
corner-age points. To establish a pass at the deadline for every row, each
selected row must be tested at the bound or row 0 shown to bound the others.
At 2 fF on the same design card and storage capacitance, only 28/30 cleared. The
eight-row extraction already measures 2.115901 fF of wiring alone. The
row-scaling fit reaches 10 fF at about 35 rows if the same geometry is
extrapolated. Neither measurement establishes the macro load.
[November column summary](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[October variants and per-point criteria](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json) ·
[Extracted wiring and row-scaling fit](../layout/gain_cell_2t_array.parasitics.summary.json)

The October worker ran `open_pdks c6d73a3` and ngspice 46 (the raw
`klt_report_*.json.gz` files' worker field
`environment.remote.worker_environment.pdk.stamp_text`; their client-side
`provenance.pdk.version` reads `f6eeac7`). The October case CSV lists `c_sn_ff = 0.605354`
for every variant. That field is stale except for the 10 fF control.
For each variant and age, the CSV's `netlist_sha256` matches the SHA-256 of
`decks_p244/<variant_id>_<age_label>.spice`. The executed decks set
`.param C_SN` to 0.605354 fF for the 10 fF control and 0.672741 fF for
the four-row design card, layout card, 2 fF and write-disabled variants.
The four-row design-card hashes start with `d4aa08838ac3` (fresh) and
`ae0f0dda765b` (refresh bound). The summary lists all ten full hashes under
`fleet_jobs`. [October case CSV](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[Executed decks](../sim/loaded-column/extracted-crbl/decks_p244) ·
[October job hashes](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json)

The storage-node voltage controls the read-transistor current discharging
the bitline. In the constant-capacitance estimate, the voltage change is
`ΔQ/C_SN`. The extracted `C_SN` counts wiring only. The transient decks
also include the transistor models' voltage-dependent terminal charges.
The 85.643 mV difference between the aged control and four-row
results therefore includes changes in both `C_SN` and `C_RBL`. The November
baseline used 0.672741 fF, `open_pdks f6eeac7` and ngspice 47. The two
aged 10 fF results differ by 7.747 mV across those three changes, more than
the four-row result's 2.376 mV clearance. The studies do not isolate the
cause. At `fs`/−40 °C the four-row load is the largest tested load to meet
both limits. At 2 fF, already below the wiring load of eight rows, both
checks fail. Repeat the four-row cases on the project pin to grade
separation and latency there.

**Row 2d also fails at cold.** The October campaign's `PASS` flag covers
separation, latency and disturb sampled 24.5 ns after select. It omits the
0.9 V stored-'1' floor.
The October four-row design-card bench sampled the selected node after all
four writes at simulation time **99.5 ns** (`aw`, 0.5 ns before the scheduled
hold began). At `fs`/−40 °C, row 0 of word `0001` measured 1.009340 V as
its write wordline started falling at 21 ns and 0.869663 V at the common
sample. Across both ages, all 64 selected stored-'1' cases cleared 0.9 V
at their own wordline fall and all 64 fell below it at the common sample.
The October pre-read node samples were taken at **107.5 ns fresh** and
**5048.445 ns aged**. Precharge release began at 108 and 5048.945 ns,
respectively. The selected read wordline began falling at 110 and 5050.945 ns.
At the recorded samples, the design-card minima were 0.869658 V fresh and
0.866505 V aged at `fs`/−40 °C, and 0.898944 V aged at `ss`/−40 °C.
The layout card gave 0.874427 V at the aged sample at `fs`/−40 °C.
In the November 10 fF baseline at `ss`/−40 °C, the aged stored-'1' minimum
was 0.9022886 V after write and 0.8989448 V at the early sample, both on
row 0 of `0001`. The excursion below the floor precedes select by 2.5 ns.
Its pre-select grade is open. At `fs`/−40 °C the November post-write
minimum was 0.8696633 V at both ages, independently establishing the cold
floor failure.
On the restricted set, the October design card (`c6d73a3`/ngspice 46)
gave a minimum of 0.934665 V at the aged sample. Grading the floor
immediately before select requires a sample there or a voltage bound
across the intervening 2.5 ns.
The four-row 2d floor remains ungraded on the project pin (`f6eeac7`/ngspice 47).
[Fresh samples](../sim/loaded-column/extracted-crbl/decks_p244/request_crbl_ext4row_fresh.json) ·
[Aged samples](../sim/loaded-column/extracted-crbl/decks_p244/request_crbl_ext4row_refresh_bound.json) ·
[October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[November column cases](../sim/loaded-column/results/loaded_column_results.csv)

The December cold-read campaign reproduced the aged `ss` minimum of
0.8989448 V and scored 2d at that early sample. Its assist counts use
the same pre-select and disturb samples as the baseline. On its 30
corner-age groups the −0.2 V read-wordline assist cleared 2b in 30 and
2d in 27. The 2.0 V write-wordline assist cleared both in 30. These are
campaign grades. Disturb at the specified endpoints and the floor
immediately before select still need samples or bounds. The baseline
`fs` post-write floor failure stands independently.
[Cold-read campaign and sampling limits](../sim/loaded-column/cold-read/README.md) ·
[Assist grades](../sim/loaded-column/cold-read/results/grades_20261203T100915Z.json)

**Row 2e, full-separation proxy.** The November column's minimum separation
across ten warm points was 328.8502 mV. The stage-only study fitted offset
at four of them (`tt`/27, `fs`/27, `ss`/125 and `sf`/125 °C). The separation
exceeded 6 × 19.149 = 114.894 mV for those four fits. The remaining six
points lacked November fits, so the ten-point historical grade is unverified.
The December deck's largest warm σ was 25.1395 mV at `sf_mm`/27 °C, one
of those six points, giving 150.837 mV at 6σ across the ten warm points.
On the Q6 grid, 28 of the 30 November `column_all_rows` corner-age groups
clear the 100 mV separation threshold on the staggered write schedule.
These counts come from the individual groups. The November summary's
`threshold_check` lists a null minimum and zero failing groups.
Only row 0 reached the campaign bound measured from the start of wordline
fall. Grading 2a at the deadline requires testing each row there or showing
that row 0 bounds the others.
The smallest separation among the 28 groups is **147.4769 mV** at
`ss`/−40 °C in the aged group. The December centred-reference column-and-latch deck sampled
128 draws at each of 15 points. For the proxy, the stored-'0' fit
(`probit_fit_nominal_d`) uses the nominal precharge voltage minus the
programmed reference voltage. Its largest σ occurs at `sf_mm`/−40 °C,
where μ = **−4.3228 mV** and σ = **26.928 mV**
(pointwise 95% CI on σ at that corner 25.9328–27.9763 mV). The historical cross-bench comparison **fails by 14.0911 mV**
(147.4769 mV versus 161.568 mV at 6σ). The two benches present different
loads. The latch-connected Q6 proxy remains ungraded. Quantifying the full decision margin requires the
stored-'1' read-path variation. The [row 2e measurements](#row-2e-measurements) give the Q2 proxy grades from #429.
[November column groups](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[November stage fit](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) ·
[December centred-reference fit](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

The December study fixed its reference at **0.825097 V**, the midpoint of the
common bitline window across the 28 groups clearing 2a (half-width 73.61215 mV).
It records `reference_validated: false`. Including the two excluded
`fs`/−40 °C groups (fresh and aged) gives a 30-group midpoint of **0.886573 V**
and a half-width of **12.13575 mV**. The decision counts below use 0.825097 V.
[Reference selection and claims](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

The latch-free column represents the wire and sense input together with a
10 fF capacitor. The December deck attaches the latch to a bitline that
already has a 10 fF capacitor. At 1.8 V and `ss`/−40 °C, the November
aged column's highest stored-'1' bitline level was **0.7514844 V** for
row 0 of written pattern `0001` (rows 3–0). The selected storage node was
at **0.8989448 V** at the early sample, 2.5 ns before select. An
**illustrative local debug probe** with the latch attached and mismatch off gave 0.789 V. The corresponding margins below the
0.825097 V reference are **74 mV and 36 mV**. The study excludes
this probe from its grading evidence.
[November column cases, run 20261114T091445Z](../sim/loaded-column/results/loaded_column_results.csv) ·
[Column load assumption](../sim/loaded-column/README.md) ·
[Centred-reference deck](../sim/sense-mismatch/sense_mismatch_centred_ref.spice) ·
[Nominal loading comparison](../sim/sense-mismatch/README.md)

In the October `f00` column slice, switches between RBL/REF and the latch
inputs SBL/SREF start opening at 69.5 ns and finish at 69.6 ns. Latch
enable starts at 70 ns. At `fs_mm`/27 °C the sample standard deviation of
the change in SBL−SREF from 69.5 to 70 ns was 9.13 mV for stored '1', and
43 of 160 trials ended with the wrong polarity. These are measurements of
the October isolation deck on `c6d73a3`/ngspice 46.
[Isolation deck](../sim/column-periphery/isolation_mc.spice) ·
[Delivered inputs and decisions](../sim/column-periphery/results/isolation_mc_points_20261028T085441Z.csv)

At exactly 6σ of full separation, a midpoint reference places each state
3σ from the reference. For a zero-mean Gaussian offset, the illustrative
one-sided error is about 1.35 × 10⁻³ at 3σ per state and about 10⁻⁹ at 6σ
per state.

For the stored-'0' reference sweep, let `x` be the **measured** bitline
voltage minus the reference voltage at latch enable, in mV. At a fixed
`x`, the conditional probability of a stored-'0' error is Φ(−(x − μ)/σ),
where Φ is the standard normal cumulative distribution function. On this
axis use `probit_fit_din`, with **μ = −5.2666 mV and σ = 26.7708 mV**
at `sf_mm`/−40 °C. The fit describes the stored-'0' probe near its decision
transition at about 0.90 V input common mode. The committed 0.825097 V
reference puts the stored-'0' common mode at 0.8625 V, where the study
reports direct decisions and has no separate σ fit.
[Fit calculation](../sim/sense-mismatch/analyze_sense_mismatch.py) ·
[Study limits](../sim/sense-mismatch/README.md)

At the committed reference, the December run at `ss_mm`/−40 °C measured
**0/1536 stored-'0' errors** with all four nodes low and **519/1536
stored-'1' errors** with all four initialized to 0.8989448 V. At the
lower 0.8665059 V initialization, 688/1536 stored-'1' decisions were correct
at this corner (848 errors). The trials at 0.8989448 V share the selected-node voltage of the November `0001` case. The
error rate for that written neighbour pattern remains unmeasured. The
standard deviations of the enable-time differential were 0.0173 mV and
133.7116 mV, respectively. The stored-'1' count includes read-device mismatch.
[December test patterns](../sim/sense-mismatch/README.md)

At `fs`/−40 °C the **latch-free November column** gives a maximum stored-'1'
bitline level of 0.8722151 V fresh and 0.8744372 V at the refresh bound.
Subtracting each level from the committed 0.825097 V reference gives
signed margins of **−47.1181 mV fresh and −49.3402 mV aged**. At that same
reference the December latch bench at `fs_mm`/−40 °C measured **944/1536
stored-'1' errors at 0.8989448 V** and **1283/1536 at 0.8665059 V**.
For both counts the bench initialized all four storage nodes high at the
stated voltage. The fresh and aged margins come from the column write sequence.
Issue #485 tracks the per-decision re-grade
and issues #507 and #534 track cold-read recovery.
[November column groups](../sim/loaded-column/results/summary_20261114T091445Z.json) ·
[Centred-reference summary](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) ·
[Proposed per-decision criterion](row-2e-per-decision-threshold-decision-PROPOSED.md)

Row 2d grades the selected stored-'1' node against an absolute 0.9 V floor
after the pattern write and immediately before the selected read wordline
begins to fall. The usable-droop estimate compares the written
voltage with the lowest pre-read level that still resolves. At `fs`/27 °C
and 100 mV reference offset, the four-row design-card operating-point sweep
initialized all four storage nodes to the swept level. It failed at 0.80 V
and first resolved at 0.85 V. The analyzer takes its **0.9323276 V**
after-write minimum from the October 5 `phase2_baseline` column run at
**10 fF**. Subtracting the two swept levels from that minimum gives the
**cross-bench estimate of 0.0823–0.1323 V**. The October four-row design-card
column measured a minimum of **0.938086 V** at the shared 99.5 ns post-write
sample at the same corner. A measured usable droop requires a resolution
test with matching write and neighbour history.

On this cross-bench basis, both corrected-latch variants with the four-row `C_RBL`
fall short of the assumed `VDD`/2 usable droop at the 100 mV reference offset
at all ten 27/125 °C points. The later pre-read sweeps also report
`usable_dv_vs_vdd_half = violated` at every swept reference there. Q4 retains
the 0.9 V assumption.
[Analyzer's write-voltage source](../sim/sense-stage/analyze_sense_stage.py) ·
[October 5 baseline write minima](../sim/loaded-column/cold-corner/results/pass_fail_20261005T145658Z.csv) ·
[October four-row column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) ·
[Sense-stage results](../sim/sense-stage/README.md) ·
[Operating-point rerun](../sim/sense-opstart/README.md) ·
[Four-row design-card operating-point summary](../sim/sense-opstart/results/opstart_crbl_ext4row_p244_l293_summary_20261202T050123Z.json)

### Refresh margin evidence, 2026-12-03 (Q1 and rows 6b–6c)

At `sf`/125 °C the 2026-08-25 single-cell extraction gave 0.605354 fF and
a modelled 5.503841 µs dwell (1.09× the 5.03 µs interval). On 2026-10-28
the regenerated layout gave **0.672741 fF** and **6.116519 µs** (1.22×).
At the 4×4 array minimum of **0.538402 fF**, the same calculation gives
**4.8951 µs**. These are sensitivities from `C_SN × ΔV / I_leak` with 0.9 V
assumed droop. The extracted capacitances count wiring to ground and to
quiet neighbours. They exclude the read transistor's gate and the write
transistor's drain junction. The fixed 9.898880 × 10⁻¹¹ A leakage comes from
a bench that omits the drawn diffusion areas and perimeters. The wiring-only
times therefore give neither an upper nor a lower bound on retention.
At the same fixed leakage, 5.03 µs gives **0.740 V** of calculated droop at
0.672741 fF and **0.925 V** at 0.538402 fF.
The budget calls for evaluating device capacitance on the extracted netlist.
Adding the separate 0.553231 fF gate estimate risks double-counting poly
overlap. [Capacitance convention](retention-refresh-budget.md#95-assumptions-behind-b)

The geometry-matched off-state measurement at `sf`/125 °C gives
109.24 pA with the write-device drain at 1.8 V and gate, source and
body at 0 V. With the minimum wiring capacitance (`sn_3_0`, 0.538402 fF)
and constant current, a 0.9 V drop takes **4.44 µs**. A separate extracted
4×4 transient at the same corner measured **22.11 µs** for `sn_0_0` to fall
from its 1.210530 V hold-start level to 0.310530 V. During hold, WL and BL
were at 0 V, RWL at 1.8 V and RBL at 0.9 V, with stored-zero neighbours.
Both endpoints describe a 0.9 V *drop*. The absolute 0.9 V floor and
correct read at the deadline require the row 6b measurements.
[Geometry-matched leakage](../sim/leakage/geometry-matched/results/geom_leakage_points_20261016T0745Z.csv) ·
[Extracted-array transient](../sim/pex_bitcell_array/README.md)

At this same `sf`/125 °C point and 100 mV reference offset, the
four-row design-card operating-point summary combines a 1.216843 V write
minimum from the 10 fF bench with a 0.50 V failing and 0.55 V resolving
pre-read level. Its cross-bench usable-droop estimate is **0.6668–0.7168 V**.
Substituting just that range at 0.672741 fF and the same leakage gives
**4.532–4.871 µs** using the latch resolution limit. The separate 2d floor of 0.9 V
allows only 0.316843 V of droop from that example write, giving **2.153 µs**
under the same wiring-only, constant-current assumptions. Q1 needs matched
write, hold and read measurements on the extracted macro to establish the
available droop and margin. The 0.0823–0.1323 V estimate above belongs to
`fs`/27 °C.
[Operating-point sweep](../sim/sense-opstart/results/opstart_crbl_ext4row_p244_l293_summary_20261202T050123Z.json) ·
[Retention derivations](../sim/retention/results/retention_results.csv) ·
[Single-cell extraction record](c-sn-re-ratification-PROPOSED.md) ·
[Array capacitance sensitivity](../sim/retention/results/array_c_sn_comparison_20261028T070954Z.json)

In the November isolated write–hold–read bench, all 32 main cases at
`sf`/125 °C ended with the correct polarity and at least 0.9 V differential
swing at the nominal 5030 ns hold setting. Measured between the falling
0.9 V crossings of the selected write and read wordlines, the dwell was
**5030.100 ns**, 155 ps beyond the 5029.945 ns deadline.

The four-row closed-loop schematic at the same corner also tested a shorter
dwell. On cycle 1 the falling 0.9 V wordline crossings gave the same dwell
on all four rows at each setting. On row 0 the differences were
2521.15 − 21.05 ns and 5051.15 − 21.05 ns. The RTL arm used the unchanged
strobes and latch-hold adapter (`rtl_hold`). For a stored '1', restoration
requires a post-refresh voltage of at least 0.95 times the same-corner
reference write voltage.

| Cycle-1 cell dwell | Analog baseline cases read correctly and restored | RTL stored '1' read correctly | RTL stored '1' restored | Lowest RTL stored-'1' restore fraction |
|---|---:|---:|---:|---:|
| 2500.100 ns | 32/32 | 8/8 | 0/8 | 0.875899 |
| 5030.100 ns | 26/32 | 8/8 | 0/8 | 0.875603 |

The analog baseline wrote back the wrong bit in the six longer-dwell
failures. All 16 RTL cases read correctly for ten cycles at each setting.
From cycle 2 onward, the 2500 ns select-to-select period gave dwells of
2469 ns (analog) and 2470 ns (RTL) from the preceding write-back to read
select. The 5030 ns period gave 4999 ns and 5000 ns respectively. All eight
RTL stored-'1' cases missed the restoration criterion after every later
write-back in both runs. For example, at `sf`/125 °C in the 5030 ns
`ana_1111` sequence, row 2 should contain one. Cycle 1 read zero and
wrote back −0.0603196 V. Cycle 2 then read zero from a pre-read level of
0.0292956 V. This records persistent data loss in the refresh diagnostic
under 6c. The second dwell began after a wrong write-back and supplies no
independent measurement of retention of a written one for 6b.

The four-row transient uses 0.538402 fF of explicit wiring capacitance and
device models with drawn diffusion geometry. In the 5030 ns run at `sf`/125 °C,
the largest sampled interval loss for an RTL stored '1' was **0.30484 V**.
On row 0 of `rtl_1010`, the node fell from 1.40087 V after the first
refresh to 1.09603 V before the second read. The minimum pre-read level was **0.946947 V** on cycle 1
of that row and word. These schematic samples measure stored-node voltage
under repeated refresh with ideal drivers and active neighbours at 1.8 V.
Row 6b requires a hold-and-read at the interval on the extracted macro and
a first-failure dwell at `sf`/125 °C, each starting from a verified write.
The interval and its margin remain with Q1 (#208, PR #223).
[Isolated aged-read wordlines](../sim/aged-read/aged_read.spice) ·
[2500 ns wordlines](../sim/closed-loop-refresh/closed_loop_d2500.spice) ·
[5030 ns wordlines](../sim/closed-loop-refresh/closed_loop_d5030.spice) ·
[Isolated aged-read cases](../sim/aged-read/results/aged_points_20261118T201556Z.csv) ·
[2500 ns closed-loop cases](../sim/closed-loop-refresh/results/closed_loop_points_d2500_20261118T220449Z.csv) ·
[5030 ns closed-loop cases](../sim/closed-loop-refresh/results/closed_loop_points_d5030_20261118T220449Z.csv) ·
[Closed-loop refresh summary](../sim/closed-loop-refresh/results/closed_loop_summary_d5030_20261118T220449Z.json)

## 2. Ratified values this record consumes (not touched)

From [`retention-refresh-budget.md`](retention-refresh-budget.md) (RATIFIED):
2T topology (section 6); refresh-interval upper bound ~5.03 us at `sf`/125 C
(section 7, 2x margin ASSUMPTION); bandwidth formula
`(N_rows * t_row_refresh_op) / refresh_interval` (section 7); `delta_V` =
`VDD`/2 = 0.9 V remains an ASSUMPTION (section 8). Not ratified, and so not
fixed here either: `N_rows`, `t_row_refresh_op`, sense-derived margin.
For a clocked grade, the per-row time in this formula is the occupied
issue slot (`t_slot` in section 3). The analog benches report the
service-time estimate before clock rounding and controller turnaround.

For grading, use the unrounded `refresh_interval` from the August 20
`2T-min`, `sf`/125 °C retention row selected by `params.py ratified`.
Half of its `retention_time_s` is `1.005989e−5 s / 2 = 5029.945 ns`.
The 5.03 µs figure is rounded for display. Only the controller's integer
cycle limit is floored. [Retention CSV](../sim/retention/results/retention_results.csv) ·
[Scheduler conversion](../digital/refresh-scheduler/params.py)

## 3. Pass conditions, one row per item

Legend. **Status**: `RATIFIED-CITED (file section)` or `ASSUMPTION`.
**Corner set.** Grade items 2 and 6 on the **Q6 15-point grid** at 1.8 V. It covers
all five process corners (tt, ss, ff, sf, fs) at −40, 27 and 125 °C.
“RESTRICTED” denotes the ten 27/125 °C points in the proposed operating
range at the same supply. The Q6 ruling in section 7 applies while that proposal awaits
ratification. If the keys reject the proposed range, rows specifying RESTRICTED
use all 15 points, including the slowest-read corner for 3c. [Proposed operating range, section 6](operating-range-decision-PROPOSED.md)

The −40 °C target is **not met**. Section 1
gives the measurements by load and age. At `fs`/−40 °C the aged 10 fF
baseline misses row 2a (24.4799 mV separation). For row 2b both 10 fF campaigns record
32/32 missing stored-'1' crossings at each age, using November's fixed
0.800 V and October's pre-read-relative threshold. On the October four-row
design card at `fs`/−40 °C, the stored '1' already misses row 2d at the
common post-write sample (0.869663 V). The aged minimum at 5048.445 ns,
2.5 ns before select, was 0.866505 V.
The operator assigned
recovery to #534 and granted no waiver (2026-12-03, round 20261203-r24,
r24-gcedram-cold, option 1).
[Operator ruling on #424](https://github.com/2AMLogic/sky130-gcedram/pull/424#issuecomment-7370930574)

Retention quantities are always evaluated at the worst-case corner, `sf`/125 C
(ratified section 2), in addition to the set.

**Supply reporting rule (Q7, operator ruling 2026-11-23, #396).** Item 6 is
graded at `VDD` = 1.8 V only. Every graded item-6 result (6a-6d) must carry
the sentence "VDD = 1.8 V only; supply tolerance not studied" (or equivalent)
next to it, in the same table cell, summary or report line. No result may be
described as supply-tolerant. The write wordline and high bitline follow
`VDD`, so a lower rail can reduce the stored '1' level. At nominal supply,
the October four-row design-card run (`c6d73a3`, ngspice 46) measured a
minimum of 0.934665 V on the RESTRICTED grid (`fs`/27 °C, row 0, aged).
The 34.665 mV headroom above the 0.9 V floor applies at 5048.445 ns,
2.5 ns before select. If the aged node fell one millivolt per millivolt
of rail reduction, a 34.665 mV reduction (1.93% of 1.8 V) would consume
that headroom. The rail-to-node sensitivity and allowable rail variation
are unmeasured. Row 2d at the four-row load remains ungraded on
`f6eeac7`/ngspice 47.

**Measuring the column with the latch attached (2a, 2b, 2e, 6a, 6b and 6d).**
On the enabled read, record the array nodes RBL and REF and the latch
inputs SBL and SREF for both stored values just before the isolation
switches open and again just before regeneration starts. Report both
strobe times. For 2a and its inherited 6a/6b grades, sample array-side RBL
at `t_sense`, 10 ns after the selected read wordline starts falling. Form
one common window per column, corner and age. Its low edge is the maximum
RBL among stored ones and its high edge is the minimum RBL among stored
zeros, across all covered rows, words and legal switching and write histories.
Subtract the low edge from the high edge. For example, (zero, one) pairs
of (900, 790) and (840, 730) mV each span 110 mV, but their common window
is 840 − 790 = 50 mV and fails 2a. Record the row, word, history,
transition timing and voltage for each edge. The two edges can come from
different histories. For omitted cases, bound the zero minimum from below
and the one maximum from above before claiming a column-wide pass. Carry
this window into 6a and the aged 6b grade.
For 2b, time the first 100 mV fall of RBL from its sampled floating
pre-read voltage, starting at the same select edge. If regeneration begins
by `t_sense`, use a matched replay with regeneration disabled through
`t_sense` for 2a and any 2b crossing still outstanding. Preserve the isolation edge,
switches and their physical loading, precharge, select, cell and neighbour
history, and adjacent-line activity. The 10 ns limit measures column
development at 1.8 V on Q6. Macro clock-to-output
timing requires its own measurement.

For the delivered decision margin, use the **operational SBL−SREF**
immediately before regeneration (positive for '0', negative for '1').
At a common reference setting, report the smallest differential for '0'
and the largest for '1' across the covered cases. Report their difference
as the delivered window and record each case's input common mode
`(SBL + SREF) / 2`.

**Offset grade (2e and 6d).** The controlling signal is the smallest
passing row 2a window on array-side RBL at select + 10 ns. Compare it
with six times the worst fitted offset σ referred to that same RBL input.
Keep every failing 2a group visible. To refer a latch offset to RBL,
pair the 10 ns replay sample with the enabled trace's pre-regeneration
SBL−SREF while sweeping the input through the decision transition.
Characterize the transfer on the same physical load and at the delivered
common modes, with the operational reference, timing, isolation-switch
mismatch and charge injection. Use that transfer to express the decision
thresholds of the mismatch draws in RBL volts and fit their spread, or
demonstrate a conservative upper bound on the RBL-referred σ over the
covered states and histories. A bound establishes a pass only when the
row 2a window is at least six times that bound. If the
transfer or matching offset is unknown, leave 2e/6d ungraded.

In the short-dwell RTL schematic, row 0 starts select at 2521.10 ns and
latch enable at 2530.10 ns. Take the 2531.10 ns RBL sample in the replay.
Use the enabled read for the signed 2c decision and operational 2b disturb,
suppressing write-back through the disturb tail. In the archived latch-free
column, fresh `ss`/−40 °C separation measured 65.029 mV at 5 ns and
121.242 mV at 10 ns. [Short-dwell RTL strobes and latch](../sim/closed-loop-refresh/closed_loop_d2500.spice) · [Cold-column timing cases](../sim/loaded-column/cold-corner/results/pass_fail_20261005T145658Z.csv)

**Statistical coverage.** Rows 2e and 6d use mismatch Monte Carlo for the
latch-offset proxy. Report the fitted σ, confidence interval, sample count
and unresolved tails for each corner. A 95% confidence claim for the grid
maximum requires simultaneous bounds across the fits or a joint analysis.
The December fit uses stored-'0' instances. At the
committed reference and 0.8989448 V starting level, stored-'1' decisions
including read-device mismatch failed in 519/1536 trials at `ss_mm`/−40 °C
and 944/1536 at `fs_mm`/−40 °C. The November pooled yield report and its
seeded defect cover four warm corners. The December centred-reference deck
has neither a matching `klt yield` report nor a declared seeded-defect
control. Its summary records `row_2e_graded: false` and
`offset_yield_validated: false`. For yield evidence, run a paired forced-reference-offset control
with the same draws, verify it degrades the expected polarity, and attach
a `klt yield` report with nominal and control counts by corner and stored
value. Section 7 Q2
records the separate per-decision proposal.
[November yield and control](../sim/sense-mismatch/results/klt_yield_report_row2e_20261120T203548Z.json) ·
[December decisions](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

Global-corner results for 2a–2d and 6a cover only the tested devices,
loads, patterns and ages. They give no statistical bound on write level,
read current, separation, latency, disturb or latch decision. Row 6b also
lacks a worst-cell retention distribution across capacitance, leakage and
usable droop. A variation or yield claim needs joint cell and read-path
mismatch at the relevant corners and extracted loads, or a validated
conservative bound. The fixed-leakage capacitance sensitivity in section 1
leaves this gap open.

| # | Item | Quantity | Corner / temperature set | Pass threshold | Status | Testbench that will produce the evidence |
|---|---|---|---|---|---|---|
| 2a | Sense amplifier | Column-wide signed read separation `min V(rbl\|0) - max V(rbl\|1)` at `t_sense`, over rows, stored words and legal histories for each age (fresh or aged to the refresh bound) | Q6 15-point grid (−40/27/125 °C), including `sf`/125 °C aged | >= 0.1 V at every point and age. At four rows simulate 64/64 row/word cases per activity condition. For other depths use the [coverage by depth](#extracted-column-coverage-for-row-6a), including the bound on omitted words. | ASSUMPTION (0.1 V is the Phase 3 placeholder, [cold-corner README](../sim/loaded-column/cold-corner/README.md) "Pass criteria"; carried, not promoted) | The baseline uses ideal drivers and a 10 fF capacitor for the combined wire and sense-input load. The latch layout passed LVS against its reference netlist with zero errors. The four-row October separation is ungraded on the project pin (section 1). Measure array-side RBL separation at select + 10 ns, using the matched replay above if regeneration starts by then. Record the delivered SBL−SREF on the enabled trace immediately before regeneration. [Baseline load](../sim/loaded-column/README.md) · [Cold-column bench](../sim/loaded-column/cold-corner/README.md) · [Latch GDS](../layout/sense_latch.gds) · [Latch LVS](../layout/sense_latch.lvs.result.json) |
| 2b | Sense amplifier | Stored-'1' latency from select until the bitline falls 0.1 V below its sampled pre-read voltage, and read disturb | Q6 15-point grid (−40/27/125 °C) | Latency <= 10 ns for every stored-'1' case; read disturb <= 0.1 V | ASSUMPTION (placeholders from the same study; 10 ns and 0.1 V) | The October four-row latency is ungraded on the project pin. Time the RBL droop before regeneration or in the matched replay with the operational isolation edge. For the fixed 20 ns pulse, compare each storage node immediately before select and at select + 25 ns, sampling or bounding both endpoints (section 1). For operational disturb replay the enabled read through its actual release and the following 5 ns, with write-back suppressed (6b). Section 4 identifies the missing release in the archived aged-read deck. |
| 2c | Sense amplifier | Signed latch decision latency and final differential with the achievable written level aged to the refresh bound | Q6 15-point grid (−40/27/125 °C) | Reach the expected signed 0.9 V differential within 5 ns of enable at every point. At the final decision sample the differential must still meet the same signed threshold. The stored-'0' negative control must pass. | ASSUMPTION (decision criterion as stated in [`sim/sense-stage/README.md`](../sim/sense-stage/README.md) "Inputs") | **Ungraded.** After the write and hold, time the signed differential from latch enable to +0.9 V for a stored '0' or −0.9 V for a stored '1'. Record both latch output voltages and their difference at the end of sensing, before write-back or latch release. Section 4 gives the warm bench's final decisions and absolute crossing times. The operating-point sweep is a diagnostic for the selected voltage. Grading requires the column's neighbour pattern and write history, or evidence of a conservative bound. [Aged-read bench](../sim/aged-read/README.md) · [Operating-point sweeps](../sim/sense-opstart/README.md) |
| 2d | Sense amplifier | Stored-'1' level after write and immediately before read select | Q6 15-point grid (−40/27/125 °C) | >= 0.9 V at each required stored-'1' sample. A lower value fails row 2d. | ASSUMPTION (absolute stored-node floor retained by Q4, `operating-range-decision-PROPOSED.md` section 3). A proposal to change the budget’s usable-droop assumption requires a separate decision under section 6. | For 2d, 6a and 6b, use the post-release storage-node sample defined below for the write or restore that starts the dwell. For a pattern preload also check the floor after the complete pattern has been written, with all write wordlines low (99.5 ns on the historical four-row schedule). Sample it again immediately before the selected cell’s active-low read wordline begins to fall. Record the time and voltage of each sample. To claim a pre-select pass from an earlier sample, show that a lower bound including precharge-release coupling still meets 0.9 V. Usable retention droop requires a separate resolution test under the relevant write and neighbour history. At `fs`/27 °C and 100 mV reference offset, the four-row sweep with all four nodes initialized alike failed at 0.80 V and first resolved at 0.85 V. Combining those levels with the October 5 `phase2_baseline` (10 fF) write minimum of 0.9323276 V gives a cross-bench estimate of 0.0823–0.1323 V (section 1). [Baseline write minima](../sim/loaded-column/cold-corner/results/pass_fail_20261005T145658Z.csv) · [Column cases](../sim/loaded-column/results/loaded_column_results.csv) · [Operating-point summary](../sim/sense-opstart/results/opstart_crbl_ext4row_p244_l293_summary_20261202T050123Z.json) |
| 2e | Sense amplifier | Input-referred offset: margin versus offset sigma | All 15 Q6 points, both ages for row 2a and mismatch Monte Carlo for latch σ. RESTRICTED for the warm comparison. | Smallest passing separation (2a) >= 6 x input-referred offset sigma, with σ taken at the worst corner (largest fitted σ over the grid). Report sample count, confidence interval on σ and unresolved tail. | ASSUMPTION (2026-10-09 placeholder, retained by Q2). The conventional 6σ decision margin corresponds to about 1e-9 one-sided under a Gaussian model. Applying 6σ to the full separation gives a geometric margin of 3σ per state at equality with a centred reference. Reading that as Φ(−3) per decision also assumes zero mean offset; with mean offset μ the worse state has an effective margin of 3σ − \|μ\| under this model (the ss/-40 °C stored-zero fit gives μ = −3.347 mV, 95% CI −4.1084 to −2.587 mV). There is no array yield target. | **−40 °C target not met.** The historical 10 fF cross-bench proxy falls short on the Q6 grid. The smallest 2a-passing full separation over both ages is 147.4769 mV at ss/−40 °C in the refresh-bound run. Only row 0 reached the campaign bound on its staggered write schedule. At that corner the December stored-zero latch fit gives 6σ = 148.2006 mV (95% CI 142.6356–154.0626 mV). The interval spans the separation. Graded against the worst corner (the largest fitted σ on the 15-point grid, 26.928 mV at sf/-40 °C, 6σ = 161.568 mV, pointwise 95% CI at that corner 155.5968–167.8578 mV), the same 147.4769 mV separation falls **14.0911 mV short** and lies below the lower interval endpoint. The ss/-40 °C comparison is a same-corner diagnostic only; the worst-corner comparison gives the historical proxy shortfall. Both apply to the simulated storage-node capacitance of 0.672741 fF (an ASSUMPTION) with the 10 fF bitline load. **Historical warm cross-bench comparison (2.18×).** The smallest latch-free column separation over all ten warm points and both ages was 328.8502 mV (fs/27 °C aged, 10 fF total load). The largest December warm stored-zero 6σ was 150.837 mV (sf/27 °C, 128 draws per point, latch input in addition to 10 fF). The matched-load 2e grade remains open. The historical **2.72×** used the November 20 maximum of 121.12 mV across only four mismatch points (64 draws each, PDK stamps not comparable). The December centred-reference bench connected a four-row column to the latch and measured both stored states at all 15 Q6 points. At fs/27 °C it recorded 375/1536 stored-one errors at 0.8989448 V pre-read and 642/1536 at 0.8665059 V pre-read. The bench used those two levels at every point. They match the minimum aged pre-read levels at ss/−40 °C and fs/−40 °C, respectively. The other 13 points still lack a decision measurement from this bench at their own minimum aged level. At −40 °C its stored-zero control gave 2/1536 wrong bits at tt, 1/1536 at ff and 2/1536 at sf. The paired November UIC and December operating-point cell startup sweeps each cover only fs/27 °C (160 trials per setting). For a latch-connected grade, compare the common 2a RBL window with offset referred to that same input as specified above. December has no `klt yield` report. Total offset remains ungraded. Latch σ excludes stored-one read-device spread and capacitor mismatch is unconfirmed. The Gaussian tail, array yield and extracted-macro margin remain unvalidated (`offset_yield_validated: false`). [Row 2e measurements](#row-2e-measurements) · [Cold-read design work (#534)][cold-read] |
| 3a | Refresh controller | Maximum time since last write or refresh of any row, in wall-clock time (clock cycles x clock period) | Behavioral: idle, saturating foreground traffic, seeded random traffic; clock period chosen so cycles map to time at the declared frequency | <= 5.03 us (about 5.029945 us) for every row under every scenario, including reset-to-first-refresh | **RATIFIED-CITED** ([`retention-refresh-budget.md`](retention-refresh-budget.md) section 7) | `digital/refresh-scheduler/` (`tb_refresh_sched.v` scenarios and scheduler mutation tests). Check reset to first refresh and each row’s elapsed time from preload or the last completed write or refresh. On the extracted datapath check the oldest cell in the row before crediting a completion. Advance each cell’s timestamp only after the write-path and voltage checks in 6c pass. |
| 3b | Refresh controller | Foreground starvation: any request waiting while refresh is deferred, and refresh deferred by foreground | Behavioral traffic as in 3a. The scheduler has no PVT timing model. With the ASSUMED `N_ROWS` = 32 and `T_ROW` = `T_ACC` = 34 cycles, the longest request-to-accept wait (`max_stall`) in the [committed saturating run](../digital/refresh-scheduler/results/run_tests_2026-12-01_issue392_drain_accept.txt) spans one refresh burst after an external access. It measures `N_ROWS × (T_ROW + 1) + T_ACC − 1` = 1,153 cycles at both the 5,029-cycle ratified and 3,058-cycle extracted intervals. At the assumed 1 ns/cycle this is 1.153 us, with no timing-corner dependence in this example. The ratified 2T retention corner (`sf`, 125 C) sets the 5,029-cycle interval only. [`params.py`](../digital/refresh-scheduler/params.py) reads `retention_results.csv` and floors `t_retention / 2` in cycles | Zero starved refreshes; the worst-case foreground stall is **measured and reported** (in clock cycles; no operating clock is declared, so a wall-clock figure is given only at the repo's 1 ns/cycle time base, an ASSUMPTION that is not a clock-rate claim, and is restated once an operating clock exists) for the design's own `N_rows` and `t_row_refresh_op`. A macro-specific wall-clock figure is reported with the corner used for its row-refresh timing and the clock period used for the conversion stated next to it (the committed example's basis is in the corner column). The reported quantity is `max_stall`, the **maximum request-to-accept wait over every request issued in each declared scenario**, including the request outstanding when traffic stops: the bench stops issuing and drains it, or, if it is still unserved after the drain bound, reports its elapsed wait as a **lower bound** and the run is **INCOMPLETE and fails** (foreground service unresolved). An accepted-only maximum is not a pass. **No numeric latency bound is set** | ASSUMPTION (operator ruling 2026-11-23, option a, #392: report the measured bound; a numeric bound is deferred, see Q3) | `digital/refresh-scheduler/` |
| 3c | Refresh controller | Budgeted refresh bandwidth for one sweep of the implemented rows. Each clocked slot runs from scheduler dispatch to the earliest legal next issue, including launch and turnaround. | Standalone 3c uses the slowest-read corner of the RESTRICTED set (all 15 points if the proposed range is rejected) and the unrounded refresh interval (about 5.03 µs) | `B = sum of occupied refresh slots / refresh_interval` <= 50 %. For uniform slots use `N_rows × t_slot / refresh_interval`. | ASSUMPTION (the ratified formula budgets one sweep. The 50 % ceiling applies to one sweep per interval under the 2026-11-23 operator ruling (option a, #392). The scheduler can refresh early) | Report the analog service-time estimate separately. For clocked occupancy use the [6c timing procedure](#shared-column-refresh-test-for-row-6c) and report observed refresh-blocked cycles per traffic scenario. |
| 4a | SPI control | Function: single-address read, write, refresh-status read; first and last valid address; invalid opcode and invalid address rejected with a status/error; interrupted frame and reset recovery | Digital, behavioral (no temperature dependence) | Every self-checking test passes, and the deliberately-broken mutant fails | ASSUMPTION (command set, mode, clock limit, framing are provisional until checked against the published Challenge #4 brief) | Committed: #83 (closed), [`digital/spi-control/`](../digital/spi-control/README.md) — SPI-slave behavioral model and self-checking testbench; latest dated run 2026-11-11 (issue #273): 78 checks / 0 errors at both the `ratified` and `extracted` parameter bases and 8/8 mutation-check mutants killed; row remains **ungraded**: the ASSUMPTION (command set, mode, clock limit, framing versus the published Challenge #4 brief) is unresolved, and per-clause coverage of the quantity (interrupted frame, reset recovery, first/last valid address, invalid opcode and address rejection) is not assessed here |
| 4b | SPI control | Data preservation and refresh deadline during SPI traffic at the maximum SCK | Digital, behavioral, with the 3a scenarios overlapped | While refresh is enabled and array data are valid, require zero corrupted bits and the 3a deadline (<= 5.03 us) during SPI activity. A disable/re-enable sequence must meet the loss-status and recovery contract. | **RATIFIED-CITED** for the 5.03 us bound (section 7), ASSUMPTION for the SCK limit | At the declared maximum SCK and controller clock, compare each expected-valid foreground read and the closing readback of every initialized address with the expected data. Check both status outputs against the [independent validity model below](#spi-data-preservation-for-row-4b). Maximum SCK and array data integrity remain ungraded. |
| 5a | Macro layout | Full-macro DRC | Corner-independent | `status: clean`, `violation_count: 0`, with the rule-deck coverage (layers checked, rules skipped) reported next to the result; a "clean" over a partial deck is reported as *informal*, not as a pass of this row | ASSUMPTION (the committed 4x4-array DRC report `layout/gain_cell_2t_array.drc.result.json` is `clean` but its `coverage` fields record `layers_checked` 10 of `deck_layers` 41, `rules_checked` 47, `rules_skipped` 106 and `unmodeled_rules` 347, so it is a partial-deck result; these counts are as produced by `klt` 0.9.2 with deck `sha256:36027b82...` (the report's `provenance`) and are tool- and deck-dependent: a later `klt` returns different totals, e.g. `deck_layers` 43 and `unmodeled_rules` 348 at `klt` 0.9.3.dev, so the report, not this cell, is the record; which deck counts as "full" is not settled here, and no deck is named as the full one. The pinned PDK (`docs/pdk-pin.md`, `open_pdks` `f6eeac7`) ships two sky130A KLayout DRC runsets that differ on gate rules: `sky130A_mr.drc` implements `poly.1a`, `poly.2`, `poly.3`, `licon.1`, `licon.6`, `licon.13` and `licon.17` but none of `poly.4`, `poly.7`, `licon.2`, `licon.5`, `licon.8`, `licon.11` or `licon.14`, while `sky130A.lydrc` implements all seven of those, and these rules bear on the floating storage-node gate; the report also records `layers_in_stream_without_rules` `67/5,68/5` (two layers present in the layout stream that the deck has no rules for) and `provenance.pdk` `null` (no PDK stamp on the record); choosing between the runsets is part of what is not settled here, and section 4 keeps the choice open; see the Q5 ruling in section 7) | Planned: committed macro GDS plus fresh `klt drc` result JSON under `layout/` (same format as `layout/gain_cell_2t_array.drc.result.json`) |
| 5b | Macro layout | Full-macro LVS and ERC | Corner-independent | LVS `match`, zero error-severity mismatches, 100 % of devices and nets matched; ERC clean; any warning-severity entries enumerated | ASSUMPTION (same reasoning; format as `layout/gain_cell_2t_array.lvs.result.json`, `layout/gain_cell_2t_array.erc.result.json`) | Planned: fresh LVS and ERC results for the macro GDS |
| 6a | Post-layout PVT | Write/read functional margin on the extracted macro | Q6 15-point grid (−40/27/125 °C), with mismatch for 6d; **Supply: `VDD` = 1.8 V only; no supply-tolerance band simulated** (Q7). | Items 2a, 2b, 2c, 2d thresholds met on extracted views, every point; no "informal" substitution of ideal drivers | ASSUMPTION (inherits 2a-2d) | Apply the common 2a window and [coverage for the implemented depth](#extracted-column-coverage-for-row-6a). The extracted-netlist `klt sim` request under `sim/` is still planned. |
| 6b | Post-layout PVT | Retention/refresh margin: stored data survives a dwell equal to the ratified refresh interval, and the sense margin 6a still holds after that dwell | Q6 15-point grid (−40/27/125 °C), including the ratified worst retention corner `sf`/125 °C (section 2); **Supply: `VDD` = 1.8 V only; no supply-tolerance band simulated** (Q7). | Hold-and-read passes at dwell = 5.03 us at every point; the dwell at which the first failure occurs is reported and must be >= 5.03 us at `sf`/125 C | **RATIFIED-CITED** for the interval (section 2). ASSUMPTION for requiring a pass at the interval with no extra margin (Q1) | Grade hold-and-read from a verified write or restore at the measured endpoint for the foreground read and write histories exercised or bounded below. At `sf`/125 °C report the first failing hold-and-read dwell. Track write-back and readback failures separately in the 6c diagnostics. Q1 remains open. |
| 6c | Post-layout PVT | Refresh closure on the extracted macro | Q6 15-point grid (−40/27/125 °C); **Supply: `VDD` = 1.8 V only; no supply-tolerance band simulated** (Q7). | Meet the 3a deadline with extracted timing and the 3c ceiling of 50 % using the occupied refresh slots at the implemented clock. Each refresh must sense and restore the expected data, and subsequent reads must return them. | **RATIFIED-CITED** (5.03 us). ASSUMPTION (50 % budget and the functional restore test below). | Report the timing and data-preservation verdicts for the tested patterns and histories in the [shared-column refresh test](#shared-column-refresh-test-for-row-6c). |
| 6d | Post-layout PVT | Sense-offset margin on the extracted macro | Q6 15-point grid (−40/27/125 °C), mismatch Monte Carlo; **Supply: `VDD` = 1.8 V only; no supply-tolerance band simulated** (Q7). | 2e threshold on extracted bitline loading | ASSUMPTION (inherits 2e) | **Statistical row.** Row 6d inherits the 2e full-separation proxy. With a midpoint reference and zero-mean Gaussian offset, the illustrative one-sided error at equality is about 1.35 × 10⁻³ (3σ per state). An error near 10⁻⁹ requires 6σ per state under that model. The historical comparison used the nominal precharge-minus-reference σ. Its conditional error formula uses the measured enable-time differential (μ = −5.2666 mV and σ = 26.7708 mV at `sf_mm`/−40 °C) for the stored-'0' probe near 0.90 V common mode. The committed-reference results are direct decision counts (section 1). The stored-'0' fit omits stored-'1' read-device spread. The December campaign still needs its own yield report and seeded control. Grading awaits extracted-macro mismatch Monte Carlo including isolation-switch mismatch, charge injection and operational timing. Apply the 2e offset grade above, referring the pre-regeneration latch offset to the 10 ns array-side RBL input. The deterministic four-row runs used the design card [`sense_summary_20261118T194931Z.json`](../sim/sense-stage/results/sense_summary_20261118T194931Z.json) and layout card [`sense_summary_20261118T194901Z.json`](../sim/sense-stage/results/sense_summary_20261118T194901Z.json) at 0.955559 fF. The December mismatch deck attaches the latch to an assumed 10 fF bitline capacitor (2e, Q2 #391). |

### SPI data preservation for row 4b

Exercise valid, rejected and interrupted mode-0 control frames during the 3a
traffic scenarios while reading known array words through the foreground
datapath. A complete frame sends 16 bits MSB first (R/W, 7-bit address,
8-bit data). Report the maximum SCK under test, controller clock period
`T_clk` and their relative phase. Hold `cs_n` low for at least `4 × T_clk`
per frame and high for at least `4 × T_clk` between frames. The behavioral
bench assumes `T_clk = 1 ns`, giving a 4 ns minimum for each interval.
At maximum SCK sweep the frame-commit edge (`cs_n` rising) across one
controller period, including one simulator time step on each side of the
receiving clock edge. Report the tested offsets and check configuration
application latency, row deadlines, status and read data at each offset.
Bound any omitted legal phases before claiming coverage of the full period.
[Frame format](../digital/spi-control/SPEC.md) · [Frame spacing and transfer latency](../digital/control-integration/CONTRACT.md)

Derive expected enable and loss from reset and accepted configuration writes,
allowing the specified transfer latency. Rejected and interrupted frames
leave the model intact. Reset sets expected enable, clears expected ready
and loss, and starts an initialization sweep. A disable takes effect within
the transfer bound, clears expected ready and sets expected loss until
reset. Re-enable starts a new sweep with expected ready clear.
Set expected ready only when enabled and every row has completed its
initialization refresh since the latest reset or re-enable. Track row and
completion at the sequencer. A forced sweep while disabled leaves ready
low and loss set. Check the observed `REFRESH_OK` and `DATA_LOST` against
expected ready and loss, respectively. After each reset and initialization,
write a fresh known pattern to every address. Track completed foreground
writes in an independent copy using the requested address, mask and data.
Compare every foreground read in an interval where the model expects ready
and clear loss against the expected word, even if either observed flag
disagrees. As a control, force a spurious loss flag
during a valid read with a corrupted bit and require both errors to be reported.
[Independent scoreboard](../digital/spi-sched-phase-integration/README.md#independent-scoreboard) · [Validity contract](../digital/control-integration/CONTRACT.md)

End each expected-valid SPI sequence, including idle foreground traffic,
with a read of every initialized address through the foreground datapath.
Stop issuing writes, drain accepted operations and keep refresh and the 3a
deadline checks running. Complete the readback before issuing a disable,
reset or replacement pattern. Compare each returned word with the independent
copy regardless of the observed status flags. Report the set of distinct
addresses compared and its count against the initialized set. A mismatch
or an incomplete readback, including a missing response for any address,
fails 4b. In the idle control, flip one array bit during SPI traffic at an
address with no foreground access. Leave the expected copy intact and
require the closing readback to report that address and bit.

### Extracted-column coverage for row 6a

For the fresh 2a/6a comparison, write the pattern in ascending row order and
repeat the preload for each selected read. In the reference schedule, successive
write-wordline falls start 25 ns apart. Read select starts 14 ns after the last
write-wordline fall starts. At depth `N`, selected row `r` (numbered from zero)
therefore ages for `14 + 25 × (N − 1 − r)` ns, measured between the starts of
its write- and read-wordline falls. The four-row ages are 89, 64, 39 and 14 ns.
Record both terminal edges for each row. If the macro cannot issue that
schedule, use its earliest legal successive writes and first legal read after
preload, and report the achieved ages and margins as a separate fresh case.
For the aged grade, set each selected row to the 6b endpoint.
[Four-row fresh deck](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_fresh.spice)

Report the number of rows `N` sharing each extracted bitline. Count row/word
cases per Q6 point, age and activity condition. For `N ≤ 4`, test every word
at every selected row (`N × 2ᴺ` cases, eight at two rows and 64 at four).
For `N > 4`, test both selected values at every position with all-zero and
all-one neighbours (`4N` cases, 128 at 32 rows). To grade omitted mixed words, show that these
extremes bound each applicable 2a–2d measurement on the extracted circuit,
including neighbour write history, shared-line coupling, latch loading and
the sense and disturb sampling times. Check the proposed bound against the
exhaustive four-row results. Monotonic device current alone does not bound
the transient measurements. Record observed failures and leave untested words outside a demonstrated
bound ungraded.

Also vary the data on adjacent columns. In the 4×4 extraction, each of
`bl_1`–`rbl_0`, `bl_2`–`rbl_1` and `bl_3`–`rbl_2` has 0.152745 fF of
mutual capacitance. A neighbouring write-bitline transition can move the
selected read bitline while it floats. For each victim column and stored
value, identify the adjacent lines that can hold low, hold high, rise or
fall around precharge release, read select and latch enable. Use the
implemented drivers, precharge impedance and permitted timing and skew.
Exercise the legal states and transitions, including simultaneous edges
where allowed, or bound their worst effect on each extracted 2a–2d margin.
To omit switching cases, show from controller and driver timing that
the adjacent bitlines stay quiet throughout the window, including settling
from the preceding operation. The phase sequencer deasserts `bl_drive`
in PRE and SENSE. A quiet-line bound also needs the voltage waveform on
the coupled wire.
Carry the same activity into the 6b endpoint measurement, the 6c diagnostic
replay and the 6d mismatch test. Pool the select + 10 ns RBL samples across
these histories for the common 2a/6a window. Use the same reduction at the
6b endpoint. For the latch decision and 6d record the delivered SBL−SREF
immediately before regeneration, preserving the implemented isolation timing.
Report the governing transition, its timing and the coverage of each margin.
[4×4 extracted coupling](../layout/gain_cell_2t_array.extract.parasitics.spice) ·
[Phase sequencer](../digital/phase-control/phase_seq.v)

### Shared-column refresh test for row 6c

Row 6c requires both the extracted timing limits and data preservation.
Record separate verdicts. A wrong sense decision, failed restore or
incorrect readback fails refresh closure even if timing passes. Report a functional pass for the tested patterns and histories only when
all required sweeps and readbacks complete successfully. To claim
closure for the macro, exercise or conservatively bound the remaining legal
cases. Missing coverage leaves closure open. Retain any observed failure.

For each of the 15 Q6 points, initialize the four-row column with each of
the 16 words, in row 0 through row 3 order. On a larger column repeat each
four-bit word down the bitline, truncating at the implemented row count.
For a shorter column use all words of its width.
Run each word under idle, saturating reads and seeded mixed traffic
(`tb_refresh_sched.v`, seed `0x1badcafe`). For each run, observe ten complete
refresh sweeps in row order (0 through `N_rows − 1`, then wrap). Report the
visits per row. If ten sweeps have not completed within the scheduler bench’s
12-interval traffic window, record the run as incomplete. This is a
finite regression at the tested width and duration. For example, repeating
four-bit words at eight rows covers 16 of 256 preloads and omits `10000000`.
The four-row regression includes the words that failed on the schematic
bench at `sf`/125 °C on sweep 1.
In row 0→3 order, the expected bit was '1' for `1010` at row 2,
`0111`, `0101` and `1101` at row 3, and `1111` at rows 2 and 3.
[Closed-loop cases](../sim/closed-loop-refresh/results/closed_loop_summary_d5030_20261118T220449Z.json)

Write the initial pattern through the macro before releasing the scheduler
from its test reset. Verify each preload overwrite using the before/after
checks below. Record a preload completion time and expected bit for every
cell. For the baseline, preload the same row pattern in every column.
For each adjacent-line activity case, log the full preload and the timed
aggressor sequence so the same neighbour history can be replayed. Preserve
the timestamps, expected bits and programmed voltages across scheduler reset.

For the seeded replay, keep the scheduler bench’s request stream and number
accepted foreground writes from `k = 0` for each run. Preloads, reads,
refreshes and cycles spent waiting do not advance `k`. Number columns of
the addressed write word from bit 0 (LSB). On write `k`, drive bit `c` with
`(k + c) mod 2` and enable every column of that word. For example, the first
two four-bit payloads are `1010` and `0101` in bits 3→0, both with mask
`1111`. Hold the request, payload and mask stable until acceptance. Exercise
partial writes separately as specified below.

Log each accepted transaction’s cycle, kind and address, with the payload
and mask for writes. At write completion update the independent expected
word from the requested data in the enabled columns. Test physical write
success separately so a missed write still leaves its intended data in the
readback comparison. Record the expected and observed words on every
foreground and final read. Exercise both changing and same-value writes.

Also run a column-addressing test at each Q6 point with refresh enabled.
For each address, walk a single '1' across its full write width with all
mask bits enabled. At width four, write `0001`, `0010`, `0100`, `1000`
in that order (bits 3→0). After each write completes, read the full word
through the normal read path and compare with the requested payload before
issuing the next write. Log the address, payload and returned word and
require every comparison. This gives each column a distinct bit history
in a run separate from the seeded request stream. As a control, swap only the
write connections to columns 0 and 2, leaving the read connections and
expected words intact. The first four-bit read must return `0100` for
requested `0001` and fail 6c. Repeat for columns 1 and 3, which exchange
`0010` and `1000`. Use any available pair for a two- or three-column word.

**Write-path evidence for 3a, 6b and 6c.** For each cell receiving write
credit, trace its selected write wordline, write bitline and the enable of
the driver connected to that bitline. Measure the overlap of the asserted
wordline at the cell (between its 0.9 V crossings at 1.8 V) with active drive
of the intended polarity at that column. Record the valid write levels and
pulse duration used by the macro, and check the terminal waveform against
them during the write aperture. Use the foreground payload for a write and
the actual latch-driven bitline for a restore. A floating bitline can hold
the expected voltage. Require both active drive and the appropriate
post-release node level, including when the cell already holds the bit.

Verify drive in a paired replay of the same write aperture and history.
Apply a small opposing current at the cell end of the write bitline while
the wordline and driver are active (sink for a driven '1', source for a '0').
Measure the change from the unloaded trace in current through the addressed
driver output and in cell-side bitline voltage. Use a window inside the
aperture where the intact path has settled, and measure the open over the
same window. Before grading, specify the load, sample window and passing
range for the signed current supplied or sunk by that driver. Show that
an intact path holds the required write level
and that its response is distinguishable from the enable-asserted open
at the same corner, polarity and load, including numerical uncertainty.
Withhold write credit unless the measured response falls in the passing
range and excludes the open response.
Use the unperturbed trace for stored-node levels, timing and dwell.

**Verified restore.** At every refresh, sample the signed differential at the
regenerated latch outputs immediately before write-back starts. On the
isolated latch this is SBL−SREF. The direct-coupled bench uses RBL−REF
because those nodes are its latch outputs. Require ≤ −0.9 V for an expected
'1' and ≥ +0.9 V for an expected '0'. Let the actual decision drive write-back.
At the post-restore sample defined below, require the selected storage node
to reach ≥ 0.95 × `SN_ref` for an expected '1' or ≤ 50 mV for an expected
'0'. Use the same-corner reference write specified by the bench (initial
node at 0 V, 1.8 V write bitline, 20 ns write pulse). Record the signed
latch differential, the post-restore node voltage and the reference level.
Credit a restore only when the signed decision, the drive verified during
wordline overlap and the post-release node level all pass. [Isolated latch and differential probe](../sim/column-periphery/isolation_mc.spice) · [Restore thresholds and reference write](../sim/refresh-op/README.md#restore-criterion-and-definitions-all-assumption)

A refresh, including an incorrect write-back, leaves the expected bit intact.
Retain the first mismatch as a failure. Keep all cells connected to their shared bitline and carry their voltages across
visits. After the last sweep, drain outstanding writes and read back each
address against its final expected bit.

At `sf`/125 °C, include the cycle-1 sequence with rows 0–3 written to
`1111`. Refresh rows 0 and 1 before sensing row 2 with both restored
neighbours on its bitline. In the 1.8 V schematic bench, the bitline was
17 mV above the reference at latch enable and row 2 read a '0'. Clamping
the two neighbours to 1.36 V in the diagnostic arm put the bitline 243 mV
below the reference and row 2 read a '1'. Retain the unclamped sequence and its error in the diagnostic report. [Paired measurements](../sim/closed-loop-refresh/results/closed_loop_summary_d5030nbr_20261119T024944Z.json)

Record the row addresses and both edges of the controller's precharge,
read-select, isolation, sense-enable, write-wordline and bitline-drive strobes. For
every row, report the cell-terminal dwell alongside the two controller
measurements for 3a's deadline (`refresh_interval` = 5029.945 ns).
The scheduler can refresh early.

- **Cell-terminal dwell.** At each refresh read, foreground read and final
  readback, measure from the last verified write-wordline deassertion (preload,
  foreground write or refresh write-back) to the active-low read-wordline
  assertion. Record both falling 0.9 V crossings at the selected cell on the
  1.8 V supply. Flag any cell dwell above the interval in the diagnostic.
  Preserve each cell's last verified write edge across reset, reads, and
  writes to other columns. For a failed write or restore retain the error
  and trace its physical edges separately. Row 6b uses the verified edge.
- **Reset to first refresh.** Start at reset release and check elapsed time
  through that row’s first full refresh, including its completion edge.
  Require a verified restore in every cell of the row.
- **Time since the last completed write or refresh.** Start with each cell's
  verified preload completion. At reset release and every subsequent clock
  edge, check the oldest cell in every row against the unrounded interval
  before crediting any completion. Credit only cells that pass the write-path
  and voltage checks. Reads alone, masked columns and failed writes or
  restores keep their previous timestamps. Continue through final readback
  and retain the first failure.

Declare the implemented write width and mask. In the [4×4 extracted array](../layout/gain_cell_2t_array.extract.parasitics.spice),
four cells share each write wordline and have separate write bitlines. To
credit a full-row operation, verify all four cells, including bits whose
value stays the same. If partial writes are legal, complete a verified write to one
column 5029 ns after a common preload completion. At 5030 ns the monitor must flag
an untouched sibling whose age exceeds 5029.945 ns, even though the written
column is only 1 ns old.

Run two missed-write controls with the old bit equal to the intended bit,
for both a foreground write and a refresh. Suppress the selected write-wordline
pulse in one run. In the other, open the driver output upstream of the
cell-side probe while leaving its enable and the wordline asserted for
their normal pulses. Exercise both polarities. Score the traces without
giving the monitor the injected fault flag. Each control must report a
write-path failure even if the node voltage and readback are correct.
Keep the cell's previous completion time for 3a and previous verified
wordline edge for 6b. The missed write or restore must fail 6c.
In the archived 5030 ns control, all 200 stored-zero observations met both
voltage tests with the write-back wordline pulse deleted.
[Missing-writeback control](../sim/closed-loop-refresh/README.md) · [Case voltages](../sim/closed-loop-refresh/results/closed_loop_points_d5030_20261118T220449Z.csv)

Use one time base across preload and reset. For clock-aligned timestamps
the cycle limit is the floor of the interval divided by the declared clock
period. At 1 ns it is 5029 cycles. Preserve sub-cycle preload timing when
comparing wall-clock durations. The scheduler bench clears the completing
row before sampling `max_age`, so exercise the independent checks at 5029
cycles (pass) and 5030 (fail), both from reset and from a prior completion.
To isolate the terminal and completion checks, release reset at 5015 ns and put
row 0's first refresh read-wordline crossing at 5032 ns and completion at
5050 ns. Keep the other rows on time. Each case below has a 35 ns
reset-to-first-refresh interval.

| Preload write-wordline fall (ns) | Preload completion (ns) | Terminal dwell (ns) | Completion-to-completion (ns) | Expected result for row 0 |
|---|---|---|---|---|
| 3 | 21 | 5029 | 5029 | All three checks pass |
| 3 | 20 | 5029 | 5030 | Flag the late completion before crediting it |
| 2 | 21 | 5030 | 5029 | Flag terminal dwell at the read edge even though both controller checks pass |

[Scheduler parameters and traffic](../digital/refresh-scheduler/README.md)

Measure the analog service time `t_service` from refresh start
through write-back and the final guard until the macro is ready. Report
incomplete operations and data errors beside the service-time measurement.
A truncated operation cannot supply a complete service time. Grade 3c and
6c separately. For each, report the
governing corner and case, implemented row count and analog service time.
For both clocked grades measure `t_slot` from scheduler dispatch to the
earliest legal start of the next refresh
or foreground operation. This includes service rounded to clock cycles
and any issue turnaround exactly once. Sum the occupied slots for one
sweep and divide by the unrounded `refresh_interval` to obtain `B`.
Report `B`, the residual one-sweep budget `1 − B` and the verdict against 50%.
Measure delivered foreground service over the traffic window below.
Report `N_rows × t_service / refresh_interval` as the analog estimate for
uniform service. If only analog timing is available, the clocked grade is open.

- **Standalone 3c.** Label the table's slowest-read-corner result as a
  single-corner grade. Use the longest complete occupancy at that corner
  (or among tied slowest-read corners). Also report the longest complete
  refresh occupancy across the same set (ten warm points, or all 15 on fallback), its corner and case,
  and the corresponding sweep budget. Write-back can govern at a different
  corner.
- **Extracted 6c.** Evaluate 3a and 3c at the 15 Q6 points. Use the longest
  occupied refresh slot across that grid for the budget, stating the
  cases measured. For the deadline replay, also measure foreground
  reads and writes separately from acceptance through data completion and
  the final guard that releases the macro for another operation.

For the fixed-duration scheduler replay, trace dispatch, first physical
strobe, release after the final guard, and earliest legal next issue on one
time base. Measure each operation from scheduler dispatch through release,
including the launch delay. Take its maximum over the 15 points and the
patterns and histories exercised. At the implemented clock period `T_clk`, set
`T_ROW = ceil(t_refresh_max / T_clk)` and
`T_ACC = ceil(max(t_read_max, t_write_max) / T_clk)`. Use those cycle
counts for arbitration **and** service in the idle, saturating-read and
seeded-mixed replays. Verify each bound against the extracted traces. Fail
a replay if the controller signals completion before read data are valid
or a write has completed, starts another operation before release, or
exceeds a service bound. Keep failed and incomplete cases visible. Report
all three measured maxima and their governing cases. Scope the resulting
slots, deadline and bandwidth results to those traces. List omitted patterns
and histories with the diagnostic results. If a later trace shows a longer
service time, rerun the deadline and bandwidth checks with that time.

In `refresh_sched.v` a refresh starting on edge `k` completes on
`k + T_ROW`. Arbitration resumes on `k + T_ROW + 1`, so `t_slot = (T_ROW + 1) × T_clk`. As a timing example, 78 ns service
at a 1 ns clock occupies 79 ns. With 32 rows and a 5029.945 ns interval,
the analog estimate is 49.623% and the clocked budget is 50.259%, which
fails 3c's 50% limit.
In the integrated controller's anchored configuration, a dispatch on edge
`k` starts precharge on `k + 1`. Its 34 phase cycles finish on `k + 35`
and the next issue is legal on `k + 36`. Thus `T_ROW = 35` and the slot
occupies 36 cycles. The same dispatch-to-release measurement gives
`T_ACC = 23` for the longer of the 14-cycle read and 22-cycle write.
[Standalone scheduler](../digital/refresh-scheduler/refresh_sched.v) · [Integrated timing trace](../digital/spi-sched-phase-integration/README.md)

Report observed occupancy for each traffic scenario at the implemented row
count and clock. Over the 12-interval traffic window count each cycle in
which a refresh blocks foreground acceptance, whether a request is pending
or the input is idle. Include write-back, guard and any completion
turnaround that blocks issue. For this RTL, sample
`op_is_refresh && (op_busy || op_done)` once per cycle after the active
edge. Report the busy and turnaround counts within the refresh-blocked
total, the total observed cycles, and the refresh-blocked fraction.
Use the same window for both counts, including
the initial sweep and excluding the post-traffic drain. Identify whether
the counts came from the bounded RTL replay or the extracted controller
trace. The non-refresh fraction includes idle cycles. Report completed
foreground transfers per unit time alongside the clock, row count and offered
load. Report the maximum foreground request-to-accept wait separately in cycles and time
as specified in 3b.

The 32-row behavioral replay uses a 1 ns simulation clock, `T_ROW = T_ACC = 34`
cycles and `INTERVAL = 5029`. One sweep budgets 1,120 cycles. In the 60,348-cycle
window below, sample the refresh signals above and count foreground completions
on `op_done && !op_is_refresh`. The wait column includes the final request
through drain under 3b. The macro operating clock remains open.
[Scheduler testbench](../digital/refresh-scheduler/tb_refresh_sched.v) · [Recorded traffic and waits](../digital/refresh-scheduler/results/run_tests_2026-12-01_issue392_drain_accept.txt)

| Traffic offered | Refresh busy + turnaround (cycles) | Window blocked | Foreground completions | Transfers/µs at assumed clock | Longest wait (cycles) |
|---|---:|---:|---:|---:|---:|
| Idle | 17,408 + 512 | 29.69% | 0 | 0 | 0 |
| Saturating reads | 13,336 + 392 | 22.75% | 1,332 | 22.07 | 1,153 |
| Seeded mixed | 14,144 + 416 | 24.13% | 1,224 | 20.28 | 1,119 |

**Post-release storage-node sample (2d, 6a and 6b).** For a physical write,
observe the selected node through write-wordline deassertion, write-bitline
release to idle and settling. Sample after both releases and before the next
write on the shared bitline. If the settling transient extends past that
sample, bound its effect on the one floor or zero ceiling before crediting
the write. Record the idle bias, both edge times and the sample time.
In the [four-row fresh deck](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_fresh.spice),
row 0's wordline crosses 0.9 V at 21.05 ns and is low at 21.1 ns. For a
one, the write bitline falls at 23.0–23.1 ns. A 21.6 ns sample misses
that coupling. The 21.05 ns crossing still starts the dwell.

For a restore, allow for coupling from the later control releases. Sample
2 ns after the start of the last release edge among the selected write and
read wordlines, latch enable and write-back drive. Verify on the waveform
that the write wordline is low and the release transient has settled before
using the sample. Record the release and sample times and the node voltage.
For example, in the long-dwell RTL deck the first row-0 write-back crosses
0.9 V on its falling edge at 5081.15 ns. The post-restore probe samples
at 5085.10 ns. [Wordline waveform](../sim/closed-loop-refresh/closed_loop_d5030.spice) · [Post-restore probe](../sim/closed-loop-refresh/request_d5030.json)

**Verified physical write.** Exercise both 0→1 and 1→0 overwrites. Set the
cell to the opposite bit and measure its storage-node voltage immediately
before the write wordline rises. Drive the target through the access
transistor and verify the write-path overlap above. Record the address,
target, bitline and wordline waveforms, and the signed node voltage and
time before the write and at the post-release sample above. For 0→1 require ≤ 50 mV before and ≥ 0.9 V after. For 1→0
require ≥ 0.9 V before and ≤ 50 mV after. The low ceiling is the bench’s
preload assumption and the high floor is row 2d. For a same-value foreground
write, require the write-path overlap and the same post-release floor or
ceiling for its intended bit. Report a failed preload overwrite as a
write-initialization failure. A missing sample or inconclusive bound leaves
initialization unverified. Only a verified start
can contribute a hold-and-read dwell.
In the October four-row control with write wordlines disabled (`tt`/27 °C,
fresh, 1.8 V), the common 99.5 ns sample still showed the opposite bit
for all 64 selected-row/word cases. The 32 intended zeros remained above
1.79 V and the 32 intended ones below 0.1 mV.
[Control deck](../sim/loaded-column/extracted-crbl/decks_p244/nc_write_disabled_ext4row_fresh.spice) · [Case voltages](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz)

**Row 6b hold-and-read.** Start each endpoint measurement from a verified
physical write or verified restore of the expected bit. A restored '1'
must also meet the 2d floor to start a graded dwell. At `sf`/125 °C the
section 1 fixed-leakage estimate reaches that floor after 2.153 µs
from the 1.216843 V example write. The extracted hold-and-read at the
deadline remains open. At every Q6 point,
impose exactly `refresh_interval`
(5029.945 ns) from the falling 0.9 V write-wordline crossing to the falling
0.9 V read-wordline crossing at the selected cell. Adjust read-select timing and verify
the achieved dwell on the waveform. Exclude the imposed wait from
`t_service` and `t_slot`. Preserve intervening neighbour refreshes and adjacent-column
activity. Record foreground writes to other rows sharing the victim's write
bitline during the dwell, including addresses, data, write count and timing,
and the bitline's idle level and transitions. Pair a quiet dwell with the
worst legal sequence of foreground reads of the selected cell. Record each
select/release edge, the read decision and the storage-node voltage before
and after the read. Exercise or bound the number, spacing and ordering of
these reads together with intervening writes to neighbours. In the [October design-card cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz),
aged row 0 of word `0001` at fs/27 °C lost 57.857 mV between disturb
samples on one read. Use the observed pre-read and post-read levels on
each successive access to test cumulative disturb. A read without
write-back leaves the original dwell running. If the read writes back, check
the signed decision, the cell-side drive during wordline overlap and the
post-release node level as specified in 6c before restarting the dwell
at the verified write-wordline fall. A
missed write leaves the original dwell running. For the exact-endpoint
test, schedule the final read 5029.945 ns after the last verified write
or restore.
A new verified write or correct restore to the victim starts a new graded dwell.
If a preceding write-back was wrong or failed restoration, keep the original
sequence as a 6c functional failure. For a 6b
measurement, replay from a verified physical write or a checkpoint that
retains the verified overwrite or restore measurements and original write edge. Replay
the stated neighbour and foreground history.

In the October four-row bench at `sf`/125 °C on `c6d73a3`, 147 writes to
row 0 on an idle-low bitline raised cell 21's stored zero to 0.0514767 V
compared with 0.00714396 V in
its quiet control. With an idle-high bitline, cell 31's stored one fell to
0.860681 V versus 1.00025 V in its control. These voltages were sampled at
the end of the write burst. Use the implemented controller's legal traffic
and timing to determine the burst length for the macro.
[Write-disturb cases and matched controls](../sim/write-disturb/results/disturb_points_20261028T083505Z.csv)

At the selected read, compare the following traces from the same aged cell
and neighbour state. Match all writes and refreshes, including foreground
writes on the victim's bitline. Use the same extracted load, adjacent-column
activity and pre-read voltages. Verify the terminal dwell on both traces.

- Sample array-side RBL at select + 10 ns for the common 2a window across
  covered histories, and time the 2b RBL droop from select. Use the matched replay above for measurements
  that would include regeneration. On the enabled read-only trace, sample
  SBL−SREF immediately before regeneration for the delivered latch margin.
  Use the enabled latch for the signed decision and operational disturb, with write-back to the
  tested column suppressed through the tail. Sample
  the selected node and every unselected row’s node on that column just
  before the selected read wordline starts falling (also the stored-'1'
  floor sample for 2d). Sample the same nodes again 5 ns
  after that wordline’s rising 0.9 V release crossing. Report the absolute
  voltage change for the selected node and the maximum across unselected
  nodes. Both must be ≤ 0.1 V. For example, at 1.8 V on row 0 of the
  short-dwell schematic, select crosses 0.9 V at 2521.15 ns. The RTL and
  analog waveforms release at 2531.15 and 2554.15 ns, giving tail samples
  at 2536.15 and 2559.15 ns, respectively. [Short-dwell strobes](../sim/closed-loop-refresh/closed_loop_d2500.spice)
- In the normal refresh trace, apply the verified-restore checks above.
  Record the signed latch output immediately before write-back, the terminal
  write-path overlap, the selected node after release, and subsequent readback
  against the expected bit in the 6c functional result. Continue that
  sequence after a failed restore, retaining its first error. At `sf`/125 °C also repeat refresh
  at the measured 5029.945 ns cell dwell on successive visits to the victim.
  Carry its actual restored voltage and the shared-column history into each
  visit. Report this endpoint stress test separately from the scheduler
  trace, which may refresh early.
  In the November 5030 ns deck, select + 25 ns on row 0 falls at 5076.15 ns,
  during write-back in both arms. [Long-dwell strobes](../sim/closed-loop-refresh/closed_loop_d5030.spice)

At each Q6 point, grade the hold-and-read and inherited 6a margins at the
exact endpoint over the reported read and write histories. To extend the grade to all
legal traffic, identify which sequences the implemented controller excludes.
Exercise or conservatively bound the worst effects of the remaining sequences,
including repeated victim reads and the maximum legal same-column write burst. Check the pre-select floor
and signed read decision on that history along with the other inherited
margins. Leave untested histories outside the bound ungraded.

At `sf`/125 °C, start each point of the dwell sweep from a verified physical
write. List failed preloads separately and exclude them from the search for
the first failing hold-and-read dwell. Report the governing cell, read/write history, temperature, and passing and
tested cell-pattern counts per dwell alongside the 5029.945 ns deadline.
Report the last passing and first failing tested dwells (or the tested
range if no failure was found). A verified hold-and-read failure before 5029.945 ns at that corner
fails the first-failure criterion even if the endpoint passes. A failed restore in the continuing sequence belongs in the 6c
functional failures with its own dwell and history. Additional intermediate dwell
samples at other corners can characterize retention. Limit any claim about
continuous coverage to what the samples and a physical bound establish.

The November schematic demonstrates a restoration failure below the
deadline at `sf`/125 °C. At both 2500.100 and 5030.100 ns on cycle 1,
the RTL arm read all eight stored ones correctly and restored none to the
0.95 criterion. At the shorter dwell the minimum RTL restore fraction was
0.875899. This fails the schematic write-back check. The remaining 6b
read margins require their own measurements. The analog arm
passed both checks in 32/32 cases at the shorter dwell and misread six at
the longer dwell, 155 ps past the deadline (section 1). The extracted-macro
6b endpoint, 6c timing and functional refresh results remain open.

### Row 2e measurements

**Separation at 10 fF.** The latch-free column study covers all 15 Q6 points
at both ages, with 64/64 simulated cases per group. The baseline misses the
−40 °C target at fs. Row 2a fails at both ages (26.7021 mV fresh and
24.4799 mV aged, against 100 mV).
In the November run none of the 32 stored-one cases at either age reached
the fixed 0.800 V crossing. The October 10 fF control also missed the
pre-read-relative 2b threshold (section 1). Row 2d fails after write
(0.869663–0.869714 V). The early sample reached 0.866506 V aged. At ss/-40 °C the aged group has the
smallest 2a-passing separation, 147.4769 mV, with a 73.7384 mV centred
half-window. Its early stored-one sample falls below the 0.9 V floor
(0.898945–0.899000 V) despite reaching 0.902289 V after write. This sample
precedes read select by 2.5 ns. Grading 2d at select requires a sample or
bound there. The fresh ss group measured a 156.4954 mV separation. Its own fresh stored-one level was outside the two levels
tested in the December latch run. [Loaded-column results](../sim/loaded-column/results/summary_20261114T091445Z.json)

**Full-grid latch comparison.** The December 2 column-attached latch run
obtained a stored-zero nominal-differential probit fit at every Q6 point
(128 mismatch draws per point, seed 20261202484). At ss/-40 °C, σ is
24.7001 mV (95% CI 23.7726–25.6771 mV). The aged latch-free separation
falls 0.7237 mV below the same-corner 6σ point estimate (same-corner
diagnostic). The largest fitted σ on the grid is 26.928 mV at sf/-40 °C
(pointwise 95% CI 25.9328–27.9763 mV), giving 6σ = 161.568 mV with a
pointwise 95% interval of 155.5968–167.8578 mV at that corner. Applying
that largest point estimate to the same 147.4769 mV
separation, as the row's worst-corner rule requires, leaves it 14.0911 mV
short, below the interval's lower endpoint. The shortfalls apply to the
simulated storage-node capacitance of 0.672741 fF (ASSUMPTION; Q1 discusses
1.106463 fF and 0.605354 fF) with the 10 fF bitline load. These comparisons use two benches. The latch adds
input capacitance to the assumed 10 fF, and its stored-zero fit excludes
the read-device spread seen on stored ones. Total offset is still ungraded.
The measured shortfall is part of the unmet −40 °C target. [Cold-read design work (#534)][cold-read] · [Centred-reference results](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json)

**Historical restricted-range cross-bench comparison at 10 fF.** The smallest
separation across all ten RESTRICTED points and both ages is 328.8502 mV at fs/27 °C aged
(centred half-window 164.4251 mV). These measurements cover the column study's archived
sample times at both ages. Row 2c requires a latch decision. Across all ten warm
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
design work under [#534][cold-read]. A full 2c grade still needs signed
decision latency and final differential at each point's achievable aged level, with the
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
| **Four-row bitline capacitance** (#80/#88/#261) | **2a and 2b.** The largest extracted bitline wiring capacitance is 0.955559 fF on `rbl_2`. The latch-free design-card column (`C_SN` = 0.672741 fF, ideal periphery, October worker `c6d73a3`) met its campaign checks at all 30 corner-age points on the staggered write schedule. The cold separation and latency clearance applies only to the four-row load on that worker. At 2 fF both cold checks fail at `fs`, and separation and latency at 0.955559 fF remain ungraded on `f6eeac7`/ngspice 47. Only row 0 reached the campaign bound measured from the start of wordline fall. Section 1 identifies the executed decks by hash and explains the stale `c_sn_ff` field in the October case CSV. Minimum separation was 102.376 mV and worst stored-'1' latency was 9.145 ns, both at `fs`/−40 °C aged. Across all 1,920 cases, the largest absolute residual on any selected or unselected node was **60.1853 mV at 24.5 ns after select**. Its baseline precedes select by 2.5 ns and its end sample precedes the tail endpoint by 0.5 ns. Disturb between the specified endpoints remains ungraded. Section 1 compares this sample with the 10 ns sense-time excursion for the cold cases. At `fs`/−40 °C both 10 fF campaigns fail separation and record 32/32 missing stored-'1' crossings at each age. The November timer used a fixed 0.800 V. The October control timed a 0.1 V fall from the sampled pre-read bitline as required for the 2b grade (section 1). | The 10 fF baseline and 2 fF sensitivity load remain assumptions under Q4. [Extraction](../layout/gain_cell_2t_array.parasitics.summary.json) · [October column results](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/summary.json) |
| **Direct aged read with the latch attached** | **2b and 2c.** Both four-row decks use an explicit 0.955559 fF capacitor for bitline wiring. In the aged-read deck, latch gates and drain diffusions on the bitline add to its loading. The November layout-card bench (`C_SN` = 0.538402 fF array wiring, corrected latch, worker `f6eeac7`) wrote through the access transistor. Its nominal 5.03 µs hold gave a 5030.100 ns dwell between wordline crossings (section 1). At latch enable, 10 ns after select with the read wordline still low, the selected storage node moved by more than 0.1 V from its pre-read level in all 320 main cases. The largest absolute excursion was **0.308122 V** at `sf`/27 °C. **Row 2b disturb remains ungraded on this bench.** At the 5030 ns hold setting the archived read wordline falls at 5126.2–5126.3 ns and stays low. Replay with the operational rising release edge and extend the transient through its 0.9 V crossing plus 5 ns. Compare each selected and unselected node at that endpoint with its value immediately before select, with the latch enabled and write-back suppressed through the tail. Report the largest unselected change. This bench times the latch from enable. Row 2b times the column's 0.1 V fall from select before regeneration or in the matched latch-disabled replay. For 2c, **320/320 warm main cases at that dwell** ended with the correct sign and at least 0.9 V differential swing, including every stored '0'. The timer measured the first 0.9 V crossing of the absolute differential (`dabs`) after enable. The longest time was **0.133 ns**. The analyzer read the sign from `dend` at transient end. The time to the correct-polarity crossing remains ungraded. | At 1.8 V, the 320 cases represent 80 distinct stimuli (ten warm points × two stored values × four of eight neighbour patterns). Each stimulus repeats under four selected-row labels on one lumped bitline with the selected cell written last. Physical row-position coverage remains open. The ideal drivers, assumed 100 mV reference offset and global corners without mismatch limit this result to the tested cases. A cold write–hold–read with the latch attached remains outstanding. [Column deck](../sim/loaded-column/extracted-crbl/decks_p244/crbl_ext4row_refresh_bound.spice) · [Aged-read deck](../sim/aged-read/aged_read.spice) · [Aged-read summary](../sim/aged-read/results/aged_summary_20261118T201556Z.json) · [Aged-read cases](../sim/aged-read/results/aged_points_20261118T201556Z.csv) · [Timer and end sample](../sim/aged-read/gen_aged_read.py) · [Decision analysis](../sim/aged-read/analyze_aged_read.py) · [Row 2b disturb measurement](../sim/loaded-column/README.md) · [Bench and coverage](../sim/aged-read/README.md) |
| **Aged storage voltage for row 2c** | **2c remains ungraded.** The December operating-point sweep screens the achieved **pre-read** voltage at a matching card, explicit `C_RBL`, corner, temperature and reference offset. At `fs`/27 °C and 100 mV offset the four-row design-card sweep first resolved at 0.85 V with all four storage nodes initialized to that level. The November `uic` sweep gave 0.70 V on its **during-read** axis. At a 1.0 V starting level the read-select edge drops the storage node by 0.205–0.2062 V before latch enable in the operating-point sweep. | In the paired `sf`/125 °C closed-loop experiment (pattern 1111, cycle 1), row 2 misread a stored '1' at 0.969898 V pre-read. Clamping the two restored neighbours changed the enable differential from +17 to −243 mV and row 2 read correctly at 0.952415 V. To grade an aged case, measure its signed crossing with its neighbour states and write history reproduced, or demonstrate that the tested conditions bound it. [Paired neighbour experiment](../sim/closed-loop-refresh/README.md) · [Paired measurements](../sim/closed-loop-refresh/results/closed_loop_summary_d5030nbr_20261119T024944Z.json) · [Design-card pre-read sweep](../sim/sense-opstart/results/opstart_crbl_ext4row_p244_l293_summary_20261202T050123Z.json) · [Layout-card pre-read sweep](../sim/sense-opstart/results/opstart_crbl_ext4row_layoutcard_p244_l293_summary_20261202T050328Z.json) |
| **Stored-'1' floor at the four-row load** | **2d.** On the October worker (`c6d73a3`/ngspice 46), all 640 warm stored-'1' cases on the four-row design card exceeded 0.9 V at the recorded samples. At `fs`/27 °C the post-write minimum was 0.938086 V at both ages (common 99.5 ns sample after all four writes), and the aged minimum was 0.934665 V at 5048.445 ns. Both the fresh (107.5 ns) and aged node samples precede precharge release by 0.5 ns and the start of read select by 2.5 ns. Among the 320 cold cases the corresponding minima were 0.869663 V and 0.866505 V at `fs`/−40 °C. The post-write sample establishes the floor failure there. The early sample leaves the pre-select level open. The four-row result remains ungraded on the project pin (`f6eeac7`/ngspice 47). | The cases contain the selected row's after-write and pre-read measurements. The pre-select floor requires a sample at that edge or a bound over the intervening 2.5 ns. The macro also requires its bitline extraction and real periphery. [October column cases](../sim/loaded-column/extracted-crbl/results/20261029T203633Z/cases.csv.gz) |
| **Macro bitline capacitance and periphery** | 3b, 3c and 6a–6d need macro-sized extraction. For row 2e the latch-free column lumps wire and sense input into 10 fF. The December deck adds latch capacitance to its 10 fF capacitor. | The 2-, 4- and 8-row wiring extractions omit macro periphery. Separation, latency and `t_row_refresh_op` depend on loading. The macro’s row-refresh time therefore affects its row 3b request-to-accept wait. |
| **Latch offset and stored-'1' decisions** (#81/#249/#384/#484) | **2e.** The November ten-point warm separation minimum (328.8502 mV) exceeds 6σ (114.894 mV) for the four sampled offset corners. The other six had no November fit. The alternative `probit_fit_din` on the same four points gives σ = 19.6296 mV and 6σ = 117.778 mV. The historical cross-bench comparison **fails** (147.4769 < 161.568 mV). The latch-connected Q6 grade remains open. The first value comes from the latch-free 10 fF column and the second from the December 15-point stored-'0' nominal precharge-minus-reference fit with the latch attached on top of 10 fF. An illustrative local debug probe at `ss`/−40 °C gave nominal stored-'1' margins of 74 mV latch-free and 36 mV latch-loaded. The measured enable-time differential has its own fit (`probit_fit_din`, μ = −5.2666 mV and σ = 26.7708 mV at `sf_mm`/−40 °C) for the stored-'0' probe near 0.90 V common mode. Direct counts give the errors at the committed reference. At `ss_mm`/−40 °C the December run measured **519/1536 stored-'1' errors** with read-device mismatch and all four nodes initialized high at 0.8989448 V. November measured that voltage 2.5 ns before select on row 0 of written pattern `0001`. Section 1 gives the corresponding `fs_mm`/−40 °C error counts at both imposed pre-read voltages and the fit intervals. The `fs`/−40 °C signed margins come from the latch-free column at the fixed 0.825097 V reference (−47.1181 mV fresh, −49.3402 mV aged). Yield remains ungraded. **6d** awaits mismatch Monte Carlo at extracted-macro load. | The separate November cell study covers fs_mm/27 °C. The #384 yield report pooled 64 draws per corner across four corners (worst fitted σ = 20.19 mV). The worst-corner tail and array yield remain unvalidated. [November stage fit](../sim/sense-mismatch/results/mismatch_summary_20261115T115508Z.json) · [November cell study](../sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json) · [December centred-reference fit](../sim/sense-mismatch/results/centred_summary_20261202T030351Z.json) |
| **Total offset and reference-generator offset at the applicable load** | 2e, 6d, indirectly 2a | All 15 Q6 points have a December stored-zero latch fit at the assumed 10 fF load. The December campaign lacks a seeded-degradation run and a `klt yield` report with a sample-size verdict and Clopper–Pearson yield bound. At the committed reference its stored-zero control returned a one in 2/1536, 1/1536 and 2/1536 trials at tt, ff and sf respectively, all at −40 °C. The summary records `row_2e_graded: false`. A total-offset comparison still needs the stored-one read-device spread and the physical reference generator's offset. The December deck simulates an ideal 0.825097 V source. A sense-stage bench already uses the four-row extracted 0.955559 fF load. Mismatch characterization at the applicable extracted macro load remains outstanding (extension of #81, `offset_yield_validated: false`). [Four-row sense-stage bench](../sim/sense-stage/sense_stage_crbl_ext4row_p244_l293.spice) |
| **Operating-range ratification** (`operating-range-decision-PROPOSED.md`) | Every corner set above | Items 2 and 6 use the 15-point grid under Q6. The −40 °C target remains unmet (#534); range ratification is tracked in #385 |
| **Chipalooza Challenge #4 rules** (`https://opencircuitdesign.com/chipalooza/rules-4.html` is published — Rule 2: "The official start date for the Chipalooza Challenge #4 is Monday, November 9, 2026." — checked and fetched 2026-11-23, HTTP 200; see [`docs/chipalooza/challenge-4-proposal.md`](../docs/chipalooza/challenge-4-proposal.md)) | **4a, 4b (command set, mode, SCK limit)**: not defined on the page (`SPI` and `SCK` do not appear on `rules-4.html`, fetched 2026-11-23; Rule 7 lists "Up to 24 digital controls (inputs) and 12 digital test signals (outputs) as needed", and Rule 20 states "The slot size and I/O configuration (TBD) will be specified in the harness repository"). **5a, 5b (which deck counts as full)**: not defined on the page (`rules-4.html`, fetched 2026-11-23, states in Rule 16 "Sign-off data is required (i.e., final DRC and LVS results)." and in Rule 18 "Every design should follow the repository template (once it has been made available)." and "The repository template will contain scripts for running basic sign-off verification"; `ERC` and which DRC/LVS rule deck or coverage threshold counts as full are not named on the page). **6 as a whole (supply and corner definitions the harness uses)**: defined on the page (fetched 2026-11-23) — nominal supplies in Rule 7 ("Supply voltages at 1.8V (digital) and 3.3V (analog)") and the corner-verification requirement and 110 °C ceiling in Rule 19 ("Post-layout designs must be verified over PVT corners for commercial spec (maximum 110°C is acceptable; a wider spec is obviously preferred)."); not defined on the page — any supply tolerance band (Rule 7 states nominal values only, with no +/- percentage or min/max rails), an enumerated process/temperature corner list or lower temperature bound (Rule 19 names only the 110 °C upper acceptability ceiling), and slot size / I/O configuration or test specifics in Rules 20 and 27 ("The slot size and I/O configuration (TBD) will be specified in the harness repository", "There will be updates regarding specifics of layout and test which have yet to be determined"). Whether the harness repository referenced by Rule 20 exists or defines any TBD item was not checked | SPI, sign-off deck and unenumerated PVT/supply details here remain assumed from earlier rounds' rules or repo proposals where `rules-4.html` (fetched 2026-11-23) leaves them unstated or TBD (the repo's proposed 125 C ceiling is hotter than Rule 19's 110 °C acceptability ceiling; no item's grading, pass threshold or Q7 ruling changes). This record makes no rules-compliance claim |
| **Storage-node capacitance, usable droop and refresh margin** | 3a, 6b, 6c | The ratified 5.03 µs interval uses the 1.106463 fF assumption. With wiring-only capacitances and fixed leakage from a bench omitting drawn diffusion geometry, the 0.9 V assumed droop gives 6.1165 µs for the regenerated single cell and 4.8951 µs for the minimum array node. At 0.672741 fF the hot-corner cross-bench droop gives 4.532–4.871 µs. These sensitivities leave the physical margin unresolved. At `sf`/125 °C the isolated bench gives correct final decisions at a 5030.100 ns terminal dwell. On cycle 1 of the four-row schematic, `baseline_analog` reads correctly and restores 32/32 cases at 2500.100 ns and writes back the wrong bit in 6/32 cases at 5030.100 ns. At each dwell `rtl_hold` reads all eight stored ones correctly and restores 0/8 to the 0.95 criterion. This demonstrates a sub-deadline restoration failure on the schematic. The extracted macro remains ungraded at exactly 5029.945 ns. Section 1 gives the subsequent cell dwells and the RTL samples used to measure the 0.30484 V loss. Q1 requires matched extracted-macro write, hold and read measurements. |
| **`N_rows` and the real `t_row_refresh_op`** | 3b, 3c, 6c | Row 3c's arithmetic overhead envelope spans 4 to 1,024 rows as an ASSUMPTION. Row 3b's request-to-accept wait depends on the number of rows refreshed back-to-back and the duration of each refresh. The committed example assumes 32 rows and 34 cycles per row refresh. To run the [scheduler](../digital/refresh-scheduler/refresh_sched.v), `N_ROWS × T_ROW + T_ACC + GUARD ≤ INTERVAL` must hold. This admits at most `floor((INTERVAL − T_ACC − GUARD) / T_ROW)` rows, or 146 at `INTERVAL` = 5,029, `T_ROW` = `T_ACC` = 34 and `GUARD` = 2. Each configuration still has to meet row 3a's refresh deadline and demonstrate foreground service in row 3b |
| **A sense cell design** (sizes are first pass) | 2a to 2e on the real cell | Sense-stage topology and sizes are an ASSUMPTION |

## 5. Overlap with issue #74

#74 (refresh scheduler behavioral model) owns the *scheduler-level deadline
invariant* "no row's time-since-last-write exceeds `refresh_interval`".
Condition 3a grades that invariant at the interval in section 2. Its definition
and mutation check live with #74's testbench. The rows that go beyond #74 are 3b (measured foreground stall, reported with the pending request accounted for; no numeric bound), 3c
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
operator rulings on Q2 through Q7 are recorded below. The Q2 proxy results from #429 are in [Row 2e measurements](#row-2e-measurements). Q1's refresh budget
remains with the operator in #208 and PR #223.

- **Q1. Refresh margin versus extracted `C_SN` and usable droop.** The section 2
  interval is half of the 10.05989 µs retention estimate, which rests on the ASSUMED 1.106463 fF. The
  original question used the August single-cell extraction (1.09× modelled
  dwell). With wiring capacitance alone, 0.9 V assumed droop and fixed
  leakage from a bench omitting drawn diffusion geometry, the regenerated
  isolated cell gives 6.1165 µs (1.22×) and the array minimum 4.8951 µs.
  At `sf`/125 °C the cross-bench droop of 0.6668–0.7168 V
  gives a 4.532–4.871 µs sensitivity on the isolated-cell wiring. Section 1
  distinguishes the 4.44 µs geometry-matched DC estimate on `sn_3_0` wiring
  from the 22.11 µs measured 0.9 V drop on extracted `sn_0_0`. Applying
  the absolute 0.9 V floor to the 1.216843 V example write allows only
  0.316843 V of droop. At 0.672741 fF and 98.9888 pA the resulting
  sensitivity is 2.153 µs. How long
  does each row of the extracted macro retain its data after a matched
  write and hold, while meeting the pre-read floor and resolving correctly?
  Section 1 gives the waveform evidence and row 6b specifies the dwell sweep.
  Rows 3a and 6b use the unrounded section 2 interval pending Q1. *With the operator: #208, PR #223.*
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
  when centred). Applying that threshold requires its own two-key
  ratification under section 6. [December 1 direction #466](https://github.com/2AMLogic/sky130-gcedram/issues/466) · [Proposed threshold decision](row-2e-per-decision-threshold-decision-PROPOSED.md)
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
  tolerance band required before item 6 is graded? [Q7 ruling, #396](https://github.com/2AMLogic/sky130-gcedram/issues/396)
  **Resolved by operator ruling, 2026-11-23 (option a; round 20261121-r19,
  r19-q293, slate r19-s26; #396):** "Grade item 6 at 1.8 V only, with the
  absence of a supply band stated next to every graded result." No supply
  band is required, and none has been simulated. Options b (a +/-10 % `VDD`
  band) and c (wait for the Chipalooza rules-4.html) were ruled out. The
  operator chose nominal supply to match the committed grids and allow the
  first extracted-macro run to be graded before a supply sweep. The SRAM
  specifications for GF180 (3.3 V) and SG13G2 (1.2 V) each include a ±10%
  band in their own grids. [GF180 SRAM grid](https://github.com/2AMLogic/gf180-sram/blob/2f9a51be5070ffb8767cdb11173025d3c95c3d4f/spec/sram.md) · [SG13G2 SRAM grid](https://github.com/2AMLogic/sg13g2-sram/blob/00b34e8afa347a386dcc13c223235c0ce0592bc3/spec/sram.md)
  The gain-cell record stays PROPOSED under the existing thresholds.
  If the harness later defines a supply band, that is
  a new decision record, not an edit here.

**Next step once the operator has answered.** This record then goes to the
`ee-key` and `market-key` reviews per section 6. That two-key pass is not run
by the update that added these links (issue #386): it follows the operator's
answers, Q1 included.

[cold-read]: https://github.com/2AMLogic/sky130-gcedram/issues/534

## 8. What this record does not do

- It does not edit `retention-refresh-budget.md` or any other ratified file,
  nor `operating-range-decision-PROPOSED.md`.
- It does not claim any row is met at the macro level. A partial-evidence
  note on a row (for example row 2e) applies only to the evidence it names and
  is not a grade of the row's full condition; macro sign-off still requires
  both keys under section 6.
- The macro requires refresh. The separate README density requirement remains unmet for the
  baseline. Its drawn cell uses 2.8× the area of the 2.070 µm² SRAM-rule
  6T cell, and its ringed 4×4 array uses 4.1× that bare-cell area per bit.
  The experimental compact v2 has a 1.399 µm² drawn pitch and a ringed
  array area of 2.842 µm²/bit. Its electrical impact remains open.
  A macro density comparison requires
  total area per usable bit at matched capacity, including periphery on both designs. [Density comparison and decision #100](density-vs-sram.md)
- It uses public sources only: the shipped sky130 models, the committed
  netlists and write-ups in this repo, and the public Chipalooza pages cited
  in `docs/chipalooza/challenge-4-proposal.md`.
