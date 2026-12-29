# PROPOSED decision record: four-row refresh test interval from device-inclusive capacitance (issue #208)

> **STATUS: PROPOSED. NOT RATIFIED.** This document ratifies nothing and
> changes no ratified value. It writes the operator-selected option (a) of
> issue #208 in the form the two-key process (`ratification/ee-key/`,
> `ratification/market-key/`) can review. Until the operator ratifies,
> [`retention-refresh-budget.md`](retention-refresh-budget.md)
> Sections 5 and 7 stand as written (retention ~10.06 us, refresh interval
> upper bound ~5.03 us). Both keys must review the revised head and the
> owner must sign off before merge.
> The calculations below use committed evidence and published measurements.

Issue #208. Evidence: PR #214, with #161 (wiring-only compact `C_SN`) and #89
(Section 9 of the ratified record) upstream of it. Operator direction
(2026-10-24, issue #208): the decision goes through spec ratification, with
the key reviews first as input, then operator ratification.

## 1. Ratified values preserved (not touched by this record)

From [`retention-refresh-budget.md`](retention-refresh-budget.md) (RATIFIED):
2T topology; worst-case retention ~10.06 us (`sf`, 125 C, `C_SN` 1.106463 fF
ASSUMED, `delta_V` = `VDD`/2 = 0.9 V ASSUMED, `I_leak` 9.898880e-11 A);
refresh-interval upper bound ~5.03 us (2x margin ASSUMPTION); the refresh
bandwidth formula. This record proposes replacing the retention and
refresh-interval figures only if ratified, and only with the values in
Section 4.

## 2. Why the ratified figure is in question

The ratified `C_SN` is an assumption made before any layout existed. Since
then, extraction (#7, #80, #161) has measured wiring-only capacitance
(0.317 fF on the compact v2 limiting node, 2.69 us), and #214 added the
device terms with the BSIM models in the loop (hold-droop slope over the
`delta_V` window, extracted netlist, quiet neighbours, ideal drivers, global
corners). Section 9.6 item 2 of the ratified record named this as the
missing evidence.

## 3. Evidence (read from committed files)

The compact-v2 extracted 4×4 array and its geometry-matched leakage deck
were rerun on open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(sky130A) with ngspice 47. Each sweep covers tt, ss, ff, sf and fs at
−40, 27 and 125 °C. The reduction pairs the two measurements at each point
and selects the shortest retention estimate for idle variant `p` across the grid.
[Capacitance report](../sim/retention/results/klt_report_20261221T1623Z.json.gz),
[leakage report](../sim/leakage/compact-geometry/results/klt_report_20261221T1623Z.json),
and [per-corner reduction](../sim/retention/results/compact_device_c_sn_20261221T1623Z.json).

The droop deck measures charge over the 1.0 to 0.1 V storage-node window
using a 50 nA test current. The leakage deck separately measures the off
access NFET with its drain at 1.8 V. Using that leakage throughout the
assumed 0.9 V swing gives the **constant-current estimate**
`t = C_eff × 0.9 V / I_leak`. A physical retention bound would require total storage-node discharge
current over that window during an unforced hold.

| Case at `sf`, 125 °C | Limiting node | `C_SN` (fF) | Estimated retention (us) |
|---|---|---:|---:|
| Wiring only (#161) | `$32` | 0.317 | 2.69 |
| `p`, idle bias, extracted poly term removed | `$32` | 0.759 | **6.45** |
| `a`, idle bias, extracted wiring retained | `$32` | 0.937 | 7.96 |
| `b`, read terminals grounded | `$25` | 1.109 | 9.42 |
| Ratified reference, assumed capacitance and legacy leakage | — | 1.106 | 10.06 |

The compact leakage at this limiting corner is 105.95 pA. The ideal 1 fF
control reads 1 fF at every point, and the fivefold slower discharge agrees
within 0.31%. Wiring-only capacitance ≤ `p` ≤ `a` throughout the sweep.
The idle cases bracket the possible overlap between extracted poly and
modelled channel capacitance. Case `b` measures a separate bias sensitivity.

The October compact runs requested `f6eeac7` and the workers reported
`c6d73a3`. The December runs use the project pin on the simulation host
for both measurements. The November pin-matched leakage rerun (#377)
covered baseline geometry. [Historical study](../sim/retention/README.md).

## 4. Proposal: option (a)

Select **~3.22 us between refreshes of the same row** for the compact
four-row test. The lower idle capacitance gives a 6.45 us constant-current
retention estimate. Applying the assumed 2x margin gives
`6.4495 / 2 = 3.22475 us`. Applying the same margin to the upper idle
case gives `7.96 / 2 ≈ 3.98 us`. Selecting the shorter interval
accommodates either poly interpretation in the test schedule.

**Cost, stated plainly.** The test schedules each row for refresh ~1.56x as often as
under the ratified 5.03 us bound (5.029945 / 3.22475). The bandwidth overhead
formula of Section 7 of the ratified record scales by the same factor for a
given row count and row time. Issue #208's option text says "3x refresh
bandwidth versus 10.06 us"; that compares a retention time with a refresh
interval. On the like-for-like basis (refresh interval to refresh interval)
the factor is 1.56x. The 3.1x figure is the mismatched comparison: it is the
ratified retention time (10.06 us) divided by the new refresh interval
(3.22 us), not a ratio of like quantities. Because interval = retention / 2,
the ratio of the two retention times (10.06 / 6.45) is also 1.56x. The
reviewers should rule on the 1.56x figure.

**Scope of the 2x margin.** The global-corner sweeps exclude local access-device Vth mismatch.
The 2x factor is an experiment assumption. Extending it to array-wide
mismatch would require a measured leakage distribution. The pinned model text gives
sigma(Vth) of about 55 mV for a 0.42/0.15 um `nfet_01v8`
(`sim/sense-mismatch/README.md`, "Mismatch model availability"). At `sf` /
125 C, kT/q is about 34.3 mV, and with an assumed slope factor n = 1.3-1.5 a
1-sigma Vth shift multiplies subthreshold leakage by roughly 2.9-3.4x (a hand
estimate from model text, not a simulation). The 2x margin is therefore
consumed at about 0.56-0.65 sigma, and a 3-sigma cell leaks roughly 25-40x
more. A macro refresh interval needs mismatch-inclusive leakage evidence (for
example a leakage Monte Carlo of the access device at `sf_mm` / 125 C via the
`klt sim` `monte_carlo` path, sized from its tail at the macro bit count) and
is expected to be materially shorter than 3.22 us. That evidence is not part
of this PR.

The compact-v2 capacitance sweep holds neighbours quiet. Establishing
functional retention requires reading and restoring the compact array at
the selected interval, including the effects of neighbour activity.
The separate four-row closed-loop study passed ten cycles at 2.5 us across
all ten tested corners. At 5.03 us, 6 of 32 row/pattern combinations failed
on the first read at `sf` / 125 C. That study used a different column model
and did not test 3.22 us. [Closed-loop results](../sim/closed-loop-refresh/README.md).

### Published refresh periods and intended use

| Silicon measurement | Reported refresh period | Period divided by 3.22475 us |
|---|---:|---:|
| Chun et al., 192 kb asymmetric 2T, 65 nm LP, 1.1 V, 85 C, 99.9% bit yield. [IEEE JSSC](https://doi.org/10.1109/JSSC.2011.2168729) | 110 us | 34.1× |
| Chun et al., 128 kb 2T1C with a PMOS coupling capacitor, 65 nm LP, 1.1 V, 85 C. [IEEE JSSC](https://doi.org/10.1109/JSSC.2012.2206685) | 500 us | 155.1× |

The 34–155× gap is a comparison of refresh periods. The asymmetric 2T chip
pairs a PMOS write device with an NMOS read device and reports silicon yield.
The 2T1C chip adds a capacitor. Our 1.8 V, 125 C estimate uses a simulated quiet cell and an
assumed 2x margin. These differences limit the comparison. No measured
temperature correction or compact-array yield result closes the gap.

For the four-row experiment, serial refresh occupies about **4.2%** of the
available time at 3.22475 us under the deck's **assumed 34 ns per row**
(4 × 34 / 3224.75). At that row time, nine whole rows fit within 10%
overhead, 95 rows reach saturation, and 128 rows would require 135% of
the available time. These are scheduling estimates. A shorter interval
for mismatch or a slower row operation increases each percentage. The separate
four-row refresh-op simulation gives 22 ns at a 10 ns sense time and 95%
restore. Substituting that time gives 2.7% for four rows and 87% for 128.
Both projections depend on how long a row takes in the target array.
[Refresh-overhead formula and 34 ns scenario](../sim/refresh-overhead/README.md).

That cost is acceptable for characterizing a 16-bit layout: the experiment
can reserve refresh time while testing the drawn cell's 1.399 um² pitch
area (0.676× the quoted sky130 SRAM cell). Including the tap ring, the 4×4
array costs 1.373× that SRAM cell area per bit. Option (a) therefore applies
only to the research array. [Density comparison, addendum A.2](density-vs-sram.md).

Extending this result to a macro requires array retention at a stated yield
and temperature, and demonstrated read/restore bandwidth at the intended row
count. The market reviewer referred the relaxed targets to the operator
because the public silicon comparisons do not establish competitiveness.
[Market review on the preceding head](https://github.com/2AMLogic/sky130-gcedram/pull/223#issuecomment-7916246171).

## 5. Options not adopted (with their evidence)

| Option | Why not, on the committed evidence |
|---|---|
| (b) one more study to decide the poly double count | The constant-current estimates span 6.45–7.96 us. Deciding the poly overlap moves the corresponding 2x-margin test interval from ~3.2 us to at most ~4.0 us, for another measurement round, and would still sit below the ratified 5.03 us. It stays available as a later tightening; (a) does not preclude it. |
| (c) add explicit storage capacitance | Restoring 10.06 us needs a `C_SN` of 1.184 fF at `I_leak` = 1.0595e-10 A (per `sim/retention/README.md`), about 0.43 fF above the lower bound `p` (0.759 fF) and about 0.25 fF above `a`, i.e. 0.25-0.43 fF across the bracket. It changes the cell, spends the density the compaction in #100 bought and reopens layout and the README density requirement. |
| Keep 10.06 us unchanged | Both idle-bias estimates at the limiting corner fall below 10.06 us. Even grounding the read terminals gives an estimate of only 9.42 us. |

## 6. If ratified, the edits that follow (not made by this PR)

* Section 5 of `retention-refresh-budget.md` would record the 6.45 us
  constant-current estimate for compact-v2 characterization, with the
  capacitance, leakage bias and assumed voltage window from Section 3.
  Section 7 would record 3.22 us as the **selected four-row test interval**
  under the assumed 2x margin. Array yield and read/restore at that
  interval still require functional evidence. Mark the scope of the
  superseded figures in both sections.
* A new append-only row in `retention_results.csv`. Existing rows are not
  edited.
* Re-statement of the Section 9 caveats that this evidence resolves
  (9.6 item 2).

## 7. Required ratification keys

Neither key is signed by this document or by #208.

| Key | Required decision |
|---|---|
| `ee-key` | accept or reject the evidence in Section 3 for the 6.45 us constant-current estimate; rule on using the lower end of the bracket while the double count is open; rule on the 2x refresh margin staying unchanged, given that it does not absorb access-device Vth mismatch (Section 4); confirm the 1.56x cost reading in Section 4 |
| `market-key` | Assess whether the four-row research use justifies the 34–155× refresh-period gap and 1.56× refresh cost. Weigh the drawn-cell and array areas separately. The commercial macro claim stays open. |
| operator | Review both independent verdicts on the revised head, then decide whether to ratify the scoped proposal. Merge requires owner sign-off. |

## 8. Next increment

On ratification, make the edits in Section 6. Before extending the claim to a
macro, measure the mismatch tail at the target bit count, and demonstrate correct repeated
reads and write-back at the proposed interval under neighbour activity.
