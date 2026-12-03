#!/usr/bin/env python3
"""Tests for the boosted write-wordline rail-cost probe and estimate (issue #534). Stdlib only.

Run: python3 -I sim/loaded-column/cold-read/rail-cost/test_rail_cost.py
"""
import copy
import csv
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(HERE))
import rail_cost as R  # noqa: E402

RUN = "20261203T124544Z"
RESULTS = HERE / "results"
REPORT = RESULTS / f"klt_report_rail_cost_{RUN}.json.gz"
FIGURES = RESULTS / f"rail_cost_figures_{RUN}.csv"
ESTIMATE = RESULTS / f"rail_cost_{RUN}.json"


def committed_figures():
    with FIGURES.open(newline="") as f:
        return list(csv.DictReader(f))


TEXT_FIELDS = ("process", "run_id", "job_id", "instance_type", "runner_klt_version",
               "pdk_open_pdks_commit", "ngspice_version", "netlist_sha256")


def numeric(rows):
    """The committed CSV rows as `figures()` typed them: floats, ints for ``temp_c``, None for a blank."""
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            if k in TEXT_FIELDS:
                d[k] = v
            elif k == "temp_c":
                d[k] = int(v)
            else:
                d[k] = None if v in ("", "None") else float(v)
        out.append(d)
    return out


class Deck(unittest.TestCase):
    def test_committed_deck_and_request_are_fresh(self):
        self.assertEqual(R.NETLIST.read_text(), R.build_netlist())
        self.assertEqual(R.REQUEST.read_text(), json.dumps(R.build_request(), indent=1) + "\n")
        request = json.loads(R.REQUEST.read_text())
        self.assertEqual(request["netlist"], R.NETLIST.name)
        self.assertEqual(request["corners"], {"process": ["ss", "tt"], "temperature_c": [-40, 27, 125]})
        self.assertEqual(len(request["exclude"]), 3)
        self.assertEqual(request["analysis"], {"kind": "tran", "args": "10p 20n 0 50p"})
        self.assertNotIn("uic", request["analysis"]["args"])
        self.assertNotIn("monte_carlo", request)

    def test_cards_come_from_the_committed_design(self):
        (wr_m, wr_p), _ = R.G.design_cell_cards()
        net = R.build_netlist()
        self.assertIn(f"XM_gwr0 0 g_gwr0 0 0 {wr_m} {wr_p}", net)
        self.assertIn(f"XM_gn1 0 g_gn1 0 0 {R.V2.device_card(wr_p, wr_m, 1.0)}", net)
        latch = R.parse_cards(R.G.LATCH_SPICE)
        self.assertIn(f"XM_p18 0 0 s_p18 s_p18 {R.V2.device_card(latch['MP1'][2], latch['MP1'][1], 1.0)}", net)
        self.assertIn("XM_p18 0 0 s_p18 s_p18 sky130_fd_pr__pfet_01v8 L=0.15 W=1 nf=1 ad=0.29 as=0.29", net)
        for line in net.splitlines():
            self.assertFalse(line.lower().startswith((".control", ".end", ".lib", ".temp", ".include")), line)
        self.assertTrue(all(line.startswith("*") for line in net.splitlines() if "uic" in line.lower()))

    def test_measurements_charge_ramp_and_bias_set(self):
        meas = R.measurements()
        names = [m["name"] for m in meas]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(meas), 3 * 4 + 6)
        for name in R.RAMPED:
            self.assertIn(f".meas tran {name}_t195 WHEN v(g_{name})={R.fmt_g6(R.V_HI_BOOST)} RISE=1",
                          [m["spice"] for m in meas])
            self.assertTrue(all(m["on_unreached"] == "null" for m in meas if m["name"].startswith(f"{name}_t")))
        self.assertIn(".meas tran p20_is FIND i(vs_p20) AT=1e-08", [m["spice"] for m in meas])
        self.assertEqual(sorted(R.BIASES), ["n18", "n20", "p18", "p20"])
        self.assertEqual(R.V_BOOST_V, 2.0)
        self.assertGreater(R.V_BOOST_V, R.V_MODEL_VALID_MAX_V)
        # each ramp carries its gate past 1.95 V with margin: its charge exceeds 1.1 x the
        # measured 0.05 -> 1.95 V charge of that device at the corner that needs the most
        for name in R.RAMPED:
            need = max(r[f"qgate_{name}_0to2p0_c"] for r in numeric(committed_figures()))
            self.assertGreater(R.I_GATE_A[name] * R.T_RAMP_S, 1.1 * need, name)


class Evidence(unittest.TestCase):
    def test_report_gates(self):
        for defect in ("hash", "corner", "status", "pdk", "engine"):
            with self.subTest(defect=defect):
                report = R.load_json(REPORT)
                env = report["environment"]
                worker = env["remote"]["worker_environment"]
                if defect == "hash":
                    report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
                elif defect == "corner":
                    report["corners"][0]["temperature_c"] = 27
                elif defect == "status":
                    report["corners"][0]["status"] = "fail"
                elif defect == "pdk":
                    worker["pdk_stamp_comparison"]["status"] = "mismatch"
                else:
                    env["engine_version"] = "46"
                with self.assertRaises(R.GateError):
                    R.validate_report(report)
        R.validate_report(R.load_json(REPORT))

    def test_committed_figures_reproduce_from_the_committed_report(self):
        report = R.load_json(REPORT)
        R.validate_report(report)
        rows = [R.figures(c) for c in report["corners"]]
        committed = numeric(committed_figures())
        self.assertEqual(len(rows), 3)
        for a, b in zip(rows, committed):
            self.assertTrue(set(a) <= set(b), "the CSV carries the figures plus the run's provenance")
            for k, v in a.items():
                if isinstance(v, str):
                    self.assertEqual(v, b[k], k)
                else:
                    self.assertAlmostEqual(v, b[k], delta=abs(b[k]) * 1e-9 + 1e-30, msg=k)
            self.assertEqual(b["run_id"], RUN)
            self.assertEqual(b["pdk_open_pdks_commit"], R.PDK_OPEN_PDKS_COMMIT)
            self.assertEqual(b["ngspice_version"], "ngspice-47")
            self.assertEqual(b["job_id"], "klt-sim-78886c395b3d")

    def test_gate_charge_and_current_figures_are_sane(self):
        for r in numeric(committed_figures()):
            self.assertGreater(r["qgate_gwr0_0to2p0_c"], r["qgate_gwr0_0to1p8_c"])
            self.assertGreater(r["qgate_gwr0_0to1p8_c"], 0.5e-15)
            self.assertLess(r["qgate_gwr1_0to1p8_c"], r["qgate_gwr0_0to1p8_c"], "'1'-write bias has less channel charge")
            self.assertGreater(r["qgate_gn1_0to1p8_c"], 2 * r["qgate_gwr0_0to1p8_c"])
            self.assertGreater(r["i_n20_a_per_um"], r["i_n18_a_per_um"])
            self.assertGreater(r["i_p20_a_per_um"], r["i_p18_a_per_um"])
            self.assertGreater(r["i_p18_a_per_um"], 0)
            self.assertLess(r["i_kn20_a_per_um"], r["i_n18_a_per_um"] * 1e-4)
            self.assertLess(r["i_kp20_a_per_um"], r["i_p20_a_per_um"] * 1e-3)
            self.assertGreater(r["vgmax_gwr0_v"], R.V_HI_BOOST)
        hot = {r["temp_c"]: r for r in numeric(committed_figures()) if r["process"] == "ss"}
        self.assertGreater(hot[125]["i_kp20_a_per_um"], 100 * hot[-40]["i_kp20_a_per_um"])

    def test_committed_estimate_reproduces_from_the_committed_figures(self):
        wire_ff, wire_src = R.wl_wire_ff_per_cell()
        estimate = R.estimate(numeric(committed_figures()), RUN, wire_ff, wire_src)
        self.assertEqual(estimate, json.loads(ESTIMATE.read_text()))
        self.assertAlmostEqual(wire_ff, 2.272714 / 4, places=6)

    def test_estimate_is_internally_consistent_and_labels_itself(self):
        e = json.loads(ESTIMATE.read_text())
        for rail in ("baseline", "boost"):
            r = e["rail"][rail]
            self.assertAlmostEqual(r["energy_per_write_j"], r["q_total_c"] * r["v_wl_v"], delta=1e-30)
            self.assertAlmostEqual(r["q_total_c"], r["q_gate_total_c"] + r["c_wire_total_f"] * r["v_wl_v"], delta=1e-25)
        w = e["wordline_drive"]
        self.assertAlmostEqual(w["rise_time_on_1p8_rail_s"], R.T_RISE_S, delta=R.T_RISE_S * 1e-6)
        self.assertLess(w["rise_time_same_geometry_on_2p0_rail_s"], w["rise_time_on_1p8_rail_s"])
        self.assertEqual(w["incremental_width_um"], 0.0)
        self.assertGreater(e["incremental_width_um_per_row"], 0)
        self.assertEqual(e["incremental_width_um_per_row"], 8.0 - 0.84)   # shifter floor minus the two 0.42 um pre-stage pulls
        self.assertEqual(e["status"], "ESTIMATE (ASSUMPTION-DRIVEN; no driver, shifter or pump circuit simulated)")
        self.assertEqual(e["claims"], {"spec_changed": False, "boost_adopted": False, "circuit_simulated": False})
        self.assertAlmostEqual(e["measured"]["c_mos_f_per_um2_from_gate_charge"],
                               e["measured"]["c_ox_f_per_um2_from_model_toxe"], delta=0.1e-14)
        sup = e["boosted_supply_per_macro"]
        self.assertEqual(sorted(sup["reservoir"]), ["ripple_100mv", "ripple_200mv", "ripple_50mv"])
        self.assertAlmostEqual(sup["reservoir"]["ripple_50mv"]["c_f"], 2 * sup["reservoir"]["ripple_100mv"]["c_f"], delta=1e-20)
        powers = e["power_increment_per_row"]
        self.assertLess(powers["refresh_only_per_row_hz"]["incremental_switching_w_from_1p8_supply"]["eta_80"],
                        powers["refresh_only_per_row_hz"]["incremental_switching_w_from_1p8_supply"]["eta_50"])
        self.assertAlmostEqual(powers["refresh_x10_per_row_hz"]["incremental_switching_w_from_1p8_supply"]["eta_80"],
                               10 * powers["refresh_only_per_row_hz"]["incremental_switching_w_from_1p8_supply"]["eta_80"],
                               delta=1e-18)
        per_bit = e["incremental_area_um2_per_bit_whole_macro"]
        self.assertGreater(per_bit["4x1024_compact_2t_cell"], per_bit["1024x1024_compact_2t_cell"])

    def test_estimate_refuses_a_missing_figure(self):
        rows = numeric(committed_figures())
        broken = copy.deepcopy(rows)
        for r in broken:
            if r["temp_c"] == -40:
                r["i_p20_a_per_um"] = None
        with self.assertRaisesRegex(R.GateError, "i_p20_a_per_um"):
            R.estimate(broken, RUN, *R.wl_wire_ff_per_cell())

    def test_reduce_refuses_to_overwrite(self):
        import argparse
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for name in (FIGURES.name, ESTIMATE.name):
                (Path(d) / name).write_text("x")
            saved = R.RESULTS
            R.RESULTS = Path(d)
            try:
                with self.assertRaisesRegex(R.GateError, "refusing to overwrite"):
                    R.cmd_reduce(argparse.Namespace(report=str(REPORT), run_id=RUN))
            finally:
                R.RESULTS = saved


if __name__ == "__main__":
    unittest.main()
