#!/usr/bin/env python3
"""Verify the batch-fleet worker probes against the committed local preflight.

Usage (from the repository root, with the returned artifacts still in place):
    python3 -I sim/loaded-column/cold-corner/verify_worker_probes.py \\
        --outdir sim/loaded-column/cold-corner/results/worker_probes_<stamp> \\
        report_a.json report_b.json report_c.json

Each argument is a native `klt sim` batch report for one of the three probe
requests in klt/probes/, with its per-corner artifacts still in place. The
reducer's worker gate runs first (PDK stamp match at the full forward pin,
client and runner pins, engine version, generated-deck hash, case tags,
sample interval, vector coverage and the independent sense scalar). The 16
case rows of each probe are then compared with the committed local preflight
receipt (results/preflight_20261220T232457Z): artifact byte counts and
SHA-256, waveform shape, and every per-case field against the original
single-column controls. A waveform that is byte-identical to the committed
local one is recorded as exact; anything else fails closed here and needs a
sample-by-sample comparison before the grid is dispatched.

The raw file is the one artifact whose SHA-256 cannot match: ngspice stamps
the run date in the raw header, so the same waveform never hashes the same
twice. The local raw files are not committed, only their SHA-256. For each
probe every second of the local preflight's first fifteen minutes is tried as
its stamp, and the probe passes only if one of them reproduces the committed
hash. That proves the worker raw file is the local one except for the date.

Rows are compared as the appended CSV holds them, every field a string, which
is how analyze_variants.py reads them.

Writes receipt.json and the gzipped native reports into --outdir (new
directory). Exit 0 only when every probe passes every check.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import gzip
import hashlib
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_variants as A
import gen_variant_requests as Q
import preflight_variant_requests as P
import reduce_column_results as RC
import reduce_variant_results as D
import run_variants as RV
from gen_variant_requests import G, V

LOCAL = HERE / "results" / "preflight_20261220T232457Z"
RUN_ID = "worker-probe"
CLIENT = "0.10.0"
ENGINE = "47"
MODELS_LIB_SHA256 = "48de7c677e2c6e7d09b2559279de9f818be71010a4aa933d728eb4db3b133c84"
FIELDS = [*A.MEASURED, "v_sn_sel_sense_v"]
DATE_VALUE = re.compile(rb"^Date: ([^\n]*)\n", re.M)
DATE_FORMAT = "%a %b %d %H:%M:%S  %Y"
LOCAL_WINDOW_S = 15 * 60
HARNESS = ("gen_column_requests.py", "gen_variant_requests.py", "reduce_column_results.py",
           "reduce_variant_results.py", "run_loaded_column.py", "run_variants.py", "variants.py")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_record(path: Path) -> dict:
    data = path.read_bytes()
    return {"name": path.name, "bytes": len(data), "sha256": sha(data)}


def harness_file(name: str) -> Path:
    """The harness lives partly in this directory and partly in its Phase 2 parent."""
    return next(d / name for d in (HERE, HERE.parent) if (d / name).is_file())


def harness_hashes() -> dict:
    out = {name: sha(harness_file(name).read_bytes()) for name in HARNESS}
    for path in sorted((HERE / "klt" / "probes").iterdir()):
        out[f"klt/probes/{path.name}"] = sha(path.read_bytes())
    return out


def local_probe(rec: dict, vid: str, age: str, sel: int) -> dict:
    return next(p for p in rec["probes"]
                if (p["variant_id"], p["age"], p["sel_row"]) == (vid, age, sel))


def controls(stem: str) -> list[dict]:
    text = gzip.decompress((LOCAL / f"control_{stem}.csv.gz").read_bytes()).decode()
    return list(csv.DictReader(io.StringIO(text)))


def as_written(rows: list[dict]) -> list[dict]:
    """Rows as the appended CSV holds them and analyze_variants.py reads them."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, RV.FIELDS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return list(csv.DictReader(io.StringIO(buf.getvalue())))


def raw_is_local_modulo_date(raw: bytes, local_sha256: str, first: datetime.datetime) -> bool:
    """True when `raw` equals the committed local raw file except for its date line."""
    m = DATE_VALUE.search(raw)
    if not m:
        return False
    head, tail = raw[:m.start(1)], raw[m.end(1):]
    for n in range(LOCAL_WINDOW_S + 1):
        stamp = (first + datetime.timedelta(seconds=n)).strftime(DATE_FORMAT).encode()
        if len(stamp) != len(m.group(1)):
            return False
        if sha(head + stamp + tail) == local_sha256:
            return True
    return False


def worst_by_field(rows: list[dict], ref: list[dict]) -> dict:
    by_key = {tuple(str(r[k]) for k in A.KEY): r for r in ref}
    return {f: A.reproduce(rows, by_key, fields=[f])["worst"] for f in FIELDS}


def case_rows(rows: list[dict], control: list[dict]) -> list[dict]:
    """Per-case status, the headline readings and the worst control difference."""
    by_key = {tuple(str(r[k]) for k in A.KEY): r for r in control}
    out = []
    for r in sorted(rows, key=lambda r: r["pattern_rows3210"]):
        ref = by_key[tuple(str(r[k]) for k in A.KEY)]
        diffs = sorted(((abs(A.f(r[f]) - A.f(ref[f])) / max(abs(A.f(r[f])), abs(A.f(ref[f]))), f)
                        for f in FIELDS if A.f(r[f]) is not None and A.f(ref[f]) is not None
                        and A.f(r[f]) != A.f(ref[f])), reverse=True)
        out.append({"pattern_rows3210": r["pattern_rows3210"], "stored_value": r["stored_value"],
                    "status": r["status"], "v_rbl_sense_v": r["v_rbl_sense_v"], "latency_s": r["latency_s"],
                    "latency_reason": r["latency_reason"], "v_sn_sel_sense_v": r["v_sn_sel_sense_v"],
                    "worst_control_rel_diff": diffs[0][0] if diffs else 0.0,
                    "worst_control_field": diffs[0][1] if diffs else None})
    return out


def same_result(a: dict, b: dict) -> bool:
    return all(a[k] == b[k] for k in ("n_compared", "n_bit_identical", "missing_reference", "rel_tol", "worst", "ok"))


def models_library_ok(env: dict) -> bool:
    remote = env["remote"]
    return (env.get("models_lib_sha256") == MODELS_LIB_SHA256
            and remote.get("runner_models_lib_sha256") == MODELS_LIB_SHA256
            and (remote.get("models_lib_comparison") or {}).get("status") == "match")


def verify(path: Path, rows: list[dict], rec: dict) -> dict:
    raw_report = path.read_bytes()
    report = json.loads(raw_report)
    env = report["environment"]
    remote = env["remote"]
    worker = remote["worker_environment"]
    name = Path(report["netlist"]["path"]).name
    vid, age, sel, points = next(j for j in Q.jobs(probes=True) if f"{j[0]}_{j[1]}_sel{j[2]}.spice" == name)
    stem = f"{vid}_{age}_sel{sel}_{points[0][0]}_{points[0][1]}"
    local = local_probe(rec, vid, age, sel)
    prov = RC.gate(report)
    corner, = report["corners"]
    rows = as_written([r for r in rows
                       if (r["variant_id"], r["age_label"], int(r["sel_row"])) == (vid, age, sel)])
    files = {k: file_record(Path(corner["artifacts"][k])) for k in ("waveform", "raw")}
    wave = json.loads(Path(corner["artifacts"]["waveform"]).read_bytes())
    control = controls(stem)
    by_field = worst_by_field(rows, control)
    equivalent = {f: {"worker_abs_diff": w["abs_diff"], "local_abs_diff": ref["abs_diff"],
                      "abs_diff_gap": abs(w["abs_diff"] - ref["abs_diff"]), "same_worst_key": w["key"] == ref["key"]}
                  for f, w, ref in ((f, by_field[f], ref) for f, ref in
                                    local["single_column_worst_by_relative_difference"].items())}
    checks = {
        "report_pass": report.get("status") == "pass" and corner["status"] == "pass",
        "client_pin": prov["client_klt_version"] == CLIENT,
        "runner_recorded": prov["runner_klt_version"] != "unknown",
        "engine": env.get("engine_version") == ENGINE,
        "pdk_stamp_comparison_match": (worker.get("pdk_stamp_comparison") or {}).get("status") == "match",
        "worker_stamp_names_pin": RV.PDK_OPEN_PDKS_COMMIT in prov["pdk_stamp_text"],
        "models_library": models_library_ok(env),
        "deck_is_committed_probe": env.get("netlist_sha256")
        == local["files"]["netlist"]["sha256"] == sha((HERE / "klt/probes" / name).read_bytes()),
        "cases": len(rows) == local["cases"] == 16 and all(r["status"] == "ok" for r in rows),
        "vectors": len(wave["variables"]) == local["vectors"] == 145,
        "timepoints": len(wave["points"]) == local["timepoints"],
        "tstop": wave["points"][-1][0] == local["tstop_s"],
        "waveform_bytes": files["waveform"]["bytes"] == local["files"]["waveform"]["bytes"],
        "raw_bytes": files["raw"]["bytes"] == local["files"]["raw"]["bytes"],
        "waveform_identical_to_local": files["waveform"]["sha256"] == local["files"]["waveform"]["sha256"],
        "raw_identical_to_local_modulo_date": raw_is_local_modulo_date(
            Path(corner["artifacts"]["raw"]).read_bytes(), local["files"]["raw"]["sha256"],
            datetime.datetime.fromisoformat(rec["timestamp_utc"])),
        "control_comparison_matches_local": all(e["abs_diff_gap"] == 0 and e["same_worst_key"]
                                                for e in equivalent.values()),
    }
    out = {
        "variant_id": vid, "variant_sha": V.variant_sha(vid), "corner": corner["process"],
        "temp_c": corner["temperature_c"], "age": age, "sel_row": sel,
        "job_id": prov["job_id"], "region": remote.get("region"), "instance_id": remote.get("instance_id"),
        "instance_type": remote.get("instance_type"), "ami_id": remote.get("ami_id"),
        "client_submitted_at": remote.get("client_submitted_at"),
        "client_launched_at": remote.get("client_launched_at"),
        "client_status_terminal_at": remote.get("client_status_terminal_at"),
        "client_klt_version": prov["client_klt_version"], "runner_klt_version": prov["runner_klt_version"],
        "ngspice_version": prov["ngspice_version"], "worker_pdk_stamp": prov["pdk_stamp_text"],
        "worker_pdk_stamp_sha256": prov["pdk_stamp_sha256"], "worker_cpu": worker.get("cpu_model"),
        "worker_ngspice_sha256": (worker.get("simulator") or {}).get("binary_sha256"),
        "runtime_s": corner.get("runtime_s"), "cases": len(rows), "vectors": len(wave["variables"]),
        "timepoints": len(wave["points"]), "tstop_s": wave["points"][-1][0],
        "files": files, "report": {"name": f"report_{stem}.json.gz", "bytes": len(raw_report),
                                   "sha256": sha(raw_report)},
        "checks": checks, "case_rows": case_rows(rows, control),
        "control_worst_by_field": by_field, "local_worst_by_field": equivalent,
    }
    if vid == "baseline":
        archive = {tuple(r[k] for k in A.KEY): r for r in A.read_csv(A.PHASE2_CSV)
                   if r["run_id"] == A.FORWARD_PHASE2_RUN
                   and r["pdk_open_pdks_commit"] == RV.PDK_OPEN_PDKS_COMMIT}
        compatible = P.readings(D.measurements(corner, wave, knobs=V.knobs(vid), age=age, sel=sel,
                                               phase2_comparison=True), control)
        out["phase2_reference_run"] = A.FORWARD_PHASE2_RUN
        out["absolute_threshold_vs_phase2"] = A.reproduce(compatible, archive)
        out["waveform_vs_phase2"] = A.reproduce(rows, archive)
        checks["absolute_threshold_reproduces_phase2"] = out["absolute_threshold_vs_phase2"]["ok"]
        checks["matches_local_phase2_comparisons"] = same_result(
            out["absolute_threshold_vs_phase2"], local["absolute_threshold_vs_phase2"]) and same_result(
            out["waveform_vs_phase2"], local["waveform_vs_phase2"])
    out["ok"] = all(checks.values())
    out["failed_checks"] = [k for k, v in checks.items() if not v]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reports", type=Path, nargs="+")
    ap.add_argument("--outdir", type=Path, required=True, help="new directory for the receipt and reports")
    a = ap.parse_args(argv)
    rec = json.loads((LOCAL / "receipt.json").read_bytes())
    probes = []
    try:
        rows = D.read_reports(a.reports, RUN_ID, probes=True)
        for path in a.reports:
            probes.append(verify(path, rows, rec))
    except (KeyError, OSError, RuntimeError, TypeError, ValueError, StopIteration) as e:
        print(f"worker probe refused: {e}", file=sys.stderr)
        return 1
    names = {(p["variant_id"], p["age"], p["sel_row"]) for p in probes}
    if names != {(v, age, sel) for v, age, sel, _ in Q.jobs(probes=True)} or len(probes) != len(names):
        print("worker probes: need exactly one report for each of the three probes", file=sys.stderr)
        return 1
    a.outdir.mkdir(parents=True, exist_ok=False)
    for path, p in zip(a.reports, probes):
        (a.outdir / p["report"]["name"]).write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    receipt = {
        "run_id": RUN_ID, "backend": "batch", "generated_utc": datetime.datetime.now(
            datetime.timezone.utc).isoformat(timespec="seconds"),
        "repo_git_sha": RV.repo_git_sha(G.REPO), "pdk_open_pdks_commit": RV.PDK_OPEN_PDKS_COMMIT,
        "client_klt_version": CLIENT, "local_preflight": LOCAL.name,
        "local_receipt_sha256": sha((LOCAL / "receipt.json").read_bytes()),
        "harness_sha256": harness_hashes(), "probes": probes, "ok": all(p["ok"] for p in probes),
    }
    (a.outdir / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    for p in probes:
        print(f"{p['variant_id']:22s} {p['job_id']} runner {p['runner_klt_version']} "
              f"{p['cases']}/16 cases, {p['vectors']} vectors, {p['timepoints']} points, "
              f"waveform {p['files']['waveform']['bytes']} B "
              f"{'identical' if p['checks']['waveform_identical_to_local'] else 'DIFFERS'}: "
              f"{'ok' if p['ok'] else 'FAIL ' + ','.join(p['failed_checks'])}")
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
