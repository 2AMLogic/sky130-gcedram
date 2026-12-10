# Decision record: restore criterion for refresh rows 3c and 6c (issue #578)

**Decision record, not a spec change.** It changes no threshold (the 50 %
ceiling and the 5.03 us interval stay), corner set, waiver or ratified value.
It records one operator ruling on how rows 3c and 6c of
[`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md) are
graded; that record stays **PROPOSED, NOT RATIFIED**. Related: #386.

## Question

Rows 3c and 6c need a measured `t_row_refresh_op`, and that time depends on
what counts as a restored storage node. The written level creeps up with
write-pulse width without saturating inside 50 ns
([`sim/refresh-op/README.md`](../sim/refresh-op/README.md)), so "restored" is
a fraction `FRAC` of a reference level `SN_ref`. Which `FRAC` grades the rows?

## Ruling

Operator ruling, 2026-12-09 (attended `/fleet:decide`, round `20261209-r33`,
question `r33-q87`, issue #578): **option a. Grade rows 3c and 6c at 95 % of
`SN_ref`, matching the committed bench headline, and report the 90 % and
98 % figures beside it for sensitivity.**

Rejected: option b (derive the fraction from retention) and option c.

The 0.95 is **ruled, not derived**: it has no independent physical basis in
this repo. The 90 % and 98 % figures stay as reported sensitivity, not as
alternative gradings.

## Definitions the grading uses

Each is stated once here, with its source.

| Item | Definition | Source |
|---|---|---|
| Reference write `SN_ref` | In-deck write at the same corner: SN from 0 V, ideal 1.8 V WBL, 20 ns WWL | [`sim/refresh-op/README.md`](../sim/refresh-op/README.md) "Restore criterion and definitions"; `REF_WB_S` in [`gen_refresh_op.py`](../sim/refresh-op/gen_refresh_op.py) |
| Restored '1' | Decision correct and `SN(end)` >= `FRAC` x `SN_ref` | same README section; [`analyze_refresh_op.py`](../sim/refresh-op/analyze_refresh_op.py) |
| Restored '0' | Decision correct and `SN(end)` <= 50 mV | same README section; `zero_max_v` in the committed summary |
| Sampling instant | `SN(end)` is read `T_MEAS_S` = 2 ns after the release edge (WWL fall + `T_GUARD_S` 2 ns), so that RWL coupling has settled | `times()` and `T_MEAS_S` in [`gen_refresh_op.py`](../sim/refresh-op/gen_refresh_op.py); the bench defines it unambiguously, so no ASSUMPTION label is added beyond that of the fixed 2 ns itself |

## Evidence

Committed 10 ns-sense (contract) basis, run `20261120T024342Z`, 10 corners
(tt/ss/ff/sf/fs x 27/125 C), 128 rows (illustrative `N_rows`), interval
5.03 us. Worst complete refresh and overhead, from
[`refresh_op_summary_20261120T024342Z.json`](../sim/refresh-op/results/refresh_op_summary_20261120T024342Z.json)
(`slowest_corner_t_row_refresh_op_contract_sense_10ns`) and
[`refresh_overhead_measured.csv`](../sim/refresh-overhead/results/refresh_overhead_measured.csv):

| `FRAC` | Role | Slowest corner | `t_row_refresh_op` | Overhead at 128 rows | Against 50 % ceiling |
|---|---|---|---:|---:|---|
| 0.90 | sensitivity | tt/125 C | 19 ns | 48.35 % | below |
| **0.95** | **graded** | ss/125 C | **22 ns** | **55.98 %** | **FAIL (exceeds)** |
| 0.98 | sensitivity | fs/125 C | 27 ns | 68.71 % | exceeds |

**The ruling does not make row 3c pass.** At the graded 95 %, the illustrative
128 rows are 55.98 % against the 50 % ceiling and are reported as exceeding
it. The ceiling is not moved. On the same basis 64 rows meet it (28.0 % in the
`sim/refresh-op/README.md` table).

## Effect

- Rows 3c and 6c are graded at `FRAC` = 0.95 with 0.90 and 0.98 reported
  beside it.
- No threshold, corner set, status or committed result changes; `sim/` stays
  append-only.
- Deriving the fraction from retention (option b), new simulation and
  ratifying the PROPOSED record are out of scope.
