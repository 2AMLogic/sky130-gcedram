#!/usr/bin/env python3
"""Tests for the cold-read variant driver (issue #534). Stdlib only."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cold_read as C  # noqa: E402


COLD_RUN = "20261203T100124Z"
GRID_RUN = "20261203T100915Z"
BOOST = "vwl_2p0"
RESULTS = HERE / "results"
BOOST_REPORT = RESULTS / f"klt_report_{BOOST}_fresh_sel0_{COLD_RUN}.json.gz"


def committed_rows():
    with C.RESULTS_CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def run_cli(directory, command, *args):
    return subprocess.run([sys.executable, "-I", str(HERE / "cold_read.py"), command,
                           "--results-dir", str(directory), "--run-id", "replay", *args],
                          capture_output=True, text=True, check=False)


class ColdReadTests(unittest.TestCase):
    def test_write_stress_uses_same_time_terminal_samples(self):
        runs = [("write_stress_20261203T135052Z.csv", C.FULL_GRID),
                ("write_stress_10ps_20261203T135428Z.csv", [("fs", -40), ("ss", 27)])]
        writes = {"first write 0", "after write 0", "0->0", "1->0", "0->1", "1->1"}
        for filename, grid in runs:
            with (RESULTS / filename).open(newline="") as f:
                rows = list(csv.DictReader(f))
            expected = {(c, t, w) for c, t in grid for w in writes}
            self.assertCountEqual(((r["corner"], int(r["temp_c"]), r["write"]) for r in rows), expected)
            for r in rows:
                t, wl, bl, sn = (float(r[k]) for k in ("time_s", "wl_v", "bl_v", "sn_v"))
                for key, value in (("wl_minus_sn_v", wl - sn), ("bl_minus_sn_v", bl - sn),
                                   ("wl_minus_bl_v", wl - bl), ("bulk_minus_sn_v", -sn)):
                    self.assertAlmostEqual(float(r[key]), value, places=7)
                if r["write"] == "after write 0":
                    self.assertEqual((t, wl), (99.5e-9, 0))
                else:
                    start = 1e-9 if r["write"] == "first write 0" else 26e-9
                    self.assertTrue(start <= t <= start + 20.1e-9)

    def test_variants_change_only_their_named_knob(self):
        base = C.knobs("baseline")
        for v, ch in C.VARIANTS.items():
            diff = {k for k in base if C.knobs(v)[k] != base[k]}
            self.assertEqual(diff, set(ch), v)
        for v in C.VARIANTS:
            if v.endswith("_grid"):
                self.assertIs(C.VARIANTS[v], C.VARIANTS[v.removesuffix("_grid")], v)

    def test_committed_requests_are_fresh(self):
        c_sn = C.G.c_sn_farads()
        for v in C.VARIANTS:
            for job in C.jobs(v):
                deck, req = C.G.job_paths(job, HERE / "klt" / v)
                text, rq = C.G.render_job(job, c_sn)
                self.assertEqual(deck.read_text(), text, deck)
                self.assertEqual(req.read_text(), rq, req)

    def test_baseline_reproduces_issue_table(self):
        rows = [r for r in committed_rows()
                if r["variant"] == "baseline" and r["status"] == "ok"]
        self.assertEqual(len(rows), 256)
        def sep(corner, age):
            rs = [r for r in rows if r["corner"] == corner and r["age_label"] == age]
            v0 = min(float(r["v_rbl_sense_v"]) for r in rs if r["stored_value"] == "0")
            v1 = max(float(r["v_rbl_sense_v"]) for r in rs if r["stored_value"] == "1")
            return v0 - v1
        self.assertAlmostEqual(sep("fs", "fresh"), 0.0267021, places=5)
        self.assertAlmostEqual(sep("ss", "refresh_bound"), 0.1474769, places=5)

    def test_no_sim_failed_rows(self):
        for r in committed_rows():
            self.assertEqual(r["status"], "ok")


    def test_missing_report_prevents_grading(self):
        reports = sorted(RESULTS.glob(f"klt_report_{BOOST}_*_{COLD_RUN}.json.gz"))
        self.assertEqual(len(reports), 8)
        with tempfile.TemporaryDirectory() as directory:
            result = run_cli(directory, "reduce", "--variant", BOOST, *reports[:-1])
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = run_cli(directory, "summarize")
            self.assertNotEqual(summary.returncode, 0)
            self.assertIn("32 missing cases", summary.stderr)
            self.assertFalse(list(Path(directory).glob("grades_*.json")))

    def test_repeated_report_cannot_append(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / C.RESULTS_CSV.name
            args = ("reduce", "--variant", BOOST, BOOST_REPORT)
            repeated = run_cli(directory, *args, BOOST_REPORT)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertIn("duplicate report", repeated.stderr)
            self.assertFalse(path.exists())
            first = run_cli(directory, *args)
            self.assertEqual(first.returncode, 0, first.stderr)
            evidence = path.read_bytes()
            repeated = run_cli(directory, *args)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertIn("duplicate report", repeated.stderr)
            self.assertEqual(path.read_bytes(), evidence)

    def test_wrong_variant_refused_before_any_append(self):
        baseline = RESULTS / f"klt_report_baseline_fresh_sel0_{COLD_RUN}.json.gz"
        with tempfile.TemporaryDirectory() as directory:
            result = run_cli(directory, "reduce", "--variant", "baseline", baseline, BOOST_REPORT)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("baseline expects netlist", result.stderr)
            self.assertFalse((Path(directory) / C.RESULTS_CSV.name).exists())

    def test_report_hash_and_corner_set_are_bound_to_the_request(self):
        for defect in ("hash", "missing corner", "duplicate corner", "failed corner"):
            with self.subTest(defect=defect):
                report = C.load_json(BOOST_REPORT)
                if defect == "hash":
                    report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
                elif defect == "missing corner":
                    report["corners"].pop()
                elif defect == "duplicate corner":
                    report["corners"][0] = report["corners"][1]
                else:
                    report["corners"][0]["status"] = "fail"
                with self.assertRaises(C.RR.GateError):
                    C.validate_report(report, BOOST)

    def test_summary_rejects_bad_coverage_in_an_existing_csv(self):
        rows = [r for r in committed_rows() if r["variant"] == BOOST]
        for defect in ("duplicates", "sim_failed", "missing age", "missing corner", "unexpected temp"):
            with self.subTest(defect=defect):
                changed = rows.copy()
                if defect == "duplicates":
                    changed.append(rows[0])
                elif defect == "sim_failed":
                    changed[0] = dict(rows[0], status="sim_failed")
                elif defect == "missing age":
                    changed = [r for r in rows if r["age_label"] == "fresh"]
                elif defect == "missing corner":
                    changed = [r for r in rows if r["corner"] == "fs"]
                else:
                    changed.append(dict(rows[0], temp_c="27"))
                with self.assertRaisesRegex(C.RR.GateError, defect.split()[0]):
                    C.summarize(changed, "replay")
        with self.assertRaisesRegex(C.RR.GateError, "variant coverage"):
            C.summarize(rows, COLD_RUN)

    def test_spec_rows_are_graded_independently(self):
        rows = [r for r in committed_rows() if r["variant"] == BOOST and r["age_label"] == "fresh"
                and r["corner"] == "fs"]
        self.assertEqual(len(rows), 64)
        one = next(r for r in rows if r["stored_value"] == "1")
        after_write = f"v_sn_r{one['sel_row']}_after_write_v"
        preread = f"v_sn_r{one['sel_row']}_preread_v"
        cases = [
            ({}, (True, True, True)),
            ({"latency_s": "11e-9", after_write: "0.85"}, (True, False, False)),
            ({preread: "0.85"}, (True, True, False)),
            ({"v_rbl_sense_v": "0.89"}, (False, True, True)),
            ({"latency_s": ""}, (True, False, True)),
            ({"dv_sn_sel_read_disturb_v": "-0.11"}, (True, False, True)),
            ({"dv_sn_unsel_worst_signed_v": "0.11"}, (True, False, True)),
        ]
        for edit, expected in cases:
            with self.subTest(edit=edit):
                group = C.grade_group([dict(r, **edit) if r is one else r for r in rows])
                self.assertEqual(tuple(group[k] for k in ("pass_2a", "pass_2b", "pass_2d")), expected)

    def test_archived_campaign_grades_are_current(self):
        rows = committed_rows()
        for run in (COLD_RUN, GRID_RUN):
            summary = C.summarize([r for r in rows if r["run_id"] == run], run)
            self.assertEqual(summary, json.loads((RESULTS / f"grades_{run}.json").read_text()))


if __name__ == "__main__":
    unittest.main()
