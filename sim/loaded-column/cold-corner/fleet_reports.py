"""The committed G2b request identities and the native evidence for a returned job."""
from __future__ import annotations

import datetime
import hashlib
import io
import json
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import gen_variant_requests as Q
import reduce_variant_results as D
import reduce_column_results as RC
import run_variants as RV
from _evidence_common import ngspice_version_problems

GRID = Path(__file__).resolve().parent / "klt/grid.tar.gz"
GRID_SHA256 = "98284c0aed38785131ce6f4c43b231b6cc08061d7cad51fa38f63b16c0474d5d"
CLIENT = "0.10.0"
ENGINE = "47"
MODELS_LIB_SHA256 = "48de7c677e2c6e7d09b2559279de9f818be71010a4aa933d728eb4db3b133c84"
JOB_ID = re.compile(r"\bklt-sim-[0-9a-f]{12}\b")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def request_stem(job) -> str:
    vid, age, sel, points = job
    c, t = points[0]
    return f"request_{vid}_{age}_sel{sel}_{c}_{t}"


def expected_cases(jobs) -> set[tuple]:
    """Physical row keys in the same representation as the evidence CSVs."""
    return {(vid, c, str(t), age, str(sel), f"{p:04b}") for vid, age, sel, points in jobs
            for c, t in points for p in Q.G.PATTERNS}


def case_key(row: dict, variant: str) -> tuple:
    return (variant, row["corner"], str(row["temp_c"]), row["age_label"], str(row["sel_row"]), row["pattern_rows3210"])


@dataclass(frozen=True)
class GridRequest:
    stem: str
    netlist: str
    variant: str
    age: str
    selected_row: int
    points: tuple
    request_sha256: str
    netlist_sha256: str
    # klt 0.10.0 hashes canonical JSON in its per-job batch-receipt.json.
    # The committed requests have no submission-only batch options.
    canonical_sha256: str

    def read_inputs(self, grid: Path) -> dict[str, bytes]:
        files = {}
        for name, digest in ((self.stem + ".json", self.request_sha256), (self.netlist, self.netlist_sha256)):
            data = (grid / name).read_bytes()
            if sha(data) != digest:
                raise ValueError(f"{name} differs from the committed grid archive")
            files[name] = data
        return files

    def submitted_job(self, submitted: dict) -> str:
        """Only a receipt for these exact inputs establishes ownership of its job."""
        if not isinstance(submitted, dict):
            raise ValueError(f"{self.stem}: invalid native submission receipt")
        job = submitted.get("job_id")
        if (not isinstance(job, str) or not JOB_ID.fullmatch(job)
                or submitted.get("request_sha256") != self.canonical_sha256
                or submitted.get("netlist_sha256") != self.netlist_sha256):
            raise ValueError(f"{self.stem}: native submission receipt has a conflicting job or input digest")
        return job

    def verify_return(self, report: dict, submitted: dict) -> None:
        env = report["environment"]
        if self.submitted_job(submitted) != env["remote"]["job_id"]:
            raise ValueError(f"{self.stem}: job or inputs differ from the native submission receipt")
        points = [(c["process"], c["temperature_c"]) for c in report["corners"]]
        deck = report["netlist"]
        deck_path = deck["path"]
        if deck_path is None:
            valid_path = deck.get("scope") == "external"
        else:
            valid_path = Path(deck_path).name == self.netlist
        if (not valid_path or env["netlist_sha256"] != self.netlist_sha256
                or env["remote"].get("netlist_closure_verified_by") != "worker"
                or env["remote"].get("runner_netlist_closure") != [{"sha256": self.netlist_sha256}]
                or sorted(points) != sorted(self.points) or report["corner_count"] != len(points)):
            raise ValueError(f"{self.stem}: reported deck or corner units differ from the committed request")


def grid_requests() -> dict[str, GridRequest]:
    """Read the pinned archive once, in member order (decks are shared across requests)."""
    data = GRID.read_bytes()
    if sha(data) != GRID_SHA256:
        raise ValueError("campaign grid archive differs from its registered hash")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        files = {Path(m.name).name: archive.extractfile(m).read() for m in archive if m.isfile()}
    requests = {}
    for job in Q.jobs():
        stem = request_stem(job)
        variant, age, selected_row, points = job
        raw = files[stem + ".json"]
        request = json.loads(raw)
        name = request["netlist"]
        # Each committed grid request uses the same single {case} measurement.
        # The client expands it in load_request() before writing the submit receipt.
        template, = request["measurements"]
        cases = request["options"].pop("measurement_cases")
        request["measurements"] = [{k: v.replace("{case}", case) for k, v in template.items()} | {"case": case}
                                   for case in cases]
        canonical = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        requests[stem] = GridRequest(stem, name, variant, age, selected_row, tuple(points),
                                     sha(raw), sha(files[name]), sha(canonical))
    return requests


def verify_worker(report: dict, job_id: str) -> tuple[dict, dict]:
    """Qualify the worker for both live probes and archived campaign reports."""
    env = report["environment"]
    remote = env["remote"]
    worker = remote["worker_environment"]
    prov = RC.gate(report)
    checks = {
        "job": bool(job_id and job_id != "unknown" and prov["job_id"] == job_id),
        "batch_done": env["backend"]["resolved"] == "batch" and remote["state"] == "done",
        "report_pass": (report["status"] == "pass" and bool(report["corners"])
                        and all(c["status"] == "pass" for c in report["corners"])),
        "client_pin": prov["client_klt_version"] == CLIENT,
        "runner_pin": prov["runner_klt_version"] == CLIENT,
        "engine": env["engine_version"] == ENGINE and not ngspice_version_problems(worker["simulator"]["version_banner"]),
        "pdk_stamp_comparison_match": worker["pdk_stamp_comparison"]["status"] == "match",
        "worker_stamp_names_pin": prov["pdk_stamp_text"] == f"open_pdks {RV.PDK_OPEN_PDKS_COMMIT}",
        "models_library": (env.get("models_lib_sha256") == MODELS_LIB_SHA256
                           and remote.get("runner_models_lib_sha256") == MODELS_LIB_SHA256
                           and (remote.get("models_lib_comparison") or {}).get("status") == "match"),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"{job_id}: failed the campaign worker gate: {', '.join(failed)}")
    return prov, checks


def raw_size_matches(artifacts: dict, size: int) -> bool:
    expected = artifacts.get("raw_bytes")
    return type(expected) is int and type(size) is int and expected > 0 and expected == size


class ReturnedReport(NamedTuple):
    report: dict
    submission: dict
    raw_report: bytes
    raw_submission: bytes


def read_return(path: Path, request: GridRequest, *, validate_waveforms: bool = True) -> ReturnedReport:
    """Common readiness check for resume and recording, including attached reports."""
    raw = path.read_bytes()
    report = json.loads(raw)
    submission = (path.parent / "batch-receipt.json").read_bytes()
    submitted = json.loads(submission)
    verify_worker(report, submitted["job_id"])
    request.verify_return(report, submitted)
    for field in ("client_submitted_at", "client_launched_at", "client_status_terminal_at"):
        value = report["environment"]["remote"].get(field)
        if value is not None:
            if not isinstance(value, str) or datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None:
                raise ValueError(f"{request.stem}: invalid {field} timestamp")
    for corner in report["corners"]:
        for kind in ("waveform", "raw"):
            artifact = Path(corner["artifacts"][kind])
            size = artifact.stat().st_size if artifact.is_file() else 0
            if not size or (kind == "raw" and not raw_size_matches(corner["artifacts"], size)):
                raise ValueError(f"{request.stem}: missing, empty or truncated {kind} artifact {artifact}")
        if validate_waveforms:
            waveform = Path(corner["artifacts"]["waveform"])
            try:
                D.measurements(corner, json.loads(waveform.read_bytes()), Q.V.knobs(request.variant),
                               request.age, request.selected_row)
            except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
                raise ValueError(f"{submitted['job_id']}: unusable waveform {waveform}: {exc}") from exc
    return ReturnedReport(report, submitted, raw, submission)
