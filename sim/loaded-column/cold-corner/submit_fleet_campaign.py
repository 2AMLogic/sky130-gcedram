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

Each request is one batch job submitted with `--wait-for-capacity 600`.
The native submit receipt, report and artifacts together identify a returned
request. Client logs and the native batch-set manifest preserve job IDs across
restarts. Every earlier job must have returned, reached a confirmed terminal
state, or been shown never to have uploaded before another submission.

Exit 0 when every request has returned, 1 otherwise. `events.jsonl` in
`<work>` records attempts and the reason a request remains open.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import fcntl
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
import fleet_reports as F  # noqa: E402
import gen_variant_requests as Q  # noqa: E402
import verify_worker_probes as W  # noqa: E402

ROOT = HERE.parents[2]
CLIENT = ["uvx", "--from", f"klayout-tools=={W.CLIENT}", "klt"]
JOB_ID = re.compile(r"\bklt-sim-[0-9a-f]{12}\b")
ATTEMPT_LOG = re.compile(r"submit(\d+)\.(?:stderr\.log|stdout\.json|store)")
UPLOADING = re.compile(r"klt: batch job (klt-sim-[0-9a-f]{12}) submitting to s3://<bucket>/(.+)/\1")
TERMINAL = {"done", "failed", "timeout", "cancelled"}
ACTIVE = {"pending", "running", "interrupted"}
SETTLED = TERMINAL | {"never-uploaded"}
LOCK = threading.Lock()


def request_stems() -> list[str]:
    """Every grid request, oldest-age and largest first: the heaviest transport is tested first."""
    jobs = sorted(Q.jobs(), key=lambda job: (job[1] != "refresh_bound", -len(job[3]), F.request_stem(job)))
    return [F.request_stem(job) for job in jobs]


def job_store_stamp(reported_bucket: str | None = None) -> str | None:
    """Bind the store for a grid request with no batch overrides, without logging its bucket."""
    keys = ("KLT_BATCH_JOB_BUCKET", "KLT_BATCH_REGION", "KLT_BATCH_PROFILE", "KLT_BATCH_PROVISION_SCRIPT",
            "AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_S3", "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS",
            "AWS_REGION", "AWS_DEFAULT_REGION", "AWS_CONFIG_FILE")
    route = {name: os.environ.get(name) for name in keys}
    bucket = route["KLT_BATCH_JOB_BUCKET"]
    if script := route["KLT_BATCH_PROVISION_SCRIPT"]:
        script_path = Path(os.path.abspath(ROOT / Path(script).expanduser()))
        config = script_path.parent / "batch-fleet.env"
        if config.is_file():
            data = config.read_bytes()
            route["fleet_config"] = W.sha(data)
            if not bucket:
                # klt 0.10.0 takes the last literal assignment and skips interpolation.
                for line in data.decode().splitlines():
                    key, _, value = line.partition("=")
                    value = value.strip().strip('"').strip("'")
                    if key.strip() == "BATCH_JOB_BUCKET" and "$" not in value and "`" not in value:
                        bucket = value
    if not bucket or (reported_bucket is not None and reported_bucket != bucket):
        return None
    route["resolved_bucket"] = bucket
    aws_config = ROOT / Path(route["AWS_CONFIG_FILE"] or "~/.aws/config").expanduser()
    route["aws_config"] = W.sha(aws_config.read_bytes()) if aws_config.is_file() else None
    return W.sha(json.dumps(route, sort_keys=True).encode())


def submitted_jobs(out: Path, legacy_store: tuple[str, str] | None = None) -> dict[str, tuple[str, str] | None]:
    """Map prior job IDs to the store stamp and prefix recorded before upload, if known."""
    jobs = {}
    for log in sorted(out.glob("submit*.stderr.log")):
        attempt = ATTEMPT_LOG.fullmatch(log.name)
        if attempt is None:
            continue
        route = out / f"submit{attempt[1]}.store"
        stamp = route.read_text().strip() if route.is_file() else None
        for line in log.read_text().splitlines():
            if upload := UPLOADING.fullmatch(line):
                job, prefix = upload.groups()
                identity = (stamp, prefix) if stamp else None
                if not route.exists() and legacy_store and legacy_store[1] == prefix:
                    identity = legacy_store
                jobs.setdefault(job, identity)
            else:
                for job in JOB_ID.findall(line):
                    if f"{job} launched;" in line or f"{job} state=" in line:
                        jobs[job] = None
                    else:
                        jobs.setdefault(job, None)

    manifest = out.parent / "set-manifest.json"
    if manifest.is_file():
        native = json.loads(manifest.read_bytes())
        if not isinstance(native, dict) or native.get("schema_version") != 1:
            raise ValueError("unrecognized batch-set manifest schema")
        for entry in native["requests"]:
            request_name = Path(entry["request"]).name
            if request_name == out.name + ".json" or Path(entry["dir"]).name == out.name:
                if request_name != out.name + ".json" or not isinstance(entry["job_ids"], list):
                    raise ValueError(f"invalid batch-set manifest entry for {out.name}")
                jobs.update(dict.fromkeys(entry["job_ids"]))
                if entry.get("job_id") is not None:
                    jobs[entry["job_id"]] = None
    receipt_path = out / "batch-receipt.json"
    if receipt_path.exists():
        jobs[json.loads(receipt_path.read_bytes())["job_id"]] = None
    if any(not isinstance(job, str) or not JOB_ID.fullmatch(job) for job in jobs):
        raise ValueError(f"invalid prior fleet job ID for {out.name}")
    return jobs


class Campaign:
    def __init__(self, work: Path, klt: list[str], log=print, *, legacy_store: tuple[str, str] | None = None):
        work = work.resolve()
        self.grid, self.results, self.klt, self.log = work / "grid", work / "results", klt, log
        self.legacy_store = legacy_store
        self.requests = F.grid_requests()

    def submit(self, stem: str, cutoff: float = float("inf")) -> str:
        """One attempt. Hold the request lock across even an orphaned submit client."""
        out = self.results / stem
        out.mkdir(parents=True, exist_ok=True)
        try:
            with (out / "submit.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self.attempt(self.requests[stem], out, lock.fileno(), cutoff)
        except (OSError, KeyError, ValueError, TypeError, RuntimeError, subprocess.TimeoutExpired) as exc:
            self.log(json.dumps({"event": "blocked", "request": stem, "reason": str(exc)}))
            return "failed"

    def job_state(self, request_path: Path, flag: str, job: str,
                  uploading: tuple[str, str] | None = None) -> str | None:
        """Read a state, or prove a pre-upload ID absent from its original store."""
        cmd = [*self.klt, "sim", str(request_path), flag, job, "--format", "json"]
        try:
            reply = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=300)
            state = None
            if reply.returncode == 0:
                data = json.loads(reply.stdout)
                if isinstance(data, dict) and data.get("job_id") == job:
                    reported = data.get("state")
                    if isinstance(reported, str) and reported in TERMINAL | ACTIVE:
                        state = reported
            elif flag == "--job-status" and reply.returncode == 1 and uploading:
                stamp, prefix = uploading
                data = json.loads(reply.stderr)
                error = data["error"]
                location = re.fullmatch(rf"no batch job '{job}' under ([^/]+)/{re.escape(prefix)}/",
                                        error.get("message", ""))
                if (data.get("schema_version") == 1 and error.get("command") == "sim"
                        and error.get("code") == "batch_job_not_found" and location
                        and stamp == job_store_stamp(location[1])):
                    state = "never-uploaded"
            detail = {"rc": reply.returncode, "state": state}
        except (OSError, KeyError, TypeError, ValueError, AttributeError, subprocess.TimeoutExpired) as exc:
            state, detail = None, {"reason": str(exc)}
        self.log(json.dumps({"event": flag[2:], "request": request_path.stem, "job": job, **detail}))
        return state

    def reconcile(self, request: F.GridRequest, out: Path, request_path: Path, *, collect_only: bool = False) -> bool:
        """Reconcile all attempts, including logs left before this driver restarted."""
        report = out / "report.json"
        returned = None
        if report.exists():
            status = json.loads(report.read_bytes())
            if not isinstance(status, dict):
                raise ValueError(f"{report} is not a native report")
            if status.get("status") == "pass":
                returned = F.read_return(report, request).submission["job_id"]

        unresolved = []
        settled = out / "settled-jobs"
        for job, uploading in sorted(submitted_jobs(out, self.legacy_store).items()):
            marker = settled / job
            if job == returned or (marker.is_file() and marker.read_text().strip() in SETTLED):
                continue
            if collect_only:
                return False
            state = self.job_state(request_path, "--job-status", job, uploading)
            if state in ACTIVE:
                state = self.job_state(request_path, "--cancel", job)
            if state not in SETTLED:
                unresolved.append(job)
                continue
            settled.mkdir(exist_ok=True)
            marker.write_text(state + "\n")
        if unresolved:
            raise ValueError(f"unresolved fleet jobs for {request.stem}: {', '.join(unresolved)}")
        return returned is not None

    def attempt(self, request: F.GridRequest, out: Path, lock_fd: int, cutoff: float) -> str:
        # Use the checked bytes for remote lookups as well as dispatch. The
        # unpacked grid must not redirect a lookup to another fleet store.
        inputs = out / "inputs"
        inputs.mkdir(exist_ok=True)
        for name, data in request.read_inputs(self.grid).items():
            (inputs / name).write_bytes(data)
        request_path = inputs / (request.stem + ".json")
        if self.reconcile(request, out, request_path, collect_only=time.time() > cutoff):
            return "done"
        if time.time() > cutoff:
            return "failed"
        report = out / "report.json"
        # Never overwrite earlier evidence, including an interrupted client's logs.
        numbers = [int(m[1]) for p in out.iterdir() if (m := ATTEMPT_LOG.fullmatch(p.name))]
        n = max(numbers, default=0) + 1
        if report.exists():
            report.rename(out / f"report.not-pass{n - 1}.json")
        if stamp := job_store_stamp():
            (out / f"submit{n}.store").write_text(stamp + "\n")
        err, stdout = out / f"submit{n}.stderr.log", out / f"submit{n}.stdout.json"
        cmd = [*self.klt, "sim", str(request_path), "--backend", "batch",
               "--wait-for-capacity", "600", "-o", str(out), "--report-out", str(report), "--format", "json"]
        with err.open("x") as fe, stdout.open("x") as fo:
            try:
                rc = subprocess.run(cmd, cwd=ROOT, stderr=fe, stdout=fo, timeout=3000, pass_fds=(lock_fd,)).returncode
            except subprocess.TimeoutExpired:
                rc = "timeout"
        done = self.reconcile(request, out, request_path)
        stderr = err.read_text()
        event = {"event": "returned" if done else "failed", "request": request.stem,
                 "jobs": sorted(set(JOB_ID.findall(stderr))), "rc": rc}
        if not done:
            event["status"] = json.loads(report.read_bytes()).get("status") if report.is_file() else None
            event["codes"] = sorted(set(re.findall(r'"code":\s*"([a-z_]+)"', stderr + stdout.read_text())))
        self.log(json.dumps(event))
        if done:
            return "done"
        if report.exists():
            report.rename(out / f"report.not-pass{n}.json")
        return "retry"


def run(campaign: Campaign, stems: list[str], workers: int, cutoff: float, max_attempts: int) -> list[str]:
    """Submit `stems` with `workers` attempts in flight until all return or `cutoff` passes."""
    pending = list(stems)
    done = set()
    campaign.results.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for _ in range(max_attempts):
            retry = []
            # After cutoff each remaining request only checks for a qualified
            # return. This also counts completed jobs on a read-only resume.
            for stem, result in zip(pending, ex.map(lambda s: campaign.submit(s, cutoff), pending)):
                if result == "done":
                    done.add(stem)
                elif result == "retry":
                    retry.append(stem)
            if not retry or time.time() > cutoff:
                break
            pending = retry
    return sorted(set(stems) - done)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True, help="directory holding grid/ and receiving results/")
    ap.add_argument("--workers", type=int, default=4, help="requests in flight at once")
    ap.add_argument("--cutoff", required=True, help="UTC ISO time after which no attempt is started")
    ap.add_argument("--max-attempts", type=int, default=8, help="attempts per request per invocation")
    ap.add_argument("--legacy-job-store", help="original s3://bucket/prefix for pre-upload logs without a store stamp")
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
    if a.workers < 1 or a.max_attempts < 1:
        ap.error("--workers and --max-attempts must be positive")
    try:
        legacy_store = None
        if a.legacy_job_store:
            location = re.fullmatch(r"s3://([^/]+)/(.+?)/*", a.legacy_job_store)
            if location is None or not (stamp := job_store_stamp(location[1])):
                ap.error("--legacy-job-store must name the original bucket and prefix and match the configured bucket")
            legacy_store = stamp, location[2]
        campaign = Campaign(a.work, a.klt, log, legacy_store=legacy_store)
        for request in campaign.requests.values():
            request.read_inputs(campaign.grid)
    except (OSError, ValueError) as exc:
        print(f"grid refused: {exc}", file=sys.stderr)
        return 1
    cutoff = dt.datetime.fromisoformat(a.cutoff.replace("Z", "+00:00")).timestamp()
    left = run(campaign, stems, a.workers, cutoff, a.max_attempts)
    done = len(stems) - len(left)
    print(f"{done} of {len(stems)} requests returned" + (f"; {len(left)} still open: {left[:5]}" if left else ""))
    return 0 if done == len(stems) else 1


if __name__ == "__main__":
    sys.exit(main())
