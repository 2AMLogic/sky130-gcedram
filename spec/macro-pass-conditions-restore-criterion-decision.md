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

Basis for the table: `sense_basis` `contract_10ns_sense`, `FRAC` 0.95, and
the **`ASSUMED` `C_SN` interval** (1.106463 fF, 2.0x margin factor, interval
5.029945 us) used as the *denominator* of the overhead. **That headline is
basis-mixed.** The measured `t_row_refresh_op` comes from the refresh-op deck,
which has exactly one storage-node capacitance, the **extracted** one
(`C_SN` = 6.72741e-16 F, `sim/refresh-op/refresh_op.spice` line 28), while the
5.029945 us interval is derived from the **ASSUMED** 1.106463 fF. `C_SN` is
therefore an axis of the *interval derivation* (the CSV carries one row family
per `C_SN` basis), **not** a basis the simulation run itself reports: the run
has one `C_SN`. The self-consistent reading, measured 22 ns over the interval
derived from the deck's own `C_SN`, is the 3.058260 us interval, i.e.
**92.08 %** at 128 rows (46.04 % at 64 rows), a larger FAIL than the 55.98 %
headline. The 55.98 % is kept as the graded headline because row 3c's
`refresh_interval` is the ratified-cited 5.03 us; it is the optimistic reading
of the mixed pair and must not be read as the self-consistent one.

**`N_rows` is the lever that decides the FAIL, and it is not declared by this
record.** The figures use 128 rows, an *illustrative* value; row 3b of
[`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md) uses
the `ASSUMED` `N_ROWS` = 32 (with `T_ROW` = `T_ACC` = 34 cycles). Same CSV,
same run, same `contract_10ns_sense` / `FRAC` 0.95 / `ASSUMED` `C_SN`
family, same graded 22 ns:

| `N_rows` | Overhead (5.029945 us) | Overhead (3.058260 us, deck `C_SN`) | Against 50 % |
|---:|---:|---:|---|
| 32 (row 3b's `ASSUMED` `N_ROWS`) | 14.00 % | 23.02 % | meets on both |
| 64 | 27.99 % | 46.04 % | meets on both |
| 128 (graded headline, illustrative) | 55.98 % | 92.08 % | **exceeds on both** |

Row 3c grades the design's *own* `N_rows`, which is not yet chosen, so the
FAIL is a statement about 128 rows, not about the 22 ns alone: at the 32 rows
the repo's own row 3b assumes, the same graded 22 ns **meets** the ceiling.
The 128-row figure stays the graded headline because it is the committed one
and no row count is ratified; the 32- and 64-row figures are reported beside
it, as the sense and `C_SN` sensitivities are.

The `sense_basis` axis has a second value:
`min_searched_sense` (the shortest SENSE that decides correctly), where, at
`FRAC` 0.95 and `ASSUMED` `C_SN`, `t_row_refresh_op` = 14 ns and 128 x 14 ns /
5.029945 us = **35.63 %**, which **meets** the 50 % ceiling
(`refresh_overhead_measured.csv`, run `20261120T024342Z`;
[`sim/refresh-op/README.md`](../sim/refresh-op/README.md) "Slowest restricted
corner and 3c" tabulates the same 14 ns / 35.6 % row). The graded row is
therefore a FAIL on the contract sense basis at 128 rows only, not on every
basis. The contract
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

The 92.08 % / 46.04 % figures above use the `EXTRACTED (layout)` interval
(0.672741 fF, 3.058260 us), which row 3b already cites beside the ASSUMED
one. The 55.98 % figure is specific to the `ASSUMED`-`C_SN` interval.

### Write-path vs. interval gap (caveat, independent of `FRAC`)

The 5.03 us interval is `C_SN x delta_V / I_leak` with `delta_V` = 0.9 V for a
node written to `VDD` = 1.8 V, then the 2.0x margin factor
([`sim/retention/README.md`](../sim/retention/README.md); [`retention-refresh-budget.md`](retention-refresh-budget.md)).
The measured written level never reaches 1.8 V: the NMOS write is
sub-threshold-limited with no boosted WWL, so `SN_ref` (20 ns write) is
1.13 V to 1.55 V across the ten corners. The interval's `delta_V` therefore
presumes a start level the write path does not deliver, at **whatever `FRAC`
is graded**. Recomputing the interval from the start level, using the
retention-budget `I_leak` of each corner
(`sim/leakage/results/leakage_results.csv`), `C_SN` 1.106463 fF and the 2.0x
margin, at the two corners where it falls shortest:

| Corner | `I_leak` (A) | `SN_ref` (V) | Interval at `FRAC` 0.95 | Interval at `FRAC` 1.00 | vs 5.03 us |
|---|---:|---:|---:|---:|---|
| sf/125 C | 9.898880e-11 | 1.55171 | 3.21 us | 3.64 us | short at both |
| ff/125 C | 6.625805e-11 | 1.4991 | 4.38 us | 5.00 us | short at both |

(for example `1.106463e-15 x (1.55171 - 0.9) / 9.89888e-11 / 2` = 3.64 us.) No
`FRAC` in [0.90, 1.00] makes the ratified interval coherent with the measured
written level at these two corners. At sf/125 C and `FRAC` 0.95, 128 x 22 ns /
3.21 us would be about 88 %, not 55.98 %. This is a **write-path vs. interval
item the ruling did not create**: choosing 0.95 does not cause it, and no
choice of `FRAC` removes it. This record does not adopt the recomputed
intervals: deriving `FRAC` from retention (option b) stays rejected and the
interval is not changed. It is stated so that 55.98 % is not read as
consistent with the written level it certifies; the disclosure makes the FAIL
worse, not better. The sf/125 C level used above is the highest of the ten
(the corner that sets the budget's `I_leak`); at fs/27 C, one of the four
corners that set the graded 22 ns, `SN_ref` is 1.13388 V, so
0.95 x `SN_ref` = 1.0772 V leaves 0.1772 V to the 0.9 V floor.

### Controller-waveform evidence (open contract question)

The graded 22 ns comes from `sim/refresh-op`, whose ideal analog sequence is
the control that restores 10/10 at every `FRAC`. The committed controller
waveform does not: [`sim/refresh-replay/README.md`](../sim/refresh-replay/README.md)
records that "the unmodified RTL waveform does not restore the stored level at
any of the 10 corners" (0/10 at `FRAC` 0.90, 0.95 and 0.98; `rtl_hold` worst
ratio 0.87 of `SN_ref`), reaching 10/10 only under the `rwl_late_hold` /
`combined_hold` variants. So 22 ns is a property of the ideal analog sequence,
not yet a demonstrated controller-achievable time; row 6c (refresh closure on
the extracted macro) depends on closing that replay question. That study is
historical (its README flags a pre-#293 device and no worker PDK stamp), and
this record neither re-runs nor re-grades it.

### Comparison

No public conventional-2T refresh-overhead figure is cited here to support or
contextualise 55.98 %; none was sourced for this record.

**The ruling does not make row 3c pass.** At the graded 95 %, the illustrative
128 rows are 55.98 % against the 50 % ceiling and are reported as exceeding
it. The ceiling is not moved. On the same sense basis 32 and 64 rows meet it
(14.00 % and 27.99 % at the `ASSUMED` interval; 23.02 % and 46.04 % at the
deck-`C_SN` interval); see the `N_rows` table above.

The graded `t_row` is a **zero-mismatch, nominal-cell** figure
(`sim/refresh-op/README.md`, "Not shown: Monte Carlo or offset in the loop").
Rows 3c and 6c bound a macro over `N_rows` cells, where the worst cell sets the
refresh time; the restored-level spread under access-device Vt mismatch is not
measured anywhere in this repo, and the array bound needs that tail.

## Effect

- Rows 3c and 6c are graded at `FRAC` = 0.95 with 0.90 and 0.98 reported
  beside it.
- No threshold, corner set, status or committed result changes; `sim/` stays
  append-only.
- Deriving the fraction from retention (option b), new simulation and
  ratifying the PROPOSED record are out of scope.
