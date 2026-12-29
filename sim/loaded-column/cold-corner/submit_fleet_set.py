#!/usr/bin/env python3
"""Run the pinned native batch-set scheduler and retain its submission evidence."""
from __future__ import annotations

import argparse
import fcntl
import json
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fleet_attempts as attempts
import fleet_reports as F
from submit_fleet_campaign import CLIENT


def submit_set(work: Path, requests: dict[str, F.GridRequest], client: list[str], workers: int) -> int:
    work = work.resolve()
    grid, results = work / "grid", work / "results"
    wait = attempts.CAPACITY_WAIT_S
    for request in requests.values():
        request.read_inputs(grid)
    results.mkdir(exist_ok=True)
    aggregate = work / "campaign.json"
    with attempts.directory_lock(results, fcntl.LOCK_EX) as lock:
        if any(results.iterdir()):
            raise ValueError(f"{results} already contains a campaign")
        # klt copies the request path verbatim to the manifest and aggregate,
        # even on failure before a job ID exists. Give this invocation its
        # own path so both native records can be joined after an interruption.
        with aggregate.open("xb") as output:
            inputs = results / ("grid-" + uuid.uuid4().hex)
            inputs.symlink_to(grid, target_is_directory=True)
            paths = []
            for request in requests.values():
                out = results / request.stem
                out.mkdir()
                path = str(inputs / (request.stem + ".json"))
                capture = {"settings": attempts.settings(request, wait), "request": path, "dir": str(out)}
                (out / attempts.SET_CAPTURE).write_text(json.dumps(capture) + "\n")
                paths.append(path)
            cmd = [*client, "sim", "--batch-set", *paths, "--max-in-flight", str(workers),
                   "--wait-for-capacity", str(wait), "--capacity-retries", "2", "-o", str(results), "--format", "json"]
            return subprocess.run(cmd, stdout=output, pass_fds=(lock,)).returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", type=Path, required=True, help="fresh campaign directory with the unpacked grid/")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    if a.workers < 1:
        ap.error("--workers must be positive")
    try:
        return submit_set(a.work, F.grid_requests(), CLIENT, a.workers)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"batch-set refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
