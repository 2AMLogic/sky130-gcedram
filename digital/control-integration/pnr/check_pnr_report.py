#!/usr/bin/env python3
"""Audit the committed klt place-and-route report for gc_ctrl_top.

Run from anywhere: python3 -I digital/control-integration/pnr/check_pnr_report.py
Exit 0 only if the report says: route stage reached, status ok, zero routing
DRC and antenna violations, a PDN with a named tapcell master, a complete
placed-power audit, and the GDS/DEF/Verilog it names are the gc_ctrl_top files
of the layout revision selected in gc_ctrl_top.layout-revisions.json.

A tracked output must be a tracked file whose bytes hash to the selected
digest, so stale bytes at the path fail. An output held in the artifact store
must be exactly one manifest entry with that name, digest and size; the file
at its path in the checkout, if any, is an earlier revision and is not read.
Such an output is reported as `selected`, not `committed`: it counts as
committed only with `--custody`, which needs the artifact broker and a
broker-backed `klt artifact verify` that reports `ok` for it
(layout_revision.py).

Stdlib plus git. This is a structural check of the flow's own report; it is
not a DRC/LVS of the routed stream and makes no timing claim (the run is
unconstrained: no clock period was ratified for this partition).
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # `python -I` safe
import layout_revision as LR  # noqa: E402

OUTPUTS = {
    "gds_path": "digital/control-integration/pnr/run/gc_ctrl_top.gds",
    "def_path": "digital/control-integration/pnr/run/gc_ctrl_top.def",
    "verilog_path": "digital/control-integration/pnr/run/gc_ctrl_top.v",
}
ROLE = {key: role for role, key in LR.REPORT_KEYS.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--custody", action="store_true",
                    help="also require broker-backed verification of each stored output")
    ap.add_argument("--klt", default="klt", help="klt executable for --custody")
    ap.add_argument("--repo", type=Path, default=LR.REPO, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    repo = args.repo.resolve()

    r = json.load(open(repo / LR.PNR_REPORT))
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
    notes = []
    try:
        revision = LR.selected_revision(LR.load_index(repo))
    except LR.RevisionError as exc:
        revision = None
        notes.append(str(exc))
    checks["layout revision selected"] = revision is not None
    custody = []
    if revision is not None and args.custody:
        custody = LR.custody_errors(repo, revision, args.klt)
    for key, expected in OUTPUTS.items():
        if revision is None:
            checks[key + " committed"] = False
            continue
        ref = r.get(key)
        inp = revision["inputs"][ROLE[key]]
        problems = LR.input_errors(repo, inp)
        if not (isinstance(ref, dict) and ref.get("scope") == "repo"
                and ref.get("path") == expected == inp["path"]):
            problems.append(f"{key}: the report and the selected revision must both name "
                            f"{expected}")
        if inp["source"] == "tracked":
            label = key + " committed"
        elif args.custody:
            label = key + " committed (stored, broker-verified)"
            problems += custody  # all or nothing: one manifest carries the revision
        else:
            label = key + " selected (stored; custody not verified by this run)"
        checks[label] = not problems
        notes += problems
    bad = [k for k, v in checks.items() if not v]
    for k, v in checks.items():
        print(("PASS " if v else "FAIL ") + k)
    for note in dict.fromkeys(notes):
        print("  " + note)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
