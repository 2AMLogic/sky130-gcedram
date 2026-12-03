# PROPOSED decision record: per-decision form of the sense row 2e offset-margin threshold (issue #466)

> **STATUS: PROPOSED. NOT RATIFIED.** This document ratifies nothing and
> changes no ratified value, no threshold in force and no status line. It
> writes down, in gradable form, the per-decision threshold form for sense
> row 2e that the operator directed on 2026-12-01, so it can be reviewed by
> the two-key process (`ratification/ee-key/`, `ratification/market-key/`).
> Two-key ratification is outside the authority of issue #466, of the
> operator ruling that directed this record, and of any agent that wrote
> this file. Until both keys sign, row 2e keeps the criterion it carries in
> [`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md),
> and nothing here may be quoted as a macro specification or as a grade.

Epic #24 (parent), issue #466. Pattern follows
[`macro-pass-conditions-q6-fallback-decision.md`](macro-pass-conditions-q6-fallback-decision.md)
(a decision record that records one operator ruling) and
[`operating-range-decision-PROPOSED.md`](operating-range-decision-PROPOSED.md)
(a PROPOSED record awaiting the keys). **No new simulation was run.** Every
number below is read from committed JSON with `python3 -I` (section 9) or
quoted from the ruling text. Written 2026-12-02 on `main` at `d5f39b5`.

## 1. Ratified values preserved (not touched by this record)

From [`retention-refresh-budget.md`](retention-refresh-budget.md) (RATIFIED):
2T bitcell topology; worst-case retention ~10.06 us (sf, 125 C, `C_SN`
1.106463 fF ASSUMED, `delta_V` = `VDD`/2 = 0.9 V ASSUMPTION, `I_leak`
9.898880e-11 A measured); refresh-interval upper bound ~5.03 us (2x margin
ASSUMPTION); refresh bandwidth formula. None of them moves.

Also not touched: every other row of
[`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md),
its Q2 (#391) and Q6 (#395) rulings, and
[`operating-range-decision-PROPOSED.md`](operating-range-decision-PROPOSED.md).
Row 2e's **multiplier is unchanged**: 6 sigma per decision. What this record
changes is the quantity the multiplier applies to (section 4), and only in
the stricter direction.

## 2. The operator ruling, and what it does not do

Operator ruling, rjwalters, 2026-12-01, attended `/fleet:decide` round
`20261201-r23`, question `r23-gcedram466`, option `b`: **row 2e moves to the
per-decision form (separation >= 12 sigma, equivalently half-window >= 6
sigma), graded at a committed centred reference.** The decision packet had
recommended keeping 6 sigma on the full separation; the operator chose the
form that matches the row's stated ~1e-9 per-decision rationale.

The ruling's own limits, quoted: "This is a direction, not the ratification
of a threshold." "Nothing in this ruling stands in for those keys." "The
threshold is not lowered and the operating range is not narrowed to make it
pass."

What follows from it, in the ruling's order: (1) this record, a section-6
threshold decision record with its own two-key pass; (2) a committed deck
that implements the centred reference (#484); (3) re-grading row 2e on the
Q6 15-point grid against the new form (#485).

## 3. The problem (evidence, not opinion)

Row 2e as written grades *smallest passing separation (2a) >= 6 x
input-referred offset sigma*, and its ASSUMPTION cell states the rationale
as "about 1e-9 one-sided per decision under a Gaussian model". Row 2a's
separation is the **full** stored-'0'-to-stored-'1' span,
`S = min V(rbl|0) - max V(rbl|1)` at `t_sense`. At equality against a
centred reference, each stored state keeps only `S/2 = 3 sigma`, i.e.
`Phi(-3)` = 1.35e-3 one-sided per decision, not `Phi(-6)` = 9.9e-10. The
criterion and its stated rationale differ by a factor of two in sigma. PR
#429 records that discrepancy in the row and in section 7 Q2 and, per the
#391 ruling, leaves the criterion alone.

No committed deck implements a centred reference:
[`sense_mismatch.spice`](../sim/sense-mismatch/sense_mismatch.spice) line 29
fixes 0.8 V; [`sense_mismatch_cell.spice`](../sim/sense-mismatch/sense_mismatch_cell.spice)
lines 33-34 fix 0.85 V and 0.8 V. The centring level exists only as
`candidate_reference_v_UNVALIDATED` in the 2a summary. So the half-window
the rationale assumes is assumed, not graded.

Committed evidence, read 2026-12-02. Column figures: run
[`summary_20261114T091445Z.json`](../sim/loaded-column/results/summary_20261114T091445Z.json),
scope `column_all_rows`, 30 groups (5 process corners x -40/27/125 C x
fresh/refresh_bound), `VDD` = 1.8 V, `C_RBL` 10 fF **ASSUMPTION**, ideal
drivers, `t_sense` = 10 ns, global corners without mismatch. Throughout,
`s1` = `v_rbl_sense_stored1_v.max` (highest stored-'1' sense level) and
`s0` = `v_rbl_sense_stored0_v.min` (lowest stored-'0' sense level), so
`S = s0 - s1`. Offset sigma:
[`klt_yield_threshold_row2e_20261120T203548Z.json`](../sim/sense-mismatch/results/klt_yield_threshold_row2e_20261120T203548Z.json),
probit fit, 95 % CI, 9600 samples per corner (64 draws x 150 latch
instances), four corners (tt_mm/27, fs_mm/27, ss_mm/125, sf_mm/125 C),
**none at -40 C**.

| Quantity | Value | Where it comes from |
|---|---|---|
| Input-referred latch offset sigma, worst corner | 20.1864 mV, 95 % CI 19.3109 to 21.1147 mV, sf_mm/125 C | `corners[].fit.sigma`, `sigma_ci` |
| 6 sigma / 12 sigma | 121.12 mV / 242.24 mV | derived |
| Worst per-state margin at the committed 0.8 V reference, `min(s0 - 0.8, 0.8 - s1)` | **-74.4372 mV** at fs/-40 C refresh-bound: the stored-'1' sense level 0.8744372 V is above the reference | derived |
| Same, ss/-40 C refresh-bound | 48.5156 mV = 2.40 sigma | derived |
| Largest per-state margin at 0.8 V over all 30 groups | 99.1315 mV = 4.91 sigma at sf/125 C fresh (ff/27 C refresh-bound: 98.7350 mV = 4.89 sigma) | derived |
| Restricted-set worst group's own half-window | 164.4251 mV at fs/27 C refresh-bound (`S` = 0.3288502 V, candidate reference 0.7345030 V) | `candidate_reference_half_window_v` |
| Smallest half-window on the Q6 15-point grid among the 28 groups that pass 2a | 73.7384 mV at ss/-40 C refresh-bound (`s1` = 0.7514844 V, `s0` = 0.8989613 V, candidate reference 0.8252229 V) = **0.61 x 6 sigma** | derived |
| Best achievable **single** reference over the 28 2a-passing groups | 0.82509655 V, common half-window 73.6121 mV (bounded by `s1` at ss/-40 C refresh-bound and `s0` at ff/-40 C refresh-bound) | derived |
| Best achievable single reference over all 30 groups | 0.88657295 V, 12.1358 mV (fs/-40 C fails 2a at both ages) | derived |

"Best achievable single reference" is the midpoint of the common window,
`(max_i s1_i + min_i s0_i) / 2`; no choice of
one reference level does better than the common half-window, so that row is
an upper bound on the per-decision margin for any single committed
reference, whatever rule #484 adopts.

**None of these is a grade of row 2e against the per-decision form.** They
are reads of evidence recorded for other purposes; the grade needs the
committed centred-reference deck and is #485's.

## 4. The proposed form

For grid point `i` (process corner x temperature x age) let `s1_i`,
`s0_i` and `S_i = s0_i - s1_i` be the row 2a quantities above, and let
`V_REF` be the macro's **one** committed reference level (an ASSUMPTION
until #484 commits it; one level for the macro, not one per corner). The
per-decision margin at `i` is `m_i = min(s0_i - V_REF, V_REF - s1_i)`.

**Proposed row 2e criterion: `m_i >= 6 sigma` at every grid point of the Q6
15-point grid, both ages**, with sigma the worst-corner input-referred
offset, the sample count and the confidence interval on sigma reported, and
an unresolved tail stated.

Equivalences and limits:

- Where `V_REF` is the centred level of point `i`, `(s0_i + s1_i)/2`,
  `m_i = S_i / 2` and the criterion reads `S_i >= 12 sigma`, equivalently
  half-window >= 6 sigma. That is the ruling's wording.
- At one committed `V_REF`, `m_i <= S_i / 2`, with equality only where
  `V_REF` is that point's centred level. So `S_i >= 12 sigma` is necessary,
  and the graded quantity is `m_i` at `V_REF`, not the separation.
- A per-corner reference that re-centres each point would grade the
  half-window and hide the reference; the form forbids that by committing
  one level.

What the form keeps: the multiplier (6 sigma per decision); the Gaussian
rationale, now actually delivered (about 1e-9 one-sided per decision,
`Phi(-6)` = 9.9e-10); the ASSUMPTION status; the row's reporting duties;
`offset_yield_validated: false`; and the Q6 fallback rule
([`macro-pass-conditions-q6-fallback-decision.md`](macro-pass-conditions-q6-fallback-decision.md))
that fixes the 15-point grid as the grading basis while the restricted
range is unratified.

What the form does not settle, and leaves to #484: the rule for choosing
`V_REF` (the 0.7345030 V restricted-set candidate and the 0.82509655 V
common midpoint in section 3 are starting points, not validated values);
the deck topology; the corner set and sample count of the Monte Carlo
campaign, which must include the -40 C points the committed sigma study
lacks.

## 5. Why this tightening is not the swap-after-results that #391 forbids

Section 1 of
[`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md)
forbids fitting a threshold to a result, and the #391 ruling (2026-11-23,
`r19-q288`) kept 6 sigma because "swapping the criterion after results
exist is the result-fitting the record's own section-1 rule forbids". The
rule exists so that no threshold is moved **toward** a result to make it
pass. The per-decision form does not move it that way:

1. **Monotone tightening.** For any sigma > 0, `S_i >= 12 sigma` is
   stricter than `S_i >= 6 sigma`, and `m_i <= S_i / 2`. Every result that
   passes the new form passes the old; no failing result is rescued.
2. **Directed against the committed result.** The old form's
   restricted-range reading passes (328.8502 mV >= 121.12 mV; half-window
   164.4251 mV >= 121.12 mV), and the new form is expected to fail
   (section 3: 73.6121 mV = 0.61 x 6 sigma at best over the 2a-passing
   groups, negative at fs/-40 C). A change adopted in the knowledge that
   the existing evidence fails it is the opposite of fitting a threshold
   to a result.
3. **Restores a stated rationale, does not select one from the data.** The
   1e-9 per-decision rationale entered the row at `5bd4b40` (2026-10-09,
   14:14 UTC), 24 minutes before the first mismatch study landed
   (`5963086`, 14:38 UTC); the full-separation form never delivered it
   (1.35e-3). The form is chosen to match text committed before any
   mismatch result existed, not to match a measured margin.
4. **Decided before any result was graded against it.** The ruling is dated
   2026-12-01; the deck (#484) and the re-grade (#485) both follow it. This
   record, like section 1 of the macro-pass record, states which form was
   fixed before the results it will be graded on.
5. **What #391 declined is unchanged.** No array-yield or bit-error target
   is set (#391 options b and c stay rejected); the 6 sigma multiplier
   stays; the limitations stay stated next to every grade.

This is an argument for the keys to accept or reject (section 8, item b),
not a settled point. The operator's ruling reached the same conclusion:
"It tightens the criterion, so it is not the swap-after-results that the
#391 ruling forbids."

## 6. Relationship to PR #429 / #391 (no collision)

- #391 (OPEN) carries the 2026-11-23 Q2 ruling. PR #429 (OPEN, branch
  `feature/issue-391`) applies it by editing row 2e, section 4 and the
  section 7 Q2 entry of
  [`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md):
  it records that the threshold is applied to the *full* separation (a 3
  sigma margin per stored state at equality) and gives row 2e its grade on
  the 10 fF restricted-range proxy.
- **This record edits none of those lines.** It is a new file. It does not
  change the grade PR #429 records, which stays a grade of the
  6-sigma-on-full-separation form on the restricted-range proxy, labelled
  as such.
- The edit that moves the PROPOSED record's row 2e and section 7 Q2 entry
  to the per-decision form is **#485**, sequenced after PR #429 lands (or
  rebased onto it) and after #484's deck. How the row then carries the #391
  full-separation grade beside the per-decision grade is #485's to write;
  nothing in this record erases or relabels the #391 grade.

## 7. Consumers, sequencing, and what happens if row 2e fails

| Issue | Delivers | Depends on |
|---|---|---|
| #466 (this record) | the per-decision form, PROPOSED | operator ruling `r23-gcedram466` |
| #484 | the committed centred-reference sense deck and request, the `V_REF` rule labelled ASSUMPTION until validated, the 15-corner Monte Carlo campaign, `attest/item9.json` | this record |
| #485 | the re-grade of row 2e on the Q6 15-point grid at #484's committed reference, new timestamped results only, and the row 2e / section 7 Q2 edit | this record; #484; PR #429 landed or rebased onto |

Expected outcome on the committed evidence: **row 2e fails** (section 3).
That is an inference from existing numbers, not a grade. If the re-grade
confirms it:

- the measured figures are reported as a failure, with PVT corners on every
  recorded result, the worst-case temperature stated, the sample count and
  sigma confidence interval reported, and any unresolved tail stated;
- **the threshold is not lowered**;
- **the operating range is not narrowed**: the -40 C points are graded,
  not dropped (Q6 ruling, `r19-q292`); ratifying the restricted range
  stays with #385 and is not pre-empted here;
- the response is design work on the sense path or the cell, filed as a
  separate issue, or a new decision record under section 6 with its own
  two-key pass. A failing result is reported as failing.

## 8. Required ratification keys

Not performed here. For each, the key and the item:

| Key | Required decision |
|---|---|
| `ee-key` | (a) accept or reject the per-decision form (section 4) as row 2e's criterion: 6 sigma on the per-decision margin at a committed reference, not on the full separation; (b) accept or reject the section 5 argument that the change is a tightening and not a result-fitting swap; (c) confirm that no threshold was fitted to a result; (d) once #484 commits it, rule on the `V_REF` ASSUMPTION and its evidence |
| `market-key` | (e) accept or reject the claim consequence: a 6 sigma per-decision margin demanded at every point of the 15-point grid, with row 2e expected to fail and to be reported as failing; confirm the macro is not described as full-range or as an SRAM replacement if the failure stands |
| both | (f) record the outcome in `spec/` per section 6 of the macro-pass record and flip its status line; until both keys sign, #485's row edit is a PROPOSED statement and any grade against it is provisional |

## 9. What this record does not do, and reproduction

- It does not edit
  [`macro-pass-conditions-PROPOSED.md`](macro-pass-conditions-PROPOSED.md)
  (row 2e, section 4 and section 7 Q2 belong to PR #429 and #485),
  [`retention-refresh-budget.md`](retention-refresh-budget.md),
  [`operating-range-decision-PROPOSED.md`](operating-range-decision-PROPOSED.md),
  or any deck, request or result under `sim/`.
- It does not grade row 2e; section 3 is a read of committed evidence.
- It does not set an array-yield or bit-error target (#391 declined to),
  re-ratify the restricted range (#385), or change the Q6 grading basis
  (#395).
- It does not describe the macro as an SRAM replacement. A gain cell is
  dynamic: retention and refresh are the centerpiece, not a footnote.
- It uses public sources only: the shipped sky130 models and the committed
  netlists and results in this repo.

Every derived figure in section 3 reproduces from the repository root with:

```bash
python3 -I - <<'EOF'
import json, math
G = [g for g in json.load(open("sim/loaded-column/results/summary_20261114T091445Z.json"))["groups"]
     if g["scope"] == "column_all_rows"]
T = json.load(open("sim/sense-mismatch/results/klt_yield_threshold_row2e_20261120T203548Z.json"))
c = max(T["corners"], key=lambda c: c["fit"]["sigma"]); s = c["fit"]["sigma"]
s1 = lambda g: g["v_rbl_sense_stored1_v"]["max"]; s0 = lambda g: g["v_rbl_sense_stored0_v"]["min"]
m = lambda g, V: min(s0(g) - V, V - s1(g))
print("sigma mV", s * 1e3, c["fit"]["sigma_ci"], "6s", 6 * s * 1e3, "12s", 12 * s * 1e3)
for g in G:
    hw = g["candidate_reference_half_window_v"]
    print(g["corner"], g["temp_c"], g["age"], "m@0.8 mV", m(g, 0.8) * 1e3,
          "hw mV", hw * 1e3, "hw/6s", hw / (6 * s))
P = [g for g in G if g["worst_case_separation_v"] >= 0.1]
for S in (P, G):
    a, b = max(map(s1, S)), min(map(s0, S)); print(len(S), (a + b) / 2, (b - a) / 2 * 1e3)
print("Phi(-3)", 0.5 * math.erfc(3 / math.sqrt(2)), "Phi(-6)", 0.5 * math.erfc(6 / math.sqrt(2)))
EOF
```

Per group, `m@0.8` is the per-state margin at the committed 0.8 V reference,
`hw` the group's own half-window at its candidate reference and `hw/6s` its
ratio to 6 sigma. The `28` and `30` lines give the number of groups, the
common midpoint in volts and the common half-window in mV over the 28
2a-passing groups and over all 30.
