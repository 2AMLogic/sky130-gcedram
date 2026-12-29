# Cold-corner stored-level failure: attribution and remedy comparison (issue #47)

Epic #24 phase 3. This gate sits between Phase 2 (the loaded-column
characterization in [`../README.md`](../README.md), issue #45) and any
sense-amplifier work. Phase 2 found that at `fs / -40 C` the stored '1' is
only ~0.864 V, the worst-case column separation is 0.017-0.018 V, and the
0.1 V `rbl` droop is never reached in 32 of 128 stored-'1' points. `ss / -40 C`
is marginal. This directory reproduces that failure, attributes it, compares
remedies, and proposes a next design contract.

**What this is not:** it does not implement a sense amplifier or validate
offset or yield, and it does not change or ratify any spec value. All
Phase 2 evidence (`../results/`) is unchanged; this directory only adds
files. Every failing variant and both negative controls are kept in the
evidence.

## Files

| File | Role |
|---|---|
| [`variants.py`](variants.py) | Declared variant set. Each variant is the Phase 2 baseline with one named knob changed, plus its scope (which points it runs at). The pass criteria are defined here. |
| [`tb_cold_variant.spice.tmpl`](tb_cold_variant.spice.tmpl) | The Phase 2 deck with the knobs exposed (`VWL`, `TWPULSE`, `VRWL_SEL`, `C_RBL`, device cards, and the attribution-only `FORCE/VSN1` mode) |
| [`run_variants.py`](run_variants.py) | Variant runner. It imports the Phase 2 runner's waveform reader and `measure()` unchanged and adds `v_sn_sel_sense_v` (selected `sn` at the sense instant). |
| [`extract_vth.py`](extract_vth.py) | Constant-current Vth of `nfet_01v8` / `nfet_01v8_lvt` at the bitcell W/L, all 15 points, at Vsb = 0 and 0.9 V |
| [`analyze_variants.py`](analyze_variants.py) | Coverage/provenance, reproduction check, per-point PASS/FAIL, negative-control check, gates, summary JSON + pass/fail CSV |
| [`test_variants.py`](test_variants.py) | Tests: coverage/provenance/knob drift, criteria, reproduction tolerance, negative controls, impossible threshold (synthetic and committed data), the staged fleet-evidence registration and campaign qualification |
| [`verify_worker_probes.py`](verify_worker_probes.py) | Verifies the three fleet worker probes against the committed local preflight (issue #301) and writes their receipt |
| [`record_fleet_campaign.py`](record_fleet_campaign.py) | Reduces a complete returned fleet campaign (issue #301), qualifies the generation and writes its receipt |
| [`submit_fleet_campaign.py`](submit_fleet_campaign.py) | Submits the fleet campaign one request at a time (issue #301), resumably, cancelling every job a refused submit leaves queued |
| `results/phase2_reproduction.csv` | Append-only. The **unchanged** Phase 2 runner re-run at fs and ss, -40 C, both ages (256 points) |
| `results/variant_results.csv` | Append-only. Run `20261005T135553Z` holds the harness baseline, the attribution variants and the negative control (3456 points). Run `20261005T141748Z` holds the remedies (6720 points). |
| `results/vth_results.csv` | Append-only. Device Vth (60 rows) |
| `results/summary_20261005T145658Z.json`, `results/pass_fail_20261005T145658Z.csv` | Machine-readable analysis of all of the above, including Phase 2 re-evaluated against the same criteria as pseudo-variant `phase2_baseline` |

## Provenance

* **Source and models**: the bitcell device cards are parsed from
  [`design/gain_cell_2t.spice`](../../../design/gain_cell_2t.spice), and
  connectivity comes from `layout/array_topology.py`, both through the Phase 2
  runner. The storage-node capacitance is the extracted 0.605354 fF. The
  models are the shipped sky130 combined ngspice library at open_pdks
  `c6d73a35f524070e85faff4a6a9eef49553ebc2b` (`sky130A`), with no edits. The
  only other flavour used is the PDK's own `sky130_fd_pr__nfet_01v8_lvt`.
* **Tool**: ngspice-46 and Python 3 stdlib. Every row is stamped with
  `run_id`, `timestamp_utc`, `repo_git_sha`, `pdk_open_pdks_commit` and
  `ngspice_version`. Variant rows also carry `variant_sha` (a hash of the full
  knob set and scope), `template_sha`, `changed_knobs` and every knob value.
  `repo_git_sha` is `2b7fee1` (the branch base) on every row. The harness
  that produced the rows is committed on this branch. `run_variants.py` and
  the template have not changed since those runs (`template_sha`
  `f47cd6ea234b0a61`). The analyzer rejects any row whose `variant_sha` does
  not match the current definition, so a knob edit after a run cannot pass
  silently.
* **Load and timing**: identical to Phase 2 unless a variant names the knob:
  `C_RBL` = 10 fF (assumed, not extracted), `t_sense` = 10 ns after the
  select edge, 0.1 V latency droop, 20 ns write pulse, fresh read at 110 ns,
  aged read at row 0 write end + 5.029945 us (the ratified refresh bound,
  [`spec/retention-refresh-budget.md`](../../../spec/retention-refresh-budget.md)
  section 7). Each point covers 4 selected rows x 16 stored patterns, so
  every row sees both stored values under all 8 other-row patterns.
* **Run cost**: the reproduction took ~7.5 min with 8 jobs. The attribution
  run took ~22 min with 8 jobs, and the remedies took ~38 min with 14 jobs.
  All ran on a shared 18-core host at load ~30. There were 0
  `sim_failed` points in any run.

### Pass criteria (study ASSUMPTIONS, not spec values)

Each (variant, corner, temperature, age) point is evaluated over all 64
cases. A point PASSES only if all four of these hold:

1. **separation**: column-wide worst-case signed separation
   `min V(rbl | 0) - max V(rbl | 1)` at `t_sense` is >= `SEP_MIN_V` = 0.1 V.
   The sign convention is Phase 2's (positive means a '1' discharged `rbl`
   further).
2. **latency**: every stored-'1' case reaches the 0.1 V droop no later than
   `t_sense`.
3. **read disturb**: |read disturb| on the selected `sn` and the worst
   unselected `sn` is <= `DISTURB_MAX_V` = 0.1 V.
4. **complete**: 64/64 cases were simulated.

0.1 V is a placeholder until a sense circuit has an offset budget. All raw
values are in the CSV/JSON, so a different threshold can be re-applied
without re-simulating.

## Reproduce

```bash
python3 sim/loaded-column/cold-corner/run_variants.py --check-env
# 1. Phase 2 failure, with the UNCHANGED Phase 2 runner
python3 sim/loaded-column/run_loaded_column.py --corners fs ss --temps-c -40 \
    --results-csv sim/loaded-column/cold-corner/results/phase2_reproduction.csv
# 2. attribution + harness baseline + negative control (cold points)
python3 sim/loaded-column/cold-corner/run_variants.py --variants $(python3 sim/loaded-column/cold-corner/run_variants.py --list | awk '$1 !~ /^rem_/ {print $1}')
# 3. remedies (full 15-point grid, both ages; rem_rd_lvt fresh-only)
python3 sim/loaded-column/cold-corner/run_variants.py --variants rem_vwl_2p0 rem_rwl_m0p2 rem_wr_lvt rem_rd_lvt
# 4. device thresholds
python3 sim/loaded-column/cold-corner/extract_vth.py
# analysis, gates, tests
python3 sim/loaded-column/cold-corner/analyze_variants.py                       # exit 0
python3 sim/loaded-column/cold-corner/analyze_variants.py --no-summary --require-pass rem_vwl_2p0 rem_rwl_m0p2   # exit 0
python3 sim/loaded-column/cold-corner/analyze_variants.py --no-summary --require-pass phase2_baseline           # exit 2 (fs/-40 C fails)
python3 sim/loaded-column/cold-corner/analyze_variants.py --no-summary --min-separation-v 50                    # exit 2 (impossible)
python3 sim/loaded-column/cold-corner/test_variants.py
```

Analyzer exit codes:

* **0**: coverage, provenance, reproduction and negative-control checks all pass.
* **1**: a point is missing or duplicated, provenance is missing, a
  `variant_sha` has drifted, the reproduction check fails, or a negative
  control passes.
* **2**: a requested gate (`--min-separation-v`, `--require-pass`) is not met.

Failing engineering points are reported, and they do not by themselves
change the exit code.

## 1. Reproduction of the Phase 2 failure

* **Unchanged Phase 2 runner**: all 256 fs/ss -40 C points (both ages, every
  row and pattern) are **bit-identical** to the committed run
  `20261005T102906Z` in every measured field.
* **Variant harness baseline**: the same 256 points re-rendered through
  `tb_cold_variant.spice.tmpl` match Phase 2 to within one unit in the last
  written digit (worst relative difference 7.3e-7). 104/256 rows are
  bit-identical. The remaining rows differ only by rounding from
  equal-valued parameter expressions. The analyzer enforces a relative
  tolerance of 2e-6, and a 1e-4 change fails it (tested).
* **Re-evaluated against the criteria above**: Phase 2 passes **28/30**
  points. **fs/-40 C fails at both ages** on separation (0.018 / 0.017 V)
  and latency (32 stored-'1' cases never reach the droop). ss/-40 C passes,
  but only just: separation is 0.121 / 0.113 V (fresh / aged) against the
  0.1 V criterion, and the slowest latency is 7.9 / 8.6 ns against
  `t_sense` = 10 ns.

## 2. Attribution: what limits the cold point

### 2a. The stored-'1' level chain at fs/-40 C (baseline)

These are minimums over the 32 stored-'1' cases.

| Stage | fs/-40 C | ss/-40 C | Mechanism |
|---|---:|---:|---|
| Write-wordline high level | 1.800 V | 1.800 V | Phase 2 write drive |
| `sn` at the start of the wordline fall | 1.011 V | 1.041 V | `M_WR` is a source follower and cuts off near `VWL - Vth(Vsb ~ sn)`. Vth(Vsb = 0.9 V) is 1.001 / 0.969 V (`vth_results.csv`). |
| `sn` after the wordline fall | 0.864 V | 0.896 V | Wordline feedthrough and channel-charge injection: -0.147 / -0.145 V |
| `sn` before the read at the refresh bound | 0.860 V | 0.893 V | Hold leakage at -40 C is negligible (-0.004 V) |
| `sn` at the sense instant | 0.714 V | 0.736 V | The read wordline falls 1.8 -> 0 V and couples `sn` down through `M_RD`: -0.150 / -0.160 V |
| Read-device Vth (Vsb = 0) | 0.862 V | 0.823 V | `vth_results.csv` |
| **Read Vgs - Vth at sense** | **-0.148 V** | **-0.087 V** | Subthreshold read, so `rbl` moves ~0.02 V in 10 ns |

### 2b. One-assumption-at-a-time sweeps

All cases are fresh, all 4 rows x 16 patterns per point. Stored '1' is the
pre-read and at-sense minimum. Source: `summary_20261005T145658Z.json`.

| Variant | Changed knob | fs/-40 sep (V) | fs/-40 stored '1' pre-read / at sense (V) | fs/-40 max latency | ss/-40 sep (V) | ss/-40 max latency | PASS fs / ss |
|---|---|---:|---:|---:|---:|---:|---|
| `baseline` | (none) | 0.018 | 0.864 / 0.714 | not reached (32/32) | 0.121 | 7.92 ns | FAIL / PASS |
| `attr_vwl_2p0` | write WL 2.0 V | 0.431 | 1.024 / 0.830 | 1.49 ns | 0.679 | 0.54 ns | PASS / PASS |
| `attr_vwl_2p2` | write WL 2.2 V | 0.658 | 1.184 / 0.930 | 0.24 ns | 0.647 | 0.17 ns | PASS / PASS |
| `attr_vwl_2p4` | write WL 2.4 V | 0.612 | 1.344 / 1.061 | 0.13 ns | 0.586 | 0.12 ns | PASS / PASS |
| `attr_twpulse_40n` | write pulse 40 ns | 0.030 | 0.881 / 0.730 | not reached (32/32) | 0.165 | 5.50 ns | FAIL / PASS |
| `attr_twpulse_100n` | write pulse 100 ns | 0.054 | 0.904 / 0.749 | 19.74 ns | 0.233 | 3.59 ns | FAIL / PASS |
| `attr_wr_lvt` | `M_WR` low-Vt | 0.206 | 0.977 / 0.798 | 4.11 ns | 0.540 | 1.05 ns | PASS / PASS |
| `attr_rd_w_0p84` | `M_RD` W 0.84 um | 0.029 | 0.887 / 0.647 | not reached (32/32) | 0.128 | 7.10 ns | FAIL / PASS |
| `attr_rd_w_1p68` | `M_RD` W 1.68 um | 0.012 | 0.912 / 0.576 | not reached (32/32) | 0.046 | not reached (32/32) | FAIL / FAIL |
| `attr_rd_lvt` | `M_RD` low-Vt | 0.103 | 0.858 / 0.695 | 9.61 ns | 0.395 | 1.68 ns | PASS / PASS |
| `attr_rwl_m0p2` | selected RWL -0.2 V | 0.872 | 0.864 / 0.615 | 0.44 ns | 0.863 | 0.24 ns | PASS / PASS |
| `attr_rwl_m0p4` | selected RWL -0.4 V | 1.015 | 0.864 / 0.534 | 0.12 ns | 0.989 | 0.12 ns | PASS / PASS |
| `attr_crbl_5f` | `C_RBL` 5 fF | 0.032 | 0.864 / 0.713 | not reached (32/32) | 0.194 | 4.44 ns | FAIL / PASS |
| `attr_crbl_20f` | `C_RBL` 20 fF | 0.010 | 0.864 / 0.714 | not reached (32/32) | 0.070 | 14.87 ns | FAIL / FAIL |
| `attr_crbl_40f` | `C_RBL` 40 fF | 0.005 | 0.864 / 0.715 | not reached (32/32) | 0.038 | not reached (32/32) | FAIL / FAIL |
| `attr_tsense_5n` | `t_sense` 5 ns | 0.009 | 0.864 / 0.715 | not reached (32/32) | 0.065 | 7.92 ns | FAIL / FAIL |
| `attr_tsense_15n` | `t_sense` 15 ns | 0.027 | 0.864 / 0.713 | not reached (32/32) | 0.170 | 7.92 ns | FAIL / PASS |
| `attr_tsense_19n` | `t_sense` 19 ns | 0.034 | 0.864 / 0.713 | not reached (32/32) | 0.204 | 7.92 ns | FAIL / PASS |

Read-path transfer with the write bypassed: each `sn` is initialised to
`VSN1` for a '1' or 0 V for a '0', and the read is otherwise identical.

| Forced stored '1' | 0.8 V | 0.9 V | 1.0 V | 1.1 V | 1.2 V | 1.4 V | 1.8 V |
|---|---:|---:|---:|---:|---:|---:|---:|
| fs/-40 sep (V) | 0.003 | 0.048 | 0.323 | 0.677 | 0.655 | 0.590 | 0.386 |
| ss/-40 sep (V) | 0.011 | 0.130 | 0.512 | 0.672 | 0.652 | 0.576 | 0.366 |
| fs/-40 latency | not reached | not reached | 2.28 ns | 0.51 ns | 0.22 ns | 0.12 ns | 0.09 ns |

### 2c. Attribution result

* **Limiting mechanism.** The read device does not get enough gate
  overdrive at the slow-NMOS cold corner. Two effects lower the written
  '1':
  * `M_WR`'s body-effected threshold (Vth(Vsb = 0.9 V) = 1.00 V at fs/-40 C)
    stops the charge at ~1.01 V.
  * Wordline feedthrough then takes another ~0.15 V.

  The falling read wordline couples another ~0.15 V out of `sn` during the
  read. The read device is then ~0.15 V **below** its own threshold at the
  sense instant. ss/-40 C is the same mechanism with ~0.09 V less deficit.
* **The cold point needs a stored '1' of about 0.92-1.0 V.** In the forced
  transfer, separation crosses 0.1 V between 0.9 V (0.048 V) and 1.0 V
  (0.323 V), about 0.92 V by linear interpolation. The latency criterion is
  met at 1.0 V but not at 0.9 V. The Phase 2 write delivers 0.864 V, about
  0.06-0.14 V short. The cells written by the boosted-wordline and low-Vt
  write variants land on the same transfer curve: 0.977 V gives 0.206 V
  separation and 1.024 V gives 0.431 V.
* **Write drive and read drive are strong levers.** 0.2 V on either the
  write-wordline high level or the selected read-wordline low level
  restores >0.4 V separation.
* **Bitline load and sense time are not the cause.** Across `C_RBL` from 5
  to 40 fF and `t_sense` from 5 to 19 ns, fs/-40 C stays at 0.005-0.034 V
  separation and never reaches the droop. A subthreshold read current
  cannot be rescued by a lighter load or by waiting longer. These knobs do
  matter at the margin for ss/-40 C: it fails at 20 fF and at 5 ns.
* **Longer write pulses are weak.** A 5x longer pulse adds only 0.04 V,
  because the source follower's subthreshold tail grows only
  logarithmically with time.
* **A wider read device makes it worse.** Its larger gate couples `sn`
  further down at the read-wordline fall: `sn` at sense is 0.647 V at
  W = 0.84 um and 0.576 V at W = 1.68 um, against 0.714 V for the baseline.
  These failed variants are kept.
* **More stored level is not always better.** Above ~1.1 V the worst-case
  separation falls again (0.386 V at 1.8 V). Deselected rows storing '1'
  start sourcing current into a discharged `rbl` (pattern `1111` becomes
  the worst case). Any level-raising remedy therefore costs margin at the
  hot/fast corners (see 3).

## 3. Remedy comparison

There are two remedy classes, each with a device-flavour alternative.
Knob values are the smallest attribution step that cleared fs/-40 C. They
are not optimised. All variants except `rem_rd_lvt` ran the full
15-point x 2-age grid.

| Variant | Class | Points PASS | Min sep (point) | Common window over all 15 points x 2 ages | Hot-corner min sep (125 C) | Max latency | Max abs read disturb | Min stored '1' after write / pre-read |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `phase2_baseline` | (reference) | 28/30 | 0.017 V (fs/-40 aged) | 0.017 V | 0.515 V | not reached at fs/-40 | 0.067 V | 0.864 / 0.860 V |
| `rem_vwl_2p0` | write path: WL boost to 2.0 V | **30/30** | 0.413 V (fs/-40 aged) | **0.412 V** (centre 0.69 V, UNVALIDATED) | 0.435 V | 1.6 ns | 0.067 V | 1.024 / 1.020 V |
| `rem_rwl_m0p2` | read path: selected RWL -0.2 V | **30/30** | 0.604 V (sf/125 fresh) | **0.604 V** (centre 0.60 V, UNVALIDATED) | 0.604 V | 0.46 ns | 0.082 V | 0.864 / 0.860 V |
| `rem_wr_lvt` | write path: low-Vt `M_WR` | 26/30 **FAIL** | ~0.000 V (sf/125 aged) | none | ~0.000 V | not reached at ff/sf 125 aged | 0.113 V | 0.977 / **0.063 V** |
| `rem_rd_lvt` | read path: low-Vt `M_RD` (fresh screen only) | 15/15 fresh | 0.103 V (fs/-40 fresh) | 0.102 V | 0.465 V | 9.6 ns | 0.075 V | 0.858 / 0.858 V |

Per-point detail for every variant is in
`pass_fail_20261005T145658Z.csv`: signed separation, the worst-case
selected row and other-row pattern, latency, read disturb and the
stored-level chain.

**Tradeoffs:**

* **Write-wordline boost (`rem_vwl_2p0`)** passes every point at both
  ages, with a minimum separation of 0.41 V at fs/-40 C aged.
  * It fixes the root cause: the cold stored '1' becomes 1.02 V, above
    the ~0.92-1.0 V the read needs.
  * **Costs:**
    * A 2.0 V wordline supply (boost/charge pump or a separate rail) and
      a level-shifting WL driver.
    * The 1.8 V core `M_WR` sees up to 2.0 V gate-source during a '0'
      write. The shipped SPICE models have no oxide-reliability model, so
      this evidence cannot judge that overdrive. It needs a reliability
      source before adoption.
    * The higher stored level makes deselected '1' rows source more
      current at the sense instant (up to 38 uA vs 24 uA at sf/125 C
      fresh). This lowers the hot-corner minimum separation from 0.515 V
      to 0.435 V.
  * Hold-leakage decay at the refresh bound is larger in absolute terms
    (sf/125 C: 1.377 -> 1.086 V), but the separation still passes there.
* **Read-wordline under-drive (`rem_rwl_m0p2`)** passes every point at both
  ages, with the largest margin (min 0.60 V) and the fastest latency
  (<= 0.46 ns).
  * It does **not** raise the stored level. The cold stored '1' stays at
    0.864 V, below the `delta_V = VDD/2` reference that the ratified
    retention derivation assumes.
  * **Costs:**
    * A negative read-wordline supply and level shifter. Every selected
      row's `rwl` goes below ground for the 20 ns read.
    * The selected `M_RD` source/p-well junction is forward-biased by
      0.2 V during the read. Its current flows in `rwl` (it is included
      in the selected row's `i_into_rbl_*` column, which is therefore not
      a pure channel current for this variant) but not in `rbl`.
    * The maximum read disturb rises from 0.067 V to 0.082 V (sf/125 C),
      closer to the 0.1 V criterion.
    * A stored '1' discharges `rbl` almost to ground at cold
      (0.026-0.035 V).
* **Low-Vt write device (`rem_wr_lvt`)** is a **failed variant, kept as
  evidence.**
  * It clears fs/-40 C (0.19 V aged). But at ff and sf / 125 C the stored
    '1' decays to 0.392 V and 0.063 V by the 5.03 us refresh bound, so
    the separation collapses to ~0 V and the latency is never reached.
  * At those corners the fresh read disturb also exceeds 0.1 V (0.100 V
    and 0.113 V).
  * The storage-node leakage is incompatible with the ratified refresh
    bound. Adopting it would also invalidate the leakage link of the
    ratified retention chain, which was measured on `nfet_01v8`.
* **Low-Vt read device (`rem_rd_lvt`)** passes the fresh screen, but only
  just: 0.103 V separation and 9.6 ns latency at fs/-40 C, against 0.1 V
  and 10 ns criteria. It was not carried into the aged campaign. Phase 2
  loses ~0.001-0.008 V of separation at the bound, so it is not a
  credible standalone contract.

### Negative controls

* **`nc_write_disabled`**: the write wordline never rises, so every cell
  keeps the inverse of its intended data. The analyzer requires every
  point to FAIL with negative separation, and it reports 1 if not. Result:
  fs/-40 C -0.978 V and tt/27 C -1.169 V, both FAIL.
* **Impossible threshold**: `--min-separation-v 50` exits 2 on the
  committed evidence and on synthetic data (`test_variants.py`). The
  Phase 2 analyzer's own impossible-threshold test is unchanged and still
  passes.

## 4. Proposed next design contract (PROPOSAL, not ratified)

This proposal is for the normal two-key specification process
([`spec/`](../../../spec/README.md), with the `ratification/` keys). This
issue ratifies nothing, and no spec file is edited.

1. **Bitcell sizing and read-device flavour stay unchanged.** The evidence
   shows the cold failure is neither fixed by read-device width nor caused
   by bitline load or sense time.
2. **Adopt one supply-assisted periphery option and carry it into the
   sense-amplifier work:**
   * **Option A, write-wordline boost** (`VWL` >= 2.0 V on the write
     wordline only). It restores the stored level itself (>= 1.02 V at
     every point), which also bears on the retention budget's `delta_V`
     assumption. It is gated on a reliability justification for overdriving
     the 1.8 V `M_WR` gate.
   * **Option B, read-wordline under-drive** (selected `rwl` <= -0.2 V). It
     gives the largest measured margin (min 0.60 V, common window 0.60 V)
     with no gate overdrive. Its costs are a negative rail, a forward-biased
     source junction during the read, and an unchanged (low) stored level.

   Both options give positive usable separation (>= 0.41 V) at every
   required point under the Phase 2 assumptions. The choice is a
   periphery-supply and reliability tradeoff for the ratification keys,
   not something this simulation settles. The exact knob values (the
   smallest step tested) are proposals and would need their own
   minimum-value sweep.
3. **If neither supply can be accepted, the alternative is a clearly
   scoped limitation**: with the Phase 2 periphery the macro is
   **not functional at fs/-40 C** and marginal at ss/-40 C. That would
   have to be ratified as an operating-range restriction, for example
   excluding -40 C on the slow-NMOS corners. It must not be presented as a
   full-PVT design.
4. **Whichever is chosen, the sense work must re-verify against it.** These
   results rest on the assumed 10 fF `C_RBL`, a fixed 10 ns sense instant,
   a 4-row column, global corners (no mismatch) and the placeholder 0.1 V
   separation criterion. Extracted bitline parasitics, longer columns and
   a sense-amplifier offset budget are still required before any sense
   reference (the `common_reference_v_UNVALIDATED` values above) is used.

## Limitations

* This is a single 4-row column with schematic-level `C_RBL`, an ideal
  write driver and ideal precharge, and global process corners only.
* The fixed write order means row 0 is the oldest row.
* Remedy knob values were not minimised.
* The low-Vt read variant was screened fresh only.
* Supply-generation circuits (boost or negative pump) were not designed or
  simulated, so their area, power and settling costs are qualitative here.
* `M_WR` gate overdrive (option A) cannot be judged from SPICE models.
* No klayout-tools friction arose: this increment is simulation-only.

## PDK pin status at the Phase 2 re-qualification (issue #169, 2026-11-14)

The archived cold-corner variant campaign used open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b` and ngspice-46, as stamped on every
row of `results/variant_results.csv`. The repo pin has since moved to
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` ([`docs/pdk-pin.md`](../../../docs/pdk-pin.md)),
and issue #169 re-qualified the **Phase 2** half of this group under it (run
`20261114T091445Z`, see [`../README.md`](../README.md) section
"Re-qualification under open_pdks `f6eeac7`"). This campaign was **not**
re-run: its 10176 points at ~29 `.meas` declarations each do not fit a
committed `klt sim` request/report evidence set, because `klt sim` has no
per-case axis for a transient grid and cannot return named transient node
vectors (2AMLogic/klayout-tools#5731). Issue #301 records the subsequent full-per-case ruling and the forward-pin preflight below.

Two findings from the Phase 2 re-run bear on reading the numbers below, and
neither has been re-measured here:

* At `sf / 125 C` the two open_pdks revisions give **bit-identical** results
  for this circuit, so the model revision is unlikely to move these numbers.
* The simulator upgrade from ngspice-46 to ngspice-47 did move Phase 2 numbers
  (read currents up to ~8%, `v_rbl_sense_v` up to 8.76e-02 V, latency up to
  -26%), always in the favourable direction. Since this study's pass criteria
  are separation-, latency- and disturb-based, the same shift would relax them
  rather than tighten them -- but that is an expectation, not a measurement.
  Tracked in **#300**.

Nothing above this section is edited, and no verdict here is restated or
revised on the strength of an un-run grid.


## Forward-pin preflight (issue #301, 2026-12-20)

The G2b campaign of record is still the 10,176-row generation on
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`. Three local single-corner
runs exercised the forward-pin deck, case templates and waveform reduction
with klayout-tools 0.10.0 and ngspice-47. The worker preflight and the 189
forward group verdicts are pending. The submit client allocated
`klt-sim-8fee28aa124d` and failed at the first upload because the
`batch-runner-submit` profile was unavailable. No worker ran that job.
[Batch access dependency](https://github.com/2AMLogic/2am/issues/9353)

Each deck contains 16 independent patterns for one selected row. One
templated sense-voltage declaration checks the mapping between case tags
and saved signals. The reducer passes time, four storage-node voltages,
the bitline voltage and four currents to the original `measure()`, then
interpolates the selected storage node at sense. The per-copy ammeter
faces the wordline, so the adapter negates its current to match the original
wordline-source convention. The unchanged transient uses a 10 ps output
step, a 0.5 ns maximum integration step and the original stop time.

| Local probe, 16 patterns each | Timepoints | Raw waveform bytes | Waveform JSON bytes |
|---|---:|---:|---:|
| Baseline, ss / −40 °C, refresh bound, row 0 | 10,331 | 34,913,349 | 32,217,308 |
| Forced 0.9 V, fs / −40 °C, fresh, row 1 | 450 | 1,520,033 | 1,446,694 |
| LVT write device, ss / −40 °C, fresh, row 0 | 450 | 1,526,414 | 1,415,133 |

All three returned 145 named vectors through the stop time. In the aged
baseline, re-evaluating the absolute Phase 2 latency threshold on the waveform
reproduced 15/16 complete archival rows exactly and all 16 within the original
`2e-6` tolerance. Using the measured pre-read voltage for latency, as G2b
requires, gave a worst difference of 43 fs from the archival scalar.
The independent single-column controls also quantify the numerical effect
of reshaping the deck. The relative differences can be large for small
read-disturb voltages. The per-field results and input/output hashes are
in the local preflight receipt in the [evidence index](EVIDENCE_INDEX.md).

The model-closure checker read all 136 generated decks over all five process
sections. It found 16,128 nominal NFET references and 1,280 LVT NFET
references. In each section, the retired and forward trees had 119 and 141
closure files respectively. Every classified delta was outside the instantiated
models and their consumed parameters. The retired binary release omits
`SOURCES`. Its `sky130A/.config/nodeinfo.json` identifies the full retired
commit under `commit.open_pdks`, and the model library entry agrees with the
historical SHA-256. This static result covers these model inputs. The size
and cause of any group movement still require matched measurement definitions
and fleet observations. [Closure report](results/closure_20261220.json.gz) ·
[Retired binary release](https://github.com/efabless/volare/releases/tag/sky130-c6d73a35f524070e85faff4a6a9eef49553ebc2b)

### Replaying the inputs

Run these commands from the repository root. The local preflight creates a
new directory and records the independent ngspice controls and native reports.
Limiting OpenMP threads avoids oversubscription on a shared host.

```bash
cold=sim/loaded-column/cold-corner
export PDK_ROOT="$HOME/.ciel"
OMP_THREAD_LIMIT=1 python3 -I "$cold/preflight_variant_requests.py" --outdir "$PWD/.loom-local/g2b-local"
```

On a batch-capable host, submit the three worker probes first. The batch-set
envelope lists the per-request reports under `requests[].report`. Retain
the native reports and the returned per-corner artifact directories together.
The reducer verifies worker stamps, versions, generated deck hashes, case
tags, sample intervals, vector coverage and the independent sense scalar.

```bash
work="$PWD/.loom-local/g2b-fleet"
mkdir -p "$work/grid"
uvx --from klayout-tools==0.10.0 klt sim --batch-set "$cold"/klt/probes/request*.json \
    --max-in-flight 1 --wait-for-capacity 600 --capacity-retries 2 \
    -o "$work/probes" --format json > "$work/probes.json"
mapfile -t reports < <(jq -er '.requests[].report // error("missing probe report")' "$work/probes.json")
python3 -I "$cold/reduce_variant_results.py" --probes --run-id worker-probe \
    --out "$work/probe-rows.csv" "${reports[@]}"
```

Review returned byte counts and verify worker results against the local
preflight before dispatch. The [grid archive](klt/grid.tar.gz) contains
220 requests over 636 corner units. Each request contains at most four
units. At the observed aged size this is about 269 MB of raw and JSON
waveforms per request. The archive can also be regenerated with
`gen_variant_requests.py --outdir DIR`.

```bash
tar -xzf "$cold/klt/grid.tar.gz" -C "$work/grid"
python3 -I "$cold/submit_fleet_set.py" --work "$work" --workers 4
mapfile -t reports < <(jq -er '.requests[].report // error("missing campaign report")' "$work/campaign.json")
run_id=$(date -u +%Y%m%dT%H%M%SZ)
python3 -I "$cold/reduce_variant_results.py" --run-id "$run_id" \
    --out "$work/variant-rows.csv" "${reports[@]}"
mapfile -t baseline < <(jq -er '.requests[].report | select(contains("request_baseline_"))' "$work/campaign.json")
python3 -I "$cold/reduce_variant_results.py" --phase2-comparison --run-id "$run_id" \
    --out "$work/phase2-rows.csv" "${baseline[@]}"
python3 -I "$cold/analyze_variants.py" --generation forward --variant-run-id "$run_id" \
    --variant-csv "$work/variant-rows.csv" --repro-csv "$work/phase2-rows.csv" --summary-dir "$work"
```

The comparison CSV contains 256 baseline waveform rows evaluated at the
absolute Phase 2 threshold. The main variant CSV keeps the pre-read-relative
latency. Analysis pairs both with the independent `20261114T091445Z`
Phase 2 run. Default analysis selects the two recorded legacy variant runs,
the legacy Phase 2 reference and its original 256-point harness check.

### Recording a returned campaign

For a native batch-set launch, `submit_fleet_set.py` checks the grid and
runs the pinned klt CLI with four requests in flight by default, two capacity
retries and a 600-second capacity wait. Start it with an empty or absent
`results/` and a fresh `campaign.json` destination. Before starting klt it
writes the wait, request and deck hashes, output directory and exact input
path to each member's `batch-set-submission.json`. The input path goes
through a unique `results/grid-<id>` symlink to the checked grid. klt repeats
that path in both native set records, even when an attempt fails before it
has a job ID. Keep the symlink and submission files with the native records.

The driver checks the unpacked requests and SPICE decks against the committed
grid archive before dispatch. For each job it keeps the verified input bytes
under `$work/results/<stem>/inputs/` and passes that request to klt with
`--backend batch --wait-for-capacity 600`. The first line in its submit log
records the input hashes and wait passed to that invocation. klt prints
the job ID in the same log before upload.

```bash
python3 -I "$cold/submit_fleet_campaign.py" --work "$work" --workers 4 \
    --cutoff 2026-12-26T00:30:00Z
```

It submits refresh-bound and larger requests first, with at most `--workers`
requests in flight. Stop the batch-set client before switching to the driver
and keep `$work/results/set-manifest.json` with the per-request directories.
The driver checks the manifest IDs, client logs and `batch-receipt.json` on
restart. Each native receipt must identify the request and deck by digest
before its job ID enters the ownership ledger. A conflicting receipt blocks
dispatch and stays available for recovery. When upgrading an older ledger,
the driver checks its IDs against the request's receipts, logs and batch-set
records. Keep the unpacked grid, manifest, aggregate and per-request ledgers
together. The driver and recorder check the batch-set request and output
paths against this work directory, verify the request and deck against the
archive and match the reported job to its submission receipt. A conflicting
aggregate blocks the affected request before any fleet call or ledger update.
klt records those paths as typed. Relative paths are accepted when the batch-set
was invoked from the work directory, one of its ancestors, or its `grid` or
`results` directory.

Batch-set's aggregate report, `$work/campaign.json` (or `--batch-set-report`),
lists earlier retries in `shards` when the final manifest retains only the
last job. An interrupted client can leave the redirected file empty. Resume
then counts each verified return with complete history, including a single
attempt recorded in the manifest. A request with missing retry IDs stays
open until its aggregate supplies them. The ledger keeps the attempt count
and known IDs across restarts.

klt names a job only after its upload is acknowledged, so a failed attempt can
leave a published job with no recorded ID. Each batch-set attempt therefore
needs a named job before the driver submits again or the recorder publishes.
Two final errors establish that an attempt stopped before publishing
`job.json`. The client can refuse the output directory lock, or its
recursive input copy can fail. The driver joins that error to the local
manifest by the captured invocation path. For an older retry, a prior job ID
present in both native records also identifies the set. The driver reconciles
all named jobs before a replacement. An error writing `job.json` keeps an
unnamed job on hold because the store may have accepted it. An older
unnamed failure with only a relative path and an attempt count also stays
held. Preserve its original logs and store evidence for recovery. Rerunning
raw batch-set in that directory would overwrite the manifest.

The driver reattaches to a running or finished job with a matching submission
receipt. A pre-upload ID can be retried when klt confirms it is absent from
the original job store. Keep the driver's `submit*.store` files with its logs
and use the same fleet configuration on restart. For older pre-upload logs
that lack a store stamp, supply `--legacy-job-store s3://bucket/prefix` only
when you know the original store. A job with inconclusive
status or cancellation keeps its request open and appears in
`$work/events.jsonl`. After `--cutoff` the driver counts verified returns
without starting another submit.

A complete return needs the matching native receipt, worker pins, exact
corner units, raw files matching the positive byte counts in the native
report, and full-sampling waveforms through the declared stop time. To
recover a reported pass with an unusable artifact, collect the same job again
using its original receipt and the verified request. The
campaign accepts work directories outside the checkout using the worker's
verified deck hash and the request fingerprint.

Set `stem` to the affected request's directory name.

```bash
member="$work/results/$stem"
job=$(jq -er '.job_id' "$member/batch-receipt.json")
uvx --from klayout-tools==0.10.0 klt sim "$work/grid/$stem.json" --backend batch \
    --attach "$job" -o "$member" --report-out "$member/report.json" --format json
```

Two scripts turn returned artifacts into registered evidence, and both exit
non-zero rather than record anything incomplete:

1. `verify_worker_probes.py --outdir results/worker_probes_<stamp>
   <probe reports>` runs the same worker qualification as the evidence index
   (including the 0.10.0 client and runner pins) on the three probes and
   requires each waveform JSON to be byte-identical to the committed local
   one. The raw file carries the run date in its header, so it is required to
   equal the local raw file except for that line.
2. `record_fleet_campaign.py --run-id <run-id> --reports "$work/results"
   --out results/forward_<run-id>` reduces every request in parallel and
   qualifies the union exactly as one set: all 636 declared corner units
   once each, 10,176 distinct variant rows, 256 comparison rows, one PDK
   revision and one simulator, and every report stamped at the forward pin.
   The campaign receipt records both the SHA-256 of the archived request file
   and klt's fingerprint of the submitted, case-expanded request, alongside the
   worker-verified deck hash. The recorder checks the same per-request job
   history as the driver. Give both commands the same `--batch-set-report`
   when the aggregate is outside its default location. An unresolved job
   blocks publication even if another attempt returned a passing report.
   Each request's `attempts` table in the receipt names the accepted job
   and the disposition of every earlier job. `reports.tar` retains the native
   reports and submission receipts from the accepted and earlier attempts,
   along with their settlement records. Each accepted job also has a
   `capacity.json.gz` member with the submission settings and the native
   record or upload line identifying its job. The recorder and evidence
   index check this evidence for every accepted job. klt's native request
   fingerprint omits the wait, so a legacy return without submission-time
   evidence of the setting cannot qualify. Keep the original submission receipt
   with any report recovered through `--attach`. If such a job lacks a client
   timestamp, the corresponding campaign time bound is `null`. The output
   directory appears only after both CSVs, the archive and the receipt are
   complete.

`check_evidence_index.py` then registers each part as it lands. `WORKER_PROBES`
is the receipt directory from step 1. `FORWARD_RUN` and
`FORWARD_SUMMARY_STAMP` are the campaign run id and the analyzer stamp, set
after the two row files are appended to `variant_results.csv` and
`phase2_reproduction.csv` and the analyzer has written
`results/summary_<stamp>.json` and `results/pass_fail_<stamp>.csv`. A part
left as `None` is not checked, and rows naming an unregistered run id fail
the check.

## Worker probes verified live (issue #301, 2026-12-25)

The three committed probe requests ran on the batch fleet with the scoped
klayout-tools 0.10.0 client and were verified against the local preflight
`20261220T232457Z` with `verify_worker_probes.py`. Every check passes: the
worker preserves the required waveform shape and the `measure()` definitions.
[Receipt](results/worker_probes_20261225T233454Z/receipt.json), registered as
`WORKER_PROBES` in `check_evidence_index.py`. The fleet generation itself is
still pending, so the qualified variant generation is unchanged.

| Probe | Job | Instance | Launched, terminal (UTC) | Waveform JSON | Raw |
|---|---|---|---|---|---|
| `baseline`, ss / −40 °C, refresh bound, row 0 | `klt-sim-3cf0ed0afec1` | `i-0a512d29f973e6ce9`, m6i.4xlarge | 2026-12-24 13:44:58, 13:45:29 | 32,217,308 B, byte-identical to local | 34,913,349 B |
| `attr_force_sn1_0p9`, fs / −40 °C, fresh, row 1 | `klt-sim-02b1dba8b1a8` | `i-0383495663df8395e`, m6i.4xlarge | 2026-12-24 13:06:08, 13:06:40 | 1,446,694 B, byte-identical to local | 1,520,033 B |
| `rem_wr_lvt`, ss / −40 °C, fresh, row 0 | `klt-sim-1950087595c4` | `i-0b3083f5c374570a8`, c7i.4xlarge | 2026-12-25 23:32:22, 23:32:54 | 1,415,133 B, byte-identical to local | 1,526,414 B |

* **Versions and stamp:** client 0.10.0, runner 0.10.0, ngspice-47, worker
  stamp `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` and
  `pdk_stamp_comparison: match` on all three; one AMI, `ami-001472b34c8e75632`.
* **Coverage:** 16/16 cases with all 145 vectors through the stop time
  (10,331 and 450 points at the original sampling settings), and every
  per-case status is `ok`.
* **Per-case fields:** for each of the 30 compared fields, the largest
  difference against the independent single-column control is the local
  receipt's, down to the worst-case key. The largest absolute difference is
  `v_rbl_end_v` (1.0e-5 to 3.2e-5 V) and the largest relative difference is
  `dv_sn_sel_read_disturb_v` (0.55 % to 3.4 %), as in the local preflight.
* **Phase 2:** on the aged baseline, re-evaluating the absolute Phase 2
  latency threshold on the waveform reproduces run `20261114T091445Z`
  (16 compared, 15 bit-identical, worst 3.6e-7 against `REL_TOL` 2e-6). The
  pre-read-relative G2b latency differs by up to 6.8e-6 (4.3e-14 s), the
  definition difference the comparison CSV exists for.
* **Raw files:** ngspice writes the run date into the raw header, so each
  worker raw file is required to equal the local one except for that line.
  All three do.
* **A second LVT-write run:** a duplicate submission of the same probe,
  `klt-sim-9118cdefa755` on `i-02ccf8f6a43ee20ce` (c7i.4xlarge, launched
  23:36:32), returned the same waveform JSON byte for byte (SHA-256
  `4cda4f8300f87d6e…`, 1,415,133 B). It is not part of the receipt; it
  corroborates it.

**Transport fits the chosen shard size.** One four-unit refresh-bound grid
request, `request_rem_rwl_m0p2_refresh_bound_sel0_ss_27`
(`klt-sim-1a924545eea2`, c7i.4xlarge), returned 256 MB (four raw files of
34,884,717 to 34,917,886 B and four waveform JSON files of 31,908,848 to
32,245,202 B) 32 s after its launch, all four corners `pass`, and reduced to
64 `ok` rows at the forward pin whose selected-row separations and latencies
are close to the October values for the same points. A four-unit fresh
request returned in 30 s. Neither is registered evidence; both stay on the
submitting host for the campaign to repeat.

**Fleet admission paces the campaign.** Each request needs its own admitted
launch. On 2026-12-25 the shared fleet admitted 44 launches in the hour from
22:30 to 23:30 UTC, and its refusals reported between 192 and 640 vCPU of
other launches in flight against its 224 vCPU budget
([2AMLogic/2am#10334](https://github.com/2AMLogic/2am/issues/10334),
[2AMLogic/klayout-tools#11274](https://github.com/2AMLogic/klayout-tools/issues/11274)).
Under that load the 0.10.0 client's capacity wait, which retries each refused
launch from the client, staged 11 job ids for the LVT-write probe before one
was admitted, 7.5 minutes after its submission. Every job a refused submit
left queued was cancelled. The grid was not dispatched further in that
session: 2 of its 220 requests returned.
