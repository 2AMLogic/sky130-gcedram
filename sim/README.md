# sim

ngspice testbenches and PVT-corner results. Everything in this directory
runs from a stock `open_pdks` sky130 install (via `ciel`) -- no local
model edits, no uncommitted `.include` paths. Results files are
**append-only evidence** per `CLAUDE.md`: reruns append new rows, they
never overwrite or truncate prior results.

## Append-only evidence guard (issue #67)

[`check_append_only.py`](check_append_only.py) enforces the append-only
rule on every pull request (`append-only` job in
[`../.github/workflows/evidence-checks.yml`](../.github/workflows/evidence-checks.yml)).
It compares **committed Git blobs** at `git merge-base BASE HEAD` against
HEAD -- never worktree text -- using raw bytes and NUL-delimited Git output.
Stdlib Python plus `git` only; no PDK, ngspice or klt.

**Protection inventory** (derived from the *merge-base* tree, so deleting a
file or editing the inventory in the same PR cannot remove its protection):

1. every tracked file under `sim/` with a directory component named
   `results` -- currently `sim/*/results/` (including `sim/sense-stage/results/`) and
   `sim/loaded-column/cold-corner/results/` (CSV results plus the two
   `summary_*.json` files);
2. any path listed in
   [`append_only_inventory.txt`](append_only_inventory.txt): committed
   result-summary files that live *outside* a `results` directory. The list
   is currently empty (re-inventoried 2026-10-09: every tracked result
   summary under `sim/` is inside a `results` directory). JSON is not
   protected by extension -- configuration/input JSON stays editable.

**Rules** for each protected path:

| Case | Verdict |
| --- | --- |
| new file at HEAD (anywhere) | pass |
| unchanged | pass |
| `*.csv`: old bytes are an exact prefix of new bytes (EOF append) | pass |
| `*.csv`: was empty, now has content | pass |
| `*.csv`: nonempty and old content lacks a final LF, any change | **fail** -- appending would alter the last record; write a new evidence file |
| `*.csv`: middle insertion, rewrite, CRLF/LF normalisation, truncation | **fail** |
| any other file (e.g. `summary_*.json`): any byte change | **fail** |
| deleted, renamed or moved (even if a copy is added elsewhere) | **fail** |
| object type or file mode changed | **fail** |

An added copy is fine as long as the original stays at its path. CSV
prefix preservation is a byte-integrity check only; whether appended rows
are scientifically valid is still a review question.

**Fail closed.** Exit `0` = pass, `1` = violation(s) (offending paths are
listed), `2` = the check could not run: base/head commit missing, all-zero
SHA, shallow repository, no merge base, an inventory entry absent from the
merge base, or any `git` / blob-read error. Exit `2` fails the job; it is
never reported as a pass.

**No bypass.** There is no label, commit marker, flag or environment
variable that skips the check. To correct a finding, leave the existing
evidence committed as-is and add a **new** evidence file plus a correction
record citing the original (see [Correcting recorded evidence](#correcting-recorded-evidence-issue-68)).
CI runs the checker as committed on the base branch when it exists there, so
changing `sim/check_append_only.py` in a PR does not change the check applied
to that PR. Edits to `.github/workflows/evidence-checks.yml` itself still
require review: the workflow runs from the PR's own merge ref under the
`pull_request` event.

Invocation (exactly what CI runs, from the repository root, with full
history fetched):

```bash
python3 -I sim/check_append_only.py --base <BASE_SHA> --head <HEAD_SHA>
python3 -I sim/test_append_only.py   # temporary-Git-repo regression fixtures
```

## Correcting recorded evidence (issue #68)

This is the **sole** correction mechanism. It adds files; it never edits
history. The guard above ([#67](#append-only-evidence-guard-issue-67))
stays in force and has no bypass, so a correction that touches the original
fails CI by design.

**Rules**

1. Never rewrite, truncate, delete, rename or move the original artifact.
   It stays at its path with its bytes unchanged, so the incorrect finding
   remains inspectable.
2. Add a **new** evidence artifact (the corrected results, under a
   `results/` directory, at a new path) and a **new** correction write-up
   (`CORRECTION-<NNNN>-<slug>.md`, next to the original's `README.md`) in the
   same PR.
3. The write-up uses the template below. Every field is required; write
   `none` or `n/a` with a reason rather than omitting one.
4. Corrected numbers are only ever produced by a committed, reproducible
   run against the stock pinned PDK. Hand-edited numbers are not evidence.
5. A correction does not change any spec by itself (see Authorization).

**Template** (copy into `CORRECTION-<NNNN>-<slug>.md`)

```markdown
# Correction <NNNN>: <short title>

## Original (preserved, unmodified)
- Path: <repo path of the original artifact>
- Commit: <full SHA that introduced it>
- Blob hash: <output of `git rev-parse <commit>:<path>`>

## Incorrect finding
<What the original stated or implied, quoted or cited by row/field.>

## Reason
<Root cause: wrong bias, unit error, stale model pin, bad parse, ...>

## Corrected artifact
- Path: <new repo path, distinct from the original>
- Commit: <SHA of the PR commit adding it>
- Blob hash: <`git rev-parse <commit>:<path>`>

## Reproduction command
<Exact command(s) from the repository root, pinned PDK/tool versions,
and which corners/temperatures it covers.>

## Consequences for dependent claims
| Dependent claim / document | Affected? | Action |
| --- | --- | --- |
| <e.g. spec/..., README number, downstream result> | yes/no | <none / spec change proposed in #N> |
```

**Authorization**

| Change | Who approves | How |
| --- | --- | --- |
| Adding corrected evidence and the write-up | normal PR review | ordinary reviewer approval of the PR |
| Any change to a specification or ratified claim | existing two-key process | a `spec/` decision record, ratified by the EE and market keys (`ratification/`) |

A correction PR may *propose* a spec change in the "Consequences" table and
link to a separate decision record. Until that record is ratified, the
ratified claim stands and the correction is documented as pending. Agents
cannot self-authorize a spec relaxation, and a correction must never be used
to make results pass a spec by changing the spec (`CLAUDE.md`).

**Worked example -- ILLUSTRATIVE ONLY.** Every path, hash and number below is
fabricated to show the shape of a correction. None of it is a measured
result and none of it is committed as evidence in this repository.

Suppose `sim/example/results/example_results.csv` (commit `aaaa111`, blob
`1111111`) reported a leakage of `9.9e-12 A` at `sf/125 C` because of a unit
error. The correcting PR contains additions only:

```text
 sim/example/results/example_results.csv                 (unchanged, original kept)
A sim/example/results/example_results_corr0001.csv       (new: corrected rows)
A sim/example/CORRECTION-0001-leakage-units.md           (new: write-up)
```

and the write-up reads:

```markdown
# Correction 0001: leakage unit error (ILLUSTRATIVE)

## Original (preserved, unmodified)
- Path: sim/example/results/example_results.csv
- Commit: aaaa111... (fabricated)
- Blob hash: 1111111... (fabricated)

## Incorrect finding
Row `sf,125` reports 9.9e-12 A (fabricated).

## Reason
Value was scaled per micron twice (fabricated).

## Corrected artifact
- Path: sim/example/results/example_results_corr0001.csv
- Commit: bbbb222... (fabricated)
- Blob hash: 2222222... (fabricated)

## Reproduction command
python3 sim/example/run_example.py --out sim/example/results/example_results_corr0001.csv

## Consequences for dependent claims
| spec/retention-refresh-budget.md | yes | none applied; change proposed
in a separate spec decision record, pending two-key ratification |
```

Reviewers verify with `git diff --name-status BASE...HEAD`: evidence paths
show only `A`, never `M`, `D` or `R`, and `python3 -I sim/check_append_only.py`
passes.

## `leakage/` -- access-device off-state leakage (issue #2)

First link in the retention/refresh budget evidence chain: measures the
candidate 2T/3T gain-cell access device's (`sky130_fd_pr__nfet_01v8`)
off-state leakage (subthreshold conduction + reverse-biased drain-body
junction leakage) against the shipped sky130 models, swept across the 5
shipped MOS process corners (`tt`/`ss`/`ff`/`sf`/`fs`) and the
`-40/27/125 °C` temperature range. See
[`leakage/README.md`](leakage/README.md) for the device-choice rationale,
bias condition, worst-case-corner call-out, and full reproduction
instructions; raw results are in
[`leakage/results/leakage_results.csv`](leakage/results/leakage_results.csv).

Quick start (requires `ngspice` on `PATH` and the PDK pinned in
[`../docs/pdk-pin.md`](../docs/pdk-pin.md) enabled via `ciel`):

```bash
python3 sim/leakage/run_leakage_sweep.py --check-env
python3 sim/leakage/run_leakage_sweep.py
```

This is the leakage half of the evidence chain `CLAUDE.md` requires
before any retention-time number can be claimed; the storage-node
capacitance assumption and the retention derivation itself are tracked in
issue #3.

## `retention/` -- retention-time derivation for candidate 2T/3T geometries (issue #3)

Second and third links in the retention/refresh budget evidence chain:
combines the measured worst-case leakage above with an explicitly labelled
storage-node capacitance ASSUMPTION (no layout exists yet to extract one
from) to derive retention-time estimates for a `2T-min` and a `3T-min`
candidate gain-cell geometry, at the worst-case temperature corner. See
[`retention/README.md`](retention/README.md) for the full derivation
(formula, inputs, and which numbers are measured vs. computed vs.
assumed); results are in
[`retention/results/retention_results.csv`](retention/results/retention_results.csv).

Quick start (requires the same PDK install as `leakage/`, no ngspice
invocation needed):

```bash
python3 sim/retention/derive_retention.py --check-env
python3 sim/retention/derive_retention.py
```

## `loaded-column/` -- loaded four-row column: stored levels and read separation (issue #45)

Characterization (not sense-amplifier design) of one four-row column of the
2T bitcell across the 15-point PVT grid, fresh and aged to the ~5.03 us
refresh bound, for every selected row and all patterns of the other rows, with
declared (assumed, schematic-level) bitline loading. Includes signed
deselected-row currents, latency, read disturb and machine-readable results;
failing corners remain visible. See
[`loaded-column/README.md`](loaded-column/README.md).

```bash
python3 sim/loaded-column/run_loaded_column.py --check-env
python3 sim/loaded-column/run_loaded_column.py
python3 sim/loaded-column/analyze_loaded_column.py
```

### `loaded-column/cold-corner/` -- cold-corner failure: attribution and remedies (issue #47)

Reproduces the Phase 2 `fs/-40 C` failure (bit-identical), attributes it with
one-knob-at-a-time sweeps (write drive and timing, read-device sizing and
flavour, read drive, bitline load, sense time, forced stored level), and
compares remedy classes on the full 15-point grid at both ages. It includes
the failed variants and a negative control. A next design contract is
proposed, not ratified. See
[`loaded-column/cold-corner/README.md`](loaded-column/cold-corner/README.md).

```bash
python3 sim/loaded-column/cold-corner/run_variants.py --list
python3 sim/loaded-column/cold-corner/analyze_variants.py
python3 sim/loaded-column/cold-corner/test_variants.py
```

**Supply/reliability evidence package (issue #49, documentation only):**
[`EVIDENCE_INDEX.md`](loaded-column/cold-corner/EVIDENCE_INDEX.md) indexes the
stress/limit inventory, the sense input contract and the pinned primary
source; the decision record is PROPOSED, not ratified
([`spec/supply-reliability-decision-PROPOSED.md`](../spec/supply-reliability-decision-PROPOSED.md)).
Check: `python3 sim/loaded-column/cold-corner/check_evidence_index.py`.

## `sense-stage/` -- single-ended latch sense stage at the restricted corners (issue #60)

Characterizes a first-pass latch sense stage driven per
[`SENSE_INPUT_CONTRACT.md`](loaded-column/cold-corner/SENSE_INPUT_CONTRACT.md)
over exactly the corners and temperatures of the **PROPOSED, unratified**
restricted range ([`spec/operating-range-decision-PROPOSED.md`](../spec/operating-range-decision-PROPOSED.md):
tt/ss/ff/sf/fs at 27 C and 125 C, 1.8 V). The 10-corner grid is one
`klt sim` batch request. Reports minimum resolvable `delta_V` and sense time
per corner, and a FINDING on the `VDD`/2 assumption in `retention/` (no spec
edited). See [`sense-stage/README.md`](sense-stage/README.md).

```bash
python3 -I sim/sense-stage/gen_sense_stage.py
python3 -I sim/sense-stage/test_sense_stage.py
```

## `sense-mismatch/` -- latch input-referred offset under Monte Carlo mismatch (issue #81)

Epic #24 items 2 and 6; the direct follow-up to
[`sense-stage/`](sense-stage/README.md), whose README had listed the
mismatch/offset budget as NOT AVAILABLE. Regenerates the sense decks with
the pinned PDK's Vth-mismatch model applied
([`gen_sense_mismatch.py`](sense-mismatch/gen_sense_mismatch.py) imports
the latch devices, sizes, timing and bias from
[`sense-stage/gen_sense_stage.py`](sense-stage/gen_sense_stage.py) so the
two cannot drift) and runs `klt sim` Monte Carlo (`n` = 40, pinned seed,
`backend: batch`): stage-only at tt/27 C, fs/27 C, ss/125 C and sf/125 C
(`VDD` = 1.8 V), plus an end-to-end run (read device + column + latch) at
fs/27 C, reducing each report to the offset distribution (sigma, 95 % CIs)
and the per-stored-level decision probability. Per its own README,
`offset_yield_validated` stays **false**: every probability is per
latch/column instance, not an array or macro yield, and no error rate
below about 1 % is observed (its 1e-3 / 1e-6 figures are labelled
extrapolations of a fitted normal model). See
[`sense-mismatch/README.md`](sense-mismatch/README.md); results live in
[`sense-mismatch/results/`](sense-mismatch/results/) in two dated runs
(the originals, and the post-#244 layout re-run of issue #249); a new run
uses [`request.json`](sense-mismatch/request.json) and
[`request_cell.json`](sense-mismatch/request_cell.json) then reduces with
[`analyze_sense_mismatch.py`](sense-mismatch/analyze_sense_mismatch.py).

Update (2026-12-02, issue #484): the centred-reference deck
[`request_row2e_centred.json`](sense-mismatch/request_row2e_centred.json)
(`sense_mismatch_centred_ref.spice`) commits ONE sense reference, 0.825097 V,
recomputed from the 2a evidence and labelled ASSUMPTION, and is the one run
here over the full Q6 15-point grid, -40 C included (n = 128 per corner). Its
transient starts from the operating point, not `uic`, which the other decks
use; why, and what that means for their stored-level axis, is in the
`sense-mismatch` README (issue #501). It grades nothing.

Update (2026-12-05, issue #507): a design variant is measured the way row 2e is
graded, beside the baseline and at the same committed reference, by
[`sense-mismatch/row2e-variant/`](sense-mismatch/row2e-variant/README.md):
the read device widened to 0.84 um. Row 2e still fails at all 30 points and the
binding margin is 1.3 .. 2.4 mV lower; nothing is adopted.

```bash
python3 -I sim/sense-mismatch/gen_sense_mismatch.py
python3 -I sim/sense-mismatch/test_sense_mismatch.py
python3 -I sim/sense-mismatch/row2e-variant/test_row2e_variant.py
```

## `sense-opstart/` -- operating-point-start re-run of the end-to-end sense decks (issue #501)

The end-to-end decks of [`sense-stage/`](sense-stage/README.md) (#60) and
[`sense-mismatch/`](sense-mismatch/README.md) (#81) start with `uic`, which
cancels the select-edge disturbance of the storage node, so their
"stored '1' level" is the level during the read rather than the pre-read
level a written cell has. This bench re-emits those five decks (the #60
default, its three current `C_RBL` variants and the #81 Monte Carlo cell
deck) byte-identical modulo comment lines, drops `uic` so the `.ic` levels
are held during the operating point and released (as `loaded-column/`
does), adds `vsn_*` storage-node measurements, and restates both
stored-level findings on the pre-read axis, each quoted next to the
committed `uic` run it replaces. Existing evidence is untouched and no
`spec/` file changes. See [`sense-opstart/README.md`](sense-opstart/README.md);
results in [`sense-opstart/results/`](sense-opstart/results/).

```bash
python3 -I sim/sense-opstart/gen_sense_opstart.py
python3 -I sim/sense-opstart/test_sense_opstart.py
```

## `column-periphery/` -- designed precharge/write-path slice versus ideal sources (issue #114)

Epic #24 items 2, 3 and 6. Earlier sense-path studies drove the column
with ideal sources; this one replaces the RBL precharge switch and the
write-bitline driver with a designed slice
([`design/column_periphery.sch`](../design/column_periphery.sch)) and
measures what that changes in the sense-stage bench: precharge settling,
written stored level, read `delta_V` and the sense decision, per corner.
Schematic-level: global corners only, the 5 process corners x {27, 125} C
restricted range at `VDD` = 1.8 V, one `tran` each, `klt sim`
`backend: batch`. An isolation-sizing addendum (issue #117) sweeps the
isolation-gate sizes, adds a reference-side matched precharge, and studies
the offset the isolation pair contributes with a small Monte Carlo. See
[`column-periphery/README.md`](column-periphery/README.md) for the slice,
the sizing rationale and the limits to read before citing; results live in
[`column-periphery/results/`](column-periphery/results/), two dated runs
(the originals, and the post-#244 layout re-run of issue #249). The CI
checks are [`test_column_periphery.py`](column-periphery/test_column_periphery.py)
and its design-side drift check
[`design/test_column_periphery.py`](../design/test_column_periphery.py);
a new run regenerates the decks with
[`gen_column_periphery.py`](column-periphery/gen_column_periphery.py) /
[`gen_isolation_study.py`](column-periphery/gen_isolation_study.py), runs
`klt sim` on the committed requests, then reduces with
[`analyze_column_periphery.py`](column-periphery/analyze_column_periphery.py)
/ [`analyze_isolation_study.py`](column-periphery/analyze_isolation_study.py).

```bash
python3 -I sim/column-periphery/gen_column_periphery.py
python3 -I sim/column-periphery/test_column_periphery.py
```

## `cold-start/` -- single-corner cold-start probe of the sense-stage deck (T1 item 9)

Not a study with recorded results: one committed `klt sim` **request**
([`request.json`](cold-start/request.json)) that runs the
[`sense-stage`](sense-stage/README.md) deck once, locally (`engine:
ngspice`, `backend: local`), at a single corner (tt, 125 C), with one
`.tran` and a large `.meas` block. It is hash-anchored by the analog T1
attestation ([`attest/item9.json`](../attest/item9.json), item 9,
"testbenches shipped"); it records no results in-tree, and the attestation
`--check` carries the committed outcome rather than re-running it. A
single-corner request like this is the one shape that legitimately runs
`--backend local`; it needs `ngspice` and the PDK pinned in
[`../docs/pdk-pin.md`](../docs/pdk-pin.md) enabled.

```bash
klt sim --backend local --format json sim/cold-start/request.json
```

## `refresh-replay/` -- phase_seq RTL strobes replayed in the refresh-op circuit (issue #128)

Exports the edges of one `phase_seq` REFRESH, converts them to PWL (explicit pin map, explicit latch-hold
adapter) and replays them over 5 corners x {27, 125} C in the `sim/refresh-op` circuit, next to the matched
analog baseline and two write-back negative controls. Result: the RTL waveform does **not** restore at
any of the 10 corners; failure preserved, contract unchanged. See [`refresh-replay/README.md`](refresh-replay/README.md).

## `refresh-op/` -- closed-loop row refresh operation, measured `t_row_refresh_op` (issue #110)

One transient per corner runs a full refresh of a row of the loaded 4-row
column with the provisional sense stage: precharge, RWL select, latch enable,
latch complement node drives WBL, WWL write-back pulse, release. Sweeps the
sense time and the write-back pulse width, finds the shortest pair that
restores the cell for stored '1' and '0' at the 10 PROPOSED restricted
corners, and appends a measured-`t_row_refresh_op` overhead record to
`refresh-overhead/results/`. See [`refresh-op/README.md`](refresh-op/README.md).

```bash
python3 -I sim/refresh-op/gen_refresh_op.py
python3 -I sim/refresh-op/test_refresh_op.py
```

## `refresh-reduction/` -- ways to bring 128-row refresh overhead under 50 % (issue #618)

A study on committed `refresh-op` data, with no new simulation: shorter row time, banked refresh and fewer
rows per bitline, on both refresh intervals. See [`refresh-reduction/README.md`](refresh-reduction/README.md).

```bash
python3 -I sim/refresh-reduction/test_study.py
```

## `write-disturb/` -- disturb of unselected and half-selected cells in the extracted 4x4 array (issue #98)

Epic #24 item 6. Ten instances of the committed **extracted** 4x4 array
([`layout/gain_cell_2t_array.extract.parasitics.spice`](../layout/gain_cell_2t_array.extract.parasitics.spice))
are driven with one wordline pulse (half-select, both data polarities) and
with 147 back-to-back writes (the most a 34 ns scheduler could issue in the
5.03 us ratified window), against no-toggle controls and a deliberately leaky
negative control, over the PROPOSED restricted range (tt/ss/ff/sf/fs at
27 C and 125 C, 1.8 V; one `klt sim` batch request). Disturb is reported as a
fraction of `delta_V` = 0.9 V and as equivalent retention loss; the ratified
spec and refresh bound are not touched. See
[`write-disturb/README.md`](write-disturb/README.md).

```bash
python3 -I sim/write-disturb/gen_write_disturb.py
python3 -I sim/write-disturb/test_write_disturb.py
```

## `refresh-energy/` -- ideal-driver array-boundary refresh energy and standby power of the extracted 4x4 array (issue #115)

Epic #24 item 6. Replays the #110 refresh operation (10 ns sense, 10 ns
write-back; no latch) on row 0 of the committed **extracted** 4x4 array with
one ideal source per array port, integrates every port's signed power, and
subtracts a matched idle control, for four data patterns at the 10 PROPOSED
restricted corners (two `klt sim` batch requests: the grid, and the same grid
at a 4x finer step for convergence). A partial cost under stated assumptions,
not complete refresh energy, not macro power and not an SRAM comparison. See
[`refresh-energy/README.md`](refresh-energy/README.md).

```bash
python3 -I sim/refresh-energy/gen_refresh_energy.py
python3 -I sim/refresh-energy/test_refresh_energy.py
```

## `bitcell-transient/` -- 2T-min bitcell write / read / hold transient (issue #27)

The **first circuit-level simulation of the ratified bitcell**: the two
studies above look at the cell one piece at a time (a DC operating point on
a single access device, then an analytic derivation on top of it), while
this one exercises the whole cell as a circuit in a single `.tran` --
writing a '1' and a '0', reading both, and timing the storage node's decay
-- across the same `tt`/`ss`/`ff`/`sf`/`fs` x `-40/27/125 °C` grid. The deck
`.include`s [`design/gain_cell_2t.spice`](../design/gain_cell_2t.spice)
verbatim rather than transcribing the devices, and loads `sn` with the
post-layout extracted `C_SN` from
[`layout/gain_cell_2t.extract.parasitics.json`](../layout/gain_cell_2t.extract.parasitics.json)
(issue #7, overridable with `--c-sn-ff`). See
[`bitcell-transient/README.md`](bitcell-transient/README.md) for the phase
timing, the `rbl` bias choice, the `.tran` settings and their convergence
check, the worst-case-corner call-out (`sf`/125 °C,
`t_ret_tran` = 2.3958e-05 s), the three corners where the assumed 0.9 V
sense margin turns out to be **unattainable** with a plain-1.8 V wordline,
and the cross-check against `retention/`'s analytic 5.50 µs; raw results are
in
[`bitcell-transient/results/bitcell_transient_results.csv`](bitcell-transient/results/bitcell_transient_results.csv).

Quick start (requires `ngspice` on `PATH`, the PDK pinned in
[`../docs/pdk-pin.md`](../docs/pdk-pin.md) enabled via `ciel`, and the
leakage results above already committed -- the hold window is seeded from
them):

```bash
python3 sim/bitcell-transient/run_bitcell_transient.py --check-env
python3 sim/bitcell-transient/run_bitcell_transient.py
```

This is the read-current / written-level / read-disturb evidence the array,
the sense amplifier and the write-margin decision in issue #24 each consume;
it does **not** re-ratify any retention number in
[`spec/retention-refresh-budget.md`](../spec/retention-refresh-budget.md),
which remains a separate, gated spec change.

## `pdk-closure-identity/` -- static PDK model-closure identity check (issue #338)

No simulator runs here: a committed checker resolves the model closure the
loaded-column requests actually load (from each request's own `models.lib`
entry point, per corner section) in two open_pdks trees and compares the
model content the decks instantiate -- order-independent per block name,
plus transitive parameter-consumption tracing. Its committed evidence
record establishes that open_pdks `c6d73a3` vs `f6eeac7` differ as files
(119 vs 141 closure files) but are identical in everything the eight
`lc_*.spice` decks instantiate (`sky130_fd_pr__nfet_01v8` and its feeding
parameters), which extends the PDK-revision exclusion in
[`spec/operating-range-decision-PROPOSED.md`](../spec/operating-range-decision-PROPOSED.md)
section 11 grid-wide on a static basis. Also records why
`environment.models_lib_sha256` must not be cited as PDK-revision evidence
(entry-point-only hash). See
[`pdk-closure-identity/README.md`](pdk-closure-identity/README.md).

```bash
python3 -I sim/pdk-closure-identity/check_closure_identity.py \
    --root-a ~/.volare --root-b ~/.ciel \
    --request sim/loaded-column/klt/request_*.json
python3 -I sim/pdk-closure-identity/test_check_closure_identity.py
```

## Stored evidence (issue #218)

New campaigns put raw outputs in the fleet artifact store instead of git: stage
them in the git-ignored `evidence-scratch/<bench>-<run-id>/`, then run
`python3 -I sim/store_evidence.py --bench <bench> --run-id <run-id>`. Only
`manifests/artifacts/<bench>-<run-id>.manifest.json` and a Markdown summary are
committed; see [`../manifests/artifacts/README.md`](../manifests/artifacts/README.md).
The writer fails closed (no byte-committing fallback), and CI checks the
manifests. The append-only rule above still governs files committed under
`results/`; this path only adds new, manifest-referenced evidence.
