# Refresh scheduler behavioral model (issue #74, epic #24 item 3)

First digital-partition increment: a parameterised **behavioral** (not
synthesised, not placed) refresh scheduler plus a self-checking testbench for
the deadline invariant. It checks that a controller *can* keep every row inside
the ratified refresh interval of
[`spec/retention-refresh-budget.md`](../../spec/retention-refresh-budget.md)
Section 7 while external accesses compete. `spec/` is not edited.

**Plain statement.** A gain cell is dynamic. Every row must be rewritten about
every 5 us at the worst-case corner and that work competes with external
access; this model quantifies that cost. Nothing here makes the macro an SRAM
replacement.

## Files

| File | Purpose |
|---|---|
| `refresh_sched.v` | scheduler (`N_ROWS`, `T_ROW`, `T_ACC`, `INTERVAL`, `GUARD` parameters, all in clock cycles) |
| `tb_refresh_sched.v` | self-checking testbench; independent per-row age monitor; scenarios 0/1/2 |
| `params.py` | derives `INTERVAL` from the committed retention CSV (not retyped) |
| `run_tests.sh` | iverilog run of all scenarios at both intervals; non-zero exit on any failure |
| `run_mutation.sh` | mutation check: baseline must pass, every broken scheduler must fail |
| `results/` | recorded run output (append-only evidence; add new dated files, never edit) |

## Inputs, by kind

| Input | Kind | Source |
|---|---|---|
| `refresh_interval` = `t_retention / 2` = ~5.03 us (worst case, `sf`/125 C, 2T) | **ratified** (value), 2x margin itself is an ASSUMPTION stated by the spec | spec Sec. 5 and 7; read from [`retention_results.csv`](../../sim/retention/results/retention_results.csv) 2026-08-20 row by `params.py`, floored to **5029 cycles** |
| Layout-extracted `C_SN` stress interval ~3.058 us (**3058 cycles**) | qualified, unratified | `qualified_retention_rows()` selects the 2026-11-20 `2T-min` row at `sf`/125 C and checks its extracted capacitance basis and stamp-matched leakage job. See the [qualification record](../../sim/refresh-overhead/README.md#qualified-measured-record-under-open_pdks-f6eeac7-issue-171-2026-11-20). |
| 1 cycle = 1 ns | **ASSUMPTION** | arbitrary time base for converting ns to cycles; not a clock-rate claim |
| `N_ROWS` = 32 | **ASSUMPTION** | array not designed; a value already in the refresh-overhead grid |
| `t_row_refresh_op` = `T_ROW` = 34 cycles | **ASSUMPTION** | the `anchored` scenario of [`refresh_overhead.py`](../../sim/refresh-overhead/refresh_overhead.py); derived from no real sense stage or controller circuit (the sense latch is schematic-only, `design/sense_latch.sch`, #109) |
| `T_ACC` = 34 (external op duration) | **ASSUMPTION** | set equal to `T_ROW` |
| Array contents valid after one initialisation sweep at reset; external reads do not restore a cell, writes and refreshes do | **ASSUMPTION** | modelling choice |

## Policy (see header of `refresh_sched.v`)

One non-preemptible op at a time; rows refreshed round-robin; the pointer row
is always the oldest. A refresh is forced ("urgent") when starting an external
access could push the pointer row's refresh past `INTERVAL`
(`age >= INTERVAL - T_ROW - T_ACC - GUARD`); otherwise external requests win.
When no request is pending the scheduler can refresh early ("eager"). During a
back-to-back burst, refresh starts are `T_ROW + 1` cycles apart. The scheduler
loads the counter on the start edge, counts down for `T_ROW` cycles, and can
start the next row on the following edge. A distributed policy would trade
a lower stall for more complexity; not explored here.

## Testbench

Invariant, checked every cycle by a monitor independent of the DUT (it credits
refreshes and external writes): `age(row) <= INTERVAL` for every row.
Liveness guards stop a vacuous pass (refresh count, external service).
Scenarios: (a) `SCENARIO=0` idle; (b) `1` saturating back-to-back reads
(worst case, no write ever helps); (c) `2` seeded random traffic
(xorshift32, seed `32'h1badcafe`, bursty light/medium/saturating phases,
random read/write and rows). Each runs 12 intervals at the ratified interval
and at the 3058-cycle qualified extracted interval.

## Results (`results/run_tests_2026-10-09.txt`, iverilog 13.0)

All six runs passed. The October run used the historical **2751-cycle**
extracted interval from the 2026-08-25 CSV row. Measurements below use the
1 ns/cycle assumption, `N_ROWS`=32 and `T_ROW`=`T_ACC`=34.

| Interval | Scenario | min slack to deadline | worst external stall | refresh busy fraction |
|---|---|---|---|---|
| 5029 (ratified) | idle | 1091 | n/a | 28.84 % |
| 5029 | saturating | 25 | 1153 | 22.09 % |
| 5029 | random | 3 | 1119 | 23.43 % |
| 2751 (historical extracted) | idle | 1091 | n/a | 65.91 % |
| 2751 | saturating | 22 | 1153 | 40.29 % |
| 2751 | random | 6 | 1153 | 43.25 % |

### Finding: worst-case stall versus the Section 7 overhead figure

The refresh-overhead envelope gives, for these same assumed inputs
(`N_ROWS`=32, 34 ns, 5.03 us), `refresh_bandwidth_overhead` = **21.63 %**
(`sim/refresh-overhead/results/refresh_overhead_results.csv`; 39.54 % for the
historical 2.75 us interval). The scheduler's measured saturated refresh fraction, **22.09 %**
(40.29 %), agrees with the formula to within ~0.5 percentage point (extra from
the scheduling guard and the start-up sweep). The idle fraction is higher
(28.84 %) because the eager policy refreshes earlier than needed; that is
a policy choice, not a requirement.

The overhead formula averages refresh time across an interval. In the saturating
run, the longest request-to-accept wait includes the tail of the previous
external access and a burst of 32 consecutive urgent refreshes. When the bench
reasserts the request, the previous access has `T_ACC - 2` countdown cycles
left. The bench also counts the edge that starts the requested access because
it observes the registered `req_accept` on the next edge. The measured total is
`32 × (34 + 1) + (34 − 2) + 1 = 1,153`
cycles, or **1.153 us** at the assumed 1 ns/cycle. That is about 23 % of the
ratified interval for this traffic pattern and these assumed timings. The
random scenario had 3 cycles of refresh-deadline slack.

## Foreground stall metric (row 3b, #392)

`max_stall` is the **maximum request-to-accept wait over every request issued
in the scenario**, in cycles (x the declared clock period for wall-clock). The
bench does not count only accepted requests: at the end of the traffic window
it stops issuing, drains the one outstanding request (up to `DRAIN_CYCLES`,
default 2 x `INTERVAL`) and includes that request's wait. A request still
unaccepted after the drain is reported as `pending_wait` (a **lower bound**) and
the run FAILS as `INCOMPLETE`, so a foreground that stops being served cannot
pass. No numeric latency limit is applied (deferred, spec Q3). The `RESULT`
line now also prints `pending_wait` and `drain`; the window statistics
(`cycles`, `refreshes`, `ext_ops`, busy %) are snapshotted before the drain, so
they are unchanged from earlier logs.

Re-run at the ratified interval after this change: `max_stall` 1153 (saturating)
and 1119 (random) are unchanged, `pending_wait=0` in all six runs
([`results/run_tests_2026-11-30_issue392_drain.txt`](results/run_tests_2026-11-30_issue392_drain.txt)).
That run used the 3058-cycle extracted interval. The
`foreground_starves` mutant (foreground acceptance stops after cycle 5000) is
killed only by this accounting
(`results/run_mutation_2026-11-30_issue392_drain.txt`).

**Drain acceptance (review fix).** The drain loop decides "served" on
`req_accept`, not on `req_valid` deasserting: `req_valid` stays high on the
edge `req_accept` is visible (the master clears it one edge later), so the
earlier loop reported a request accepted on the last permitted drain edge as
`INCOMPLETE`. The drain length at the ratified interval is therefore 833 cycles
(was 834; 965 vs 966 at `extracted`); `max_stall` is unchanged. `run_tests.sh`
now carries a boundary regression at the ratified interval: `DRAIN_CYCLES=833`
(accept on the final permitted edge) must PASS and `DRAIN_CYCLES=832` must
report `INCOMPLETE` and FAIL. Evidence is appended, not edited:
`results/run_tests_2026-12-01_issue392_drain_accept.txt`,
`results/run_mutation_2026-12-01_issue392_drain_accept.txt` (6/6 mutants killed).

## Mutation check (`results/run_mutation_2026-10-09.txt`)

`run_mutation.sh` seds broken copies (six since #392; the first five were run on 2026-10-09) of the scheduler; the testbench must
fail each: `never_urgent`, `urgent_ignores_ext_op`, `urgent_late_by_guard`,
`ptr_skips_rows`, `never_refresh`, plus `foreground_starves` (#392). The first five were killed and the baseline passed.
Disabling the eager refresh is deliberately not a mutant: it is an idle-policy
optimisation, equivalent for the deadline invariant.

## Reproduce

```
digital/refresh-scheduler/run_tests.sh       # ~35 s
digital/refresh-scheduler/run_mutation.sh    # ~100 s
```

Needs only `iverilog` (>= 12 style `-g2012`), `vvp` and `python3`.

## CI

CI: `.github/workflows/digital-regressions.yml` runs this under the pinned
Icarus Verilog (see [`digital/ci/README.md`](../ci/README.md)). Behavioral
regression only; not physical CDC, synthesis, timing or macro sign-off.

## Not covered

Synthesis, timing, sense amp, bitline/read-disturb effects, multi-bank or
row-parallel refresh, retention variation across the array, and the real
`N_ROWS`/`T_ROW` (all gated on array/periphery design).
