#!/usr/bin/env python3
"""Submit the cold-corner fleet campaign one request at a time, resumably.

Usage (from the repository root, on a host with the `batch-runner-submit`
profile and `PDK_ROOT` exported, after the three worker probes and one
four-unit request have been verified against the local preflight):
    python3 -I sim/loaded-column/cold-corner/submit_fleet_campaign.py \\
        --work .loom-local/g2b-fleet --workers 4 --cutoff 2026-12-26T00:30:00Z

`<work>/grid` holds the unpacked `klt/grid.tar.gz` and `<work>/results`
receives one directory per request, named after the request stem, with its
native report in `report.json` and its per-corner artifacts in place, which is
the layout `record_fleet_campaign.py --reports <work>/results` reduces.

Each request is one batch job submitted with `--wait-for-capacity 600`. A
request whose `report.json` has status `pass` is never submitted again, so the
command can be re-run as often as a session allows. A submit that ends without
a passing report has every job id it mentions cancelled before the request is
offered again: terminating the client does not cancel the job, and a job left
queued keeps a fleet admission hold. A report that is not `pass` is kept as
`report.not-pass<N>.json` beside the directory for inspection.

Exit 0 when every request has returned, 1 otherwise. `events.jsonl` in `<work>`
records one line per start, return, cancel and failure.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_variant_requests as Q  # noqa: E402
import verify_worker_probes as W  # noqa: E402

ROOT = HERE.parents[2]
CLIENT = ["uvx", "--from", f"klayout-tools=={W.CLIENT}", "klt"]
JOB_ID = re.compile(r"klt-sim-[0-9a-f]{12}")
LOCK = threading.Lock()


def request_stems() -> list[str]:
    """Every grid request, oldest-age and largest first: the heaviest transport is tested first."""
    out = []
    for vid, age, sel, points in Q.jobs():
        c, t = points[0]
        out.append((f"request_{vid}_{age}_sel{sel}_{c}_{t}", len(points), age))
    return [s for s, _, _ in sorted(out, key=lambda s: (s[2] != "refresh_bound", -s[1], s[0]))]


def report_status(path: Path):
    if not path.is_file() or path.stat().st_size == 0:
        return None
    try:
        return json.loads(path.read_bytes()).get("status")
    except (OSError, ValueError) as e:  # noqa: BLE001
        return f"unreadable: {e}"


class Campaign:
    def __init__(self, work: Path, klt: list[str], log=print):
        self.grid, self.results, self.klt, self.log = work / "grid", work / "results", klt, log

    def submit(self, stem: str) -> str:
        """`done`, `retry` or `failed` for one attempt on one request."""
        out = self.results / stem
        out.mkdir(parents=True, exist_ok=True)
        report = out / "report.json"
        if report_status(report) == "pass":
            return "done"
        n = 1 + sum(1 for p in out.glob("submit*.stderr.log"))
        err, stdout = out / f"submit{n}.stderr.log", out / f"submit{n}.stdout.json"
        cmd = [*self.klt, "sim", str(self.grid / f"{stem}.json"), "--backend", "batch", "--wait-for-capacity", "600",
               "-o", str(out), "--report-out", str(report), "--format", "json"]
        with open(err, "w") as fe, open(stdout, "w") as fo:
            try:
                rc = subprocess.run(cmd, cwd=ROOT, stderr=fe, stdout=fo, timeout=3000).returncode
            except subprocess.TimeoutExpired:
                rc = "timeout"
        status = report_status(report)
        jobs = sorted(set(JOB_ID.findall(err.read_text())))
        if status == "pass":
            self.log(json.dumps({"event": "returned", "request": stem, "jobs": jobs, "rc": rc}))
            return "done"
        for job in jobs:
            cancel = subprocess.run([*self.klt, "sim", "--cancel", job], cwd=ROOT, capture_output=True, text=True,
                                    timeout=300)
            (out / f"submit{n}.cancel-{job}.log").write_text(cancel.stdout + cancel.stderr)
            self.log(json.dumps({"event": "cancel", "request": stem, "job": job, "rc": cancel.returncode}))
        text = err.read_text() + stdout.read_text()
        codes = sorted(set(re.findall(r'"code":\s*"([a-z_]+)"', text)))
        self.log(json.dumps({"event": "failed", "request": stem, "jobs": jobs, "rc": rc, "codes": codes,
                             "status": status}))
        if status is None:
            return "retry"
        if str(status).startswith("unreadable"):
            return "failed"
        os.replace(report, out / f"report.not-pass{n}.json")
        return "retry"


def run(campaign: Campaign, stems: list[str], workers: int, cutoff: float, max_attempts: int) -> list[str]:
    """Submit `stems` with `workers` attempts in flight until all return or `cutoff` passes."""
    pending, open_ = {s: 0 for s in stems}, set(stems)
    campaign.results.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        while pending and time.time() <= cutoff:
            batch = [s for s in stems if s in pending][: workers * 2]
            while batch and time.time() <= cutoff:
                take, batch = batch[:workers], batch[workers:]
                futures = [ex.submit(campaign.submit, s) for s in take]
                for stem, future in zip(take, futures):
                    pending[stem] += 1
                    result = future.result()
                    if result == "done":
                        open_.discard(stem)
                    if result in ("done", "failed") or pending[stem] >= max_attempts:
                        del pending[stem]
    return sorted(open_)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True, help="directory holding grid/ and receiving results/")
    ap.add_argument("--workers", type=int, default=4, help="requests in flight at once")
    ap.add_argument("--cutoff", required=True, help="UTC ISO time after which no attempt is started")
    ap.add_argument("--max-attempts", type=int, default=8, help="attempts per request per invocation")
    ap.add_argument("--klt", nargs="+", default=CLIENT, help="the pinned klt client command (argparse: prepend --)")
    a = ap.parse_args(argv)
    if not a.work.is_dir():
        ap.error(f"{a.work} does not exist; create it and unpack klt/grid.tar.gz into {a.work / 'grid'}")
    events = a.work / "events.jsonl"

    def log(line: str) -> None:
        with LOCK, events.open("a") as fh:
            stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            fh.write(json.dumps({**json.loads(line), "t": stamp}) + "\n")

    stems = request_stems()
    missing = [s for s in stems if not (a.work / "grid" / f"{s}.json").is_file()]
    if missing:
        print(f"grid incomplete: no request for {missing[:3]}", file=sys.stderr)
        return 1
    cutoff = dt.datetime.fromisoformat(a.cutoff.replace("Z", "+00:00")).timestamp()
    left = run(Campaign(a.work, a.klt, log), stems, a.workers, cutoff, a.max_attempts)
    done = sum(1 for s in stems if report_status(a.work / "results" / s / "report.json") == "pass")
    print(f"{done} of {len(stems)} requests returned" + (f"; {len(left)} still open: {left[:5]}" if left else ""))
    return 0 if done == len(stems) else 1


if __name__ == "__main__":
    sys.exit(main())
