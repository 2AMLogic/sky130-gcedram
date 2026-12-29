#!/usr/bin/env python3
"""Stdlib-only checks for sim/sense-opstart/ (issue #501). No ngspice, PDK or klt.

Run: python3 -I sim/sense-opstart/test_sense_opstart.py
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import analyze_sense_opstart as A  # noqa: E402  (also sets up the sim/ import paths)
import gen_sense_opstart as OG  # noqa: E402
import gen_sense_stage as G  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402
import _evidence_common as EC  # noqa: E402

RESULTS = HERE / "results"
STAGE_DECKS = [k for k, v in OG.DECKS.items() if v["kind"] == "stage"]


def report_path(deck_id: str) -> Path:
    hits = sorted(RESULTS.glob(f"klt_report_opstart_{deck_id}_*.json.gz"))
    return hits[0]


def load_report(deck_id: str) -> dict:
    return json.loads(gzip.decompress(report_path(deck_id).read_bytes()))


def summary(deck_id: str) -> dict:
    return json.loads(A.outputs(report_path(deck_id), deck_id, A.parse_report(report_path(deck_id))[1])[1].read_text())


def points(deck_id: str) -> list[dict]:
    p = A.outputs(report_path(deck_id), deck_id, A.parse_report(report_path(deck_id))[1])[0]
    with p.open(newline="") as fh:
        return list(csv.DictReader(fh))


def uic_summary(deck_id: str) -> dict:
    return json.loads((REPO / A.UIC_SUMMARIES[deck_id]).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def f(x: str) -> float:
    return float(x)


class Generated(unittest.TestCase):
    def test_committed_files_not_stale(self):
        for deck_id in OG.DECKS:
            deck, req = OG.paths(deck_id)
            net, req_text = OG.render(deck_id)
            self.assertEqual(net, deck.read_text(), f"run gen_sense_opstart.py ({deck_id})")
            self.assertEqual(req_text, req.read_text(), f"run gen_sense_opstart.py ({deck_id})")
            self.assertEqual(json.loads(req_text)["netlist"], deck.name)

    def test_circuit_body_is_the_uic_decks(self):
        """Only the start-up differs: comment lines aside, every deck is its committed ``uic`` deck."""
        for deck_id, d in OG.DECKS.items():
            op_deck, _ = OG.paths(deck_id)
            net = op_deck.read_text()
            self.assertEqual(OG.strip_comments(net), OG.strip_comments(d["uic_deck"].read_text()), deck_id)
            self.assertEqual(net.count("initial conditions"), 1, deck_id)
            self.assertIn(OG.OPSTART_IC_COMMENT, net)
            self.assertNotIn("tran uic", net)
            self.assertIn(d["uic_deck"].relative_to(REPO).as_posix(), net)
            self.assertIn("issue #501", net)

    def test_request_changes_only_the_startup_and_adds_vsn(self):
        for deck_id, d in OG.DECKS.items():
            op_req = json.loads(OG.paths(deck_id)[1].read_text())
            uic_req = json.loads(d["uic_request"].read_text())
            self.assertTrue(uic_req["analysis"]["args"].endswith(" uic"), deck_id)
            self.assertEqual(op_req["analysis"], {"kind": "tran", "args": uic_req["analysis"]["args"].removesuffix(" uic")})
            kept = [m for m in op_req["measurements"] if not m["name"].startswith("vsn_")]
            self.assertEqual(kept, uic_req["measurements"], deck_id)
            for k in uic_req.keys() - {"netlist", "analysis", "measurements"}:
                self.assertEqual(op_req.get(k), uic_req.get(k), f"{deck_id}.{k}")
            self.assertEqual(set(op_req) - set(uic_req), {"batch"})
            self.assertEqual(op_req["batch"], {"capacity_wait_s": OG.CAPACITY_WAIT_S})
            self.assertEqual(op_req["backend"], "batch")

    def test_vsn_cards_measure_the_selected_row_at_the_four_instants(self):
        for deck_id in OG.DECKS:
            req = json.loads(OG.paths(deck_id)[1].read_text())
            by_name = {m["name"]: m for m in req["measurements"]}
            insts = OG.instances(deck_id)
            want = [m for i in insts if OG.is_cell(i) for m in OG.vsn_meas(i["name"], OG.t_stop_s(deck_id))]
            got = [m for m in req["measurements"] if m["name"].startswith("vsn_")]
            self.assertEqual(got, want, deck_id)
            self.assertEqual(len(got), 4 * sum(OG.is_cell(i) for i in insts))
            instants = OG.vsn_instants_s(OG.t_stop_s(deck_id))
            for i in insts:
                n = i["name"]
                if not OG.is_cell(i):
                    self.assertFalse(any(k.startswith(f"vsn_{n}_") for k in by_name), n)
                    continue
                for tag, t in instants.items():
                    at = "0" if t == 0 else f"{t * 1e9:.6g}n"
                    self.assertEqual(by_name[f"vsn_{n}_{tag}"],
                                     {"name": f"vsn_{n}_{tag}", "unit": "V",
                                      "spice": f".meas tran vsn_{n}_{tag} FIND v(sn_{n}_0) AT={at}"})
            self.assertEqual(instants, {"t0": 0.0, "preread": G.T_READ_S - OG.VSN_PREREAD_LEAD_S,
                                        "sense": G.T_EN_S, "end": OG.t_stop_s(deck_id)})
            self.assertLess(instants["preread"], G.T_READ_S)
            self.assertGreater(instants["preread"], G.T_READ_S - G.T_PRE_GAP_S)

    def test_scope_is_the_uic_decks_scope(self):
        for deck_id in STAGE_DECKS:
            req = json.loads(OG.paths(deck_id)[1].read_text())
            self.assertEqual(req["corners"], {"process": G.PROCESS_CORNERS, "temperature_c": G.TEMPS_C})
            self.assertNotIn("monte_carlo", req)
            self.assertNotIn("exclude", req)
        cell = json.loads(OG.paths(OG.CELL)[1].read_text())
        self.assertEqual(cell["corners"], {"process": ["fs_mm"], "temperature_c": [27]})
        self.assertEqual(cell["monte_carlo"]["n"], M.MC_N_CELL)
        self.assertEqual(cell["monte_carlo"]["seed"], M.MC_SEED)
        self.assertEqual(cell["monte_carlo"]["vary"], "mismatch")

    def test_body_has_no_control_or_end_and_names_lowercase(self):
        for deck_id in OG.DECKS:
            deck, req = OG.paths(deck_id)
            for line in deck.read_text().splitlines():
                self.assertFalse(line.lower().startswith((".control", ".end")), line)
            for m in json.loads(req.read_text())["measurements"]:
                self.assertEqual(m["name"], m["name"].lower())


class Parsing(unittest.TestCase):
    def test_report_name_parses_deck_and_run_id(self):
        for deck_id in OG.DECKS:
            for name in (f"klt_report_opstart_{deck_id}_20261202T045915Z.json",
                         f"klt_report_opstart_{deck_id}_20261202T045915Z.json.gz"):
                self.assertEqual(A.parse_report(Path(name)), (deck_id, "20261202T045915Z"))
            with self.assertRaises(ValueError):
                A.parse_report(Path(f"klt_report_opstart_{deck_id}_run9.json"))
        for bad in ("klt_report_cell_20261202T045915Z.json", "klt_report_opstart_bogus_20261202T045915Z.json",
                    "klt_report_opstart_20261202T045915Z.json"):
            with self.assertRaises(ValueError, msg=bad):
                A.parse_report(Path(bad))


class Analysis(unittest.TestCase):
    def test_failed_report_produces_no_results(self):
        with tempfile.TemporaryDirectory() as td:
            for deck_id in ("default", "cell"):
                p = Path(td) / f"klt_report_opstart_{deck_id}_20261202T000000Z.json"
                p.write_text(json.dumps({"status": "error", "errored": 4, "corners": []}))
                self.assertEqual(A.main([str(p)]), 1)
            self.assertEqual(list(Path(td).glob("opstart_*")), [])

    def test_bad_report_name_produces_no_results(self):
        with tempfile.TemporaryDirectory() as td:
            for name in ("klt_report_opstart_bogus_20261202T000000Z.json", "klt_report_cell_20261202T000000Z.json"):
                p = Path(td) / name
                p.write_text(json.dumps(load_report("default")))
                self.assertEqual(A.main([str(p)]), 2)
            self.assertEqual(list(Path(td).glob("opstart_*")), [])

    def test_refuses_to_overwrite(self):
        for deck_id in OG.DECKS:
            self.assertEqual(A.main([str(report_path(deck_id))]), 2, deck_id)

    def test_unpinned_or_foreign_report_is_refused(self):
        base = load_report("default")
        variants = []
        r = json.loads(json.dumps(base))
        r["environment"]["remote"]["worker_environment"]["pdk_stamp_comparison"]["status"] = "not_comparable"
        variants.append(r)
        r = json.loads(json.dumps(base))
        r["environment"]["netlist_sha256"] = "0" * 64
        variants.append(r)
        r = json.loads(json.dumps(base))
        r["netlist"]["path"] = "sim/sense-stage/sense_stage.spice"
        variants.append(r)
        with tempfile.TemporaryDirectory() as td:
            for r in variants:
                p = Path(td) / "klt_report_opstart_default_20261202T000000Z.json"
                p.write_text(json.dumps(r))
                self.assertEqual(A.main([str(p)]), 1)
                self.assertEqual(list(Path(td).glob("opstart_*")), [])

    def test_cell_report_without_monte_carlo_is_refused(self):
        r = json.loads(json.dumps(load_report("cell")))
        for c in r["corners"]:
            c["monte_carlo"] = None
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "klt_report_opstart_cell_20261202T000000Z.json"
            p.write_text(json.dumps(r))
            self.assertEqual(A.main([str(p)]), 1)

    def test_committed_summaries_reproduce_from_committed_reports(self):
        # Committed pre-ratification runs replay under the status they were emitted with.
        with unittest.mock.patch.object(A, "PROPOSED_RANGE_STATUS", EC.HISTORICAL_PROPOSED_RANGE_STATUS), \
                unittest.mock.patch.object(A, "PROPOSED_RANGE_SCOPE", EC.HISTORICAL_PROPOSED_RANGE_SCOPE):
            for deck_id in OG.DECKS:
                src = report_path(deck_id)
                pts, summ = A.outputs(src, deck_id, A.parse_report(src)[1])
                with tempfile.TemporaryDirectory() as td:
                    (Path(td) / src.name).write_bytes(src.read_bytes())
                    self.assertEqual(A.main([str(Path(td) / src.name)]), 0, deck_id)
                    for p in (pts, summ):
                        self.assertEqual((Path(td) / p.name).read_text(), p.read_text(), f"{deck_id}: {p.name}")


class Results(unittest.TestCase):
    def test_every_deck_has_one_committed_run(self):
        for deck_id in OG.DECKS:
            hits = sorted(RESULTS.glob(f"klt_report_opstart_{deck_id}_*.json.gz"))
            self.assertEqual(len(hits), 1, deck_id)
            pts, summ = A.outputs(hits[0], deck_id, A.parse_report(hits[0])[1])
            self.assertTrue(pts.is_file() and summ.is_file(), deck_id)

    def test_summaries_ran_the_committed_decks_on_the_pinned_pdk(self):
        jobs = set()
        for deck_id in OG.DECKS:
            rep, s, d = load_report(deck_id), summary(deck_id), summary(deck_id)["deck"]
            self.assertEqual(rep["status"], "pass")
            self.assertEqual(rep["errored"], 0)
            self.assertEqual(A.worker_pdk_stamp_problems(rep), [], deck_id)
            self.assertEqual(rep["environment"]["engine_version"], "47")
            self.assertEqual(s["klt_status"], "pass")
            self.assertEqual(s["engine_version"], "47")
            self.assertEqual(s["startup"]["tran_args"], json.loads(OG.paths(deck_id)[1].read_text())["analysis"]["args"])
            self.assertNotIn("uic", s["startup"]["tran_args"])
            self.assertEqual(d["opstart_deck_sha256"], sha256(OG.paths(deck_id)[0]))
            self.assertEqual(d["opstart_deck_sha256"], s["netlist_sha256"])
            self.assertEqual(rep["environment"]["netlist_sha256"], s["netlist_sha256"])
            self.assertEqual(d["uic_deck_sha256"], sha256(OG.DECKS[deck_id]["uic_deck"]))
            self.assertEqual(d["uic_deck_sha256"], uic_summary(deck_id)["netlist_sha256"])
            self.assertEqual(d["uic_run_id"], uic_summary(deck_id)["run_id"])
            self.assertTrue(d["circuit_body_identical_modulo_comments"])
            self.assertEqual(A.deck_problems(rep, deck_id, uic_summary(deck_id)), [], deck_id)
            for k in ("spec_changed", "offset_yield_validated" if deck_id == OG.CELL else "mismatch_or_offset_yield_validated"):
                self.assertFalse(s["claims"][k], k)
            self.assertTrue(s["claims"]["stored_level_axis_is_preread"] and s["claims"]["uic_evidence_untouched"])
            self.assertEqual(s["status"], "PROPOSED_OPERATING_RANGE_NOT_RATIFIED")
            jobs.add(s["batch_job_id"])
        self.assertEqual(len(jobs), len(OG.DECKS))

    def test_scope_and_claims(self):
        for deck_id in STAGE_DECKS:
            s = summary(deck_id)
            self.assertEqual({(c["corner"], c["temp_c"]) for c in s["corners"]},
                             {(p, t) for p in G.PROCESS_CORNERS for t in G.TEMPS_C})
            self.assertEqual(len(points(deck_id)), len(s["corners"]) * len(G.instances()))
            self.assertEqual(s["scope"], uic_summary(deck_id)["scope"])
        s = summary("cell")
        self.assertEqual([(c["corner"], c["temp_c"]) for c in s["corners"]], [("fs_mm", 27)])
        c = s["corners"][0]
        self.assertEqual(c["n_samples"], M.MC_N_CELL)
        self.assertEqual(c["distinct_seeds"], c["n_samples"])
        self.assertEqual(c["n_failed_samples"], 0)
        self.assertEqual(c["missing_values"], 0)
        self.assertEqual(len(points("cell")), M.MC_N_CELL * len(M.cell_instances()))
        self.assertEqual(s["monte_carlo"]["seed"], M.MC_SEED)
        self.assertEqual(s["scope"], uic_summary("cell")["scope"])

    def test_operating_point_holds_the_labelled_level_and_the_select_edge_disturbs_it_down(self):
        """The footing of the re-run, read from every committed cell instance of every deck:
        the operating point starts each storage node AT its labelled ``.ic`` level, it is still
        there before the select edge, and by the enable instant the select edge has pulled it
        DOWN -- the disturbance the ``uic`` start-up cancelled."""
        for deck_id in OG.DECKS:
            worst_preread = 0.0
            for r in points(deck_id):
                if r["vsn_t0_v"] == "":
                    self.assertIn(r["kind"], ("stage",))
                    continue
                label, t0, pre, sen = (f(r["sn_level_v"]), f(r["vsn_t0_v"]), f(r["vsn_preread_v"]), f(r["vsn_sense_v"]))
                self.assertEqual(t0, label, (deck_id, r["instance"]))
                worst_preread = max(worst_preread, abs(pre - label))
                self.assertLessEqual(sen, pre + 1e-6, (deck_id, r["instance"]))
                if r["kind"] == "cell1" and abs(label - 1.0) < 1e-9:
                    self.assertTrue(0.10 <= pre - sen <= 0.30, (deck_id, r["instance"], pre - sen))
            self.assertLess(worst_preread, 5e-3, deck_id)

    def test_stored_zero_negative_control_still_resolves_everywhere(self):
        for deck_id in STAGE_DECKS:
            for c in summary(deck_id)["corners"]:
                for e in c["end_to_end"].values():
                    self.assertTrue(e["stored0_all_resolve"], (deck_id, c["corner"], c["temp_c"]))
        self.assertTrue(summary("cell")["restatement"]["stored0_all_resolve"])

    def test_uic_values_quoted_are_the_committed_uic_summaries(self):
        for deck_id in STAGE_DECKS:
            old = {(c["corner"], c["temp_c"]): c for c in uic_summary(deck_id)["corners"]}
            for c in summary(deck_id)["corners"]:
                oc = old[(c["corner"], c["temp_c"])]
                self.assertEqual(c["uic_best_swept_reference"]["verdict"], oc["best_swept_reference"]["verdict"])
                for k, e in c["end_to_end"].items():
                    oe = oc["end_to_end"][k]
                    self.assertEqual(e["uic_run"]["sn1_min_resolvable_v"], oe["sn1_min_resolvable_upper_bound_v"])
                    self.assertEqual(e["uic_run"]["usable_dv_vs_vdd_half"], oe["usable_dv_vs_vdd_half"])
                    hi = e["sn1_min_resolvable_upper_bound_v"]
                    if hi is not None and oe["sn1_min_resolvable_upper_bound_v"] is not None:
                        self.assertEqual(e["uic_run"]["axis_shift_v"], round(hi - oe["sn1_min_resolvable_upper_bound_v"], 4))
        old = uic_summary("cell")["corners"][0]
        for k, e in summary("cell")["corners"][0]["per_reference"].items():
            self.assertEqual(e["uic_run"]["sn1_lowest_level_all_higher_zero_errors_v"],
                             old["per_reference"][k]["sn1_lowest_level_all_higher_zero_errors_v"])
            self.assertEqual(e["uic_run"]["usable_droop_v"], old["per_reference"][k]["usable_droop_v"])
            self.assertEqual(e["nominal_global_corner_min_resolvable_opstart_v"],
                             next(c for c in summary("default")["corners"] if (c["corner"], c["temp_c"]) == ("fs", 27))
                             ["end_to_end"][k]["sn1_min_resolvable_upper_bound_v"])

    def test_stage_only_points_still_resolve_and_floor_moves_only_slightly(self):
        """The ``st_*`` instances have no storage nodes; only their floating latch tail nodes see
        the start-up change, so every stage-only point must still resolve at both polarities and
        the sweep-bound floor must stay within 0.2 mV of the ``uic`` run's."""
        for deck_id in STAGE_DECKS:
            old = {(c["corner"], c["temp_c"]): c for c in uic_summary(deck_id)["corners"]}
            for c in summary(deck_id)["corners"]:
                oc = old[(c["corner"], c["temp_c"])]
                for p in ("minus", "plus"):
                    self.assertTrue(c[f"stage_all_{p}_points_resolve"], (deck_id, c["corner"], c["temp_c"], p))
                    self.assertLessEqual(abs(c[f"stage_min_resolved_abs_din_mv_{p}"] - oc[f"stage_min_resolved_abs_din_mv_{p}"]), 0.2)

    def test_restated_findings(self):
        """The headline restatements, pinned so a later re-run cannot move them silently."""
        s = summary("default")
        r = s["restatement"]
        self.assertEqual(r["corners_not_violated_at_best_reference"], {"uic": ["sf/125"], "opstart": []})
        self.assertEqual((r["axis_shift_v"]["min"], r["axis_shift_v"]["max"]), (0.1, 0.15))
        self.assertEqual(r["stored1_at_vdd_half_resolves"], {"uic": True, "opstart": False})
        fs27 = next(c for c in s["corners"] if (c["corner"], c["temp_c"]) == ("fs", 27))
        self.assertFalse(fs27["end_to_end"]["200mV"]["stored1_at_vdd_half_resolves"])
        self.assertEqual(fs27["end_to_end"]["200mV"]["sn1_min_resolvable_upper_bound_v"], 0.95)
        for deck_id in STAGE_DECKS[1:]:
            r = summary(deck_id)["restatement"]
            self.assertEqual(r["corners_not_violated_at_best_reference"], {"uic": ["sf/125"], "opstart": []})
            self.assertEqual(r["stored1_at_vdd_half_resolves"], {"uic": True, "opstart": True})
        ext = summary("crbl_ext4row_p244_l293")
        sf125 = next(c for c in ext["corners"] if (c["corner"], c["temp_c"]) == ("sf", 125))
        self.assertEqual(sf125["vdd_half_droop_reading"], {"uic": "met", "opstart": "violated", "changed": True})
        cell = summary("cell")
        r = cell["restatement"]
        self.assertEqual(r["lowest_zero_error_pre_read_level_v"], {"50mV": None, "100mV": None})
        self.assertEqual(r["uic_lowest_zero_error_level_v"], {"50mV": 0.85, "100mV": 0.95})
        for k, e in r["usable_droop_against_written_level_v"].items():
            self.assertIsNone(e["opstart"])
            self.assertTrue(e["status"].startswith("none_on_this_grid"))
        for k, e in cell["corners"][0]["per_reference"].items():
            self.assertEqual(e["sn1_highest_level_with_errors_v"], 1.0)
            self.assertEqual(e["p_resolves_at_top_level"], 159 / 160)
            self.assertEqual(e["uic_run"]["level_during_read_at_uic_limit_v"],
                             next(x for x in cell["corners"][0]["per_level"]
                                  if x["kind"] == "cell1" and f"{x['ref_offset_mv']}mV" == k
                                  and x["sn_level_v"] == e["uic_run"]["sn1_lowest_level_all_higher_zero_errors_v"])["vsn_sense_mean_v"])


if __name__ == "__main__":
    unittest.main()
