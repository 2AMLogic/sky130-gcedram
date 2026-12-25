# Roadmap

sky130-gcedram is a 2T gain-cell embedded-DRAM macro on SkyWater sky130, built
to find out what an open-PDK gain cell can honestly claim and to expose tool
gaps in [klayout-tools](https://github.com/2AMLogic/klayout-tools) on the way.
It is driving toward two checkable things: every T1 row of the machine-graded
[`block-manifest.signoff.json`](../block-manifest.signoff.json) met
([#13](https://github.com/2AMLogic/sky130-gcedram/issues/13)), and the full
macro of [#24](https://github.com/2AMLogic/sky130-gcedram/issues/24) (array,
sense path, refresh controller, SPI) laid out DRC/LVS-clean and re-verified
post-layout across PVT against a ratified spec. The retention/refresh budget
is the centerpiece of that spec ([`README.md`](../README.md)).

Status as of 2026-12-21, `main` @ `cffd3d4d`; issue and PR states as read
from the tracker that day. This file orders the work. The evidence of record
is the signoff report, the records under [`spec/`](../spec/README.md) and the
append-only results under `sim/`; `WORK_PLAN.md` is a generated label
snapshot, not direction.

## Where it stands

The verdict of record is `block-manifest.signoff.json` (klt 0.9.2, re-run by
`.github/workflows/signoff.yml`): **14 of 22 T1 rows met**. Items 1-4 and
9-11 are met for both partitions; items 5-8 are unmet for both.

| T1 item | Analog partition | Digital partition |
|---|---|---|
| 1 Design sources | met (`attest/item1.envelope.json`) | met (`attest/item1.digital.envelope.json`, #230) |
| 2 Layout | met (`attest/item2.envelope.json`) | met (`attest/item2.digital.envelope.json`, #231) |
| 3 DRC clean | met (`layout/gain_cell_2t.drc.result.json`, `layout/sense_latch.drc.result.json`) | met (`digital/control-integration/pnr/gc_ctrl_top.drc.result.json`, #232) |
| 4 LVS clean | met (`layout/gain_cell_2t.lvs.result.json`, `layout/sense_latch.lvs.result.json`) | met (`digital/control-integration/pnr/gc_ctrl_top.lvs.result.json`, #233) |
| 5 Corner verification vs ratified spec | unmet, `no_evidence`: the spec table is not ratified | unmet, `no_evidence` |
| 6 Monte Carlo for statistical claims | unmet, `partial_coverage`: one declared row, 2e, not ratified (`block-manifest.json` `spec_rows`, #384) | unmet, `no_evidence` |
| 7 Post-layout verification | unmet, `check_failed`: baseline-cell `klt pex` envelopes only (`sim/pex_bitcell_array/`, #383) | unmet, `no_evidence` |
| 8 Characterization report | unmet, `no_evidence`; a read-only inventory exists ([`item8-retention-evidence.md`](item8-retention-evidence.md), #603) | unmet, `no_evidence` |
| 9 Testbenches shipped | met (`attest/item9.envelope.json`) | met (`attest/item9.digital.envelope.json`) |
| 10 Repo hygiene | met (`attest/item10.envelope.json`) | met (same envelope) |
| 11 Power delivery | met (`layout/gain_cell_2t_array.erc.result.json`, `layout/gain_cell_2t_array.lvs.result.json`) | met (`digital/control-integration/pnr/gc_ctrl_top.erc.result.json`, #236) |

Against the six macro items of #24:

- **Array:** shared-tap 4x4 proof of technique, DRC clean and LVS matched
  (`layout/gain_cell_2t_array.*`). Generation stays pinned to klt 0.8.0 and
  checks run under 0.9.2 (`layout/generation-toolchain.json`,
  `layout/README.md`). Not a ratified row/column count.
- **Sense path:** sense latch with schematic, netlist and a committed layout
  (`design/sense_latch.*`, `layout/sense_latch.gds`, #382, #387);
  column-periphery schematics (`design/column_periphery.*`); studies under
  `sim/`. Pass conditions are proposed, not ratified
  ([`spec/macro-pass-conditions-PROPOSED.md`](../spec/macro-pass-conditions-PROPOSED.md)).
- **Refresh controller and SPI:** `gc_ctrl_top` is synthesized, placed and
  routed, DRC clean, LVS matched and ERC checked
  ([`digital/control-integration/pnr/README.md`](../digital/control-integration/pnr/README.md)).
  The run is unconstrained: no clock period is ratified and there is no
  timing or CDC claim. Behavioral regressions run in CI
  (`digital/ci/run_digital_regressions.sh`).
- **Macro layout and post-layout PVT:** full-macro integration layout not
  started; the full-macro extracted PVT grid does not exist.

Known limits, with committed evidence:

- **Cold read.** The loaded-column stored-'1' read fails at fs/-40 C. The
  operator kept -40 C as the target on 2026-12-03 with status **not met**,
  neither waived nor relaxed (#534, `spec/macro-pass-conditions-PROPOSED.md`
  sections 7 and 9). A boosted write wordline recovers rows 2a-2d in
  simulation but is not adopted and has no reliability basis
  ([`COLD_READ_FINDING.md`](../sim/loaded-column/cold-read/COLD_READ_FINDING.md)).
  The restricted-range wording stays proposed
  ([`spec/operating-range-decision-PROPOSED.md`](../spec/operating-range-decision-PROPOSED.md)).
- **Retention.** At sf/125 C, the estimated idle-bias retention of the
  limiting storage node in the extracted compact-v2 4x4 array is
  6.45-7.96 us, below the ratified 10.06 us (#208). The simulation measures
  effective capacitance. The estimate uses that capacitance, an assumed
  0.9 V swing and geometry-matched leakage.
  [Measurement and derivation](../sim/retention/README.md#device-inclusive-c_sn-of-the-compact-v2-array-issue-208)
- **Density.** The drawn 2T cell is 2.79x the quoted public sky130 6T SRAM
  cell ([`spec/density-vs-sram.md`](../spec/density-vs-sram.md),
  `spec/density-inputs-refresh-PROPOSED.md`).
- **Supply.** Every committed grid is 1.8 V only; item 6 is graded at 1.8 V
  with that gap stated beside each result (#396).

## Now

1. **Scheduler stress interval on the qualified retention row** (#445,
   PR #575). The operator ruled for the qualified extracted row. The PR is
   held after repeated review passes changed nothing; see Blocked.
2. **Cold-corner variant campaign under open_pdks `f6eeac7`** (#301, G2b of
   tracker #166). The klayout-tools release it was parked on is published
   (0.10.0), and PR #611 prepared all 10,176 cases with a local preflight.
   The batch submission has not run (see Blocked).
3. **Ratify the operating range** (#385, PR #390): the first of the two-key
   passes, because the macro pass conditions take their corner set from it.
4. **Route the two Q9 decisions independently.** Section 7 of the proposed
   macro pass conditions ends at Q7 on `main`. Use PR #397's Q9 text to
   ask the operator about the row 2d post-write sampling instant (a) and
   row 2a pattern coverage at macro depth (b). Both questions can be filed
   now. Add the decision links to section 7 once PR #397 lands its Q9 text.
   [Decision scope and dependencies (#581)](https://github.com/2AMLogic/sky130-gcedram/issues/581)

## Next

- **Refresh the macro pass conditions against landed evidence** (#386,
  PR #397, follow-up #418). PR #397 awaits the Q9(a) sampling ruling and
  two-key ratification. Items 5, 6 and 8 depend on ratified rows.
  [PR #397 hold](https://github.com/2AMLogic/sky130-gcedram/pull/397#issuecomment-7601031422)
- **Record the restore criterion for refresh rows 3c and 6c** (PR #585).
  The operator selected 95% of `SN_ref` for grading, with 90% and 98%
  reported for sensitivity. At 95%, the illustrative 128-row case spends
  55.98% of the 5.03 us interval on refresh, above row 3c's 50% ceiling.
  [Restore ruling](https://github.com/2AMLogic/sky130-gcedram/issues/578#issuecomment-7570099830)
- **Refresh budget on the device-inclusive bound** (#208, PR #223): the
  operator directed a spec PR carrying the shorter interval through
  ratification (2026-10-24).
- **README status refresh.** The status paragraph, maturity ladder and
  repo-layout tree in [`README.md`](../README.md) predate the sense latch
  layout, the routed controller, `attest/` and `docs/`. `README.md` is hashed
  by the item-10 inventory (`attest/item10.json`), so regenerate that
  envelope in the same PR.

## Later

- **Analog items 5, 6 and 8.** First: ratified rows in
  `spec/macro-pass-conditions-PROPOSED.md`. The item-8 inventory (#603) is
  the starting material for the characterization report; it cites nothing in
  the manifest yet.
- **Item 7 and #24 items 5-6** (full-macro GDS, extracted PVT). First: the
  ratified row count and `t_row_refresh_op`
  ([`spec/retention-refresh-budget.md`](../spec/retention-refresh-budget.md)
  section 7). Closing item 7 needs a `pass`-status envelope.
- **Digital items 5-8** (multi-corner timing, post-route functional re-run,
  characterization). First: a ratified clock period; the committed route is
  unconstrained.
- **Cell of record.** `layout/compact/` holds two smaller variants beside
  the unchanged baseline (#100). Whether one replaces it is not decided.
- **Chipalooza Challenge #4 mapping.** The rules page is published and was
  read on 2026-11-23; the harness dependency row in
  `spec/macro-pass-conditions-PROPOSED.md` section 4 stays open, and
  [`chipalooza/challenge-4-proposal.md`](chipalooza/challenge-4-proposal.md)
  still carries its September assumptions.

## Blocked and waiting

- **Two-key ratification.** All six `spec/*-PROPOSED.md` records are
  unratified: operating range, macro pass conditions, row 2e per-decision
  threshold, C_SN re-ratification, density inputs, supply reliability. Each
  needs `ratification/ee-key/` and `ratification/market-key/`, then the
  operator. PR #390 (operating range) and PR #397 (pass conditions) are held
  under `loom:blocked`; PR #223 (refresh budget) has changes requested.
- **PR #575** (#445): routed to the operator after four review passes with
  no change, with CI failing.
- **PR #585** (#578). The operator kept the PR on hold until sub-banking or
  other refresh-overhead work brings overhead below 50%. Market review also
  awaits a primary source confirming the 65 nm comparator's availability
  definition, row count and refresh interval.
  [Overhead ruling](https://github.com/2AMLogic/sky130-gcedram/pull/585#issuecomment-7658691220) ·
  [Market review hold](https://github.com/2AMLogic/sky130-gcedram/pull/585#issuecomment-7891942985)
- **PR #424** (Q7 supply ruling record, #396): routed to the operator.
- **#301:** the first batch submission failed at upload because the submit
  profile was unavailable
  ([`sim/loaded-column/cold-corner/README.md`](../sim/loaded-column/cold-corner/README.md),
  [2am#9353](https://github.com/2AMLogic/2am/issues/9353)). The qualified
  G2b generation is still the October run; tracker #166 stays open on it.
- **#419:** the evidence-check workflow assumes a merge queue that is not
  enabled; enabling it is an operator action.

## Not planned

- A drop-in SRAM replacement claim ([`README.md`](../README.md),
  `CLAUDE.md`).
- A waiver or a relaxed threshold to make the cold corner pass (#534), or
  relaxing any ratified value to pass (`CLAUDE.md`).
- A 3T cell: 2T is ratified (`spec/retention-refresh-budget.md` section 6).
- Silicon measurements: `measurements/` stays empty until a tape-out exists.

## Open direction questions

1. The 2026-12-03 ruling keeps -40 C as the target, while `README.md` and `spec/operating-range-decision-PROPOSED.md` describe a restricted 27 C to 125 C range. Which does the block ratify first: the restricted range as written (#385), or nothing until the cold read is recovered?
2. `COLD_READ_FINDING.md` leaves three paths open: gather reliability evidence for the 2.0 V write-wordline boost, keep the 27 C floor, or direct sense-path work at the stored-'0' and reference side for row 2e. Which one is the design direction?
3. What row and column count is the macro of #24 built at? `spec/retention-refresh-budget.md` section 7 says neither `N_rows` nor `t_row_refresh_op` is ratified, and full-macro layout waits on both.
4. Is the cell of record the uniform-grid baseline that the signoff manifest cites, or a `layout/compact/` variant? The option recommended on #208 keeps the compact cell, but no record adopts it.
5. Is a Chipalooza Challenge #4 submission still the bar #24 is sized against now that the rules are published, and which harness inputs are binding?
