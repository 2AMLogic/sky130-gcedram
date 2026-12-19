#!/usr/bin/env python3
"""Regression tests for scripts/build_item8_retention_table.py (issue #603).

Stdlib only. Verifies:
- Committed docs/item8-retention-evidence.md matches fresh reduction (--check).
- Known isolated-cell fixture (2026-12-19T20:22:25+00:00, 8c3b2c32, tt/125 C,
  stored 1) transcribes verbatim with its matched PDK stamp.
- With several fleet runs of the same request archived (issue #182), an
  both report links use the registered archive run ID, including for a
  delayed reduction. Missing reports and unregistered batch rows fail validation.
- Loaded-column and closed-loop refresh records preserve sampled bounds,
  separate read vs restore verdicts, control failures, and unavailable
  provenance flags.
- Removing a required input, substituting the isolated-cell CSV at a
  loaded-column or closed-loop path, or tampering provenance/data fails
  validation with the affected input path identified.

Run: python3 -I scripts/tests/test_item8_retention_table.py
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
import build_item8_retention_table as reducer


def _copy_fixed_inputs(src_repo: Path, dst_repo: Path) -> None:
    fixed_files = [
        reducer.BLOCK_MANIFEST_REL,
        reducer.SIGNOFF_RECORD_REL,
        reducer.BITCELL_CSV_REL,
        reducer.AGED_READ_POINTS_REL,
        reducer.AGED_READ_SUMMARY_REL,
        reducer.AGED_READ_REPORT_REL,
    ]
    # Every archived fleet run: the CSV's batch rows link to the reports of
    # their own run, so a fixture without one run's reports fails to link.
    for p in sorted((src_repo / reducer.BITCELL_RESULTS_DIR_REL).glob("klt_report_*.json")):
        fixed_files.append(p.relative_to(src_repo).as_posix())
    for var in reducer.CLOSED_LOOP_VARIANTS:
        fixed_files.extend(
            [
                f"sim/closed-loop-refresh/results/closed_loop_points_{var}_{reducer.CLOSED_LOOP_RUN_ID}.csv",
                f"sim/closed-loop-refresh/results/closed_loop_summary_{var}_{reducer.CLOSED_LOOP_RUN_ID}.json",
                f"sim/closed-loop-refresh/results/klt_report_{var}_{reducer.CLOSED_LOOP_RUN_ID}.json.gz",
            ]
        )
    for rel in fixed_files:
        src = src_repo / rel
        dst = dst_repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


class CommittedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.evidence = reducer.build_evidence(REPO_ROOT)
        cls.md_path = REPO_ROOT / reducer.DEFAULT_OUT_MD
        cls.md_text = cls.md_path.read_text(encoding="utf-8")

    def test_committed_markdown_matches_fresh_reduction(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS_DIR / "build_item8_retention_table.py"), "--check"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.md_text, reducer.render_markdown(self.evidence))

    def test_cli_json_output_parses(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPTS_DIR / "build_item8_retention_table.py"),
                "--format",
                "json",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed["issue"], 603)
        self.assertEqual(parsed["tracker_issue"], 13)

    def test_isolated_cell_fixture_transcription_and_qualification(self) -> None:
        with (REPO_ROOT / reducer.BITCELL_CSV_REL).open(encoding="utf-8") as fh:
            raw_matches = [
                (idx, row)
                for idx, row in enumerate(csv.DictReader(fh), start=2)
                if row["timestamp_utc"] == "2026-12-19T20:22:25+00:00"
                and row["repo_git_sha"] == "8c3b2c32"
                and row["corner"] == "tt"
                and row["temp_c"] == "125"
                and row["stored_value"] == "1"
            ]
        self.assertEqual(len(raw_matches), 1)
        raw_line, raw_row = raw_matches[0]
        self.assertEqual(raw_row["v_sn_hold_start_v"], "1.131921")
        self.assertEqual(raw_row["t_ret_tran_s"], "1.096962e-04")
        self.assertEqual(raw_row["delta_v_sense_margin_v_ASSUMPTION"], "0.9")
        self.assertEqual(raw_row["c_sn_ff"], "0.672741")
        self.assertIn("pdk_stamp_comparison=match", raw_row["notes"])

        iso_rows = self.evidence["isolated_cell"]["latest_run"]["rows"]
        gen_matches = [
            r
            for r in iso_rows
            if r["corner"] == "tt" and r["temp_c"] == 125 and r["stored_value"] == 1
        ]
        self.assertEqual(len(gen_matches), 1)
        gen = gen_matches[0]
        self.assertEqual(gen["csv_line"], raw_line)
        self.assertAlmostEqual(gen["v_sn_hold_start_v"], float(raw_row["v_sn_hold_start_v"]), places=9)
        self.assertAlmostEqual(gen["t_ret_tran_s"], float(raw_row["t_ret_tran_s"]), places=12)
        self.assertAlmostEqual(
            gen["t_ret_linear_extrap_s"], float(raw_row["t_ret_linear_extrap_s"]), places=12
        )
        self.assertNotAlmostEqual(gen["t_ret_tran_s"], gen["t_ret_linear_extrap_s"])
        self.assertAlmostEqual(gen["delta_v_sense_margin_v_ASSUMPTION"], 0.9, places=9)
        self.assertAlmostEqual(gen["c_sn_ff"], 0.672741, places=9)
        self.assertEqual(gen["c_sn_source"], "extracted")
        self.assertEqual(gen["pdk_stamp_comparison"], "match")
        self.assertEqual(gen["pdk_stamp"], reducer.PDK_OPEN_PDKS_COMMIT)

        expected_md_row = (
            f"| `line_{raw_line}` | `{reducer.BITCELL_CSV_REL}` | `8c3b2c32` | `tt` | `125` | `1` | "
            "`0.672741` | `1.131921` | `0.000007` | `0.9` | `1.096962e-04` | `8.948496e-05` | "
            "`measured` | `pdk_stamp_comparison=match`, `ngspice-47` |"
        )
        self.assertIn(expected_md_row, self.md_text)

    def test_isolated_cell_blanks_and_stored0_preserved(self) -> None:
        latest = self.evidence["isolated_cell"]["latest_run"]
        d1_blanks = [r for r in latest["rows"] if r["stored_value"] == 1 and r["t_ret_tran_s"] is None]
        self.assertEqual(
            {(r["corner"], r["temp_c"]) for r in d1_blanks},
            {("ss", -40), ("fs", -40), ("fs", 27)},
        )
        for r in d1_blanks:
            self.assertEqual(r["blank_reason"], "write_margin_failure_threshold_below_0p05v_floor")
            self.assertIsNotNone(r["t_ret_linear_extrap_s"])

        d0_rows = [r for r in latest["rows"] if r["stored_value"] == 0]
        self.assertEqual(len(d0_rows), 15)
        for r in d0_rows:
            self.assertIsNone(r["t_ret_tran_s"])
            self.assertIsNone(r["t_ret_linear_extrap_s"])
            self.assertEqual(r["blank_reason"], "undefined_for_stored_0")

    def test_isolated_cell_rows_link_to_the_report_of_their_own_run(self) -> None:
        iso = self.evidence["isolated_cell"]
        self.assertEqual(iso["linked_report_count"], 40)
        latest = iso["latest_run"]
        self.assertEqual(latest["run_id"], "20261219T1846Z")
        self.assertEqual(latest["linked_report_count"], 20)
        summary = next(line for line in self.md_text.splitlines() if line.startswith("| Isolated cell (latest batch)"))
        self.assertIn("20261219T1846Z", summary)
        self.assertIn("20 `klt_report", summary)
        for row in latest["rows"]:
            self.assertEqual(len(row["linked_reports"]), 2)
            for rel in row["linked_reports"]:
                self.assertTrue(rel.endswith("_20261219T1846Z.json"), rel)
        by_ts = {g["timestamp_utc"]: g for g in iso["run_groups"]}
        self.assertEqual(by_ts["2026-11-02T18:46:05+00:00"]["pdk_stamp_comparison"], "mismatch")
        self.assertEqual(by_ts["2026-12-19T20:22:25+00:00"]["pdk_stamp_comparison"], "match")
        self.assertEqual(by_ts["2026-12-19T20:22:25+00:00"]["pin_flags"],
                         ["klt_version=0.10.8.dev155+gf99d271725ce_vs_signoff_pin(0.9.2)"])

    def test_loaded_column_bounds_and_provenance_flags(self) -> None:
        col = self.evidence["loaded_column"]
        self.assertEqual(col["failing_main_points_total"], 0)
        self.assertEqual(col["sampled_last_resolving_age_ns"], 12000)
        self.assertIsNone(col["sampled_first_failing_age_ns"])
        self.assertIsNone(col["design_revision"])
        self.assertIn("design_git_revision_unavailable_in_record", col["pin_flags"])
        self.assertEqual(col["untested_temps_c"], [-40])
        self.assertTrue(col["negative_control_detected_all_corners"])
        self.assertTrue(col["zero_hold_control_ok_all_corners"])
        lim12 = col["limiting_results"]["max_droop_and_min_pre_read_at_12us"]
        self.assertEqual(lim12["corner"], "sf/125C")
        self.assertAlmostEqual(lim12["pre_read_v"], 0.650516, places=6)

    def test_closed_loop_refresh_separates_normal_excess_and_read_vs_restore(self) -> None:
        cl = self.evidence["closed_loop_refresh"]
        self.assertEqual([v["variant"] for v in cl["normal_variants"]], ["d2500", "d5030", "d8000"])
        self.assertEqual([v["variant"] for v in cl["excess_dwell_control_variants"]], ["d60000"])

        d5030 = next(v for v in cl["normal_variants"] if v["variant"] == "d5030")
        d5030_main = next(k for k in d5030["by_kind"] if k["kind"] == "main")
        self.assertEqual(d5030_main["corners_all_reads_correct"], 9)
        self.assertEqual(d5030_main["corners_all_restored_095"], 9)
        self.assertEqual(len(d5030_main["failing_read_corners"]), 1)
        sf_fail = d5030_main["failing_read_corners"][0]
        self.assertEqual(sf_fail["corner"], "sf/125C")
        self.assertEqual(sf_fail["rows_with_wrong_read"], 6)
        self.assertTrue(all(cyc == 1 for cyc in sf_fail["first_failure_cycle_by_row"].values()))

        d5030_rtl = next(k for k in d5030["by_kind"] if k["kind"] == "control_rtl_unchanged")
        self.assertEqual(d5030_rtl["corners_all_reads_correct"], 10)
        self.assertEqual(d5030_rtl["corners_all_restored_095"], 0)
        self.assertEqual(d5030_rtl["corners_all_restored_090"], 5)

        d60000 = cl["excess_dwell_control_variants"][0]
        self.assertTrue(d60000["is_excess_dwell_control"])
        d60000_ctrl = d60000["by_kind"][0]
        self.assertEqual(d60000_ctrl["kind"], "control_excessive_dwell")
        self.assertEqual(d60000_ctrl["corners_all_reads_correct"], 5)
        self.assertEqual(len(d60000_ctrl["failing_read_corners"]), 5)

    def test_signoff_item8_unmet_and_gaps_documented(self) -> None:
        sc = self.evidence["signoff_context"]
        self.assertFalse(sc["manifest_has_8_analog"])
        self.assertFalse(sc["manifest_has_8_digital"])
        self.assertEqual(len(sc["item8_rows"]), 2)
        for row in sc["item8_rows"]:
            self.assertEqual(row["status"], "unmet")
            self.assertEqual(row["reason"], "no_evidence")
        gap_text = " ".join(g["summary"] for g in self.evidence["remaining_gaps"])
        for token in ("spec/macro-pass-conditions-PROPOSED.md", "#24", "#578", "#581"):
            self.assertIn(token, gap_text)
            self.assertIn(token, self.md_text)


class FixtureValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        _copy_fixed_inputs(REPO_ROOT, self.root)

    def test_baseline_fixture_validates(self) -> None:
        ev = reducer.build_evidence(self.root)
        self.assertEqual(ev["loaded_column"]["run_id"], reducer.AGED_READ_RUN_ID)

    def test_missing_member_names_exact_report_even_when_other_run_is_complete(self) -> None:
        results = self.root / reducer.BITCELL_RESULTS_DIR_REL
        for path in sorted(results.glob("klt_report_*.json")):
            with self.subTest(report=path.name):
                withheld = path.with_suffix(".withheld")
                path.rename(withheld)
                try:
                    with self.assertRaises(reducer.ValidationError) as ctx:
                        reducer._reduce_isolated_cell(self.root)
                    self.assertEqual(ctx.exception.input_path, path.relative_to(self.root).as_posix())
                finally:
                    withheld.rename(path)

    def test_delayed_november_reduction_requires_its_own_archive_run_id(self) -> None:
        csv_path = self.root / reducer.BITCELL_CSV_REL
        replay_ts = "2026-12-20T00:00:00+00:00"
        with csv_path.open(newline="") as fh:
            reader = csv.DictReader(fh)
            replay = [row for row in reader if row["timestamp_utc"] == "2026-11-02T18:46:05+00:00"]
        self.assertEqual(len(replay), 30)
        with csv_path.open("a", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=replay[0].keys())
            writer.writerows(dict(row, timestamp_utc=replay_ts, repo_git_sha="abcd1234") for row in replay)

        with self.assertRaisesRegex(reducer.ValidationError, "no archive run ID") as ctx:
            reducer._reduce_isolated_cell(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.BITCELL_CSV_REL)
        with patch.dict(reducer.BITCELL_REPORT_RUNS, {(replay_ts, "abcd1234"): "20261102T1845Z"}):
            iso = reducer._reduce_isolated_cell(self.root)
        group = next(g for g in iso["run_groups"] if g["timestamp_utc"] == replay_ts)
        self.assertEqual(group["run_id"], "20261102T1845Z")
        self.assertEqual(group["pdk_stamp_comparison"], "mismatch")
        self.assertEqual(group["simulator_major"], "ngspice-46")
        self.assertEqual(iso["latest_run"]["run_id"], "20261219T1846Z")

    def test_missing_loaded_column_points_csv_fails_naming_input(self) -> None:
        target = self.root / reducer.AGED_READ_POINTS_REL
        target.unlink()
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_POINTS_REL)
        self.assertIn(reducer.AGED_READ_POINTS_REL, str(ctx.exception))

        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPTS_DIR / "build_item8_retention_table.py"),
                "--repo",
                str(self.root),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(reducer.AGED_READ_POINTS_REL, proc.stderr)

    def test_missing_loaded_column_summary_json_fails_naming_input(self) -> None:
        target = self.root / reducer.AGED_READ_SUMMARY_REL
        target.unlink()
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_SUMMARY_REL)
        self.assertIn(reducer.AGED_READ_SUMMARY_REL, str(ctx.exception))

    def test_missing_closed_loop_control_summary_fails_naming_input(self) -> None:
        rel = f"sim/closed-loop-refresh/results/closed_loop_summary_d60000_{reducer.CLOSED_LOOP_RUN_ID}.json"
        (self.root / rel).unlink()
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, rel)
        self.assertIn(rel, str(ctx.exception))

    def test_substituting_cell_csv_for_loaded_column_points_fails_naming_input(self) -> None:
        shutil.copy2(
            self.root / reducer.BITCELL_CSV_REL,
            self.root / reducer.AGED_READ_POINTS_REL,
        )
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_POINTS_REL)
        self.assertIn("source-type mismatch", str(ctx.exception))
        self.assertIn("t_ret_tran_s", str(ctx.exception))

        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPTS_DIR / "build_item8_retention_table.py"),
                "--repo",
                str(self.root),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(reducer.AGED_READ_POINTS_REL, proc.stderr)

    def test_substituting_cell_csv_for_closed_loop_points_fails_naming_input(self) -> None:
        rel = f"sim/closed-loop-refresh/results/closed_loop_points_d5030_{reducer.CLOSED_LOOP_RUN_ID}.csv"
        shutil.copy2(self.root / reducer.BITCELL_CSV_REL, self.root / rel)
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, rel)
        self.assertIn("source-type mismatch", str(ctx.exception))

    def test_substituting_cell_klt_report_at_loaded_column_report_path_fails(self) -> None:
        cell_rep = self.root / reducer.BITCELL_RESULTS_DIR_REL / "klt_report_hold_d1_tt_t125_20261102T1845Z.json"
        shutil.copy2(cell_rep, self.root / reducer.AGED_READ_REPORT_REL)
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_REPORT_REL)
        self.assertIn("aged_read.spice", str(ctx.exception))

    def test_tampered_loaded_column_provenance_digest_fails(self) -> None:
        sum_path = self.root / reducer.AGED_READ_SUMMARY_REL
        data = json.loads(sum_path.read_text(encoding="utf-8"))
        data["netlist_sha256"] = "0" * 64
        sum_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_SUMMARY_REL)
        self.assertIn("netlist_sha256", str(ctx.exception))

    def test_tampered_loaded_column_points_disagreeing_with_summary_fails(self) -> None:
        pts_path = self.root / reducer.AGED_READ_POINTS_REL
        lines = pts_path.read_text(encoding="utf-8").splitlines()
        lines[1] = lines[1].replace(",True,True,True,True", ",True,False,True,False", 1)
        pts_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaises(reducer.ValidationError) as ctx:
            reducer.build_evidence(self.root)
        self.assertEqual(ctx.exception.input_path, reducer.AGED_READ_POINTS_REL)
        self.assertIn("failing point counts", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
