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
| `check_pnr_report.py` | stdlib audit of the report, run as the item 2 declared check |
| `regenerate_pnr.py` | clean rerun and SHA-256 comparison with the committed GDS |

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
