# Sense-stage Monte Carlo mismatch study (issue #81)

Epic #24 items 2 and 6. This is the follow-up to
[`sim/sense-stage/`](../sense-stage/README.md) (issue #60), whose README
lists the mismatch/offset budget as "NOT AVAILABLE". **Everything here sits
under the PROPOSED, UNRATIFIED operating range** of
[`spec/operating-range-decision-PROPOSED.md`](../../spec/operating-range-decision-PROPOSED.md)
(27 C and 125 C, `VDD` = 1.8 V). No -40 C point, no other supply. No spec
file, retention CSV or decision record was edited. `offset_yield_validated`
stays **false**.

## Scope: what is and is not established

**Established** (with the evidence below):

* The input-referred offset distribution (sigma, mean, 95 % CIs) of **this
  latch** (the sense-stage latch, first-pass sizes) from the sky130 PDK's own
  Vth-mismatch model, at **four corners only**: tt/27 C, fs/27 C, ss/125 C,
  sf/125 C, `VDD` = 1.8 V.
* At the least-margin corner (fs/27 C), the spread of the differential that
  the read device and column deliver to the latch, and the end-to-end decision
  probability per stored level with mismatch on every device.

**Not established**:

* **No array-level yield.** Every probability below is per decision for one
  latch or one column instance. Nothing here is a macro, column or bank
  yield, and the error-rate figures are not a bit-error rate of the macro.
* No error rate below about 1 % is **observed**. The 1e-3 and 1e-6 figures
  are extrapolations of a fitted normal model (labelled as such).
* No corner other than the four above (ff not run), no supply tolerance, no
  temperature between 27 C and 125 C, no layout, no extracted `C_RBL`.
* No offset-cancellation, trimming or sizing study. The latch sizes are the
  first-pass sizes of #60; a different latch has a different sigma.
* The mismatch model is the PDK's (Vth only, see below). No silicon data; no
  current-factor (beta) mismatch, because the PDK model does not include it.

## Mismatch model availability (pinned PDK)

Checked against the pinned `sky130A` (`open_pdks`
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`, [`docs/pdk-pin.md`](../../docs/pdk-pin.md)),
`libs.tech/combined/sky130.lib.spice` (sha256 `48de7c67...133c84`, the same
hash klt recorded in both reports):

| What | Where (line numbers in the pinned file) | Finding |
|---|---|---|
| plain corners `tt` `ss` `ff` `sf` `fs` | `.lib tt` 82, `.param MC_MM_SWITCH=0` 83 (same at 110, 137, 164, 191) | mismatch **off**: this is what `sim/sense-stage/` used |
| mismatch corners | header comment "Corners with mismatch analysis" 48-73 lists `tt_mm`, `ss_mm`, `sf_mm`, `fs_mm` (not `ff_mm`) | header list is incomplete |
| `_mm` sections | `.lib tt_mm` 730, `sf_mm` 757, `ff_mm` 784, `ss_mm` 811, `fs_mm` 838; each sets `.param MC_MM_SWITCH=1` on the next line (731, 758, 785, 812, 839) | **available** for all five corners, `ff_mm` included |
| `sky130_fd_pr__nfet_01v8` | `continuous/models_fet.spice` 10041 (`swx_vth = ... + sw_mm_vth0_..._nfet_01v8*mismatch_factor*MC_MM_SWITCH*AGAUSS(0,1.0,1)/sqrt(l*w*mult) ...`) and 10047 (`delvto = {swx_vth*(geometry factors)}`) | per-instance Vth draw, active under `MC_MM_SWITCH=1` |
| `sky130_fd_pr__pfet_01v8` | `continuous/models_fet.spice` 31462 (`delvto = {... + sw_mm_vth0_..._pfet_01v8*mismatch_factor*MC_MM_SWITCH*AGAUSS(0,1.0,1)/sqrt(l*w*mult)}`) | per-instance Vth draw, active |
| coefficients | `continuous/models_global.spice` 63 (`sw_mm_vth0_sky130_fd_pr__nfet_01v8 = 3.356e-03`), 68 (`..._pfet_01v8 = 5.856e-03`) | Vth only; the `deltox` / `mulu0` mismatch lines next to them are commented out |

(`models_fet.spice` sha256 `18be82d0...894f18`, `models_global.spice`
sha256 `ac9df6f4...d9e171f` at the pin.)

Reading the formula (a derivation from the model text, not a simulation):
sigma(Vth) per device is about **20 mV** for the latch NFET (1.0/0.15 um;
3.356 mV / sqrt(0.15) times the NFET geometry factors 1.42 x 1.21 x 1.37),
about **10.7 mV** for the latch PFET (2.0/0.15 um; the PFET geometry factors
do not multiply the mismatch term), and about **55 mV** for the minimum
0.42/0.15 um read device.

**`klt sim` can select these sections and seed the samples.** A bare
`corners.process` name such as `fs_mm` emits `.lib <lib> fs_mm`, and
`monte_carlo: {n, seed, vary: "mismatch"}` writes a per-sample
`.options seed=` card (klt `docs/cli/sim.md`, "Corner axes" and "Monte Carlo
sampling"). Both reports record `environment.monte_carlo.family_mismatch`
with `mosfet: active: true`. The analysis checks rather than assumes it: 40
distinct seeds per corner, and replicas at the same differential in one
sample disagree 379-405 times per corner (they would never disagree if the
draws were not per instance).

**ASSUMPTION / limitation: which devices carry mismatch.** The curator asked
for latch plus read device, with footer/header, write device and precharge
nominal. The PDK switch is **global per `.lib` section**, and
`mismatch_factor`/`MC_MM_SWITCH` are not subcircuit parameters, so mismatch
cannot be turned off per instance without editing the PDK model cards (not
done). In consequence:

* stage-only deck: the four latch devices **and** the footer and header carry
  mismatch. Footer and header are shared by both latch halves (common mode),
  so their contribution to the differential offset is second order; it is
  included in sigma, not removed.
* cell deck: every FET carries mismatch (latch, footer, header, all four
  rows' write and read devices). The precharge and reference switches are
  ideal `sw` elements and carry none.

## What was built

| File | Role |
|---|---|
| [`gen_sense_mismatch.py`](gen_sense_mismatch.py) | generates the four files below; imports the latch devices, sizes, timing and bias from `sim/sense-stage/gen_sense_stage.py` so the two cannot drift |
| [`sense_mismatch.spice`](sense_mismatch.spice), [`request.json`](request.json) | stage-only deck: 25 differentials (0, +/-2, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 150 mV) x 6 replica latches = 150 independent latches per sample; `tt_mm`/27, `fs_mm`/27, `ss_mm`/125, `sf_mm`/125 (the cross product minus `exclude`); `monte_carlo` n = 40, seed 2026100981, `vary: mismatch`; `backend: batch` |
| [`sense_mismatch_cell.spice`](sense_mismatch_cell.spice), [`request_cell.json`](request_cell.json) | end-to-end deck at `fs_mm`/27 only: stored '1' at 0.60 .. 1.00 V (0.05 V steps) and stored '0' at 0.0 V, references 50 and 100 mV below precharge, 4 replicas each (80 instances, 4-row column each); same `monte_carlo` seed, n = 40 |
| [`analyze_sense_mismatch.py`](analyze_sense_mismatch.py) | reduces a committed report to a per-trial CSV and a per-corner summary (writes new files only) |
| [`sense_mismatch_centred_ref.spice`](sense_mismatch_centred_ref.spice), [`request_row2e_centred.json`](request_row2e_centred.json) | the CENTRED-REFERENCE deck (issue #484, below): end-to-end like the cell deck, ONE committed reference `VREF_C` = 0.825097 V (ASSUMPTION, recomputed from the 2a summary), 108 instances; all 15 Q6 corners (cold included), `monte_carlo` n = 128, seed 20261202484; transient from the operating point (no `uic`) |
| [`test_sense_mismatch.py`](test_sense_mismatch.py) | stdlib checks: generated files not stale, scope inside the PROPOSED range, `monte_carlo` recorded, baseline sense-stage request untouched, fit recovers a known distribution, summaries reproduce from the committed reports, failed samples kept; wired into CI |
| `results/` | append-only evidence (below) |

Same stage as #60 (ASSUMPTIONS: `C_RBL` 10 fF, precharge 0.9 V, ideal
switches and drivers, ideal matched dummy load, latch enable 10 ns after the
select edge, decision window 5 ns, decided at `|d|` >= 0.9 V). The stage-only
common mode is the #60 one (reference 0.8 V, `rbl` = reference + d). The
transient stops 10 ns after enable instead of 20 ns (the window is 5 ns).

## How it was run (host rules)

* Both grids went to the **batch fleet** as `klt sim` requests with
  `monte_carlo`; nothing was looped locally. Client: throwaway
  `uvx --from klayout-tools==0.6.0 klt` (no host tool changed).
  * stage: fleet job **`klt-sim-17a21079e70b`** (c7i.8xlarge, spot, state
    `done`, 767 s), 160/160 samples pass.
  * cell: fleet job **`klt-sim-56a2e9d55c36`** (c7i.8xlarge, spot, state
    `done`, 207 s), 40/40 samples pass.
* One **local** single-run debug probe (`tt_mm`/27 C, no `monte_carlo`,
  `--backend local`, one ngspice run, 12 s) was run first to confirm that the
  `_mm` section yields per-instance spread. It is not recorded as evidence.
* No sample failed or produced a missing value (counts are in the summaries:
  `n_failed_samples`, `missing_values`, `n_no_definite_polarity`, all 0).
  The CSVs hold one row per sample x instance either way.

## Evidence (append-only)

Files in [`results/`](results/) are protected by `sim/check_append_only.py`.
Rerun with a **new** run id; never edit these.

| File | Content |
|---|---|
| `klt_report_20261009T141819Z.json.gz` | raw klt report, stage-only (gzip; 29 MB uncompressed) |
| `mismatch_points_20261009T141819Z.csv` | 24 000 rows: 4 corners x 40 samples x 150 latches |
| `mismatch_summary_20261009T141819Z.json` | per corner: sample counts, per-differential proportions with Wilson 95 % CIs, probit fits with profile-likelihood CIs, goodness of fit, extrapolated differentials, controls |
| `klt_report_cell_20261009T141826Z.json.gz` | raw klt report, end-to-end at fs/27 C (gzip) |
| `mismatch_cell_points_20261009T141826Z.csv` | 3 200 rows: 40 samples x 80 instances |
| `mismatch_cell_summary_20261009T141826Z.json` | per (reference, level): proportions with CIs, `din` statistics; per reference: lowest zero-error level, droop bracket |

The `.gz` files are `gzip -9 -n` of the klt `--format json` output with the
job bucket name replaced by `<redacted-bucket>` (as in `sim/sense-stage/`);
everything else is unmodified. The size problem is filed as klayout-tools
friction [#2975](https://github.com/2AMLogic/klayout-tools/issues/2975).
Netlist sha256 (as hashed by klt): stage
`22693170c7928b92d2cfc19016da8fceb201aa2785fda8db6a1b23fcb4615e53`, cell
`411967c4b95c5e2c2c3df1e20fdb4c7a1d47dde243de913c16028d015517ea80`; ngspice-46.

Reproduce: `python3 -I sim/sense-mismatch/gen_sense_mismatch.py`, then
`uvx --from klayout-tools==0.6.0 klt sim --format json sim/sense-mismatch/request.json > sim/sense-mismatch/results/klt_report_<NEW_RUN_ID>.json`
(and `request_cell.json` to `klt_report_cell_<NEW_RUN_ID>.json`) with
`KLT_SIM_BACKEND=batch`, optionally `gzip -9 -n`, then
`analyze_sense_mismatch.py` on each report.

## Method

Each latch instance has its own random offset. At a differential `d` the
latch decides '0' (`d` -> +1.8 V) or '1'. Over all 240 latches per
differential per corner (40 samples x 6 replicas), the model
`P(decide '0' | d) = Phi((d - mu) / sigma)` is fitted by maximum likelihood
(probit, 6 000 decisions per corner). `sigma` is the input-referred offset
standard deviation, `mu` the systematic offset. The 95 % intervals are
**profile-likelihood** intervals (chi-square, 1 dof). The textbook
chi-square interval on a sample standard deviation does not apply, because
no latch's offset is observed directly, only its decisions. A second fit
uses the measured differential at the enable instant (`din`) instead of the
nominal `d`; with mismatch, `din` differs from `d` by a 0.7-2.7 mV (1 sigma,
by corner and `d`) pre-enable drift, which the nominal fit counts as part of the offset.

## Results: latch offset (stage only)

| Corner | sigma (mV), nominal `d` [95 % CI] | mu (mV) [95 % CI] | sigma (mV), `din` [95 % CI] | Pearson chi2 / dof | smallest \|d\| with 0 errors at it and above, both polarities (of 240 each) | d at 1e-3, ASSUMPTION (mV, point / upper) | d at 1e-6, ASSUMPTION (mV, point / upper) |
|---|---|---|---|---|---|---|---|
| tt/27 C | **17.7** [16.7, 18.7] | -0.15 [-1.02, 0.72] | 18.5 [17.5, 19.6] | 23.4 / 21 | 60 mV | 54.7 / 58.9 | 84.1 / 90.0 |
| fs/27 C | **16.3** [15.4, 17.3] | -0.34 [-1.16, 0.48] | 16.8 [15.9, 17.9] | 18.4 / 21 | 50 mV | 50.8 / 54.7 | 77.9 / 83.5 |
| ss/125 C | **17.6** [16.6, 18.7] | -0.04 [-0.91, 0.82] | 18.4 [17.3, 19.5] | 14.5 / 21 | 50 mV | 54.5 / 58.7 | 83.8 / 89.8 |
| sf/125 C | **19.2** [18.1, 20.3] | -0.53 [-1.45, 0.39] | 19.6 [18.5, 20.8] | 23.7 / 21 | 60 mV | 59.7 / 64.2 | 91.6 / 98.0 |

* The normal model fits at every corner (Pearson chi-square close to its
  degrees of freedom). The systematic offset is zero within its CI
  everywhere, as expected for a symmetric stage.
* Every trial reached a definite polarity, and every correct decision was
  within the 5 ns window, so P(correct) and P(resolves in window) coincide
  (per-differential values and Wilson intervals are in the summary).
* **Resolution limit of the data.** 240 trials per differential with zero
  errors bound the error rate at that differential to <= 1.24 % (one-sided
  95 %). That is the smallest error rate these runs observe. The 1e-3 and
  1e-6 rows are **ASSUMPTION targets** (no ratified error-rate target exists)
  evaluated by **Gaussian extrapolation** of the fit, 3.09 and 4.75 sigma.
  "upper" uses the upper CI of sigma and the larger \|mu\| bound. The 1e-6
  figure is about 2.5 sigma beyond anything observed; it is not a measurement.

Read against #60: the stage-only sweep there resolved every point down to
1 mV because global corners have no mismatch. With mismatch, a 1 mV input is
a coin flip (P(correct) 0.45-0.61 at +/-2 mV). The 100 mV reference spacing
used as a placeholder in #60 is about 5-6 sigma of this latch's offset; the
20 mV reference that gave the best usable droop there is about 1.0-1.2
sigma, which **is not credible** for this latch.

## Results: read device and column (fs/27 C, end to end)

Two quantities, kept separate. The read-device (cell/column) spread is
**not** folded into the latch sigma above.

**Read-device-induced spread of the delivered differential.** Standard
deviation of `din` (differential at the enable instant) over 160 trials per
level. For context: with a stored '0' (read device off) it is 1.0-1.3 mV, and
the stage-only `din` spread at fs/27 C is about 1.5 mV, so almost all of the
spread below comes from the cell and column devices (dominated by the read
device, sigma(Vth) about 55 mV by the formula above). The distribution is
strongly skewed near threshold; mean and standard deviation are descriptive
only (min/max are in the summary).

| stored '1' (V) | 0.80 | 0.85 | 0.90 | 0.95 | 1.00 |
|---|---:|---:|---:|---:|---:|
| `din` std (mV), ref 50 mV | 251 | 177 | 121 | 54 | 47 |
| `din` std (mV), ref 100 mV | 217 | 212 | 126 | 76 | 51 |

For comparison, the latch offset sigma at this corner is 16.3 mV. Near the
resolvable limit the cell-side spread is an order of magnitude larger than
the latch offset.

**End-to-end decision (latch + cell + column, all with mismatch).** Trials
that resolved correctly within the window, of 160 (Wilson 95 % CI in the
summary):

| stored '1' (V) | 0.60 | 0.65 | 0.70 | 0.75 | 0.80 | 0.85 | 0.90 | 0.95 | 1.00 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ref 50 mV | 14 | 45 | 86 | 130 | 154 | **160** | 160 | 160 | 160 |
| ref 100 mV | 1 | 16 | 48 | 105 | 147 | 156 | 159 | **160** | 160 |

Stored '0' at 0.0 V resolved 160/160 at both references.

| Reference | lowest level with 0 errors at it and above | same, global corner without mismatch (#60) | Phase 2 written '1' min (V) | usable droop at this resolution (V) [pessimistic, optimistic] | stored '1' at 0.9 V |
|---|---|---|---|---|---|
| 50 mV | 0.85 V | 0.70 V | 0.932 | [0.08, 0.13] | 160/160 |
| 100 mV | 0.95 V | 0.75 V | 0.932 | [-0.02, 0.03] | 159/160 |

"0 errors" here means <= 1.85 % per decision (one-sided 95 %, 160 trials);
a tighter error rate would push these levels higher.

## FINDING (for the delta_V assumption; no spec change)

At the least-margin corner, fs/27 C, mismatch raises the lowest stored '1'
level that resolves without error in 160 trials from 0.70 V to 0.85 V
(50 mV reference) and from 0.75 V to 0.95 V (100 mV reference). Against the
Phase 2 written level (0.932 V min), the usable droop that leaves is at
most 0.08-0.13 V at the 50 mV reference. At the 100 mV placeholder reference
it is about zero: a stored '1' at exactly `VDD`/2 = 0.9 V already failed once
in 160. Without mismatch, #60 measured 0.18-0.28 V at this corner. The
#60 finding (the `VDD`/2 = 0.9 V droop assumption is not supported by this
stage) is therefore **strengthened** at this corner. The cause is the
spread of the read path (read device), not the latch offset.

This is a finding about an assumption, **not a proposed spec number**.
Caveats that bound it: 160 trials (about 2 % error-rate resolution, not a
memory-grade tail); written level taken from the Phase 2 nominal run (no
mismatch on the write path); all four rows at one level; ideal drivers and
precharge; `C_RBL` ASSUMPTION; `C_SN` 0.605354 fF (as #60, not reconciled
with the ratified ASSUMED value); first-pass latch; 0.05 V level grid; one
corner (the cell variant was run only at fs/27 C). Reconsidering `delta_V`
or the operating range needs a decision record.

> **Update (2026-12-02, issue #501): the cell deck's "stored '1' level" is the level DURING the read, not the pre-read level.** The deck starts its transient with `uic`, which cancels the select-edge disturbance of the storage node (the note in [`sim/sense-stage/README.md`](../sense-stage/README.md) says how). Re-run without `uic` with the same seeds as new dated evidence in [`sim/sense-opstart/`](../sense-opstart/README.md) (run `20261202T050617Z`): on the pre-read axis **no swept level up to 1.00 V resolves without error at either reference** (1.00 V: 159/160), so the usable droop against the 0.932 V written level is **none** (a written-level cell resolves in 71-98 % of decisions), and the latch reads 0.697 V at the labelled 0.85 V and 0.771 V at 0.95 V. The FINDING above is kept unchanged as the record on its own axis. The stage-only deck (`request.json`) has no storage nodes and is affected only through its latch tail nodes.

## klayout-tools friction filed

* [#2975](https://github.com/2AMLogic/klayout-tools/issues/2975): Monte
  Carlo reports grow to tens of MB of JSON, with no compact or columnar
  per-sample output (this study gzips its reports).
* [#2976](https://github.com/2AMLogic/klayout-tools/issues/2976): no Monte
  Carlo reduction for binary outcomes against a swept stimulus
  (comparator/latch offset by probit with CIs); this study implements it in
  `analyze_sense_mismatch.py`.

Selecting `_mm` sections and seeding samples worked as documented. The
fleet accepted client 0.6.0 (no version skew this time).

> Historical (open_pdks `c6d73a3`): not re-run under `f6eeac7`; no spec citation (issue #170, see `docs/pdk-requalification-inventory.md`).

> Update (2026-12-01, issue #470): the note above is superseded in part. The 2026-11-15 (issue #293, PR #324) and 2026-11-20 (issue #384, PR #389) re-runs recorded below ran on a worker stamped `open_pdks f6eeac7…` (ngspice-47), but every report's `pdk_stamp_comparison` is `not_comparable` (`client_stamp_unavailable`), so the study is still not re-qualified; it is now cited by spec row 2e (`spec/macro-pass-conditions-PROPOSED.md`) and `block-manifest.json` `6.analog`. The note above is kept unchanged as history.

## Post-#244 layout re-run (issue #249, 2026-10-28)

PR #248 (issue #244) regenerated the layout under klt 0.8.0 (cell 1.84 -> 2.115 um tall, extracted `C_SN` 0.605354 -> 0.672741 fF). This section records the re-run of this bench on the regenerated decks as **new dated evidence**; the earlier results above are untouched history of the pre-#244 layout. Tool: `uvx --from klayout-tools==0.8.0 klt sim --backend batch --format json` (jobs `klt-sim-c72c178ff165` (stage-only, `request.json`) and `klt-sim-952aa4dd279b` (end-to-end, `request_cell.json`), run `20261028T085441Z`, 0 errored samples); fleet worker ngspice-46, open_pdks stamp `c6d73a3` as reported in the klt report. Request files unchanged (same corners / seeds / thresholds); the decks were regenerated by `gen_sense_mismatch.py` first and match the committed ones.

Old = `results/mismatch_summary_20261009T141819Z.json` and `results/mismatch_cell_summary_20261009T141826Z.json`, new = the `20261028T085441Z` files of the same names (reports `klt_report_20261028T085441Z.json.gz`, `klt_report_cell_20261028T085441Z.json.gz`). Monte Carlo seeds and `n` are those of the committed requests, so old and new are sample-for-sample comparable.

| Study | Headline | Old | New |
|---|---|---|---|
| stage, sf_mm/125 C (worst) | latch offset sigma [95 % CI] | 19.16 mV [18.1, 20.3] | 19.16 mV [18.1, 20.3] |
| stage, tt_mm/27 C | sigma | 17.66 mV | 17.66 mV |
| stage, fs_mm/27 C | sigma | 16.31 mV | 16.31 mV |
| stage, ss_mm/125 C | sigma | 17.63 mV | 17.63 mV |
| end-to-end fs_mm/27 C, ref 50 mV | lowest level with 0 errors at and above | 0.85 V | 0.85 V |
| end-to-end fs_mm/27 C, ref 100 mV | lowest level with 0 errors at and above | 0.95 V | 0.95 V |

**No verdict change; every statistic is bit-identical to the committed run.** Both decks appear insensitive to the layout change: the stage-only study is the latch alone, and in the end-to-end study the stored level is swept directly, so the `C_SN` change (0.605354 -> 0.672741 fF) does not enter the quantities reduced here (cause inferred from the deck structure, not isolated by a separate run). The "stored '1' 0.85 / 0.95 V" findings above stand as written.

## Latch geometry correction re-run (issue #293, 2026-11-15)

Issue #293 fixed the latch device this bench simulates: the generators had retyped the latch/footer/header geometry, silently dropping the `nrd`/`nrs`/`sa`/`sb`/`sd` tokens of the schematic-derived `design/sense_latch.spice`, so both decks here (via `gen_sense_stage.py`'s constants) simulated a latch with no source-drain parasitic resistance. `gen_sense_mismatch.py` now emits the latch through `parse_cards()` from the design netlist, same as every other bench; the regenerated decks' token-level delta is exactly the five added tokens per latch device. This section records the re-run as **new dated evidence**; earlier results are untouched history. Tool: `uvx --from klayout-tools==0.9.1 klt sim --backend batch --format json --wait-for-capacity 600` (jobs `klt-sim-f872ef0c5e9e` (stage-only, run `20261115T115508Z`) and `klt-sim-bae0e70f165f` (end-to-end, run `20261115T115950Z`), 0 errored samples; runner klt 0.9.0, fleet worker ngspice-47). Corners and the Monte Carlo block are the committed ones (`tt_mm/fs_mm/ss_mm/sf_mm` x 27/125 C, `n=40`, `seed=2026100981`, `vary: mismatch`), so old and new are sample-for-sample comparable.

| Study | Headline | Old (`20261028T085441Z`) | New (stage `20261115T115508Z`, cell `20261115T115950Z`) |
|---|---|---|---|
| stage, sf_mm/125 C (worst) | latch offset sigma [95 % CI] | 19.16 mV [18.1, 20.3] | 19.15 mV [18.1, 20.3] |
| stage, tt_mm/27 C | sigma | 17.66 mV | 17.66 mV (bit-identical) |
| stage, fs_mm/27 C | sigma | 16.31 mV | 16.42 mV |
| stage, ss_mm/125 C | sigma | 17.63 mV | 17.71 mV |
| end-to-end fs_mm/27 C, ref 50 mV | lowest level with 0 errors at and above | 0.85 V | 0.85 V |
| end-to-end fs_mm/27 C, ref 100 mV | lowest level with 0 errors at and above | 0.95 V | 0.95 V |

**No verdict change.** With the same seeds the correction moves individual Bernoulli decisions near the threshold (tt_mm/27 C is bit-identical, the other corners re-fit to sigma within 0.1 mV and mu within 0.04 mV); the stored-'0' negative control still resolves everywhere and the "stored '1' 0.85 / 0.95 V" findings above stand as written. MC quantiles [2.5, 50, 97.5] are recomputed from the new run. No spec threshold was touched.

## T1 item 6 yield evidence for spec row 2e (issue #384, 2026-11-20)

`klt signoff --manifest block-manifest.json` graded `6.analog` (`no_evidence`,
no `spec_rows."6"`) before this section. Item 6 needs a `klt yield` JSON report
per statistical row; row 2e of
[`spec/macro-pass-conditions-PROPOSED.md`](../../spec/macro-pass-conditions-PROPOSED.md)
is the ratio *smallest passing separation (2a) >= 6 x input-referred offset
sigma* — still PROPOSED, not ratified. This section records the campaign, the
`klt yield` report now cited for that row, and exactly how the row's limit was
expressed to the pinned tool. `offset_yield_validated` stays **false** (nothing
here ratifies 2e).

### How `klt yield` was installed at the pinned version

The klt pin is 0.9.1 (`.github/workflows/signoff.yml`). The evidence commands
ran in throwaway environments, no host tool changed:

```
uvx --from "klayout-tools[yield]==0.9.1" klt yield ...        # klt-yield-native 0.1.0 wheel
uvx --from "klayout-tools==0.9.1" klt sim / klt signoff / klt yield-threshold ...
```

`klt-yield-native` 0.1.0 (published 2026-11-05; `manylinux_2_28_x86_64`)
resolves behind the `[yield]` extra at the pin, so `klt yield` runs from the
published release — the `klt yield --help` text that says otherwise is stale
(klayout-tools [#6951](https://github.com/2AMLogic/klayout-tools/issues/6951)).
CI is unchanged: `klt signoff` needs no native extension to re-grade a
committed report, and the workflow's `klt signoff` step re-derives
`block-manifest.signoff.json` from the pinned release without the extra.
`klt yield-threshold` (the probit threshold fit that closed
[#2976](https://github.com/2AMLogic/klayout-tools/issues/2976) via #3372) is
pure Python and also runs at the pin; on the committed 2026-11-15 campaign it
reproduces this study's own `analyze_sense_mismatch.py` sigmas to three
decimals (17.655 / 16.416 / 17.708 / 19.149 mV), so the local analyzer and the
tool agree bit-for-bit on the same draw.

### Campaigns (append-only, new dated records)

Both campaigns went to the **batch fleet** (`--backend batch
--wait-for-capacity 600`); nothing was looped locally. Same four restricted
corners as the study above, `n = 64` per corner (256 pooled samples per
measurement — `klt yield`'s zero-failure sample-size verdict needs >= 183),
seed **20261120384** recorded in both requests and echoed in both reports, 0
errored samples in both, fleet worker ngspice-47, model lib sha256 `48de7c67...133c84`
(same as every committed run here).

| Request | Netlist | Batch job | What it is |
|---|---|---|---|
| [`request_row2e.json`](request_row2e.json) | `sense_mismatch.spice` (the committed study deck, netlist sha256 `dc1a8251...` — byte-identical to the 2026-11-15 run) | `klt-sim-48774a3c2aa6` | nominal: 256 samples x 150 latch instances |
| [`request_row2e_control.json`](request_row2e_control.json) | `sense_mismatch_control.spice` (netlist sha256 `4056b298...`) | `klt-sim-fd84c9b4285e` | **negative control**: same deck with one seeded defect |

**The seeded defect** (declared in the control deck header and request): the
shared reference source and its `.ic` forced **+130 mV** — a deterministic
input-referred offset of 130 mV on every instance (about 6.4 sigma of the
worst corner), i.e. the defect class `klt yield`'s documentation itself uses
("a forced offset"). The control uses the **same seed and n** as the nominal
campaign (common random numbers), so the degradation is attributable to the
defect alone and re-running reproduces it exactly.

### How row 2e's limit is expressed to `klt yield`

The row bounds a **ratio of two measured quantities**; `klt yield`'s limits
apply to per-draw sample values. Both sides of the ratio are pinned to
committed evidence, each by the tool that measures it:

* **Separation (2a)**: `S = 0.3289 V`, the worst case over the restricted-range
  2a evidence ([`sim/loaded-column/results/summary_20261114T091445Z.json`](../loaded-column/results/summary_20261114T091445Z.json),
  fs/27 C aged to the refresh bound; the -40 C groups in that summary are
  outside the PROPOSED restricted range this study is scoped to and are not
  candidates). Worst-case half-separation at a centered reference: `S/2 =
  164.5 mV`.
* **Offset sigma**: `klt yield-threshold --threshold 0` on the nominal
  campaign ([`build_yield_records.py`](build_yield_records.py) re-formats the
  report's `dend` values 1:1 into the records document; it invents no numbers):

| Corner | mu (mV) | sigma (mV) [95 % CI] | S / sigma | S / sigma_CI_upper |
|---|---:|---|---:|---:|
| tt_mm/27 C | +0.66 | 18.44 [17.62, 19.31] | 17.8 | 17.0 |
| fs_mm/27 C | +0.23 | 16.34 [15.59, 17.13] | 20.1 | 19.2 |
| ss_mm/125 C | +0.45 | 17.22 [16.45, 18.04] | 19.1 | 18.2 |
| sf_mm/125 C | +0.26 | 20.19 [19.31, 21.11] | 16.3 | 15.6 |

With the 6-sigma multiplier taken unchanged from the PROPOSED record, the row
holds at every corner by a wide margin (>= 15.6 even against each sigma CI
upper bound). This is evidence against the proposed limit, **not** a
ratification of it.

* **The `klt yield` report itself** (the item-6 citation) grades the per-draw
  **decision measurements at the margin differential**: `dend_sp150_<r>`
  (the six replicas at d = +150 mV, the largest swept differential at or below
  the worst-case half-separation 164.5 mV — grading at 150 mV is therefore
  conservative), one-sided limit `min 0.9 V` ("decided '0'", the study's
  RESOLVE_V), `spec_row: "2e"`, **no `target_yield` declared** — none exists
  (row 2e is unratified and spec Q2 has no ratified yield/error-rate target;
  a citation with no `target_yield` counts as uncovered today,
  klayout-tools [#5490](https://github.com/2AMLogic/klayout-tools/issues/5490),
  which is why `spec_rows` carries `ratified: false` rather than an invented
  target). Derived by `klt yield-samples` from the two reports above (the
  control attaches to exactly these six measurements), graded by `klt yield`
  with [`yield_limits_row2e.json`](yield_limits_row2e.json):

  all six measurements: `n = 256` pooled over the four corners (64 draws per
  corner), empirical yield 1.000 with exact CI `[0.9857, 1.0]` ("at least
  98.57 % at 95 % confidence" -- a **pooled** bound that uses all 256
  observations; a single corner's 64/64 supports only the two-sided
  95 % lower endpoint `0.025**(1/64)` = 94.40 %, so the per-corner picture
  stays with the per-corner `yield-threshold` sigmas above, not with this
  pooled figure), `sample_size.verdict`
  **sufficient** (required >= 183, observed half-width 0.0072 <= 0.01),
  negative control **detected** on every measurement (control yield
  0.80-0.85 vs nominal 1.0, non-overlapping exact CIs). The tool's own
  warnings travel with the report: the draw is pooled over the four corner
  populations (it is not a worst-case envelope over them), and the bimodal
  rail values make the normal fit indicative only (the empirical estimate is
  the quoted one).

* **Why one polarity**: a forced offset can only *improve* the decisions on
  the other side of zero, so a control graded there reads `not_detected` —
  which fails a whole citation — and the raw-report path cannot declare the
  `not_applicable` control form. The graded set is therefore the six
  positive-polarity replicas; the negative polarity carries the same margin
  because the fitted mu is +0.2 to +0.7 mV, well inside its CI at every
  corner (the offset distribution is centered; the probit fit uses both
  polarities).

* **The gap (no local calculator was written)**: no per-sample form of the
  ratio exists in the pinned tool — `klt yield` cannot bound a
  campaign-fitted statistic (sigma from a threshold fit) or a ratio of two
  quantities, and `klt yield-threshold` reports sigma with its CI but takes no
  limits. The citation therefore demonstrates campaign discipline at the
  margin differential; the ratio evaluation is the `yield-threshold` sigmas
  above against the committed 2a separation. Filed generically as
  klayout-tools [#6950](https://github.com/2AMLogic/klayout-tools/issues/6950).

### Manifest and grade

`block-manifest.json` now declares `spec_rows."6.analog"` with row `2e`
`ratified: false` and cites the yield report against it. The regenerated
`block-manifest.signoff.json` (pinned klt, no CI change) grades `6.analog`
`unmet / partial_coverage` with `detail.unratified_rows: ["2e"]` (and
`uncovered_rows: ["2e"]` — the open #5490 no-`target_yield` behavior, linked
here rather than papered over). Ratifying 2e is **not sufficient** to turn
the item `met`: with only `ratified` flipped to `true` (checked against a
scratch manifest at klt 0.9.1) item 6 stays `unmet / partial_coverage` with
`unratified_rows: []` and `uncovered_rows: ["2e"]`, because the pinned tool
counts a citation with no `target_yield` as uncovered
(klayout-tools #5490). The row closes only when ratification is combined
with a pinned klt that covers a `target_yield`-less (or fitted-statistic)
citation, so the proposed target in #384 stays open. `t1_met_count` is
unchanged (9): the citation itself graded `met` (sufficient sample size,
detected control), but the item stays unmet.

### Open questions for the pass-conditions record (not spec changes)

No rows were added to `spec/`. Questions the analog spec should answer, in
descending order of consequence:

* **Retention-time spread** (row 1b/3a territory): retention is a
  statistical quantity (leakage + storage-node capacitance vary per instance);
  should the retention budget carry a per-cell sigma or a worst-case-only
  bound, and at what confidence?
* **Read-separation spread** (row 2a/2c): 2a is stated per-case worst-case;
  should the *distribution* of read separation (this study's cell-side `din`
  spread at fs/27 C) carry its own statistical row, or is the 2a minimum
  sufficient?
* **Reference-generator offset**: this campaign's negative control treats the
  shared reference level as design-side (a real offset there shifts every
  decision); the reference generator does not exist yet as a committed
  circuit — its offset budget belongs in the spec when it does.

### klayout-tools friction filed by this round

* [#6950](https://github.com/2AMLogic/klayout-tools/issues/6950): no way to
  grade a spec row whose limit is on a campaign-fitted statistic or a ratio.
* [#6951](https://github.com/2AMLogic/klayout-tools/issues/6951): stale
  `klt yield --help` text about the native wheel's PyPI availability.
* (standing) [#2975](https://github.com/2AMLogic/klayout-tools/issues/2975):
  Monte Carlo reports grow to tens of MB; both new reports are ~47 MB JSON
  because `klt yield-samples` reads no `.gz` form.

Reproduce: `python3 -I sim/sense-mismatch/gen_sense_mismatch.py`, then

```
uvx --from klayout-tools==0.9.1 klt sim sim/sense-mismatch/request_row2e.json \
  --backend batch --wait-for-capacity 600 --format json \
  > sim/sense-mismatch/results/klt_report_row2e_<NEW_RUN_ID>.json      # ditto _control
python3 -I sim/sense-mismatch/build_yield_records.py                   # nominal run only -> yield_records_row2e_<RUN>.json
uvx --from "klayout-tools[yield]==0.9.1" klt yield-threshold \
  sim/sense-mismatch/results/yield_records_row2e_<RUN>.json --threshold 0 --format json
uvx --from "klayout-tools[yield]==0.9.1" klt yield-samples \
  sim/sense-mismatch/results/klt_report_row2e_<RUN>.json \
  --negative-control sim/sense-mismatch/results/klt_report_row2e_control_<RUN>.json \
  --measurement dend_sp150_0,dend_sp150_1,dend_sp150_2,dend_sp150_3,dend_sp150_4,dend_sp150_5 \
  --description "reference forced +130 mV (input-referred offset ~6.4x worst-corner sigma), same seed and n (common random numbers)" \
  --format json > /tmp/yield_samples_raw.json
# klt emits only seed + draws_per_population in `provenance`; add the committed campaign metadata, 1-space indent:
python3 -I -c 'import json,sys; d=json.load(open("/tmp/yield_samples_raw.json")); d["provenance"].update(rng="ngspice (per-instance AGAUSS Vth mismatch, per-sample seeds derived by klt)", corner_matrix=["tt_mm/27C","fs_mm/27C","ss_mm/125C","sf_mm/125C"], common_random_numbers=True); sys.stdout.write(json.dumps(d, indent=1)+"\n")' \
  > sim/sense-mismatch/results/yield_samples_row2e_<RUN>.json
uvx --from "klayout-tools[yield]==0.9.1" klt yield \
  sim/sense-mismatch/results/yield_samples_row2e_<RUN>.json \
  --limits sim/sense-mismatch/yield_limits_row2e.json --format json \
  > sim/sense-mismatch/results/klt_yield_report_row2e_<RUN>.json       # rerun both fleets' seeds first
```

## Centred-reference deck and Q6 15-corner campaign (issue #484, 2026-12-02)

Operator ruling r23-gcedram466 (issue #466, option `b`) moves row 2e to the
per-decision form, graded at a **committed centred reference**. This section
records the deck that implements that reference and its Monte Carlo campaign
over the Q6 15-point grid
([`spec/macro-pass-conditions-q6-fallback-decision.md`](../../spec/macro-pass-conditions-q6-fallback-decision.md):
5 corners x -40/27/125 C), the grid items 2 and 6 are graded on when the
restricted range is not ratified. **It grades nothing**: the re-grade of row 2e
is issue #485, no `spec/` file is touched, `offset_yield_validated` stays
**false**, and the summary's `claims` carry `row_2e_graded: false` and
`reference_validated: false`. Unlike every earlier section here, this campaign
includes the five -40 C corners.

### The committed reference (ASSUMPTION, one level, NOT VALIDATED)

`VREF_C` = **0.825097 V**. `gen_sense_mismatch.py` (`centred_reference()`)
recomputes it from the committed 2a evidence
([`sim/loaded-column/results/summary_20261114T091445Z.json`](../loaded-column/results/summary_20261114T091445Z.json),
scope `column_all_rows`: 15 corners x fresh/refresh-bound = 30 groups); nothing
is retyped, the deck header carries the value, the rule and the label, and
`test_sense_mismatch.py` pins the recomputation.

* Rule: midpoint of the common sense window `[max V(rbl|1), min V(rbl|0)]` at
  `t_sense` over the groups that pass row 2a (separation >= 0.1 V): 28 groups.
* Window `[0.7514844, 0.8987087] V` (lower edge ss/-40 C refresh-bound, upper
  edge ff/-40 C refresh-bound); midpoint 0.82509655 V, committed rounded to
  0.825097 V; half-window 73.61215 mV (73.6121 mV as quoted in #484).
* Excluded: the two 2a-failing groups (fs/-40 C fresh, separation 0.0267021 V;
  refresh-bound, 0.0244799 V). Their stored-'1' sense level
  (0.8722151 .. 0.8744372 V) lies ABOVE the reference, so at fs/-40 C the
  reference sits outside the per-corner window. The analysis reports that
  (`window_2a_at_reference` and `worst_case.corners_with_reference_outside_2a_window`);
  it does not hide it. Over all 30 groups the window would be
  `[0.8744372, 0.8987087] V`, midpoint 0.886573 V, half-window 12.13575 mV
  (12.1358 mV as quoted in #484; context only, not used).
* The 0.734503 V `candidate_reference_v_UNVALIDATED` of the restricted-set
  worst group (fs/27 C refresh-bound) is not used: it sits below the ss/-40 C
  stored-'1' level and fails on the Q6 grid.

### Topology: end-to-end, and why

[`sense_mismatch_centred_ref.spice`](sense_mismatch_centred_ref.spice) follows
`sense_mismatch_cell.spice`: every instance is a 4-row column (design cards via
`parse_cards`) driving a real rbl, with the `design/sense_latch.spice` latch
deciding it against the reference. The stage-only `sense_mismatch.spice`
precharges rbl to reference + d from an ideal source and has no cells, so it
cannot place a reference against the column's sense levels, which the column
produces. 108 instances per sample, three kinds:

| Kind | Stored state | Reference | Replicas | Role |
|---|---|---|---|---|
| `c0_z000_<r>` | '0' (all rows SN = 0 V) | `VREF_C` | 12 | the committed-reference stored-'0' decision |
| `c0_p<mV>_<r>` | '0' | `VREF_C` + 20, 40, 55, 65, 70, 75, 80, 85, 90, 100, 115, 135 mV | 6 each | **probe offsets, not committed levels**: they carry the stored-'0' differential (about +74 mV at the committed reference) through the decision transition, so the latch input-referred offset sigma is fitted per corner (probit, as the stage study) |
| `c1_z000_<sn>_<r>` | '1' (all rows) | `VREF_C` | 12 each | the committed-reference stored-'1' decision at two pre-read levels of the 2a summary: `0899` = 0.8989448 V (the window-edge group, ss/-40 C refresh-bound) and `0867` = 0.8665059 V (the 2a-failing fs/-40 C refresh-bound group) |

The sigma comes from the stored-'0' sweep only. With a stored '0' the read
device is off, the delivered differential is the reference position plus the
latch's own offset (replica spread about 0.2 mV in the local probe), and the
input is static after enable. The stored-'1' side carries the read-device
mismatch and the droop that continues after enable, so it is reported as
end-to-end evidence and is **not** folded into the latch sigma, as everywhere
in this study.

### Start-up: the operating point, not `uic` (a finding about the other decks)

This is the one deck here whose transient does **not** use `uic`. With `uic`
the start-up of the read-wordline source kicks every floating storage node up
by the gate coupling (0.12 .. 0.21 V, measured) that the select edge then
knocks it down by, so the read sees the labelled level instead of the disturbed
one. Measured on a latch-free 4-row column at ss/-40 C with SN 0.8989448 V
(local single `ngspice -b` runs; debug probes, not recorded as evidence):

| start | V(sn) before the select edge | V(sn) during the read | V(rbl) at `t_sense` |
|---|---:|---:|---:|
| `uic` | 1.065 V | 0.899 V | 0.217 V |
| operating point | 0.899 V | 0.754 V | **0.7515 V**, the committed 2a value |

The operating-point start reproduces the committed 2a sense level; `uic`
overstates the read 3.5x at this corner. The committed
`sense_mismatch_cell.spice` and the `sense-stage` end-to-end decks use `uic`
(checked on the committed cell deck: its "0.60 V" node sits at 0.741 V before
the select edge and 0.600 V during the read), so their stored-'1' axis is the
level **during the read**, about 0.14 V above the pre-read level a written
cell has. Their results stand on that footing and are untouched here
(append-only); the footing is filed as #501. The request also records
`vsn_<c1 instance>`, the
selected row's storage node at the enable instant, so the level actually read
is in every report.

### Campaign (append-only, new dated record)

[`request_row2e_centred.json`](request_row2e_centred.json): all 15 Q6 points
(`tt_mm`/`ss_mm`/`ff_mm`/`sf_mm`/`fs_mm` x -40/27/125 C, no `exclude`),
`monte_carlo` n = **128** per corner (1920 transient runs), seed
**20261202484**, `vary: mismatch`, `backend: batch`. n = 128 doubles the
per-corner sample count of the row-2e campaign of #384 (n = 64), which #484
called insufficient for a per-corner sigma interval: each corner's fit uses
128 x 84 = 10 752 stored-'0' decisions, and each stored state has 128 x 12 =
1536 decisions at the committed reference. klt derives every sample's seed
from the base seed (SHA-256 over the corner scope and the sample index); the
report carries 1920 distinct seeds. The request splits the 1920 units into 12
fleet jobs of 160 (`batch.max_units_per_job`, at most 12 in flight,
`capacity_wait_s` 600): the first attempt, four jobs of 480, ran 23-28 min per
job, had two shards reclaimed by Spot, and the fleet's reconcile had not
relaunched them when the client's 30 min interrupted grace ran out, so its
partial report (960 `batch_job_interrupted` units) was discarded, not
committed, and the request re-sharded. The committed run:

* Tool: `uvx --from klayout-tools==0.9.2 klt sim` (pinned client, runner
  klt 0.9.0 on the fleet, `runner_compatibility: match`), fleet worker
  ngspice-47, worker PDK stamp `open_pdks f6eeac7...`,
  `pdk_stamp_comparison: match` on every shard (the first run here that is
  comparable), model lib sha256 `48de7c67...133c84` (as every committed run).
* Batch jobs, run `20261202T030351Z` (c7i.4xlarge spot, one m7i.4xlarge),
  445-645 s each, 17.6-33.6 s per unit: `klt-sim-6c7dfbb42bce`,
  `klt-sim-378139ad259f`, `klt-sim-76e3f1dadbae`, `klt-sim-0fe4fffd76bf`,
  `klt-sim-c280cac80730`, `klt-sim-b4f0b345b9a3`, `klt-sim-0c8820deebf6`,
  `klt-sim-ec9c2c026397`, `klt-sim-bbafe08a42fa`, `klt-sim-d656e3e18f89`,
  `klt-sim-ce073fbfa9ae`, `klt-sim-8caa68eb31d4` (the last two were launched
  by `--resume` after the submit client's own time cap; all twelve were
  collected into the one report).
* 1920/1920 samples pass, 0 errored, no corner diagnostics; netlist sha256
  `74d58fa7...150cdc`, the hash `attest/item9.envelope.json` records for the
  committed deck.

| File | Content |
|---|---|
| `results/klt_report_centred_20261202T030351Z.json.gz` | raw klt report (klt's deterministic gzip), `environment.remote.fleet[]` with all twelve shards |
| `results/centred_points_20261202T030351Z.csv` | 207 360 rows: 15 corners x 128 samples x 108 instances |
| `results/centred_summary_20261202T030351Z.json` | per corner: sample counts, the reference against the 2a window (fresh and refresh-bound), the two probit fits, the per-offset decisions, the decisions at the committed reference per stored state, the storage level actually read; `worst_case`; `claims` |

Local debug probes (not evidence): one `klt sim --backend local` run per
probed corner without `monte_carlo` (tt_mm/27, ss_mm/-40, fs_mm/-40 and the
plain ss/-40, fs/-40: 9-16 s each) and a handful of single `ngspice -b` runs
of a minimal four-row column for the start-up finding above.

### Results: latch input-referred offset per corner

Stored-'0' probe sweep, probit fit against the nominal differential (`VRBL - reference`, the primary fit; the `din` fit is in the summary).

| Corner | n (samples) | Decisions in the fit | sigma (mV) [95 % CI] | mu (mV) [95 % CI] | Pearson chi2 / dof | Replica disagreements |
|---|---:|---:|---|---|---:|---:|
| tt/-40 C | 128 | 10752 | **25.10** [24.16, 26.09] | -3.32 [-4.09, -2.55] | 11.522 / 11 | 997 |
| tt/27 C | 128 | 10752 | **22.98** [22.11, 23.89] | -1.25 [-1.97, -0.53] | 15.464 / 11 | 966 |
| tt/125 C | 128 | 10752 | **20.87** [20.07, 21.72] | +1.15 [+0.48, +1.83] | 9.6007 / 11 | 921 |
| ss/-40 C | 128 | 10752 | **24.70** [23.77, 25.68] | -3.35 [-4.11, -2.59] | 10.1993 / 11 | 977 |
| ss/27 C | 128 | 10752 | **22.95** [22.08, 23.88] | -2.55 [-3.27, -1.83] | 6.7661 / 11 | 958 |
| ss/125 C | 128 | 10752 | **20.05** [19.27, 20.87] | -0.20 [-0.85, +0.45] | 2.6337 / 11 | 892 |
| ff/-40 C | 128 | 10752 | **26.09** [25.12, 27.11] | -1.88 [-2.67, -1.09] | 16.1427 / 11 | 1012 |
| ff/27 C | 128 | 10752 | **23.79** [22.89, 24.73] | -1.38 [-2.11, -0.63] | 13.4178 / 11 | 977 |
| ff/125 C | 128 | 10752 | **19.25** [18.50, 20.05] | +1.21 [+0.57, +1.85] | 6.6872 / 11 | 872 |
| sf/-40 C | 128 | 10752 | **26.93** [25.93, 27.98] | -4.32 [-5.14, -3.51] | 10.7408 / 11 | 1029 |
| sf/27 C | 128 | 10752 | **25.14** [24.20, 26.13] | -3.71 [-4.48, -2.94] | 13.5637 / 11 | 991 |
| sf/125 C | 128 | 10752 | **21.45** [20.62, 22.32] | -1.71 [-2.40, -1.03] | 3.8372 / 11 | 927 |
| fs/-40 C | 128 | 10752 | **21.35** [20.53, 22.21] | -0.52 [-1.20, +0.17] | 29.2857 / 11 | 913 |
| fs/27 C | 128 | 10752 | **20.27** [19.48, 21.10] | +2.06 [+1.40, +2.73] | 6.5308 / 11 | 887 |
| fs/125 C | 128 | 10752 | **17.51** [16.82, 18.25] | +4.15 [+3.54, +4.76] | 5.3049 / 11 | 819 |

Worst case on sigma: **sf/-40 C**, sigma 26.93 mV [25.93, 27.98] (10752 decisions, 128 samples). By the CI upper bound the same corner is worst (sf/-40 C, 27.98 mV).

| Temperature | sigma range over the five corners (mV) |
|---|---|
| -40 C | 21.35 .. 26.93 |
| 27 C | 20.27 .. 25.14 |
| 125 C | 17.51 .. 21.45 |

### Results: the committed reference against each corner's 2a window, and end to end

2a columns are the committed latch-free evidence at `VREF_C` (negative = the reference lies outside the window). End-to-end columns are this campaign at the committed reference: mean `din` at the enable instant (mV; `V(rbl|1)` above the reference is positive, i.e. wrong sign for a stored '1'), `P(correct)` with trials, and the fraction of stored-'1' trials with `din` > 0.

| Corner | 2a window fresh / refresh-bound (V) | stored-'1' margin fresh / rb (mV) | stored-'0' margin fresh / rb (mV) | ref. inside (fresh / rb) | stored '0': din mean, correct / trials | stored '1' @ 0.8989 V: din mean [min, max], correct / trials, wrong sign | stored '1' @ 0.8665 V: din mean [min, max], correct / trials, wrong sign |
|---|---|---:|---:|---|---|---|---|
| tt/-40 C | [0.2179, 0.8988] / [0.2197, 0.8988] | +607.2 / +605.4 | +73.7 / +73.7 | yes / yes | +74.3, 1534 / 1536 | -289.3 [-785, +70], 1455 / 1536, 0.056 | -174.3 [-795, +73], 1255 / 1536, 0.191 |
| tt/27 C | [0.2459, 0.8989] / [0.2450, 0.8989] | +579.2 / +580.1 | +73.8 / +73.8 | yes / yes | +78.4, 1536 / 1536 | -486.2 [-766, +46], 1529 / 1536, 0.006 | -386.6 [-788, +55], 1495 / 1536, 0.025 |
| tt/125 C | [0.2965, 0.8990] / [0.2799, 0.8989] | +528.6 / +545.2 | +73.9 / +73.8 | yes / yes | +85.8, 1536 / 1536 | -570.8 [-704, -39], 1536 / 1536, 0.000 | -534.0 [-713, -11], 1535 / 1536, 0.000 |
| ss/-40 C | [0.7425, 0.8990] / [0.7515, 0.8990] | +82.6 / +73.6 | +73.9 / +73.9 | yes / yes | +74.2, 1536 / 1536 | -75.6 [-743, +74], 1017 / 1536, 0.354 | -15.6 [-680, +74], 688 / 1536, 0.579 |
| ss/27 C | [0.2333, 0.8990] / [0.2432, 0.8990] | +591.8 / +581.9 | +73.9 / +73.9 | yes / yes | +76.6, 1536 / 1536 | -265.0 [-817, +70], 1439 / 1536, 0.071 | -154.6 [-814, +75], 1263 / 1536, 0.184 |
| ss/125 C | [0.2504, 0.8990] / [0.2429, 0.8990] | +574.7 / +582.2 | +73.9 / +73.9 | yes / yes | +83.8, 1536 / 1536 | -491.5 [-735, +49], 1532 / 1536, 0.002 | -391.4 [-738, +48], 1525 / 1536, 0.009 |
| ff/-40 C | [0.2512, 0.8987] / [0.2501, 0.8987] | +573.9 / +575.0 | +73.6 / +73.6 | yes / yes | +74.8, 1535 / 1536 | -483.9 [-781, +70], 1528 / 1536, 0.004 | -367.4 [-758, +68], 1487 / 1536, 0.032 |
| ff/27 C | [0.2937, 0.8987] / [0.2919, 0.8987] | +531.4 / +533.2 | +73.6 / +73.6 | yes / yes | +80.2, 1536 / 1536 | -577.3 [-722, -16], 1536 / 1536, 0.000 | -534.3 [-749, +26], 1533 / 1536, 0.003 |
| ff/125 C | [0.3596, 0.8990] / [0.2980, 0.8987] | +465.5 / +527.0 | +73.9 / +73.6 | yes / yes | +93.5, 1536 / 1536 | -584.2 [-709, -209], 1536 / 1536, 0.000 | -581.1 [-718, -225], 1536 / 1536, 0.000 |
| sf/-40 C | [0.2681, 0.8988] / [0.2668, 0.8988] | +557.0 / +558.3 | +73.7 / +73.7 | yes / yes | +74.2, 1534 / 1536 | -556.4 [-731, -25], 1536 / 1536, 0.000 | -509.7 [-749, +33], 1530 / 1536, 0.003 |
| sf/27 C | [0.3159, 0.8988] / [0.3134, 0.8988] | +509.2 / +511.7 | +73.7 / +73.7 | yes / yes | +77.6, 1536 / 1536 | -617.2 [-751, -94], 1536 / 1536, 0.000 | -607.4 [-768, -31], 1536 / 1536, 0.000 |
| sf/125 C | [0.3850, 0.8991] / [0.2852, 0.8988] | +440.1 / +539.9 | +74.0 / +73.7 | yes / yes | +85.8, 1536 / 1536 | -586.4 [-696, -348], 1536 / 1536, 0.000 | -593.6 [-712, -360], 1536 / 1536, 0.000 |
| fs/-40 C | [0.8722, 0.8989] / [0.8744, 0.8989] | -47.1 / -49.3 | +73.8 / +73.8 | **no** / **no** | +75.0, 1536 / 1536 | -3.8 [-676, +75], 592 / 1536, 0.641 | +38.0 [-587, +75], 253 / 1536, 0.855 |
| fs/27 C | [0.5558, 0.8989] / [0.5701, 0.8989] | +269.3 / +255.0 | +73.8 / +73.8 | yes / yes | +79.3, 1536 / 1536 | -120.1 [-760, +78], 1161 / 1536, 0.271 | -49.5 [-714, +78], 894 / 1536, 0.455 |
| fs/125 C | [0.2413, 0.8990] / [0.2363, 0.8989] | +583.8 / +588.8 | +73.9 / +73.8 | yes / yes | +87.7, 1536 / 1536 | -345.9 [-730, +59], 1508 / 1536, 0.018 | -246.9 [-729, +74], 1457 / 1536, 0.062 |

* Among the 28 points inside the 2a window, the smallest signed margin is **+73.6117 mV** for stored '0' at ff/-40 C, refresh-bound.
* Across all 30 points, the smallest signed margin is **-49.3402 mV** for stored '1' at fs/-40 C, refresh-bound. Only fs/-40 C is outside the window, with a negative stored-'1' margin at both ages (-47.1181 mV fresh).
* Least negative end-to-end stored-'1' differential: fs/-40 C at SN 0.8665059 V, din mean +38.0 mV, P(correct) 0.1647, wrong sign 0.855.

Stored-'0' level at the enable instant with the latch attached: 0.8993 .. 0.9186 V over the grid (2a latch-free: 0.8987087 .. 0.8991315 V).
Stored '1' at SN 0.8989448 V, mean V(rbl) at the enable instant (latch attached) vs the 2a latch-free level of that corner's own aged cell: ss/-40 C 0.7495 V; ss/27 C 0.5601 V; fs/-40 C 0.8213 V; fs/27 C 0.7050 V.
Storage node actually read (selected row, enable instant; pre-read 0.8989448 V): tt/-40 C 0.7149 V; tt/125 C 0.6808 V; ss/-40 C 0.7431 V; ss/125 C 0.7033 V; ff/-40 C 0.6894 V; ff/125 C 0.6664 V; sf/-40 C 0.6779 V; sf/125 C 0.6596 V; fs/-40 C 0.7489 V; fs/125 C 0.7134 V.
Stored-'0' errors at the committed reference (of 1536): tt/-40 C 2, ff/-40 C 1, sf/-40 C 2.
Pearson chi2/dof: fs/-40 29.2857/11 exceed 2.
sigma nominal-fit vs din-fit (mV): tt/-40 25.10/25.11; tt/27 22.98/23.30; tt/125 20.87/20.83; ss/-40 24.70/24.71; ss/27 22.95/23.17; ss/125 20.05/20.13; ff/-40 26.09/26.10; ff/27 23.79/24.07; ff/125 19.25/20.27; sf/-40 26.93/26.77; sf/27 25.14/24.40; sf/125 21.45/21.35; fs/-40 21.35/21.43; fs/27 20.27/21.05; fs/125 17.51/18.27

### What the campaign shows (findings; no grade)

1. **Latch offset sigma grows toward cold and is larger than the stage-only
   study measured.** Over the grid it runs 17.51 mV (fs/125 C) to 26.93 mV
   (sf/-40 C, the worst case by point estimate and by CI upper bound,
   27.98 mV). Every interval is about +/- 4 % wide and the normal model fits
   (Pearson chi-square per dof 0.24-1.47) except a mild lack of fit at fs/-40 C
   (29.3 on 11 dof). The systematic offset mu is -4.3 .. +4.1 mV, with
   intervals that exclude zero at 13 of 15 corners (not ss/125 C, not
   fs/-40 C). At the four corners the
   stage-only row-2e campaign of #384 also covers, this deck's sigma is
   2-4 mV larger:

   | Corner | stage-only, #384 (`uic`, common mode 0.80 V, no cells) | this deck (operating point, common mode 0.87-0.93 V, column attached) |
   |---|---|---|
   | tt/27 C | 18.44 [17.62, 19.31] | 22.98 [22.11, 23.89] |
   | fs/27 C | 16.34 [15.59, 17.13] | 20.27 [19.48, 21.10] |
   | ss/125 C | 17.22 [16.45, 18.04] | 20.05 [19.27, 20.87] |
   | sf/125 C | 20.19 [19.31, 21.11] | 21.45 [20.62, 22.32] |

   Three things differ at once (start-up, common mode, column loading) and
   this campaign does not separate them. The nominal-differential and `din`
   fits agree within ~1 mV at every corner, so the stored-'0' input is static
   and the larger sigma is the latch's at these conditions, not column noise.

2. **The committed reference is inside the 2a window at 14 of 15 corners
   at both ages (28 of 30 corner-age points).** Only fs/-40 C lies outside. There the stored-'1' sense level (0.8722151 V
   fresh, 0.8744372 V refresh-bound) lies 47.1 and 49.3 mV ABOVE the
   reference. In the fs/-40 C end-to-end trials at the two pre-read levels,
   the stored-'1' differential has the wrong sign in 64 % and 86 % of trials,
   respectively. The mean differentials are -3.8 and +38.0 mV, and the
   latch decides correctly in 592 and 253 of 1536 trials. The 2a
   failure recorded for fs/-40 C (#395) is therefore also a wrong-sign sense
   decision at the committed reference, not only a separation figure.

3. **The latch's loading roughly halves the stored-'1' margin at the window
   edge.** At ss/-40 C a column with the window-edge pre-read level
   (0.8989448 V) that reads V(rbl) = 0.7515 V latch-free reads 0.789 V without
   mismatch once the latch is attached (local probe; the latch's input
   capacitance comes on top of the 10 fF `C_RBL` ASSUMPTION): a margin of
   36 mV instead of 74 mV. With mismatch the mean level is 0.7495 V, but the
   spread dominates (next item).

4. **Read-device mismatch, not latch offset, limits the stored-'1' decision
   at the cold weak-read corners.** With the storage node pre-read at
   0.8989448 V and the reference committed, the stored-'1' decision is
   correct in 1508-1536 of 1536 at 125 C, in 1439-1536 at 27 C except fs/27 C
   (1161), and at -40 C in 1455-1536 at tt/ff/sf but only **1017/1536 at
   ss/-40 C**, the window edge (mean differential -75.6 mV,
   range -743 .. +74 mV, wrong sign in 35 %), and 592/1536 at fs/-40 C. At
   the fs/-40 C pre-read level (0.8665059 V) ss/-40 C falls to 688/1536. The
   per-instance Vth sigma of the minimum-size read device is about 55 mV by
   the model formula, against a read that the 2a evidence already shows to be
   marginal at these corners (separation 0.15-0.16 V and 6.3 ns latency
   against a 10 ns sense instant at ss/-40 C), so the sense level that 2a
   states as one number is a wide distribution once mismatch is on. This is
   the open question the row-2e campaign already raised (read-separation
   spread, rows 2a/2c); it is reported, not resolved.

5. **The stored-'0' decision at the committed reference is robust within
   this sample.** Mean differential +74.2 .. +93.5 mV (the latch's pre-enable
   charge injection raises the stored-'0' level from the latch-free 0.899 V
   to as much as 0.9186 V at 125 C); correct in 1534-1536 of 1536 at every
   corner. The five errors are all at -40 C (tt 2, ff 1, sf 2), where +74 mV
   is 2.7-3.0 sigma of the fitted offset. At each of the 12 corners with
   zero errors in 1536 trials, the exact one-sided 95 % upper bound is
   0.195 %. The three corners with observed errors have wider upper bounds
   in their two-sided Wilson intervals.

6. **The storage level actually read is not the pre-read level.** The select
   edge disturbs the selected row's storage node down by 0.15-0.24 V before
   the enable instant (mean 0.6596 .. 0.7489 V over the grid from
   0.8989448 V pre-read; 0.7431 V at ss/-40 C); the 2a evidence records the same
   disturbance (-0.149 V). The two fixed stored-'1' levels are therefore
   sensitivity points at the 13 corners that are neither ss/-40 C nor
   fs/-40 C: at fs/27 C, for instance, the cell's own aged level is 0.9347 V,
   not 0.8989 V, and its 2a window is [0.5558, 0.8989] V.

### Limitations (what this campaign does not establish)

* **No grade.** Whether row 2e's per-decision form holds is #485's call:
  nothing here compares a margin with a multiple of sigma, and no threshold
  was touched.
* One latch, first-pass sizes. `C_RBL` 10 fF and the ideal precharge,
  drivers and matched dummy load are ASSUMPTIONS inherited from the cell
  deck; no extracted bitline; no supply axis. The reference is an ideal
  source, so the reference generator's own offset is not in these numbers.
* The sigma is fitted along the reference-offset line: the latch's common
  mode at the decision transition (about 0.90 V) is some 35 mV above the
  committed-reference stored-'0' common mode (0.8625 V). The
  committed-reference instances measure the decision at that common mode
  directly (1536 trials per state), but they give no sigma there.
* 128 samples per corner: the Gaussian model is tested only down to the
  error rates the trials resolve (about 0.2 % per state at the committed
  reference); every smaller rate is extrapolation of the fitted model.
* The sigma is 2-4 mV above the stage-only study at the shared corners; the
  cause (start-up, common mode, loading) is not isolated here.
* Fleet operations: 480-unit jobs were reclaimed by Spot twice and the
  fleet's reconcile had not relaunched them within the client's 30 min
  interrupted grace; 160-unit jobs were not reclaimed.

Reproduce: `python3 -I sim/sense-mismatch/gen_sense_mismatch.py`, then

```
RUN=<NEW_RUN_ID>
uvx --from klayout-tools==0.9.2 klt sim sim/sense-mismatch/request_row2e_centred.json \
  --backend batch --wait-for-capacity 600 --format json \
  --report-out sim/sense-mismatch/results/klt_report_centred_${RUN}.json.gz > /dev/null
python3 -I sim/sense-mismatch/analyze_sense_mismatch.py \
  sim/sense-mismatch/results/klt_report_centred_${RUN}.json.gz
```

For a run that outlives one client, `--submit-only -o <dir>` prints the
shard map; `--attach <dir>/batch-shards.json` (or `--resume` with the same
`-o`, which also launches shards the client never submitted) collects the
shards into one report.

## Row 2e re-grade at the committed reference on the Q6 15-point grid (issue #485, 2026-12-02)

**Row 2e fails its per-decision form at every one of the 30 grid points**,
on the point estimate and on both 95 % sigma bounds. This section is that
grade. It is pure reduction of two committed JSON files (#484's centred
summary and the 2a summary): **no simulation was run**, no pre-existing file
under `results/` was touched, the criterion is the operator-directed
per-decision form of
[`spec/row-2e-per-decision-threshold-decision-PROPOSED.md`](../../spec/row-2e-per-decision-threshold-decision-PROPOSED.md)
(issue #466, ruling `r23-gcedram466`, **PROPOSED, not ratified**), and this
grade is provisional until both keys sign. The threshold was not lowered, the
grid was not narrowed and no `STATUS` line changed; `offset_yield_validated`
stays **false**.

### The rule, and the quantity that is graded

For grid point `i` (process x temperature x age) with the row 2a quantities
`s1` = max V(rbl|1) and `s0` = min V(rbl|0) at `t_sense`, separation
`S = s0 - s1`, and the ONE committed reference `V_REF` = 0.825097 V (ASSUMPTION,
#484, not validated):

* **Per-group half-window**: `S / 2 >= 6 sigma`, equivalently
  `S >= 12 sigma`. This is the margin a reference at *that point's own*
  midpoint would leave each stored state. It is the ruling's wording and an
  **upper bound** on the next quantity.
* **Per-decision margin (graded)**: `m = min(s0 - V_REF, V_REF - s1) >= 6 sigma`
  with the **largest** stored-'0' probe-sweep latch offset sigma over all 15 corners (section 4
  of the #466 decision record). `m <= S / 2`, with
  equality only where `V_REF` is the point's midpoint. `m` is reported
  **negative** where the reference lies outside the window; it is never
  clamped.

Every point uses the same 6-sigma requirement. For the sensitivity check,
take the largest lower and largest upper endpoint of the individual fits'
95 % intervals separately. These are per-fit intervals. One failing point
fails the row. If a fit is unidentifiable, has an open interval, or has
failed samples, missing values or unresolved trials, the full-grid maximum
is unknown. Six times the largest usable sigma gives a lower bound on the
required margin at every point, including corners with an unusable fit.
Falling below this bound proves failure. Meeting it leaves the point
ungraded until all fits are usable. A wrong-sign margin fails even without a fitted bound.
The extrema of the measured margins and half-windows include all 30 points.

All 15 fits in this campaign are usable. At each of 128 seeds the deck
instantiates 12 stored-'0' latches at the reference and six separate latches
at each of 12 probe offsets. This gives 84 distinct latch instances per seed
and 10,752 instance/seed observations per corner. The profile interval assumes
independent per-instance mismatch draws. At sf/-40 C, the stored-'0' count
falls from 1,534/1,536 at the fixed reference to 439/768 at +75 mV and
361/768 at +80 mV. With the bitline precharged to 0.9 V, those probes bracket
the decision transition near 0.90 V input common mode. The signed margins use
the fixed 0.825097 V reference, where the nominal stored-'0' common mode is
0.8625 V and the trials measure decision probability. [Centred deck](sense_mismatch_centred_ref.spice)

### Result: FAIL, 0 of 30 points

The **worst-corner probe-sweep sigma is 26.928 mV at sf/-40 C**, giving a 161.568 mV
requirement for both states at every point. The same corner sets the endpoint
checks, 155.5968 and 167.8578 mV. All 30 points fail on each basis. Using each
corner's local sigma also gives 0/30. Even the smallest fitted sigma,
17.5125 mV, requires 105.075 mV per state. The largest measured margin is
74.0345 mV. The table shows each local fit and both margins.

| Corner | Samples | Local sigma (mV) [95 % CI] | Margin fresh / refresh-bound (mV) | Margin / 161.568 mV fresh / refresh-bound | S >= 323.136 mV fresh / refresh-bound |
|---|---:|---|---|---|---|
| tt/-40 C | 128 | 25.10 [24.16, 26.09] | +73.7465 / +73.7464 | 0.4564 / 0.4564 | pass / pass |
| tt/27 C | 128 | 22.98 [22.11, 23.89] | +73.7619 / +73.7613 | 0.4565 / 0.4565 | pass / pass |
| tt/125 C | 128 | 20.87 [20.07, 21.72] | +73.9122 / +73.7595 | 0.4575 / 0.4565 | pass / pass |
| ss/-40 C | 128 | 24.70 [23.77, 25.68] | +73.8644 / +73.6126 | 0.4572 / 0.4556 | **fail** / **fail** |
| ss/27 C | 128 | 22.95 [22.08, 23.88] | +73.8751 / +73.8749 | 0.4572 / 0.4572 | pass / pass |
| ss/125 C | 128 | 20.05 [19.27, 20.87] | +73.9470 / +73.8551 | 0.4577 / 0.4571 | pass / pass |
| ff/-40 C | 128 | 26.09 [25.12, 27.11] | +73.6119 / +73.6117 | 0.4556 / 0.4556 | pass / pass |
| ff/27 C | 128 | 23.79 [22.89, 24.73] | +73.6427 / +73.6380 | 0.4558 / 0.4558 | pass / pass |
| ff/125 C | 128 | 19.25 [18.50, 20.05] | +73.9055 / +73.6492 | 0.4574 / 0.4558 | pass / pass |
| sf/-40 C | 128 | 26.93 [25.93, 27.98] | +73.6612 / +73.6610 | 0.4559 / 0.4559 | pass / pass |
| sf/27 C | 128 | 25.14 [24.20, 26.13] | +73.7097 / +73.6960 | 0.4562 / 0.4561 | pass / pass |
| sf/125 C | 128 | 21.45 [20.62, 22.32] | +74.0345 / +73.7194 | 0.4582 / 0.4563 | pass / pass |
| fs/-40 C | 128 | 21.35 [20.53, 22.21] | -47.1181 / -49.3402 | -0.2916 / -0.3054 | **fail** / **fail** |
| fs/27 C | 128 | 20.27 [19.48, 21.10] | +73.8313 / +73.8311 | 0.4570 / 0.4570 | pass / pass |
| fs/125 C | 128 | 17.51 [16.82, 18.25] | +73.9064 / +73.8155 | 0.4574 / 0.4569 | pass / pass |

* **Inside the window**, the smallest margin is 73.6117 mV at ff/-40 C
  refresh-bound (87.9563 mV short). The largest is 74.0345 mV at sf/125 C
  fresh (87.5335 mV short). The common window over the 28 row-2a-passing
  groups runs from 0.7514844 V (ss/-40 C stored '1') to 0.8987087 V
  (ff/-40 C stored '0'), limiting a single reference to about 73.61 mV
  per state at its tightest point.
* **Wrong-sign reads at fs/-40 C** give margins of -47.1181 mV fresh and
  -49.3402 mV refresh-bound. The aged stored-'1' sense level is 0.8744372 V,
  above the 0.825097 V reference. Rows 2a and 2c cover input separation and
  correct-sign latch operation. Both fixed pre-read storage levels also
  fall below row 2d's 0.9 V bound for stored '1'.
* **Midpoint upper bound (#466).** Full separation `S >= 12 sigma` would
  leave 6 sigma per state at each group's own midpoint. It passes 26/30 at
  the worst-corner sigma. Both ages at ss/-40 C and fs/-40 C fail it.
* **Earlier full-separation rule (#391).** Compare the smallest separation
  among row-2a-passing groups with 6 sigma. On this campaign, 147.4769 mV
  at ss/-40 C refresh-bound is below 161.568 mV, so the aggregate fails.
  The earlier four-corner offset proxy in #429 used 121.12 mV and had no
  cold sigma measurement. For comparison, using each point's *own* sigma,
  `S >= 6 sigma` passes 27/30 across both ages (both fs/-40 C points and
  ss/-40 C refresh-bound fail). This count uses all 30 groups.

### What the grade does not establish (the unresolved tail)

* **Six-sigma extrapolation.** Ruling #466 retains the conventional 6-sigma
  multiplier to compare designs at one reference. The macro has no array-yield
  target from which to derive that multiplier. The gf180 SRAM decision reports
  statistical margins and empirical yield bounds without a numeric yield target.
  Here six sigma grades the proposed latch margin. [SRAM yield decision](https://github.com/2AMLogic/gf180-sram/blob/41f5f337d7548373e1792aa8b64db2c4ccfe5a2b/spec/target-yield-decision.md)

  At a margin of six sigma, a zero-mean Gaussian offset gives `Phi(-6)` = 9.87e-10 one-sided per decision.
  At the committed reference, 12 of 15 corners recorded zero stored-'0' errors in
  1,536 trials each, giving an exact one-sided 95 % upper error bound of
  `1 - 0.05^(1/1536)` = 1.95e-3 (rounded). At -40 C, tt and sf each recorded
  2/1,536 errors (two-sided 95 % Wilson error-rate interval 0.000357 to
  0.004735), and ff recorded 1/1,536 (0.000115 to 0.003679). The grade
  reports counts and intervals separately for stored '0' and each stored-'1'
  pre-read level at every corner.
* **The normal offset model is questioned at one corner.** Pearson
  chi-square per dof exceeds 2 only at fs/-40 C (29.2857 on 11 dof, 2.66);
  everywhere else it is 0.24-1.47.
* **The stored-'1' read is not in sigma.** The grade compares the nominal
  row 2a sense levels with the latch's own offset. Read-device mismatch and
  the post-enable droop are reported end to end in the centred summary and
  are not folded in: at the committed reference, each corner uses the same two
  pre-read storage levels, 0.8989448 V (window edge) and 0.8665059 V
  (fs/-40 C level). At the window edge a stored '1' is decided correctly in **1017/1536 at ss/-40 C**
  (P(correct) 0.662), and at fs/-40 C in 592/1536 (0.385) at the window-edge
  level and 253/1536 (0.165) at the fs/-40 C level. At fs/27 C the
  window-edge count is 1161/1536 (0.756). A latch-offset
  improvement alone would not make the stored-'1' decision at the cold
  weak-read corners.
* Not in any number: the reference generator's offset (ideal source),
  an extracted `C_RBL` (10 fF ASSUMPTION), a supply axis, more than one latch
  with first-pass sizes.
* The grade uses the stored-'0' probit fit against the nominal probe
  differential (`probit_fit_nominal_d`). Its mean offset ranges from -4.32 to
  +4.15 mV and its 95 % interval excludes zero at 13 of 15 corners. At sf/-40 C
  this fit gives `mu` = -4.3228 mV and `sigma` = 26.928 mV. Budgeting the
  magnitude of that mean against a hypothetical six-sigma margin leaves
  5.84 sigma on the adverse side (Gaussian one-sided error of about 2.6e-9). The proposed
  criterion uses latch dispersion alone. A future
  pass claim needs to budget the fitted mean (for example, require
  `m >= 6 sigma + abs(mu)` for the latch) and demonstrate correct end-to-end
  reads for both stored states over the grid.
* The centred deck has no declared seeded-defect negative control or row-specific
  `klt yield` report. A pass or yield claim needs those records and a
  mismatch-disabled control. Item 6.analog in the block manifest cites the
  four-corner stage-only yield report and its control for that earlier deck.
  The centred campaign supplies the cold offset fits used in this grade.

### Response (filed, not decided here)

The threshold is not lowered and the operating range is not narrowed; the
fs/-40 C and ss/-40 C points are graded, not dropped (Q6 ruling, `r19-q292`).
Operator ruling 2026-12-03 (`r24-gcedram-cold`, option 1): -40 C stays the
target, and the -40 C read failures are design work (**#534**), not a spec
relaxation. Row 2e at -40 C is therefore a **FAIL, not met**, linked to #534,
never accepted or relaxed.
The design work a pass would need is filed as **#507** with the figures above
for the 10 fF schematic load. At the measured worst-corner sigma of 26.928 mV,
the common window must extend at least 161.568 mV on each side of the reference
(323.136 mV total). With the present sense levels and reference, the smallest
of the 28 positive margins is 73.6117 mV at ff/-40 C, refresh-bound. For all
28 to meet the criterion, the worst-corner sigma must be at most
`73.6117 / 6` mV (about 12.2686167 mV, or 12.26 mV as a conservative design
target). At fs/-40 C, both ages have negative margins and require a cell or
read-path change. At fs/-40 C the Q6 wiring-only
load gives 0.110545 V fresh and 0.102376 V aged separation. That case omits
sense-input capacitance, so these design targets depend on the assumed load.
[Q6 load comparison](../../spec/macro-pass-conditions-q6-fallback-decision.md#evidence-for-the-known-failure)

### Files and reproduction

| File | Content |
|---|---|
| `results/row2e_grade_20261203T191734Z.json` | Worst-corner grade with the stored-'0' probe-sweep operating point: criterion, reference, both input files (path, sha256, run id), the campaign's provenance, all 15 corners x 2 ages with every field of the rule above, `worst_case`, `unresolved_tail`, `claims`, the 30 `failing_points` |
| `results/row2e_grade_20261203T195415Z.json` | The 20261203T191734Z grade regenerated from the same inputs with two added disclosures (append-only; the earlier grades are kept): `storage_node_capacitance` (`C_SN` = 0.672741 fF from the 2a summary, PROPOSED in `spec/c-sn-re-ratification-PROPOSED.md`, not the ratified retention value, not the bitline load) and `negative_control` (`not_declared` for the centred campaign) |

The limiting inside-window margin uses the ff/-40 C refresh-bound group from
loaded-column run `20261114T091445Z`. Commit
`44c793878eb2ee7991fe8c57a52b0bc35f81e0ee` contains its four
`klt_report_lc_refresh_bound_sel{0,1,2,3}` reports and the decks matching
their `environment.netlist_sha256` values. Across 32 stored-'0' cases,
selected row 0, pattern 14 gives the minimum sense level of 0.8987087 V.
The December baseline rerun covers ss and fs at -40 C.
[Archived reports](https://github.com/2AMLogic/sky130-gcedram/tree/44c793878eb2ee7991fe8c57a52b0bc35f81e0ee/sim/loaded-column/results) · [Matching decks](https://github.com/2AMLogic/sky130-gcedram/tree/44c793878eb2ee7991fe8c57a52b0bc35f81e0ee/sim/loaded-column/klt)

The correction record gives byte-for-byte reproduction commands for both
the grade cited in the spec and the historical probe-sweep correction.
[Correction record](CORRECTION-0485-probe-sweep.md)

```
python3 -I sim/sense-mismatch/analyze_sense_mismatch.py grade-row2e \
  sim/sense-mismatch/results/centred_summary_20261202T030351Z.json --out-dir <scratch dir>
```

writes `row2e_grade_<UTC stamp>.json` (a NEW file; exit 2 rather than
overwrite). The command verifies the SHA-256 of both committed summaries.
A different input exits with status 1 before publication. The legacy modes are untouched:
`test_committed_summaries_reproduce_from_committed_reports` and
`test_committed_centred_summary_reproduces_from_its_report` still byte-check
every pre-existing summary, and
`test_committed_grade_reproduces_from_the_committed_inputs` checks every recorded field in the original and
corrected grades against their cited inputs.
`test_committed_margins_match_column_levels` recomputes `separation / 2` and
`min(s0 - V_ref, V_ref - s1)` for all 30 groups independently.

## Row 2e design variant: read-device sizing `rd_w_0p84` (issue #507, 2026-12-05)

Issue #507 scopes the design work a row 2e pass would need. Its first lever is
measured in [`row2e-variant/`](row2e-variant/README.md), with this directory's
own generators, sampling and grader, at the committed reference: the read
device `M_RD` widened from 0.42 to 0.84 µm at L = 0.15 µm, nothing else
changed. The rationale and the expected change in the stored-'1' discharge
were committed before either campaign ran. **Nothing is adopted**: the design
of record, its netlist and the layout are unchanged, and nothing under
`results/` above was touched.

**Row 2e fails at all 30 points with the variant, as it does at baseline**
([variant grade](row2e-variant/results/row2e_grade_rd_w_0p84_20261205T080141Z.json),
run `20261205T080141Z`, on two new fleet campaigns, `20261205T073328Z` for the
row 2a levels and `20261205T073943Z` for the centred mismatch deck at n = 128,
seed 20261202484):

* Worst-corner latch sigma **27.0815 mV [26.0712, 28.147] at sf/-40 C**,
  0.14 .. 0.63 mV above the baseline fit at every corner. The requirement is
  162.489 mV per state.
* The 28 inside-window margins span **71.2041 .. 72.7470 mV**, stored '0'
  limiting at every point, 1.2875 .. 2.4076 mV **below** the baseline at the
  same point; `m / 6 sigma` is 0.4382 .. 0.4477 (baseline 0.4556 .. 0.4582).
* fs/-40 C stays wrong-sign: -31.1748 mV fresh, -33.7414 mV refresh-bound
  (baseline -47.1181 and -49.3402 mV).

Why the margin fell rather than rose: at the committed reference the binding
edge is the stored-'0' bitline level, and with a stored '0' the wider, off
read device droops the bitline further before the sense instant (2.16 .. 3.70
mV from its pre-read float level, against 0.87 .. 1.29 mV at baseline). Where
the read is strong the stored-'1' level also rose (less discharge), because
the wider gate kicks the selected storage node down about twice as far at the
read-wordline fall.

The latch offset did not move, and the stored-'1' spread narrowed, as the
model's mismatch term predicts: at ss/-40 C the stored-'1' decision at the
window-edge level is correct in 1333 of 1536 trials against 1017 at baseline.
Those trials sit at the variant's own pre-read levels, 21 .. 22 mV above the
baseline's, so they are not at level parity. The same row 2a campaign measured
the selected-node read disturb rising from 0.0606 V to 0.1118 V at most (19 of
64 cases above 0.1 V at sf/125 C fresh), above row 2b's 0.1 V ASSUMPTION.

What this leaves open is unchanged from the #507 targets: the latch-offset
reduction for the 28 inside-window points and a stored-level or read-drive
change for fs/-40 C. The per-point table, the stored-'1' counts for every
corner and the reproduction commands are in
[`row2e-variant/README.md`](row2e-variant/README.md).
