#!/usr/bin/env python3
"""Stdlib-only checks for sim/retention/compare_array_c_sn.py (issue #89).
No ngspice, PDK or klt. Also covers the shared helpers the three retention
comparison scripts reuse (issue #471): single-cell/baseline loading, the
append-only --check / --write CLI, and parse-once behaviour.

Run: python3 -I sim/retention/test_compare_array_c_sn.py
"""
from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare_array_c_sn as C  # noqa: E402
import compare_compact_c_sn as CC  # noqa: E402
import compact_parasitics as CP  # noqa: E402
import derive_retention as DR  # noqa: E402

RESULTS = HERE / "results"


def committed_comparisons() -> list[Path]:
    return sorted(RESULTS.glob(f"{C.OUTPUT_PREFIX}*.json"))


def net(name, ground, coupled=(), **extra):
    return {"net": name, "capacitance_ff": ground,
            "coupled": [{"net": n, "capacitance_ff": c} for n, c in coupled], **extra}


def synth_report(nets, devices=None):
    return {"top": "synth", "provenance": {"klt_version": "test", "input": {"content_hash": "sha256:synth"}},
            "devices": devices or [], "parasitics": {"nets": nets}}


class Tmp(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.dir = Path(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def write(self, name, obj):
        p = self.dir / name
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj))
        return p


class NodeCapacitance(Tmp):
    def test_ground_plus_multiple_couplings(self):
        p = self.write("r.json", synth_report([net("sn_0_0", 0.4, [("bl_0", 0.01), ("rwl_0", 0.02), ("wl_0", 0.03)])]))
        data = C.load_report(p)
        node = C.node_capacitance(p, data, "sn_0_0")
        self.assertAlmostEqual(node["ground_ff"], 0.4)
        self.assertAlmostEqual(node["coupling_ff"], 0.06)
        self.assertAlmostEqual(node["total_ff"], 0.46)
        # identical to the default retention reader
        total, _ = DR.load_extracted_c_sn(p, "sn_0_0")
        self.assertAlmostEqual(node["total_ff"], total, places=9)
        self.assertEqual(list(node["coupled_ff"]), ["bl_0", "rwl_0", "wl_0"])

    def test_no_coupling(self):
        p = self.write("r.json", synth_report([net("sn_0_0", 0.5)]))
        self.assertAlmostEqual(C.node_capacitance(p, C.load_report(p), "sn_0_0")["total_ff"], 0.5)

    def test_missing_report(self):
        with self.assertRaises(C.ComparisonError):
            C.load_report(self.dir / "absent.json")

    def test_invalid_json(self):
        with self.assertRaises(C.ComparisonError):
            C.load_report(self.write("bad.json", "{not json"))

    def test_missing_parasitics_block(self):
        with self.assertRaises(C.ComparisonError):
            C.load_report(self.write("np.json", {"provenance": {}}))

    def test_missing_net(self):
        p = self.write("r.json", synth_report([net("sn_0_0", 0.5)]))
        with self.assertRaises(C.ComparisonError):
            C.node_capacitance(p, C.load_report(p), "sn_9_9")

    def test_duplicate_net(self):
        p = self.write("r.json", synth_report([net("sn_0_0", 0.5), net("sn_0_0", 0.6)]))
        with self.assertRaises(C.ComparisonError):
            C.node_capacitance(p, C.load_report(p), "sn_0_0")

    def test_invalid_and_nonpositive_capacitance(self):
        bad = [
            [net("sn_0_0", 0.0)],
            [net("sn_0_0", -0.1)],
            [net("sn_0_0", "abc")],
            [net("sn_0_0", None)],
            [net("sn_0_0", float("nan"))],
            [net("sn_0_0", True)],
            [net("sn_0_0", 0.4, [("bl_0", -0.01)])],
            [net("sn_0_0", 0.4, [("bl_0", "x")])],
            [net("sn_0_0", 0.4, [(None, 0.01)])],
            [{"net": "sn_0_0", "coupled": []}],
        ]
        for nets in bad:
            with self.subTest(nets=nets):
                p = self.write("r.json", synth_report(nets))
                with self.assertRaises(C.ComparisonError):
                    C.node_capacitance(p, C.load_report(p), "sn_0_0")

    def test_zero_coupling_is_allowed(self):
        p = self.write("r.json", synth_report([net("sn_0_0", 0.4, [("bl_0", 0.0)])]))
        self.assertAlmostEqual(C.node_capacitance(p, C.load_report(p), "sn_0_0")["total_ff"], 0.4)


class Reduction(Tmp):
    def grid(self, totals):
        nets = [net(f"sn_{r}_{c}", t) for (r, c), t in totals.items()]
        nets.append(net("bl_0", 9.0))  # non-storage nets are ignored
        return self.write("a.json", synth_report(nets))

    def test_all_nodes_and_minimum(self):
        totals = {(0, 0): 0.50, (0, 1): 0.48, (1, 0): 0.47, (1, 1): 0.52, (10, 2): 0.49}
        _, nodes = C.reduce_array(self.grid(totals))
        self.assertEqual([n["net"] for n in nodes], ["sn_0_0", "sn_0_1", "sn_1_0", "sn_1_1", "sn_10_2"])
        d = C.distribution(nodes)
        self.assertEqual(d["node_count"], 5)
        self.assertEqual(d["limiting_node"], "sn_1_0")
        self.assertEqual(d["max_node"], "sn_1_1")
        self.assertAlmostEqual(d["total_ff"]["min"], 0.47)

    def test_deterministic_ties(self):
        totals = {(2, 1): 0.47, (0, 3): 0.47, (1, 0): 0.47, (0, 0): 0.6, (3, 3): 0.6}
        _, nodes = C.reduce_array(self.grid(totals))
        for order in (nodes, list(reversed(nodes))):
            d = C.distribution(order)
            self.assertEqual(d["limiting_node"], "sn_0_3")
            self.assertEqual(d["nodes_tied_at_minimum"], ["sn_0_3", "sn_1_0", "sn_2_1"])
            self.assertEqual(d["max_node"], "sn_0_0")
            self.assertEqual(d["nodes_tied_at_maximum"], ["sn_0_0", "sn_3_3"])

    def test_tie_within_rounding(self):
        # 0.1 + 0.2 != 0.3 in binary; equal reported values must still tie
        p = self.write("a.json", synth_report([net("sn_1_0", 0.1, [("x", 0.2)]), net("sn_0_1", 0.3)]))
        _, nodes = C.reduce_array(p)
        self.assertEqual(C.distribution(nodes)["nodes_tied_at_minimum"], ["sn_0_1", "sn_1_0"])

    def test_report_parsed_once_for_all_nodes(self):
        # issue #471: the default reader is handed the parsed report, so the
        # file is not re-read and re-parsed once per storage node
        p = self.grid({(r, c): 0.5 for r in range(4) for c in range(4)})
        with mock.patch.object(json, "loads", wraps=json.loads) as loads:
            _, nodes = C.reduce_array(p)
        self.assertEqual(len(nodes), 16)
        self.assertEqual(loads.call_count, 1)

    def test_no_storage_nets(self):
        with self.assertRaises(C.ComparisonError):
            C.reduce_array(self.write("a.json", synth_report([net("bl_0", 1.0)])))

    def test_device_storage_net_missing_from_parasitics(self):
        devices = [{"nets": {"d": "sn_0_0", "g": "wl_0", "s": "bl_0"}, "params": {}},
                   {"nets": {"d": "sn_0_1", "g": "wl_0", "s": "bl_1"}, "params": {}}]
        p = self.write("a.json", synth_report([net("sn_0_0", 0.5)], devices))
        with self.assertRaises(C.ComparisonError):
            C.reduce_array(p)


class RetentionUnits(unittest.TestCase):
    def test_formula_units(self):
        # 1 fF * 1 V / 1 pA = 1e-3 s
        self.assertAlmostEqual(C.retention_s(1.0, 1.0, 1e-12), 1e-3)
        with self.assertRaises(C.ComparisonError):
            C.retention_s(0.0, 0.9, 1e-10)

    def test_sensitivity_ratio_scales_linearly(self):
        iso = {"leakage_ileak_a": 1e-10, "delta_v_sense_margin_v_ASSUMPTION": 0.9,
               "retention_time_s": C.retention_s(0.6, 0.9, 1e-10), "leakage_source_row": "x", "source": "x"}
        nodes = [{"net": "sn_0_0", "total_ff": 0.3, "ground_ff": 0.25, "coupling_ff": 0.05},
                 {"net": "sn_0_1", "total_ff": 0.45, "ground_ff": 0.4, "coupling_ff": 0.05}]
        s = C.sensitivity(0.6, iso, nodes, C.distribution(nodes))
        self.assertEqual(s["limiting_node"], "sn_0_0")
        self.assertAlmostEqual(s["at_limiting_node"]["ratio_c_array_over_c_single"], 0.5)
        self.assertAlmostEqual(s["at_limiting_node"]["relative_delta"], -0.5)
        self.assertAlmostEqual(s["at_limiting_node"]["retention_time_s"], iso["retention_time_s"] * 0.5, delta=1e-12)
        self.assertAlmostEqual(s["at_limiting_node"]["retention_time_us"], 2.7)
        self.assertAlmostEqual(s["at_max_node"]["ratio_c_array_over_c_single"], 0.75)

    def test_sensitivity_rejects_inconsistent_baseline(self):
        iso = {"leakage_ileak_a": 1e-10, "delta_v_sense_margin_v_ASSUMPTION": 0.9,
               "retention_time_s": 1.0, "leakage_source_row": "x", "source": "x"}
        nodes = [{"net": "sn_0_0", "total_ff": 0.3, "ground_ff": 0.3, "coupling_ff": 0.0}]
        with self.assertRaises(C.ComparisonError):
            C.sensitivity(0.6, iso, nodes, C.distribution(nodes))


class Baselines(Tmp):
    HEADER = ",".join(DR.CSV_FIELDS)

    def row(self, mf, c, t, notes=""):
        vals = ["2026-01-01T00:00:00+00:00", "abc", "2T-min", "2T", '"corner=sf,temp_c=125"', "1e-10",
                "dev", "0.42", "0.15", "4e-09", "3.9", "8.7", "0.55", mf, c, "0.9", t, notes]
        return ",".join(vals)

    def test_selects_ratified_and_matching_extracted(self):
        p = self.write("r.csv", "\n".join([
            self.HEADER,
            self.row("2.0", "1.1", "9.9e-06"),
            self.row("", "0.6", "5.4e-06", "hash sha256:other"),
            self.row("", "0.6", "5.4e-06", "hash sha256:want"),
        ]) + "\n")
        b = C.baseline_rows(p, 0.6, "sha256:want")
        self.assertEqual(b["ratified"][0], 2)
        self.assertEqual(b["isolated"][0], 4)

    def test_missing_rows_and_mismatch(self):
        p = self.write("r.csv", self.HEADER + "\n" + self.row("2.0", "1.1", "9.9e-06") + "\n")
        with self.assertRaises(C.ComparisonError):
            C.baseline_rows(p, 0.6, "sha256:want")
        p = self.write("r2.csv", self.HEADER + "\n" + self.row("", "0.6", "5e-06", "sha256:want") + "\n")
        with self.assertRaises(C.ComparisonError):
            C.baseline_rows(p, 0.6, "sha256:want")  # no ratified row
        p = self.write("r3.csv", "\n".join([self.HEADER, self.row("2.0", "1.1", "9.9e-06"),
                                            self.row("", "0.7", "5e-06", "sha256:want")]) + "\n")
        with self.assertRaises(C.ComparisonError):
            C.baseline_rows(p, 0.6, "sha256:want")  # C_SN disagrees with the report
        with self.assertRaises(C.ComparisonError):
            C.baseline_rows(self.dir / "absent.csv", 0.6, "x")

    def test_shared_loader_parses_the_single_report_once(self):
        # issue #471: the loader both comparison scripts share
        csv_path = self.write("r.csv", "\n".join([
            self.HEADER,
            self.row("2.0", "1.1", "9.9e-06"),
            self.row("", "0.6", "5.4e-06", "hash sha256:synth"),
        ]) + "\n")
        single = self.write("single.json", synth_report([net("sn", 0.5, [("bl", 0.1)])]))
        with mock.patch.object(json, "loads", wraps=json.loads) as loads:
            sb = C.load_single_and_baselines(csv_path, {"extract_json": single, "net": "sn"})
        self.assertEqual(loads.call_count, 1)
        self.assertEqual(sb["single_path"], single)
        self.assertEqual(sb["single_net"], "sn")
        self.assertEqual(sb["single_data"]["top"], "synth")
        self.assertAlmostEqual(sb["single"]["total_ff"], 0.6)
        self.assertEqual(sb["single_prov"]["input_content_hash"], "sha256:synth")
        self.assertEqual((sb["base"]["ratified"][0], sb["base"]["isolated"][0]), (2, 3))
        self.assertEqual(sb["base"]["ratified"][2]["c_gate_read_transistor_ff"], "0.55")
        self.assertEqual([sb["ratified"]["source"], sb["isolated"]["source"]],
                         [f"{C.rel(csv_path)}:2", f"{C.rel(csv_path)}:3"])
        self.assertAlmostEqual(sb["isolated"]["retention_time_s"], 5.4e-06)
        with self.assertRaises(C.ComparisonError):
            C.load_single_and_baselines(csv_path, {"extract_json": single, "net": "sn_9_9"})


class CommittedInputs(unittest.TestCase):
    """Recompute from the committed reports: a snapshot of those inputs."""

    @classmethod
    def setUpClass(cls):
        cls.doc = C.build()

    def test_covers_all_sixteen_nodes(self):
        a = self.doc["array"]
        self.assertEqual(a["node_count"], 16)
        self.assertEqual(sorted(n["net"] for n in a["nodes"]),
                         sorted(f"sn_{r}_{c}" for r in range(4) for c in range(4)))

    def test_recorded_range_and_limiting_node(self):
        a = self.doc["array"]
        # klt 0.8.0 regeneration (issue #244); the 20261011 file records the pre-#244 layout
        self.assertAlmostEqual(a["total_ff"]["min"], 0.538402, places=6)
        self.assertAlmostEqual(a["total_ff"]["max"], 0.568080, places=6)
        self.assertEqual(a["limiting_node"], "sn_3_0")
        self.assertEqual(a["nodes_tied_at_minimum"], ["sn_3_0"])

    def test_matches_issue80_summary(self):
        summary = json.loads((C.REPO_ROOT / "layout" / "gain_cell_2t_array.parasitics.summary.json").read_text())
        cmp_ = summary["comparison"]["c_sn"]
        s = self.doc["retention"]["array_capacitance_only_sensitivity"]
        self.assertAlmostEqual(self.doc["single_cell"]["total_ff"], cmp_["single_cell_ff"], places=6)
        self.assertAlmostEqual(s["at_limiting_node"]["relative_delta"], cmp_["array_relative_delta_min"], places=6)
        self.assertAlmostEqual(s["at_max_node"]["relative_delta"], cmp_["array_relative_delta_max"], places=6)
        per_cell = summary["per_cell_sn"]
        for n in self.doc["array"]["nodes"]:
            self.assertAlmostEqual(n["total_ff"], per_cell[n["net"]]["total_ff"], places=6)

    def test_baselines_kept_distinct(self):
        r = self.doc["retention"]
        self.assertAlmostEqual(r["ratified_prelayout"]["retention_time_s"], 1.005989e-05)
        self.assertAlmostEqual(r["isolated_cell_extracted"]["retention_time_s"], 6.116519e-06)
        s = r["array_capacitance_only_sensitivity"]
        self.assertIn("CAPACITANCE-ONLY SENSITIVITY", s["label"])
        self.assertIn("not an array guarantee", s["label"])
        # ratio derived, then applied to the extracted (not the ratified) estimate
        ratio = s["at_limiting_node"]["ratio_c_array_over_c_single"]
        self.assertAlmostEqual(s["at_limiting_node"]["retention_time_s"],
                               r["isolated_cell_extracted"]["retention_time_s"] * ratio, delta=1e-11)

    def test_geometry_trace(self):
        g = self.doc["leakage_geometry_trace"]
        self.assertEqual(g["leakage_testbench"]["diffusion_geometry_passed"], [])
        self.assertEqual(g["schematic_netlist"]["XM_WR"], {"ad": 0.1218, "as": 0.1218, "pd": 1.42, "ps": 1.42})
        self.assertEqual(g["extracted_array"]["write_device_drain_on_sn"],
                         [{"ad": 0.1974, "as": 0.1974, "pd": 1.78, "ps": 1.78}])
        self.assertFalse(g["geometry_matched_leakage_evidence_committed"])

    def test_committed_comparison_reproduces(self):
        # Only the newest file reproduces from the current inputs; earlier files are
        # append-only history of superseded layouts (issue #244 regenerated the GDS).
        files = committed_comparisons()
        self.assertTrue(files, "no committed array_c_sn_comparison_*.json")
        f = files[-1]
        committed = json.loads(f.read_text())
        doc = C.build(retention_as_of=committed["generated_utc"])
        self.assertEqual(C.strip_volatile(committed), json.loads(json.dumps(C.strip_volatile(doc))))

    def test_check_cli(self):
        files = committed_comparisons()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(C.main(["--check", str(files[-1])]), 0)
        with tempfile.TemporaryDirectory() as d:
            bad = copy.deepcopy(json.loads(files[-1].read_text()))
            bad["array"]["limiting_node"] = "sn_0_0"
            p = Path(d) / "bad.json"
            p.write_text(json.dumps(bad))
            with redirect_stderr(io.StringIO()):
                self.assertEqual(C.main(["--check", str(p)]), 1)


class AppendOnlyCli(Tmp):
    """The shared --check / --write helpers (issue #471) behind the three comparison CLIs."""

    def doc(self):
        return {"generated_utc": "2026-11-01T00:00:00+00:00", "repo_git_sha": "abc", "value": 1}

    def test_check_ignores_volatile_keys(self):
        recomputed = {**self.doc(), "generated_utc": "2026-12-31T23:59:59+00:00", "repo_git_sha": "def"}
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(C.check_doc("f.json", self.doc(), recomputed), 0)
        self.assertIn("OK: f.json reproduces from the committed inputs", out.getvalue())

    def test_check_reports_drift(self):
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(C.check_doc("f.json", self.doc(), {**self.doc(), "value": 2}), 1)
        self.assertIn("DRIFT: f.json does not match a recomputation from the committed inputs", err.getvalue())

    def test_check_with_no_volatile_keys_compares_everything(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(C.check_doc("f.json", self.doc(), {**self.doc(), "repo_git_sha": "def"}, volatile_keys=()), 1)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(C.check_doc("f.json", self.doc(), self.doc(), volatile_keys=()), 0)

    def test_strip_volatile_keeps_its_default_keys(self):
        self.assertEqual(C.strip_volatile(self.doc()), {"value": 1})
        self.assertEqual(C.strip_volatile(self.doc(), ("value",)), {"generated_utc": "2026-11-01T00:00:00+00:00",
                                                                     "repo_git_sha": "abc"})

    def test_write_new_timestamped_file(self):
        doc = {"generated_utc": "2026-11-01T00:00:00+00:00", "value": 1}
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(C.write_timestamped(self.dir, "cmp_", doc), 0)
        out_path = self.dir / "cmp_20261101T000000Z.json"
        self.assertEqual(out_path.read_text(), json.dumps(doc, indent=1) + "\n")
        self.assertIn("wrote ", out.getvalue())

    def test_write_refuses_to_overwrite(self):
        doc = {"generated_utc": "2026-11-01T00:00:00+00:00", "value": 1}
        out_path = self.dir / "cmp_20261101T000000Z.json"
        out_path.write_text("ORIGINAL")
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(C.write_timestamped(self.dir, "cmp_", doc), 1)
        self.assertEqual(out_path.read_text(), "ORIGINAL")
        self.assertIn(f"ERROR: {out_path} exists; results are append-only", err.getvalue())


class CompactBuildParsesOnce(unittest.TestCase):
    """issue #471: compare_compact_c_sn.build() loads each JSON once and hands the parsed
    dict to node_table / the default reader (CA.load_report's validation included). Kept
    here because test_compare_compact_c_sn.py is reserved by #467."""

    def test_build_parses_each_json_once(self):
        latest = sorted(RESULTS.glob(f"{CC.OUTPUT_PREFIX}*.json"))[-1]
        committed = json.loads(latest.read_text())
        leak = CC.REPO_ROOT / committed["inputs"]["leakage_summary"]["path"]
        with mock.patch.object(json, "loads", wraps=json.loads) as loads, \
                mock.patch.object(CP, "sn_entries", wraps=CP.sn_entries) as sn_entries:
            doc = CC.build(leak, retention_as_of=committed["generated_utc"])
        self.assertEqual(loads.call_count, 5)  # leakage summary, single cell, three layouts
        self.assertEqual(sn_entries.call_count, 3)
        self.assertEqual(list(doc["layouts"]), ["uniform_grid", "compact_v2", "compact_v1"])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(C.check_doc(latest, committed, doc), 0)
        self.assertIn("reproduces from the committed inputs", out.getvalue())

    def test_node_table_validates_the_report(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "np.json"
            bad.write_text(json.dumps({"provenance": {}}))
            with self.assertRaises(C.ComparisonError):
                CC.node_table(bad)


class DefaultPathUntouched(unittest.TestCase):
    def test_default_source_is_isolated_cell(self):
        src = DR.EXTRACTED_C_SN_SOURCES["2T-min"]
        self.assertEqual(src["extract_json"].name, "gain_cell_2t.extract.parasitics.json")
        self.assertEqual(src["net"], "sn")
        total, _ = DR.load_extracted_c_sn(src["extract_json"], src["net"])
        self.assertAlmostEqual(total, 0.672741, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=1)
