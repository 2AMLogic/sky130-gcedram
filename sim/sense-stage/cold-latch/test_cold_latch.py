#!/usr/bin/env python3
"""Tests for the row 2c latch-decision grade at the cold-read vwl_2p0 levels (issue #534). Stdlib only.

Run: python3 -I sim/sense-stage/cold-latch/test_cold_latch.py
"""
import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cold_latch as C  # noqa: E402
import _evidence_common as EC  # noqa: E402

RUN = "20261203T122309Z"
RESULTS = HERE / "results"
GRADES = RESULTS / f"grades_2c_{RUN}.json"
REPORT = RESULTS / f"klt_report_latch_fs_m40_{RUN}.json.gz"
IC_RE = re.compile(r"v\(sn_((?:fr|rb)_s(\d)p(\d\d))_(\d)\)=(-?[0-9.]+)")


def committed_rows(run_id=None):
    with C.POINTS_CSV.open(newline="") as f:
        return [r for r in csv.DictReader(f) if run_id is None or r["run_id"] == run_id]


def run_cli(directory, command, *args):
    return subprocess.run([sys.executable, "-I", str(HERE / "cold_latch.py"), command,
                           "--results-dir", str(directory), "--run-id", "replay", *args],
                          capture_output=True, text=True, check=False)


def deck_text(corner, temp):
    return C.deck_path(corner, temp).read_text()


class SourceBinding(unittest.TestCase):
    """Every instance starts at ITS source case's measured pre-read levels, and the committed
    decks and requests are exactly what the generator renders from the committed source rows."""

    @classmethod
    def setUpClass(cls):
        cls.rows = C.source_rows()

    def test_committed_decks_and_requests_are_fresh(self):
        vref = C.M.centred_reference(C.M.column_groups())["reference_v"]
        for corner, temp in C.POINTS:
            net, req = C.render(corner, temp, self.rows, vref)
            self.assertEqual(deck_text(corner, temp), net, (corner, temp))
            self.assertEqual(C.request_path(corner, temp).read_text(), req, (corner, temp))
            request = json.loads(req)
            self.assertEqual(request["netlist"], C.deck_path(corner, temp).name)
            self.assertEqual(request["corners"], {"process": [corner], "temperature_c": [temp]})

    def test_source_is_the_committed_full_grid_run_at_the_achieved_levels(self):
        self.assertEqual(C.SOURCE_RUN, "20261203T100915Z")
        self.assertEqual(C.SOURCE_VARIANT, "vwl_2p0_grid")
        self.assertEqual(sorted(self.rows), sorted((c, t, a) for c, t in C.POINTS for a in C.AGES))
        for key, rows in self.rows.items():
            self.assertEqual(len(rows), 64, key)
            for r in rows:
                self.assertEqual(r["run_id"], C.SOURCE_RUN)
                bit = int(r["pattern_rows3210"], 2) >> int(r["sel_row"]) & 1
                self.assertEqual(r["stored_value"], str(bit), (key, r["sel_row"], r["pattern_rows3210"]))

    def test_every_instance_starts_at_its_source_case_levels_and_selects_its_row(self):
        for corner, temp in C.POINTS:
            net = deck_text(corner, temp)
            ics = {}
            for name, _sel, _pp, r, v in IC_RE.findall(net):
                ics.setdefault(name, {})[int(r)] = float(v)
            self.assertEqual(len(ics), 128, (corner, temp))
            for p in C.instances(self.rows, corner, temp):
                want = {r: float(C.fmt_g6(p["sn"][r])) for r in range(C.N_ROWS)}
                self.assertEqual(ics[p["name"]], want, (corner, temp, p["name"]))
                sel = re.findall(rf"^XMRD_{p['name']}_(\d) \S+ \S+ (rwl_\w+)", net, re.M)
                self.assertEqual(sel, [(str(r), "rwl_sel" if r == p["sel"] else "rwl_des") for r in range(C.N_ROWS)])
                self.assertIn(f"* ---- {p['name']}: source {corner}/{temp} C {p['age']}, selected row {p['sel']}, "
                              f"pattern {p['pattern']:04b}, stored '{p['stored']}'", net)

    def test_reference_load_and_timing_are_the_committed_ones(self):
        for corner, temp in C.POINTS:
            net = deck_text(corner, temp)
            self.assertIn(f".param VREF_C  = {C.fmt_g6(C.M.centred_reference()['reference_v'])}", net)
            self.assertIn(f".param C_RBL   = {C.fmt_g6(C.G.C_RBL_F)}", net)
            self.assertIn(f".param T_EN    = {C.fmt_g6(C.G.T_EN_S)}", net)
            self.assertIn("vrefc pref 0 dc {VREF_C}", net)
            self.assertEqual(net.count("{C_RBL}"), 2 * 128)
            self.assertTrue(all(line.startswith("*") for line in net.splitlines() if "uic" in line.lower()),
                            "uic may appear in comments only")
            for line in net.splitlines():
                self.assertFalse(line.lower().startswith((".control", ".end", ".lib", ".temp", ".include")), line)
            request = json.loads(C.request_path(corner, temp).read_text())
            self.assertEqual(request["analysis"], {"kind": "tran", "args": "10p 40n 0 50p"})
            self.assertNotIn("uic", request["analysis"]["args"])
            self.assertNotIn("monte_carlo", request)
            self.assertNotIn("exclude", request)

    def test_reference_equals_the_cold_read_campaign_reference(self):
        sys.path.insert(0, str(C.SIM / "loaded-column" / "cold-read"))
        import cold_read
        self.assertEqual(C.M.centred_reference()["reference_v"], 0.825097)
        self.assertEqual(C.M.centred_reference()["reference_v"], cold_read.VREF)
        self.assertEqual(C.A.T_WINDOW_S, 5e-9)
        self.assertEqual(C.A.RESOLVE_V, 0.9)

    def test_unreached_decision_is_recorded_not_failed(self):
        meas = C.measurements("fs", -40, self.rows)
        self.assertEqual(len(meas), 5 * 128)
        tdec = [m for m in meas if m["name"].startswith("tdec_")]
        self.assertEqual(len(tdec), 128)
        self.assertTrue(all(m["on_unreached"] == "null" for m in tdec))
        self.assertTrue(all("on_unreached" not in m for m in meas if not m["name"].startswith("tdec_")))
        names = [m["name"] for m in meas]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(n == n.lower() for n in names))


class Evidence(unittest.TestCase):
    def test_archived_grades_reproduce_from_the_committed_rows(self):
        # Committed pre-ratification runs replay under the status they were emitted with.
        with unittest.mock.patch.object(C, "PROPOSED_RANGE_STATUS", EC.HISTORICAL_PROPOSED_RANGE_STATUS):
            self.assertEqual(C.summarize(committed_rows(RUN), RUN), json.loads(GRADES.read_text()))

    def test_every_committed_row_resolves_and_cites_its_source(self):
        rows = committed_rows(RUN)
        self.assertEqual(len(rows), 1920)
        for r in rows:
            # the reducer's recorded verdict agrees with the verdict derived from the raw columns
            self.assertEqual(r["resolves"], str(C._resolves(r)), r["instance"])
            self.assertEqual(r["decided"], C._decided(r), r["instance"])
            self.assertEqual(r["resolves"], "True", r["instance"])
            self.assertEqual(r["decided"], r["stored_value"], r["instance"])
            self.assertEqual(r["source_run_id"], C.SOURCE_RUN)
            self.assertEqual(r["source_variant"], C.SOURCE_VARIANT)
            self.assertNotEqual(r["tdec_s"], "")
            self.assertGreaterEqual(abs(float(r["din_v"])), 0.07)
            self.assertLessEqual(float(r["tdec_s"]), 5e-9)
            self.assertGreaterEqual(abs(float(r["dend_v"])), 0.9)

    def test_verdict(self):
        g = json.loads(GRADES.read_text())
        self.assertEqual(g["verdict"], {"groups_pass_2c": 30, "groups_total": 30, "all_groups_pass": True,
                                        "cases_pass_2c": 1920, "cases_total": 1920})
        self.assertTrue(all(x["negative_control_pass"] for x in g["groups"]))
        self.assertEqual(g["status"], "PROPOSED_OPERATING_RANGE_NOT_RATIFIED")
        self.assertEqual(g["claims"], {"spec_changed": False, "row_2e_graded": False, "reference_validated": False,
                                       "boost_adopted": False, "write_gate_reliability_resolved": False,
                                       "mismatch_or_offset_validated": False, "extracted_load": False})
        self.assertEqual(g["inputs"]["pdk_open_pdks_commit"], C.PDK_OPEN_PDKS_COMMIT)
        self.assertEqual(g["inputs"]["ngspice_version_pin"], "ngspice-47")
        self.assertGreaterEqual(min(x["latch_loaded_separation_at_enable_v"] for x in g["groups"]), 0.1)

    def test_missing_report_prevents_grading(self):
        reports = sorted(RESULTS.glob(f"klt_report_latch_*_{RUN}.json.gz"))
        self.assertEqual(len(reports), 15)
        with tempfile.TemporaryDirectory() as directory:
            result = run_cli(directory, "reduce", *reports[:-1])
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = run_cli(directory, "summarize")
            self.assertNotEqual(summary.returncode, 0)
            self.assertIn("2 groups missing", summary.stderr)
            self.assertFalse(list(Path(directory).glob("grades_*.json")))

    def test_summary_cli_prints_missing_measurements_and_continues(self):
        rows = committed_rows(RUN)
        for r in rows:
            r["run_id"] = "replay"
            if (r["corner"], r["temp_c"]) == ("ff", "125"):
                r["din_v"] = r["vrbl_en_v"] = ""
                if r["stored_value"] == ("1" if r["age"] == "fresh" else "0"):
                    r["tdec_s"] = ""
        with tempfile.TemporaryDirectory() as directory:
            with (Path(directory) / C.POINTS_CSV.name).open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            result = run_cli(directory, "summarize")
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = [line for line in result.stdout.splitlines() if "resolves=" in line]
            self.assertEqual(len(lines), 30)
            failures = [line for line in lines if "2c=False" in line]
            self.assertEqual(len(failures), 2)
            for line, time in zip(failures, ("tdec1<=none", "tdec0<=none")):
                for field in ("|din|0>=none", "|din|1>=none", time, "sep@en=none", "drift<=none", "32/64"):
                    self.assertIn(field, line)
            grades = C.load_json(Path(directory) / "grades_2c_replay.json")
            self.assertEqual(grades["verdict"]["groups_pass_2c"], 28)

    def test_repeated_report_cannot_append(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / C.POINTS_CSV.name
            args = ("reduce", REPORT)
            repeated = run_cli(directory, *args, REPORT)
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

    def test_report_hash_corner_set_and_pins_are_bound_to_the_request(self):
        for defect in ("hash", "wrong corner", "duplicate corner", "failed corner", "pdk stamp", "simulator", "path"):
            with self.subTest(defect=defect):
                report = C.load_json(REPORT)
                env = report["environment"]
                worker = env["remote"]["worker_environment"]
                if defect == "hash":
                    report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
                elif defect == "wrong corner":
                    report["corners"][0]["temperature_c"] = 27
                elif defect == "duplicate corner":
                    report["corners"] *= 2
                elif defect == "failed corner":
                    report["corners"][0]["status"] = "fail"
                elif defect == "pdk stamp":
                    worker["pdk_stamp_comparison"]["status"] = "mismatch"
                elif defect == "simulator":
                    env["engine_version"] = "46"
                else:
                    report["netlist"]["path"] = "sim/sense-stage/cold-latch/klt/latch_fs_27.spice"
                with self.assertRaises(C.GateError):
                    C.validate_report(report, ("fs", -40))
        self.assertEqual(C.validate_report(C.load_json(REPORT), ("fs", -40))["process"], "fs")

    def test_summary_rejects_incomplete_or_foreign_rows(self):
        rows = committed_rows(RUN)
        for defect, message in (("duplicates", "instances differ"), ("missing age", "groups missing"),
                                ("missing corner", "groups missing"), ("foreign instance", "instances differ"),
                                ("wrong source", "cites source"), ("unexpected group", "unexpected groups")):
            with self.subTest(defect=defect):
                changed = rows.copy()
                if defect == "duplicates":
                    changed.append(rows[0])
                elif defect == "missing age":
                    changed = [r for r in rows if r["age"] == "fresh"]
                elif defect == "missing corner":
                    changed = [r for r in rows if r["corner"] != "fs"]
                elif defect == "foreign instance":
                    changed[0] = dict(rows[0], instance="xx_s0p00")
                elif defect == "wrong source":
                    changed[0] = dict(rows[0], source_run_id="20261114T091445Z")
                else:
                    changed.append(dict(rows[0], temp_c="85"))
                with self.assertRaisesRegex(C.GateError, message):
                    C.summarize(changed, "replay")

    def test_grade_group_grades_the_row_2c_criteria_independently(self):
        rows = [r for r in committed_rows(RUN)
                if r["corner"] == "fs" and r["temp_c"] == "-40" and r["age"] == "refresh_bound"]
        self.assertEqual(len(rows), 64)
        one = next(r for r in rows if r["stored_value"] == "1")
        zero = next(r for r in rows if r["stored_value"] == "0")
        cases = [
            ({}, (True, True, 64)),
            ({"dend_v": "0.5"}, (False, True, 63)),          # stored '1' ends unresolved
            ({"dend_v": "0.95"}, (False, True, 63)),         # stored '1' read as '0': wrong sign
            ({"tdec_s": ""}, (False, True, 63)),             # decision never reached: missing measurement
            ({"tdec_s": "6e-9"}, (False, True, 63)),         # outside the 5 ns window
            ({}, (True, True, 64)),
        ]
        for edit, expected in cases[:5]:
            with self.subTest(edit=edit):
                group = C.grade_group([dict(r, **edit) if r is one else r for r in rows])
                self.assertEqual((group["pass_2c"], group["negative_control_pass"], group["n_resolves"]), expected)
                self.assertEqual(len(group["stored1"]["wrong_sign"]), 1 if edit.get("dend_v") == "0.95" else 0)
                self.assertEqual(group["stored1"]["missing_tdec"], [one["instance"]] if edit.get("tdec_s") == "" else [])
                self.assertEqual(group["stored1"]["outside_window"], [one["instance"]] if edit.get("tdec_s") == "6e-9" else [])
        with self.subTest("negative control"):
            group = C.grade_group([dict(r, **{"dend_v": "-1.2"}) if r is zero else r for r in rows])
            self.assertEqual((group["pass_2c"], group["negative_control_pass"]), (False, False))
            self.assertEqual(group["stored0"]["wrong_sign"], [zero["instance"]])
        self.assertTrue(C.grade_group(rows)["pass_2c"])

    def test_partial_measurement_loss_invalidates_only_dependent_bounds(self):
        rows = [r for r in committed_rows(RUN)
                if (r["corner"], r["temp_c"], r["age"]) == ("sf", "125", "fresh")]
        original = C.grade_group(rows)
        self.assertTrue(original["pass_2c"])
        ones = [r for r in rows if r["stored_value"] == "1"]
        victim = max(ones, key=lambda r: float(r["vrbl_en_v"]))
        self.assertEqual(victim["instance"], "fr_s0p15")
        for field, group_fields, state_field in (
                ("vrbl_en_v", {"latch_loaded_separation_at_enable_v", "max_abs_vrbl_drift_vs_source_v"}, None),
                ("source_v_rbl_sense_v", {"max_abs_vrbl_drift_vs_source_v"}, None),
                ("din_v", set(), "min_abs_din_v"),
                ("dend_v", set(), "min_abs_dend_v"),
                ("tdec_s", set(), "max_tdec_s")):
            with self.subTest(field=field):
                group = C.grade_group([dict(r, **{field: ""}) if r is victim else r for r in rows])
                for key in ("latch_loaded_separation_at_enable_v", "max_abs_vrbl_drift_vs_source_v"):
                    self.assertEqual(group[key], None if key in group_fields else original[key])
                for key in ("min_abs_din_v", "min_abs_dend_v", "max_tdec_s"):
                    self.assertEqual(group["stored1"][key], None if key == state_field else original["stored1"][key])
                self.assertEqual(group["stored0"], original["stored0"])
                self.assertEqual(group["pass_2c"], field not in ("dend_v", "tdec_s"))

    def test_in_memory_rows_and_csv_rows_grade_identically(self):
        """The reducer's in-memory rows (bool ``resolves``, ``None`` for a missing value) and the
        rows read back from the CSV (``"True"``/``"False"``, ``""``) must grade the same."""
        source = C.source_rows()
        fresh = C.point_rows(C.load_json(REPORT), RUN, source)
        self.assertIsInstance(fresh[0]["resolves"], bool)
        stored = [r for r in committed_rows(RUN) if r["corner"] == "fs" and r["temp_c"] == "-40"]
        self.assertEqual({r["instance"] for r in fresh}, {r["instance"] for r in stored})
        for r in fresh:
            self.assertEqual(r["resolves"], True)
        fresh_grade = C.grade_group([r for r in fresh if r["age"] == "refresh_bound"])
        csv_grade = C.grade_group([r for r in stored if r["age"] == "refresh_bound"])
        self.assertEqual(fresh_grade, csv_grade)
        self.assertTrue(fresh_grade["pass_2c"])
        missing = C.grade_group([dict(r, tdec_s=None) if r["stored_value"] == "1" else r
                                 for r in fresh if r["age"] == "refresh_bound"])
        self.assertFalse(missing["pass_2c"])
        self.assertEqual(len(missing["stored1"]["missing_tdec"]), 32)


if __name__ == "__main__":
    unittest.main()
