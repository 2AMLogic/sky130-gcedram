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
CAPACITY_WAIT_S = 600
SET_CAPTURE = "batch-set-submission.json"
SUBMIT_HEADER = "campaign submission: "
# The pinned transport prefixes errors with the operation it ran. Only
# match the prefix, since stderr appended by the transport is arbitrary.
INPUT_COPY_ERROR = re.compile(
    r"^batch backend failed: aws s3 cp \([1-9]\d* input\(s\)\) "
    r"(?:failed \(exit -?\d+\):|timed out after \d+(?:\.\d+)?s$|could not be spawned:)"
)


def settings(request: F.GridRequest, wait: int) -> dict:
    return {"request_sha256": request.request_sha256, "netlist_sha256": request.netlist_sha256,
            "capacity_wait_s": wait}


@contextmanager
def directory_lock(path: Path, mode: int):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, mode | fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def request_lock(out: Path, *, shared: bool = False):
    # A native batch-set return may be a read-only directory with no lock
    # file. Writers lock the directory as well as the original submit.lock
    # (which can still be held by an older submit client).
    path = out / "submit.lock"
    mode = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
    with ExitStack() as held:
        fds = [held.enter_context(directory_lock(out.parent, fcntl.LOCK_SH))]
        directory_only = shared and not path.exists()
        if directory_only or not shared:
            fds.append(held.enter_context(directory_lock(out, mode)))
        if not directory_only:
            handle = held.enter_context(path.open("rb" if shared else "a"))
            fcntl.flock(handle, mode)
            fds.append(handle.fileno())
        yield tuple(fds)


def invoked_from(work: Path, paths: list[tuple[str | None, Path]]) -> bool:
    """Whether one invocation directory maps every native path to its local file.

    klt 0.10.0 records batch-set paths as they were typed. The candidates are
    the work directory, its ancestors, and its grid and results directories.
    """
    return any(all(native is None or (base / native).resolve() == local for native, local in paths)
               for base in (work, *work.parents, work / "grid", work / "results"))


def batch_set_entry(path: Path, out: Path, *, manifest: bool) -> dict | None:
    """Locate one native member by its full input and output paths."""
    if not path.exists():
        return None
    raw = path.read_bytes()
    # Shell redirection creates the aggregate before klt starts. A killed
    # client can leave it empty even after publishing individual returns.
    if not manifest and not raw.strip():
        return None
    work = out.parent.parent.resolve()
    expected = (work / "grid" / (out.name + ".json")).resolve()
    directory = out.resolve()
    report = directory / "report.json"
    try:
        native = json.loads(raw)
        if native["schema_version"] != 1 or not isinstance(native["requests"], list):
            raise ValueError("unrecognized batch-set schema")
        member = None
        for entry in native["requests"]:
            source = Path(entry["request"])
            member_dir = Path(entry["dir"]) if manifest or "dir" in entry else None
            output = entry.get("report") or entry.get("expected_report")
            if (source.name != expected.name and (member_dir is None or member_dir.name != out.name)
                    and (not output or Path(output).parent.name != out.name)):
                continue
            if member is not None or not invoked_from(
                    work, [(source, expected), (member_dir, directory), (output, report)]):
                raise ValueError("conflicting request or output path")
            ids = entry["job_ids"]
            if not isinstance(ids, list) or (entry.get("job_id") is not None and entry["job_id"] not in ids):
                raise ValueError("inconsistent job IDs")
            if entry["status"] == "pass" and (len(ids) != 1 or (not manifest and not entry.get("report"))):
                raise ValueError("passing member lacks a single reported job")
            member = entry
        return member
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"{out.name}: invalid batch-set history in {path}: {exc}") from exc


def read_set_capture(out: Path, request: F.GridRequest) -> dict | None:
    path = out / SET_CAPTURE
    if not path.exists():
        return None
    record = json.loads(path.read_bytes())
    source = Path(record["request"])
    if (Path(record["dir"]) != out.resolve() or source.parent.parent != out.parent.resolve()
            or not re.fullmatch(r"grid-[0-9a-f]{32}", source.parent.name)
            or source.resolve() != (out.parent.parent / "grid" / (request.stem + ".json")).resolve()
            or record["settings"] != settings(request, record["settings"]["capacity_wait_s"])):
        raise ValueError(f"{out.name}: batch-set capture belongs to another request or output directory")
    return record


def capacity_evidence(out: Path, request: F.GridRequest, job: str, aggregate: Path) -> dict:
    """Recover settings only from the submission that named this job."""
    capture = read_set_capture(out, request)
    if capture:
        manifest = batch_set_entry(out.parent / "set-manifest.json", out, manifest=True)
        member = manifest or batch_set_entry(aggregate, out, manifest=False)
        if member and member["request"] == capture["request"] and job in member["job_ids"]:
            return {"invocation": capture, "member": member}
    for log in out.glob("submit*.stderr.log"):
        with log.open() as lines:
            first = lines.readline()
            if not first.startswith(SUBMIT_HEADER):
                continue
            for line in lines:
                upload = UPLOADING.fullmatch(line.rstrip())
                if upload and upload[1] == job:
                    return {"settings": json.loads(first[len(SUBMIT_HEADER):]), "upload": upload[0]}
    raise ValueError(f"{request.stem}: missing submission-time capacity wait evidence for {job}")


def verified_wait(evidence: dict, request: F.GridRequest, job: str) -> int:
    if "invocation" in evidence:
        capture, member = evidence["invocation"], evidence["member"]
        source = Path(capture["request"])
        recorded = capture["settings"]
        matched = (isinstance(member["job_ids"], list) and job in member["job_ids"] and member["request"] == capture["request"]
                   and source.name == request.stem + ".json" and re.fullmatch(r"grid-[0-9a-f]{32}", source.parent.name)
                   and Path(capture["dir"]) == source.parent.parent / request.stem
                   and member.get("dir", capture["dir"]) == capture["dir"])
    else:
        recorded = evidence["settings"]
        upload = UPLOADING.fullmatch(evidence["upload"])
        matched = upload and upload[1] == job
    if recorded != settings(request, CAPACITY_WAIT_S):
        raise ValueError(f"{request.stem}: wrong inputs or capacity wait in submission settings")
    if not matched:
        raise ValueError(f"{request.stem}: capacity wait evidence belongs to another job")
    return recorded["capacity_wait_s"]


def stopped_before_publication(entry: dict) -> bool:
    """Only the last error is available. klt uploads inputs before job.json."""
    error = entry["error"]
    if not isinstance(error, dict):
        raise ValueError("invalid batch-set member error")
    if error.get("code") == "outdir_locked":
        return True
    return error.get("code") is None and INPUT_COPY_ERROR.match(error.get("message", "")) is not None


def batch_set_jobs(out: Path, request: F.GridRequest, aggregate: Path, kept: dict,
                   receipts: set[str]) -> tuple[set[str], int]:
    """Reconcile the manifest, aggregate and previously verified history for one member."""
    manifest = batch_set_entry(out.parent / "set-manifest.json", out, manifest=True)
    entry = batch_set_entry(aggregate, out, manifest=False)
    capture = read_set_capture(out, request)
    if capture:
        if not (manifest or entry):
            raise ValueError(f"{out.name}: missing native records for the captured batch-set submission")
        if any(member["request"] != capture["request"] for member in (manifest, entry) if member):
            raise ValueError(f"{out.name}: batch-set member conflicts with the captured submission")
    if manifest or entry:
        # klt 0.10.0 records paths, not input digests, in both set files.
        request.read_inputs(out.parent.parent / "grid")

    # The older ledger saved unchecked aggregate IDs. Only its outstanding
    # manifest anchors can be used to recover a missing retry history.
    history = set(kept.get("awaiting_batch_set", []))
    required = 2 if history else 0
    if "batch_set_attempts" in kept:
        history = set(kept["batch_set"])
        required = kept["batch_set_attempts"]
    # Only the final attempt's error is kept. klt retries capacity refusals
    # alone, and those follow a named upload.
    failed = bool(entry) and entry["status"] == "error" and not entry.get("report")
    shards = {shard["job_id"] for shard in (entry or {}).get("shards") or ()}
    if manifest:
        named = set(manifest["job_ids"])
        count = manifest["attempts"]
        if type(count) is not int or count < 0:
            raise ValueError(f"{out.name}: invalid batch-set attempt count")
        if manifest["status"] == "pass" and not named <= receipts:
            raise ValueError(f"{out.name}: batch-set return has no matching submission receipt")
        # A legacy retry can be joined by a prior random job ID present
        # in both native records. Relative paths and counts alone cannot.
        same_run = capture is not None or bool(shards & named)
        unpublished = failed and same_run and stopped_before_publication(entry)
        # On a successful retry klt replaces the manifest IDs with just
        # the reported job. The earlier IDs survive in aggregate shards.
        # Every attempt needs a named job, unless the final one is known
        # to have stopped before upload.
        if unpublished and required == count > 0:
            required -= 1
        required = max(required, count - unpublished)
        history.update(named)
    if not entry:
        return history, required

    reported = set(entry["job_ids"])
    ids = reported | shards
    if manifest:
        # A pre-launch error has no report. Its submitted jobs are
        # recorded in the manifest and the aggregate's shards instead.
        expected = reported if entry.get("report") else ids
        if (entry["request"] != manifest["request"] or entry["index"] != manifest["index"]
                or entry["status"] != manifest["status"]
                or named != expected or len(ids) > max(count, len(named))):
            raise ValueError(f"{out.name}: batch-set aggregate conflicts with the manifest")
    elif required and not history and ids and not capture:
        raise ValueError(f"{out.name}: no manifest or saved job identifies the unnamed batch-set attempt")
    elif ids - receipts - history and len(ids) > required:
        raise ValueError(f"{out.name}: batch-set aggregate has no matching manifest or saved retry count")
    elif failed:
        required = max(required, len(ids) + 1)
    if not history <= ids or (entry.get("report") and not reported <= receipts):
        raise ValueError(f"{out.name}: batch-set aggregate conflicts with local job history")
    return ids, required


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
    if not bound and (any(key in kept for key in identity) or "batch_set_attempts" in kept):
        raise ValueError(f"{out.name}: ownership ledger identifies different inputs")
    jobs = logged_jobs(out, legacy_store)
    receipts = {admitted} if admitted else set()
    for path in out.glob("receipt.*.json"):
        job = request.submitted_job(json.loads(path.read_bytes()))
        if path.name != f"receipt.{job}.json":
            raise ValueError(f"{out.name}: saved receipt name differs from its job")
        receipts.add(job)
    history, required = batch_set_jobs(out, request, aggregate, kept, receipts)
    jobs.update(dict.fromkeys(receipts))
    for job in history:
        jobs.setdefault(job, None)
    # Recheck the original ledger's bare IDs and the later digest-bound
    # ledger's aggregate IDs against independent ownership records.
    saved = set(kept["jobs"]) | set(kept["batch_set"])
    unverified = (set(kept["batch_set"]) if bound else saved) - jobs.keys()
    if unverified:
        raise ValueError(f"{out.name}: legacy ledger lacks ownership evidence for {sorted(unverified)}")
    for job in saved:
        jobs.setdefault(job, None)
    if any(not isinstance(job, str) or not F.JOB_ID.fullmatch(job) for job in jobs):
        raise ValueError(f"invalid prior fleet job ID for {out.name}")
    if remember and (jobs or required or ledger.exists()):
        staged = out / "owned-jobs.json.tmp"
        inventory = {**identity, "jobs": sorted(jobs), "batch_set": sorted(history),
                     "batch_set_attempts": required}
        staged.write_text(json.dumps(inventory) + "\n")
        staged.replace(ledger)
    if len(history) < required:
        raise ValueError(f"{out.name}: batch-set may have published earlier jobs that its records here do not name; "
                         "retain its manifest, aggregate and captured submission. An unnamed attempt needs "
                         "request-bound evidence that it stopped before publishing job.json")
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
