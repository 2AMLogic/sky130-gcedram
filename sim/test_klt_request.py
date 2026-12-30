#!/usr/bin/env python3
"""Unit tests for the shared klt sim request skeleton in klt_request.py
(issue #196). Run: python3 sim/test_klt_request.py"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -I` safe
import klt_request as K  # noqa: E402

CORNERS = {"process": ["tt"], "temperature_c": [25]}
MEAS = [{"name": "m", "unit": "V", "spice": ".meas tran m FIND v(a) AT=1n"}]


class BuildRequest(unittest.TestCase):
    def test_plain_key_order(self):
        r = K.build_request("a.spice", CORNERS, "10p 1n 0 50p uic", MEAS, 900)
        self.assertEqual(list(r), ["netlist", "engine", "backend", "models", "corners",
                                   "analysis", "measurements", "options"])
        self.assertEqual(r["analysis"], {"kind": "tran", "args": "10p 1n 0 50p uic"})
        self.assertEqual(r["options"], {"timeout_s": 900, "keep_artifacts": False, "waveforms": False})
        self.assertEqual(r["models"]["pdk"], "sky130A")

    def test_exclude_before_monte_carlo(self):
        ex = [{"process": "ss", "temperature_c": 125}]
        r = K.build_request("a.spice", CORNERS, "x", MEAS, 900, exclude=ex,
                            monte_carlo=K.mc_block(10, 7))
        self.assertEqual(list(r)[5:7], ["exclude", "monte_carlo"])
        self.assertEqual(r["monte_carlo"], {"n": 10, "seed": 7, "vary": "mismatch",
                                            "quantiles": [2.5, 50, 97.5]})

    def test_empty_exclude_omitted(self):
        r = K.build_request("a.spice", CORNERS, "x", MEAS, 900, exclude=[])
        self.assertNotIn("exclude", r)

    def test_kind_and_extra_options(self):
        r = K.build_request("a.spice", CORNERS, "v 0 1 1", MEAS, 600, kind="dc",
                            extra_options={"ngspice_init": ["set numdgt=12"]})
        self.assertEqual(r["analysis"]["kind"], "dc")
        self.assertEqual(list(r["options"]), ["timeout_s", "keep_artifacts", "waveforms", "ngspice_init"])

    def test_models_not_aliased(self):
        r = K.build_request("a.spice", CORNERS, "x", MEAS, 900)
        r["models"]["pdk"] = "other"
        self.assertEqual(K.MODELS["pdk"], "sky130A")
        json.dumps(r)


class FindAt(unittest.TestCase):
    """The single-point `.meas ... FIND v(node) AT=` dict (issue #493)."""

    def test_key_order_and_spice(self):
        m = K.find_at("wr_cell0", "sn_cell0_1", "2.5n")
        self.assertEqual(list(m), ["name", "unit", "spice"])
        self.assertEqual(m, {"name": "wr_cell0", "unit": "V",
                             "spice": ".meas tran wr_cell0 FIND v(sn_cell0_1) AT=2.5n"})

    def test_byte_identical_to_hand_written_literal(self):
        # the committed request*.json evidence is serialised from exactly this literal shape
        self.assertEqual(K.find_at("m", "a", "1n"), MEAS[0])
        self.assertEqual(K.find_at("m", "a", "1n"), json.loads(json.dumps(MEAS[0])))

    def test_time_is_preformatted_verbatim(self):
        # the helper never reformats: the caller's number format and unit suffix pass through
        for at in ("1.9n", "1.23457n", "1.23456789e-08", "0"):
            self.assertTrue(K.find_at("x", "n0", at)["spice"].endswith(f"AT={at}"))

    def test_unit_default_and_override(self):
        self.assertEqual(K.find_at("v", "a", "1n")["unit"], "V")
        self.assertEqual(K.find_at("v", "a", "1n", unit="A")["unit"], "A")

    def test_fresh_dict_per_call(self):
        a, b = K.find_at("x", "a", "1n"), K.find_at("x", "a", "1n")
        self.assertIsNot(a, b)
        a["unit"] = "mutated"
        self.assertEqual(b["unit"], "V")


if __name__ == "__main__":
    unittest.main()
