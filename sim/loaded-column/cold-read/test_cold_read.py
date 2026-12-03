#!/usr/bin/env python3
"""Tests for the cold-read variant driver (issue #534). Stdlib only."""
import csv
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cold_read as C  # noqa: E402


class T(unittest.TestCase):
    def test_variants_change_only_their_named_knob(self):
        base = C.knobs("baseline")
        for v, ch in C.VARIANTS.items():
            diff = {k for k in base if C.knobs(v)[k] != base[k]}
            self.assertEqual(diff, set(ch), v)

    def test_committed_requests_are_fresh(self):
        c_sn = C.G.c_sn_farads()
        for v in C.VARIANTS:
            for job in C.jobs(v):
                deck, req = C.G.job_paths(job, HERE / "klt" / v)
                text, rq = C.G.render_job(job, c_sn)
                self.assertEqual(deck.read_text(), text, deck)
                self.assertEqual(req.read_text(), rq, req)

    def test_baseline_reproduces_issue_table(self):
        rows = [r for r in csv.DictReader(C.RESULTS_CSV.open())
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
        for r in csv.DictReader(C.RESULTS_CSV.open()):
            self.assertEqual(r["status"], "ok")


if __name__ == "__main__":
    unittest.main()
