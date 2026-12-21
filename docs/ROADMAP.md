# Roadmap

sky130-gcedram is a 2T gain-cell embedded-DRAM macro on SkyWater sky130, built
to find out what an open-PDK gain cell can honestly claim and to expose tool
gaps in [klayout-tools](https://github.com/2AMLogic/klayout-tools) on the way.

Status as of 2026-11-15, `main` @ `58af135`; issue and PR states as read
from the tracker that day. `WORK_PLAN.md` is a generated label snapshot.

## Where it stands

The verdict of record is the machine-graded
[`block-manifest.signoff.json`](../block-manifest.signoff.json) (klt 0.9.2,
re-run by `.github/workflows/signoff.yml`): **9 of 22 T1 rows met**. The
tracker is [#13](https://github.com/2AMLogic/sky130-gcedram/issues/13); the
macro build-out is [#24](https://github.com/2AMLogic/sky130-gcedram/issues/24).

| T1 item | Analog partition | Digital partition |
|---|---|---|
| 1 Design sources | met (`attest/item1.envelope.json`, PR #272) | unmet; PR #276 open |
| 2 Layout | met (`attest/item2.envelope.json`, PR #269) | unmet; #231 |
| 3 DRC clean | met (`layout/gain_cell_2t.drc.result.json`, `layout/sense_latch.drc.result.json`) | unmet; #232 |
| 4 LVS clean | met (`layout/gain_cell_2t.lvs.result.json`, `layout/sense_latch.lvs.result.json`) | unmet; #233 |
| 5 Corner verification vs ratified spec | unmet | unmet |
| 6 Monte Carlo for statistical claims | unmet | unmet |
| 7 Post-layout verification | unmet: baseline-cell `klt pex` envelopes cited (`sim/pex_bitcell_array/`, #383), grade `check_failed` — 5 of 15 corner rows compared per cell, the pre-layout leg's written level sits below the 0.9 V sense margin at the rest; full-macro scope pending | unmet |
| 8 Characterization report | unmet | unmet |
| 9 Testbenches shipped | met (`attest/item9.envelope.json`) | met (`attest/item9.digital.envelope.json`, PR #271) |
| 10 Repo hygiene | met (`attest/item10.envelope.json`) | met (same envelope, PR #270) |
| 11 Power delivery | met (`layout/gain_cell_2t_array.erc.result.json`, `layout/gain_cell_2t_array.lvs.result.json`) | unmet; #236 |

Against the six macro items of #24:

- **Array:** shared-tap 4x4 proof of technique, DRC clean and LVS matched
  (`layout/gain_cell_2t_array.*`). The committed GDS is generated under the
  klt 0.8.0 generation pin while its DRC/LVS/ERC evidence is produced under
  the 0.9.1 check pin (`layout/generation-toolchain.json`). What is drawn is
  unchanged between the pins — per-layer XOR empty on all 10 drawn
  layer/datatype pairs, same bounding box and same 33-label set
  (`layout/results/geometry_xor_klt0.9.1_vs_committed_20261114.json`,
  issue #284, PR #299) — though the streams differ in structure naming, so
  `generate_array.sh --check` still reports `mismatch` under its byte gate
  (`layout/README.md` § "Generation and check pins diverge at klt 0.9.1").
  Not a ratified row/column count.
- **Sense path:** sense latch and column-periphery schematics with derived
  netlists (`design/sense_latch.*`, `design/column_periphery.*`) and studies
  under `sim/`. Pass conditions are proposed, not ratified
  (`spec/macro-pass-conditions-PROPOSED.md`).
- **Refresh controller and SPI:** behavioral Verilog under `digital/` with 14
  regression suites in CI (`digital/ci/run_digital_regressions.sh`).
  `spi_slave` became synthesizable in PR #274 and its standard-cell-mapped
  netlist is committed as a result artifact
  (`digital/spi-control/results/spi_slave_synth_2026-11-11_issue273.v`).
  After this November snapshot, PR #276 added the
  [`gc_ctrl_top` gate-level netlist and bench replay](../digital/control-integration/README.md#synthesis-and-gate-level-replay).
  Digital layout remains open.
- **Macro layout and post-layout PVT:** full-macro integration layout not started. Block-level
  sense-latch layout is committed (`layout/sense_latch.gds`, DRC clean, LVS
  matched; #387, signoff-integrated in #382 / PR #434).
  Baseline-cell post-layout comparison exists: `klt pex` envelopes for the
  drawn bitcell and the 4x4 array on the ratified retention row
  (`sim/pex_bitcell_array/`, #383), cited for item 7 but graded
  `check_failed` — the pre-layout leg resolves only 5 of 15 corners, so
  the envelopes carry unresolved rows. The full-macro extracted PVT grid
  remains pending.

Known limits, with committed evidence: the loaded-column read fails at the
cold corner, so the operating range is restricted (proposed,
`spec/operating-range-decision-PROPOSED.md`); the drawn 2T cell is 2.79x the
quoted public sky130 6T SRAM cell (`spec/density-vs-sram.md`);
device-inclusive retention measures below the ratified 10.06 us (#208).

## Now

1. **Digital item 1** (#230, PR #276): #275 has landed (PR #282), so the
   stated precondition is met. Done when PR #276 is rebased on current
   `main`, `attest/item1.digital.envelope.json` is regenerated on the
   pinned klt, `signoff` is green and row `1.digital` is met. Blockers:
   PR #276 is routed for a decision (`loom:operator`) and currently
   conflicts with `main`, so it needs the rebase and the decision first
   (see Blocked).

## Next

- **Digital layout chain:** #231 (place-and-route, `2.digital`) after #230;
  then #232 and #233 (`3.digital`, `4.digital`); then #236 (`11.digital`).
  Each is done when `klt signoff` reports its row met.
- **PDK re-qualification under open_pdks `f6eeac7`:** #182 (G1
  bitcell-transient), #169 (G2), #171 (G4), tracker #166. Unblocked when a
  batch `klt sim` report shows `pdk_stamp_comparison.status = match`; the
  batch worker still stamps `c6d73a3` (probe recorded on #171, 2026-11-05).
  #169 and #171 also carry a stale unchecked `#166` dependency box that the
  unblock pass reads as open (note on #166, 2026-11-13).
- **Write-hold-sense at the refresh deadline** (#94) after #88 closes via
  PR #152; **repeated closed-loop refresh** (#147) after #94.
- **README status refresh:** the status paragraph and repo-layout tree omit
  the sense path, `digital/`, `attest/` and `docs/`. `README.md` is hashed by
  the item-10 inventory (`attest/item10.json`), and PR #276 edits that
  inventory's envelope (`attest/item10.envelope.json`), so do this after #276,
  with the item-10 envelope regenerated in the same PR.
- **Evidence-check test lists** (#277): after its decision.

## Later

- **Analog items 5, 6 and 8.** First: which rows of
  `spec/macro-pass-conditions-PROPOSED.md` are ratified and which are
  statistical; verdicts against a draft spec are provisional.
- **Item 7 and #24 items 5-6** (full-macro GDS, extracted PVT). First: the
  ratified row count and `t_row_refresh_op`
  (`spec/retention-refresh-budget.md` section 7). Baseline-cell coverage
  (bitcell + 4x4 array) is committed under `sim/pex_bitcell_array/` (#383);
  closing the item needs a `pass`-status envelope, which at today's write
  ceiling means either a spec-row choice whose pre-layout leg resolves at
  every corner or a resolved write-margin finding.
- **Digital items 5-8** (multi-corner timing, post-route functional re-run,
  characterization). First: a routed controller (#231).
- **Cell of record.** `layout/compact/` holds two smaller variants beside
  the unchanged baseline. First: does one replace it, and at which C_SN and
  refresh interval (#208, PR #223).
- **Chipalooza Challenge #4 mapping.** First: read the published brief;
  the SPI command set and harness mapping are assumptions until then (#24).

## Blocked and waiting

Current label state is the generated `WORK_PLAN.md` snapshot named in the
header; the bullets below record why each item waits.

- **PR #276** (Digital item 1, #230): the former mutual park with #275 is
  resolved — #275 landed in PR #282 — but PR #276 is still routed for a
  decision (`loom:operator`; Doctor note 2026-11-12) and now conflicts with
  `main`.
- **PR #152** (issue #88, follow-up #261): approved, with the post-#244
  0.955559 fF C_RBL re-run on the branch, held under `loom:blocked`; it now
  conflicts with `main`.
- **PR #223** (issue #208, shorter refresh interval on the 6.45 us bound):
  needs both key reviews re-run on the revised head, then ratification; it
  also conflicts with `main` and is now routed for a decision
  (`loom:operator`).
- **Proposed records awaiting ratification:** all five `spec/*-PROPOSED.md`
  records are still unratified — operating range, macro pass conditions,
  C_SN re-ratification, density inputs, and supply reliability. Ratification
  is the two-key process each record names (`ratification/ee-key/`,
  `ratification/market-key/`); the drafting issues (#49, #56, #82, #244,
  #252) are closed and never gated it.
- **Batch worker PDK revision** gates #182, #169 and #171; **#277** is
  routed for a decision (discovery runner or the two explicit lists).

## Not planned

- A drop-in SRAM replacement claim, or a full-temperature-range claim.
- A 3T cell (2T is ratified), or relaxing a ratified value to pass.
- Silicon measurements: `measurements/` stays empty until a tape-out exists.
