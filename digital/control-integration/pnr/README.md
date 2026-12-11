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
- Item 2 attests a committed, readable, regenerable routed stream. It is not a
  DRC/LVS/timing signoff of that stream; those are later T1 rows.
- Only the routing-DRC and antenna counts come from OpenROAD's own checks.
