"""Request-owned fleet jobs and their dispositions, shared by resume and publication."""
from __future__ import annotations

import fcntl
import json
import os
import re
from contextlib import ExitStack, contextmanager
from pathlib import Path

import fleet_reports as F

ATTEMPT_LOG = re.compile(r"submit(\d+)\.(?:stderr\.log|stdout\.json|store)")
UPLOADING = re.compile(r"klt: batch job (klt-sim-[0-9a-f]{12}) submitting to s3://<bucket>/(.+)/\1")
OWNED = re.compile(r"klt(?: sim)?: batch job (klt-sim-[0-9a-f]{12}) (?:launched;|state=)")
TERMINAL = {"done", "failed", "timeout", "cancelled"}
ACTIVE = {"pending", "running", "interrupted"}
SETTLED = TERMINAL | {"never-uploaded"}


@contextmanager
def request_lock(out: Path, *, shared: bool = False):
    # A native batch-set return may be a read-only directory with no lock
    # file. Writers lock the directory as well as the original submit.lock
    # (which can still be held by an older submit client).
    path = out / "submit.lock"
    mode = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
    with ExitStack() as held:
        fds = []
        directory_only = shared and not path.exists()
        if directory_only or not shared:
            fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
            held.callback(os.close, fd)
            fcntl.flock(fd, mode)
            fds.append(fd)
        if not directory_only:
            handle = held.enter_context(path.open("rb" if shared else "a"))
            fcntl.flock(handle, mode)
            fds.append(handle.fileno())
        yield tuple(fds)


def aggregate_jobs(aggregate: Path, stem: str) -> set[str]:
    """Every job the batch-set aggregate report records for this request, across its retries."""
    if not aggregate.exists():
        return set()
    try:
        entries = json.loads(aggregate.read_bytes())["requests"]
        found = set()
        for entry in entries:
            if Path(entry["request"]).name == stem + ".json":
                found.update(entry["job_ids"])
                found.update(shard["job_id"] for shard in entry.get("shards") or ())
        return found
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"{stem}: unreadable batch-set history in {aggregate}") from exc


def submitted_jobs(out: Path, request: F.GridRequest, aggregate: Path,
                   legacy_store: tuple[str, str] | None = None, *, remember: bool = False):
    """Map prior job IDs to the store stamp and prefix recorded before upload, if known.

    Return the job map and the admitted job, if a matching receipt exists.
    The driver persists the inventory before contacting the fleet.
    """
    admitted = admitted_job(out, request)
    ledger = out / "owned-jobs.json"
    kept = json.loads(ledger.read_bytes()) if ledger.is_file() else {"jobs": [], "batch_set": []}
    identity = {"request_sha256": request.canonical_sha256, "netlist_sha256": request.netlist_sha256}
    bound = all(kept.get(key) == value for key, value in identity.items())
    if not bound and any(key in kept for key in identity):
        raise ValueError(f"{out.name}: ownership ledger identifies different inputs")
    aggregate_ids = aggregate_jobs(aggregate, out.name)
    history = set(kept["batch_set"]) | aggregate_ids
    jobs = logged_jobs(out, legacy_store)
    named, retried = manifest_jobs(out)
    missing_history = (retried | set(kept.get("awaiting_batch_set", []))) - history
    jobs.update(dict.fromkeys(named))
    if admitted:
        jobs[admitted] = None
    for path in out.glob("receipt.*.json"):
        job = request.submitted_job(json.loads(path.read_bytes()))
        if path.name != f"receipt.{job}.json":
            raise ValueError(f"{out.name}: saved receipt name differs from its job")
        jobs[job] = None
    for job in aggregate_ids:
        jobs.setdefault(job, None)
    # Older ledgers imported a bare job ID from any receipt in this directory.
    # Upgrade only IDs corroborated by an ownership source for these inputs.
    saved = set(kept["jobs"]) | set(kept["batch_set"])
    unverified = saved - jobs.keys()
    if unverified and not bound:
        raise ValueError(f"{out.name}: legacy ledger lacks ownership evidence for {sorted(unverified)}")
    for job in saved:
        jobs.setdefault(job, None)
    if any(not isinstance(job, str) or not F.JOB_ID.fullmatch(job) for job in jobs):
        raise ValueError(f"invalid prior fleet job ID for {out.name}")
    if remember and jobs:
        staged = out / "owned-jobs.json.tmp"
        inventory = {**identity, "jobs": sorted(jobs), "batch_set": sorted(history),
                     "awaiting_batch_set": sorted(missing_history)}
        staged.write_text(json.dumps(inventory) + "\n")
        staged.replace(ledger)
    if missing_history:
        raise ValueError(f"{out.name}: batch-set retried this request and the manifest no longer lists the earlier "
                         "jobs; pass its aggregate report with --batch-set-report")
    markers = {p.name for p in (out / "settled-jobs").glob("*")}
    if extra := markers - jobs.keys():
        raise ValueError(f"{out.name}: settlement without job ownership: {sorted(extra)}")
    for path in out.glob("report.not-pass*.json"):
        verify_prior_record(request, path.name, json.loads(path.read_bytes()), jobs)
    return jobs, admitted


def logged_jobs(out: Path, legacy_store: tuple[str, str] | None) -> dict:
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
                store = (stamp, prefix) if stamp else None
                if not route.exists() and legacy_store and legacy_store[1] == prefix:
                    store = legacy_store
                jobs.setdefault(job, store)
            elif owned := OWNED.match(line):
                jobs[owned[1]] = None

    return jobs


def manifest_jobs(out: Path) -> tuple[set[str], set[str]]:
    manifest = out.parent / "set-manifest.json"
    if not manifest.is_file():
        return set(), set()
    native = json.loads(manifest.read_bytes())
    if not isinstance(native, dict) or native.get("schema_version") != 1:
        raise ValueError("unrecognized batch-set manifest schema")
    jobs = set()
    retried = set()
    for entry in native["requests"]:
        request_name = Path(entry["request"]).name
        directory = Path(entry["dir"]).name
        if request_name != out.name + ".json" and directory != out.name:
            continue
        if request_name != out.name + ".json" or not isinstance(entry["job_ids"], list):
            raise ValueError(f"invalid batch-set manifest entry for {out.name}")
        named = set(entry["job_ids"])
        if entry.get("job_id") is not None:
            named.add(entry["job_id"])
        jobs.update(named)
        # klt's final update keeps only the reported job. Earlier retries
        # live in the aggregate, or its persisted batch_set history.
        if entry.get("status") not in ("pending", "running") and entry.get("attempts", 0) > 1:
            retried.update(named)
    return jobs, retried


def admitted_job(out: Path, request: F.GridRequest) -> str | None:
    """The job whose native submit receipt matches this request's exact inputs."""
    path = out / "batch-receipt.json"
    if not path.exists():
        return None
    return request.submitted_job(json.loads(path.read_bytes()))


def disposition(out: Path, job: str, returned: str | None) -> str | None:
    marker = out / "settled-jobs" / job
    state = marker.read_text().strip() if marker.is_file() else None
    if job == returned:
        if state is not None and state != "done":
            raise ValueError(f"{job}: returned report conflicts with recorded disposition {state!r}")
        return "returned"
    return state if state in SETTLED else None


def dispositions(out: Path, request: F.GridRequest, aggregate: Path, returned: str) -> dict[str, str]:
    """Account for every known job without making fleet calls or modifying the ledger."""
    jobs, admitted = submitted_jobs(out, request, aggregate)
    if admitted != returned:
        raise ValueError(f"{request.stem}: returned job differs from the submission receipt")
    states = {}
    for job in sorted(jobs):
        state = disposition(out, job, returned)
        if state is None:
            raise ValueError(f"{request.stem}: unresolved fleet job {job}")
        states[job] = state
    return states


def verify_prior_record(request: F.GridRequest, name: str, record: dict, jobs: dict) -> None:
    """Relate retained native records to jobs whose ownership was independently established."""
    if not isinstance(record, dict):
        raise ValueError(f"{request.stem}: invalid prior record {name}")
    if name.startswith("receipt."):
        job = request.submitted_job(record)
        if name != f"receipt.{job}.json":
            raise ValueError(f"{request.stem}: saved receipt name differs from its job")
    elif re.fullmatch(r"report\.not-pass[0-9]+\.json", name):
        # A pre-upload failure may have no remote ID at all.
        remote = (record.get("environment") or {}).get("remote") or {}
        job = remote.get("job_id")
    else:
        raise ValueError(f"{request.stem}: unexpected prior record {name}")
    if job is not None and job not in jobs:
        raise ValueError(f"{request.stem}: prior record {name} names unaccounted job {job}")
