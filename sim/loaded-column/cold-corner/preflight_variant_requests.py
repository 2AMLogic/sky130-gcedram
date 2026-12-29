#!/usr/bin/env python3
"""Replay the three local waveform probes and their original single-column controls.

The output directory holds the native klt reports, full waveforms, control CSVs
and a receipt with their hashes. These are local transport/measurement checks.
Fleet evidence goes through reduce_variant_results.py and its worker stamp gate.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_variants as A
import gen_variant_requests as Q
import reduce_variant_results as D
import run_variants as RV

KLT = ["uvx", "--from", "klayout-tools==0.10.0", "klt"]


def readings(values, cases):
    rows = []
    for case in cases:
        p = int(case["pattern_rows3210"], 2)
        row = {k: str(case[k]) for k in A.KEY}
        for field, v in values[p].items():
            row[field] = "" if v is None else v if isinstance(v, str) else f"{v:.6e}"
        rows.append(row | {"status": "ok"})
    return rows


def run(out, root):
    lib = RV.resolve_ngspice_lib(root, "sky130A")
    if not RV.check_ngspice_available(lib):
        raise ValueError("probe PDK or simulator does not match the repository pin")
    version = subprocess.check_output(KLT + ["--version"], text=True).strip()
    if version != "klt 0.10.0":
        raise ValueError(f"unexpected campaign client {version}")
    out.mkdir(parents=True, exist_ok=False)
    Q.main(["--outdir", str(out), "--probes"])
    now = datetime.datetime.now(datetime.timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ")
    prov = dict(timestamp_utc=now.isoformat(timespec="seconds"), repo_git_sha=RV.repo_git_sha(Q.G.REPO),
                pdk_open_pdks_commit=RV.PDK_OPEN_PDKS_COMMIT, ngspice_version=RV.ngspice_version())
    receipt = {"run_id": run_id, "backend": "local", **prov, "klt_version": version, "probes": []}
    for vid, c, t, age, sel in Q.PROBES:
        stem = f"{vid}_{age}_sel{sel}_{c}_{t}"
        req = out / f"request_{stem}.json"
        path = out / f"report_{stem}.json"
        subprocess.run(KLT + ["sim", str(req), "--backend", "local", "--pdk-root", str(root),
                              "--outdir", str(out / stem), "--report-out", str(path)], check=True)
        report = json.loads(path.read_bytes())
        corner, = report["corners"]
        if (corner["process"], corner["temperature_c"], corner["status"]) != (c, t, "pass"):
            raise ValueError(f"unexpected probe corner in {path}")
        artifacts = {k: Path(corner["artifacts"][k]) for k in ("waveform", "raw")}
        wave = json.loads(artifacts["waveform"].read_bytes())
        args = (corner, wave, Q.V.knobs(vid), age, sel)
        values = D.measurements(*args)
        cases = RV.run_batch((vid, lib, c, t, age, [(p, sel) for p in Q.G.PATTERNS], Q.G.c_sn_farads(),
                              run_id, prov, Q.G.TMAX_S))
        if any(row["status"] != "ok" for row in cases):
            raise ValueError(f"single-column control failed for {stem}")
        control = out / f"control_{stem}.csv"
        with control.open("x", newline="") as fh:
            writer = csv.DictWriter(fh, RV.FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(cases)
        compared = readings(values, cases)
        ref = {tuple(str(row[k]) for k in A.KEY): row for row in cases}
        deltas = {f: A.reproduce(compared, ref, fields=[f])["worst"]
                  for f in [*A.MEASURED, "v_sn_sel_sense_v"]}
        files = {"request": req, "netlist": out / json.loads(req.read_text())["netlist"],
                 "report": path, "control": control, **artifacts}
        rec = {"variant_id": vid, "variant_sha": Q.V.variant_sha(vid), "corner": c, "temp_c": t,
               "age": age, "sel_row": sel, "cases": len(cases), "vectors": len(wave["variables"]),
               "timepoints": len(wave["points"]), "tstop_s": wave["points"][-1][0],
               "files": {k: {"name": f.name, "bytes": f.stat().st_size, "sha256": RV.sha256_hex(f)}
                         for k, f in files.items()}, "single_column_worst_by_relative_difference": deltas}
        if vid == "baseline":
            archive = {tuple(r[k] for k in A.KEY): r for r in A.read_csv(A.PHASE2_CSV)
                       if r["run_id"] == A.FORWARD_PHASE2_RUN
                       and r["pdk_open_pdks_commit"] == RV.PDK_OPEN_PDKS_COMMIT}
            compatible = readings(D.measurements(*args, phase2_comparison=True), cases)
            rec["phase2_reference_run"] = A.FORWARD_PHASE2_RUN
            rec["waveform_vs_phase2"] = A.reproduce(compared, archive)
            rec["absolute_threshold_vs_phase2"] = A.reproduce(compatible, archive)
            if not rec["absolute_threshold_vs_phase2"]["ok"]:
                raise ValueError(f"compatible same-pin comparison failed: {rec['absolute_threshold_vs_phase2']}")
        receipt["probes"].append(rec)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--outdir", type=Path, required=True, help="new directory for this replay")
    ap.add_argument("--pdk-root", help="forward-pin PDK root (default: PDK_ROOT or ~/.ciel)")
    a = ap.parse_args()
    run(a.outdir.resolve(), RV.resolve_pdk_root(a.pdk_root).resolve())
