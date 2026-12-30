# Bringing refresh overhead under 50 % at 128 rows (issue #618)

A study on committed data. It runs **no new simulation**, changes **no spec
row**, designs no bank, and does not lift the hold on PR #585.

```bash
python3 -I sim/refresh-reduction/study.py --out-dir <new dir>   # never overwrites results/
python3 -I sim/refresh-reduction/test_study.py
```

Results: `results/refresh_reduction_20261120T024342Z.csv` (every option, both
intervals) and `.json` (phase split, row-time bounds, inputs). The basis is the
`sim/refresh-op` run `20261120T024342Z` at 0.95 restore, and the two intervals
in `sim/refresh-overhead/results/refresh_overhead_measured.csv`: 5.03 us
(assumed `C_SN`) and 3.058 us (extracted `C_SN`).

## Conclusion

**Recommended: two independently refreshed banks of 64 rows**, keeping the
22 ns row time (10 ns contract sense). The number compared with 50 % is
**per-bank** unavailability.

| 128 rows, 22 ns | 5.03 us | 3.058 us |
|---|---:|---:|
| one bank (today) | 55.98 % | 92.08 % |
| **two banks, per bank** | **27.99 %** | **46.04 %** |
| four banks, per bank | 14.00 % | 23.02 % |

This is **conditional, not demonstrated**:

* The 22 ns was simulated on a 4-row column with `C_RBL` = 10 fF. A 64-row
  bitline extrapolates to 15.3 fF (linear scaling of the 4-row extraction), and
  the row time at that load has not been simulated.
* On 3.058 us, two banks stay under 50 % only while the row time is at most
  23.89 ns, a margin of 1.89 ns.
* Four banks of 32 rows keep the extrapolated load (7.6 fF) inside the simulated
  10 fF and leave far more margin, at three times the added latch area.

**The ratified formula cannot express this as written.** Section 7 of
`spec/retention-refresh-budget.md` defines `N_rows` as the array's row count, so
it reads 55.98 % / 92.08 % however the array is banked. A decision record would
have to (a) define `N_rows` in the formula and row 3c as rows per independently
refreshed bank, (b) say that the per-bank figure is the one bounded, and
(c) require that a bank stays accessible while another refreshes. This study
leaves that to the decision record.

## 1. Shorter row time

The 22 ns splits as follows:

| Phase | ns | Status |
|---|---:|---|
| precharge on | 2 | assumed |
| precharge gap | 2 | assumed |
| sense | 10 | searched in simulation (0.5, 1, 2, 5, 10 ns) |
| latch delay | 1 | assumed |
| write pulse | 5 | searched in simulation (0.2 to 50 ns grid) |
| guard | 2 | assumed |

At 0.95 restore the slowest write pulse is 5 ns, and 3 ns fails. At the 10 ns
sense setting `ss`/27, `ss`/125, `fs`/27 and `fs`/125 C all need 5 ns in this
run (the issue lists the last three). One bank of 128 rows needs a row time of
at most 19.65 ns (5.03 us) or 11.95 ns (3.058 us).

| Row time | basis | 5.03 us | 3.058 us |
|---|---|---:|---:|
| 22 ns (10 ns sense) | simulated | 55.98 % | 92.08 % |
| 18.5 ns (10 ns sense, fixed phases halved) | **estimate** | 47.1 % | 77.4 % |
| 14 ns (2 ns sense) | simulated | 35.63 % | 58.60 % |
| 10.5 ns (2 ns sense, fixed phases halved) | **estimate** | 26.7 % | 43.95 % |

* At the 10 ns sense setting, 3.058 us is out of reach: sense plus a write pulse
  longer than 3 ns already exceeds 13 ns, even with every fixed phase at zero.
* The 2 ns sense results come from a deck with no mismatch, so they are not a
  safe basis (see `sim/refresh-op/README.md`).
* The "halved" rows hold the write pulse at 5 ns and assume restore is
  unaffected. The decks use ideal switches, so the real floor of those phases
  depends on a driver design that does not exist.

**The planned confirmation run did not happen.** A finer-pulse, halved-phase,
heavier-bitline grid at all 10 corners was submitted to the batch fleet
repeatedly on 2026-12-25 with `--wait-for-capacity 600`. Each attempt that
finished was refused (instance cap or shared vCPU budget). It was not run
locally, and its unrun deck is not committed.

**Negative control.** The study test checks two recorded outcomes at 0.95
restore. Every stored-1 case failed with the 0.2 ns control pulse. At both
2 ns and 10 ns sense times, the 3 ns write pulse failed at four of ten corners.

## 2. Banked refresh

`B` banks, `N` total rows, row time `t`, interval `I`:

* a **given bank** is unavailable `u = (N / B) * t / I`;
* the **whole macro** is unavailable `u` if all banks refresh together, or
  `max(0, B*u - (B-1))` if their refreshes are evenly staggered (`u` for `B` = 1).

| 128 rows, 22 ns | per bank | whole macro, together | whole macro, staggered |
|---|---:|---:|---:|
| B = 2, 5.03 us | 27.99 % | 27.99 % | 0 % |
| B = 2, 3.058 us | 46.04 % | 46.04 % | 0 % |
| B = 4, 5.03 us | 14.00 % | 14.00 % | 0 % |
| B = 4, 3.058 us | 23.02 % | 23.02 % | 0 % |

**Access-conflict assumption:** an access to the refreshing bank waits, and an
access to any other bank proceeds. The staggered 0 % only says some bank is
always free. It does not help an access whose address is in the busy bank,
which is why the per-bank figure is the one compared with 50 %. A stream aimed
at one bank sees that figure whatever the schedule.

Each bank needs its own bitlines, sense latches, decode and refresh sequencing.
`digital/refresh-scheduler/refresh_sched.v` schedules one bank, so two banks
need a second instance or a change. Neither is designed or checked here.

## 3. Fewer rows per bitline

All at 22 ns. "Added area" is sense latches only, per column.

| Rows per bitline | Total rows | Segments refresh | 5.03 us | 3.058 us | Added area |
|---:|---:|---|---:|---:|---|
| 128 | 128 | (one segment) | 55.98 % | 92.08 % | 0 |
| 64 | 128 | in parallel | 27.99 % | 46.04 % | 159.85 um^2 (21.6 %) |
| 32 | 128 | in parallel | 14.00 % | 23.02 % | 479.54 um^2 (64.8 %) |
| 64 or 32 | 128 | one row at a time, no independent access | 55.98 % | 92.08 % | as above |
| 64 | falls to 64 | (one segment) | 27.99 % | 46.04 % | 0 |
| 32 | falls to 32 | (one segment) | 14.00 % | 23.02 % | 0 |

Splitting bitlines helps only if segments refresh independently: in parallel, or
as the banks of option 2. Letting total rows fall cuts capacity to a half or a
quarter.

The area percentage is against the drawn cell area of a 128-row column
(5.7812 um^2 per bit, `layout/results/density_20261028_v244.json`). It is a
**partial estimate**. The latch (12.23 x 13.07 um, `layout/README.md`) is 4.1
column pitches wide, and precharge, write driver, decode and routing are not
counted.

## Comparison

| Option | 5.03 us | 3.058 us | Cost and open risk |
|---|---|---|---|
| shorter row, 10 ns sense | estimate only | cannot reach 50 % | driver design for the fixed phases |
| shorter row, 2 ns sense | already under at 14 ns | estimate only | mismatch could break the short sense |
| **two banks** | under | under, 1.89 ns margin | +1 latch per column, bank decode and scheduling, spec definition |
| four banks | under | under | +3 latches per column |
| fewer total rows (64) | under | under | half the capacity |
