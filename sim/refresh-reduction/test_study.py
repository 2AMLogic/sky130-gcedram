#!/usr/bin/env python3
"""Stdlib-only checks for sim/refresh-reduction/ (issue #618). No ngspice, PDK or klt.

Run: python3 -I sim/refresh-reduction/test_study.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import study as S  # noqa: E402
import _evidence_common as EC  # noqa: E402


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = S.common.load_json(S.SUMMARY)
        cls.intervals = S.load_intervals()

    def test_one_bank_reproduces_committed_figure(self):
        u = S.bank_unavailable(128, 1, 22e-9, self.intervals["assumed"])
        self.assertEqual({f"{100 * v:.2f}" for v in u.values()}, {"55.98"})

    def test_banks_split_and_stagger(self):
        u = S.bank_unavailable(128, 4, 22e-9, self.intervals["extracted"])
        self.assertAlmostEqual(u["per_bank"], 32 * 22e-9 / self.intervals["extracted"])
        self.assertEqual(u["macro_staggered"], 0.0)
        over = S.bank_unavailable(128, 2, 40e-9, self.intervals["extracted"])  # u > 1/2: must overlap
        self.assertAlmostEqual(over["macro_staggered"], 2 * over["per_bank"] - 1)
        with self.assertRaises(ValueError):
            S.bank_unavailable(128, 3, 22e-9, 5e-6)

    def test_phase_split_covers_six_phases(self):
        p = S.phase_split_22ns()
        self.assertEqual([x["phase"] for x in p],
                         ["precharge_on", "precharge_gap", "sense", "latch_delay", "write_pulse", "guard"])
        self.assertAlmostEqual(sum(x["ns"] for x in p), 22.0)
        self.assertEqual({x["phase"] for x in p if x["basis"] == "searched_in_simulation"},
                         {"sense", "write_pulse"})

    def test_committed_row_times(self):
        ten, two = S.sense_bounds(self.summary, 10.0), S.sense_bounds(self.summary, 2.0)
        self.assertEqual((ten["t_row_pass_ns"], two["t_row_pass_ns"]), (22.0, 14.0))
        self.assertEqual(ten["slowest_corners"], ["fs/125C", "fs/27C", "ss/125C", "ss/27C"])

    def test_negative_control_too_short_row_time_is_rejected(self):
        for s in S.SENSES_NS:
            for wb in (0.2, 3.0):   # the deck's negative-control pulse, and the grid step that fails
                self.assertEqual(S.classify_row_time(self.summary, s, S.fixed_ns() + s + wb),
                                 "rejected_fails_restore_in_simulation")
        self.assertEqual(S.classify_row_time(self.summary, 10.0, 21.0), "unverified_estimate")
        self.assertEqual(S.classify_row_time(self.summary, 10.0, 22.0), "simulated_pass")

    def test_shorter_than_simulated_rows_are_labelled_estimates(self):
        for r in S.option_rows(self.summary, self.intervals):
            s = 2.0 if r["variant"].endswith("s2") else 10.0
            shorter = float(r["t_row_ns"]) < S.sense_bounds(self.summary, s)["t_row_pass_ns"]
            self.assertEqual(shorter, r["t_row_basis"] == "ESTIMATE_not_simulated", r)

    def test_committed_outputs_reproduce(self):
        # Committed pre-ratification runs replay under the status they were emitted with.
        with unittest.mock.patch.object(S.common, "PROPOSED_RANGE_STATUS", EC.HISTORICAL_PROPOSED_RANGE_STATUS), \
                unittest.mock.patch.object(S.common, "PROPOSED_RANGE_SCOPE", EC.HISTORICAL_PROPOSED_RANGE_SCOPE):
            with tempfile.TemporaryDirectory() as td:
                self.assertEqual(S.main(["--out-dir", td]), 0)
                for ext in ("csv", "json"):
                    name = f"refresh_reduction_{S.BASIS_RUN_ID}.{ext}"
                    self.assertEqual((Path(td) / name).read_bytes(), (HERE / "results" / name).read_bytes(), name)
            self.assertEqual(S.main([]), 2)   # never overwrites


if __name__ == "__main__":
    unittest.main()
