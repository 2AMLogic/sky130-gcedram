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
Phase 2 absolute latency threshold), `reports.tar` (native reports and submit
receipts, including saved retries, plus their settlement records) and
`receipt.json` (job IDs and dispositions, versions, worker stamps, artifact
byte counts and SHA-256, request and deck hashes). Exit 0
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
import tempfile
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fleet_attempts as attempts
import fleet_reports as F
import gen_variant_requests as Q
import reduce_variant_results as D
import run_variants as RV
import verify_worker_probes as W
from gen_variant_requests import G, V  # noqa: F401  (V: the declared variants)

ARCHIVE = "reports.tar"
VARIANT_ROWS = 10176
PHASE2_ROWS = 256
NOTE_SHA = re.compile(r"(\S+\.spice) sha256:[0-9a-f]{64}; (\S+) waveform sha256:([0-9a-f]{64})")


def jobs_by_request() -> dict:
    """{request stem: job} for the committed grid. A deck with more than four
    corner units is several requests, so the deck name cannot be the key."""
    return {F.request_stem(job): job for job in Q.jobs()}


def report_path(reports: Path, stem: str) -> Path:
    return reports / stem / "report.json"


def subset_jobs(jobs):
    """Restrict the reducer's declared units to `jobs` (a disjoint subset of the grid)."""
    original = Q.jobs
    Q.jobs = lambda probes=False: [j for j in original(probes) if j in jobs]
    return original


def reduce_chunk(args):
    paths, jobs, run_id = args
    original = subset_jobs(jobs)
    try:
        rows = D.read_reports(paths, run_id, probes=False)
        baseline = [p for p, job in zip(paths, jobs, strict=True) if job[0] == "baseline"]
        comparison = D.read_reports(baseline, run_id, probes=False, phase2_comparison=True) if baseline else []
    finally:
        Q.jobs = original
    return rows, comparison


def file_facts(path: Path) -> dict:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def corner_facts(corner: dict) -> dict:
    artifacts = {kind: file_facts(Path(corner["artifacts"][kind])) for kind in ("waveform", "raw")}
    if not F.raw_size_matches(corner["artifacts"], artifacts["raw"]["bytes"]):
        raise ValueError(f"{corner['corner_id']}: collected raw bytes differ from native raw_bytes")
    return {key: corner[key] for key in ("corner_id", "process", "temperature_c", "status")} | {
        "runtime_s": corner.get("runtime_s"), "artifacts": artifacts}


def report_facts(path: Path, request: F.GridRequest, *, validate_waveforms: bool = True,
                 aggregate: Path | None = None) -> tuple[dict, dict[str, bytes]]:
    """What the receipt records about one returned request, and its native report."""
    returned = F.read_return(path, request, validate_waveforms=validate_waveforms)
    report, submitted = returned.report, returned.submission
    env = report["environment"]
    remote = env["remote"]
    worker = remote["worker_environment"]
    out = path.parent
    aggregate = aggregate or out.parent.parent / "campaign.json"
    states = attempts.dispositions(out, request, aggregate, submitted["job_id"])
    launch = attempts.capacity_evidence(out, request, submitted["job_id"], aggregate)
    wait = attempts.verified_wait(launch, request, submitted["job_id"])
    facts = {
        "request": path.parent.name, "netlist": request.netlist,
        "request_sha256": request.request_sha256, "submitted_request_sha256": submitted["request_sha256"],
        "netlist_sha256": submitted["netlist_sha256"], "status": report["status"],
        "job_id": remote["job_id"], "region": remote.get("region"), "instance_id": remote.get("instance_id"),
        "instance_type": remote.get("instance_type"), "ami_id": remote.get("ami_id"),
        "client_submitted_at": remote.get("client_submitted_at"), "client_launched_at": remote.get("client_launched_at"),
        "client_status_terminal_at": remote.get("client_status_terminal_at"),
        "client_klt_version": remote.get("client_klt_version"), "runner_klt_version": remote.get("runner_klt_version"),
        "engine_version": env.get("engine_version"), "models_lib_sha256": env.get("models_lib_sha256"),
        "runner_models_lib_sha256": remote["runner_models_lib_sha256"],
        "models_lib_comparison": remote["models_lib_comparison"]["status"],
        "worker_pdk_stamp": (worker.get("pdk") or {}).get("stamp_text"),
        "pdk_stamp_comparison": (worker.get("pdk_stamp_comparison") or {}).get("status"),
        "worker_cpu": worker.get("cpu_model"), "corners": [corner_facts(c) for c in report["corners"]],
        "attempts": states, "capacity_wait_s": wait,
    }
    archive = {f"{request.stem}/settled-jobs/{job}": (out / "settled-jobs" / job).read_bytes()
               for job in states if job != submitted["job_id"]}

    def archive_record(name: str, raw: bytes) -> dict:
        member = f"{request.stem}/{name}.gz"
        archive[member] = gzip.compress(raw, mtime=0)
        return {"name": member, "bytes": len(raw), "sha256": F.sha(raw)}

    facts["report"] = archive_record("report.json", returned.raw_report)
    facts["submission"] = archive_record("batch-receipt.json", returned.raw_submission)
    facts["capacity_evidence"] = archive_record("capacity.json", json.dumps(launch).encode())
    facts["prior_records"] = [archive_record(p.name, p.read_bytes())
                              for p in sorted([*out.glob("receipt.*.json"), *out.glob("report.not-pass*.json")])]
    return facts, archive


def qualify(rows: list, comparison: list, facts: list, declared: dict) -> list[str]:
    """Problems that keep a returned campaign from being a qualified generation."""
    problems = []
    expected_units = {(stem, c, t) for stem, job in declared.items() for c, t in job[3]}
    seen_units = [(f["request"], c["process"], c["temperature_c"]) for f in facts for c in f["corners"]]
    if set(seen_units) != expected_units or len(seen_units) != len(expected_units):
        problems.append("returned units differ from the declared grid")
    expected = F.expected_cases(declared.values())
    seen = {F.case_key(r, r["variant_id"]) for r in rows}
    if len(rows) != VARIANT_ROWS or len(seen) != VARIANT_ROWS:
        problems.append(f"{len(rows)} variant rows, {len(seen)} distinct")
    elif seen != expected:
        problems.append("variant row keys differ from the declared grid")
    if (len(comparison) != PHASE2_ROWS or {F.case_key(r, r["variant_id"]) for r in comparison}
            != {k for k in expected if k[0] == "baseline"}):
        problems.append(f"{len(comparison)} Phase 2 comparison rows")
    for field in ("pdk_open_pdks_commit", "ngspice_version", "repo_git_sha"):
        if len({r[field] for r in rows + comparison}) != 1:
            problems.append(f"mixed {field}")
    if not rows or rows[0]["pdk_open_pdks_commit"] != RV.PDK_OPEN_PDKS_COMMIT:
        problems.append("generation is not at the forward pin")
    measured = {(m.group(1), m.group(2)): m.group(3) for r in rows for m in [NOTE_SHA.search(r["notes"])] if m}
    for f in facts:
        bad = (f["status"] != "pass" or f["pdk_stamp_comparison"] != "match"
               or f["worker_pdk_stamp"] != f"open_pdks {RV.PDK_OPEN_PDKS_COMMIT}"
               or f["client_klt_version"] != F.CLIENT or f["runner_klt_version"] != F.CLIENT
               or f["engine_version"] != F.ENGINE or f["models_lib_sha256"] != F.MODELS_LIB_SHA256
               or f.get("runner_models_lib_sha256") != F.MODELS_LIB_SHA256 or f.get("models_lib_comparison") != "match"
               or any(c["status"] != "pass" for c in f["corners"])
               or any(measured.get((f["netlist"], c["corner_id"])) != c["artifacts"]["waveform"]["sha256"]
                      for c in f["corners"]))
        if bad:
            problems.append(f"unqualified report {f['request']} ({f['job_id']})")
    job_ids = [job for f in facts for job in f["attempts"]]
    if len(set(job_ids)) != len(job_ids) or len({f["job_id"] for f in facts}) != len(facts):
        problems.append("a job id serves two requests")
    return problems


def write_csv(path: Path, fields, rows: list) -> None:
    with open(path, "x", newline="") as fh:
        writer = csv.DictWriter(fh, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def time_bound(facts: list, field: str, bound):
    """An attached job may lack a client timestamp. The campaign bound is then unknown."""
    times = [f[field] for f in facts]
    if None in times:
        return None
    return bound(times, key=lambda t: datetime.datetime.fromisoformat(t.replace("Z", "+00:00")))


def write_receipt(out: Path, run_id: str, rows: list, facts: list) -> dict:
    corners = [c for f in facts for c in f["corners"]]
    wait, = {f["capacity_wait_s"] for f in facts}
    receipt = {
        "run_id": run_id, "backend": "batch", "generated_utc": datetime.datetime.now(
            datetime.timezone.utc).isoformat(timespec="seconds"),
        "repo_git_sha": RV.repo_git_sha(G.REPO), "pdk_open_pdks_commit": RV.PDK_OPEN_PDKS_COMMIT,
        "client_klt_version": F.CLIENT, "capacity_wait_s": wait, "grid_archive_sha256": F.GRID_SHA256,
        "harness_sha256": W.harness_hashes(),
        "runner_klt_versions": sorted({f["runner_klt_version"] for f in facts}),
        "ngspice_versions": sorted({r["ngspice_version"] for r in rows}),
        "worker_pdk_stamps": sorted({f["worker_pdk_stamp"] for f in facts}),
        "instance_types": sorted({f["instance_type"] for f in facts if f["instance_type"]}),
        "amis": sorted({f["ami_id"] for f in facts if f["ami_id"]}),
        "requests": len(facts), "corners": len(corners), "units_by_age": {
            age: sum(1 for f in facts for c in f["corners"] if f"_{age}_" in f["request"])
            for age in ("fresh", "refresh_bound")},
        "submitted_first": time_bound(facts, "client_submitted_at", min),
        "terminal_last": time_bound(facts, "client_status_terminal_at", max),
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
    ap.add_argument("--batch-set-report", type=Path, help="earlier batch-set aggregate (default: sibling campaign.json)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2, help="reducer processes (the host is shared)")
    a = ap.parse_args(argv)
    if a.jobs < 1:
        ap.error("--jobs must be positive")
    try:
        return record(a)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, tarfile.TarError) as exc:
        print(f"campaign refused: {exc}", file=sys.stderr)
        return 1


def record(a) -> int:
    if a.out.exists():
        raise FileExistsError(f"{a.out} already exists")
    declared = jobs_by_request()
    # Keep the return, attempt history and both reductions at one snapshot.
    with ExitStack() as locks:
        for stem in sorted(declared):
            locks.enter_context(attempts.request_lock(a.reports / stem, shared=True))
        return record_locked(a, declared)


def record_locked(a, declared: dict) -> int:
    requests = F.grid_requests()
    chunks = [[] for _ in range(min(a.jobs, len(declared)))]
    facts, archive = [], {}
    for i, (stem, job) in enumerate(sorted(declared.items())):
        path = report_path(a.reports, stem)
        # The reducer below checks waveform contents using the same measurement
        # path as resume. Only parse the full waveform once here.
        f, members = report_facts(path, requests[stem], validate_waveforms=False, aggregate=a.batch_set_report)
        facts.append(f)
        archive.update(members)
        chunks[i % len(chunks)].append((path, job))
    rows, comparison = [], []
    with cf.ProcessPoolExecutor(max_workers=len(chunks)) as ex:
        for part, comp in ex.map(reduce_chunk, [([p for p, _ in items], [j for _, j in items], a.run_id)
                                                for items in chunks]):
            rows += part
            comparison += comp
    key = lambda r: (r["variant_id"], r["corner"], r["temp_c"], r["age_label"], r["sel_row"], r["pattern_rows3210"])
    rows.sort(key=key)
    comparison.sort(key=key)
    problems = qualify(rows, comparison, facts, declared)
    if problems:
        print("campaign refused:\n  " + "\n  ".join(problems[:40]), file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.parent, prefix=f".{a.out.name}-") as tmp:
        staged = Path(tmp)
        write_csv(staged / "variant-rows.csv", RV.FIELDS, rows)
        write_csv(staged / "phase2-rows.csv", G.R.FIELDS, comparison)
        with tarfile.open(staged / ARCHIVE, "w", format=tarfile.PAX_FORMAT) as tar:
            for name, zipped in archive.items():
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(zipped), 0
                tar.addfile(info, io.BytesIO(zipped))
        receipt = write_receipt(staged, a.run_id, rows, facts)
        staged.rename(a.out)
    print(f"{len(facts)} reports, {receipt['corners']} corners, {len(rows)} variant rows, "
          f"{len(comparison)} comparison rows, {receipt['waveform_bytes'] / 1e9:.2f} GB of waveform JSON")
    return 0


if __name__ == "__main__":
    sys.exit(main())
