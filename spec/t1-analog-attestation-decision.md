# T1 analog attestation: items 1, 2, 9, 10 attested (issues #192, #229)

**Evidence record, not a spec change.** It changes no ratified value and
relaxes no ratified spec. It records how the analog partition's T1 checklist
items 2, 9 and 10 are graded `met`, why item 1 is not, and how each is
re-attested. `t1_met_count` goes from 3 to **6** (analog items 2, 3, 4, 9, 10,
11); the digital partition is unchanged (all unmet).

Tool: klayout-tools 0.8.0, the pin in `.github/workflows/signoff.yml`. This
change does not touch that pin or any `layout/*.result.json`.

When a PR changes files hashed by a T1 envelope, follow the
[fleet re-attestation rule](https://github.com/2AMLogic/2am/issues/9390).
Regenerate the envelope with the pinned klt in a separate commit in the same
PR, and record the affected files and the old and new hashes in the PR body.

## What is attested

| Item | Inventory / envelope | Binds | Re-attest |
|---|---|---|---|
| 2 Layout | `attest/item2.envelope.json`, written by `attest/make_item2_envelope.py` (klt has no producer for item 2) | `layout/gain_cell_2t.gds`, `layout/gain_cell_2t_array.gds`, `layout/generate.sh`, `layout/generate_array.sh`, `layout/generation_toolchain.py` through `provenance.input.paths` | Re-run the script; the manifest pin is the combined digest, so editing any member makes the row stale |
| 9 Testbenches | `attest/item9.json` -> `attest/item9.envelope.json` | every committed ngspice deck and `klt sim` request under `sim/` (benches, not recorded results), plus the new `sim/cold-start/request.json`; PDK `sky130A` at open_pdks `f6eeac7` (`docs/pdk-pin.md`), klt 0.8.0, ngspice 46 | **Locally** (needs ngspice and the pinned PDK): `klt signoff --attest 9 --inventory attest/item9.json -o attest/item9.envelope.json` |
| 10 Repo hygiene | `attest/item10.json` -> `attest/item10.envelope.json` | `README.md`, `LICENSE`, `spec/README.md`, `docs/pdk-pin.md`, both workflows; every command the shared evidence runner executes (each tracked `test_*.py` suite outside `.loom/`, `.claude/` and `.agents/`, plus its standalone checks), discovered at run time by `scripts/run_evidence_checks.py` and kept complete against that discovery by `scripts/tests/test_item10_inventory.py` (issue #414); and the `klt drc/lvs --check` commands of `signoff.yml` | `klt signoff --attest 10 --inventory attest/item10.json -o attest/item10.envelope.json`; CI re-runs `--check` |

Item 9's cold start is **one single-corner request** (tt, 125 C) over the
sense-stage deck, run with `klt sim --backend local`, about 40 s. Every other
committed request is a multi-corner grid that belongs on the batch fleet; none
is reused. The cold start is marked `local_only`, so `--check` on a runner
without ngspice skips it and carries the committed outcome. CI therefore
cannot catch a broken cold start; it does catch an edited inventory or an
edited inventoried file, through the manifest hash pin and the envelope check.
Re-attest item 9 locally whenever a bench or the PDK pin changes. No ngspice,
xschem or PDK is installed in CI.

## Item 1 attested (issue #229; was a named gap in #192)

Item 1 (Design sources) is attested by `attest/item1.json` ->
`attest/item1.envelope.json`, pinned as `1.analog`. The freshness chain has two
legs, both declared in the inventory:

- schematic -> raw: `klt netlist design/<cell>.sch -o design/<cell>.raw.spice
  --check` (committed `design/<cell>.raw.spice`, repo-relative `sch_path`).
  `local_only`: it needs xschem >= 3.4.5, which the CI runner lacks, so CI
  carries the committed outcome; workers (xschem 3.4.7) run it for real.
- raw -> normalized: `python3 -I design/normalize_netlist.py --check RAW NORM`,
  a pure function of the committed files that also verifies the header's
  schematic sha256. Runs in CI.

`design/regen_netlist.sh` now goes through `klt netlist` (no raw `xschem`),
and `--check` runs both legs. The committed normalized netlists are
byte-identical to before. The earlier note that 3.4.4 refuses `--check`
no longer applies on workers (3.4.7). Gap to know: klt 0.8.0 pins only the
inventory hash for item 1, so an edited source is caught by `--check`
(CI and `regen_netlist.sh --check`), not by the manifest pin alone.

## Negative controls (scratch, not committed)

Run against the committed envelopes with klt 0.8.0:

- Item 2: appended a line to `layout/generate.sh`. `klt signoff --manifest
  block-manifest.json --check block-manifest.signoff.json` exits **3**
  (`drifted`); the row grades `unmet`, `reason: stale_evidence`.
- Item 10: appended a blank line to `README.md`. `klt signoff --attest 10
  --inventory attest/item10.json --check attest/item10.envelope.json` exits
  **3**.

Both files were restored with `git checkout`; nothing from the controls is
committed.

## Addendum: item 10 also graded for the digital partition (issue #235)

**Evidence record, not a spec change.** `block-manifest.json` now cites the same
`attest/item10.envelope.json` for `10.digital`, so `t1_met_count` goes from 6 to
**7** (digital item 10 `met`; every other digital row stays unmet). klt 0.8.0
is unchanged, no `KLT_REV`/workflow pin bump, nothing under `sim/` touched.

- `attest/item10.json` additionally inventories, by content hash only,
  `.github/workflows/digital-regressions.yml`,
  `digital/ci/run_digital_regressions.sh` and `digital/ci/README.md`.
- The ~17 min digital regression is **not** a graded command: it needs a
  source-built Icarus Verilog, and `evidence-checks.yml` has no such toolchain.
  `README.md` documents the reproduce steps instead.
- Negative control: appending a line to `digital/ci/README.md` makes
  `klt signoff --attest 10 --inventory attest/item10.json --check
  attest/item10.envelope.json` exit **3**. `--manifest ... --check` still exits
  0 in that case, because the manifest pin covers the inventory file, not the
  inventoried files; the envelope `--check` in `signoff.yml` is what catches it.

## Addendum: item 1 negative control (issue #229)

Edited `W=0.42` to `W=0.43` on `M_WR` in `design/gain_cell_2t.sch` (scratch,
reverted): `design/regen_netlist.sh --check` exits **1** with the raw netlist
stale and the normalized header sha256 stale; the other two cells stay OK.
Hand-editing a normalized `.spice` fails `normalize_netlist.py --check`
(`design/test_normalize_netlist.py`). Graded with klt 0.8.0: `t1_met_count`
8 -> 9, `1.analog` `met`.

## Addendum: re-attested on klayout-tools 0.9.1 (issue #275)

**Evidence record, not a spec change.** It changes no ratified value and
relaxes no ratified spec. `t1_met_count` stays **9** and every row keeps the
status it had; `tier` stays `null`. What moved is the tool pin:
`.github/workflows/signoff.yml` `KLT_VERSION` 0.8.0 -> **0.9.1**, so all four
envelopes were re-produced with 0.9.1 and the committed DRC/LVS/ERC reports
regenerated (the 0.9.1 deck is a different deck, see layout/README.md
"DRC/LVS/ERC under klt 0.9.1"). Everything above that names klt 0.8.0 describes
the state before this addendum.

Three consequences worth recording, because each changed a committed hash
without any verdict changing:

- **Item 1's envelope now binds 12 inputs, not 1.** Under 0.8.0,
  `attest/item1.envelope.json`'s `provenance.input` was the single inventory
  file (`path` + its hash). 0.9.1 records `provenance.input.paths` -- the
  inventory plus all 11 inventoried design sources -- and a combined digest,
  the same shape item 2 already used. The manifest's `1.analog` pin therefore
  moved from the inventory's own hash to that combined digest
  (`sha256:6689b74e...` -> `sha256:82e8b890...`). A strictly stronger binding:
  editing any inventoried design source now makes the row stale, where before
  only editing the inventory did. 17/17 checks pass, including the three
  `klt netlist --check` schematic -> raw legs (xschem 3.4.7 on the worker).
- **Item 9's recorded tool pins now read `klt 0.9.1`, `ngspice 47`.** The
  cold start (one single-corner `klt sim --backend local`) was re-run for this
  re-attestation on a worker carrying ngspice-47, and the inventory records the
  environment the attestation actually ran in, so the declared value moved with
  it (`ngspice --version` is a recorded provenance stamp in this repo, not a
  pinned value -- `sim/_evidence_common.ngspice_version()`; only the PDK is
  pinned). 61/61 checks pass. The older `sim/` result rows stamped `ngspice-46`
  are untouched append-only evidence; this is an attestation that the benches
  are committed and the cold start runs, not a measurement.
- **Item 9 (digital)'s envelope was produced by a dev build and no longer is.**
  It recorded `klt_version 0.9.2.dev715+ge8f2899984e7`, which satisfies no
  release pin. Re-attesting on 0.9.1 replaced it; the 14-step cold start
  (`digital/ci/run_digital_regressions.sh`, ~17 min, iverilog v13_0) was re-run
  and reports `overall: PASS`, 37/37 checks.

Item 10's envelope was re-produced for the ordinary reason: its inventory pins
`.github/workflows/signoff.yml` by content hash, and that file changed. 39/39
checks pass.

`block-manifest.json`'s `9.analog` and `9.digital` pins moved with their
regenerated envelopes; `3.analog`, `4.analog`, `10.*` and `11.analog` did not,
because those pins are the *input* hashes (the two GDS streams and the item 10
inventory), none of which changed.

Verified end to end on this worker with the pinned release, as the `signoff`
job runs it -- `klt --version` = `klt 0.9.1`, the four `klt drc/lvs --check`
freshness checks, all four envelope `--check`s, and the manifest re-grade
diffed against the committed record -- under both `klayout==0.30.12` (the
`generation-toolchain.json` pin) and `klayout==0.30.13` (what
`uv tool install "klayout-tools==0.9.1"` resolves to in CI today). Green in
both. A `klayout` version that differs from the report's is reported by
`--check` as a non-fatal `[DRIFT]` note, not a `[DRIFTED]` failure, which is
why the committed reports' `0.30.12` stamp does not fail the job.

Gap to know (filed as klayout-tools #5628): `klt signoff --attest` runs the
commands an inventory declares with its own venv `bin` removed from `PATH`, so
a declared `klt drc --check ...` audit resolves to whatever other `klt` is on
`PATH` rather than the attesting one. Re-attest with a symlink to the pinned
`klt` in a directory that is not the tool venv's `bin`, prepended to `PATH`
(recipe in layout/README.md).

## Addendum: item 10 grades the evidence runner's whole command list (issue #414)

**Evidence record, not a spec change.** `attest/item10.json` had drifted from
the checks CI runs: the shared runner `scripts/run_evidence_checks.py`
(issue #277, PR #413) executed five suites the inventory did not list, the same
omission #343 had fixed by hand at two entries. Since #413 nothing in the repo
enumerates the command list, so the comparison is now a discovered suite,
`scripts/tests/test_item10_inventory.py`: it imports the runner's discovery and
command-building code, enumerates the same list without executing it, and fails
naming any command the inventory is missing, no longer runs, duplicates, or
grades with different arguments. It runs through the same discovery as every
other suite (`evidence-checks.yml` and `npm test`), and it is itself a graded
item-10 command.

- The inventory gains the five omitted suites, the completeness suite and the
  evidence-runner fixture suite (`test_run_evidence_checks.py`, issue #415,
  which landed on `main` while this was in review); at landing (2026-11-23)
  that is 40 `python3 -I` commands plus the 4 `klt drc/lvs --check` commands,
  55/55 checks pass under the pinned klt 0.9.2, and the `hygiene` list is
  unchanged. The klt pex bitcell/array suite
  (`sim/pex_bitcell_array/test_pex_bitcell_array.py`) reached `main` afterwards,
  in #403, and was inventoried in #433, giving 41 `python3 -I` commands and
  56/56 checks; the sense-latch `klt drc/lvs --check` commands then raised the
  current count to 58/58. #425 re-attested the envelope after its
  `spec/README.md` change.
- `block-manifest.json`'s `10.analog` and `10.digital` pins moved to the new
  inventory hash and `block-manifest.signoff.json` was regenerated; both item-10
  rows stay `met` and `t1_met_count` stays 9.
- Cost to know: a newly committed `test_*.py` suite is graded by item 10 only
  once it has an `attest/item10.json` entry and a regenerated envelope. Until
  then the completeness suite, CI-blocking through the runner, fails.

## Addendum: layout revision index for the routed controller (issue #642)

**Evidence record, not a spec change.** No ratified value changes and no T1
row changes status: `t1_met_count` stays 14 of 22 under klt 0.9.2.

- `digital/control-integration/pnr/gc_ctrl_top.layout-revisions.json` records
  which routed layout revision the digital evidence is about, by path, SHA-256
  and size. The selected revision is the tracked GDS, DEF and Verilog; nothing
  is stored. The item 2 declared check (`check_pnr_report.py`) now hashes the
  selected outputs, where it used to test only that a file existed. For a
  stored output it also requires custody (next point), so item 2 cannot be
  re-attested without it. Its command line is unchanged, so
  `attest/item2.digital.json` and its envelope are unchanged. The broker-free
  form, `check_pnr_report.py --offline`, is not item 2 evidence.
- For a layout revision held in the artifact store, a committed manifest entry
  counts as a committed output for a T1 item only after a broker-backed
  `klt artifact verify MANIFEST` reports `ok` for that name and digest
  (`layout_revision.py custody`). Digest agreement, regeneration and public
  distribution are separate checks.
- Item 10: the inventory gains `test_layout_revision.py`, and the hashed
  `.github/workflows/signoff.yml` changed. The envelope was regenerated with
  klt 0.9.2 (68/68 checks, was 67/67), the `10.analog` and `10.digital` pins
  moved from `sha256:620741cc...9346` to `sha256:9fab020d...9126`, and
  `block-manifest.signoff.json` was regenerated. Both item-10 rows stay `met`.
- Limit: GitHub-hosted `signoff` cannot read a stored file. It skips a step
  only when that step reads one: digital DRC, ERC and item 10 for a stored
  GDS, digital LVS for a stored GDS or Verilog. It always re-grades the
  block. For a stored GDS the comparison takes the verdict of row `2.digital`
  and the `input_verified` flags of that digest from the committed record,
  which `layout_revision.py check` binds to the envelope and the selected
  digest, and requires everything else to match. The skipped steps and the
  exact re-grade run on a store-connected worker with
  [`replay_selected_revision.sh`](../digital/control-integration/pnr/replay_selected_revision.sh).
  That path is covered by fixtures only; no stored revision exists.
