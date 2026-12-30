# Re-qualification inventory: open_pdks `c6d73a3` -> `f6eeac7`

Deliverable 1 of issue #166 (part of #165). **Documentation only: no
simulation was run and no existing record was edited.** All `c6d73a3`
records stay byte-identical (append-only, `sim/check_append_only.py`, #67);
re-qualification adds *new* records and supersession notes.

Measured with `grep -rl c6d73a3 sim layout` on `main` @ `4de3e77`
(80 stamped files); "cited by" is a `grep -rl <dir>` over `spec/`,
`block-manifest*.json` and
`sim/loaded-column/cold-corner/EVIDENCE_INDEX.md`. Re-derive the counts
before acting on them.

**Count convention:** "Stamped files" are *direct* counts of the files under
each row's directory that mention `c6d73a3` (`grep -rl c6d73a3 <dir>`),
measured on `main` @ `4de3e77` (the 2026-11-14 inventory). The column header
carries that snapshot because the values are a historical measurement, not a
count of the current tree. Each stamped file is counted in exactly one row:
the row of its nearest listed ancestor directory, so unlisted subdirectories
(`results/`, `sources/`, dated run directories) roll up into their parent row
and nested rows (e.g. `geometry-matched`) are excluded from their parent. The
column therefore sums to 80, the `grep -rl c6d73a3 sim layout | wc -l` total
at that commit. The total has since drifted (103 at `3732a84`, 2026-12-01),
so re-derive a cell against `4de3e77` before citing it — the column is not
re-counted as new records land.

## What counts as a re-qualified record

**A `grep -rl f6eeac7` hit is not a re-qualified record.** In a `klt sim`
report, `provenance.pdk.version` is the pin the *submitter* declared, while
`environment.remote.worker_environment.pdk.stamp_text` is what the machine
that actually executed the job had installed. The 2026-11-14 inventory
(`4de3e77`) found no matching worker/client stamps. Later entries give
their re-qualification dates.

| State | Meaning |
|---|---|
| **none** | No `f6eeac7` record exists for the row. |
| **declared-only** | `f6eeac7` records exist, but the executing worker stamped `c6d73a3`. `environment.remote.worker_environment.pdk_stamp_comparison.status` is `mismatch`, or `not_comparable` (the comparison could not be made at all), or the key is absent (the report predates the block). **Not re-qualified.** |
| **matched** | A batch `klt sim` report whose `environment.remote.worker_environment.pdk_stamp_comparison.status` is `match`. The 2026-11-20 G1 baseline leakage report and the G4 timing and energy reports meet this condition. |
| **tool-run** | G5 only: a KLayout-only group with no SPICE leg, so no worker stamp exists to compare. Re-qualified against the measured PDK tree of the machine that ran it (`pdk.identity.open_pdks_commit`, read from `$PDK_ROOT/$PDK/SOURCES` by `layout/generation_toolchain.py`, and checked against the pin by its `pdk_problems()`). |

Measured on `main` @ `4de3e77`: of the 28 `f6eeac7`-declaring `klt_report*.json`
files, **23 are `mismatch`, 4 are `not_comparable`, 1 has no
`worker_environment` block, and none is `match`**. Twenty-nine further files
under `sim/` and `layout/` also mention `f6eeac7` (READMEs, CSVs, summary
JSONs, the `layout/gain_cell_2t*.json` generator reports, …). Three of those
hits could be mistaken for records in the groups whose state is `none`, but
are prose or code rather than evidence —
`sim/loaded-column/cold-corner/check_evidence_index.py:37` (a
`FORWARD_OPEN_PDKS` constant), `sim/refresh-energy/README.md:456` (prose about
the worker pin) and `sim/sense-mismatch/README.md:272` (a supersession note
recording that it was *not* re-run).

## Table

Groups are ordered by evidence chain (retention chain first). "Reference"
= cited by the ratified spec, a manifest or the evidence index, so it must be
re-run; "historical" = not cited, marked superseded only. "State" gives the
issue that now owns the row and the state of its `f6eeac7` records, with a
path that verifies it.

| Group | Directory | Stamped files (c6d73a3, @ `4de3e77`) | State under `f6eeac7` | Cited by | Disposition |
|---|---|---|---|---|---|
| G1 (retention chain) | `sim/leakage` | 7 | **matched** (owner #166, 2026-11-20): baseline re-run `sim/leakage/results/klt_report_20261120T0031Z.json`, job `klt-sim-65de062d8f5c`, 15/15 corners, worker `open_pdks f6eeac7…`, `pdk_stamp_comparison.status == "match"` (#377). Historical: the PR #183 baseline `sim/leakage/results/klt_report_20261016T0731Z.json` -> `mismatch`, and the rolled-up compact-geometry `sim/leakage/compact-geometry/results/klt_report_20261020T1716Z.json` is also `mismatch`. | `retention-refresh-budget.md`, `retention-literature-crosscheck.md` | Reference: baseline sweep matched 2026-11-20 (#377); the October `mismatch` records stay historical |
| G1 | `sim/leakage/geometry-matched` | 5 | **declared-only** — owner #166, landed in PR #183. `sim/leakage/geometry-matched/results/klt_report_20261016T0745Z.json` -> `mismatch`. | `retention-refresh-budget.md` | Reference: re-run |
| G1 | `sim/bitcell-transient` | 24 | **declared-only** — owner **#182** (`loom:operator`), split out of #168. 20 reports from PR #264, all `mismatch`, e.g. `sim/bitcell-transient/results/klt_report_read_d1_20261102T1845Z.json`. | none (cross-checks `sim/leakage`, see `docs/pdk-pin.md`) | Reference for the chain: re-run |
| G1 | `sim/retention` | 3 | **re-derived from matched leakage; direct report `not_comparable`** (owner #166, 2026-11-20): the extracted-capacitance `2T-min` row in `sim/retention/results/retention_results.csv` (timestamp `2026-11-20T00:35:05+00:00`, `corner=sf,temp_c=125`, `retention_time_s = 6.116519e-06`) was re-derived from the matched leakage job `klt-sim-65de062d8f5c` above and is available to G4 — the 2026-11-20 G4 records use it. The direct batch report `sim/retention/results/klt_report_20261022T0533Z.json` (job `klt-sim-7a006c10f9c1`, PR #183) stays `not_comparable`, reason `client_stamp_unavailable` (the worker still stamped `c6d73a3`): the derivation is `derive_retention.py` post-processing on the submit host, so the CSV row carries no `worker_environment` of its own — it cites its input job in `notes` and cannot confer a stamp match on the report beside it. | `retention-refresh-budget.md`, `spec/README.md`, crosscheck | Reference: re-derived 2026-11-20 from the matched leakage job, available to G4; the October report stays `not_comparable` history |
| G2 (loaded column) | `sim/loaded-column` | 3 | **matched** (owner #169, closed `not_planned` 2026-11-15 — the Phase 2 half landed, the cold-corner half moved to #301; PR #302, merged 2026-11-15): Phase 2 re-run `20261114T091445Z`, eight batch reports `sim/loaded-column/results/klt_report_lc_fresh_sel0..3_20261114T091445Z.json.gz` and `klt_report_lc_refresh_bound_sel0..3_20261114T091445Z.json.gz`, jobs `klt-sim-79cbeb8482ff`, `0076e86a56b6`, `2347ba3b15f5`, `f5cd4b1fee75`, `602978304e45`, `9a613789fd90`, `c071ae6a92be`, `bfacea7f99c0`, 8 requests x 15 corners = 120 units all `pass`, worker `open_pdks f6eeac7…`, `pdk_stamp_comparison.status == "match"` on all eight, ngspice-47. The 1920 new rows are appended to `sim/loaded-column/results/loaded_column_results.csv`; the `c6d73a3` / ngspice-46 block is unchanged. Historical: at the 2026-11-14 inventory this row was **none** — no `f6eeac7` record. | PROPOSED decision records, `EVIDENCE_INDEX.md` | Reference: qualified 2026-11-14 (#169, PR #302); the `20261005T102906Z` `c6d73a3` rows stay historical |
| G2 | `sim/loaded-column/cold-corner` | 8 | **`c6d73a3` / ngspice-46, not re-run** (owner #301, open; split from #169 at its closure, 2026-11-15). The #169 addendum in `EVIDENCE_INDEX.md` ("Issue #169 addendum: Phase 2 re-qualified under open_pdks `f6eeac7`") supersedes **Phase 2 only** — the parent row's run `20261114T091445Z`; the Phase 3 variant records in this directory are not superseded and still stamp `c6d73a3` on every row of `results/variant_results.csv` (`README.md` section "PDK pin status"). This campaign's 10176 points do not fit a committed `klt sim` request/report set (2AMLogic/klayout-tools#5731). Its `f6eeac7` hits — the `FORWARD_OPEN_PDKS` constant in `check_evidence_index.py`, the "PDK pin status" prose in `README.md` and the addendum — are not records of this campaign. Historical: at the 2026-11-14 inventory this row was **none** — owner #169 (open); its only `f6eeac7` hit was the constant. | PROPOSED decision records, `EVIDENCE_INDEX.md` | Reference: re-run (the Phase 3 records); the Phase 2 supersession entry is already in `EVIDENCE_INDEX.md` (#302); the gate above applies |
| G3 (sense path) | `sim/sense-stage` | 4 | **declared-only** — owner #170 (closed `completed`). `sim/sense-stage/results/klt_report_20261028T085441Z.json` -> `not_comparable`; the older `sim/sense-stage/results/klt_report_20261016T072807Z.json` carries no `worker_environment` block at all. | `macro-pass-conditions-PROPOSED.md` | Reference: re-run |
| G3 | `sim/column-periphery` | 5 | **declared-only** — owner #170. `sim/column-periphery/results/klt_report_20261028T085441Z.json` -> `not_comparable`. | none | Historical unless a spec cites it by the time of re-run |
| G3 | `sim/sense-mismatch` | 1 | **declared-only** — owner #170 (closed `completed`; the remaining re-runs are tracked under #166). Re-run since, under #249, #293 and #384. The November reports `sim/sense-mismatch/results/klt_report_20261115T115508Z.json` and `klt_report_cell_20261115T115950Z.json` (PR #324, 2026-11-15) and `klt_report_row2e_20261120T203548Z.json` and `klt_report_row2e_control_20261120T203859Z.json` (PR #389, 2026-11-20) all stamp worker `open_pdks f6eeac7…`, ngspice-47, with `pdk_stamp_comparison = {"status": "not_comparable", "reason": "client_stamp_unavailable"}` on all four — the gate above is not met. The manifest cites the derived `klt_yield_report_row2e_20261120T203548Z.json`, which carries no PDK stamp of its own. Historical: the 2026-10-28 reports `klt_report_20261028T085441Z.json.gz` and `klt_report_cell_20261028T085441Z.json.gz` (PR #251, issue #249) stamp worker `c6d73a3`, same `not_comparable`; at the 2026-11-14 inventory this row was **none** — explicitly not re-run (supersession note at `sim/sense-mismatch/README.md:272`). | `macro-pass-conditions-PROPOSED.md` (row 2e), `block-manifest.json` (`6.analog`, #384) and `block-manifest.signoff.json` (row 2e), `sense-stage-premise-decision.md` (#312) | Reference since 2026-11-20 (row 2e, `6.analog`): the cited records are `not_comparable`, so not re-qualified; the gate above applies |
| G3 | `sim/write-disturb` | 3 | **declared-only** — owner #170. `sim/write-disturb/results/klt_report_20261028T083505Z.json` -> `not_comparable`. | none | Historical |
| G4 (refresh) | `sim/refresh-replay` | 10 | **Historical** (owner #171, 2026-11-20). The four October reports lack a worker stamp. The 2026-11-15 job `klt-sim-ab4b1bbfdff1` ran on `f6eeac7`, but its comparison is `not_comparable` because the client stamp was unavailable. No pass condition cites these runs. | none | Historical |
| G4 | `sim/refresh-overhead` | 0 | **re-qualified via inputs** (owner #171, 2026-11-20): no SPICE leg of its own; its measured record was re-appended (108 rows, run `20261120T024342Z`) from the stamp-matched refresh-op re-run and the identity-selected 2026-11-20 extracted retention row (leakage job `klt-sim-65de062d8f5c`). The reducer now fails closed on a non-`match` stamp. | `density-vs-sram.md`, `macro-pass-conditions-PROPOSED.md` | Reference: qualified measured record 2026-11-20; ASSUMED-scenario CSVs unchanged history |
| G4 | `sim/refresh-energy`, `sim/refresh-op` | 2 | **re-qualified, stamp `match`** (owner #171, 2026-11-20): refresh-op job `klt-sim-fb282dff4498`, refresh-energy jobs `klt-sim-a830319cbebb` (main) + `klt-sim-54a1d15c5269` (fine), all 10/10 corners, worker `open_pdks f6eeac7…`, `pdk_stamp_comparison.status == "match"`, ngspice-47. The measured point CSVs are byte-identical to the 2026-11-15 timing and 2026-10-28 energy CSVs. The longer extracted-basis refresh interval (2.752 to 3.058 µs) lowers the derived 16-cell refresh power from 3.693 to 3.323 µW. | none | Qualified (2026-11-20 runs); the 2 prior `c6d73a3` files stay historical |
| Shared helper | `sim/test_evidence_common.py` | 1 | **n/a** — the stamps are test-fixture data, not evidence of a run. | none (shared helper of the evidence tests, carries the stamp in its fixtures) | Reference: its `c6d73a3` stamps are test-fixture data; update only if the evidence-test contract changes, not per re-run |
| G5 (layout) | `layout`, `layout/results` | 4 | **tool-run, re-qualified** — owner #172 (closed `completed`). `layout/results/generation_reproduction_f6eeac7_20261016.json` records `pdk.identity.open_pdks_commit = f6eeac7…` measured from the running tree's `SOURCES`; write-up at `layout/results/pdk_requalification_f6eeac7_20261016.md`. No `klt sim` leg exists, so no worker stamp applies. | both manifests, most specs | Reference: DRC/LVS/ERC results are tool-run, not PDK-model-run. Re-qualified 2026-10-16 (#172): no status or hash changed, only the `pdk.version` stamp in two generator reports; see `layout/results/pdk_requalification_f6eeac7_20261016.md` |

Six or more reference studies span G1-G5, so per the Champion/Curator
guidance on #166 the work is split per group rather than landed as one
PR (see "Split" below).

**Why the G5 count fell from 7 to 4.** At `bea81bb` `layout/` carried
`c6d73a3` in seven files: the five single-cell and array generator reports
(`layout/gain_cell_2t.layout.json`, `gain_cell_2t_array.layout.json`,
`gain_cell_2t_array_mos.json`, `gain_cell_2t_mos.json`,
`gain_cell_2t_tap.json`), plus `layout/results/density_20261009.json` and
`layout/results/generation_reproduction_20261011.json`. Commit `fbbb319`
(2026-10-28) regenerated the five generator reports with the klt 0.8.0
generators for a DRC-clean cell and array, and the regenerated reports carry
`f6eeac7` directly (−5). Two #172 records added since cite the superseded
revision and so carry `c6d73a3` as the old stamp (+2):
`layout/results/generation_reproduction_f6eeac7_20261016.json` and
`layout/results/pdk_requalification_f6eeac7_20261016.md`. 7 − 5 + 2 = 4. The
regeneration was a generator change, not part of the #166 re-qualification,
and not a stamp edit: the five regenerated reports sit at `layout/` root and
are not listed in `sim/append_only_inventory.txt`, so they are outside
`check_append_only.py`'s protected set — that set covers `sim/**/results/**`
plus every inventory entry, and the inventory does extend protection into
`layout/results/` (five paths, including
`layout/results/density_20261009.json`, the basis of the density-vs-SRAM
figures). The files were replaced by a rerun of the generator rather than
hand-edited.

## The gate for the remaining re-runs

A group leaves **declared-only** when, and only when, a batch `klt sim`
report committed under it satisfies

```
environment.remote.worker_environment.pdk_stamp_comparison.status == "match"
```

— the full path; the key is nested three levels under `environment`, and a
bare `pdk_stamp_comparison` grep will not find it in every schema version.
Nothing weaker counts:

* `mismatch` means the worker's sky130A revision differs from the submitter's.
* `not_comparable` means no comparison was possible (e.g. reason
  `client_stamp_unavailable` — the submitting host had no readable local
  stamp). It is not a pass.
* an absent `pdk_stamp_comparison` (or absent `worker_environment`) means the
  report predates the block and says nothing either way.
* `provenance.pdk.version` records the submitter's declared pin. The
  2026-11-14 inventory found `c6d73a3` wherever these reports included a
  worker stamp.

**Worker setup as of 2026-11-14.** Operator issue #182 tracked pinning the
sky130A install to open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
in the fleet worker spec (`2AMLogic/2am`, `infra/aws/loom-worker/`).
At that point #171 was parked after probe `klt-sim-2066534a33a7`. Issue #169
had been unparked on 2026-11-14 after probe `klt-sim-9287ff5eedde`.
The worker stamp gate applies to each subsequent run.

## Batch-path findings behind the gate

These observations describe the fleet at the 2026-11-14 inventory snapshot.

* **Re-runs execute on the batch fleet, not on a dispatch host.** Multi-corner
  and Monte Carlo grids must be expressed as `klt sim` requests
  (`KLT_SIM_BACKEND=batch`, `--wait-for-capacity 600`); a submit failure is
  reported on the issue, never worked around with a local `ngspice -b` grid.
  A re-run's PDK identity is therefore a property of the *worker image*, which
  is why the gate above is a worker-spec change rather than host setup. A
  dispatch host's own `~/.ciel` / `~/.volare` state matters only in that it
  sets the declared pin and, when no stamp is readable there, yields
  `not_comparable` / `client_stamp_unavailable` instead of a usable
  comparison.
* **The worker still ships `c6d73a3`.** Every `f6eeac7`-declaring report on
  `main` that records a worker environment shows
  `environment.remote.worker_environment.pdk.stamp_text =
  open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b`. The #169 and #171 probe
  jobs confirmed it independently of the committed records.
* **Simulator version is not the obstacle.** The fleet worker reports
  `ngspice-46` in
  `environment.remote.worker_environment.simulator.version_banner` — 27 of the
  28 `f6eeac7`-declaring reports, the 28th having no `worker_environment` — and
  that matches the `ngspice-46` the committed `c6d73a3` records carry. The
  `ngspice-42` visible in four of those reports is
  `environment.engine_build.version_banner`, the *submitting* host's local
  binary, which does not execute the grid. So a re-run under `f6eeac7` would
  not also move the simulator version, and a pin-only comparison stays a
  pin-only comparison. The earlier note in this file about a local
  `ngspice-42` described a dispatch host, not a machine that produces
  evidence. **Update (issue #300): the simulator is now pinned like the
  PDK** — `ngspice-47`, checked from the same
  `check_ngspice_available()` entry point — and the forward obligation the
  pin creates (records stamped with a different major version are
  awaiting simulator re-qualification, a per-study inventory separate
  from the PDK gate above) is executed as
  [`docs/simulator-requalification-inventory.md`](simulator-requalification-inventory.md),
  which lists per study the simulator version its committed records carry
  and whether it is awaiting re-qualification under the pin.

## Split

Child issues, one per group, each `Part of #166`:

| Group | Issue | State |
|---|---|---|
| G1 retention chain (leakage, geometry-matched, retention) | #168 | Closed **`not_planned`**. Its leakage and retention records landed in **PR #183** (merged 2026-10-16, `3d7aa7c`); it was closed rather than completed because its one remaining criterion, `sim/bitcell-transient`, moved to #182. |
| G1 `sim/bitcell-transient` | **#182** | Open, `loom:operator`. **PR #264** (merged 2026-11-02, `59a9a65`) landed the grid as batch `klt sim` requests and recorded the stamp mismatch instead of claiming a re-qualification. |
| G2 loaded column | #169 | Closed `not_planned` 2026-11-15 — one half landed, the other half moved to **#301** (open). The Phase 2 grid re-qualification landed in **PR #302** (merged 2026-11-15, `7f7c830`): eight `match` reports, run `20261114T091445Z`. The cold-corner variant campaign (G2b) was not re-run and is #301's scope; the gate above still applies to it. Historical: open and `loom:building` (unparked from the gate 2026-11-14) with no `f6eeac7` record at the 2026-11-14 inventory. |
| G3 sense path | #170 | Closed `completed`. The G3 re-runs recorded under #170 are **declared-only**. None of their reports establishes a worker/client stamp match. |
| G4 refresh | #171 | Re-qualified 2026-11-20. Measured timing and energy points reproduce their prior CSVs. The updated extracted retention interval changes the derived 16-cell power. The measured overhead record uses the qualified inputs. Replay remains historical. |
| G5 layout and sign-off | #172 | Closed `completed`. As of the 2026-11-14 inventory, G5 was the only group re-qualified against a verified `f6eeac7` tree. Its qualification uses KLayout. |

G2–G4 depend on G1 retention results. The 2026-11-20 G4 records use the
retention row re-derived from stamp-matched leakage job `klt-sim-65de062d8f5c`
(#377). The gate above applies to every remaining re-run.
