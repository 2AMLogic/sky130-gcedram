#!/usr/bin/env python3
"""Stdlib-only checks for the retention derivation's worst-case leakage
selection (issue #377). No ngspice, PDK or klt needed: the selection must
only consider leakage rows traceable (via the batch job id in `notes`) to a
committed report whose worker PDK stamp comparison is "match", so the
mislabelled issue #168 rows (job klt-sim-c2ed3f15ab70) can never supply a
retention number -- including on an ileak_a tie, where file order would
otherwise let the older row win max(), or when the older row is strictly
larger.

Also covers issue #471: `load_extracted_c_sn(..., data=...)` reuses an
already-parsed report instead of re-reading it, and `main()` loads the
worst-case leakage row once.

Run: python3 -I sim/retention/test_derive_retention.py
"""
from __future__ import annotations

import copy
import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import derive_retention as D  # noqa: E402
from _evidence_common import PDK_OPEN_PDKS_COMMIT  # noqa: E402

OLD_PIN = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
OLD_JOB = "klt-sim-c2ed3f15ab70"  # the real mislabelled run (issue #168)
NEW_JOB = "klt-sim-65de062d8f5c"  # the real stamp-matched run (issue #377)
OLD_TS = "2026-10-16T07:43:01+00:00"
NEW_TS = "2026-11-20T00:31:00+00:00"


def write_report(dir_path, name, job_id, stamp_status, stamp_text=None):
    """Minimal klt report. The worker `pdk` block always carries a
    `stamp_text` (as the real committed reports do); it defaults to the
    repo pin and can name another revision to exercise the stamp-text
    clause of the gate. `stamp_status` is the `pdk_stamp_comparison
    .status` to embed; None omits that block entirely."""
    worker_env = {
        "pdk": {"stamp_text": stamp_text or f"open_pdks {PDK_OPEN_PDKS_COMMIT}"}
    }
    if stamp_status is not None:
        worker_env["pdk_stamp_comparison"] = {"status": stamp_status}
    report = {
        "status": "pass",
        "failed": 0,
        "errored": 0,
        "corners": [],
        "environment": {
            "remote": {"job_id": job_id, "worker_environment": worker_env},
        },
    }
    path = Path(dir_path) / name
    path.write_text(json.dumps(report))
    return path


def leak_row(ileak, job, ts, pin=PDK_OPEN_PDKS_COMMIT, corner="sf", temp_c="125"):
    notes = (
        f"klt sim batch job {job}; ngspice-47; report klt_report_x.json" if job else ""
    )
    return {
        "timestamp_utc": ts,
        "repo_git_sha": "deadbee",
        "pdk_open_pdks_commit": pin,
        "corner": corner,
        "temp_c": temp_c,
        "device": "sky130_fd_pr__nfet_01v8",
        "w_um": "0.42",
        "l_um": "0.15",
        "vgs_v": "0.0",
        "vds_v": "1.8",
        "vbs_v": "0.0",
        "ileak_a": ileak,
        "ngspice_version": "ngspice-47 (klt sim batch)",
        "notes": notes,
    }


LEAKAGE_HEADER = [
    "timestamp_utc",
    "repo_git_sha",
    "pdk_open_pdks_commit",
    "corner",
    "temp_c",
    "device",
    "w_um",
    "l_um",
    "vgs_v",
    "vds_v",
    "vbs_v",
    "ileak_a",
    "ngspice_version",
    "notes",
]


def write_leakage_csv(dir_path, rows):
    path = Path(dir_path) / "leakage_results.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LEAKAGE_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


class StampMatchedSelection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.results = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_matched_batch_job_ids(self):
        write_report(self.results, "klt_report_old.json", OLD_JOB, "mismatch")
        write_report(self.results, "klt_report_new.json", NEW_JOB, "match")
        self.assertEqual(D.matched_batch_job_ids(self.results), {NEW_JOB})

    def test_match_on_another_revision_stamp_text_does_not_qualify(self):
        # "match" only proves the worker's PDK equals the submitter's
        # local PDK (issue #439): a submitter on a stale PDK gets "match"
        # against a worker on that same stale revision. Such a report must
        # not qualify its job id, or its rows could supply a retention
        # number while stamped with a pin the worker never executed.
        write_report(
            self.results,
            "klt_report_stale.json",
            NEW_JOB,
            "match",
            stamp_text=f"open_pdks {OLD_PIN}",
        )
        self.assertEqual(D.matched_batch_job_ids(self.results), set())

    def test_tie_prefers_stamp_matched_row(self):
        # Equal ileak_a, the older mislabelled row first in file order:
        # Python max() would return it; it must be excluded instead.
        write_report(self.results, "klt_report_old.json", OLD_JOB, "mismatch")
        write_report(self.results, "klt_report_new.json", NEW_JOB, "match")
        csv_path = write_leakage_csv(
            self.results,
            [
                leak_row("9.898880e-11", OLD_JOB, OLD_TS),
                leak_row("9.898880e-11", NEW_JOB, NEW_TS),
            ],
        )
        worst = D.load_worst_case_leakage(csv_path, self.results)
        self.assertIn(f"batch job {NEW_JOB}", worst["notes"])
        self.assertEqual(worst["timestamp_utc"], NEW_TS)

    def test_strictly_larger_old_row_ignored(self):
        write_report(self.results, "klt_report_old.json", OLD_JOB, "mismatch")
        write_report(self.results, "klt_report_new.json", NEW_JOB, "match")
        csv_path = write_leakage_csv(
            self.results,
            [
                leak_row("1.200000e-10", OLD_JOB, OLD_TS),
                leak_row("9.898880e-11", NEW_JOB, NEW_TS),
                leak_row("9.898880e-11", NEW_JOB, NEW_TS, corner="tt", temp_c="27"),
            ],
        )
        worst = D.load_worst_case_leakage(csv_path, self.results)
        self.assertIn(f"batch job {NEW_JOB}", worst["notes"])
        self.assertEqual(worst["ileak_a"], "9.898880e-11")

    def test_no_matched_report_fails_closed(self):
        write_report(self.results, "klt_report_old.json", OLD_JOB, "mismatch")
        csv_path = write_leakage_csv(
            self.results,
            [leak_row("9.898880e-11", OLD_JOB, OLD_TS)],
        )
        with self.assertRaises(RuntimeError) as ctx:
            D.load_worst_case_leakage(csv_path, self.results)
        self.assertIn("stamp-matched", str(ctx.exception))

    def test_wrong_pin_row_not_traceable(self):
        # A row citing the matched job but stamped with the old pin stays
        # excluded by the pin filter (issue #168 behavior retained).
        write_report(self.results, "klt_report_new.json", NEW_JOB, "match")
        csv_path = write_leakage_csv(
            self.results,
            [
                leak_row("9.898880e-11", NEW_JOB, OLD_TS, pin=OLD_PIN),
            ],
        )
        with self.assertRaises(RuntimeError):
            D.load_worst_case_leakage(csv_path, self.results)


EXTRACT_SYNTH = {
    "provenance": {"klt_version": "test", "input": {"content_hash": "sha256:synth"}},
    "parasitics": {"nets": [{"net": "sn", "capacitance_ff": 0.5,
                             "coupled": [{"net": "bl", "capacitance_ff": 0.02}, {"net": "rwl", "capacitance_ff": 0.03}]}]},
}


class ExtractedCsnData(unittest.TestCase):
    """issue #471: `data=` hands over an already-parsed report so the file is not re-read."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "extract.json"
        self.path.write_text(json.dumps(EXTRACT_SYNTH))

    def test_data_gives_the_same_result_without_reading_the_file(self):
        total_disk, prov_disk = D.load_extracted_c_sn(self.path, "sn")
        with mock.patch.object(json, "loads", wraps=json.loads) as loads:
            total_mem, prov_mem = D.load_extracted_c_sn(self.path, "sn", data=copy.deepcopy(EXTRACT_SYNTH))
        self.assertEqual(loads.call_count, 0)
        self.assertEqual(total_mem, total_disk)
        self.assertAlmostEqual(total_mem, 0.55)
        self.assertEqual(prov_mem, prov_disk)

    def test_without_data_the_file_is_read_once(self):
        with mock.patch.object(json, "loads", wraps=json.loads) as loads:
            D.load_extracted_c_sn(self.path, "sn")
        self.assertEqual(loads.call_count, 1)

    def test_passed_data_is_still_validated(self):
        for bad in ({"provenance": {}}, {"parasitics": {"nets": [{"net": "other", "capacitance_ff": 1.0}]}}):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                D.load_extracted_c_sn(self.path, "sn", data=bad)
        with self.assertRaises(RuntimeError):
            D.load_extracted_c_sn(self.path.parent / "absent.json", "sn", data=EXTRACT_SYNTH)


class MainLoadsWorstCaseOnce(unittest.TestCase):
    """issue #471: the worst-case row loaded before check_env() is reused after it."""

    def test_worst_case_loaded_once_and_rows_appended(self):
        with tempfile.TemporaryDirectory() as d:
            write_report(d, "klt_report_new.json", NEW_JOB, "match")
            csv_path = write_leakage_csv(d, [leak_row("9.898880e-11", NEW_JOB, NEW_TS)])
            appended = []
            with mock.patch.object(D, "resolve_pdk_root", return_value=Path(d)), \
                    mock.patch.object(D, "load_worst_case_leakage", wraps=D.load_worst_case_leakage) as worst, \
                    mock.patch.object(D, "check_env", return_value=True), \
                    mock.patch.object(D, "parse_toxe_epsrox", return_value=(4.05e-9, 3.9)), \
                    mock.patch.object(D, "repo_git_sha", return_value="deadbee"), \
                    mock.patch.object(D, "append_result", side_effect=lambda *a: appended.append(a[2])), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(D.main(["--leakage-csv", str(csv_path)]), 0)
            self.assertEqual(worst.call_count, 1)
            self.assertEqual([r["geometry_name"] for r in appended], ["2T-min", "3T-min"])
            self.assertEqual({r["leakage_source_row"] for r in appended}, {"corner=sf,temp_c=125"})
            self.assertEqual({r["leakage_ileak_a"] for r in appended}, {"9.898880e-11"})


if __name__ == "__main__":
    unittest.main()
