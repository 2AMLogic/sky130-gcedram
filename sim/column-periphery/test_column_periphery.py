#!/usr/bin/env python3
"""Stdlib-only checks for sim/column-periphery/ (issue #114). No ngspice, PDK or klt.

Run: python3 -I sim/column-periphery/test_column_periphery.py
"""
from __future__ import annotations

import ast
import contextlib
import csv
import gzip
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _periphery_contract as C  # noqa: E402
import analyze_column_periphery as A  # noqa: E402
import analyze_isolation_study as AI  # noqa: E402
import gen_column_periphery as G  # noqa: E402
import gen_isolation_study as S  # noqa: E402

RESULTS = HERE / "results"
REPORTS = sorted(RESULTS.glob("klt_report_*.json"))


class Generated(unittest.TestCase):
    def test_committed_files_not_stale(self):
        net, req = G.render()
        self.assertEqual(net, G.NETLIST_PATH.read_text(), "run gen_column_periphery.py")
        self.assertEqual(req, G.REQUEST_PATH.read_text(), "run gen_column_periphery.py")

    def test_scope_is_exactly_the_proposed_restricted_range(self):
        r = json.loads(G.REQUEST_PATH.read_text())
        self.assertEqual(r["corners"]["process"], ["tt", "ss", "ff", "sf", "fs"])
        self.assertEqual(r["corners"]["temperature_c"], [27, 125])
        self.assertIn(125, r["corners"]["temperature_c"])
        self.assertNotIn("supply_v", r["corners"])
        self.assertNotIn("monte_carlo", r)
        self.assertEqual(r["backend"], "batch")

    def test_body_has_no_control_or_end(self):
        for line in G.NETLIST_PATH.read_text().splitlines():
            self.assertFalse(line.lower().startswith((".control", ".end")), line)

    def test_names_lowercase_and_unique(self):
        names = [i["name"] for i in G.instances()]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(n == n.lower() for n in names))
        r = json.loads(G.REQUEST_PATH.read_text())
        self.assertTrue(all(m["name"] == m["name"].lower() for m in r["measurements"]))

    def test_ideal_instances_have_ideal_sources_and_real_do_not(self):
        net = G.NETLIST_PATH.read_text()
        self.assertIn("spa_ideal_w1 prea rbl_ideal_w1 pca 0 swpre", net)
        self.assertIn("vwbl_ideal_w1 ", net)
        self.assertNotIn("spa_real_w1", net)
        self.assertNotIn("vwbl_real_w1", net)
        self.assertIn("XMPPRE_real_w1 ", net)


@unittest.skipUnless(REPORTS, "no committed klt report")
class Analysis(unittest.TestCase):
    def test_summary_reproduces_from_each_committed_report(self):
        for rep in REPORTS:
            run = rep.stem.removeprefix("klt_report_")
            with self.subTest(run=run):
                committed = json.loads((RESULTS / f"periphery_summary_{run}.json").read_text())
                fresh = A.summarize(A.load(rep))
                self.assertEqual(committed["corners"], fresh["corners"])
                self.assertEqual(committed["aggregate"], fresh["aggregate"])

    def test_csv_row_count(self):
        for rep in REPORTS:
            run = rep.stem.removeprefix("klt_report_")
            rows = list(csv.DictReader((RESULTS / f"periphery_points_{run}.csv").open()))
            self.assertEqual(len(rows), 10 * len(G.instances()))

    def test_report_is_fleet_run_with_redacted_bucket(self):
        for rep in REPORTS:
            r = json.loads(rep.read_text())
            self.assertEqual(r["corner_count"], 10)
            self.assertEqual(r["environment"]["remote"]["provider"], "aws-batch-fleet")
            # klt >= 0.8.0 no longer emits the bucket at all; older reports
            # carry it redacted. Either way no real bucket name may appear.
            self.assertIn(r["environment"]["remote"].get("bucket"), (None, "<redacted-bucket>"))

    def test_analyzer_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            rep = Path(d) / "klt_report_x.json"
            rep.write_text(REPORTS[0].read_text())
            self.assertEqual(A.main([str(rep)]), 0)
            with self.assertRaises(SystemExit):
                A.main([str(rep)])


class Compliance(unittest.TestCase):
    def inst(self, **kw):
        base = dict(settle_s=1e-9, vrel_v=0.9, dend_v=-1.8, tdec_s=1e-10)
        base.update(kw)
        return base

    def test_pass_case(self):
        c = A.compliance(self.inst(), self.inst(dend_v=1.8))
        self.assertTrue(c["compliant"])

    def test_each_gate_can_fail(self):
        ok0 = self.inst(dend_v=1.8)
        self.assertFalse(A.compliance(self.inst(settle_s=3e-9), ok0)["settle_within_budget"])
        self.assertFalse(A.compliance(self.inst(vrel_v=0.85), ok0)["release_level_within_tol"])
        self.assertFalse(A.compliance(self.inst(dend_v=-0.5), ok0)["correct_decision"])
        self.assertFalse(A.compliance(self.inst(dend_v=1.8), ok0)["correct_decision"])  # wrong polarity
        self.assertFalse(A.compliance(self.inst(tdec_s=6e-9), ok0)["decision_within_window"])
        self.assertFalse(A.compliance(self.inst(settle_s=None), ok0)["compliant"])

    def test_the_isolation_study_gates_on_the_function_these_controls_exercise(self):
        """Issue #283: `all_compliant` in the #117 isolation summary must come from
        the very function the negative controls above drive, not from a copy. The
        gate used to be declared twice (AST-identically) with only this copy
        tested, so a threshold-edge fix reached the #114 summary and silently did
        not reach the #117 one."""
        self.assertIs(A.compliance, C.compliance)
        self.assertIs(AI.compliance, C.compliance)

    def test_neither_analyser_redefines_the_gate_or_its_thresholds(self):
        """Issue #283: re-adding a local `compliance()` (or a local copy of a
        threshold it reads) would silently reopen the coverage gap, since these
        controls only ever see `_periphery_contract`'s. Asserted against the
        source, so the duplication cannot come back untested."""
        shared = ("SETTLE_BUDGET_S", "RELEASE_TOL_V", "RESOLVE_V", "T_WINDOW_S",
                  "T_PRE_MID_S", "T_EN_MID_S")
        for mod in (A, AI):
            name = Path(mod.__file__).name
            tree = ast.parse(Path(mod.__file__).read_text())
            funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
            self.assertNotIn("compliance", funcs, f"{name} redefines compliance()")
            assigned = {t.id for n in tree.body if isinstance(n, ast.Assign)
                        for t in n.targets if isinstance(t, ast.Name)}
            self.assertEqual(assigned & set(shared), set(),
                             f"{name} re-declares a shared contract threshold")
        # ... and each threshold the analysers do read is the shared object itself.
        for mod, names in ((A, ("SETTLE_BUDGET_S", "T_PRE_MID_S", "T_EN_MID_S")),
                           (AI, ("T_WINDOW_S", "T_PRE_MID_S", "T_EN_MID_S"))):
            for n in names:
                self.assertIs(getattr(mod, n), getattr(C, n), n)


ISO_REPORTS = sorted(RESULTS.glob("isolation_klt_report_*.json"))
ISO_MC_REPORTS = sorted(RESULTS.glob("isolation_mc_klt_report_*.json*"))


class IsolationGenerated(unittest.TestCase):
    """Issue #117: the isolation / write-driver study decks and requests."""

    def test_committed_files_not_stale(self):
        for path, text in S.render().items():
            self.assertEqual(text, path.read_text(), f"run gen_isolation_study.py ({path.name})")

    def test_the_114_files_are_untouched_by_the_study_generator(self):
        net, req = G.render()
        self.assertEqual(net, G.NETLIST_PATH.read_text())
        self.assertEqual(req, G.REQUEST_PATH.read_text())

    def test_study_scope_is_the_proposed_restricted_range(self):
        r = json.loads(S.STUDY_REQUEST.read_text())
        self.assertEqual(r["corners"]["process"], ["tt", "ss", "ff", "sf", "fs"])
        self.assertEqual(r["corners"]["temperature_c"], [27, 125])
        self.assertEqual(r["backend"], "batch")
        self.assertNotIn("monte_carlo", r)

    def test_mc_scope_is_the_sense_mismatch_corner_set(self):
        r = json.loads(S.MC_REQUEST.read_text())
        self.assertEqual(r["backend"], "batch")
        self.assertEqual(r["monte_carlo"]["vary"], "mismatch")
        self.assertEqual(r["corners"]["process"], ["tt_mm", "fs_mm", "ss_mm", "sf_mm"])
        kept = {(p, t) for p in r["corners"]["process"] for t in r["corners"]["temperature_c"]} - \
               {(e["process"], e["temperature_c"]) for e in r["exclude"]}
        self.assertEqual(kept, {("tt_mm", 27), ("fs_mm", 27), ("ss_mm", 125), ("sf_mm", 125)})
        mm = json.loads((HERE.parent / "sense-mismatch" / "request.json").read_text())
        self.assertEqual(sorted(kept), sorted(
            {(p, t) for p in mm["corners"]["process"] for t in mm["corners"]["temperature_c"]} -
            {(e["process"], e["temperature_c"]) for e in mm["exclude"]}))
        self.assertGreaterEqual(r["monte_carlo"]["n"] * S.MC_REPLICAS, 160)

    def test_mc_compares_ideal_baseline_and_final(self):
        kinds = {S.mc_points()[i]["tag"] for i in range(len(S.mc_points()))}
        self.assertEqual(kinds, {"ideal", "i00", "f00"})
        self.assertEqual(S.CHOSEN, "f00")

    def test_names_lowercase_unique_and_requests_cover_every_instance(self):
        for pts, path in ((S.study_points(), S.STUDY_REQUEST), (S.mc_points(), S.MC_REQUEST)):
            names = [p["name"] for p in pts]
            self.assertEqual(len(names), len(set(names)))
            self.assertTrue(all(n == n.lower() for n in names))
            r = json.loads(path.read_text())
            mnames = [m["name"] for m in r["measurements"]]
            self.assertEqual(len(mnames), len(set(mnames)))
            self.assertTrue(all(n == n.lower() for n in mnames))
            for p in pts:
                if p["kind"] == "cprobe":
                    self.assertIn(f"vcp1_{p['name']}", mnames)
                else:
                    self.assertIn(f"din_{p['name']}", mnames)

    def test_variant_tags_unique(self):
        tags = [v["tag"] for v in AI.variants()] + [v["tag"] for v in S.DRV_VARIANTS]
        self.assertEqual(len(tags), len(set(tags)))

    def test_baseline_is_the_114_design_and_final_removes_the_pfet_isolation(self):
        base = S.baseline_cards()
        self.assertEqual(sorted(base), sorted(["MPPRE", "MPU1", "MPU2", "MND2", "MND1", "MNI", "MNS", "MPS", "MNSR", "MPSR"]))
        net = S.STUDY_NETLIST.read_text()
        self.assertIn("XMPS_i00_w1 ", net)
        self.assertNotIn("XMPS_f00_w1 ", net)
        self.assertIn("XMPPREF_f00_w1 ", net)
        self.assertNotIn("XMPPREF_i00_w1 ", net)

    def test_width_geometry_uses_xschem_precision(self):
        p = S.set_width("L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29 sa=0", 0.42)
        self.assertIn("nrd=0.69047619047619", p)
        self.assertIn("ad=0.1218", p)


@unittest.skipUnless(ISO_REPORTS, "no committed isolation-study report")
class IsolationAnalysis(unittest.TestCase):
    def test_summary_reproduces_from_each_committed_report(self):
        for rep in ISO_REPORTS:
            run = rep.name.removeprefix("isolation_klt_report_").removesuffix(".json")
            with self.subTest(run=run):
                committed = json.loads((RESULTS / f"isolation_summary_{run}.json").read_text())
                fresh = json.loads(json.dumps(AI.summarize(AI.load(rep))))
                self.assertEqual(committed["corners"], fresh["corners"])
                self.assertEqual(committed["aggregate"], fresh["aggregate"])

    def test_csv_row_count_and_ten_corners(self):
        for rep in ISO_REPORTS:
            run = rep.name.removeprefix("isolation_klt_report_").removesuffix(".json")
            rows = list(csv.DictReader((RESULTS / f"isolation_points_{run}.csv").open()))
            n = len([p for p in S.study_points() if p["kind"] != "cprobe"])
            self.assertEqual(len(rows), 10 * n)
            r = json.loads(rep.read_text())
            self.assertEqual(r["corner_count"], 10)
            self.assertEqual(r["environment"]["remote"]["provider"], "aws-batch-fleet")
            # klt >= 0.8.0 no longer emits the bucket at all; older reports
            # carry it redacted. Either way no real bucket name may appear.
            self.assertIn(r["environment"]["remote"].get("bucket"), (None, "<redacted-bucket>"))

    def test_analyzer_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            rep = Path(d) / "isolation_klt_report_x.json"
            rep.write_text(ISO_REPORTS[0].read_text())
            self.assertEqual(AI.main([str(rep)]), 0)
            with self.assertRaises(SystemExit):
                AI.main([str(rep)])


@unittest.skipUnless(ISO_MC_REPORTS, "no committed isolation Monte Carlo report")
class IsolationMonteCarlo(unittest.TestCase):
    def test_summary_reproduces_and_samples_all_pass(self):
        for rep in ISO_MC_REPORTS:
            run = rep.name.split("klt_report_")[1].split(".json")[0]
            with self.subTest(run=run):
                committed = json.loads((RESULTS / f"isolation_mc_summary_{run}.json").read_text())
                _, rows = AI.load_mc(rep)
                fresh = AI.summarize_mc(rows)
                self.assertEqual(committed["corners"], fresh["corners"])
                self.assertEqual(committed["n_failed_samples"], fresh["n_failed_samples"])
                self.assertEqual(len(rows), 4 * S.MC_N)
                self.assertEqual(set(c for c, _, _, _, _ in rows), {"tt_mm", "fs_mm", "ss_mm", "sf_mm"})


class IsolationStatistics(unittest.TestCase):
    def test_sd_interval_brackets_the_estimate_and_shrinks_with_n(self):
        lo, hi = AI.sd_ci(10.0, 160)
        self.assertLess(lo, 10.0)
        self.assertGreater(hi, 10.0)
        lo2, hi2 = AI.sd_ci(10.0, 1600)
        self.assertLess(hi2 - lo2, hi - lo)
        # known value: chi2_0.975(159) ~ 195.7, chi2_0.025(159) ~ 126.2 -> [8.99, 11.2]
        self.assertAlmostEqual(lo, 8.99, delta=0.05)
        self.assertAlmostEqual(hi, 11.2, delta=0.1)

    def test_mean_sd(self):
        mu, sd = AI.mean_sd([1.0, 2.0, 3.0, 4.0])
        self.assertAlmostEqual(mu, 2.5)
        self.assertAlmostEqual(sd, math.sqrt(5 / 3))

    def test_capacitance_probe_formula(self):
        # 0.1 uA for 10 ns on 5 fF drops 0.2 V
        m = {"vcp1_cp_i00": 0.9, "vcp2_cp_i00": 0.7}
        self.assertAlmostEqual(AI.periphery_cap_f(m, "i00"), 5e-15, delta=1e-18)


class SharedEmitters(unittest.TestCase):
    """Issue #468: the control sources, precharge / select pairs, column block, slice-device cards
    and core .meas templates that gen_isolation_study.py emits are gen_column_periphery.py's
    helpers, and the run envelope, append-only guard and timing offsets of both analyzers are
    _periphery_contract's. A dependent that re-inlines one is the duplication #468 removed;
    asserted against the source, as test_sense_stage's SharedDeckEmitters does, so it cannot
    come back untested. ``*_SIGNATURES`` is source text only the shared host contains."""

    DECK_SIGNATURES = (  # host: gen_column_periphery
        "pwl(", "vsel", "crbl_{n}", "cwbl_", "cref_", "spr_", "sn_ic", "X{dev}_{n}", "W=",
        ".meas tran tpre_", ".meas tran tdec_",  # the WHEN forms stay hand-written
        # the FIND v() AT= forms are spelled through klt_request.find_at (issue #493)
        'find_at(f"vrel_', 'find_at(f"sn_{n}', 'find_at(f"din_', 'find_at(f"dend_')
    CONTRACT_SIGNATURES = ("netlist_sha256", "results are append-only", "- T_PRE_MID_S", "- T_EN_MID_S")
    VARIANT_SIGNATURES = ("S.ISO_VARIANTS +", "[S.FINAL]")  # the inline concatenations, host: ALL_VARIANTS
    ANALYZER_SIGNATURES = CONTRACT_SIGNATURES + VARIANT_SIGNATURES

    def test_the_signatures_are_spelled_as_the_shared_hosts_spell_them(self):
        for host, sigs in ((G, self.DECK_SIGNATURES), (C, self.CONTRACT_SIGNATURES)):
            for sig in sigs:
                self.assertIn(sig, Path(host.__file__).read_text(), sig)

    def test_the_study_generator_does_not_reinline_the_shared_deck_emitters(self):
        src = Path(S.__file__).read_text()
        self.assertEqual([sig for sig in self.DECK_SIGNATURES if sig in src], [],
                         "re-inlined a shared deck emitter; use the gen_column_periphery helper")

    def test_neither_analyser_reinlines_the_shared_envelope_offsets_or_variant_list(self):
        for mod in (A, AI):
            name = Path(mod.__file__).name
            src = Path(mod.__file__).read_text()
            self.assertEqual([sig for sig in self.ANALYZER_SIGNATURES if sig in src], [],
                             msg=f"{name}: re-inlined a shared analyzer helper; use _periphery_contract / ALL_VARIANTS")

    def test_variant_tuples_are_the_one_concatenation(self):
        self.assertEqual(S.BASE_VARIANTS, tuple(S.ISO_VARIANTS + S.PRE_VARIANTS + S.COMBO_VARIANTS
                                                + [S.FINAL] + S.FINAL_VARIANTS))
        self.assertEqual(S.ALL_VARIANTS, tuple(S.ISO_VARIANTS + S.MATCHED_VARIANTS + S.PRE_VARIANTS
                                               + S.COMBO_VARIANTS + [S.FINAL] + S.FINAL_VARIANTS))
        self.assertEqual([v["tag"] for v in AI.variants()], [v["tag"] for v in S.ALL_VARIANTS])
        self.assertEqual(sorted(AI.VARIANTS_BY_TAG), sorted(v["tag"] for v in S.BASE_VARIANTS))


class SharedHelpers(unittest.TestCase):
    """Issue #468: the shared helpers themselves, each pinned on the property the byte-identity
    of the committed decks and summary JSONs rests on."""

    def test_resize_leaves_the_baseline_card_untouched_and_omits_at_zero(self):
        base = G.SLICE_114_CARDS["MPPRE"][2]
        self.assertEqual(G.card_width(base), 4.0)
        self.assertIs(G.resize_card_params(base, 4.0, sig_digits=14), base)
        self.assertIsNone(G.resize_card_params(base, 0.0))
        self.assertIn("W=2 ", G.resize_card_params(base, 2.0, sig_digits=14))
        self.assertEqual(G.resize_card_params(base, 2.0, sig_digits=14), S.set_width(base, 2.0))

    def test_slice_devices_follow_the_width_overrides_and_netmap(self):
        p = "L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29"
        cards = {"MA": (["a", "b", "c", "d"], "m", p), "MB": (["a", "b", "e", "d"], "m", p)}
        L = []
        G.emit_slice_devices(L.append, "x", cards, {"a": "ra", "b": "0", "d": "vdd"}, widths={"MA": 0.0, "MB": 2.0})
        self.assertEqual(L, [f"XMB_x ra 0 e_x vdd m {G.set_width(p, 2.0)}"])  # MA omitted, e unmapped -> e_x

    def test_meas_helpers_keep_each_decks_measurement_order(self):
        self.assertEqual([m["name"] for m in G.precharge_meas("x")], ["tpre_x", "vrel_x"])
        self.assertEqual([m["name"] for m in G.sense_meas("x")], ["sn_x", "din_x", "dend_x", "tdec_x"])
        self.assertEqual([m["name"] for m in G.sense_meas("x", include_snmin=True)],
                         ["sn_x", "snmin_x", "din_x", "dend_x", "tdec_x"])
        r = json.loads(S.STUDY_REQUEST.read_text())
        self.assertEqual([m["name"] for m in r["measurements"] if m["name"].endswith("_ideal_w1")],
                         ["sn_ideal_w1", "snmin_ideal_w1", "din_ideal_w1", "dend_ideal_w1", "tdec_ideal_w1",
                          "tpre_ideal_w1", "vrel_ideal_w1", "dpost_ideal_w1", "rpre_ideal_w1", "dpre_ideal_w1"])

    def test_precharge_pair_suffix_layout_and_comments(self):
        L = []
        G.emit_precharge_pair(L.append, "", G.T_EDGE_S, comments=True)
        G.emit_precharge_pair(L.append, "_7", 0.5e-9)
        self.assertTrue(L[0].startswith("vpca  pca 0 pwl(") and L[0].endswith("$ active-high precharge"))
        self.assertTrue(L[1].startswith("vpcb  pcb 0 pwl(") and L[1].endswith("$ active-low precharge"))
        self.assertTrue(L[2].startswith("vpca_7 pca_7 0 pwl(") and L[3].startswith("vpcb_7 pcb_7 0 pwl("))
        self.assertNotIn("$", L[2] + L[3])
        self.assertIn(G.fmt_g6(G.T_READ_S - G.T_PRE_GAP_S + 0.5e-9), L[2] + L[3])

    def test_run_metadata_envelope_and_append_only_guard(self):
        rep = {"environment": {"netlist_sha256": "n", "models_lib_sha256": "m", "remote": {"job_id": "j"}},
               "provenance": {"klt_version": "0.8.0"}}
        run = C.run_metadata(rep, "run", "scope")
        self.assertEqual(run, dict(run_id="run", netlist_sha256="n", models_lib_sha256="m", remote_job_id="j",
                                   klt_version="0.8.0", scope="scope"))
        self.assertEqual(list(run), ["run_id", "netlist_sha256", "models_lib_sha256", "remote_job_id",
                                     "klt_version", "scope"])
        self.assertIsNone(C.run_metadata({}, "r", "s")["netlist_sha256"])
        with tempfile.TemporaryDirectory() as d:
            C.ensure_new_outputs(Path(d) / "a.csv", Path(d) / "a.json")
            (Path(d) / "a.json").write_text("")
            with self.assertRaises(SystemExit):
                C.ensure_new_outputs(Path(d) / "a.csv", Path(d) / "a.json")

    def test_timing_offsets_come_from_the_shared_midpoints(self):
        m = {"tpre_x": C.T_PRE_MID_S + 1e-9, "vrel_x": 0.9, "tdec_x": C.T_EN_MID_S + 2e-9}
        self.assertEqual(list(C.precharge_metrics(m, "x")), ["settle_s", "vrel_v"])
        self.assertAlmostEqual(C.precharge_metrics(m, "x")["settle_s"], 1e-9)
        self.assertAlmostEqual(C.decision_time(m, "x"), 2e-9)
        self.assertEqual(C.precharge_metrics({}, "x"), {"settle_s": None, "vrel_v": None})
        self.assertIsNone(C.decision_time({}, "x"))
        # each analyser keeps its own key order around them: it is what the committed summaries serialise
        self.assertEqual(list(A.derived(m, "x")), ["settle_s", "vrel_v"])
        self.assertEqual(list(A.derived(dict(m, sn_x=1.0, din_x=1.0, dend_x=1.0), "x")),
                         ["settle_s", "vrel_v", "sn_v", "din_v", "dend_v", "tdec_s"])
        self.assertEqual(list(AI.inst_metrics({}, "x")),
                         ["settle_s", "vrel_v", "dpost_v", "dpre_v", "din_v", "dend_v", "tdec_s", "sn_v", "snmin_v"])

    @unittest.skipUnless(REPORTS and ISO_REPORTS and ISO_MC_REPORTS, "no committed report")
    def test_each_cli_reads_its_report_once(self):
        """Both CLIs used to read, decompress and parse the same report twice."""
        for mod, loader, rep in ((A, "load_json", REPORTS[0]), (AI, "read_json", ISO_REPORTS[0]),
                                 (AI, "read_json", ISO_MC_REPORTS[0])):
            with self.subTest(report=rep.name), tempfile.TemporaryDirectory() as d:
                rp = Path(d) / rep.name
                rp.write_bytes(rep.read_bytes())
                with mock.patch.object(mod, loader, wraps=getattr(mod, loader)) as rd:
                    self.assertEqual(mod.main([str(rp)]), 0)
                self.assertEqual(rd.call_count, 1)

    @unittest.skipUnless(REPORTS, "no committed report")
    def test_cli_reduces_a_gzipped_report_to_the_plain_outputs(self):
        """Issue #500: the `.stem` run-id parse left `.json` inside both output names of a `.json.gz` report."""
        plain = REPORTS[0]
        run = plain.name.removeprefix("klt_report_").removesuffix(".json")

        def reduce_into(name: str, body: bytes) -> dict[str, bytes]:
            with tempfile.TemporaryDirectory() as d:
                rp = Path(d) / name
                rp.write_bytes(body)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(A.main([str(rp)]), 0)
                return {p.name: p.read_bytes() for p in Path(d).iterdir() if p != rp}

        want = {f"periphery_points_{run}.csv", f"periphery_summary_{run}.json"}
        from_plain = reduce_into(plain.name, plain.read_bytes())
        from_gz = reduce_into(f"klt_report_{run}.json.gz", gzip.compress(plain.read_bytes()))
        self.assertEqual(set(from_plain), want)
        self.assertEqual(set(from_gz), want)
        self.assertEqual(from_gz, from_plain)


if __name__ == "__main__":
    unittest.main()
