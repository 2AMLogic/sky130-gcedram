# Row 2c latch decision at the cold-read `vwl_2p0` achieved levels (issue #534)

Operator ruling (2026-12-03, r24-gcedram-cold, option 1): **-40 C stays the
target; the cold read failures are design work.** This directory grades
proposed spec row 2c (correct-sign latch decision, full swing, within 5 ns of
enable, at the *achievable* stored level) for the write-wordline-boost variant
of the cold-read campaign
([`../../loaded-column/cold-read/README.md`](../../loaded-column/cold-read/README.md)).
**It ratifies nothing and adopts nothing.** `spec/` is unchanged by this
evidence, the -40 C target stays **not met** in the spec (row 2e is ungraded,
#507; the 2.0 V write-gate stress is unresolved), and the boost is not adopted.

## Verdict

Run `20261203T122309Z`: **row 2c passes in 30/30 groups, 1920/1920 cases** --
every (corner, temperature, age) group of the Q6 15-point grid x both ages,
every one of its 64 (selected row, stored pattern) cases, at the levels the
`vwl_2p0` campaign actually achieved. A stored '0' resolves positive from
|d_in| >= 74.2 mV in at most 0.315 ns; a stored '1' resolves negative from
|d_in| >= 341 mV in at most 0.117 ns; the full 0.9 V swing is reached in every
case (min |d_end| 1.58 V), and no stored '0' reads as '1' (negative control,
30/30). The window is 5 ns. [`results/grades_2c_20261203T122309Z.json`](results/grades_2c_20261203T122309Z.json)

## What was run

[`cold_latch.py`](cold_latch.py) renders, for each of the 15 Q6 points, one
`klt sim` deck ([`klt/latch_<corner>_<T>.spice`](klt/)) holding the 2 ages x 64
source cases of the committed cold-read run `20261203T100915Z` (variant
`vwl_2p0_grid`, write wordline 2.0 V) as 128 independent end-to-end instances.
Each instance is the **nominal sense-stage topology** -- a 4-row column plus the
`design/sense_latch.spice` latch, emitted by the shared helpers of
[`../gen_sense_stage.py`](../gen_sense_stage.py) (issue #456) -- with three
adaptations, each recorded on the instance:

| Input | Value | Source |
|---|---|---|
| storage-node initial levels | each instance's four nodes start at ITS source case's measured `v_sn_r<r>_preread_v` | `sim/loaded-column/cold-read/results/cold_read_results.csv`, run `20261203T100915Z`, variant `vwl_2p0_grid` |
| reference | the ONE committed centred reference 0.825097 V (`gen_sense_mismatch.centred_reference()`), through the same ideal precharge switch and matched dummy load | ASSUMPTION, NOT VALIDATED (issue #484) |
| start-up | the operating point, not `uic` | the #484 finding ([`../../sense-mismatch/README.md`](../../sense-mismatch/README.md), "Start-up") |

Everything else is the nominal deck's: 10 fF `C_RBL` (schematic, not
extracted) on `rbl` and on the reference, `VRBL` 0.9 V released 2 ns before the
select edge, 100 ps ideal edges, latch enable 10 ns after select, 40 ns stop,
1.8 V supply, global corners only (no mismatch). The storage-node initial
conditions are corner-specific, so a deck cannot span corners; each request is
one corner unit. An unreached `t_dec` is a recorded null (a 2c failure to
preserve), never a failed corner; none occurred.

Why not `uic`: with it, the read-wordline source start-up kicks every floating
storage node up by the gate coupling that the select edge then knocks down, so
the read sees the labelled level instead of the disturbed one (#484 measured
3.5x overstatement at ss/-40 C). The operating-point start reproduces the
committed 2a sense level; the cross-check is below.

Decision criterion, from [`../README.md`](../README.md) "Inputs" and
`analyze_sense_stage.resolves`: `d = V(rbl) - V(ref)` at full swing; stored
'1' negative, stored '0' positive; `|d_end| >= 0.9 V` and `0 < t_dec <= 5 ns`,
`t_dec` from the enable edge crossing 0.9 V to `|d|` crossing 0.9 V. The
grade is **derived from the raw `dend_v` / `tdec_s` columns** on every replay
(`test_cold_latch.py` edits a raw value and checks the verdict moves), never
read from a stored flag. Each state or group bound requires every measurement
it uses. A missing input, swing, time or bitline sample gives a null for its
dependent extrema. Row 2c still uses its own decision swing and time.

## Results (run `20261203T122309Z`)

Per group over its 64 cases. "Separation at enable" is `min V(rbl|0) - max
V(rbl|1)` at the enable instant **with the real latch loaded** -- row 2a's own
caveat is "re-run with the real sense cell loaded". "Drift" is the largest
|V(rbl) at enable - the source case's latch-free `v_rbl_sense_v`|.

| Corner | T (C) | Age | stored '0': min d_in, max t_dec | stored '1': signed d_in closest to zero, max t_dec | separation at enable (latch loaded) | max V(rbl) drift vs 2a | resolves | 2c |
|---|---:|---|---|---|---:|---:|---:|---|
| tt | -40 | fresh | +74.3 mV, 0.223 ns | -607.1 mV, 0.079 ns | 647.1 mV | 0.61 mV | 64/64 | pass |
| tt | -40 | refresh bound | +74.3 mV, 0.223 ns | -608.3 mV, 0.079 ns | 648.3 mV | 0.64 mV | 64/64 | pass |
| tt | 27 | fresh | +78.4 mV, 0.185 ns | -588.7 mV, 0.074 ns | 610.0 mV | 6.48 mV | 64/64 | pass |
| tt | 27 | refresh bound | +78.4 mV, 0.185 ns | -590.5 mV, 0.074 ns | 611.7 mV | 6.48 mV | 64/64 | pass |
| tt | 125 | fresh | +86.0 mV, 0.163 ns | -499.9 mV, 0.075 ns | 552.7 mV | 14.28 mV | 64/64 | pass |
| tt | 125 | refresh bound | +85.9 mV, 0.163 ns | -521.1 mV, 0.071 ns | 576.7 mV | 14.32 mV | 64/64 | pass |
| ss | -40 | fresh | +74.2 mV, 0.315 ns | -628.2 mV, 0.088 ns | 682.0 mV | 86.73 mV | 64/64 | pass |
| ss | -40 | refresh bound | +74.2 mV, 0.315 ns | -627.1 mV, 0.088 ns | 682.2 mV | 86.21 mV | 64/64 | pass |
| ss | 27 | fresh | +76.6 mV, 0.237 ns | -640.1 mV, 0.078 ns | 655.2 mV | 3.84 mV | 64/64 | pass |
| ss | 27 | refresh bound | +76.6 mV, 0.237 ns | -641.1 mV, 0.077 ns | 656.2 mV | 3.84 mV | 64/64 | pass |
| ss | 125 | fresh | +83.9 mV, 0.196 ns | -565.9 mV, 0.077 ns | 610.2 mV | 11.80 mV | 64/64 | pass |
| ss | 125 | refresh bound | +83.8 mV, 0.196 ns | -575.8 mV, 0.075 ns | 621.7 mV | 11.83 mV | 64/64 | pass |
| ff | -40 | fresh | +74.8 mV, 0.163 ns | -556.1 mV, 0.075 ns | 595.4 mV | 1.46 mV | 64/64 | pass |
| ff | -40 | refresh bound | +74.8 mV, 0.163 ns | -558.1 mV, 0.074 ns | 597.3 mV | 1.46 mV | 64/64 | pass |
| ff | 27 | fresh | +80.3 mV, 0.149 ns | -512.3 mV, 0.074 ns | 547.0 mV | 8.41 mV | 64/64 | pass |
| ff | 27 | refresh bound | +80.3 mV, 0.149 ns | -515.2 mV, 0.073 ns | 549.7 mV | 8.41 mV | 64/64 | pass |
| ff | 125 | fresh | +94.0 mV, 0.135 ns | -451.0 mV, 0.071 ns | 494.4 mV | 30.79 mV | 64/64 | pass |
| ff | 125 | refresh bound | +93.9 mV, 0.135 ns | -529.8 mV, 0.060 ns | 582.1 mV | 30.85 mV | 64/64 | pass |
| sf | -40 | fresh | +74.2 mV, 0.211 ns | -500.7 mV, 0.107 ns | 568.0 mV | 0.35 mV | 64/64 | pass |
| sf | -40 | refresh bound | +74.2 mV, 0.211 ns | -503.2 mV, 0.107 ns | 570.2 mV | 0.35 mV | 64/64 | pass |
| sf | 27 | fresh | +77.6 mV, 0.179 ns | -477.3 mV, 0.100 ns | 513.8 mV | 3.36 mV | 64/64 | pass |
| sf | 27 | refresh bound | +77.6 mV, 0.179 ns | -481.2 mV, 0.099 ns | 517.1 mV | 3.36 mV | 64/64 | pass |
| sf | 125 | fresh | +86.2 mV, 0.157 ns | -403.9 mV, 0.099 ns | 444.9 mV | 12.27 mV | 64/64 | pass |
| sf | 125 | refresh bound | +86.0 mV, 0.158 ns | -538.0 mV, 0.075 ns | 578.4 mV | 12.35 mV | 64/64 | pass |
| fs | -40 | fresh | +75.0 mV, 0.228 ns | -360.6 mV, 0.112 ns | 437.0 mV | 75.01 mV | 64/64 | pass |
| fs | -40 | refresh bound | +75.0 mV, 0.228 ns | -341.0 mV, 0.117 ns | 419.2 mV | 73.78 mV | 64/64 | pass |
| fs | 27 | fresh | +79.3 mV, 0.192 ns | -635.3 mV, 0.062 ns | 674.2 mV | 8.32 mV | 64/64 | pass |
| fs | 27 | refresh bound | +79.3 mV, 0.192 ns | -636.0 mV, 0.062 ns | 675.0 mV | 12.12 mV | 64/64 | pass |
| fs | 125 | fresh | +87.7 mV, 0.168 ns | -570.9 mV, 0.059 ns | 643.1 mV | 22.56 mV | 64/64 | pass |
| fs | 125 | refresh bound | +87.6 mV, 0.168 ns | -578.5 mV, 0.058 ns | 652.3 mV | 22.60 mV | 64/64 | pass |

Rows: [`results/latch_points.csv`](results/latch_points.csv) (1920 rows, one
per instance, each citing its source case's run, variant, pre-read levels and
sense level). Raw fleet reports:
`results/klt_report_latch_<corner>_<T>_<run>.json.gz`.

### What the table also shows

* **The latch-loaded column keeps a large separation at -40 C.** With the real
  latch's input gates on `rbl`, the smallest separation at the enable instant is
  419.2 mV (fs/-40 C at the refresh bound) against the 100 mV row-2a
  placeholder. The latch load slows the cold discharge by up to 86.7 mV
  (ss/-40 C, the strongest discharge); fs/-40 C at the refresh bound separates
  491 mV latch-free (the cold-read grades) and 419 mV loaded.
* **The stored-'0' side is the binding one, as for row 2e.** Its differential is
  set by the reference (74-94 mV), not by the read device, so the 2.0 V write
  wordline cannot widen it. At -40 C the stored '0' also takes the longest to
  decide (0.315 ns at ss/-40 C) -- still 16x inside the window.
* **The select edge disturbs the level actually read.** The selected row's
  storage node at the enable instant sits 184-353 mV below its pre-read level
  for a stored '1' (`vsn_en_v` in the CSV), which is why the deck does not start
  from `uic` and why row 2d's floor is on the pre-read level, not the read one.

## How it was run

* `klt sim --backend batch --wait-for-capacity 600 --batch-set klt/request_*.json`
  through a throwaway `uvx --from klayout-tools==0.9.0 klt` (the fleet runner is
  klt 0.9.0; this host's klt 0.10.1 is refused). Fifteen jobs, `c7i.4xlarge`
  spot, 19.5-42.9 s per unit, 1.85 GB peak RSS each, submitted 12:23:09 UTC and
  all terminal by 12:28:57 UTC on 2026-12-03 (the run id is the first submit).
  Job ids: tt/-40 `klt-sim-3493f182587e`, tt/27 `klt-sim-febcbf58b5d5`, tt/125
  `klt-sim-d27054a3300b`, ss/-40 `klt-sim-b30b7ced8407`, ss/27
  `klt-sim-232a9e7bebc2`, ss/125 `klt-sim-c6d8aaa8c978`, ff/-40
  `klt-sim-59c9aaddb9d4`, ff/27 `klt-sim-e555317d0c16`, ff/125
  `klt-sim-27b05f347e12`, sf/-40 `klt-sim-ff225ab7f622`, sf/27
  `klt-sim-188d8d5b1356`, sf/125 `klt-sim-abff161434d8`, fs/-40
  `klt-sim-7e6019299d91`, fs/27 `klt-sim-d233c37a9022`, fs/125
  `klt-sim-c0db21fb06c9`.
* Fleet worker ngspice-47, worker PDK stamp `open_pdks f6eeac7...` with
  `pdk_stamp_comparison: match` on every unit (`cold_latch.validate_report`
  refuses a report without it), deck SHA-256 bound to every report.
* One local single-unit debug probe (fs/-40 C, `--backend local`, 16.4 s)
  checked the deck before submission; it is not recorded as evidence and agrees
  with the fleet's fs/-40 C numbers.

## Reproduce

```bash
python3 -I sim/sense-stage/cold-latch/cold_latch.py gen          # rewrites klt/ (committed, checked by the test)
out=$(mktemp -d)
python3 -I sim/sense-stage/cold-latch/cold_latch.py reduce --results-dir "$out" --run-id 20261203T122309Z \
    sim/sense-stage/cold-latch/results/klt_report_latch_*_20261203T122309Z.json.gz
python3 -I sim/sense-stage/cold-latch/cold_latch.py summarize --results-dir "$out" --run-id 20261203T122309Z
cmp sim/sense-stage/cold-latch/results/grades_2c_20261203T122309Z.json "$out/grades_2c_20261203T122309Z.json"
python3 -I sim/sense-stage/cold-latch/test_cold_latch.py           # stdlib only
```

To run new simulations, regenerate the requests with `cold_latch.py gen` and
submit them as above; name a new run by its first-submit instant and never
edit the committed results (`sim/check_append_only.py`).

## What is NOT established

* **Row 2e is not graded here** (#507 owns it, blocked on #485): no mismatch,
  no offset sigma, `offset_yield_validated` stays false. The latch's
  input-referred offset is the subject of `sim/sense-mismatch/`.
* **The 2.0 V write-wordline boost is not adopted.** The measured gate bias
  exceeds the 1.95 V model range. The paired terminal samples and rail cost are in
  [`../../loaded-column/cold-read/COLD_READ_FINDING.md`](../../loaded-column/cold-read/COLD_READ_FINDING.md).
* **Schematic load only.** 10 fF assumed `C_RBL`, ideal drivers, ideal
  precharge, ideal matched dummy reference load; the real column-periphery
  block is cross-referenced in `sim/column-periphery/`. No extracted-load
  evidence (#397 keeps the two apart); row 6a remains ungraded.
* **Latch sizes are first pass**; its input-referred offset per corner, -40 C
  included, is #484's (`sim/sense-mismatch/`), and the sense-stage premise
  record governs.
* **The reference is an ASSUMPTION** (0.825097 V, NOT VALIDATED).
