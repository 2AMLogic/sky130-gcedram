# Cold-read margin at -40 C: reproduction and design experiment (issue #534)

Operator ruling (2026-12-03, r24-gcedram-cold, option 1): **-40 C stays the
target; the cold read failures are design work.** This directory does not
ratify or relax anything. `spec/` is unchanged, and the -40 C target remains
**not met** there.

## What was run

[`cold_read.py`](cold_read.py) renders the committed loaded-column decks
(`../gen_column_requests.py`) for a declared variant set and reduces the fleet
reports with the committed reducer (`../reduce_column_results.py`, whose
open_pdks pin gate passed: worker stamp `f6eeac7`, `pdk_stamp_comparison`
`match`). Every variant has the same 10 fF assumed `C_RBL`, 1.8 V supply,
10 ns sense instant, precharge, timing and ideal 0.825097 V reference; only the
named knob differs. Evidence is new and timestamped (append-only):

| Run | Content | Files |
|---|---|---|
| `20261203T100124Z` | baseline, `rd_w_0p84`, `rwl_m0p2`, `vwl_2p0` at fs and ss, -40 C, fresh and 5.029945 us refresh bound (all 4 rows x 16 patterns) | `results/grades_20261203T100124Z.json` |
| `20261203T100915Z` | `rwl_m0p2` and `vwl_2p0` on the full 15-point grid (5 corners x -40/27/125 C), both ages | `results/grades_20261203T100915Z.json` |

The `grades_<run>.json` files give the independent spec grades used below.
The archived `summary_<run>.json` files predate the correction and combine the
2a and 2b criteria and check only the pre-read part of 2d.

Rows: `results/cold_read_results.csv` (`variant` column). Raw fleet reports:
`results/klt_report_<variant>_<age>_sel<row>_<run>.json.gz`. Tooling: ngspice-47
on the batch fleet; the submitting client was a throwaway
`uvx --from klayout-tools==0.9.0` because the fleet runner is klt 0.9.0 and
this host's klt 0.10.1 is refused (`batch_runner_version_mismatch`).

To replay the two measured runs from this directory, use an empty output directory.
The reducer checks each report's repo-relative netlist path, deck SHA-256, corner
set and worker PDK pin before appending. The summary requires each expected
corner, temperature and age to contain 64 successful, distinct selected-row and
pattern pairs. An incomplete run produces an error before any grades are issued.

```bash
out=$(mktemp -d)
for run in 20261203T100124Z 20261203T100915Z; do
    case "$run" in
        20261203T100124Z) variants=(baseline rd_w_0p84 rwl_m0p2 vwl_2p0);;
        20261203T100915Z) variants=(rwl_m0p2_grid vwl_2p0_grid);;
    esac
    for variant in "${variants[@]}"; do
        python3 -I cold_read.py reduce --results-dir "$out" --run-id "$run" --variant "$variant" \
            results/klt_report_"${variant}"_*_"${run}".json.gz || exit 1
    done
    python3 -I cold_read.py summarize --results-dir "$out" --run-id "$run" || exit 1
    cmp "results/grades_${run}.json" "$out/grades_${run}.json" || exit 1
done
```

To run new simulations, regenerate the requests with `python3 -I cold_read.py gen`
and submit the chosen variant with `PDK_ROOT=~/.ciel klt sim --backend batch
--wait-for-capacity 600 --batch-set klt/<variant>/request_lc_*.json -o OUT`.

## 1. Baseline reproduces the issue table

| -40 C | Separation (mV) | Signed margin at ref (mV) | Min stored '1' pre-read (V) |
|---|---:|---:|---:|
| fs fresh | 26.7 | -47.1 | 0.8697 |
| fs refresh bound | 24.5 | -49.3 | 0.8665 |
| ss fresh | 156.5 | +73.9 | 0.9023 |
| ss refresh bound | 147.5 | +73.6 | 0.8989 |

All four rows agree with the committed `20261114T091445Z` run. At fs all 32
stored-'1' cases per age miss the 0.1 V droop deadline. At ss separation passes
but the aged stored '1' (0.8989 V) is below row 2d's 0.9 V floor.

## 2. Mechanism (fs/-40 C)

The stored level chain, not bitline load or sense time, is binding. The
baseline writes a '1' of only 0.870 V after the write; the read device (Vth
about 0.86 V at -40 C) is then below threshold at the sense instant, so `rbl`
moves ~25 mV in 10 ns. Forced-level transfer and load/sense-time sweeps from
the earlier study ([`../cold-corner/README.md`](../cold-corner/README.md) 2b,
2c) pin this; this campaign re-checks it by the variants below (the
`rd_w_0p84` outcome is consistent with it). Waveform-level after-write /
pre-read / sense-time attribution on the current deck was NOT re-done here;
the numbers above are the `v_sn_*_after_write_v` / `_preread_v` measurements.

## 3. Variants

Pre-registered expectation for the shared #507 sizing variant (`rd_w_0p84`, M_RD
W 0.42 -> 0.84 um): stored-'1' discharge improves only slightly, since the
earlier study found a wider M_RD couples `sn` further down at the read-wordline
fall. Result: separation rises 26.7 -> 40.6 mV (fs fresh) and the stored level
0.870 -> 0.891 V, but all 32 stored '1' cases still miss the droop at fs, the
margin at the reference stays negative (-31.2 / -33.7 mV) and aged fs is below
0.9 V. **Sizing alone does not recover fs/-40 C.** Geometry and run IDs
`20261203T100124Z` are shared evidence for #507.

Each cell in the grade columns counts the groups that meet the corresponding
proposed spec row. Row 2a requires at least 100 mV of separation across all
64 cases. Row 2b requires all 32 stored-'1' cases to reach 0.1 V of droop
within 10 ns and both selected and unselected read disturb to stay within
0.1 V across all 64 cases. Row 2d requires every selected stored '1' to be
at least 0.9 V both after write and before read.
[Proposed spec rows 2a–2d](../../../spec/macro-pass-conditions-PROPOSED.md)

| Variant at fs and ss, -40 C, both ages | Row 2a | Row 2b | Row 2d | Min sep (mV) | Min stored '1' after write / pre-read (V) |
|---|---:|---:|---:|---:|---:|
| baseline | 2/4 | 2/4 | 1/4 | 24.5 | 0.8697 / 0.8665 |
| `rd_w_0p84` | 2/4 | 2/4 | 2/4 | 38.1 | 0.8910 / 0.8884 |
| `rwl_m0p2` (selected RWL -0.2 V) | 4/4 | 4/4 | 1/4 | 866.6 | 0.8697 / 0.8665 |
| `vwl_2p0` (write WL 2.0 V) | 4/4 | 4/4 | 4/4 | 491.4 | 1.0307 / 1.0269 |

The full 15-point grid covers both ages (30 groups), including regression checks
at 27 and 125 C.

| Variant | Row 2a | Row 2b | Row 2d | Min sep (mV) | Max read disturb (V) | Max latency (ns) |
|---|---:|---:|---:|---:|---:|---:|
| `rwl_m0p2` | 30/30 | 30/30 | 27/30 | 601.6 (sf/125 fresh) | 0.072 | 0.39 |
| `vwl_2p0` | 30/30 | 30/30 | 30/30 | 432.3 (sf/125 fresh) | 0.059 | 1.24 |

## 4. Verdict, and what is NOT established

* **Row 2a (read discharge): recoverable by a periphery lever.** `vwl_2p0` is
  the only variant that clears 2a, 2b and 2d in all 30 groups. It
  raises the stored level itself (>= 1.027 V). `rwl_m0p2` clears 2a and 2b but leaves
  the stored level 0.8665-0.9 V at cold (2d fails at fs -40 C both ages and ss
  -40 C aged), so it does not address the storage-level link.
* **Row 2c (latch decision at the achieved levels): NOT run** in this campaign.
  *Graded 2026-12-03 by the next increment: 30/30 groups, 1920/1920 cases pass
  at the `vwl_2p0` pre-read levels,*
  [`sim/sense-stage/cold-latch/`](../../sense-stage/cold-latch/README.md)
  *(run `20261203T122309Z`)*.
* **Row 2e (6-sigma per-decision): NOT graded** (#507 owns it, blocked on
  #485). Observation for #507: at the committed reference, per-state margin is
  capped near 73.6-74.0 mV for every passing variant, because the stored-'0' side
  (`V0_min - V_REF`, ~0.899 - 0.825 V) binds. A read-strength change cannot
  reach the 161.6 mV requirement without moving the stored-'0' level or the
  reference, which this issue does not do.
* **Reliability:** `vwl_2p0` puts 2.0 V on a 1.8 V `M_WR` gate; the shipped
  models carry no oxide-reliability limit, so this evidence cannot adopt it. It
  needs a boosted-WL supply and level shifter.
  *At ss/27 C, WL − SN reached 2.00314 V during the first write of zero.
  The −0.13519 V storage-node sample occurred later, with WL at 0 V.
  The 1.95 V model-validity bound is exceeded and reliability remains unresolved.*
  [`COLD_READ_FINDING.md`](COLD_READ_FINDING.md) *section 2*.
* **Not estimated:** the area and power cost of a boosted wordline supply or a
  negative read-wordline rail. Without it the "physical limit and cost"
  finding the issue asks for on an unmet outcome is incomplete; it is not
  asserted here.
  *Estimated 2026-12-03 for the boosted write wordline (assumption-driven,
  from measured device figures):* [`COLD_READ_FINDING.md`](COLD_READ_FINDING.md)
  *section 3 and* [`rail-cost/`](rail-cost/rail_cost.py).

## 5. Update 2026-12-03: row 2c, the write-gate stress and the rail cost

Appended by the next increment of #534; sections 1-4 above are the record of
the campaign as it stood and are left as written.

| Item of the issue's test plan | Outcome | Evidence |
|---|---|---|
| Row 2c latch decision at the achieved levels | **pass, 30/30 groups, 1920/1920 cases**; stored '0' from \|d_in\| >= 74.2 mV in <= 0.315 ns, stored '1' from \|d_in\| >= 341 mV in <= 0.117 ns; latch-loaded separation at enable >= 419 mV | [`sim/sense-stage/cold-latch/`](../../sense-stage/cold-latch/README.md), run `20261203T122309Z` |
| Row 2e | The proposed row compares bitline separation with offset sigma. For #507’s separate per-decision diagnostic, boosted stored-zero group minima are 73.61–74.02 mV latch-free at the fixed 0.825097 V reference and 74.19–94.02 mV with the latch attached at enable. The 161.6 mV comparison uses 6 × the baseline 26.93 mV sigma. Boosted mismatch is ungraded. | [Finding, section 1](COLD_READ_FINDING.md) |
| 2.0 V stress on the 1.8 V write-device gate | At ss/27 C, WL − SN reached 2.00314 V in the first write of zero. On a repeated 0→1 write the paired WL − SN and BL − SN at maximum WL − SN were 1.21773 and 1.01773 V. Reliability remains **unresolved**. | [Time-aligned terminal samples](results/write_stress_20261203T135052Z.csv) and [finding, section 2](COLD_READ_FINDING.md) |
| Area and power of the boosted supply, shifter and drive | Assuming reuse of the 5.859/14.788 µm NMOS/PMOS driver on both rails, 4 × 1024 costs 0.718 µm²/bit including the 2863 µm² reservoir and 30.2 µm² flying capacitor. Switching adds 0.919 pJ per write before conversion loss, or 0.413–1.105 µW per row at refresh-only activity. Serialized refresh is infeasible for 1024 rows. | [Finding, section 3](COLD_READ_FINDING.md) and [full-swing estimate](rail-cost/results/rail_cost_20261203T143509Z.json) |

Net, unchanged: the -40 C read target is **still not met in the spec**. Rows
2a-2d pass with the boosted wordline; row 2e is ungraded (#507), the 2.0 V
reliability has no public basis, and no extracted-load evidence exists for the
boosted variant. The written finding for the operator is
[`COLD_READ_FINDING.md`](COLD_READ_FINDING.md).
