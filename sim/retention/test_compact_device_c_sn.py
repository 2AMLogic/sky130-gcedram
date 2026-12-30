#!/usr/bin/env python3
"""Stdlib-only checks for sim/retention/compact_device_c_sn.py (issue #208). No ngspice, PDK or klt.

Also covers issue #471: the shared CA.retention_s / CA.check_doc delegation and the
single read of the v2 extraction (load_v2_spec).

Run: python3 -I sim/retention/test_compact_device_c_sn.py
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import compact_device_c_sn as M  # noqa: E402
import compact_parasitics as CP  # noqa: E402


def synth_times(c_ff: float, i_a: float) -> list[float]:
    """Crossing times of a LINEAR capacitor discharged by a constant current from 1.1 V (+ a fixed 1 ns lead)."""
    return [1e-9 + (M.LEVELS_V[0] - v) * c_ff * 1e-15 / i_a for v in M.LEVELS_V]


class Reducer(unittest.TestCase):
    def test_known_capacitor_recovered(self):
        for c in (0.3, 1.0, 2.5):
            t = synth_times(c, M.I_TEST_A)
            self.assertAlmostEqual(M.c_window_ff(t, M.I_TEST_A), c, places=9)
            for step in M.c_steps_ff(t, M.I_TEST_A):
                self.assertAlmostEqual(step, c, places=9)

    def test_nonlinear_window_is_charge_average(self):
        # C = 0.5 fF above 0.55 V, 1.0 fF below: the window value is the charge-weighted mean, 0.75 fF
        q = [0.0]
        for v0, v1 in zip(M.LEVELS_V, M.LEVELS_V[1:]):
            q.append(q[-1] + (v0 - v1) * (0.5 if v0 > 0.55 else 1.0) * 1e-15)
        t = [x / M.I_TEST_A for x in q]
        self.assertAlmostEqual(M.c_window_ff([x + 1e-9 for x in t], M.I_TEST_A), 0.5 * 5 / 9 + 1.0 * 4 / 9, places=6)

    def test_limiting_corner_follows_the_shortest_lower_estimate(self):
        report = sorted((HERE / "results").glob(f"{M.RESULT_PREFIX}*.json"))[-1]
        rows = json.loads(report.read_text())["points"]
        row = next(r for r in rows if (r["corner"], r["temp_c"]) == ("tt", 27))
        row["p_retention_us"] = min(r["p_retention_us"] for r in rows) / 2
        worst = M.verdicts(rows)["worst_case"]
        self.assertEqual((worst["corner"], worst["temp_c"], worst["p_retention_us"]),
                         ("tt", 27, row["p_retention_us"]))

    def test_retention_formula(self):
        self.assertAlmostEqual(M.retention_us(0.317, 1.0595e-10) * 1.0, 0.317e-15 * 0.9 / 1.0595e-10 * 1e6, places=9)

    def test_retention_rejects_nonpositive_inputs(self):
        # issue #471: delegates to CA.retention_s, so a non-positive C_SN or leakage
        # fails closed instead of dividing by zero or returning a negative time
        for c_ff, i_leak in ((0.317, 0.0), (0.317, -1e-10), (0.0, 1e-10), (-1.0, 1e-10)):
            with self.subTest(c_ff=c_ff, i_leak=i_leak), self.assertRaises(M.CA.ComparisonError):
                M.retention_us(c_ff, i_leak)


class V2Spec(unittest.TestCase):
    """load_v2_spec() (issue #471): the v2 extraction is read and reduced ONCE for the deck,
    the request and the result, replacing three independent reads."""

    def test_spec_matches_the_per_function_readers(self):
        ext = json.loads(M.V2_EXTRACT.read_text())
        spec = M.load_v2_spec()
        self.assertEqual(spec["poly"], M.storage(ext))
        self.assertEqual(spec["limiting"], M.limiting_node(ext))
        self.assertEqual(spec["nodes"], sorted(spec["poly"], key=lambda n: int(re.sub(r"\D", "", n))))
        self.assertEqual([i["node"] for i in spec["insts"] if i["variant"] == "a" and i["id"] != "rate"], spec["nodes"])
        self.assertEqual(spec["insts"], M.instances(spec["nodes"], spec["limiting"]))
        rate = next(i for i in spec["insts"] if i["id"] == "rate")
        self.assertEqual((rate["variant"], rate["node"], rate["i_a"]), ("a", spec["limiting"], M.I_RATE_A))

    def test_spec_reads_the_extraction_once(self):
        with mock.patch.object(json, "loads", wraps=json.loads) as loads, \
                mock.patch.object(CP, "sn_entries", wraps=CP.sn_entries) as sn_entries:
            M.load_v2_spec()
        self.assertEqual((loads.call_count, sn_entries.call_count), (1, 1))

    def test_renderers_reuse_a_given_spec_without_reading_again(self):
        spec = M.load_v2_spec()
        with mock.patch.object(M, "load_v2_spec") as loader:
            deck = M.render_deck(spec=spec)
            request = M.render_request(spec=spec)
        loader.assert_not_called()
        self.assertEqual(deck, M.DECK_PATH.read_text())
        self.assertEqual(request, M.REQUEST_PATH.read_text())

    def test_check_generated_reads_the_extraction_once(self):
        with redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(M, "load_v2_spec", wraps=M.load_v2_spec) as spec, \
                mock.patch.object(CP, "sn_entries", wraps=CP.sn_entries) as sn_entries:
            self.assertEqual(M.check_generated(), 0)
        self.assertEqual((spec.call_count, sn_entries.call_count), (1, 1))
        self.assertIn("OK: committed deck/request match the extraction", out.getvalue())

    def test_build_result_reads_the_extraction_once(self):
        latest = sorted((HERE / "results").glob(f"{M.RESULT_PREFIX}*.json"))[-1]
        committed = json.loads(latest.read_text())
        report = REPO / committed["inputs"]["report"]
        data = M.load_json(report)
        with mock.patch.object(M, "load_v2_spec", wraps=M.load_v2_spec) as spec, \
                mock.patch.object(CP, "sn_entries", wraps=CP.sn_entries) as sn_entries, \
                mock.patch.object(json, "loads", wraps=json.loads) as loads:
            doc = M.build_result(report, data, REPO / committed["inputs"]["leakage_points"])
        self.assertEqual((spec.call_count, sn_entries.call_count), (1, 1))
        self.assertLessEqual(loads.call_count, 3)  # the extraction, the wiring baseline, the roundtrip in check_doc
        self.assertEqual(json.loads(json.dumps(doc)), committed)


class CheckCli(unittest.TestCase):
    """cmd_check delegates to CA.check_doc with no volatile keys (issue #471)."""

    def test_drift_is_reported(self):
        latest = sorted((HERE / "results").glob(f"{M.RESULT_PREFIX}*.json"))[-1]
        bad = copy.deepcopy(json.loads(latest.read_text()))
        bad["n_points"] += 1
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text(json.dumps(bad))
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(M.cmd_check(p), 1)
        self.assertIn(f"DRIFT: {p} does not match a recomputation from the committed inputs", err.getvalue())


class ReduceCli(unittest.TestCase):
    """issue #500: `reduce` reads a `.json.gz` report -- the `.stem` run-id parse left `.json` in the output name and
    the plain-text read could not decompress it."""

    def test_gzipped_report_reduces_to_the_committed_result(self):
        committed = json.loads(sorted((HERE / "results").glob(f"{M.RESULT_PREFIX}*.json"))[-1].read_text())
        report = REPO / committed["inputs"]["report"]
        run = M.report_run_id(report)
        with tempfile.TemporaryDirectory() as d:
            gz = Path(d) / f"klt_report_{run}.json.gz"
            gz_bytes = gzip.compress(json.dumps(M.load_json(report)).encode())
            gz.write_bytes(gz_bytes)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(M.cmd_reduce(gz, REPO / committed["inputs"]["leakage_points"]), 0)
            out = Path(d) / f"{M.RESULT_PREFIX}{run}.json"
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), [out.name, gz.name])
            doc = json.loads(out.read_text())
            expected = copy.deepcopy(committed)
            expected["inputs"]["report"] = M.CA.rel(gz)
            expected["inputs"]["report_sha256"] = "sha256:" + hashlib.sha256(gz_bytes).hexdigest()
            self.assertEqual(doc, expected)


class Generated(unittest.TestCase):
    def test_committed_deck_and_request_not_stale(self):
        self.assertEqual(M.check_generated(), 0)

    def test_request_covers_15_pvt_points_and_every_instance_level(self):
        req = json.loads(M.REQUEST_PATH.read_text())
        self.assertEqual(len(req["corners"]["process"]) * len(req["corners"]["temperature_c"]), 15)
        self.assertEqual(req["backend"], "batch")
        names = {m["name"] for m in req["measurements"]}
        self.assertEqual(len(names), 50 * len(M.LEVELS_V))   # 16 nodes x 3 variants + rate + ctl
        self.assertIn(M.meas_name("ctl", 1.0), names)

    def test_poly_variant_removes_exactly_the_poly_term_of_the_probed_node(self):
        deck = M.DECK_PATH.read_text()
        poly = M.storage(json.loads(M.V2_EXTRACT.read_text()))
        node = M.limiting_node(json.loads(M.V2_EXTRACT.read_text()))
        arr = M.parse_v2()
        full = next(f for nm, n1, n2, f in arr["cap"] if (n1, n2) == (node, "vsubs"))
        tag = f"c_{M.short(node)[1:]}_p_{M.short(node)}"
        line = next(ln for ln in deck.splitlines() if ln.startswith(tag + " "))
        self.assertAlmostEqual(float(line.split()[-1]), full - poly[node] * 1e-15, delta=1e-20)


class ParseV2(unittest.TestCase):
    """parse_v2() delegates to WD.parse_array; malformed-input RuntimeError surfaces as DeviceCError."""

    def _parse_text(self, text: str) -> dict:
        """Run M.parse_v2() against `text` written to a temp extracted-netlist file."""
        with tempfile.NamedTemporaryFile("w", suffix=".spice", delete=False) as f:
            f.write(text)
            path = Path(f.name)
        saved = M.V2_NETLIST
        M.V2_NETLIST = path
        try:
            return M.parse_v2()
        finally:
            M.V2_NETLIST = saved
            path.unlink()

    def test_unexpected_element_raises_device_c_error(self):
        with self.assertRaises(M.DeviceCError):
            self._parse_text(".subckt arr\nxagg a b c\n.ends\n")

    def test_unexpected_model_raises_device_c_error(self):
        with self.assertRaises(M.DeviceCError):
            self._parse_text(".subckt arr\nm1 d g s b pfet w=1u l=1u\n.ends\n")

    def test_wrong_device_count_raises_device_c_error(self):
        with self.assertRaises(M.DeviceCError):
            self._parse_text(".subckt arr\nm1 d g s b nfet w=1u l=1u\n.ends\n")

    def test_valid_v2_deck_parses_with_expected_counts(self):
        arr = M.parse_v2()
        self.assertEqual(len(arr["mos"]), 32)
        self.assertIn("res", arr)
        self.assertIn("cap", arr)


class Committed(unittest.TestCase):
    def test_committed_results_reproduce_and_pass_their_controls(self):
        files = sorted((HERE / "results").glob(f"{M.RESULT_PREFIX}*.json"))
        self.assertTrue(files)
        for f in files:
            self.assertEqual(M.cmd_check(f), 0, f)
            d = json.loads(f.read_text())
            self.assertTrue(d["checks"]["control_ok"] and d["checks"]["rate_check_ok"])
            self.assertEqual(d["n_points"], 15)


if __name__ == "__main__":
    unittest.main()
