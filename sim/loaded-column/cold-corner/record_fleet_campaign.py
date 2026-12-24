#!/usr/bin/env python3
"""Reduce a complete cold-corner fleet campaign and record its receipt.

Usage (from the repository root, after every grid request has returned):
    python3 -I sim/loaded-column/cold-corner/record_fleet_campaign.py \\
        --run-id 20261224T141437Z --reports <dir> \\
        --out sim/loaded-column/cold-corner/results/forward_<run-id> [--jobs 2]

`<dir>` holds one member directory per committed grid request, named after
the request stem, each with its native `klt sim` batch report in
`report.json` and its per-corner artifacts still in place. The reports are
reduced with the same worker gate and waveform measurement as
`reduce_variant_results.py`, in parallel over disjoint subsets of the
declared jobs, and the union is validated exactly as the sequential reducer
validates one set: every declared (deck, corner) unit present exactly once,
nothing missing, duplicated, unexpected, wrong-pin or truncated, one PDK
revision and one simulator across the generation.

Writes into --out (new directory): `variant-rows.csv` (10,176 rows at the
pre-read-relative G2b latency), `phase2-rows.csv` (256 baseline rows at the
Phase 2 absolute latency threshold), `reports.tar` (the native reports, each
gzipped, in request order) and `receipt.json` (job ids, versions, worker
stamps, artifact byte counts and SHA-256, request and deck hashes). Exit 0
only when the generation is complete and qualified.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_variant_requests as Q
import reduce_column_results as RC  # noqa: F401  (the worker gate, via D.read_reports)
import reduce_variant_results as D
import run_variants as RV
import verify_worker_probes as W
from gen_variant_requests import G, V  # noqa: F401  (V: the declared variants)

ARCHIVE = "reports.tar"
VARIANT_ROWS = 10176
PHASE2_ROWS = 256
NOTE_SHA = re.compile(r"(\S+\.spice) sha256:[0-9a-f]{64}; (\S+) waveform sha256:([0-9a-f]{64})")
RUN: dict = {}


def request_stem(job) -> str:
    """The committed request file's stem: the deck and its first corner."""
    vid, age, sel, points = job
    c, t = points[0]
    return f"request_{vid}_{age}_sel{sel}_{c}_{t}"


def jobs_by_request() -> dict:
    """{request stem: job} for the committed grid. A deck with more than four
    corner units is several requests, so the deck name cannot be the key."""
    return {request_stem(job): job for job in Q.jobs()}


def report_path(reports: Path, stem: str) -> Path:
    return reports / stem / "report.json"


def subset_jobs(jobs):
    """Restrict the reducer's declared units to `jobs` (a disjoint subset of the grid)."""
    original = Q.jobs
    Q.jobs = lambda probes=False: [j for j in original(probes) if j in jobs]
    return original


def reduce_chunk(args):
    paths, jobs = args
    original = subset_jobs(jobs)
    try:
        rows = D.read_reports(paths, RUN["id"], probes=False)
        baseline = [p for p in paths
                    if Path(json.loads(p.read_bytes())["netlist"]["path"]).name.startswith("baseline_")]
        comparison = D.read_reports(baseline, RUN["id"], probes=False, phase2_comparison=True) if baseline else []
    finally:
        Q.jobs = original
    return rows, comparison


def file_facts(path: Path) -> dict:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def report_facts(path: Path) -> tuple[dict, bytes]:
    """What the receipt records about one returned request, and its native report."""
    raw = path.read_bytes()
    report = json.loads(raw)
    env = report["environment"]
    remote = env["remote"]
    worker = remote["worker_environment"]
    corners = [{"corner_id": c["corner_id"], "process": c["process"], "temperature_c": c["temperature_c"],
                "status": c["status"], "runtime_s": c.get("runtime_s"),
                "artifacts": {k: file_facts(Path(c["artifacts"][k])) for k in ("waveform", "raw")}}
               for c in report["corners"]]
    facts = {
        "request": path.parent.name, "netlist": Path(report["netlist"]["path"]).name,
        "netlist_sha256": env["netlist_sha256"], "status": report["status"],
        "job_id": remote["job_id"], "region": remote.get("region"), "instance_id": remote.get("instance_id"),
        "instance_type": remote.get("instance_type"), "ami_id": remote.get("ami_id"),
        "client_submitted_at": remote.get("client_submitted_at"), "client_launched_at": remote.get("client_launched_at"),
        "client_status_terminal_at": remote.get("client_status_terminal_at"),
        "client_klt_version": remote.get("client_klt_version"), "runner_klt_version": remote.get("runner_klt_version"),
        "engine_version": env.get("engine_version"), "models_lib_sha256": env.get("models_lib_sha256"),
        "worker_pdk_stamp": (worker.get("pdk") or {}).get("stamp_text"),
        "pdk_stamp_comparison": (worker.get("pdk_stamp_comparison") or {}).get("status"),
        "worker_cpu": worker.get("cpu_model"), "corners": corners,
        "report": {"name": f"{path.parent.name}/report.json.gz", "bytes": len(raw),
                   "sha256": hashlib.sha256(raw).hexdigest()},
    }
    return facts, raw


def qualify(rows: list, comparison: list, facts: list, declared: dict) -> list[str]:
    """Problems that keep a returned campaign from being a qualified generation."""
    problems = []
    key = lambda r: (r["variant_id"], r["corner"], r["temp_c"], r["age_label"], r["sel_row"], r["pattern_rows3210"])
    expected_units = {(stem, c, t) for stem, job in declared.items() for c, t in job[3]}
    seen_units = [(f["request"], c["process"], c["temperature_c"]) for f in facts for c in f["corners"]]
    if set(seen_units) != expected_units or len(seen_units) != len(expected_units):
        problems.append("returned units differ from the declared grid")
    if len(rows) != VARIANT_ROWS or len({key(r) for r in rows}) != VARIANT_ROWS:
        problems.append(f"{len(rows)} variant rows, {len({key(r) for r in rows})} distinct")
    if len(comparison) != PHASE2_ROWS or {key(r) for r in comparison} != {key(r) for r in rows if r["variant_id"] == "baseline"}:
        problems.append(f"{len(comparison)} Phase 2 comparison rows")
    for field in ("pdk_open_pdks_commit", "ngspice_version", "repo_git_sha"):
        if len({r[field] for r in rows + comparison}) != 1:
            problems.append(f"mixed {field}")
    if not rows or rows[0]["pdk_open_pdks_commit"] != RV.PDK_OPEN_PDKS_COMMIT:
        problems.append("generation is not at the forward pin")
    measured = {(m.group(1), m.group(2)): m.group(3) for r in rows for m in [NOTE_SHA.search(r["notes"])] if m}
    for f in facts:
        bad = (f["status"] != "pass" or f["pdk_stamp_comparison"] != "match"
               or RV.PDK_OPEN_PDKS_COMMIT not in (f["worker_pdk_stamp"] or "")
               or f["client_klt_version"] != W.CLIENT or f["runner_klt_version"] in (None, "unknown")
               or f["engine_version"] != W.ENGINE or f["models_lib_sha256"] != W.MODELS_LIB_SHA256
               or any(c["status"] != "pass" for c in f["corners"])
               or any(measured.get((f["netlist"], c["corner_id"])) != c["artifacts"]["waveform"]["sha256"]
                      for c in f["corners"]))
        if bad:
            problems.append(f"unqualified report {f['request']} ({f['job_id']})")
    if len({f["job_id"] for f in facts}) != len(facts):
        problems.append("a job id serves two requests")
    return problems


def write_csv(path: Path, fields, rows: list) -> None:
    with open(path, "x", newline="") as fh:
        writer = csv.DictWriter(fh, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_receipt(out: Path, run_id: str, rows: list, facts: list) -> dict:
    corners = [c for f in facts for c in f["corners"]]
    receipt = {
        "run_id": run_id, "backend": "batch", "generated_utc": datetime.datetime.now(
            datetime.timezone.utc).isoformat(timespec="seconds"),
        "repo_git_sha": RV.repo_git_sha(G.REPO), "pdk_open_pdks_commit": RV.PDK_OPEN_PDKS_COMMIT,
        "client_klt_version": W.CLIENT, "capacity_wait_s": 600, "grid_archive_sha256": W.sha(
            (HERE / "klt/grid.tar.gz").read_bytes()),
        "harness_sha256": W.harness_hashes(),
        "runner_klt_versions": sorted({f["runner_klt_version"] for f in facts}),
        "ngspice_versions": sorted({r["ngspice_version"] for r in rows}),
        "worker_pdk_stamps": sorted({f["worker_pdk_stamp"] for f in facts}),
        "instance_types": sorted({f["instance_type"] for f in facts}), "amis": sorted({f["ami_id"] for f in facts}),
        "requests": len(facts), "corners": len(corners), "units_by_age": {
            age: sum(1 for f in facts for c in f["corners"] if f"_{age}_" in f["request"])
            for age in ("fresh", "refresh_bound")},
        "submitted_first": min(f["client_submitted_at"] for f in facts),
        "terminal_last": max(f["client_status_terminal_at"] for f in facts),
        "waveform_bytes": sum(c["artifacts"]["waveform"]["bytes"] for c in corners),
        "raw_bytes": sum(c["artifacts"]["raw"]["bytes"] for c in corners),
        "largest_waveform_bytes": max(c["artifacts"]["waveform"]["bytes"] for c in corners),
        "largest_request_bytes": max(sum(c["artifacts"][k]["bytes"] for c in f["corners"])
                                     for f in facts for k in ("waveform", "raw")),
        "rows": {name: W.file_record(out / name) for name in ("variant-rows.csv", "phase2-rows.csv", ARCHIVE)},
        "reports": facts,
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    return receipt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--reports", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2, help="reducer processes (the host is shared)")
    a = ap.parse_args(argv)
    RUN["id"] = a.run_id
    declared = jobs_by_request()
    chunks = [[] for _ in range(a.jobs)]
    for i, (stem, job) in enumerate(sorted(declared.items())):
        path = report_path(a.reports, stem)
        if not path.is_file():
            print(f"campaign incomplete: no report for {stem} ({job[0]}_{job[1]}_sel{job[2]}.spice)", file=sys.stderr)
            return 1
        chunks[i % a.jobs].append((path, job))
    rows, comparison = [], []
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for part, comp in ex.map(reduce_chunk, [([p for p, _ in items], [j for _, j in items]) for items in chunks]):
            rows += part
            comparison += comp
    key = lambda r: (r["variant_id"], r["corner"], r["temp_c"], r["age_label"], r["sel_row"], r["pattern_rows3210"])
    rows.sort(key=key)
    comparison.sort(key=key)
    facts, archive = [], []
    for stem in sorted(declared):
        f, raw = report_facts(report_path(a.reports, stem))
        facts.append(f)
        archive.append((f["report"]["name"], gzip.compress(raw, mtime=0)))
    problems = qualify(rows, comparison, facts, declared)
    if problems:
        print("campaign refused:\n  " + "\n  ".join(problems[:40]), file=sys.stderr)
        return 1
    a.out.mkdir(parents=True, exist_ok=False)
    write_csv(a.out / "variant-rows.csv", RV.FIELDS, rows)
    write_csv(a.out / "phase2-rows.csv", G.R.FIELDS, comparison)
    with tarfile.open(a.out / ARCHIVE, "w", format=tarfile.PAX_FORMAT) as tar:
        for name, zipped in archive:
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(zipped), 0
            tar.addfile(info, io.BytesIO(zipped))
    receipt = write_receipt(a.out, a.run_id, rows, facts)
    print(f"{len(facts)} reports, {receipt['corners']} corners, {len(rows)} variant rows, "
          f"{len(comparison)} comparison rows, {receipt['waveform_bytes'] / 1e9:.2f} GB of waveform JSON")
    return 0


if __name__ == "__main__":
    sys.exit(main())
