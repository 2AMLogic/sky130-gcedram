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
| Reference write `SN_ref` | In-deck write at the same corner: SN from 0 V, ideal 1.8 V WBL, 20 ns WWL (`REF_WB_S`, **ASSUMPTION**: the committed summary files it as `assumptions.ref_wb_s` = 2e-08; sensitivity below) | [`sim/refresh-op/README.md`](../sim/refresh-op/README.md) "Restore criterion and definitions"; `REF_WB_S` in [`gen_refresh_op.py`](../sim/refresh-op/gen_refresh_op.py) |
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
| 32 (row 3b's `ASSUMED` `N_ROWS`) | 14.00 % | 23.02 % | below 50 % on both (nominal-cell envelope) |
| 64 | 27.99 % | 46.04 % | below 50 % on both (nominal-cell envelope; 1.89 ns of headroom at deck `C_SN`) |
| 128 (graded headline, illustrative) | 55.98 % | 92.08 % | **exceeds on both** |

Row 3c grades the design's *own* `N_rows`, which is not yet chosen, so the
FAIL is a statement about 128 rows, not about the 22 ns alone: at the 32 rows
the repo's own row 3b assumes, the same graded 22 ns reads below the ceiling,
as a nominal-cell envelope only (see the nominal-cell precondition below), not
as a demonstrated pass.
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
"Not shown / limits"). The 35.63 % figure is a sensitivity reading, not a pass. It is also
basis-mixed in the same way as the headline: the same run, `FRAC` 0.95 and
14 ns over the deck's own extracted `C_SN` interval (3.058260 us) is
**58.60 %**, which **fails** the 50 % ceiling (`refresh_overhead_measured.csv`,
`EXTRACTED (layout)` row, 128 rows). The searched-minimum sense passes only on
the `ASSUMED`-`C_SN` interval.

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

### Write-path vs. interval gap (open question, not quantified here)

The 5.03 us interval is `C_SN x delta_V / I_leak` with `delta_V` = 0.9 V for a
node written to `VDD` = 1.8 V, then the 2.0x margin factor
([`sim/retention/README.md`](../sim/retention/README.md); [`retention-refresh-budget.md`](retention-refresh-budget.md)).
The measured written level never reaches 1.8 V: the NMOS write is
sub-threshold-limited with no boosted WWL, so `SN_ref` (20 ns write) is
1.13 V to 1.55 V across the ten corners. The interval's start level therefore
differs from the level the write path delivers, at **whatever `FRAC` is
graded**.

**This record does not quantify the effect on the interval.** An earlier draft
recomputed the interval with `I_leak` held at its 1.8 V `V_SN` value while the
node decays from the lower written level, and concluded that the ratified
interval is short at sf/125 C and ff/125 C (about 88 % overhead at sf/125 C).
That derivation is withdrawn: the committed `I_leak` is the 1.8 V value, and
`sim/retention/README.md` "Retention-time formula" states that the
constant-current approximation *understates* retention, because leakage falls
as `V_SN` falls. A constant-`I_leak` recomputation from a lower start level
therefore cannot establish even the sign of the interval shortfall. Doing so
needs leakage measured at the decaying `V_SN` against the shipped models, a
committed netlist and write-up, which is new simulation and outside this
record. No number is adopted from it: the ratified interval is not changed and
no overhead figure other than those in the tables above is stated. The gap is
a **write-path vs. interval item the ruling did not create**: choosing 0.95
does not cause it, and no choice of `FRAC` removes it. For reference, at
fs/27 C, one of the four corners that set the graded 22 ns, `SN_ref` is
1.13388 V, so 0.95 x `SN_ref` = 1.0772 V leaves 0.1772 V to the 0.9 V floor.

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
it. The ceiling is not moved. On the same sense basis 32 and 64 rows read below it
as a nominal-cell envelope (14.00 % and 27.99 % at the `ASSUMED` interval;
23.02 % and 46.04 % at the deck-`C_SN` interval); see the `N_rows` table above.
The 64-row deck-`C_SN` reading is inside one pulse-grid step of failing: the
per-row allowance at 64 rows is 23.89 ns, 1.89 ns above the graded 22 ns, and
the next `wb_grid` write-pulse step (7.5 ns) gives `t_row` 24.5 ns and 51.27 %.

**`REF_WB_S` sensitivity (ASSUMPTION).** The 20 ns reference write is a bench
width, not a derived quantity, and the stored level creeps with it rather than
saturating. The deck's 0.9 V-start `op1` points at `sense=10ns` (columns
`snend_v`, run `20261120T024342Z`, `refresh_op_points_20261120T024342Z.csv`)
at the four corners that set the graded 22 ns:

| corner | `SN` at 20 ns write | `SN` at 50 ns write | creep |
|---|---:|---:|---:|
| ss/27 C | 1.19405 V | 1.22984 V | +3.00 % |
| ss/125 C | 1.31775 V | 1.36357 V | +3.48 % |
| fs/27 C | 1.14810 V | 1.18549 V | +3.26 % |
| fs/125 C | 1.28157 V | 1.33032 V | +3.80 % |

The absolute bar `FRAC` x `SN_ref` therefore scales with the unlabelled-until-now
bench width, in the same way that one `FRAC` ladder step (0.95 to 0.98) moves
the grade 22 to 27 ns and 55.98 to 68.71 %. Both the ruled `FRAC` and the
reference width are assumptions that decide the grade; neither is derived here.
This record does not re-run `SN_ref` at another width.

The graded `t_row` is a **zero-mismatch, nominal-cell** figure
(`sim/refresh-op/README.md`, "Not shown: Monte Carlo or offset in the loop").
Rows 3c and 6c bound a macro over `N_rows` cells, where the worst cell sets the
refresh time; the restored-level spread under access-device Vt mismatch is not
measured anywhere in this repo, and the array bound needs that tail.
This is a grading precondition, not only a limit: until that spread is
measured, the 22 ns is a nominal-cell lower bound on the array's `t_row`.

The restore criterion is also **unevaluable at -40 C**. The committed
`sim/refresh-op` run has no `SN_ref` there, so the ruled relative criterion
(`FRAC` x `SN_ref`) cannot be applied at the cold third of row 6c's Q6-fallback
15-point grid, and a purely relative criterion certifies no absolute margin
where `SN_ref` itself falls with temperature. Row 6c grades at the >= 27 C
points only, until an `SN_ref` is measured at -40 C or an absolute SN floor is
ratified by decision record.

## Effect

- Rows 3c and 6c are graded at `FRAC` = 0.95 with 0.90 and 0.98 reported
  beside it.
- No threshold, corner set, status or committed result changes; `sim/` stays
  append-only.
- Grading preconditions that remain open and bound every figure above: the
  zero-mismatch nominal-cell `t_row` (no `N_rows` worst-cell tail), the absent
  -40 C `SN_ref`, and the unquantified write-path vs. interval question.
- Deriving the fraction from retention (option b), new simulation and
  ratifying the PROPOSED record are out of scope.
