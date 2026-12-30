#!/usr/bin/env python3
"""Stdlib-only checks for the row 2e design-variant campaign (issue #507). No ngspice, PDK or klt.

Run: python3 -I sim/sense-mismatch/row2e-variant/test_row2e_variant.py
"""
from __future__ import annotations

import contextlib
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
import unittest.mock
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "loaded-column" / "cold-read"))
import cold_read  # noqa: E402  (issue #534: the cold-screen run of the same variant)
import row2e_variant as X  # noqa: E402
import _evidence_common as EC  # noqa: E402

V = "rd_w_0p84"
PRE_REGISTRATION_SHA = "c6739e35"   # the commit that holds README.md section 1 and nothing measured
RESULTS = X.RESULTS
C = X.CAMPAIGN[V]
BASELINE_KLT = X.LC / "klt"
BASELINE_DECK = X.SENSE / "sense_mismatch_centred_ref.spice"
BASELINE_REQUEST = X.SENSE / "request_row2e_centred.json"


def card(line: str) -> str:
    """The device card of one instance line with runs of whitespace collapsed: everything after
    the four nodes. (The design card carries two spaces before ``nrs`` from its continuation line.)"""
    return " ".join(line.split()[5:])


def abstract(line: str, levels: dict[str, float]) -> str:
    """One deck line with what a variant may change abstracted out: comment lines, the card of
    a read-device instance and the stored-'1' level tags and values."""
    if line.startswith("*"):
        return ""
    for key, level in levels.items():
        line = line.replace(f"_{X.M.G.sn_mv_tag(level)}_", f"_{key}_")
        line = line.replace(f")={X.M.fmt_g6(level)}", f")={key}")
    return " ".join(line.split()[:5]) + " <READ CARD>" if line.startswith("XMRD_") else line


def grade(path: Path) -> dict:
    return json.loads(path.read_text())


class Variant(unittest.TestCase):
    def test_variant_changes_only_its_declared_knob(self):
        base = dict(X.LCQ.BASELINE_KNOBS)
        got = X.knobs(V)
        self.assertEqual({k for k in base if got[k] != base[k]}, {"rd_w_um"})
        self.assertEqual((base["rd_w_um"], got["rd_w_um"]), (0.42, 0.84))
        self.assertEqual(X.VARIANTS[V]["changes"], cold_read.VARIANTS["rd_w_0p84"])
        self.assertEqual(got, cold_read.knobs("rd_w_0p84"))

    def test_read_card_is_the_resizing_rule_on_the_design_card(self):
        model, params = X.read_card(V)
        self.assertEqual((model, params), tuple(X.LCQ.device_cards(X.knobs(V))[1].split(" ", 1)))
        design_model, design_params = X.LCQ.R.parse_design_devices()["M_RD"]
        self.assertEqual(model, design_model)
        self.assertEqual(card(f"X rbl sn rwl 0 {model} {params}").split()[1:],
                         ["L=0.15", "W=0.84", "nf=1", "ad=0.2436", "as=0.2436", "pd=2.26", "ps=2.26",
                          "nrd=0.345238095238", "nrs=0.345238095238", "sa=0", "sb=0", "sd=0", "mult=1", "m=1"])
        fields = dict(re.findall(r"(\w+)=(\S+)", params))
        self.assertEqual({k: fields[k] for k in ("L", "W", "nf", "ad", "as", "pd", "ps", "nrd", "nrs")},
                         {"L": "0.15", "W": "0.84", "nf": "1", "ad": "0.2436", "as": "0.2436", "pd": "2.26",
                          "ps": "2.26", "nrd": "0.345238095238", "nrs": "0.345238095238"})
        self.assertEqual(X.LCQ.device_cards(dict(X.LCQ.BASELINE_KNOBS))[1], f"{design_model} {design_params}")

    def test_design_of_record_is_unchanged(self):
        design = X.LCQ.R.parse_design_devices()["M_RD"][1]
        self.assertRegex(design, r"\bW=0.42\b")
        self.assertRegex(design, r"\bL=0.15\b")
        self.assertIn(f"(sha256:{X.LCQ.design_sha256()})", (X.klt_dir(V) / "lc_fresh_sel0.spice").read_text())

    def test_committed_column_decks_and_requests_are_fresh(self):
        c_sn = X.LCQ.c_sn_farads()
        self.assertEqual(len(X.jobs(V)), 8)
        for job in X.jobs(V):
            deck, req = X.LCQ.job_paths(job, X.klt_dir(V))
            text, request = X.LCQ.render_job(job, c_sn)
            self.assertEqual(deck.read_text(), text, deck.name)
            self.assertEqual(req.read_text(), request, req.name)
            self.assertEqual(job["points"], X.FULL_GRID)

    def test_column_deck_differs_from_the_baseline_only_in_the_read_cards(self):
        design_card = X.LCQ.device_cards(dict(X.LCQ.BASELINE_KNOBS))[1]
        variant_card = " ".join(X.read_card(V))
        for job in X.jobs(V):
            base = (BASELINE_KLT / f"{job['name']}.spice").read_text().splitlines()
            new = (X.klt_dir(V) / f"{job['name']}.spice").read_text().splitlines()
            self.assertEqual(len(base), len(new), job["name"])
            changed = 0
            for b, n in zip(base, new):
                if b == n:
                    continue
                self.assertTrue(b.startswith("XM_RD_") and n.startswith("XM_RD_"), (b, n))
                self.assertEqual(n.replace(variant_card, design_card), b)
                changed += 1
            self.assertEqual(changed, len(X.LCQ.PATTERNS) * X.LCQ.N_ROWS, job["name"])
            self.assertEqual(json.loads((X.klt_dir(V) / f"request_{job['name']}.json").read_text()),
                             json.loads((BASELINE_KLT / f"request_{job['name']}.json").read_text()))

    def test_centred_deck_uses_the_variant_the_stated_levels_and_the_committed_reference(self):
        summary = X.column_summary_path(V, C["column_run_id"])
        deck, _req = X.centred_paths(V)
        text = deck.read_text()
        self.assertEqual(text, X.centred_deck_text(V, summary))
        model, params = X.read_card(V)
        read_lines = [line for line in text.splitlines() if line.startswith("XMRD_")]
        self.assertEqual(len(read_lines), len(X.M.centred_instances()) * X.LCQ.N_ROWS)
        self.assertEqual({card(line) for line in read_lines}, {card(f"X rbl sn rwl 0 {model} {params}")})
        self.assertIn(".param VREF_C  = 0.825097   $ ASSUMPTION", text)
        self.assertIn(".param C_SN    = 6.72741e-16", text)
        groups = X.column_groups(summary)
        ref, levels, insts = X.centred_setup(groups)
        self.assertEqual(ref, X.M.centred_reference())
        self.assertEqual(ref["reference_v"], 0.825097)
        self.assertEqual(sorted(levels), ["excluded_worst", "window_edge"])
        self.assertEqual(levels, {k: g["stored1_preread_v"]["min"]
                                  for k, g in X.M.centred_stored1_groups(groups, X.M.centred_reference()).items()})
        self.assertNotEqual(levels["window_edge"], levels["excluded_worst"])
        tokens = re.findall(r"v\(sn_(c1_z000_(\d{4})_\d+_\d)\)=(\S+)", text)
        self.assertEqual(len(tokens), 2 * X.M.CENTRED_N_COMMITTED_REPLICAS * X.LCQ.N_ROWS)
        for level in levels.values():
            self.assertEqual({value for _n, tag, value in tokens if tag == X.M.G.sn_mv_tag(level)},
                             {X.M.fmt_g6(level)})
            self.assertIn(f"*                      sn tag {X.M.G.sn_mv_tag(level)} = {level:.7f} V", text)
        self.assertEqual([i["name"] for i in insts if i["kind"] == "cell1"],
                         [f"c1_{X.M._mv_tag(0)}_{X.M.G.sn_mv_tag(level)}_{r}" for level in levels.values()
                          for r in range(X.M.CENTRED_N_COMMITTED_REPLICAS)])
        self.assertEqual([i for i in insts if i["kind"] == "cell0"],
                         [i for i in X.M.centred_instances() if i["kind"] == "cell0"])
        self.assertEqual(text.splitlines()[0],
                         f"* {deck.name} -- DESIGN VARIANT {V} of the centred-reference deck (issue #507)")
        self.assertIn("* DESIGN VARIANT rd_w_0p84 (issue #507): NOT the baseline design and NOT adopted. A candidate",
                      text)
        self.assertIn(f"run\n* {C['column_run_id']}, sha256:{C['column_summary_sha256'][:16]}...), taken by the baseline",
                      text)
        self.assertIn("* the committed 0.825097 V of the BASELINE summary, held fixed.", text)

    def test_centred_deck_keeps_every_other_device_and_level_of_the_baseline_deck(self):
        variant_levels = X.centred_setup(X.column_groups(X.column_summary_path(V, C["column_run_id"])))[1]
        new = [abstract(line, variant_levels) for line in X.centred_paths(V)[0].read_text().splitlines()]
        base = [abstract(line, X.M.centred_stored1_levels()) for line in BASELINE_DECK.read_text().splitlines()]
        self.assertEqual([line for line in new if line], [line for line in base if line])
        self.assertGreater(len(new), len(base))

    def test_centred_request_is_the_baseline_sampling_scheme_on_the_variant_deck(self):
        summary = X.column_summary_path(V, C["column_run_id"])
        req = json.loads(X.centred_paths(V)[1].read_text())
        self.assertEqual(req, X.centred_request(V, summary))
        base = json.loads(BASELINE_REQUEST.read_text())
        tags = lambda r: re.sub(r"_c1_z000_\d{4}_", "_c1_z000_SSSS_", json.dumps(r).replace(r["netlist"], "NETLIST"))
        self.assertEqual(tags(req), tags(base))
        self.assertEqual(req["netlist"], X.centred_paths(V)[0].name)


class CommittedCampaign(unittest.TestCase):
    def test_reports_are_bound_to_the_variant_decks_and_the_pdk_pin(self):
        reports = X.column_report_paths(V, C["column_run_id"])
        self.assertEqual(len(reports), 8)
        seen = set()
        for rep in reports:
            report = X.load_json(rep)
            seen.add(X.validate_column_report(report, V))
            X.RR.gate(report)
        self.assertEqual(seen, {(age, sel) for age in X.LCQ.AGES for sel in range(X.LCQ.N_ROWS)})
        report = X.load_json(self.centred_report())
        env = report["environment"]
        self.assertEqual(env["netlist_sha256"], hashlib.sha256(X.centred_paths(V)[0].read_bytes()).hexdigest())
        self.assertEqual((env["monte_carlo"]["n"], env["monte_carlo"]["seed"]),
                         (X.M.CENTRED_MC_N, X.M.CENTRED_MC_SEED))
        self.assertEqual((report["status"], report["errored"], len(report["corners"])), ("pass", 0, 1920))
        shards = env["remote"]["fleet"]
        self.assertEqual(len(shards), 12)
        for shard in shards:
            self.assertEqual(X.worker_pdk_stamp_problems({"environment": {"remote": shard}}), [])
            self.assertEqual((shard["state"], shard["exit_code"]), ("done", "0"))

    def centred_report(self) -> Path:
        return X.centred_summary_path(V, C["centred_run_id"]).with_name(
            f"klt_report_centred_{V}_{C['centred_run_id']}.json.gz")

    def test_committed_column_rows_reproduce_from_the_reports(self):
        rows = X.reduce_column_rows(V, C["column_run_id"], X.column_report_paths(V, C["column_run_id"]))
        with gzip.open(RESULTS / f"loaded_column_{V}_{C['column_run_id']}.csv.gz", "rt", newline="") as f:
            committed = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1920)
        self.assertEqual(len(committed), 1920)
        # The committed rows were reduced while HEAD was the pre-registration commit, so no
        # result of this campaign was committed before the reduction.
        self.assertEqual({r["repo_git_sha"] for r in committed}, {PRE_REGISTRATION_SHA})
        for row, want in zip(rows, committed):
            got = {k: ("" if v is None else str(v)) for k, v in row.items()}
            # The two provenance stamps a reduction takes afresh: the clock and HEAD. Every
            # measurement column is compared.
            for stamps in (got, want):
                self.assertRegex(stamps.pop("timestamp_utc"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
                self.assertRegex(stamps.pop("repo_git_sha"), r"^[0-9a-f]{7,40}$")
            self.assertEqual(got, want)

    def test_committed_column_summary_reproduces_from_its_rows(self):
        with tempfile.TemporaryDirectory() as td:
            csv_path = Path(td) / "rows.csv"
            csv_path.write_bytes(gzip.decompress(
                (RESULTS / f"loaded_column_{V}_{C['column_run_id']}.csv.gz").read_bytes()))
            out = Path(td) / "summary.json"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ResourceWarning)
                self.assertEqual(X.AL.main(["--results-csv", str(csv_path), "--run-id", C["column_run_id"],
                                            "--summary-out", str(out)]), 0)
            self.assertEqual(out.read_bytes(), X.column_summary_path(V, C["column_run_id"]).read_bytes())

    def test_committed_centred_summary_reproduces_from_its_report(self):
        # Committed pre-ratification runs replay under the status they were emitted with.
        with unittest.mock.patch.object(X.A, "PROPOSED_RANGE_STATUS", EC.HISTORICAL_PROPOSED_RANGE_STATUS):
            summary = X.reduce_centred(V, self.centred_report(), C["centred_run_id"])
            self.assertEqual(json.dumps(summary, indent=1) + "\n",
                             X.centred_summary_path(V, C["centred_run_id"]).read_text())
            self.assertEqual(summary["reference"]["reference_v"], 0.825097)
            self.assertEqual(summary["design_variant"], dict(
                id=V, changes={"rd_w_um": 0.84}, device="M_RD", why=X.VARIANTS[V]["why"], issue="#507", adopted=False,
                statement=summary["design_variant"]["statement"]))
            self.assertEqual(summary["two_a_summary"], dict(
                path=X.column_summary_path(V, C["column_run_id"]).relative_to(X.REPO).as_posix(),
                sha256=C["column_summary_sha256"], run_id=C["column_run_id"]))
            self.assertFalse(summary["claims"]["row_2e_graded"])

    def test_committed_grade_reproduces_from_the_variant_inputs(self):
        # Committed pre-ratification runs replay under the status they were emitted with.
        with unittest.mock.patch.object(X.A, "PROPOSED_RANGE_STATUS", EC.HISTORICAL_PROPOSED_RANGE_STATUS):
            committed = X.grade_path(V, C["grade_run_id"])
            recorded = grade(committed)
            self.assertEqual(hashlib.sha256(X.column_summary_path(V, C["column_run_id"]).read_bytes()).hexdigest(),
                             C["column_summary_sha256"])
            self.assertEqual(hashlib.sha256(X.centred_summary_path(V, C["centred_run_id"]).read_bytes()).hexdigest(),
                             C["centred_summary_sha256"])
            got = X.A.grade_row2e_from_files(
                X.centred_summary_path(V, C["centred_run_id"]), X.column_summary_path(V, C["column_run_id"]),
                run_id=C["grade_run_id"], expected_sha256=(C["centred_summary_sha256"], C["column_summary_sha256"]),
                variant={k: recorded["design_variant"][k] for k in ("id", "issue", "statement", "input_sha256")})
            self.assertEqual(got, recorded)
            self.assertEqual(json.dumps(got, indent=1) + "\n", committed.read_text())
            with tempfile.TemporaryDirectory() as td, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(X.A.grade_row2e_main(X.grade_argv(V, C["grade_run_id"], RESULTS, Path(td))), 0)
                written = Path(td) / committed.name
                self.assertEqual(grade(written), recorded)
                self.assertEqual(X.A.grade_row2e_main(X.grade_argv(V, C["grade_run_id"], RESULTS, Path(td))), 2)
                self.assertIn("refusing to overwrite existing evidence file", err.getvalue())

    def test_grade_refuses_a_changed_input_and_a_partial_variant(self):
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stderr(io.StringIO()) as err:
            td = Path(td)
            for src in (X.centred_summary_path(V, C["centred_run_id"]), X.column_summary_path(V, C["column_run_id"])):
                (td / src.name).write_bytes(src.read_bytes())
            argv = X.grade_argv(V, "tampered", td)
            self.assertEqual(X.A.grade_row2e_main(argv), 0)
            (td / X.grade_path(V, "tampered").name).unlink()
            path = td / X.column_summary_path(V, C["column_run_id"]).name
            path.write_bytes(path.read_bytes() + b" ")
            self.assertEqual(X.A.grade_row2e_main(argv), 1)
            self.assertEqual(X.A.grade_row2e_main(argv[:1]), 1)
            loaded = argv.index("--loaded-column-summary")
            self.assertEqual(X.A.grade_row2e_main(argv[:loaded] + argv[loaded + 2:]), 2)
            self.assertIn("give all three or none", err.getvalue())
            for bad in ("abc", f"{C['centred_summary_sha256']},short", C["centred_summary_sha256"],
                        f"{C['centred_summary_sha256'].upper()},{C['column_summary_sha256']}"):
                malformed = argv.copy()
                malformed[malformed.index("--input-sha256") + 1] = bad
                self.assertEqual(X.A.grade_row2e_main(malformed), 2)
            self.assertIn("--input-sha256 takes two 64-hex-digit SHA-256 digests, CENTRED,LOADED", err.getvalue())
            self.assertFalse(list(td.glob("row2e_grade_*.json")))
            self.assertEqual(err.getvalue().count("row 2e grade not produced"), 2)
            self.assertIn("give all three or none", err.getvalue())

    def test_grade_keeps_the_committed_reference_and_the_unchanged_criterion(self):
        recorded = grade(X.grade_path(V, C["grade_run_id"]))
        baseline = grade(X.BASELINE_GRADE)
        self.assertEqual(recorded["reference"]["reference_v"], baseline["reference"]["reference_v"])
        self.assertEqual({k: v for k, v in recorded["reference"].items() if k != "stored1_pre_read_levels_v"},
                         {k: v for k, v in baseline["reference"].items() if k != "stored1_pre_read_levels_v"})
        self.assertEqual(recorded["criterion"], baseline["criterion"])
        self.assertEqual(recorded["negative_control"], baseline["negative_control"])
        self.assertEqual(recorded["grid"]["c_rbl_f"], baseline["grid"]["c_rbl_f"])
        self.assertEqual((recorded["storage_node_capacitance"]["c_sn_ff"], baseline["storage_node_capacitance"]["c_sn_ff"]),
                         ("0.672741", "0.672741"))
        variant = recorded["design_variant"]
        self.assertEqual((variant["id"], variant["issue"]), (V, "#507"))
        self.assertIs(variant["declared_in_centred_summary"]["adopted"], False)
        self.assertEqual(variant["declared_in_centred_summary"]["changes"], X.VARIANTS[V]["changes"])
        self.assertEqual(sorted(recorded), sorted([*baseline, "design_variant"]))
        self.assertEqual(recorded["sources"]["loaded_column_summary"]["path"],
                         X.column_summary_path(V, C["column_run_id"]).relative_to(X.REPO).as_posix())

    def test_cold_groups_reproduce_the_534_cold_read_run(self):
        with gzip.open(RESULTS / f"loaded_column_{V}_{C['column_run_id']}.csv.gz", "rt", newline="") as f:
            rows = list(csv.DictReader(f))
        cold = grade(cold_read.HERE / "results" / "grades_20261203T100124Z.json")
        groups = [g for g in cold["groups"] if g["variant"] == V]
        self.assertEqual(len(groups), 4)
        for g in groups:
            rs = [r for r in rows if (r["corner"], r["temp_c"], r["age_label"]) == (g["corner"], str(g["temp_c"]), g["age"])]
            one = [r for r in rs if r["stored_value"] == "1"]
            zero = [r for r in rs if r["stored_value"] == "0"]
            self.assertEqual((len(rs), len(one), len(zero)), (64, 32, 32))
            v0 = min(float(r["v_rbl_sense_v"]) for r in zero)
            v1 = max(float(r["v_rbl_sense_v"]) for r in one)
            self.assertAlmostEqual(v0 - v1, g["separation_v"], places=9)
            self.assertAlmostEqual(v0, g["v0_min_v"], places=9)
            self.assertAlmostEqual(v1, g["v1_max_v"], places=9)
            self.assertAlmostEqual(min(float(r[f"v_sn_r{r['sel_row']}_preread_v"]) for r in one),
                                   g["min_stored1_preread_v"], places=9)

    def test_comparison_covers_all_30_points_with_both_grades(self):
        recorded = grade(X.grade_path(V, C["grade_run_id"]))
        baseline = grade(X.BASELINE_GRADE)
        rows = X.comparison(recorded, baseline)
        self.assertEqual(len(rows), 30)
        self.assertEqual(X.comparison(recorded), rows)
        self.assertEqual(sum(r["reference_inside_window"] for r in rows), 28)
        self.assertEqual([(r["corner"], r["temp_c"], r["age"]) for r in rows if not r["reference_inside_window"]],
                         [("fs", -40, "fresh"), ("fs", -40, "refresh_bound")])
        for r in rows:
            self.assertAlmostEqual(r["delta_mv"], r["variant_margin_mv"] - r["baseline_margin_mv"], places=9)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(X.main(["table", "--variant", V]), 0)
        self.assertEqual(len(out.getvalue().splitlines()), 32)
        self.assertIn("| fs/-40 C | refresh_bound | -49.3402 | -33.7414 | +15.5988 | stored1 |", out.getvalue())
        readme = (HERE / "README.md").read_text()
        start = readme.index("| Corner | Age | Baseline margin (mV) |")
        self.assertEqual(readme[start:start + len(out.getvalue())], out.getvalue())

    def test_stored1_decision_table_matches_both_grades(self):
        recorded = grade(X.grade_path(V, C["grade_run_id"]))
        baseline = grade(X.BASELINE_GRADE)
        rows = X.stored1_decisions(recorded, baseline)
        self.assertEqual(len(rows), 15)
        self.assertEqual(X.stored1_decisions(recorded), rows)
        self.assertEqual([(r["corner"], r["temp_c"]) for r in rows],
                         [(c.removesuffix("_mm"), t) for c, t in X.M.CENTRED_CORNERS])
        for r in rows:
            self.assertLessEqual(r["din_min_mv"], 0, r)
            self.assertGreater(r["din_max_mv"] - r["din_min_mv"], 100, r)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(X.main(["stored1-table", "--variant", V]), 0)
        self.assertEqual(len(out.getvalue().splitlines()), 17)
        self.assertIn("| ss/-40 C | 1017 -> 1333 | 688 -> 712 | -281 .. +57 |", out.getvalue())
        self.assertIn("| fs/-40 C | 592 -> 746 | 253 -> 146 | -188 .. +67 |", out.getvalue())
        readme = (HERE / "README.md").read_text()
        start = readme.index("| Corner | Stored '1' at the window-edge level |")
        table = readme[start:readme.index("\n\n", start) + 1]
        self.assertEqual(table.replace("**", ""), out.getvalue())

    def test_measured_verdict_is_the_recorded_shortfall(self):
        recorded = grade(X.grade_path(V, C["grade_run_id"]))
        baseline = grade(X.BASELINE_GRADE)
        g, bg = recorded["grade"], baseline["grade"]
        self.assertEqual((g["point"], g["ci_upper"], g["ci_lower"]), ("FAIL", "FAIL", "FAIL"))
        self.assertEqual((g["n_points_pass"], g["n_points_fail"], g["n_points_not_gradable"]), (0, 30, 0))
        self.assertEqual((g["n_points_separation_pass"], g["n_points_half_window_pass"]), (26, 26))
        rows = X.comparison(recorded, baseline)
        inside = [r for r in rows if r["reference_inside_window"]]
        self.assertEqual({r["limiting_state"] for r in inside}, {"stored0"})
        self.assertTrue(all(-3.0 < r["delta_mv"] < -1.0 for r in inside))
        self.assertTrue(all(r["variant_margin_mv"] < r["baseline_margin_mv"] for r in inside))
        self.assertAlmostEqual(min(r["variant_margin_mv"] for r in inside), 71.2041, places=4)
        cold = [r for r in rows if not r["reference_inside_window"]]
        self.assertTrue(all(r["baseline_margin_mv"] < r["variant_margin_mv"] < 0 for r in cold))
        worst = recorded["worst_case"]["sigma"]
        self.assertEqual((worst["corner"], worst["temp_c"]), (baseline["worst_case"]["sigma"]["corner"], -40))
        self.assertLess(abs(worst["sigma_mv"] - baseline["worst_case"]["sigma"]["sigma_mv"]), 0.5)
        for c, b in zip(recorded["corners"], baseline["corners"]):
            self.assertLess(abs(c["latch_offset"]["sigma_mv"] - b["latch_offset"]["sigma_mv"]), 0.75)
            for level, v in c["end_to_end_at_reference"]["stored1"].items():
                w = b["end_to_end_at_reference"]["stored1"][level]
                self.assertLess(v["din_max_mv"] - v["din_min_mv"], w["din_max_mv"] - w["din_min_mv"], (c["corner"], level))
            self.assertLessEqual(c["end_to_end_at_reference"]["stored0"]["errors"],
                                 b["end_to_end_at_reference"]["stored0"]["errors"] + 1)
        by = lambda d, corner, temp: next(x for x in d["corners"] if (x["corner"], x["temp_c"]) == (corner, temp))
        self.assertEqual(by(recorded, "ss_mm", -40)["end_to_end_at_reference"]["stored1"]["window_edge"]["correct"], 1333)
        self.assertEqual(by(baseline, "ss_mm", -40)["end_to_end_at_reference"]["stored1"]["window_edge"]["correct"], 1017)
        self.assertEqual(by(recorded, "fs_mm", -40)["end_to_end_at_reference"]["stored1"]["excluded_worst"]["correct"], 146)
        self.assertEqual(by(baseline, "fs_mm", -40)["end_to_end_at_reference"]["stored1"]["excluded_worst"]["correct"], 253)
        self.assertEqual([e["corner"] for e in recorded["unresolved_tail"]["goodness_of_fit_exceptions"]], ["fs_mm"])


if __name__ == "__main__":
    unittest.main()
