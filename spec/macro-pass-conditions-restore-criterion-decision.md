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

Basis for the table: `sense_basis` `contract_10ns_sense`, `ASSUMED` `C_SN`
(1.106463 fF, 2.0x margin factor, interval 5.029945 us). It is one of **four**
bases the same run reports (two `sense_basis` values x two `C_SN` values). The
`C_SN` axis is covered below. The `sense_basis` axis has a second value:
`min_searched_sense` (the shortest SENSE that decides correctly), where, at
`FRAC` 0.95 and `ASSUMED` `C_SN`, `t_row_refresh_op` = 14 ns and 128 x 14 ns /
5.029945 us = **35.63 %**, which **meets** the 50 % ceiling
(`refresh_overhead_measured.csv`, run `20261120T024342Z`;
[`sim/refresh-op/README.md`](../sim/refresh-op/README.md) "Slowest restricted
corner and 3c" tabulates the same 14 ns / 35.6 % row). The graded row is
therefore a FAIL on the contract basis only, not on every basis. The contract
10 ns sense instant is the grading basis because the searched minimum SENSE
is a property of the deck (ideal drivers, 100 mV reference separation, zero
mismatch, 0.9 V pre-read), not a design claim: random offset would raise it,
and the contract's 10 ns is the safer basis (`sim/refresh-op/README.md`,
"Not shown / limits"). The 35.63 % figure is a sensitivity reading, not a pass.

| `FRAC` | Role | Slowest corner(s), all tied at the maximum | `t_row_refresh_op` | Overhead at 128 rows | Against 50 % ceiling |
|---|---|---|---:|---:|---|
| 0.90 | sensitivity | tt/125 C, ss/125 C, fs/27 C, fs/125 C | 19 ns | 48.35 % | below |
| **0.95** | **graded** | ss/27 C, ss/125 C, fs/27 C, fs/125 C | **22 ns** | **55.98 %** | **FAIL (exceeds)** |
| 0.98 | sensitivity | fs/27 C, fs/125 C | 27 ns | 68.71 % | exceeds |

The summary's `slowest_corner` field names one member of each tie. Process
(ss/fs) sets the maximum; temperature does not distinguish the tied corners
at 0.95.

Second basis, same run and CSV, `FRAC` 0.95, `EXTRACTED (layout)` `C_SN`
(0.672741 fF, interval 3.058260 us): **92.08 % at 128 rows and 46.04 % at 64
rows**. Row 3b already cites both intervals. The 55.98 % figure is therefore
specific to the `ASSUMED`-`C_SN` basis.

### Coupling between the graded level and the interval (caveat)

The 5.03 us interval is `C_SN x delta_V / I_leak` with `delta_V` = 0.9 V for a
node written to `VDD` = 1.8 V, then the 2.0x margin factor
([`sim/retention/README.md`](../sim/retention/README.md); [`retention-refresh-budget.md`](retention-refresh-budget.md)).
The graded restored '1' is lower than that: 0.95 x `sn_ref_v` 1.55171 V
(sf/125 C) = 1.4741 V. From 1.4741 V only 0.5741 V of droop remains to the
0.9 V floor, so, if the interval were recomputed from that start level,
1.106463 fF x 0.5741 V / 9.89888e-11 A = 6.42 us, 3.21 us after the 2.0x
margin, and 128 x 22 ns / 3.21 us would be about 88 %, not 55.98 %. This record
does not adopt that figure: deriving `FRAC` from retention (option b) stays
rejected and the interval is not changed. It is stated so that 55.98 % is not
read as consistent with the criterion it certifies; the disclosure makes the
FAIL worse, not better.

### Comparison

No public conventional-2T refresh-overhead figure is cited here to support or
contextualise 55.98 %; none was sourced for this record.

**The ruling does not make row 3c pass.** At the graded 95 %, the illustrative
128 rows are 55.98 % against the 50 % ceiling and are reported as exceeding
it. The ceiling is not moved. On the same basis 64 rows meet it (28.0 % in the
`sim/refresh-op/README.md` table, `ASSUMED`-`C_SN` basis; 46.04 % on the extracted basis).

## Effect

- Rows 3c and 6c are graded at `FRAC` = 0.95 with 0.90 and 0.98 reported
  beside it.
- No threshold, corner set, status or committed result changes; `sim/` stays
  append-only.
- Deriving the fraction from retention (option b), new simulation and
  ratifying the PROPOSED record are out of scope.
