# gc_ctrl_top place-and-route (issue #231, T1 item 2, digital)

`klt place-and-route` of the committed gate-level netlist
(`../synth/run/gc_ctrl_top_synth.v`) on `sky130_fd_sc_hd`, `ss_100C_1v60` liberty,
OpenROAD engine, through the `route` stage, with a PDN (`power.preset: sky130hd`)
and tapcell `sky130_fd_sc_hd__tapvpwrvgnd_1` (14 um pitch).

| File | Purpose |
|---|---|
| `gc_ctrl_top.pnr.json` | the flow: place-and-route request (seed 1, 35% target utilization, `portable_paths`) |
| `gc_ctrl_top.pnr.report.json` | the klt report (0 route DRC, 0 antenna violations, complete power audit) |
| `run/gc_ctrl_top.gds` / `.def` / `.v` | routed stream, routed DEF, as-built netlist (unconstrained run, no CTS: see Limits) |
| `check_pnr_report.py` | stdlib audit of the report, run as the item 2 declared check |
| `regenerate_pnr.py` | clean rerun and SHA-256 comparison with the committed GDS |
| `gc_ctrl_top.lvs.request.json` / `gc_ctrl_top.lvs.result.json` | gate-level LVS request and report for the routed controller |

From the repository root, with klt revision
`e500c682f4d6e414a66052543d5ad1827fbf127e` and OpenROAD
`26Q3-1510-g6cb3f2b704` on `PATH`, and the sky130A PDK at open_pdks revision
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), run:

    python3 -I digital/control-integration/pnr/regenerate_pnr.py --threads 2

The script copies the request and input netlist into a fresh temporary tree
with the same relative paths. It runs `klt place-and-route` locally on two
threads (about 25 minutes) and exits nonzero unless the routed GDS SHA-256
matches the committed GDS. It prints and retains the temporary directory with
the new report and outputs for inspection. Set `TMPDIR` to choose a filesystem
with room for the routing intermediates. The tracked report and layout are
left untouched. The attestation is `attest/item2.digital.envelope.json`
(`attest/item2.digital.json`), cited as `2.digital`.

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

## Limits (plain statement)

- **Unconstrained run.** No clock period is ratified for this partition, so klt
  created no clock: timing-driven placement, repair_timing and CTS did not run,
  and there is no timing claim. The clock is routed as an ordinary net.
- Item 2 attests a committed, readable, regenerable routed stream. It is not a
  DRC/LVS/timing signoff of that stream; those are later T1 rows.
- Only the routing-DRC and antenna counts come from OpenROAD's own checks.
