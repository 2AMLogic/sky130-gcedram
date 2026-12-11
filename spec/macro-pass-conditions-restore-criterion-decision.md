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
| Reference write `SN_ref` | In-deck write at the same corner from 0 V with ideal 1.8 V WBL. The only reference WWL width is 20 ns (`REF_WB_S`, **ASSUMPTION**, recorded as `assumptions.ref_wb_s` = 2e-08). | [`sim/refresh-op/README.md`](../sim/refresh-op/README.md) and `REF_WB_S` in [`gen_refresh_op.py`](../sim/refresh-op/gen_refresh_op.py) |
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
has one `C_SN`. Substituting 0.672741 fF in the interval calculation gives
3.058260 us at the same testbench-geometry leakage. At 22 ns per row this
**capacitance-only sensitivity** gives **92.08 %** at 128 rows and **46.04 %**
at 64. The 1.6447-fold increase in overhead comes from the capacitance ratio
(1.106463 / 0.672741). The leakage bench uses zero junction areas and
perimeters (`AD/AS/PD/PS`). If the drawn junctions increase leakage, the
interval shortens and the overhead rises further, all else equal. The pending
`C_SN` proposal retains the ratified 5.03 us interval, so **55.98 %** grades
the 128-row example. [Capacitance proposal §3](c-sn-re-ratification-PROPOSED.md#3-downstream-numbers-moved-by-the-new-geometry-new-dated-evidence) · [Retention budget §9.2](retention-refresh-budget.md#92-evidence-snapshot-of-committed-inputs)

**Row count and timing assumptions.** The headline uses 128 illustrative
rows. Row 3b of
[`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md) uses
the `ASSUMED` `N_ROWS` = 32 (with `T_ROW` = `T_ACC` = 34 cycles). Both
columns use the committed 10 ns sense, `FRAC` 0.95 and 22 ns to release.
Using that time as the row spacing in a burst assumes the next row can start
while the released row settles.

| `N_rows` | Overhead (5.029945 us) | Capacitance-only sensitivity (3.058260 us, testbench leakage) | Against 50 % at 22 ns/row |
|---:|---:|---:|---|
| 32 (row 3b's `ASSUMED` `N_ROWS`) | 14.00 % | 23.02 % | below 50 % on both (nominal-cell envelope) |
| 64 | 27.99 % | 46.04 % | below on both with overlap. Serial settling gives 50.22 % on the shorter interval (FAIL). |
| 128 (graded headline, illustrative) | 55.98 % | 92.08 % | **exceeds on both** |

At 64 rows the shorter interval allows `0.50 × 3058.260 / 64 = 23.89 ns`
per row. The 1.89 ns margin above release assumes overlap. The bench samples
`SN(end)` at 24 ns and exercises only one row operation. Until burst overlap
is demonstrated, charging the full 2 ns settling window to each row gives
`64 × 24 ns / 3058.260 ns = 0.5022`, or 50.22 %, above the 50 % ceiling.
[Timing generator](../sim/refresh-op/gen_refresh_op.py) · [Bench limits](../sim/refresh-op/README.md#not-shown--limits)

Row 3c grades the design's own `N_rows` once chosen. The 128-row result is
the committed headline. The 32- and 64-row calculations describe nominal
cells under the stated row-spacing and leakage assumptions.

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
14 ns over the capacitance-only sensitivity interval (3.058260 us) is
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
record. The overhead calculations above use the committed intervals. The gap is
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
it. At 64 rows the 46.04 % capacitance-only reading assumes the 22 ns row
spacing in the table. Even with overlap, the next tested
write pulse (7.5 ns) gives 24.5 ns to release and 51.27 % overhead.

**Write-width proxy for the 20 ns reference assumption.** The four binding
corners have a width sweep for a refresh starting at 0.9 V. The table uses
`snend_v` for `kind=op1`, `sn_pre_v=0.9` and `sense_ns=10`.
[Committed refresh-op points](../sim/refresh-op/results/refresh_op_points_20261120T024342Z.csv)

| Corner | `op1` SN at 20 ns write | `op1` SN at 50 ns write | Increase in `op1` SN |
|---|---:|---:|---:|
| ss/27 C | 1.19405 V | 1.22984 V | +3.00 % |
| ss/125 C | 1.31775 V | 1.36357 V | +3.48 % |
| fs/27 C | 1.14810 V | 1.18549 V | +3.26 % |
| fs/125 C | 1.28157 V | 1.33032 V | +3.80 % |

At ss/27 C the 0 V-start reference measures 1.17387 V at 20 ns. The
0.9 V-start refresh measures 1.19405 V at 20 ns and 1.22984 V at 50 ns.
The +3.00 % to +3.80 % range describes only the refresh sweep. The generator
emits the reference at a single width, so the change in `SN_ref` and in the
absolute 0.95 × `SN_ref` threshold at 50 ns is unmeasured.

The graded `t_row` is a **zero-mismatch, nominal-cell** figure
(`sim/refresh-op/README.md`, "Not shown: Monte Carlo or offset in the loop").
Rows 3c and 6c bound a macro over `N_rows` cells, where the worst cell sets the
refresh time; the restored-level spread under access-device Vt mismatch is not
measured anywhere in this repo, and the array bound needs that tail.
At the four binding corners, 3 ns write pulses fail and 5 ns pulses pass,
bracketing the nominal time to release between a failing 20 ns and a passing
22 ns. The worst-cell row time in a burst remains open.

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
