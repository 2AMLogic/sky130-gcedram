# gc_ctrl_top place-and-route (issue #231, T1 item 2, digital)

`klt place-and-route` of the committed gate-level netlist
(`../synth/run/gc_ctrl_top_synth.v`) on `sky130_fd_sc_hd`, `ss_100C_1v60` liberty,
OpenROAD engine, through the `route` stage, with a PDN (`power.preset: sky130hd`)
and tapcell `sky130_fd_sc_hd__tapvpwrvgnd_1` (14 um pitch).

| File | Purpose |
|---|---|
| `gc_ctrl_top.pnr.json` | the flow: place-and-route request (seed 1, 37% utilization, `portable_paths`) |
| `gc_ctrl_top.pnr.report.json` | the klt report (0 route DRC, 0 antenna violations, complete power audit) |
| `run/gc_ctrl_top.gds` / `.def` / `.v` | routed stream, routed DEF, as-built netlist (unconstrained run, no CTS: see Limits) |
| `check_pnr_report.py` | stdlib audit of the report, run as the item 2 declared check |

Regenerate (about 25 min on 2 threads; needs `openroad` and sky130A):

    klt place-and-route digital/control-integration/pnr/gc_ctrl_top.pnr.json --pdk sky130A --threads 2 --format json > digital/control-integration/pnr/gc_ctrl_top.pnr.report.json

A from-scratch rerun reproduced the DEF, as-built netlist and GDS byte for byte
(GDS sha256 `7561679b...`). The attestation is `attest/item2.digital.envelope.json`
(`attest/item2.digital.json`), cited as `2.digital`.

## Limits (plain statement)

- **Unconstrained run.** No clock period is ratified for this partition, so klt
  created no clock: timing-driven placement, repair_timing and CTS did not run,
  and there is no timing claim. The clock is routed as an ordinary net.
- Item 2 attests a committed, readable, regenerable routed stream. It is not a
  DRC/LVS/timing signoff of that stream; those are later T1 rows.
- Only the routing-DRC and antenna counts come from OpenROAD's own checks.
