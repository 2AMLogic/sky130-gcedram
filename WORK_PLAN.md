# Work Plan

This roadmap is generated from current GitHub label state by the Loom Guide role.

<!-- guide:plan-body:start -->
_Generated: 2027-01-01T07:28:47Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#301**: Re-qualify the cold-corner variant campaign (G2b) under open_pdks f6eeac7 (split from #169) *(held)*
- **#386**: Refresh spec/macro-pass-conditions-PROPOSED.md rows 2e/6d and section 4 against landed evidence and put its open questions Q2-Q7 to the operator as decision blocks *(held)*
- **#581**: File Q9 (row 2d sampling rule, macro pattern coverage) as an operator decision issue and link it from section 7 *(held)*
- **#640**: Cut a tagged release with layout renders and signoff files (Bronze requirement) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#578**: Decision: restore criterion (90/95/98% of SN_ref) for refresh rows 3c and 6c

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#24**: Build the full gain-cell eDRAM macro (array + sense amp + refresh controller + SPI) to reach Chipalooza sign-off bar *(curated)*
- **#26**: Champion: Merge-Risk Hold Digest *(curated)*
- **#166**: Re-qualify reference records under open_pdks f6eeac7 and mark c6d73a3 records superseded *(curated)* *(held)*
- **#301**: Re-qualify the cold-corner variant campaign (G2b) under open_pdks f6eeac7 (split from #169) *(curated)* *(held)*
- **#386**: Refresh spec/macro-pass-conditions-PROPOSED.md rows 2e/6d and section 4 against landed evidence and put its open questions Q2-Q7 to the operator as decision blocks *(curated)* *(held)*
- **#396**: Operator decision Q7 (macro pass conditions): is a supply-tolerance band required before item 6 is graded *(curated)* *(held)*
- **#419**: evidence-checks.yml assumes a merge queue that is not enabled, so a green PR can red main *(curated)* *(held)*
- **#578**: Decision: restore criterion (90/95/98% of SN_ref) for refresh rows 3c and 6c *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

- **#13**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)
- **#24**: Build the full gain-cell eDRAM macro (array + sense amp + refresh controller + SPI) to reach Chipalooza sign-off bar

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 8 |
| Architect / Hermit proposals | 0 |
| Active epics | 2 |
<!-- guide:plan-body:end -->
