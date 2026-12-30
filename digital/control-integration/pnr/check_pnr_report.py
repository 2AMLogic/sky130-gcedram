#!/usr/bin/env python3
"""Audit the committed klt place-and-route report for gc_ctrl_top.

Run from anywhere: python3 -I digital/control-integration/pnr/check_pnr_report.py
Exit 0 only if the report says: route stage reached, status ok, zero routing
DRC and antenna violations, a PDN with a named tapcell master, a complete
placed-power audit, and the GDS/DEF/Verilog it names are the committed
gc_ctrl_top files.
Stdlib only. This is a structural check of the flow's own report; it is not a
DRC/LVS of the routed stream and makes no timing claim (the run is
unconstrained: no clock period was ratified for this partition).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REPORT = os.path.join(HERE, "gc_ctrl_top.pnr.report.json")
OUTPUTS = {
    "gds_path": "digital/control-integration/pnr/run/gc_ctrl_top.gds",
    "def_path": "digital/control-integration/pnr/run/gc_ctrl_top.def",
    "verilog_path": "digital/control-integration/pnr/run/gc_ctrl_top.v",
}


def main():
    r = json.load(open(REPORT))
    p = r["power"]
    checks = {
        "status ok": r["status"] == "ok",
        "stage_reached route": r["stage_reached"] == "route",
        "route_drc_violation_count 0": r["route_drc_violation_count"] == 0,
        "antenna_violation_count 0": r["antenna_violation_count"] == 0,
        "pdn": p["pdn"] is True and p["global_connect"] is True,
        "tapcell master named": bool(p["tapcell_master"]) and not p["tapless"],
        "placed power audit complete": p["placed"]["status"] == "complete"
        and p["placed"]["tapcells"] > 0,
    }
    for key, expected in OUTPUTS.items():
        ref = r.get(key)
        checks[key + " committed"] = (
            isinstance(ref, dict)
            and ref.get("scope") == "repo"
            and ref.get("path") == expected
            and os.path.isfile(os.path.join(REPO, expected))
        )
    bad = [k for k, v in checks.items() if not v]
    for k, v in checks.items():
        print(("PASS " if v else "FAIL ") + k)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
