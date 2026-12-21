# PROPOSED decision record: shorter refresh interval on the device-inclusive retention bound (issue #208)

> **STATUS: PROPOSED. NOT RATIFIED.** This document ratifies nothing and
> changes no ratified value. It writes the operator-selected option (a) of
> issue #208 in the form the two-key process (`ratification/ee-key/`,
> `ratification/market-key/`) can review. Until the operator ratifies,
> [`retention-refresh-budget.md`](retention-refresh-budget.md)
> Sections 5 and 7 stand as written (retention ~10.06 us, refresh interval
> upper bound ~5.03 us). `sim/retention/results/retention_results.csv` and
> every other committed result are untouched. Before this PR can merge,
> both keys must review the revised head and the owner must sign off.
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

Source: [`sim/retention/results/compact_device_c_sn_20261022T0533Z.json`](../sim/retention/results/compact_device_c_sn_20261022T0533Z.json)
(15/15 PVT points through one `klt sim` batch request; reproduction recipe
in [`sim/retention/README.md`](../sim/retention/README.md)). Worst case,
`sf` / 125 C, limiting node `$32`, geometry-matched compact v2 `I_leak`
1.0595e-10 A, `delta_V` = 0.9 V (ASSUMPTION):

| Case | `C_SN` (fF) | Retention (us) |
|---|---|---|
| Wiring only (#161) | 0.317 | 2.69 |
| `p`: devices, extracted poly term removed (lower) | 0.759 | **6.45** |
| `a`: devices on top of extracted wiring (upper) | 0.937 | 7.96 |
| `b`: as `a`, read terminals grounded (bounding bias, not the idle bias) | 1.109 | 9.42 |
| Ratified (assumed `C_SN` 1.106 fF, legacy-geometry leakage) | 1.106 | 10.06 |

Controls: an ideal 1 fF capacitor reads exactly in the same batch; a 5x lower
test current agrees within 0.31 %; `wiring only <= p <= a` at every point.
The channel-poly double count is **bracketed, not decided**: whether the
extractor's poly term overlaps the channel is still open.

The compact-v2 studies requested open_pdks `f6eeac7`. The worker reported
`c6d73a3` for both the capacitance batch (`not_comparable`) and the
geometry-matched leakage batch (`mismatch`). A local `sf` / 125 C check
reproduced the three capacitances to four decimal places. The later
stamp-matched leakage run (#377) qualifies the baseline geometry. The 6.45 us
estimate still uses the October compact-v2 leakage. Qualifying that estimate
on the project pin requires matching evidence for the compact geometry.
[Compact leakage report](../sim/leakage/compact-geometry/results/klt_report_20261020T1716Z.json)
and [retention study and pin checks](../sim/retention/README.md).

## 4. Proposal: option (a)

Use the **conservative bound `p` = 6.45 us** at `sf` / 125 C as the
characterization budget for the compact 4×4 research array.
At the ratified 2x margin ASSUMPTION:

```
refresh_interval (2x margin) = 6.4495 us / 2 = ~3.22 us   (was ~5.03 us)
```

Choosing the low end gives the shorter interval under either interpretation
of the poly term. The compact 2T cell geometry stays fixed.

**Cost, stated plainly.** Every row must be refreshed ~1.56x as often as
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

**Scope of the ~3.22 us figure, and the 2x margin.** The ~3.22 us interval is
a *necessary* upper bound at global corners with no local variation. The
unchanged 2x margin does **not** cover access-device Vth mismatch, and its
ratified rationale ("array-wide mismatch", Section 7 of the ratified record)
is not carried forward onto this value. The pinned model text gives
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

What the proposal does **not** claim: that 6.45 us is the true retention. It
is the low end of a bracket that still has an open question, on a single
4x4 array, at global corners, with `delta_V` = `VDD`/2 ASSUMED, no mismatch,
quiet neighbours and no repeated refresh in the compact-v2 measurement.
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
array already costs 1.373× that SRAM cell area per bit. Option (a) therefore
applies only to the research array. A general-purpose macro or drop-in SRAM
claim would require demonstrated retention yield and refresh bandwidth at the
intended row count. [Density comparison, addendum A.2](density-vs-sram.md).

## 5. Options not adopted (with their evidence)

| Option | Why not, on the committed evidence |
|---|---|
| (b) one more study to decide the poly double count | The bracket is 6.45-7.96 us. Deciding it moves the 2x-margin deadline from ~3.2 us to at most ~4.0 us, for another measurement round, and would still sit below the ratified 5.03 us. It stays available as a later tightening; (a) does not preclude it. |
| (c) add explicit storage capacitance | Restoring 10.06 us needs a `C_SN` of 1.184 fF at `I_leak` = 1.0595e-10 A (per `sim/retention/README.md`), about 0.43 fF above the lower bound `p` (0.759 fF) and about 0.25 fF above `a`, i.e. 0.25-0.43 fF across the bracket. It changes the cell, spends the density the compaction in #100 bought and reopens layout and the README density requirement. |
| Keep 10.06 us unchanged | Not supported: the device-inclusive measurement is below it at every idle-bias case, and only the bounding bias `b` (9.42 us) approaches it without reaching it. |

## 6. If ratified, the edits that follow (not made by this PR)

* `retention-refresh-budget.md` Section 5: worst-case retention ~6.45 us,
  with `C_SN` source changed from ASSUMPTION to the extracted
  device-inclusive value for compact-v2 characterization; Section 7: refresh-interval upper bound ~3.22 us, scoped as a necessary global-corner bound that excludes mismatch, with the "array-wide mismatch" rationale for the 2x margin not carried forward (Section 4);
  supersession notes on the superseded figures.
* A new append-only row in `retention_results.csv`. Existing rows are not
  edited.
* Re-statement of the Section 9 caveats that this evidence resolves
  (9.6 item 2).

## 7. Required ratification keys

Neither key is signed by this document or by #208.

| Key | Required decision |
|---|---|
| `ee-key` | accept or reject the evidence in Section 3 as sufficient for a 6.45 us conservative bound; rule on using the lower end of the bracket while the double count is open; rule on the 2x refresh margin staying unchanged, given that it does not absorb access-device Vth mismatch (Section 4); confirm the 1.56x cost reading in Section 4 |
| `market-key` | Assess whether the four-row research use justifies the 34–155× refresh-period gap and 1.56× refresh cost. Weigh the drawn-cell and array areas separately. The commercial macro claim stays open. |
| operator | Review both independent verdicts on the revised head, then decide whether to ratify the scoped proposal. Merge requires owner sign-off. |

## 8. Next increment

On ratification, make the edits in Section 6. Before extending the claim to a
macro, qualify the compact leakage and capacitance on the project pin, measure
the mismatch tail at the target bit count, and demonstrate correct repeated
reads and write-back at the proposed interval under neighbour activity.
