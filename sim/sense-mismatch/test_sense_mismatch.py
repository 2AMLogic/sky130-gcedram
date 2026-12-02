#!/usr/bin/env python3
"""Stdlib-only checks for sim/sense-mismatch/ (issue #81). No ngspice, PDK or klt.

Run: python3 -I sim/sense-mismatch/test_sense_mismatch.py
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_sense_mismatch as A  # noqa: E402
import build_yield_records as Y  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402

RESULTS = HERE / "results"
BASE_CORNERS = {"tt", "ss", "ff", "sf", "fs"}


def _analysed_reports() -> list[tuple[Path, str, str]]:
    """(report, run_id, output prefix) for every committed report that has a summary."""
    out = []
    for rep in sorted(RESULTS.glob("klt_report_*.json*")):
        stem = rep.name.removesuffix(".gz").removesuffix(".json")
        cell = stem.startswith("klt_report_cell_")
        rid = stem.split("klt_report_cell_" if cell else "klt_report_", 1)[1]
        prefix = "mismatch_cell" if cell else "mismatch"
        if (RESULTS / f"{prefix}_summary_{rid}.json").exists():
            out.append((rep, rid, prefix))
    return out


class Generated(unittest.TestCase):
    def test_committed_files_not_stale(self):
        for path, text in M.render().items():
            self.assertEqual(text, path.read_text(), f"{path.name}: run gen_sense_mismatch.py")

    def test_scope_is_inside_the_proposed_restricted_range(self):
        # spec/operating-range-decision-PROPOSED.md: 27 C and 125 C, VDD = 1.8 V; no -40 C, one supply
        doc = (M.G.REPO / "spec" / "operating-range-decision-PROPOSED.md").read_text()
        self.assertIn("**Proposed interval: junction temperature 27 C to 125 C at `VDD` = 1.8 V.**", doc)
        self.assertEqual(M.VDD_V, 1.8)
        self.assertEqual(M.STAGE_CORNERS, [("tt_mm", 27), ("fs_mm", 27), ("ss_mm", 125), ("sf_mm", 125)])
        self.assertEqual(M.CELL_CORNERS, [("fs_mm", 27)])
        for path, want in ((M.STAGE_REQUEST_PATH, M.STAGE_CORNERS), (M.CELL_REQUEST_PATH, M.CELL_CORNERS)):
            r = json.loads(path.read_text())
            self.assertNotIn("supply_v", r["corners"])
            self.assertTrue(set(r["corners"]["temperature_c"]) <= {27, 125})
            for p in r["corners"]["process"]:
                self.assertTrue(p.endswith("_mm") and p[:-3] in BASE_CORNERS, p)
            got = {(p, t) for p in r["corners"]["process"] for t in r["corners"]["temperature_c"]}
            got -= {(e["process"], e["temperature_c"]) for e in r.get("exclude", [])}
            self.assertEqual(got, set(want))
            self.assertEqual(r["backend"], "batch")

    def test_monte_carlo_recorded_in_request(self):
        for path, n in ((M.STAGE_REQUEST_PATH, M.MC_N_STAGE), (M.CELL_REQUEST_PATH, M.MC_N_CELL)):
            mc = json.loads(path.read_text())["monte_carlo"]
            self.assertEqual((mc["n"], mc["seed"], mc["vary"]), (n, M.MC_SEED, "mismatch"))

    def test_baseline_sense_stage_request_untouched(self):
        self.assertNotIn("monte_carlo", json.loads(M.G.REQUEST_PATH.read_text()))

    def test_latch_is_the_design_netlist_latch(self):
        # issue #293: the latch is emitted from design/sense_latch.spice via
        # parse_cards (full geometry, nrd/nrs/sa/sb/sd included), not retyped
        latch = M.parse_cards(M.G.REPO / "design" / "sense_latch.spice")
        net = M.STAGE_NETLIST_PATH.read_text()
        lmap = {"rbl": "rbl_sz000_0", "ref": "ref_sz000_0", "vn": "vn_sz000_0", "vp": "vp_sz000_0",
                "en": "en", "enb": "enb", "vdd": "vdd", "GND": "0", "0": "0"}
        nets, model, params = latch["MN1"]
        self.assertIn(f"XMN1_sz000_0 {' '.join(lmap[x] for x in nets)} {model} {params}", net)
        nets, model, params = latch["MP2"]
        self.assertIn(f"XMP2_sz000_0 {' '.join(lmap[x] for x in nets)} {model} {params}", net)
        self.assertNotIn("XMRD", net)               # stage-only deck has no cells

    def test_latch_carries_source_drain_parasitics(self):
        # issue #293 regression guard: every committed deck that emitters built
        # from design/sense_latch.spice must carry nrd/nrs/sa/sb/sd on every
        # latch device -- the truncated parameter list this issue fixed must
        # not come back. The four committed top-level decks, one per generator.
        decks = [
            M.STAGE_NETLIST_PATH, M.CELL_NETLIST_PATH, M.CENTRED_NETLIST_PATH,
            M.G.NETLIST_PATH, M.G.REPO / "sim" / "refresh-op" / "refresh_op.spice",
        ]
        for deck in decks:
            for line in deck.read_text().splitlines():
                if line.startswith(("XMN1_", "XMN2_", "XMP1_", "XMP2_", "XMNF_", "XMPH_")):
                    for tok in ("nrd=", "nrs=", "sa=", "sb=", "sd="):
                        self.assertIn(tok, line, f"{deck.name}: {line.split()[0]} missing {tok}")

    def test_cell_deck_inlines_design_cards(self):
        (wm, wp), (rm, rp) = M.G.design_cell_cards()
        net = M.CELL_NETLIST_PATH.read_text()
        self.assertIn(f"XMRD_c1_r100_0800_0_0 rbl_c1_r100_0800_0 sn_c1_r100_0800_0_0 rwl_sel 0 {rm} {rp}", net)
        self.assertIn(f"{wm} {wp}", net)
        self.assertNotIn(".include", net.replace("* ", ""))

    def test_body_has_no_control_or_end_and_names_lowercase(self):
        for path in (M.STAGE_NETLIST_PATH, M.CELL_NETLIST_PATH):
            for line in path.read_text().splitlines():
                self.assertFalse(line.lower().startswith((".control", ".end")), line)
        for path in (M.STAGE_REQUEST_PATH, M.CELL_REQUEST_PATH):
            names = [m["name"] for m in json.loads(path.read_text())["measurements"]]
            self.assertEqual(len(names), len(set(names)))
            self.assertTrue(all(n == n.lower() for n in names))

    def test_sweep_has_both_polarities(self):
        pos = sorted(d for d in M.D_MV if d > 0)
        self.assertEqual(pos, sorted(-d for d in M.D_MV if d < 0))
        self.assertIn(0, M.D_MV)


class Statistics(unittest.TestCase):
    def test_probit_recovers_known_offset_distribution(self):
        rng = random.Random(81)
        xs, ys = [], []
        for x in M.D_MV:
            for _ in range(200):
                xs.append(float(x))
                ys.append(1 if x - rng.gauss(4.0, 25.0) > 0 else 0)
        f = A.probit_fit(xs, ys)
        self.assertEqual(f["fit"], "ok")
        lo, hi = f["sigma_ci95_mv"]
        self.assertTrue(lo < 25.0 < hi, f)
        self.assertTrue(f["mu_ci95_mv"][0] < 4.0 < f["mu_ci95_mv"][1], f)

    def test_degenerate_data_is_not_fitted(self):
        self.assertEqual(A.probit_fit([1.0, 2.0, 3.0], [1, 1, 1])["fit"], "not_identifiable")

    def test_wilson_and_rule_of_three(self):
        lo, hi = A.wilson(0, 240)
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 0.02)
        self.assertAlmostEqual(A.rule_of_three_upper(240), 0.0124, places=3)


class Analysis(unittest.TestCase):
    def test_failed_report_produces_no_results(self):
        with tempfile.TemporaryDirectory() as td:
            for name, body in (("klt_report_X.json", {"status": "error", "errored": 4, "corners": []}),
                               ("klt_report_cell_Y.json", {"schema_version": 1, "error": {"message": "x"}})):
                p = Path(td) / name
                p.write_text(json.dumps(body))
                self.assertEqual(A.main([str(p)]), 1)
            self.assertEqual(list(Path(td).glob("mismatch_*")), [])

    def test_committed_summaries_reproduce_from_committed_reports(self):
        for rep, rid, prefix in _analysed_reports():
            with tempfile.TemporaryDirectory() as td:
                (Path(td) / rep.name).write_bytes(rep.read_bytes())
                self.assertEqual(A.main([str(Path(td) / rep.name)]), 0)
                for name in (f"{prefix}_summary_{rid}.json", f"{prefix}_points_{rid}.csv"):
                    self.assertEqual((Path(td) / name).read_text(), (RESULTS / name).read_text(), name)

    def test_refuses_to_overwrite(self):
        for rep, _rid, _prefix in _analysed_reports():
            self.assertEqual(A.main([str(rep)]), 2)

    def test_summary_scope_claims_and_failed_points_kept(self):
        for rep, rid, prefix in _analysed_reports():
            d = json.loads((RESULTS / f"{prefix}_summary_{rid}.json").read_text())
            want = M.STAGE_CORNERS if prefix == "mismatch" else M.CELL_CORNERS
            self.assertEqual([(c["corner"], c["temp_c"]) for c in d["corners"]], want)
            self.assertFalse(d["claims"]["offset_yield_validated"])
            self.assertFalse(d["claims"]["array_level_yield"])
            self.assertFalse(d["claims"]["spec_changed"])
            self.assertFalse(d["claims"]["read_device_spread_folded_into_latch_sigma"])
            self.assertEqual(d["status"], "PROPOSED_OPERATING_RANGE_NOT_RATIFIED")
            rows = list(csv.DictReader((RESULTS / f"{prefix}_points_{rid}.csv").open()))
            insts = M.stage_instances() if prefix == "mismatch" else M.cell_instances()
            raw = rep.read_bytes()
            report = json.loads(gzip.decompress(raw) if rep.name.endswith(".gz") else raw)
            # every sample of every corner is kept, failed ones included
            self.assertEqual(len(rows), len(report["corners"]) * len(insts))
            for c in d["corners"]:
                self.assertEqual(c["n_samples"], (M.MC_N_STAGE if prefix == "mismatch" else M.MC_N_CELL))
                self.assertEqual(c["distinct_seeds"], c["n_samples"])      # samples really differ
                if prefix == "mismatch":
                    self.assertGreater(c["control_replica_disagreements"], 0)  # mismatch really acts


class YieldEvidence(unittest.TestCase):
    """T1 item 6 / spec row 2e campaign artifacts (issue #384)."""

    def test_row2e_requests_recorded_and_in_scope(self):
        stage_req = json.loads(M.STAGE_REQUEST_PATH.read_text())
        for path, netlist in ((M.ROW2E_REQUEST_PATH, "sense_mismatch.spice"),
                              (M.CONTROL_REQUEST_PATH, "sense_mismatch_control.spice")):
            r = json.loads(path.read_text())
            self.assertEqual(r["netlist"], netlist)
            self.assertEqual(r["backend"], "batch")
            self.assertEqual((r["monte_carlo"]["n"], r["monte_carlo"]["seed"], r["monte_carlo"]["vary"]),
                             (M.ROW2E_MC_N, M.ROW2E_MC_SEED, "mismatch"))
            # same restricted corner set as the committed study (no supply axis)
            self.assertEqual(r["corners"]["process"], stage_req["corners"]["process"])
            self.assertEqual(r["corners"]["temperature_c"], stage_req["corners"]["temperature_c"])
            self.assertEqual(r["exclude"], stage_req["exclude"])
            # same measurement set as the study deck (nothing re-labelled)
            self.assertEqual([m["name"] for m in r["measurements"]],
                             [m["name"] for m in stage_req["measurements"]])

    def test_control_deck_differs_only_by_the_seeded_defect(self):
        stage = M.STAGE_NETLIST_PATH.read_text().splitlines()
        ctrl = M.CONTROL_NETLIST_PATH.read_text().splitlines()
        # every latch device card is byte-identical (the defect is stimulus-side only)
        self.assertEqual([l for l in ctrl if l.startswith("X")],
                         [l for l in stage if l.startswith("X")])
        ref = f"vref_{round(M.STAGE_DREF_V * 1000):03d}"
        self.assertIn(f"{ref} pref_{round(M.STAGE_DREF_V * 1000):03d} 0 dc 0.8 ", "\n".join(stage))
        self.assertIn(f"{ref} pref_{round(M.STAGE_DREF_V * 1000):03d} 0 dc 0.93 ",
                      "\n".join(ctrl))  # 0.8 + CONTROL_REF_OFFSET_V = 0.93
        self.assertEqual(round(0.8 + M.CONTROL_REF_OFFSET_V, 6), 0.93)
        # every instance's reference initial condition carries the same offset
        self.assertGreater("\n".join(ctrl).count(")=0.930000"), 100)
        self.assertNotIn(")=0.930000", "\n".join(stage))

    def test_yield_limits_row2e_shape(self):
        limits = json.loads((HERE / "yield_limits_row2e.json").read_text())
        self.assertEqual(sorted(limits["measurements"]),
                         sorted(f"dend_sp{M.ROW2E_MARGIN_D_MV:03d}_{r}" for r in range(M.N_REPLICAS)))
        for entry in limits["measurements"].values():
            self.assertEqual(entry, {"min": 0.9, "spec_row": "2e"})  # no invented target_yield
        self.assertNotIn("target_yield", json.dumps(limits))

    def test_build_yield_records_decodes_names_and_skips_nulls(self):
        report = {"corners": [
            {"corner_id": "tt_mm/novdd/27C/mc0", "measurements": [
                {"name": "dend_sp150_0", "value": 1.8},
                {"name": "dend_sm050_3", "value": -1.8},
                {"name": "dend_sz000_5", "value": None},
                {"name": "din_sp150_0", "value": 0.15},      # not a decision: ignored
            ]},
            {"corner_id": "fs_mm/novdd/27C/mc17", "measurements": [
                {"name": "dend_sp002_1", "value": -1.8},
            ]},
        ]}
        records, skipped, per_corner = Y.build_records(report)
        self.assertEqual(records, [
            {"corner": "tt_mm/novdd/27C", "stimulus": 0.15, "value": 1.8},
            {"corner": "tt_mm/novdd/27C", "stimulus": -0.05, "value": -1.8},
            {"corner": "fs_mm/novdd/27C", "stimulus": 0.002, "value": -1.8},
        ])
        self.assertEqual(skipped, 1)
        self.assertEqual(per_corner, {"tt_mm/novdd/27C": 2, "fs_mm/novdd/27C": 1})

    def test_default_report_is_nominal_even_when_control_sorts_later(self):
        import contextlib, io, tempfile
        doc = {"corners": [{"corner_id": "tt_mm/novdd/27C/mc0",
                            "measurements": [{"name": "dend_sp150_0", "value": 1.8}]}]}
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "klt_report_row2e_20261120T203548Z.json").write_text(json.dumps(doc))
            (tmp / "klt_report_row2e_control_20261120T203859Z.json").write_text(json.dumps(doc))
            old, Y.RESULTS = Y.RESULTS, tmp
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(Y.main([]), 0)
            finally:
                Y.RESULTS = old
            self.assertEqual([p.name for p in tmp.glob("yield_records_*")],
                             ["yield_records_row2e_20261120T203548Z.json"])

    def _newest(self, pattern: str) -> Path:
        paths = sorted(RESULTS.glob(pattern))
        self.assertTrue(paths, pattern)
        return paths[-1]

    def test_committed_yield_records_reproduce_from_their_report(self):
        doc = self._newest("yield_records_row2e_[0-9]*.json")
        rid = doc.name.removesuffix(".json").split("yield_records_", 1)[1]
        report = RESULTS / f"klt_report_{rid}.json"
        self.assertTrue(report.exists(), report)
        got, _skipped, _per = Y.build_records(Y.load_report(report))
        self.assertEqual({"records": got}, json.loads(doc.read_text()))

    def test_committed_yield_artifacts_carry_campaign_discipline(self):
        report = json.loads(self._newest("klt_yield_report_row2e_[0-9]*.json").read_text())
        self.assertEqual(report["status"], "reported")  # no target_yield declared: never failed, never claimed
        self.assertEqual(len(report["measurements"]), M.N_REPLICAS)
        for m in report["measurements"]:
            self.assertEqual(m["spec_row"], "2e")
            self.assertEqual(m["limits"], {"min": 0.9})
            self.assertEqual(m["n"], 4 * M.ROW2E_MC_N)  # pooled over the four restricted corners
            self.assertEqual(len(m["source_corners"]), 4)
            self.assertEqual(m["sample_size"]["verdict"], "sufficient")
            self.assertEqual(m["negative_control"]["verdict"], "detected")

    def test_committed_threshold_report_fits_every_corner(self):
        report = json.loads(self._newest("klt_yield_threshold_row2e_[0-9]*.json").read_text())
        self.assertEqual([c["name"] for c in report["corners"]],
                         [f"{p}/novdd/{t}C" for p, t in M.STAGE_CORNERS])
        for c in report["corners"]:
            self.assertEqual(c["fit"]["status"], "ok")
            self.assertLess(c["fit"]["sigma_ci"]["lower"], c["fit"]["sigma"])
            self.assertGreater(c["fit"]["sigma_ci"]["upper"], c["fit"]["sigma"])


class CentredReference(unittest.TestCase):
    """Row 2e per-decision form: ONE committed centred reference, end-to-end deck,
    Q6 15-corner Monte Carlo campaign (issue #484). No grade is computed here."""

    def test_reference_rule_recomputes_from_the_committed_2a_summary(self):
        r = M.centred_reference()
        self.assertEqual(r["n_groups"], 30)
        self.assertEqual(r["n_groups_passing_2a"], 28)
        self.assertEqual(r["window_v"], [0.7514844, 0.8987087])
        self.assertEqual(r["reference_v_unrounded"], 0.82509655)
        self.assertEqual(r["reference_v"], 0.825097)             # the one committed level
        self.assertAlmostEqual(r["half_window_v"], 0.07361215, places=9)   # 73.6121 mV
        self.assertEqual(r["lower_edge_group"], ["ss", -40, "refresh_bound"])
        self.assertEqual(r["upper_edge_group"], ["ff", -40, "refresh_bound"])
        self.assertEqual([tuple(g[:3]) for g in r["excluded_groups"]],
                         [("fs", -40, "fresh"), ("fs", -40, "refresh_bound")])
        self.assertEqual(r["all_groups_reference_v"], 0.886573)
        self.assertAlmostEqual(r["all_groups_half_window_v"], 0.01213575, places=9)   # 12.1358 mV
        # the pre-read stored-'1' levels the deck's stored-'1' instances reproduce
        lv = M.centred_stored1_levels()
        self.assertAlmostEqual(lv["window_edge"], 0.8989448, places=7)
        self.assertAlmostEqual(lv["excluded_worst"], 0.8665059, places=7)

    def test_centred_deck_commits_one_reference_and_is_end_to_end(self):
        net = M.CENTRED_NETLIST_PATH.read_text()
        head = net.split(".param VDD")[0]
        self.assertIn("ASSUMPTION", head)
        self.assertIn("0.825097", head)                          # value
        self.assertIn("0.7514844", head)                         # derivation: window edges
        self.assertIn("0.8987087", head)
        self.assertIn("fs/-40 C", head)                          # the excluded groups are named
        self.assertEqual(net.count(".param VREF_C"), 1)
        self.assertIn(".param VREF_C  = 0.825097", net)
        refs = [l for l in net.splitlines() if l.startswith("vref_")]
        self.assertTrue(refs)
        for l in refs:                                           # every reference derives from the one level
            self.assertRegex(l, r"^vref_(z000|p\d{3}) pref_\1 0 dc \{VREF_C(\+[0-9.e-]+)?\}")
        self.assertIn("vref_z000 pref_z000 0 dc {VREF_C}", net)
        (wm, wp), (rm, rp) = M.G.design_cell_cards()
        tag = M.G.sn_mv_tag(M.centred_stored1_levels()["window_edge"])
        # cells on the column (selected row 0, deselected rows 1..3) and the design latch
        self.assertIn(f"XMRD_c0_z000_0_0 rbl_c0_z000_0 sn_c0_z000_0_0 rwl_sel 0 {rm} {rp}", net)
        self.assertIn(f"XMRD_c1_z000_{tag}_0_0 rbl_c1_z000_{tag}_0 sn_c1_z000_{tag}_0_0 rwl_sel 0 {rm} {rp}", net)
        self.assertIn("XMN1_c0_z000_0 rbl_c0_z000_0 ref_c0_z000_0 vn_c0_z000_0 0 ", net)
        self.assertIn(f"XMN1_c1_z000_{tag}_0 rbl_c1_z000_{tag}_0 ref_c1_z000_{tag}_0 vn_c1_z000_{tag}_0 0 ", net)
        # committed-reference instances tap the committed reference; probes tap the offsets
        self.assertIn("spr_c0_z000_0 pref_z000 ref_c0_z000_0 ctl 0 swpre", net)
        self.assertIn("spr_c1_z000_", net)
        self.assertNotIn(" pref_z000 ", "\n".join(l for l in net.splitlines() if "_p0" in l and l.startswith("spr_")))
        # stored levels: stored '0' at the cell-deck convention, stored '1' at the 2a pre-read levels
        self.assertIn("v(sn_c0_z000_0_0)=0", net)
        self.assertIn(f"v(sn_c1_z000_{tag}_0_0)={M.fmt_g6(0.8989448)}", net)
        self.assertIn("v(ref_c0_z000_0)=0.825097", net)
        self.assertNotIn(".include", net.replace("* ", ""))
        for line in net.splitlines():
            self.assertFalse(line.lower().startswith((".control", ".end")), line)

    def test_centred_request_covers_the_q6_grid_with_recorded_monte_carlo(self):
        r = json.loads(M.CENTRED_REQUEST_PATH.read_text())
        self.assertEqual(r["netlist"], M.CENTRED_NETLIST_PATH.name)
        self.assertEqual(r["backend"], "batch")
        self.assertEqual(r["corners"], {"process": ["tt_mm", "ss_mm", "ff_mm", "sf_mm", "fs_mm"],
                                        "temperature_c": [-40, 27, 125]})
        self.assertNotIn("exclude", r)                           # all 15 points, cold corners included
        mc = r["monte_carlo"]
        self.assertEqual((mc["n"], mc["seed"], mc["vary"]), (M.CENTRED_MC_N, M.CENTRED_MC_SEED, "mismatch"))
        self.assertGreater(M.CENTRED_MC_N, M.ROW2E_MC_N)        # n = 64 per corner was called out as insufficient
        self.assertEqual(r["batch"]["capacity_wait_s"], 600)
        units = M.CENTRED_MC_N * len(M.CENTRED_CORNERS)
        shards = -(-units // r["batch"]["max_units_per_job"])
        self.assertGreater(shards, 1)                           # split: no job may outrun the fleet ceiling
        self.assertLessEqual(shards, r["batch"]["max_concurrent_jobs"])   # ... in one wave
        names = [m["name"] for m in r["measurements"]]
        insts = M.centred_instances()
        probes = ("din", "dend", "tdec", "vsn")
        self.assertEqual(names, [f"{q}_{i['name']}" for i in insts
                                 for q in (probes if i["kind"] == "cell1" else probes[:3])])
        cell = json.loads(M.CELL_REQUEST_PATH.read_text())
        # same timing and probe set as the cell deck, but from the operating point (no `uic`):
        # `uic` cancels the select-edge disturbance of the storage node and overstates the read
        self.assertEqual(r["analysis"]["kind"], cell["analysis"]["kind"])
        self.assertEqual(r["analysis"]["args"], cell["analysis"]["args"].removesuffix(" uic"))
        self.assertNotIn("uic", r["analysis"]["args"])
        self.assertEqual(r["models"], cell["models"])
        self.assertEqual(r["options"], cell["options"])
        self.assertIn("operating point, NOT `uic`", M.CENTRED_NETLIST_PATH.read_text())

    def test_centred_sweep_brackets_the_committed_reference(self):
        insts = M.centred_instances()
        names = [i["name"] for i in insts]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(n == n.lower() for n in names))
        offs = sorted({i["roff"] for i in insts if i["kind"] == "cell0"})
        self.assertEqual(offs[0], 0.0)
        self.assertEqual([round(o * 1000) for o in offs[1:]], M.CENTRED_PROBE_OFFSETS_MV)
        # the probe offsets straddle the expected transition: stored-'0' level minus the reference
        transition_mv = (M.G.VRBL_V - M.centred_reference()["reference_v"]) * 1e3
        self.assertLess(M.CENTRED_PROBE_OFFSETS_MV[0], transition_mv)
        self.assertGreater(M.CENTRED_PROBE_OFFSETS_MV[-1], transition_mv)
        self.assertEqual(sum(1 for i in insts if i["kind"] == "cell0" and i["roff"] == 0.0),
                         M.CENTRED_N_COMMITTED_REPLICAS)
        lv = M.centred_stored1_levels()
        self.assertEqual(sorted({i["sn"] for i in insts if i["kind"] == "cell1"}), sorted(lv.values()))
        self.assertEqual(sorted({i["sn"] for i in insts if i["kind"] == "cell0"}), [M.CENTRED_SN0_LEVEL_V])
        # stored-'1' instances sit at the committed reference only (no second committed level)
        self.assertTrue(all(i["roff"] == 0.0 for i in insts if i["kind"] == "cell1"))
        self.assertEqual(sum(1 for i in insts if i["kind"] == "cell1" and i["sn"] == lv["window_edge"]),
                         M.CENTRED_N_COMMITTED_REPLICAS)

    @staticmethod
    def _synthetic_centred_report(process: str, temp_c: int, n_samples: int, sigma_mv: float, seed: int) -> dict:
        """A klt-shaped Monte Carlo report of the centred deck in which every stored-'0' latch
        decides from a Gaussian input-referred offset of ``sigma_mv`` and every stored-'1'
        column delivers a fixed differential (so the stored-'1' side is not in the fit)."""
        rng = random.Random(seed)
        vref = M.centred_reference()["reference_v"]
        corners = []
        for s in range(n_samples):
            meas = []
            for i in M.centred_instances():
                n = i["name"]
                if i["kind"] == "cell0":
                    d_mv = (M.G.VRBL_V - vref - i["roff"]) * 1e3 - rng.gauss(0.0, sigma_mv)
                else:
                    d_mv = -300.0 if temp_c != -40 or process != "fs_mm" else 40.0
                dec = "0" if d_mv > 0 else "1"
                dend = 1.8 if dec == "0" else -1.8
                meas += [{"name": f"din_{n}", "value": d_mv * 1e-3}, {"name": f"dend_{n}", "value": dend},
                         {"name": f"tdec_{n}", "value": 8e-10 if abs(d_mv) > 20 else None}]
                if i["kind"] == "cell1":
                    meas.append({"name": f"vsn_{n}", "value": i["sn"] - 0.14})
            corners.append({"corner_id": f"{process}/novdd/{temp_c}C/mc{s}", "process": process,
                            "temperature_c": temp_c, "status": "pass", "measurements": meas,
                            "monte_carlo": {"sample_index": s, "seed": 1000 + s}})
        return {"status": "pass", "corner_count": n_samples, "errored": 0, "corners": corners,
                "environment": {"monte_carlo": {"n": n_samples, "seed": 7}}}

    def test_centred_reduction_fits_the_latch_offset_from_the_stored0_sweep_only(self):
        rep = self._synthetic_centred_report("ss_mm", -40, 48, sigma_mv=20.0, seed=484)
        rows = A.centred_rows(rep)
        self.assertEqual(len(rows), 48 * len(M.centred_instances()))
        c0 = [r for r in rows if r["kind"] == "cell0"]
        self.assertEqual((min(r["nominal_d_mv"] for r in c0), max(r["nominal_d_mv"] for r in c0)),
                         (round((M.G.VRBL_V - M.centred_reference()["reference_v"] - 0.135) * 1e3, 6),
                          round((M.G.VRBL_V - M.centred_reference()["reference_v"]) * 1e3, 6)))
        self.assertTrue(all(r["expected"] == "0" for r in c0))
        self.assertTrue(all(r["expected"] == "1" and r["nominal_d_mv"] == "" for r in rows if r["kind"] == "cell1"))
        res = A.summarize_centred_corner(rows)
        fit = res["latch_offset"]["probit_fit_nominal_d"]
        self.assertEqual(fit["fit"], "ok")
        self.assertTrue(fit["sigma_ci95_mv"][0] < 20.0 < fit["sigma_ci95_mv"][1], fit)
        self.assertEqual(res["latch_offset"]["n_decisions"], 48 * 84)        # stored-'1' rows never enter the fit
        self.assertGreater(res["latch_offset"]["replica_disagreements"], 0)
        self.assertEqual([e["ref_offset_mv"] for e in res["per_offset"]],
                         [0] + M.CENTRED_PROBE_OFFSETS_MV)
        self.assertEqual(res["per_offset"][0]["trials"], 48 * M.CENTRED_N_COMMITTED_REPLICAS)
        self.assertEqual(res["committed_reference"]["stored0"]["trials"], 48 * M.CENTRED_N_COMMITTED_REPLICAS)
        self.assertEqual(res["committed_reference"]["stored0"]["p_correct"], 1.0)
        self.assertEqual(sorted(res["committed_reference"]["stored1"]), sorted(M.centred_stored1_levels()))
        self.assertEqual(res["committed_reference"]["stored1"]["window_edge"]["sn_level_v"],
                         M.centred_stored1_levels()["window_edge"])
        self.assertEqual(res["committed_reference"]["stored1"]["window_edge"]["p_correct"], 1.0)

    def test_goodness_of_fit_keeps_offsets_with_no_stored0_decisions(self):
        rep = self._synthetic_centred_report("ss_mm", -40, 16, sigma_mv=20.0, seed=484)
        rows = A.centred_rows(rep)
        base = A.summarize_centred_corner(rows)["latch_offset"]["probit_fit_nominal_d"]["goodness_of_fit"]
        top = max(M.CENTRED_PROBE_OFFSETS_MV) * 1e-3
        flipped = [dict(r, decided="1") if (r["kind"] == "cell0" and r["ref_offset_v"] == top) else r
                   for r in rows]
        res = A.summarize_centred_corner(flipped)
        po = next(e for e in res["per_offset"] if e["ref_offset_mv"] == round(top * 1000))
        self.assertEqual((po["decided_0"], po["decided_1"] > 0), (0, True))
        gof = res["latch_offset"]["probit_fit_nominal_d"]["goodness_of_fit"]
        n_off = 1 + len(M.CENTRED_PROBE_OFFSETS_MV)
        self.assertEqual((gof["points_used"], gof["dof"]), (n_off, n_off - 2), gof)
        self.assertLessEqual(base["points_used"], n_off)

    def test_centred_reduction_reports_the_outside_window_corner(self):
        rep = self._synthetic_centred_report("fs_mm", -40, 4, sigma_mv=20.0, seed=1)
        rows = A.centred_rows(rep)
        res = A.summarize_centred_corner(rows)
        for age in ("fresh", "refresh_bound"):
            w = res["window_2a_at_reference"][age]
            self.assertFalse(w["passes_2a"])
            self.assertFalse(w["reference_inside_window"])
            self.assertLess(w["stored1_margin_v"], 0)                     # stored '1' above the reference
            self.assertGreater(w["stored0_margin_v"], 0)
        s = res["committed_reference"]["stored1"]["window_edge"]
        self.assertEqual(s["wrong_sign_fraction"], 1.0)                   # din > 0 for a stored '1'
        self.assertEqual(s["p_correct"], 0.0)
        outside = A.centred_worst_case([res])["corners_with_reference_outside_2a_window"]
        self.assertEqual([(o["corner"], o["temp_c"], o["age"]) for o in outside],
                         [("fs_mm", -40, "fresh"), ("fs_mm", -40, "refresh_bound")])
        self.assertTrue(all(o["stored1_margin_v"] < 0 for o in outside))
        rep = self._synthetic_centred_report("ss_mm", -40, 4, sigma_mv=20.0, seed=1)
        ss_res = A.summarize_centred_corner(A.centred_rows(rep))
        res = ss_res
        for age in ("fresh", "refresh_bound"):
            self.assertTrue(res["window_2a_at_reference"][age]["reference_inside_window"])
        # the window-edge group: the committed (rounded) level minus its stored-'1' sense level
        w = res["window_2a_at_reference"]["refresh_bound"]
        self.assertAlmostEqual(w["half_window_v"], 0.825097 - 0.7514844, places=9)
        self.assertAlmostEqual(w["stored0_margin_v"], 0.8989613 - 0.825097, places=9)
        self.assertLess(w["half_window_v"], w["stored0_margin_v"])
        # the smallest half-window is taken among the corners whose window contains the reference;
        # fs/-40 C is listed separately as outside, never as "the smallest margin"
        wc = A.centred_worst_case([res, A.summarize_centred_corner(A.centred_rows(
            self._synthetic_centred_report("fs_mm", -40, 4, sigma_mv=20.0, seed=1)))])
        self.assertEqual((wc["smallest_2a_half_window_inside_window"]["corner"], wc["smallest_2a_half_window_inside_window"]["age"]),
                         ("ss_mm", "refresh_bound"))
        self.assertAlmostEqual(wc["smallest_2a_half_window_inside_window"]["half_window_v"], 0.825097 - 0.7514844, places=9)
        self.assertEqual([o["corner"] for o in wc["corners_with_reference_outside_2a_window"]], ["fs_mm", "fs_mm"])

    def test_centred_main_writes_new_files_only_and_needs_monte_carlo(self):
        rep = self._synthetic_centred_report("tt_mm", 27, 4, sigma_mv=20.0, seed=3)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "klt_report_centred_X.json"
            p.write_text(json.dumps(rep))
            self.assertEqual(A.main([str(p)]), 0)
            d = json.loads((Path(td) / "centred_summary_X.json").read_text())
            self.assertEqual(d["study"], "centred")
            self.assertEqual(d["reference"], dict(M.centred_reference(),
                                                  stored1_pre_read_levels_v=M.centred_stored1_levels()))
            self.assertFalse(d["claims"]["row_2e_graded"])
            self.assertFalse(d["claims"]["reference_validated"])
            self.assertFalse(d["claims"]["offset_yield_validated"])
            self.assertEqual([(c["corner"], c["temp_c"]) for c in d["corners"]], [("tt_mm", 27)])
            self.assertEqual(d["worst_case"]["sigma"]["corner"], "tt_mm")
            self.assertEqual(d["worst_case"]["sigma"]["temp_c"], 27)
            self.assertEqual(d["worst_case"]["corners_with_reference_outside_2a_window"], [])  # corner not in this report
            rows = list(csv.DictReader((Path(td) / "centred_points_X.csv").open()))
            self.assertEqual(len(rows), 4 * len(M.centred_instances()))
            self.assertEqual(A.main([str(p)]), 2)                           # refuses to overwrite
            bad = dict(rep, corners=[dict(c, monte_carlo=None) for c in rep["corners"]])
            (Path(td) / "klt_report_centred_Y.json").write_text(json.dumps(bad))
            self.assertEqual(A.main([str(Path(td) / "klt_report_centred_Y.json")]), 1)
            self.assertFalse((Path(td) / "centred_summary_Y.json").exists())

    @staticmethod
    def _centred_reports() -> list[tuple[Path, str]]:
        """(report, run id) for every committed centred campaign that has a summary."""
        out = []
        for rep in sorted(RESULTS.glob("klt_report_centred_[0-9]*.json*")):
            rid = rep.name.removesuffix(".gz").removesuffix(".json").split("klt_report_centred_", 1)[1]
            if (RESULTS / f"centred_summary_{rid}.json").exists():
                out.append((rep, rid))
        return out

    def test_committed_centred_summary_reproduces_from_its_report(self):
        for rep, rid in self._centred_reports():
            with tempfile.TemporaryDirectory() as td:
                (Path(td) / rep.name).write_bytes(rep.read_bytes())
                self.assertEqual(A.main([str(Path(td) / rep.name)]), 0)
                for name in (f"centred_summary_{rid}.json", f"centred_points_{rid}.csv"):
                    self.assertEqual((Path(td) / name).read_text(), (RESULTS / name).read_text(), name)

    def test_centred_main_refuses_to_overwrite(self):
        for rep, _rid in self._centred_reports():
            self.assertEqual(A.main([str(rep)]), 2)

    def test_committed_centred_results_cover_the_q6_grid(self):
        docs = self._centred_reports()
        self.assertTrue(docs, "no committed centred campaign")
        n_fit = M.CENTRED_MC_N * (M.CENTRED_N_COMMITTED_REPLICAS + len(M.CENTRED_PROBE_OFFSETS_MV) * M.CENTRED_N_PROBE_REPLICAS)
        for rep, rid in docs:
            d = json.loads((RESULTS / f"centred_summary_{rid}.json").read_text())
            self.assertEqual([(c["corner"], c["temp_c"]) for c in d["corners"]], M.CENTRED_CORNERS)
            self.assertEqual((d["klt_status"], d["corner_count"], d["klt_errored"]),
                             ("pass", M.CENTRED_MC_N * len(M.CENTRED_CORNERS), 0))
            self.assertEqual((d["monte_carlo"]["n"], d["monte_carlo"]["seed"]), (M.CENTRED_MC_N, M.CENTRED_MC_SEED))
            self.assertEqual(d["reference"]["reference_v"], 0.825097)
            self.assertEqual(d["worker_pdk_stamp_comparisons"], ["match"])     # comparable, unlike the older runs
            self.assertEqual(d["batch_job_ids"], [f["job_id"] for f in d["batch_fleet"]])
            self.assertTrue(all(f["state"] == "done" and f["exit_code"] == "0" for f in d["batch_fleet"]))
            for c in d["corners"]:
                self.assertEqual((c["n_samples"], c["n_failed_samples"], c["missing_values"], c["n_no_definite_polarity"]),
                                 (M.CENTRED_MC_N, 0, 0, 0))
                self.assertEqual(c["distinct_seeds"], M.CENTRED_MC_N)           # samples really differ
                f = c["latch_offset"]["probit_fit_nominal_d"]
                self.assertEqual(f["fit"], "ok")
                self.assertLess(f["sigma_ci95_mv"][0], f["sigma_mv"])           # sigma with its interval, per corner
                self.assertGreater(f["sigma_ci95_mv"][1], f["sigma_mv"])
                self.assertEqual(c["latch_offset"]["n_decisions"], n_fit)
                g = f["goodness_of_fit"]
                self.assertEqual((g["points_used"], g["dof"]), (13, 11), (c["corner"], c["temp_c"], g))
                self.assertGreater(c["latch_offset"]["replica_disagreements"], 0)  # mismatch really acts
                self.assertEqual(c["committed_reference"]["stored0"]["trials"], M.CENTRED_MC_N * M.CENTRED_N_COMMITTED_REPLICAS)
                for st in c["committed_reference"]["stored1"].values():
                    self.assertEqual(st["trials"], M.CENTRED_MC_N * M.CENTRED_N_COMMITTED_REPLICAS)
                    # the select edge disturbs the storage node below its pre-read level
                    self.assertLess(st["sn_at_enable_mean_v"], st["sn_level_v"] - 0.1)
                if (c["corner"], c["temp_c"]) == ("fs_mm", -40):
                    for w in c["window_2a_at_reference"].values():
                        self.assertFalse(w["reference_inside_window"])
                    for st in c["committed_reference"]["stored1"].values():   # reported, not hidden; latch agrees
                        self.assertGreater(st["wrong_sign_fraction"], 0.5)
                        self.assertLess(st["p_correct"], 0.5)
                else:
                    self.assertTrue(all(w["reference_inside_window"] for w in c["window_2a_at_reference"].values()))
            out = d["worst_case"]["corners_with_reference_outside_2a_window"]
            self.assertEqual([(o["corner"], o["temp_c"]) for o in out], [("fs_mm", -40), ("fs_mm", -40)])
            wc = d["worst_case"]["sigma"]                                         # worst-case temperature stated
            self.assertEqual(wc["temp_c"], -40)
            self.assertEqual(wc["sigma_mv"], max(c["latch_offset"]["probit_fit_nominal_d"]["sigma_mv"] for c in d["corners"]))
            self.assertFalse(d["claims"]["row_2e_graded"])
            self.assertFalse(d["claims"]["reference_validated"])
            self.assertFalse(d["claims"]["offset_yield_validated"])
            rows = list(csv.DictReader((RESULTS / f"centred_points_{rid}.csv").open()))
            self.assertEqual(len(rows), len(M.CENTRED_CORNERS) * M.CENTRED_MC_N * len(M.centred_instances()))
            self.assertTrue(all(r["klt_status"] == "pass" for r in rows))

    def test_committed_centred_report_is_the_sharded_fleet_run_of_the_committed_deck(self):
        for rep, _rid in self._centred_reports():
            raw = rep.read_bytes()
            report = json.loads(gzip.decompress(raw) if rep.name.endswith(".gz") else raw)
            self.assertEqual((report["status"], report["corner_count"], report["passed"], report["errored"]),
                             ("pass", M.CENTRED_MC_N * len(M.CENTRED_CORNERS), M.CENTRED_MC_N * len(M.CENTRED_CORNERS), 0))
            env = report["environment"]
            self.assertEqual(env["netlist_sha256"], hashlib.sha256(M.CENTRED_NETLIST_PATH.read_bytes()).hexdigest())
            self.assertEqual(env["models_lib_sha256"], "48de7c677e2c6e7d09b2559279de9f818be71010a4aa933d728eb4db3b133c84")
            self.assertEqual(len(env["remote"]["fleet"]), -(-M.CENTRED_MC_N * len(M.CENTRED_CORNERS) // M.CENTRED_BATCH["max_units_per_job"]))
            self.assertEqual(len({c["monte_carlo"]["seed"] for c in report["corners"]}), M.CENTRED_MC_N * len(M.CENTRED_CORNERS))
            req = json.loads(M.CENTRED_REQUEST_PATH.read_text())
            self.assertEqual([m["name"] for m in report["corners"][0]["measurements"]],
                             [m["name"] for m in req["measurements"]])


if __name__ == "__main__":
    unittest.main()
