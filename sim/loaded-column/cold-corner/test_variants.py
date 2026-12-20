#!/usr/bin/env python3
"""Tests for the cold-corner variant study (issue #47). Run:
    python3 sim/loaded-column/cold-corner/test_variants.py
Synthetic cases always run (no ngspice needed); the committed-evidence cases
run when results/variant_results.csv exists."""

import copy
import contextlib
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_variants as X  # noqa: E402
import gen_variant_requests as Q
import reduce_variant_results as D
import extract_vth as EV  # noqa: E402
import run_variants as RV  # noqa: E402
import variants as V  # noqa: E402

VID = "attr_crbl_5f"  # any declared cold_fresh variant works for synthetic data
PROV = {"repo_git_sha": "abc1234", "pdk_open_pdks_commit": X.LEGACY_PIN, "ngspice_version": "ngspice-46",
        "timestamp_utc": "2026-10-05T00:00:00+00:00"}


def synth(path, vid=VID, sep=0.3, drop=None, latency="1e-9", disturb="0.01", sha=None,
          no_prov=False, run_id="T1"):
    k = V.knobs(vid)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=RV.FIELDS)
        w.writeheader()
        for c, t, a in V.points(vid):
            for s in range(4):
                for p in range(16):
                    if drop == (c, t, a, s, p):
                        continue
                    bit = (p >> s) & 1
                    row = {f: "0.0" for f in RV.FIELDS}
                    row.update(PROV)
                    if no_prov:
                        row["repo_git_sha"] = ""
                    row.update(
                        variant_id=vid, variant_sha=sha or V.variant_sha(vid), run_id=run_id,
                        corner=c, temp_c=t, age_label=a, sel_row=s, stored_value=bit,
                        pattern_rows3210=format(p, "04b"), other_rows_pattern="000", status="ok",
                        reason="", latency_reason="", v_rbl_sense_v=(0.5 if bit else 0.5 + sep),
                        latency_s=(latency if bit else ""), t_sense_s_ASSUMPTION=k["t_sense_s"],
                        dv_sn_sel_read_disturb_v=disturb, dv_sn_unsel_worst_signed_v=disturb,
                        v_sn_sel_sense_v="1.0")
                    w.writerow(row)


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = X.main(args)
    return rc


def synth_run(cmd, **_kwargs):
    """ngspice stand-in: writes every case file the deck asks for, each vector
    encoding its own timestamp (rbl: flat on odd cases, falling 0.1 V/ns from
    the read on even ones), so a reading tells the instant it was taken at."""
    cur, cases = {}, []
    for line in Path(cmd[2]).read_text().splitlines():
        s = line.strip()
        if s.startswith("alterparam T_READ ="):
            cur["t_read"] = float(s.split("=")[1])
        elif s.startswith("tran "):
            cur["tstop"] = float(s.split()[2])
        elif s.startswith("wrdata "):
            cases.append((dict(cur), s.split()[1]))
    for j, (c, path) in enumerate(cases):
        rows = []
        for i in range(200):
            t = 1.02 * c["tstop"] * i / 199
            after = max(0.0, t - c["t_read"])
            sn = [0.1 * (r + 1) + 1e-3 * (t * 1e9) for r in range(4)]
            rbl = 0.9 if t < c["t_read"] or j % 2 else 0.9 - after * 1e8
            irw = [-(1e-6 * (r + 1)) - 1e-9 * (t * 1e9) for r in range(4)]
            rows.append(" ".join(f"{t:.9e} {x:.9e}" for x in sn + [rbl] + irw))
        Path(path).write_text("\n".join(rows) + "\n")
    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.csv = Path(self.d.name) / "v.csv"
        self.base = ["--variant-csv", str(self.csv), "--repro-csv", str(Path(self.d.name) / "none.csv"),
                     "--no-phase2", "--no-summary"]

    def tearDown(self):
        self.d.cleanup()

    def test_pass(self):
        synth(self.csv)
        self.assertEqual(run(self.base), 0)
        self.assertEqual(run(self.base + ["--min-separation-v", "0.25", "--require-pass", VID]), 0)

    def test_impossible_threshold_fails(self):
        synth(self.csv)
        self.assertEqual(run(self.base + ["--min-separation-v", "50"]), 2)

    def test_missing_point_fails_coverage(self):
        synth(self.csv, drop=("fs", -40, "fresh", 2, 5))
        self.assertEqual(run(self.base), 1)

    def test_missing_provenance_fails(self):
        synth(self.csv, no_prov=True)
        self.assertEqual(run(self.base), 1)

    def test_knob_drift_detected(self):
        synth(self.csv, sha="0000000000000000")
        self.assertEqual(run(self.base), 1)

    def test_small_separation_fails_criteria(self):
        synth(self.csv, sep=0.05)
        self.assertEqual(run(self.base), 0)  # reported, not a harness error
        self.assertEqual(run(self.base + ["--require-pass", VID]), 2)

    def test_slow_latency_fails(self):
        synth(self.csv, latency="2e-8")  # 20 ns > 10 ns t_sense
        self.assertEqual(run(self.base + ["--require-pass", VID]), 2)

    def test_missing_latency_fails(self):
        synth(self.csv, latency="")
        self.assertEqual(run(self.base + ["--require-pass", VID]), 2)

    def test_read_disturb_fails(self):
        synth(self.csv, disturb="-0.2")
        self.assertEqual(run(self.base + ["--require-pass", VID]), 2)

    def test_negative_control_that_passes_is_an_error(self):
        synth(self.csv, vid="nc_write_disabled", sep=0.3)
        self.assertEqual(run(self.base), 1)

    def test_negative_control_that_fails_is_ok(self):
        synth(self.csv, vid="nc_write_disabled", sep=-1.0)
        self.assertEqual(run(self.base), 0)

    def test_reproduction_detects_perturbation(self):
        synth(self.csv)
        rows = X.read_csv(self.csv)
        ref = {tuple(r[x] for x in X.KEY): dict(r) for r in rows}
        self.assertTrue(X.reproduce(rows, ref)["ok"])
        k = next(key for key, r in ref.items() if r["stored_value"] == "1")  # v_rbl 0.5
        ref[k]["v_rbl_sense_v"] = "5.000001e-01"  # one unit in the last written digit
        self.assertTrue(X.reproduce(rows, ref)["ok"])
        ref[k]["v_rbl_sense_v"] = "5.000500e-01"  # 1e-4 relative: a real difference
        self.assertFalse(X.reproduce(rows, ref)["ok"])
        ref[k]["v_rbl_sense_v"] = ""
        self.assertFalse(X.reproduce(rows, ref)["ok"])


class Harness(unittest.TestCase):
    def test_baseline_knobs_are_phase2(self):
        k = V.knobs("baseline")
        self.assertEqual(k["c_rbl_f"], RV.R.C_RBL_F)
        self.assertEqual(k["t_sense_s"], RV.R.T_SENSE_S)
        P = RV.params(k)
        P2 = RV.R.parse_params(RV.R.TEMPLATE.read_text())
        for key in ("TWPULSE", "TWSTEP", "THOLD0", "TEDGE", "TW0", "TBL_LAG", "TPRE_GAP",
                    "TREAD_PULSE", "TTAIL", "VRBL", "VDD"):
            self.assertAlmostEqual(P[key], P2[key], places=15, msg=key)
        self.assertAlmostEqual(RV.read_time(P, "fresh"), RV.R.read_time(P2, "fresh"), places=15)
        self.assertAlmostEqual(RV.read_time(P, "refresh_bound"), RV.R.read_time(P2, "refresh_bound"), places=15)

    def test_device_card_resize(self):
        _, p = RV.R.parse_design_devices()["M_RD"]
        self.assertEqual(RV.device_card(p, V.NFET, 0.42), f"{V.NFET} {p}")
        c = RV.device_card(p, V.NFET, 0.84)
        self.assertIn("W=0.84 ", c)
        self.assertIn("ad=0.2436 ", c)
        self.assertIn("pd=2.26 ", c)

    def test_every_variant_changes_at_most_declared_knobs(self):
        for v in V.VARIANTS:
            k = V.knobs(v["id"])
            diff = {x for x in k if k[x] != V.BASELINE[x]}
            self.assertEqual(diff, {x for x in v["changes"] if v["changes"][x] != V.BASELINE[x]})
            if v["class"].startswith("attribution:") and v["class"] != "attribution:forced_level":
                self.assertEqual(len(diff), 1, v["id"])

    def test_extract_vth_timeout_propagates_and_leaves_scratch_root_empty(self):
        seen_decks = []

        def timeout_stub(cmd, **kwargs):
            deck = Path(cmd[2])
            seen_decks.append(deck.is_file())
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1800))

        with tempfile.TemporaryDirectory() as root:
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(EV.subprocess, "run", side_effect=timeout_stub),
            ):
                with self.assertRaises(subprocess.TimeoutExpired):
                    EV.run((Path("/nonexistent/sky130.lib.spice"), "tt", 27))
            self.assertEqual(seen_decks, [True])
            self.assertEqual(list(Path(root).iterdir()), [])

            ok_res = subprocess.CompletedProcess(["ngspice"], 0, stdout="vt00 = 0.45\n", stderr="")
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(EV.subprocess, "run", return_value=ok_res),
            ):
                corner, temp, out, _tail = EV.run((Path("/nonexistent/sky130.lib.spice"), "tt", 27))
            self.assertEqual((corner, temp, out), ("tt", 27, {"vt00": 0.45}))
            self.assertEqual(list(Path(root).iterdir()), [])

            real_rmdir = os.rmdir
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(EV.subprocess, "run", return_value=ok_res),
                mock.patch("os.rmdir", side_effect=OSError("strict cleanup error")),
            ):
                with self.assertRaises(OSError):
                    EV.run((Path("/nonexistent/sky130.lib.spice"), "tt", 27))
            for leftover in Path(root).iterdir():
                for child in leftover.iterdir():
                    child.unlink()
                real_rmdir(leftover)

    def test_run_batch_passes_knobs_by_argument_and_leaves_the_phase2_module_alone(self):
        """t_sense / C_RBL of a non-baseline variant reach the deck, the row and
        the measurement as arguments: the Phase 2 module globals are not
        rewritten and the sense readings are taken at the variant's instant."""
        decks = []

        def stub_run(cmd, **kwargs):
            decks.append(Path(cmd[2]).read_text())
            return synth_run(cmd, **kwargs)

        phase2 = (RV.R.T_SENSE_S, RV.R.C_RBL_F)
        self.addCleanup(setattr, RV.R, "T_SENSE_S", phase2[0])
        self.addCleanup(setattr, RV.R, "C_RBL_F", phase2[1])
        for vid in ("attr_tsense_15n", "attr_crbl_5f"):
            k = V.knobs(vid)
            t_read = RV.read_time(RV.params(k), "fresh")
            batch_args = (vid, Path("/nonexistent/sky130.lib.spice"), "fs", -40, "fresh",
                          [(0b0010, 1), (0b0100, 2)], 6.0e-16, "T_RUN", PROV, 0.5e-9)
            with mock.patch.object(RV.subprocess, "run", side_effect=stub_run):
                rows = RV.run_batch(batch_args)
            self.assertEqual((RV.R.T_SENSE_S, RV.R.C_RBL_F), phase2, vid)
            self.assertRegex(decks[-1], rf"(?m)^\.param C_RBL\s*= {k['c_rbl_f']:.6e}$")
            for row in rows:
                self.assertEqual(row["status"], "ok", row["reason"])
                self.assertEqual(row["t_sense_s_ASSUMPTION"], k["t_sense_s"])
                self.assertEqual(row["c_rbl_ff_ASSUMPTION"], f"{k['c_rbl_f'] * 1e15:.3f}")
                t_sense = t_read + k["t_sense_s"]
                self.assertAlmostEqual(float(row["v_sn_sel_sense_v"]),
                                       0.1 * (row["sel_row"] + 1) + 1e-3 * (t_sense * 1e9), delta=1e-6)
            self.assertAlmostEqual(float(rows[0]["v_rbl_sense_v"]),
                                   0.9 - k["t_sense_s"] * 1e8, delta=1e-6)

    def test_run_variants_missing_case_output_and_cleanup(self):
        seen_decks = []

        def stub_run(cmd, **_kwargs):
            deck = Path(cmd[2])
            seen_decks.append(deck.is_file())
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="variant case missing\n")

        batch_args = (
            "baseline",
            Path("/nonexistent/sky130.lib.spice"),
            "tt",
            27,
            "fresh",
            [(0, 0)],
            6.0e-16,
            "T_RUN",
            PROV,
            0.5e-9,
        )
        with tempfile.TemporaryDirectory() as root:
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(RV.subprocess, "run", side_effect=stub_run),
            ):
                rows = RV.run_batch(batch_args)
            self.assertEqual(seen_decks, [True])
            self.assertEqual(list(Path(root).iterdir()), [])
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "sim_failed")
            self.assertIn("ngspice produced no output for this case", rows[0]["reason"])
            self.assertIn("variant case missing", rows[0]["reason"])

            class _Abort(BaseException):
                pass

            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(RV.subprocess, "run", side_effect=_Abort("stop")),
            ):
                with self.assertRaises(_Abort):
                    RV.run_batch(batch_args)
            self.assertEqual(list(Path(root).iterdir()), [])

            real_rmdir = os.rmdir
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(RV.subprocess, "run", side_effect=stub_run),
                mock.patch("os.rmdir", side_effect=OSError("simulated busy scratch dir")),
            ):
                rows2 = RV.run_batch(batch_args)
            self.assertEqual(rows2[0]["status"], "sim_failed")
            self.assertTrue(rows2[0]["reason"])
            for leftover in Path(root).iterdir():
                for child in leftover.iterdir():
                    child.unlink()
                real_rmdir(leftover)


class WaveformCampaign(unittest.TestCase):
    def test_sparse_grid_and_request_expansion(self):
        expected = {(v, c, t, age, s, p) for v in V.BY_ID for c, t, age in V.points(v)
                    for s in range(4) for p in range(16)}
        keys = []
        for vid, age, sel, points in Q.jobs():
            _, _, req = Q.render(vid, age, sel, points, Q.G.c_sn_farads())
            excluded = {(e["process"], e["temperature_c"]) for e in req.get("exclude", [])}
            self.assertEqual(len(req["measurements"]), 1)
            self.assertLessEqual(len(points), Q.MAX_CORNERS)
            for c in req["corners"]["process"]:
                for t in req["corners"]["temperature_c"]:
                    if (c, t) not in excluded:
                        keys.extend((vid, c, t, age, sel, int(tag[1:]))
                                    for tag in req["options"]["measurement_cases"])
        self.assertEqual((len(keys), len(set(keys))), (10176, 10176))
        self.assertEqual(set(keys), expected)

    def setUp(self):
        self.names = ["time"] + [v for p in Q.G.PATTERNS for v in Q.vectors(p)]
        self.corner = {"measurements": [
            {"case": Q.G.tag(p), "name": f"rbl_sense_{Q.G.tag(p)}", "status": "pass", "value": 0.9}
            for p in Q.G.PATTERNS]}
        # A constant waveform with independent row/pattern current sentinels.
        vals = [x for p in Q.G.PATTERNS for x in [0, 0, 0, 0, 0.9, p, p+1, p+2, p+3]]
        self.wave = {"variables": [{"index": i, "name": n} for i, n in enumerate(self.names)],
                     "plotname": "Transient Analysis", "points": [[i * 0.5e-9, *vals] for i in range(271)]}

    def measure(self):
        return D.measurements(self.corner, self.wave, V.knobs("baseline"), "fresh", 2)

    def test_case_mapping_and_current_polarity(self):
        vals = self.measure()
        for p in Q.G.PATTERNS:
            self.assertEqual(vals[p]["i_into_rbl_r2_sense_a"], p + 2)
            self.assertEqual(vals[p]["i_desel_sum_sense_a"], 3 * p + 4)
            self.assertIsNone(vals[p]["latency_s"])

    def test_missing_duplicate_and_unexpected_cases(self):
        original = self.corner["measurements"]
        for tags in (original[:-1], original[:-1] + original[:1],
                     original[:-1] + [dict(original[-1], case="p16")]):
            self.corner["measurements"] = tags
            with self.assertRaisesRegex(ValueError, "measurement case"):
                self.measure()

    def test_committed_inputs_match_generator(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            Q.main(["--outdir", d])
            with tarfile.open(HERE / "klt/grid.tar.gz") as archive:
                names = set()
                for member in archive:
                    if member.isfile():
                        name = Path(member.name).name
                        names.add(name)
                        self.assertEqual(archive.extractfile(member).read(), (root / name).read_bytes(), name)
            self.assertEqual(names, {p.name for p in root.iterdir()})
            probes = root / "probes"
            Q.main(["--probes", "--outdir", str(probes)])
            for p in probes.iterdir():
                self.assertEqual(p.read_bytes(), (HERE / "klt/probes" / p.name).read_bytes())

    def test_reduce_one_report_and_refuse_repeated_unit(self):
        job = ("attr_force_sn1_0p9", "fresh", 1, [("fs", -40)])
        name, deck, _ = Q.render(*job, Q.G.c_sn_farads())
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Q, "jobs", return_value=[job]):
            path = Path(d) / "report.json"
            wave = Path(d) / "wave.json"
            wave.write_text(json.dumps(self.wave))
            remote = {"client_klt_version": "0.10.0", "runner_klt_version": "0.10.0",
                      "job_id": "fixture", "worker_environment": {
                          "pdk_stamp_comparison": {"status": "match"},
                          "pdk": {"stamp_text": f"open_pdks {RV.PDK_OPEN_PDKS_COMMIT}"},
                          "simulator": {"version_banner": "ngspice-47"}}}
            env = {"remote": remote, "backend": {"resolved": "batch"}, "engine_version": "47",
                   "netlist_sha256": hashlib.sha256(deck.encode()).hexdigest()}
            report = {"status": "pass", "corner_count": 1, "netlist": {"path": name}, "environment": env, "corners": [
                dict(self.corner, process="fs", temperature_c=-40, status="pass", corner_id="fs",
                     artifacts={"waveform": str(wave)})]}
            path.write_text(json.dumps(report))
            rows = D.read_reports([path], "fixture", probes=True)
            self.assertEqual([r["stored_value"] for r in rows], [(p >> 1) & 1 for p in range(16)])
            self.assertTrue(all(r["variant_sha"] == V.variant_sha(job[0]) and r["status"] == "ok"
                                for r in rows))
            with self.assertRaisesRegex(ValueError, "duplicate corner"):
                D.read_reports([path, path], "fixture", probes=True)
            del env["remote"]["worker_environment"]["pdk_stamp_comparison"]
            path.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "stamp comparison"):
                D.read_reports([path], "fixture", probes=True)

    def test_bad_waveform_refused(self):
        self.wave["variables"][-1]["name"] = "different"
        with self.assertRaisesRegex(ValueError, "waveform vector"):
            self.measure()
        self.wave["variables"][-1]["name"] = self.names[-1]
        self.wave["points"].pop()
        with self.assertRaisesRegex(RuntimeError, "incomplete transient"):
            self.measure()

    def test_worker_stamps_must_match_full_pin(self):
        for status, stamp in (("mismatch", RV.PDK_OPEN_PDKS_COMMIT), ("match", X.LEGACY_PIN),
                              ("match", RV.PDK_OPEN_PDKS_COMMIT[:7]), (None, None)):
            worker = {"pdk_stamp_comparison": {"status": status}, "pdk": {"stamp_text": stamp}}
            report = {"environment": {"remote": {"worker_environment": worker}}}
            with self.assertRaises(D.D.GateError):
                D.D.gate(report)


@unittest.skipUnless(X.VARIANT_CSV.exists(), "no committed variant results")
class Committed(unittest.TestCase):
    def test_coverage_provenance_reproduction_negative_control(self):
        self.assertEqual(run(["--no-summary"]), 0)

    def test_impossible_threshold_fails(self):
        self.assertEqual(run(["--no-summary", "--min-separation-v", "50"]), 2)

    def test_every_declared_variant_has_evidence(self):
        present = set(X.latest_per_variant(X.read_csv(X.VARIANT_CSV)))
        self.assertEqual({v["id"] for v in V.VARIANTS} - present, set())

    def test_group_comparison_includes_failures_and_identifies_flip(self):
        legacy = json.loads((HERE / "results/summary_20261005T145658Z.json").read_text())["variants"]
        current = copy.deepcopy(legacy)
        changed = current["nc_write_disabled"]["points"][0]
        changed["PASS"] = True
        out = X.compare_groups(legacy, current)
        self.assertEqual(len(out["groups"]), 189)
        flip, = out["verdict_flips"]
        self.assertEqual((flip["variant_id"], flip["corner"]), ("nc_write_disabled", changed["corner"]))
        del current["baseline"]
        with self.assertRaises(ValueError):
            X.compare_groups(legacy, current)

    def test_explicit_forward_generation_and_failures(self):
        # Reuse historical case keys for selection tests only. The fixture
        # makes no simulation or numerical equivalence claim.
        def forward(rows):
            return [dict(r, run_id="FORWARD", pdk_open_pdks_commit=X.PDK_OPEN_PDKS_COMMIT) for r in rows]

        by = forward(X.read_csv(X.VARIANT_CSV))
        rr = forward(X.read_csv(X.REPRO_CSV))
        phase2 = X.read_csv(X.PHASE2_CSV)
        groups, refs, _ = X.select_generation(by, phase2, rr, "forward", "FORWARD")
        self.assertEqual(set(groups), set(V.BY_ID))
        self.assertEqual({r["run_id"] for r in refs}, {X.FORWARD_PHASE2_RUN})
        for bad in (by[:-1], by[1:] + by[1:2],
                    [dict(by[0], pdk_open_pdks_commit=X.LEGACY_PIN)] + by[1:],
                    [dict(by[0], pdk_open_pdks_commit="third")] + by[1:]):
            with self.assertRaises(ValueError):
                X.select_generation(bad, phase2, rr, "forward", "FORWARD")
        with self.assertRaises(ValueError):
            X.select_generation(by, phase2, rr[1:], "forward", "FORWARD")

    def test_phase2_cold_failure_stays_visible(self):
        p2 = [r for r in X.read_csv(X.PHASE2_CSV) if r["run_id"] == X.PHASE2_RUN_ID]
        e = X.evaluate_variant(X.PHASE2_ID, p2)
        cold = {(p["corner"], p["temp_c"], p["age"]): p for p in e["points"]}
        for age in V.AGES:
            self.assertFalse(cold[("fs", -40, age)]["PASS"])
        self.assertFalse(e["all_points_pass"])

    def test_remedy_verdicts_and_failed_variants_preserved(self):
        by = X.latest_per_variant(X.read_csv(X.VARIANT_CSV))
        ev = {v: X.evaluate_variant(v, by[v]) for v in ("rem_vwl_2p0", "rem_rwl_m0p2", "rem_wr_lvt",
                                                      "attr_rd_w_1p68", "nc_write_disabled")}
        for v in ("rem_vwl_2p0", "rem_rwl_m0p2"):
            self.assertTrue(ev[v]["covers_full_grid_both_ages"], v)
            self.assertTrue(ev[v]["all_points_pass"], v)
        for v in ("rem_wr_lvt", "attr_rd_w_1p68", "nc_write_disabled"):
            self.assertFalse(ev[v]["all_points_pass"], v)

    def test_reproduction_is_bit_identical(self):
        p2 = {tuple(r[x] for x in X.KEY): r for r in X.read_csv(X.PHASE2_CSV) if r["run_id"] == X.PHASE2_RUN_ID}
        rr = X.read_csv(X.REPRO_CSV)
        rep = X.reproduce([r for r in rr if r["run_id"] == max(x["run_id"] for x in rr)], p2)
        self.assertEqual(rep["n_bit_identical"], 256)
        self.assertTrue(rep["ok"])
        base = X.latest_per_variant(X.read_csv(X.VARIANT_CSV))["baseline"]
        rep = X.reproduce(base, p2)
        self.assertEqual(rep["n_compared"], 256)
        self.assertTrue(rep["ok"], rep)  # equal to the last written digit


if __name__ == "__main__":
    unittest.main()
