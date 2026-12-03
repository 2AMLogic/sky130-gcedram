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
| `20261203T100124Z` | baseline, `rd_w_0p84`, `rwl_m0p2`, `vwl_2p0` at fs and ss, -40 C, fresh and 5.029945 us refresh bound (all 4 rows x 16 patterns) | `results/summary_20261203T100124Z.json` |
| `20261203T100915Z` | `rwl_m0p2` and `vwl_2p0` on the full 15-point grid (5 corners x -40/27/125 C), both ages | `results/summary_20261203T100915Z.json` |

Rows: `results/cold_read_results.csv` (`variant` column). Raw fleet reports:
`results/klt_report_<variant>_<age>_sel<row>_<run>.json.gz`. Tooling: ngspice-47
on the batch fleet; the submitting client was a throwaway
`uvx --from klayout-tools==0.9.0` because the fleet runner is klt 0.9.0 and
this host's klt 0.10.1 is refused (`batch_runner_version_mismatch`).

Reproduce: `python3 -I cold_read.py gen`; `PDK_ROOT=~/.ciel klt sim --backend batch
--wait-for-capacity 600 --batch-set klt/<variant>/request_lc_*.json -o OUT`;
`cold_read.py reduce`; `cold_read.py summarize`.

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

| Variant (all fs and ss, -40 C, both ages) | Row 2a (all 4 groups) | Row 2d pre-read >= 0.9 V | Min sep (mV) | Min stored '1' pre-read (V) |
|---|---|---|---:|---:|
| baseline | 2/4 | 1/4 (fs fail both, ss aged fail) | 24.5 | 0.8665 |
| `rd_w_0p84` | 2/4 | 2/4 | 38.1 | 0.8884 |
| `rwl_m0p2` (selected RWL -0.2 V) | 4/4 | 1/4 | 866.6 | 0.8665 |
| `vwl_2p0` (write WL 2.0 V) | 4/4 | 4/4 | 491.4 | 1.0269 |

Full 15-point grid, both ages (30 groups), regression check at 27 and 125 C:

| Variant | Row 2a | Row 2d | Min sep (mV) | Max read disturb (V) | Max latency (ns) |
|---|---:|---:|---:|---:|---:|
| `rwl_m0p2` | 30/30 | 27/30 | 601.6 (sf/125 fresh) | 0.072 | 0.39 |
| `vwl_2p0` | 30/30 | 30/30 | 432.3 (sf/125 fresh) | 0.059 | 1.24 |

Criteria are the cold-corner study's (separation >= 0.1 V over all 64 cases,
stored-'1' droop within 10 ns, |read disturb| <= 0.1 V); 2d is evaluated as
the pre-read minimum stored '1'.

## 4. Verdict, and what is NOT established

* **Row 2a (read discharge): recoverable by a periphery lever.** `vwl_2p0` is
  the only variant that clears 2a *and* 2d at every one of the 30 points. It
  raises the stored level itself (>= 1.027 V). `rwl_m0p2` clears 2a but leaves
  the stored level 0.8665-0.9 V at cold (2d fails at fs -40 C both ages and ss
  -40 C aged), so it does not address the storage-level link.
* **Row 2c (latch decision at the achieved levels): NOT run.** No latch
  simulation was performed at the variant levels.
* **Row 2e (6-sigma per-decision): NOT graded** (#507 owns it, blocked on
  #485). Observation for #507: at the committed reference, per-state margin is
  capped near 73.6-74.0 mV for every passing variant, because the stored-'0' side
  (`V0_min - V_REF`, ~0.899 - 0.825 V) binds. A read-strength change cannot
  reach the 161.6 mV requirement without moving the stored-'0' level or the
  reference, which this issue does not do.
* **Reliability:** `vwl_2p0` puts 2.0 V on a 1.8 V `M_WR` gate; the shipped
  models carry no oxide-reliability limit, so this evidence cannot adopt it. It
  needs a boosted-WL supply and level shifter.
* **Not estimated:** the area and power cost of a boosted wordline supply or a
  negative read-wordline rail. Without it the "physical limit and cost"
  finding the issue asks for on an unmet outcome is incomplete; it is not
  asserted here.

Net: the -40 C read target is **still not met in the spec**. The experiment
identifies write-wordline boost as the lever that recovers read margin and
stored level on the committed deck; 2c, 2e, reliability and cost remain open.
