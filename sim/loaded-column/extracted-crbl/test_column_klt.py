#!/usr/bin/env python3
"""Stdlib-only checks for sim/loaded-column/extracted-crbl/ (issue #88).

No ngspice, PDK or klt. Run: python3 -I sim/loaded-column/extracted-crbl/test_column_klt.py
"""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_column_klt as X  # noqa: E402
import gen_column_klt as G  # noqa: E402

R = G.R
RUNS = sorted(p for p in (HERE / "results").glob("*") if p.is_dir()) if (HERE / "results").is_dir() else []
# issue #462: runs analysed before the c_sn_ff fix carry the constant 0.605354 in that column
# (right for every pre244 deck, wrong for every p244 variant but ref_crbl_10f). sim/ is
# append-only, so those files are not regenerated; only this column is excluded from their
# reproduction comparison, and the regenerated column is checked against the decks instead.
C_SN_CONSTANT_RUNS = {"20261029T203633Z"}


def lines(text: str, prefix: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.startswith(prefix)]


def deck_c_sn_ff(era: str, vid: str, age: str) -> str:
    """`.param C_SN` of a committed deck, in fF to the analyzer's 6 decimals: the value simulated."""
    deck = G.era_decks(era) / f"{vid}_{age}.spice"
    m = re.search(r"^\.param C_SN = ([0-9.e+-]+)", deck.read_text(), re.M)
    return f"{float(m.group(1)) * 1e15:.6f}"


def without_c_sn(text: str) -> str:
    """cases.csv text with only the c_sn_ff column dropped."""
    rows = list(csv.DictReader(text.splitlines()))
    for r in rows:
        del r["c_sn_ff"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=[f for f in X.FIELDS if f != "c_sn_ff"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


class Generator(unittest.TestCase):
    def test_committed_decks_not_stale(self):
        self.assertEqual(G.main(["--check"]), 0, "run gen_column_klt.py")

    def test_extracted_c_rbl_is_the_cited_json_value(self):
        d = json.loads(G.PARASITICS_SUMMARY.read_text())
        v = d["comparison"]["c_rbl"]["extracted_4row_worst_total_ff"]
        self.assertAlmostEqual(v, 0.955559, places=6)
        self.assertEqual(v, max(c["total_ff"] for c in d["per_column"]["rbl"].values()))
        self.assertEqual(G.extracted_provenance()["netlist_sha256"],
                         "6469896a403d9da6ba5f7d0ba10616fd0aa1a04470699460893c67b8e44f9e1f")
        self.assertEqual(G.extracted_provenance("pre244")["value_ff"], 0.859179)
        for vid in ("crbl_ext4row", "crbl_ext4row_layoutcard", "nc_write_disabled_ext4row"):
            self.assertEqual(G.variants()[vid]["c_rbl_f"], v * 1e-15)
            self.assertEqual(G.variants()[vid]["c_rbl_label"], "EXTRACTED-4-ROW")

    def test_c_rbl_is_the_whole_bitline_load_not_additive(self):
        for vid, spec in G.variants().items():
            for age in G.AGES:
                net = G.build_netlist(vid, age)
                self.assertEqual(lines(net, ".param C_RBL"), [f".param C_RBL = {G._fmt(spec['c_rbl_f'])}"])
                crbl = lines(net, "crbl_")
                self.assertEqual(len(crbl), 64)
                self.assertTrue(all(ln.split()[2:] == ["0", "{C_RBL}"] for ln in crbl))
                # no other capacitor touches any rbl node
                for ln in net.splitlines():
                    if ln.lower().startswith("c") and not ln.startswith("crbl_"):
                        self.assertNotIn(" rbl_", ln)

    def test_each_case_is_the_phase2_column(self):
        devs = R.parse_design_devices()
        net = G.build_netlist("crbl_ext4row", "fresh")
        for c in G.cases():
            t = c["tag"]
            wr = [ln for ln in lines(net, "XM_WR_") if ln.split()[0].endswith("_" + t)]
            rd = [ln for ln in lines(net, "XM_RD_") if ln.split()[0].endswith("_" + t)]
            self.assertEqual(len(wr), 4)
            self.assertEqual(len(rd), 4)
            for r in range(4):
                w = next(ln.split() for ln in wr if ln.startswith(f"XM_WR_{r}_0_{t}"))
                d = next(ln.split() for ln in rd if ln.startswith(f"XM_RD_{r}_0_{t}"))
                self.assertEqual(w[1:5], [f"sn{r}_{t}", f"wl_{r}", f"blp{c['pattern']:02d}", "GND"])
                self.assertEqual(d[1:5], [f"rbl_{t}", f"sn{r}_{t}", "rwls" if r == c["sel"] else "rwld", "GND"])
                self.assertEqual(w[5:], " ".join(devs["M_WR"]).split())
                self.assertEqual(d[5:], " ".join(devs["M_RD"]).split())
        self.assertEqual(len(lines(net, "XM_")), 64 * 8)

    def test_layout_card_changes_only_diffusion_fields(self):
        a = G.build_netlist("crbl_ext4row", "fresh").splitlines()
        b = G.build_netlist("crbl_ext4row_layoutcard", "fresh").splitlines()
        self.assertEqual(len(a), len(b))
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertEqual(len(diff), 64 * 8 + 2)  # every bitcell device + two header comment lines
        for x, y in diff:
            if x.startswith("*"):
                continue
            self.assertIn("ad=0.1218 as=0.1218 pd=1.42 ps=1.42", x)
            self.assertIn("ad=0.1974 as=0.1974 pd=1.78 ps=1.78", y)
            self.assertEqual(x.replace("ad=0.1218 as=0.1218 pd=1.42 ps=1.42", ""),
                             y.replace("ad=0.1974 as=0.1974 pd=1.78 ps=1.78", ""))

    def test_negative_control_disables_only_the_write(self):
        a = G.build_netlist("crbl_ext4row", "fresh").splitlines()
        b = G.build_netlist("nc_write_disabled_ext4row", "fresh").splitlines()
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertIn((".param VWL = {VDD}", ".param VWL = 0"), diff)
        self.assertTrue(all(x.startswith("*") or x.startswith(".param VWL") for x, _ in diff))

    def test_reference_is_the_contract_value(self):
        self.assertEqual(G.variants()["ref_crbl_10f"]["c_rbl_f"], 10e-15)
        self.assertEqual(G.variants()["crbl_2f"]["c_rbl_label"], "ASSUMPTION (mid-point)")

    def test_c_sn_follows_the_deck_rule_per_era(self):
        csn, _ = R.load_extracted_c_sn(R.EXTRACT_JSON, "sn")
        self.assertNotEqual(csn, G.PHASE2_C_SN_FF)
        for vid, spec in G.variants().items():
            want = G.PHASE2_C_SN_FF if spec["cls"] == "reproduction" else csn
            self.assertEqual(G.c_sn_ff(vid), want, vid)
            # every deck of the pre-#244 era used the then-extracted value, which is the Phase 2 one
            self.assertEqual(G.c_sn_ff(vid, "pre244"), G.PHASE2_C_SN_FF, vid)

    def test_measurement_instants_match_phase2_measure(self):
        P = G.timing()
        for age in G.AGES:
            tr = R.read_time(P, age)
            for sel in range(4):
                m = G.meas_points(P, age, sel)
                self.assertAlmostEqual(m["rs"][2], tr + R.T_SENSE_S, delta=1e-15)
                self.assertAlmostEqual(m["rf"][2], tr - 0.2e-9, delta=1e-15)
                self.assertAlmostEqual(m["pr0"][2], tr - P["TPRE_GAP"] - 0.5e-9, delta=1e-15)
                self.assertAlmostEqual(m["en0"][2], tr + P["TREAD_PULSE"] + P["TTAIL"] - 0.5e-9, delta=1e-15)
                self.assertAlmostEqual(m["aw"][2], P["THOLD0"] - 0.5e-9, delta=1e-15)
                self.assertAlmostEqual(m["wo"][2], P["TW0"] + sel * P["TWSTEP"] + P["TWPULSE"], delta=1e-15)
            self.assertLess(G.t_late(P, age), G.t_stop(P, age))

    def test_measurement_instants_come_from_the_shared_sample_times(self):
        P = G.timing()
        for age in G.AGES:
            T = R.sample_times(P, R.read_time(P, age), R.T_SENSE_S)
            for sel in range(4):
                m = G.meas_points(P, age, sel)
                self.assertEqual(m["wo"][2], T["t_wl_off"][sel])
                self.assertEqual(m["aw"][2], T["t_after_write"])
                self.assertEqual(m["ss"][2], T["t_sense"])
                self.assertEqual(m["rf"][2], T["t_rbl_preread"])
                self.assertEqual(m["rs"][2], T["t_sense"])
                self.assertEqual(m["re"][2], T["t_rbl_end"])
                for r in range(4):
                    self.assertEqual(m[f"pr{r}"][2], T["t_preread"])
                    self.assertEqual(m[f"en{r}"][2], T["t_end"])
        real = R.sample_times

        def shifted(P_, t_read, t_sense_s):
            T = real(P_, t_read, t_sense_s)
            T["t_rbl_end"] += 1e-9
            return T

        with mock.patch.object(R, "sample_times", shifted):
            req = G.build_request("crbl_ext4row", "fresh", "grid")
        t_end = real(P, R.read_time(P, "fresh"), R.T_SENSE_S)["t_rbl_end"] + 1e-9
        cards = {m["spice"] for m in req["measurements"] if m["name"].startswith("re_")}
        self.assertEqual(len(cards), 64)
        self.assertTrue(all(c.endswith(f"AT={t_end:.9e}") for c in cards), cards)

    def test_requests_are_batch_lowercase_and_scoped(self):
        for vid, age, scope in G.REQUESTS:
            r = G.build_request(vid, age, scope)
            self.assertEqual(r["backend"], "batch")
            self.assertEqual(r["corners"], G.SCOPES[scope])
            self.assertEqual(len(r["measurements"]), 64 * 15)
            self.assertTrue(all(m["name"] == m["name"].lower() for m in r["measurements"]))
            self.assertNotIn("uic", r["analysis"]["args"])  # Phase 2 used .ic with an op point
        self.assertIn(("fs", -40), [(c, t) for c in G.SCOPES["grid"]["process"] for t in G.SCOPES["grid"]["temperature_c"]])
        self.assertIn(("ss", -40), [(c, t) for c in G.SCOPES["grid"]["process"] for t in G.SCOPES["grid"]["temperature_c"]])


def fake_report(vid: str, age: str, lat_reached: bool = True, status: str = "pass") -> dict:
    P = G.timing()
    tr = G.t_read(P, age)
    meas = []
    for c in G.cases():
        t, s = c["tag"], (c["pattern"] >> c["sel"]) & 1
        for n, (_k, _r, _at) in G.meas_points(P, age, c["sel"]).items():
            val = 0.9
            if n == "rs":
                val = 0.5 if s else 0.85
            meas.append({"name": f"{n}_{t}", "value": val})
        meas.append({"name": f"lat_{t}", "value": (tr + 1e-9) if (lat_reached and s) else G.t_late(P, age) + 1e-11})
    return {"netlist": {"path": f"sim/loaded-column/extracted-crbl/decks/{vid}_{age}.spice"},
            "status": status, "corner_count": 1, "errored": 0,
            "environment": {"engine_version": "46", "netlist_sha256": "x",
                            "remote": {"job_id": "klt-sim-test", "bucket": "secret-bucket-name"}},
            "provenance": {"klt_version": "0.6.0"},
            "corners": [{"process": "fs", "temperature_c": -40, "status": status, "measurements": meas}]}


class Analyzer(unittest.TestCase):
    def test_case_rows_and_latency_not_reached(self):
        rows = X.case_rows(fake_report("crbl_ext4row", "fresh", lat_reached=False), "T")
        self.assertEqual(len(rows), 64)
        self.assertTrue(all(r["status"] == "ok" for r in rows))
        self.assertTrue(all(r["latency_s"] == "" and r["latency_reason"] for r in rows))
        e = X.AV.evaluate_point("x", rows, G.T_SENSE_S, 0.0)
        self.assertAlmostEqual(e["worst_case_separation_v"], 0.35)
        self.assertFalse(e["criteria"]["latency"])
        self.assertFalse(e["PASS"])
        rows = X.case_rows(fake_report("crbl_ext4row", "fresh", lat_reached=True), "T")
        e = X.AV.evaluate_point("x", rows, G.T_SENSE_S, 0.0)
        self.assertTrue(e["PASS"])
        self.assertAlmostEqual(e["latency_stored1_s"]["max"], 1e-9, delta=1e-15)

    def test_failed_corner_is_kept_as_sim_failed(self):
        rows = X.case_rows(fake_report("crbl_2f", "refresh_bound", status="error"), "T")
        self.assertTrue(all(r["status"] == "sim_failed" and r["reason"] for r in rows))
        e = X.AV.evaluate_point("x", rows, G.T_SENSE_S, 0.0)
        self.assertFalse(e["PASS"])

    def test_ingest_redacts_bucket_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "r.json"
            src.write_text(json.dumps(fake_report("crbl_2f", "fresh")))
            old = X.RESULTS
            X.RESULTS = Path(td) / "results"
            try:
                self.assertEqual(X.ingest([str(src)], "C"), 0)
                out = X.read_gz(X.RESULTS / "C" / "klt_report_crbl_2f_fresh.json.gz")
                self.assertNotIn("secret-bucket-name", out)
                self.assertIn("<redacted-bucket>", out)
                self.assertEqual(X.ingest([str(src)], "C"), 2)
            finally:
                X.RESULTS = old

    def test_era_is_detected_from_deck_sha(self):
        import hashlib
        def rep(era):
            deck = G.era_decks(era) / "crbl_2f_fresh.spice"
            r = fake_report("crbl_2f", "fresh")
            r["environment"]["netlist_sha256"] = hashlib.sha256(deck.read_bytes()).hexdigest()
            return r
        self.assertEqual(X.detect_era([rep("pre244")]), "pre244")
        self.assertEqual(X.detect_era([rep("p244")]), "p244")

    def test_reference_deck_keeps_phase2_c_sn_and_others_use_current(self):
        self.assertIn(f".param C_SN = {G.PHASE2_C_SN_FF * 1e-15:.6e}", G.build_netlist("ref_crbl_10f", "fresh"))
        csn, _ = R.load_extracted_c_sn(R.EXTRACT_JSON, "sn")
        self.assertIn(f".param C_SN = {csn * 1e-15:.6e}", G.build_netlist("crbl_ext4row", "fresh"))

    def test_case_rows_c_sn_is_the_deck_value_of_each_era(self):
        for era in G.ERAS:
            for vid in G.variants(era):
                for age in G.AGES:
                    rows = X.case_rows(fake_report(vid, age), "T", era)
                    self.assertEqual({r["c_sn_ff"] for r in rows}, {deck_c_sn_ff(era, vid, age)}, f"{era}/{vid}/{age}")

    def test_unknown_report_rejected(self):
        with self.assertRaises(ValueError):
            X.report_name({"netlist": {"path": "x/sense_stage.spice"}})


@unittest.skipUnless(RUNS, "no committed fleet run yet")
class Committed(unittest.TestCase):
    def test_summary_reproduces_from_committed_reports(self):
        for run in RUNS:
            with tempfile.TemporaryDirectory() as td:
                d = Path(td) / run.name
                d.mkdir()
                for p in run.glob("klt_report_*.json.gz"):
                    shutil.copy(p, d / p.name)
                rc = X.analyze(d)
                want = json.loads((run / "summary.json").read_text())
                self.assertEqual(rc, 1 if want["errors"] else 0)
                for n in ("cases.csv.gz", "summary.json"):
                    # Compare decompressed content: the raw .gz bytes depend on the
                    # runner's zlib/Python build, not on the evidence.
                    got = X.read_gz(d / n) if n.endswith(".gz") else (d / n).read_text()
                    want_txt = X.read_gz(run / n) if n.endswith(".gz") else (run / n).read_text()
                    if n == "cases.csv.gz" and run.name in C_SN_CONSTANT_RUNS:
                        # issue #462: the exclusion is only honest while the committed column
                        # is that constant; a regenerated (correct) file must be compared whole.
                        committed = list(csv.DictReader(want_txt.splitlines()))
                        self.assertEqual({r["c_sn_ff"] for r in committed}, {f"{G.PHASE2_C_SN_FF:.6f}"})
                        got, want_txt = without_c_sn(got), without_c_sn(want_txt)
                    self.assertEqual(got, want_txt, f"{run.name}/{n}")
                # issue #462: the regenerated c_sn_ff is the deck's .param C_SN, whichever the era
                era = X.detect_era([X.load_json(p) for p in sorted(run.glob("klt_report_*.json.gz"))])
                got_rows = list(csv.DictReader(X.read_gz(d / "cases.csv.gz").splitlines()))
                self.assertEqual({(r["variant_id"], r["age_label"], r["c_sn_ff"]) for r in got_rows},
                                 {(v, a, deck_c_sn_ff(era, v, a)) for (v, a, _s) in G.REQUESTS}, run.name)

    def test_refuses_to_overwrite(self):
        self.assertEqual(X.analyze(RUNS[-1]), 2)

    def test_claims_and_coverage(self):
        for run in RUNS:
            s = json.loads((run / "summary.json").read_text())
            self.assertFalse(s["claims"]["spec_changed"])
            self.assertFalse(s["claims"]["n_rows_ratified"])
            self.assertFalse(s["claims"]["real_periphery_used"])
            self.assertEqual(s["c_rbl_source"]["key"], "comparison.c_rbl.extracted_4row_worst_total_ff")
            self.assertTrue(s["negative_control"]["behaves_as_expected"])
            rows = list(csv.DictReader(X.read_gz(run / "cases.csv.gz").splitlines()))
            want = sum(64 * len(X.expected_points(v, a)) for (v, a, _s) in G.REQUESTS)
            self.assertEqual(len(rows), want)


if __name__ == "__main__":
    unittest.main()
