# gc_ctrl_top place-and-route and DRC (T1 items 2 and 3, digital)

`klt place-and-route` of the committed gate-level netlist
(`../synth/run/gc_ctrl_top_synth.v`) on `sky130_fd_sc_hd`, `ss_100C_1v60` liberty,
OpenROAD engine, through the `route` stage, with a PDN (`power.preset: sky130hd`)
and tapcell `sky130_fd_sc_hd__tapvpwrvgnd_1` (14 um pitch).

| File | Purpose |
|---|---|
| `gc_ctrl_top.pnr.json` | the flow: place-and-route request (seed 1, 35% target utilization, `portable_paths`) |
| `gc_ctrl_top.pnr.report.json` | the klt report (0 route DRC, 0 antenna violations, complete power audit) |
| `run/gc_ctrl_top.gds` / `.def` / `.v` | routed stream, routed DEF, as-built netlist (unconstrained run, no CTS: see Limits) |
| `gc_ctrl_top.drc.request.json` / `gc_ctrl_top.drc.result.json` | curated sky130 DRC request and report on the routed GDS (T1 item 3) |
| `gc_ctrl_top.layout-revisions.json` | index of layout revisions and the one selected for review (see Layout revision under review) |
| `layout_revision.py` | selection check, custody check and byte-reader launcher for the selected revision |
| `check_pnr_report.py` | stdlib audit of the report and the selected outputs, run as the item 2 declared check |
| `replay_selected_revision.sh` | every check that reads the selected layout, for a worker with the artifact broker |
| `regenerate_pnr.py` | clean rerun and SHA-256 comparison with the selected GDS |
| `gc_ctrl_top.lvs.request.json` / `gc_ctrl_top.lvs.result.json` | gate-level LVS request and report for the routed controller |
| `gc_ctrl_top.erc-supply-spec.json` / `gc_ctrl_top.erc.result.json` | supply-connectivity ERC spec and report for the routed controller (see Supply ERC) |

From the repository root, with klt revision
`e500c682f4d6e414a66052543d5ad1827fbf127e` and OpenROAD
`26Q3-1510-g6cb3f2b704` on `PATH`, and the sky130A PDK at open_pdks revision
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), run:

    python3 -I digital/control-integration/pnr/regenerate_pnr.py --threads 2

The script copies the request and input netlist into a fresh temporary tree
with the same relative paths. It runs `klt place-and-route` locally on two
threads (about 25 minutes). It records the selected revision before routing
and compares the routed GDS to that revision's SHA-256. A different selection
at comparison time fails the run, even if the new selection matches the output.
Use `--compare GDS` to check a previously generated stream. The script prints
and retains the temporary directory with the new report and outputs for
inspection. Set `TMPDIR` to choose a filesystem with room for the routing
intermediates. The tracked report and layout are left untouched. The
attestation is `attest/item2.digital.envelope.json`
(`attest/item2.digital.json`), cited as `2.digital`.

## Layout revision under review

`run/gc_ctrl_top.gds` (8,475,106 bytes) and `run/gc_ctrl_top.def` (7,361,550
bytes) are over 5 MB. Issue #642 records the fleet rule that applies from
2027-01-01: a generated file over 5 MB goes to the fleet artifact store, and
compression, splitting or Git LFS do not change that. Both files were
committed before the rule and stay tracked. The next routed revision's GDS
and DEF will be stored, so the checkout will still hold this GDS at the path
the new one is named by. No check may then take the file at that path as the
layout under review.

`gc_ctrl_top.layout-revisions.json` says which revision is under review. It
lists each revision's GDS, DEF and Verilog by repository path, SHA-256, size
and `source`: `tracked` (the bytes are in git) or `stored` (an entry of the
named manifest under `manifests/artifacts/`). `selected` names exactly one
revision. Today it lists one, `route-7561679b`, with all three inputs tracked.
No stored revision exists yet.

| Command | Needs | Establishes |
|---|---|---|
| `python3 -I layout_revision.py check` | git | the selected revision resolves, and its digests agree with the DRC, LVS and ERC reports, the item 2 envelope, the block pins and the committed grade |
| `python3 -I check_pnr_report.py` | git; klt and the broker for a stored revision | the report's route, power, DEF and Verilog checks against the selected revision, and custody of each stored output |
| `python3 -I check_pnr_report.py --offline` | git | the same without custody; not evidence for item 2 |
| `python3 -I regenerate_pnr.py` | the P&R tools | the flow reproduces the selected GDS digest |
| `python3 -I layout_revision.py custody` | klt, the artifact broker | the store holds each stored input: `klt artifact verify MANIFEST` reports `ok` for its name and digest |
| `python3 -I layout_revision.py exec -- COMMAND` | klt and the broker for a stored revision | a byte reader ran on the selected bytes |

The route and placed-power records must both name the selected repository
DEF. The audit hashes tracked inputs in the checkout. For a stored input it
checks the whole manifest against the klt evidence format and requires one
entry matching the selected name, digest and size. That entry must specify
a media type, and the adjacent summary must state the digest. The audit
ignores any earlier file at the same path.
Only broker-backed `custody` establishes that the store holds the bytes.
The item 2 audit requires it. With `--offline` the audit reports stored
inputs as `selected`. A local verification, public copy or matching
regeneration cannot establish custody.

For a stored revision, `exec` runs the command in a new temporary clone of
`HEAD` in which each stored input was restored with `klt artifact get`, and
removes the clone afterwards. It clears repository-local Git variables for
Git, the artifact client and the reader so they use the intended tree.
It cannot be pointed at an existing tree. All three selected inputs are
hashed just before the command starts and again after it ends. `--cwd` must
lie inside the tree. A failed fetch, different bytes or a symbolic link at
a selected path stop it before the command runs. It replays the committed record, so
commit the index and manifest first. For a tracked revision the command runs
in the checkout, with the same hashing. Give the command relative paths: an
absolute path into a checkout is not redirected.

GitHub-hosted CI cannot reach the broker. `evidence-checks` runs `check` and
the offline audit through `test_layout_revision.py`. `signoff` runs `check`
and skips a later step only when a file that step reads is stored:

| Hosted `signoff` step | Skipped when this is stored |
|---|---|
| digital DRC `--check`, digital ERC `--check`, item 10 | GDS |
| digital LVS `--check` | GDS or Verilog |
| block re-grade and comparison | never |

For a stored GDS, both `check` and `grade --hosted` validate the complete
`2.digital` citation against the selected stream, inventory and envelope.
The regeneration claim must use the stream's byte hash. A hosted re-grade
can differ in exactly the way klt 0.9.2 reports an older or absent stream.
Row `2.digital` becomes unmet with a null citation and the met count drops
by one. For older bytes the reason is `stale_evidence` and the GDS
`input_verified` flags are false. For an absent file the reason is
`unverifiable_provenance` and the flags are null. All other rows and
fields must match apart from the resulting tier if the block had met T1.

The LVS report must pin the `sky130_fd_sc_hd` SPICE source and its digest
for the [selected PDK](../../../docs/pdk-pin.md). The worker rechecks this
record before `klt lvs --check`, which only hashes sources the report lists.
When hosted checks skip a report, the worker verifies its deck and the
actual source bytes.

Run the replay on a store-connected worker:

```sh
bash digital/control-integration/pnr/replay_selected_revision.sh
```

It verifies custody, then checks the records and runs the P&R audit, the
DRC, LVS and ERC freshness checks, the PDN replay, the item 2 and item 10
re-checks and the exact re-grade inside one `exec`. It uses the tool pins
of `.github/workflows/signoff.yml` in a throwaway environment. The first
failure stops it with a nonzero exit. A successful run ends with `Replay passed`.

The stored cases are covered by fixtures only (`test_layout_revision.py`),
with a stand-in for `klt artifact`. They show what the checks accept and
refuse. They do not show that the store holds any layout, and the replay
has not been run on a stored revision of this block. Storing a
revision, and publishing it, is described in
[`manifests/artifacts/README.md`](../../../manifests/artifacts/README.md).

## Gate-level LVS

The `4.digital` report compares `run/gc_ctrl_top.gds` against
`run/gc_ctrl_top.v`, the as-built gate-level netlist from the same route.
KLayout treats the standard cells as black boxes for the signal comparison.
All 46 signal pins match by name. The power check covers 22,374 instances
and verifies the four assignments in the DEF `SPECIALNETS` section.
`VGND` and `VNB` connect to `VSS`. `VPWR` and `VPB` connect to `VDD`.

Both checks report `match`. The LVS report lists five warnings
(`mismatch_count: 5`, `error_count: 0`):

- Three `topology` warnings for the empty `nfet`, `pfet` and `pnp` device
  classes. The black-box signal comparison extracts no devices of these
  classes, so these are not topology mismatches.
- One `topology.power_only_pruned` warning. The signal comparison removes
  the layout-side `sky130_fd_sc_hd__fill_1`, `sky130_fd_sc_hd__fill_2`,
  `sky130_fd_sc_hd__fill_4`, `sky130_fd_sc_hd__fill_8` and
  `sky130_fd_sc_hd__tapvpwrvgnd_1` circuits and all their instances before
  comparing. These cells have only power and ground pins. The separate
  power check still verifies the well and substrate connections as
  described below.
- One `topology.top_level_pins_anchored` warning records that the comparison
  anchors all 46 signal pins by name. This prevents a swap between
  topologically identical bus bits from passing the comparison.

The following commands regenerate the report and check both verdicts.
Run them from this directory with the same sky130A PDK.

```sh
export PDK_ROOT="${PDK_ROOT:-$HOME/.ciel}"
uv run --no-project --isolated --with klayout-tools==0.10.0 --with klayout==0.30.13 \
  klt lvs gc_ctrl_top.lvs.request.json --format json > gc_ctrl_top.lvs.result.json
jq -e '.status == "match" and .power_connectivity.status == "match"
       and .power_connectivity.unchecked_expected_pins == []' gc_ctrl_top.lvs.result.json
```

For a freshness check, use the same tool versions with
`klt lvs --check gc_ctrl_top.lvs.result.json`. To replay the saved request
and compare the report byte for byte, pipe the LVS JSON output to
`cmp gc_ctrl_top.lvs.result.json -`. klt 0.10.0's `--check --rerun`
expands the portable LEF path and reports that spelling change as drift.
The block manifest is graded with the repository's klt 0.9.2 signoff pin.

The library LEF identifies the well and substrate pins. klt checks `VPB`
through the merged n-well conductor and `VNB` through a flat NMOS bulk
extraction. The signal comparison's `body_verification.status` is
`unchecked` because it extracts no MOS devices. That field does not describe
the separate power-connectivity check. The request uses the drawn rail labels
and the boundary pin names from `run/gc_ctrl_top.def`. Applying internal DEF
net names during the flat pass would name the ground rail `_3_` because the
sky130 deck merges the tie-low cell's poly resistor into its ground conductor.
An independent `klt extract` with `--def-net-names` and only
`sky130_fd_sc_hd__conb_1` abstracted found all 30,696 NMOS bodies on `VSS`.

### Reachability of routed power straps

The LVS `power_connectivity` result above verifies device pin assignments. A
strap fragment with no device contact can escape that check. Digital item 11
cites the routed ERC report. The additional strap measurement comes from
[check_pdn_reachability.py](check_pdn_reachability.py), which reads the VDD and VSS
wire footprints on met1, met4 and met5 from the routed DEF's `SPECIALNETS`.
It checks the full area of each footprint against the drawn GDS metal. It
traces physical connectivity through li1, met1–met5 and their intervening
cuts, including shapes in placed cells. The trace starts at the top-level
VDD or VSS text on 72/5. Ordinary DEF signal wires contribute no expected
footprints.

Run from this directory with KLayout 0.30.13. The six rows below are the
result on the committed DEF and GDS. A missing region is an undrawn part of
a DEF footprint. An unreachable fragment is a contiguous part that is drawn
but has no path to its own supply label. Either causes exit 1.

```sh
uv run --no-project --isolated --with klayout==0.30.13 python -I check_pdn_reachability.py
```

```text
supply layer DEF_routes missing_regions unreachable_fragments
VDD met1 72 0 0
VDD met4 14 0 0
VDD met5 14 0 0
VSS met1 73 0 0
VSS met4 15 0 0
VSS met5 14 0 0
```

For the negative control, cut a 0.2 µm slot in the VDD met5 stripe at
y = 386.24 µm, between its left edge and its first via. Subtract the slot
from all top-level 72/20 shapes so the overlapping pin polygon is cut too.

```sh
trial=$(mktemp -d)
uv run --no-project --isolated --with klayout==0.30.13 python - "$trial/cut.gds" <<'PY'
import sys
import klayout.db as kdb

layout = kdb.Layout()
layout.read("run/gc_ctrl_top.gds")
metal = layout.top_cell().shapes(layout.layer(72, 20))
slot = kdb.Region(kdb.Box(9900, 385400, 10100, 387100))  # 1 nm database units
cut_metal = kdb.Region(metal) - slot
metal.clear()
metal.insert(cut_metal)
layout.write(sys.argv[1])
PY
uv run --no-project --isolated --with klayout==0.30.13 python -I check_pdn_reachability.py --gds "$trial/cut.gds"
```

The check exited 1. It found one missing region at the slot and one
unreachable VDD fragment to its left. The other five rows still passed.

```text
supply layer DEF_routes missing_regions unreachable_fragments
VDD met5 14 1 1
```

## Supply ERC

`gc_ctrl_top.erc.result.json` is the T1 item 11 (digital) power-delivery
report: `klt erc` traces `VDD` and `VSS` from the met5 labels down to li1
through the full metal and via stack and checks the well and substrate ties.
The report records `erc_status: clean` and `erc_finding_count: 0`. Its top-level
`status` is `not_checked` because the findings-only run skips antenna, so read
`erc_status` for the connectivity verdict.

From the repository root, with klt 0.9.2 and KLayout 0.30.14 (the command is
also in the spec's `_comment`; it exits 4 for the antenna reason above):

    klt erc digital/control-integration/pnr/run/gc_ctrl_top.gds digital/control-integration/pnr/gc_ctrl_top.erc-supply-spec.json --deck sky130 --findings-only --omit-antenna-tables --compact --format json > digital/control-integration/pnr/gc_ctrl_top.erc.result.json

Freshness is `klt erc --check digital/control-integration/pnr/gc_ctrl_top.erc.result.json`
with the same versions.

**What the substrate complement claims.** The `psub_to_vss` tie uses
`well_complement_of: "64/20"` to subtract the merged n-well from the top-cell
extent. The selected top cell is the routed block, so no row boundary clips
the complement. For each merged polygon in the complement, klt requires at
least one P+ tap with a licon1 contact connected to `VSS` through li1. The
routed GDS has one such polygon. Silicon continuity between taps is outside
the scope of this check.

klt derives the complement from the layout on each run, so the digital report
records `erc_coverage.well_assertion_coverage` as `[]`. The analog spec gives
the four explicit box coordinates in `ties[].well_boxes`, and the analog
report records their coverage measurements. [Analog spec](../../../layout/erc-supply-spec.json) · [Analog report](../../../layout/gain_cell_2t_array.erc.result.json)

**Undeclared layers.** `erc_coverage.layers_in_stream_without_declaration`
lists `64/5` (`nwell.label`), `64/59` (`pwell.label`), `67/5` (`li1.label`),
`68/5` (`met1.label`), `70/5` (`met3.label`) and `83/44` (`text.drawing`).
All six carry only text in this GDS. Every conductor level in the stream is
declared. [Pinned SKY130A layer map](https://github.com/RTimothyEdwards/open_pdks/blob/f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7/sky130/klayout/sky130.lyp)

**Negative control.** In a temporary copy of the spec, renaming `VDD` to
`VDD_MISSING` in both the net declaration and the `nwell_to_vdd` tie reference
yields `erc.unconnected_net` with `matched_islands: 0` for `VDD_MISSING` and
`1` for `VSS`, plus 72 `erc.missing_tie` findings (one per n-well body, since
the tie's net no longer exists), and exit 3. It was reproduced under klt 0.9.2
during review of PR #594 and is not rerun by CI.

## Limits (plain statement)

- **Unconstrained run.** No clock period is ratified for this partition, so klt
  created no clock: timing-driven placement, repair_timing and CTS did not run,
  and there is no timing claim. The clock is routed as an ordinary net.
- Item 2 attests a committed, readable, regenerable routed stream. Item 3
  records the separate DRC result below.
- Only the routing-DRC and antenna counts come from OpenROAD's own checks.

## Digital DRC evidence (T1 item 3)

The curated `sky130` deck in klayout-tools 0.9.2 reports zero violations on
`gc_ctrl_top` in the routed GDS. The report binds the layout and deck by SHA-256.

| Input | SHA-256 |
|---|---|
| `run/gc_ctrl_top.gds` | `7561679b815a85943dfa9518a464e5665660cb1494203ffe76fa05034ce97c47` |
| Curated `sky130` deck | `36027b82e3b16075e72b8e21775cde47ba7d08b7636efa4b73e9c34732a28efd` |

From this directory, regenerate the report and check its freshness with the
engine used for the committed evidence.

```sh
uvx --from klayout-tools==0.9.2 --with klayout==0.30.12 klt drc gc_ctrl_top.drc.request.json
uvx --from klayout-tools==0.9.2 --with klayout==0.30.12 klt drc --check gc_ctrl_top.drc.result.json
```

The deck checked 105 rules and skipped 48. The report lists
18 stream layers without rules and 347 unmodeled foundry rules.
The following fields quote the coverage of the `3.digital` claim.

```json
{
  "layers_in_stream_without_rules": [
    "64/5",
    "64/16",
    "64/59",
    "66/15",
    "67/5",
    "67/16",
    "68/5",
    "68/16",
    "70/5",
    "70/16",
    "72/5",
    "72/16",
    "81/4",
    "81/23",
    "83/44",
    "122/16",
    "235/4",
    "236/0"
  ],
  "rules_skipped": [
    "areaid_re.ongrid.1",
    "capm.enclosing.via3.1",
    "capm.separation.via3.1",
    "capm.space.1",
    "capm.width.1",
    "capm2.enclosing.via4.1",
    "capm2.separation.via4.1",
    "capm2.space.1",
    "capm2.width.1",
    "dnwell.angle.1",
    "dnwell.ongrid.1",
    "hvi.angle.1",
    "hvi.ongrid.1",
    "hvntm.angle.1",
    "hvntm.ongrid.1",
    "hvtr.angle.1",
    "hvtr.ongrid.1",
    "lvtn.angle.1",
    "lvtn.ongrid.1",
    "met3.enclosing.capm.1",
    "met4.enclosing.capm2.1",
    "mf.angle.1",
    "mf.ongrid.1",
    "ncm.angle.1",
    "ncm.ongrid.1",
    "nsm.angle.1",
    "nsm.ongrid.1",
    "nwell.enclosed.hvi.1",
    "pad.angle.1",
    "pad.ongrid.1",
    "pwbm.angle.1",
    "pwbm.ongrid.1",
    "pwde.angle.1",
    "pwde.ongrid.1",
    "pwell_rs.angle.1",
    "pwell_rs.ongrid.1",
    "rpm.angle.1",
    "rpm.ongrid.1",
    "rpm.width.1",
    "tunm.angle.1",
    "tunm.ongrid.1",
    "uhvi.angle.1",
    "uhvi.ongrid.1",
    "urpm.width.1",
    "vhvi.angle.1",
    "vhvi.ongrid.1",
    "vpp.angle.1",
    "vpp.ongrid.1"
  ],
  "deck_scope": [
    "cap2m",
    "capm",
    "ct",
    "difftap",
    "li",
    "licon",
    "m1",
    "m2",
    "m3",
    "m4",
    "m5",
    "npc",
    "nsdm",
    "nwell",
    "poly",
    "psdm",
    "rpm",
    "urpm",
    "via",
    "via2",
    "via3",
    "via4",
    "x"
  ]
}
```
