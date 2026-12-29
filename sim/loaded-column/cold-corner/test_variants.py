#!/usr/bin/env python3
"""Tests for the cold-corner variant study (issue #47). Run:
    python3 sim/loaded-column/cold-corner/test_variants.py
Synthetic cases always run (no ngspice needed); the committed-evidence cases
run when results/variant_results.csv exists."""

import copy
import contextlib
import csv
import datetime
import fcntl
import gzip
import hashlib
import io
import json
import math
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
import verify_worker_probes as W
import fleet_attempts as FA
import fleet_reports as FR  # noqa: E402
import record_fleet_campaign  # noqa: E402
import submit_fleet_set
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

    def test_gate_variant_typo_is_a_gate_failure(self):
        synth(self.csv)
        ok = self.base + ["--min-separation-v", "0.25", "--gate-variants", VID]
        self.assertEqual(run(ok), 0)
        self.assertEqual(run(self.base + ["--min-separation-v", "0.25", "--gate-variants", VID[:-1]]), 2)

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


def synthetic_waveform(variant, age):
    """A full transient with an independent sense scalar and current sentinels."""
    names = ["time"] + [v for p in Q.G.PATTERNS for v in Q.vectors(p)]
    corner = {"measurements": [
        {"case": Q.G.tag(p), "name": f"rbl_sense_{Q.G.tag(p)}", "status": "pass", "value": 0.9}
        for p in Q.G.PATTERNS]}
    values = [x for p in Q.G.PATTERNS for x in (0, 0, 0, 0, 0.9, p, p + 1, p + 2, p + 3)]
    params = Q.G.params(V.knobs(variant))
    stop = Q.G.R.case_tstop(params, Q.G.read_time(params, age))
    steps = math.ceil(stop / Q.G.TMAX_S)
    wave = {"variables": [{"index": i, "name": name} for i, name in enumerate(names)],
            "plotname": "Transient Analysis", "points": [[i * stop / steps, *values] for i in range(steps + 1)]}
    return corner, wave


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
        self.corner, self.wave = synthetic_waveform("baseline", "fresh")
        self.names = [v["name"] for v in self.wave["variables"]]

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

    def test_record_attached_and_ordinary_jobs_and_retry_after_publication_failure(self):
        F = record_fleet_campaign
        jobs = {stem: job for stem, job in F.jobs_by_request().items()
                if job[0:2] == ("baseline", "fresh") and job[2] in (0, 1)}
        requests = FR.grid_requests()
        row_count = 16 * sum(len(job[3]) for job in jobs.values())
        with tempfile.TemporaryDirectory() as root, mock.patch.object(F, "jobs_by_request", return_value=jobs), \
                mock.patch.multiple(F, VARIANT_ROWS=row_count, PHASE2_ROWS=row_count):
            root = Path(root)
            wave = root / "waveform.json"
            wave.write_text(json.dumps(self.wave))
            raw = root / "waveform.raw"
            raw.write_bytes(b"synthetic raw")
            for i, stem in enumerate(jobs):
                request = requests[stem]
                member = root / stem
                member.mkdir()
                job_id = facts_job(i)
                report = worker_report(job_id, RV.PDK_OPEN_PDKS_COMMIT, request=request)
                if i:
                    report["netlist"] = {"path": None, "scope": "external"}
                remote = report["environment"]["remote"]
                remote.update(client_submitted_at=None if i else "2026-12-01T00:00:00Z",
                              client_status_terminal_at=f"2026-12-01T00:05:0{i}Z",
                              instance_type=None if i else "example")
                for c in report["corners"]:
                    c.update(self.corner, artifacts={"waveform": str(wave), "raw": str(raw), "raw_bytes": raw.stat().st_size})
                (member / "report.json").write_text(json.dumps(report))
                (member / "batch-receipt.json").write_text(json.dumps({
                    "job_id": job_id, "request_sha256": request.canonical_sha256,
                    "netlist_sha256": request.netlist_sha256}))
                write_submit_log(member, request, job_id)
            output = root / "record"
            args = ["--run-id", "test", "--reports", str(root), "--out", str(output)]
            with mock.patch.object(F, "write_receipt", side_effect=OSError("publication interrupted")), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(F.main(args), 1)
            self.assertFalse(output.exists())
            self.assertEqual(list(root.glob(".record-*")), [])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(F.main(args), 0)
            receipt = json.loads((output / "receipt.json").read_bytes())
            self.assertEqual(receipt["requests"], 2)
            self.assertIsNone(receipt["submitted_first"])
            self.assertEqual(receipt["terminal_last"], "2026-12-01T00:05:01Z")
            self.assertEqual({f["netlist"] for f in receipt["reports"]},
                             {requests[stem].netlist for stem in jobs})
            self.assertEqual(receipt["instance_types"], ["example"])
            for name, info in receipt["rows"].items():
                self.assertEqual(info, W.file_record(output / name))
            self.assertEqual(len(X.read_csv(output / "variant-rows.csv")), row_count)
            self.assertEqual(len(X.read_csv(output / "phase2-rows.csv")), row_count)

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
        for row in out["groups"]:
            self.assertEqual(set(row["numeric"]), set(X.COMPARED_NUMERIC))
            self.assertEqual(row["separation_delta_v"], row["numeric"]["worst_case_separation_v"]["delta"])
        self.assertEqual(out["negative_controls"]["nc_write_disabled"]["legacy"],
                         {"all_points_fail": True, "all_separations_negative": True})
        self.assertEqual(out["negative_controls"]["nc_write_disabled"]["forward"]["all_points_fail"], False)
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
        by, _, _ = X.select_generation(X.read_csv(X.VARIANT_CSV), X.read_csv(X.PHASE2_CSV),
                                       X.read_csv(X.REPRO_CSV), "legacy", None)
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
        rep = X.reproduce([r for r in rr if r["run_id"] == X.LEGACY_REPRO_RUN], p2)
        self.assertEqual(rep["n_bit_identical"], 256)
        self.assertTrue(rep["ok"])
        base = X.select_generation(X.read_csv(X.VARIANT_CSV), X.read_csv(X.PHASE2_CSV), rr, "legacy", None)[0]["baseline"]
        rep = X.reproduce(base, p2)
        self.assertEqual(rep["n_compared"], 256)
        self.assertTrue(rep["ok"], rep)  # equal to the last written digit


FIXTURE_WAVE = "b" * 64


def worker_report(job, pin, status="pass", request=None):
    """The native fields used to bind a job to its worker, inputs and corner units."""
    points = request.points if request else [("ss", -40)]
    return {"status": status, "corner_count": len(points),
            "netlist": {"path": request.netlist if request else "probe.spice"},
            "corners": [{"corner_id": f"{c}/novdd/{t}C", "process": c, "temperature_c": t, "status": status}
                        for c, t in points],
            "environment": {"backend": {"resolved": "batch"}, "engine_version": "47",
                            "netlist_sha256": request.netlist_sha256 if request else "a" * 64,
                            "models_lib_sha256": FR.MODELS_LIB_SHA256, "remote": {
                "job_id": job, "state": "done", "client_klt_version": "0.10.0", "runner_klt_version": "0.10.0",
                "runner_models_lib_sha256": FR.MODELS_LIB_SHA256, "models_lib_comparison": {"status": "match"},
                "netlist_closure_verified_by": "worker",
                "runner_netlist_closure": [{"sha256": request.netlist_sha256 if request else "a" * 64}],
                "worker_environment": {"pdk": {"stamp_text": f"open_pdks {pin}"},
                                       "simulator": {"version_banner": "ngspice-47"},
                                       "pdk_stamp_comparison": {"status": "match"}}}}}


def gzipped(obj):
    raw = json.dumps(obj).encode()
    return raw, gzip.compress(raw, mtime=0)


def tar_of(members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(data), 0
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def csv_bytes(head, rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(head)
    writer.writerows(rows)
    return out.getvalue().encode()


class EvidenceRegistration(unittest.TestCase):
    """Issue #301: the staged fleet-evidence registration (check_evidence_index.py).

    A synthetic worker-probe receipt and campaign with the exact recorded shape
    are accepted. A probe that is not the committed local waveform, a wrong-pin
    or missing report, altered appended rows and an unregistered run are each
    refused. The archived reports are gzipped while the receipt hashes the
    native JSON, so acceptance also pins that the two are compared after
    decompression."""

    RUN = "20990101T000000Z"
    def setUp(self):
        import check_evidence_index as C
        self.C = C
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        res = Path(td.name) / "results"
        res.mkdir()
        patch = mock.patch.multiple(
            C, RES=res, FORWARD_RUN=self.RUN, FORWARD_SUMMARY_STAMP=self.RUN,
            FORWARD_DIR=res / f"forward_{self.RUN}", FORWARD_SUMMARY=f"summary_{self.RUN}.json",
            FORWARD_PASS_FAIL=f"pass_fail_{self.RUN}.csv", WORKER_PROBES=res / f"worker_probes_{self.RUN}",
            RUN_IDS={**C.RUN_IDS, self.RUN: C.FORWARD_ROWS})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(C.fails.clear)
        C.fails.clear()
        self.res = res

    def campaign(self, pin=None, change_report=None, change_submission=None, wait=600):
        C = self.C
        pin = pin or C.FORWARD_OPEN_PDKS
        C.FORWARD_DIR.mkdir()
        facts, members = [], []
        native = self.campaign_analysis()
        for i, (stem, request) in enumerate(FR.grid_requests().items()):
            job, name = facts_job(i), f"{stem}/report.json.gz"
            report = worker_report(job, pin, request=request)
            for c in report["corners"]:
                c["artifacts"] = {"raw_bytes": 8}
                c["measurements"] = native[stem, c["process"], c["temperature_c"]]
            if change_report:
                change_report(report)
            raw, zipped = gzipped(report)
            submission = {"job_id": job, "request_sha256": request.canonical_sha256, "netlist_sha256": request.netlist_sha256}
            if change_submission:
                change_submission(submission)
            receipt, zipped_receipt = gzipped(submission)
            receipt_name = f"{stem}/batch-receipt.json.gz"
            members.append((receipt_name, zipped_receipt))
            capacity_name = f"{stem}/capacity.json.gz"
            capacity, compressed = gzipped({"settings": FA.settings(request, wait), "upload": uploading(job)})
            members.append((capacity_name, compressed))
            facts.append({"request": stem, "job_id": job, "netlist": request.netlist,
                          "capacity_wait_s": 600, "capacity_evidence": {
                              "name": capacity_name, "bytes": len(capacity), "sha256": FR.sha(capacity)},
                          "attempts": {job: "returned"}, "prior_records": [],
                          "submission": {"name": receipt_name, "bytes": len(receipt), "sha256": FR.sha(receipt)},
                          "request_sha256": request.request_sha256, "submitted_request_sha256": request.canonical_sha256,
                          "netlist_sha256": request.netlist_sha256,
                          "corners": [{k: c[k] for k in ("corner_id", "process", "temperature_c", "status")}
                                      | {"artifacts": {kind: {"bytes": 8, "sha256": FIXTURE_WAVE}
                                                       for kind in ("waveform", "raw")}}
                                      for c in report["corners"]],
                          "runner_models_lib_sha256": FR.MODELS_LIB_SHA256, "models_lib_comparison": "match",
                          "report": {"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}})
            members.append((name, zipped))
            if i == 0:
                prior = facts_job(1000)
                facts[-1]["attempts"][prior] = "failed"
                members.append((f"{stem}/settled-jobs/{prior}", b"failed\n"))
        (C.FORWARD_DIR / "reports.tar").write_bytes(tar_of(members))
        receipt = {"backend": "batch", "run_id": self.RUN, "client_klt_version": "0.10.0",
                   "pdk_open_pdks_commit": pin, "capacity_wait_s": 600,
                   "grid_archive_sha256": C.sha(C.HERE / "klt/grid.tar.gz"), "harness_sha256": C.harness_hashes(),
                   "requests": len(facts), "corners": C.GRID_CORNERS, "units_by_age": dict(C.GRID_UNITS_BY_AGE),
                   "runner_klt_versions": ["0.10.0"],
                   "ngspice_versions": ["** ngspice-47 : Circuit level simulation program"],
                   "worker_pdk_stamps": [C.STAMP],
                   "rows": {name: {"sha256": hashlib.sha256((C.FORWARD_DIR / name).read_bytes()).hexdigest()}
                            for name in ("variant-rows.csv", "phase2-rows.csv", "reports.tar")},
                   "reports": facts}
        (C.FORWARD_DIR / "receipt.json").write_text(json.dumps(receipt))

    def campaign_analysis(self):
        C = self.C
        legacy = X.read_csv(X.VARIANT_CSV)
        reference = {tuple(r[k] for k in X.KEY): r for r in X.read_csv(X.PHASE2_CSV)
                     if r["run_id"] == X.FORWARD_PHASE2_RUN}
        tagged = {"run_id": self.RUN, "pdk_open_pdks_commit": C.FORWARD_OPEN_PDKS, "ngspice_version": "ngspice-47"}
        forward, comparison = [], []
        for row in legacy:
            updated = row | tagged
            if row["variant_id"] == "baseline":
                baseline = reference[tuple(row[k] for k in X.KEY)]
                updated.update({field: baseline[field] for field in X.MEASURED})
                comparison.append(baseline | tagged)
            elif (row["variant_id"], row["corner"], row["temp_c"], row["age_label"]) == (
                    "attr_vwl_2p0", "fs", "-40", "fresh"):
                # Exercise numeric deltas, changed criteria and verdict flips.
                updated["v_rbl_sense_v"] = "0.9"
            forward.append(updated)
        units, native = {}, {}
        for i, (stem, request) in enumerate(FR.grid_requests().items()):
            for c, t in request.points:
                units[request.variant, c, str(t), request.age, str(request.selected_row)] = (i, stem, request, c, t)
        for row in forward + comparison:
            variant = row.get("variant_id") or "baseline"
            i, stem, request, c, t = units[variant, row["corner"], row["temp_c"], row["age_label"], row["sel_row"]]
            row["notes"] = (f"klt batch {facts_job(i)}, client 0.10.0; {request.netlist} sha256:{request.netlist_sha256}; "
                            f"{c}/novdd/{t}C waveform sha256:{FIXTURE_WAVE}; fixture")
            tag = Q.G.tag(int(row["pattern_rows3210"], 2))
            native.setdefault((stem, c, t), {})[tag] = {"name": f"rbl_sense_{tag}", "case": tag, "status": "pass",
                                                       "value": float(row["v_rbl_sense_v"])}
        for raw_name, committed, rows in (("variant-rows.csv", X.VARIANT_CSV, forward),
                                          ("phase2-rows.csv", X.REPRO_CSV, comparison)):
            previous = X.read_csv(committed)
            fields = list(previous[0])
            record_fleet_campaign.write_csv(C.FORWARD_DIR / raw_name, fields, rows)
            record_fleet_campaign.write_csv(self.res / committed.name, fields, previous + rows)
        legacy_summary = HERE / "results" / X.LEGACY_SUMMARY
        (self.res / X.LEGACY_SUMMARY).write_bytes(legacy_summary.read_bytes())
        generated = self.res / "generated"
        generated.mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(X.main(["--generation", "forward", "--variant-run-id", self.RUN,
                                     "--variant-csv", str(self.res / X.VARIANT_CSV.name),
                                     "--repro-csv", str(self.res / X.REPRO_CSV.name),
                                     "--summary-dir", str(generated)]), 0)
        next(generated.glob("summary_*.json")).rename(self.res / C.FORWARD_SUMMARY)
        next(generated.glob("pass_fail_*.csv")).rename(self.res / C.FORWARD_PASS_FAIL)
        return {key: list(cases.values()) for key, cases in native.items()}

    def probes(self, waveform_sha=None):
        C = self.C
        C.WORKER_PROBES.mkdir()
        local = json.loads((C.LOCAL_PREFLIGHT / "receipt.json").read_bytes())["probes"]
        out = []
        for i, lp in enumerate(local):
            job, name = f"klt-sim-probe{i}", f"report_{i}.json.gz"
            report = worker_report(job, C.FORWARD_OPEN_PDKS)
            report["corners"][0]["artifacts"] = {"raw_bytes": lp["files"]["raw"]["bytes"]}
            raw, zipped = gzipped(report)
            (C.WORKER_PROBES / name).write_bytes(zipped)
            out.append({"variant_id": lp["variant_id"], "job_id": job, "ok": True, "cases": 16, "vectors": 145,
                        "timepoints": lp["timepoints"], "tstop_s": lp["tstop_s"],
                        "files": {"waveform": {"sha256": waveform_sha or lp["files"]["waveform"]["sha256"],
                                               "bytes": lp["files"]["waveform"]["bytes"]},
                                  "raw": {"bytes": lp["files"]["raw"]["bytes"]}},
                        "report": {"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}})
        (C.WORKER_PROBES / "receipt.json").write_text(json.dumps({
            "backend": "batch", "ok": True, "client_klt_version": "0.10.0",
            "pdk_open_pdks_commit": C.FORWARD_OPEN_PDKS, "harness_sha256": C.harness_hashes(),
            "local_receipt_sha256": C.sha(C.LOCAL_PREFLIGHT / "receipt.json"), "probes": out}))

    def checked(self, fn):
        with contextlib.redirect_stdout(io.StringIO()):
            fn()

    def refused(self, text):
        self.assertTrue(any(text in f for f in self.C.fails), self.C.fails)

    def test_consistent_evidence_is_accepted(self):
        self.probes()
        self.campaign()
        self.checked(self.C.worker_probes)
        self.checked(self.C.forward_campaign)
        self.assertEqual(self.C.fails, [])

    def test_probe_must_be_the_committed_local_waveform(self):
        self.probes(waveform_sha="0" * 64)
        self.checked(self.C.worker_probes)
        self.assertEqual(len(self.C.fails), 3)
        self.refused("worker waveform is the committed local waveform")

    def test_wrong_pin_report_is_refused(self):
        self.campaign(pin=self.C.OPEN_PDKS)
        self.checked(self.C.forward_campaign)
        self.refused("every native campaign report is archived, hash-pinned and passes the worker gate")

    def test_claimed_grid_count_cannot_cover_repeated_native_units(self):
        def repeat_unit(report):
            report["corners"] = [dict(report["corners"][0], process="ss", temperature_c=-40)]
            report["corner_count"] = 1
        self.campaign(change_report=repeat_unit)
        self.checked(self.C.forward_campaign)
        self.refused("passes the worker gate for its grid units")

    def test_mismatched_executed_library_in_archived_report_is_refused(self):
        def change_worker(report):
            report["environment"]["remote"].update(runner_models_lib_sha256="0" * 64,
                                                    models_lib_comparison={"status": "mismatch"})
        self.campaign(change_report=change_worker)
        self.checked(self.C.forward_campaign)
        self.refused("passes the worker gate for its grid units")

    def test_native_submit_receipt_must_identify_the_request(self):
        self.campaign(change_submission=lambda s: s.update(request_sha256="0" * 64))
        self.checked(self.C.forward_campaign)
        self.refused("passes the worker gate for its grid units")

    def test_receipt_wait_must_agree_with_archived_submission(self):
        self.campaign(wait=0)
        self.checked(self.C.forward_campaign)
        self.refused("capacity wait")

    def test_relabelled_request_digest_is_refused(self):
        self.campaign()
        path = self.C.FORWARD_DIR / "receipt.json"
        rec = json.loads(path.read_bytes())
        rec["reports"][0]["request_sha256"] = rec["reports"][1]["request_sha256"]
        path.write_text(json.dumps(rec))
        self.checked(self.C.forward_campaign)
        self.refused("passes the worker gate for its grid units")

    def test_empty_analysis_or_unrelated_groups_are_refused(self):
        self.campaign()
        path = self.res / self.C.FORWARD_SUMMARY
        original = json.loads(path.read_bytes())
        for field in ("coverage", "reproduction", "negative_controls"):
            with self.subTest(field=field):
                path.write_text(json.dumps(dict(original, **{field: {}})))
                self.checked(self.C.forward_campaign)
                self.refused("matched-definition reproduction")
                self.C.fails.clear()
        original["legacy_comparison"]["groups"][0]["variant_id"] = "unknown"
        path.write_text(json.dumps(original))
        self.checked(self.C.forward_campaign)
        self.refused("every declared physical group")

    def test_pass_fail_identifies_each_group_and_its_actual_verdict(self):
        self.campaign()
        path = self.res / self.C.FORWARD_PASS_FAIL
        with path.open() as fh:
            header, *table = csv.reader(fh)
        for field, bad in (("variant_id", "unknown"), ("PASS", "False" if table[0][header.index("PASS")] == "True" else "True")):
            with self.subTest(field=field):
                changed = [*table[0]]
                changed[header.index(field)] = bad
                path.write_bytes(csv_bytes(header, [changed, *table[1:]]))
                self.checked(self.C.forward_campaign)
                self.refused("pass/fail rows name the declared groups and agree")
                self.C.fails.clear()

    def test_analysis_must_come_from_the_registered_runs_even_if_relabelled(self):
        self.campaign()
        path = self.res / self.C.FORWARD_SUMMARY
        forward = json.loads(path.read_bytes())
        legacy = json.loads((self.res / X.LEGACY_SUMMARY).read_bytes())
        for relabel in (False, True):
            with self.subTest(relabel=relabel):
                stale = copy.deepcopy(legacy["variants"])
                if relabel:
                    for vid, variant in stale.items():
                        variant["run_id"] = X.FORWARD_PHASE2_RUN if vid == X.PHASE2_ID else self.RUN
                altered = forward | {"variants": stale,
                                     "legacy_comparison": X.compare_groups(legacy["variants"], stale)}
                path.write_text(json.dumps(altered))
                self.checked(self.C.forward_analysis)
                self.refused("Phase 2 results reproduce from the registered runs")
                self.C.fails.clear()

    def test_comparison_requires_historical_verdicts_numeric_results_and_flips(self):
        self.campaign()
        path = self.res / self.C.FORWARD_SUMMARY
        original = json.loads(path.read_bytes())
        self.assertTrue(original["legacy_comparison"]["verdict_flips"])
        for missing in ("legacy_pass", "numeric", "verdict_flips"):
            with self.subTest(missing=missing):
                summary = copy.deepcopy(original)
                comparison = summary["legacy_comparison"]
                if missing == "verdict_flips":
                    comparison[missing] = []
                else:
                    del comparison["groups"][0][missing]
                path.write_text(json.dumps(summary))
                self.checked(self.C.forward_analysis)
                self.refused("including deltas and flips")
                self.C.fails.clear()

    def test_phase2_registration_requires_exact_counts_runs_and_pins_before_and_after_forward(self):
        C = self.C
        legacy = [[C.LEGACY_REPRO_RUN, C.OPEN_PDKS]] * 256
        forward = [[self.RUN, C.FORWARD_OPEN_PDKS]] * 256
        path = self.res / "phase2_reproduction.csv"
        for run, valid in ((None, legacy), (self.RUN, legacy + forward)):
            with mock.patch.object(C, "FORWARD_RUN", run):
                for rows, accepted in ((valid, True), (valid[:-1], False), (valid + [["other-run", C.OPEN_PDKS]], False),
                                       ([*valid[:-1], [valid[-1][0], "wrong-pin"]], False)):
                    path.write_bytes(csv_bytes(["run_id", "pdk_open_pdks_commit"], rows))
                    self.checked(C.phase2_registration)
                    self.assertEqual(not C.fails, accepted)
                    C.fails.clear()

    def test_rows_must_carry_the_archived_sense_measurement(self):
        def other_probe(report):
            for c in report["corners"]:
                for m in c.get("measurements", []):
                    m["value"] += 0.25
        self.campaign(change_report=other_probe)
        self.checked(self.C.forward_campaign)
        self.refused("variant-rows.csv row matches its archived job")
        self.refused("phase2-rows.csv row matches its archived job")

    def test_archive_requires_native_raw_byte_count(self):
        self.campaign(change_report=lambda r: r["corners"][0]["artifacts"].pop("raw_bytes"))
        self.checked(self.C.forward_campaign)
        self.refused("lacks a replayable artifact identity")

    def test_registered_attempts_must_cover_and_match_the_archived_dispositions(self):
        self.campaign()
        path = self.C.FORWARD_DIR / "receipt.json"
        original = path.read_bytes()
        for change in (lambda states: states.pop(facts_job(1000)),
                       lambda states: states.update({facts_job(1000): "cancelled"}),
                       lambda states: states.update({facts_job(1000): "running"}),
                       lambda states: states.pop(facts_job(0))):
            rec = json.loads(original)
            change(rec["reports"][0]["attempts"])
            path.write_text(json.dumps(rec))
            self.checked(self.C.forward_campaign)
            self.refused("every native campaign report is archived")
            self.C.fails.clear()

    def test_each_corner_needs_its_replay_artifacts(self):
        self.campaign()
        path = self.C.FORWARD_DIR / "receipt.json"
        original = path.read_text()
        for change in (lambda c: c.pop("artifacts"), lambda c: c["artifacts"]["raw"].update(bytes=1),
                       lambda c: c["artifacts"]["waveform"].update(sha256="0" * 64)):
            rec = json.loads(original)
            change(rec["reports"][0]["corners"][0])
            path.write_text(json.dumps(rec))
            self.checked(self.C.forward_campaign)
            self.refused("variant-rows.csv row matches its archived job")
            self.C.fails.clear()

    def test_pass_fail_criteria_values_and_locators_are_verified(self):
        self.campaign()
        path = self.res / self.C.FORWARD_PASS_FAIL
        with path.open() as fh:
            header, *table = csv.reader(fh)
        for field, bad in (("separation_ok", "False" if table[0][header.index("separation_ok")] == "True" else "True"),
                           ("worst_case_separation_v", "-0.5"), ("stored1_worst_sel_row", "nine")):
            with self.subTest(field=field):
                changed = [*table[0]]
                changed[header.index(field)] = bad
                path.write_bytes(csv_bytes(header, [changed, *table[1:]]))
                self.checked(self.C.forward_analysis)
                self.refused("values and locators")
                self.C.fails.clear()
        kept = [header.index(f) for f in ("variant_id", "corner", "temp_c", "age", "PASS")]
        path.write_bytes(csv_bytes([header[i] for i in kept], [[row[i] for i in kept] for row in table]))
        self.checked(self.C.forward_analysis)
        self.refused("values and locators")

    def test_missing_report_is_refused(self):
        self.campaign()
        path = self.C.FORWARD_DIR / "reports.tar"
        with tarfile.open(path) as tar:
            members = [(m.name, tar.extractfile(m).read()) for m in tar if m.isfile()]
        path.write_bytes(tar_of(members[1:]))
        self.checked(self.C.forward_campaign)
        self.refused("every native campaign report is archived, hash-pinned and passes the worker gate")

    def test_altered_appended_rows_are_refused(self):
        self.campaign()
        path = self.res / "variant_results.csv"
        path.write_bytes(path.read_bytes().replace(b"3.0", b"3.1"))
        self.checked(self.C.forward_campaign)
        self.refused("appended variant_results.csv forward rows are byte-identical to the reduced variant-rows.csv")

    def test_unregistered_run_rows_are_refused(self):
        rows = [{"run_id": "20261005T135553Z"}, {"run_id": self.RUN}]
        self.assertEqual(self.C.unregistered_runs(rows), set())
        self.C.RUN_IDS.pop(self.RUN)
        self.assertEqual(self.C.unregistered_runs(rows), {self.RUN})

    def test_no_placeholder_reaches_the_tree(self):
        for name in ("check_evidence_index.py", "verify_worker_probes.py", "record_fleet_campaign.py"):
            self.assertNotIn("@@", (HERE / name).read_text(), name)


class RegistrationDefaults(unittest.TestCase):
    def test_unregistered_parts_are_closed(self):
        import check_evidence_index as C
        self.assertEqual((C.FORWARD_RUN, C.FORWARD_SUMMARY_STAMP), (None, None))
        self.assertEqual((C.FORWARD_DIR, C.FORWARD_SUMMARY, C.FORWARD_PASS_FAIL), (None, None, None))
        self.assertEqual(set(C.RUN_IDS), {"20261005T135553Z", "20261005T141748Z"})
        self.assertEqual(C.MIN_ROWS, {"variant_results.csv": 10176, "phase2_reproduction.csv": 256,
                                      "vth_results.csv": 60})

    def test_registered_worker_probes_are_pinned(self):
        import check_evidence_index as C
        self.assertIsNotNone(C.WORKER_PROBES)
        self.assertEqual(C.RES / C.WORKER_PROBES.name, C.WORKER_PROBES)
        self.assertEqual(C.sha(C.WORKER_PROBES / "receipt.json"), C.HASHES[f"{C.WORKER_PROBES.name}/receipt.json"])


class WorkerProbeVerification(unittest.TestCase):
    """Issue #301: the worker-probe verifier's own comparisons."""

    def test_pre_dispatch_and_archive_reject_the_same_unpinned_runner(self):
        import check_evidence_index as C
        probe = next(p for p in json.loads((C.WORKER_PROBES / "receipt.json").read_bytes())["probes"]
                     if p["variant_id"] == "rem_wr_lvt")
        zipped = (C.WORKER_PROBES / probe["report"]["name"]).read_bytes()
        self.assertTrue(C.archived_report(zipped, probe))
        report = json.loads(gzip.decompress(zipped))
        report["environment"]["remote"]["runner_klt_version"] = "0.10.1"
        raw, zipped = gzipped(report)
        changed = probe | {"report": probe["report"] | {"bytes": len(raw), "sha256": FR.sha(raw)}}
        self.assertFalse(C.archived_report(zipped, changed))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.json"
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "runner_pin"):
                W.verify(path, [], {})

    def test_raw_is_the_local_raw_modulo_its_date_line(self):
        import verify_worker_probes as W
        first = datetime.datetime(2026, 12, 20, 23, 24, 57, tzinfo=datetime.timezone.utc)
        local_date = (first + datetime.timedelta(seconds=83)).strftime(W.DATE_FORMAT).encode()
        worker_date = datetime.datetime(2026, 12, 24, 13, 52, 15).strftime(W.DATE_FORMAT).encode()
        body = b"Plotname: Transient Analysis\n\x00\x01binary payload"
        local = b"Title: t\nDate: " + local_date + b"\n" + body
        worker = b"Title: t\nDate: " + worker_date + b"\n" + body
        want = hashlib.sha256(local).hexdigest()
        self.assertEqual(worker_date, b"Thu Dec 24 13:52:15  2026")
        self.assertNotEqual(hashlib.sha256(worker).hexdigest(), want)
        self.assertTrue(W.raw_is_local_modulo_date(worker, want, first))
        self.assertFalse(W.raw_is_local_modulo_date(worker[:-1] + b"P", want, first))
        self.assertFalse(W.raw_is_local_modulo_date(b"no date header", want, first))

    def test_every_harness_file_resolves(self):
        import verify_worker_probes as W
        hashes = W.harness_hashes()
        self.assertEqual(len(hashes), len(W.HARNESS) + 6)
        self.assertEqual(sorted(hashes)[:2], ["gen_column_requests.py", "gen_variant_requests.py"])

    def test_rows_compare_as_the_appended_csv_holds_them(self):
        import verify_worker_probes as W
        row = {"corner": "ss", "temp_c": -40, "age_label": "refresh_bound", "sel_row": 0,
               "pattern_rows3210": "0000", "v_rbl_sense_v": "1.000000e+00"}
        ref = {("ss", "-40", "refresh_bound", "0", "0000"): dict(row)}
        self.assertEqual(X.reproduce([row], ref)["missing_reference"], 1)
        written = W.as_written([row])
        self.assertEqual([tuple(r[k] for k in X.KEY) for r in written], [("ss", "-40", "refresh_bound", "0", "0000")])
        self.assertEqual({type(v) for r in written for v in r.values()}, {str})
        self.assertEqual(X.reproduce(written, ref)["n_compared"], 1)


def facts_request(i):
    return sorted(record_fleet_campaign.jobs_by_request())[i]


def facts_job(i):
    return f"klt-sim-{i:012x}"


def campaign_world():
    """A complete, qualified generation in the recorder's own shapes: facts in
    request-stem order, job `facts_job(i)` for `facts_request(i)`."""
    import record_fleet_campaign as F
    declared = F.jobs_by_request()
    pin = RV.PDK_OPEN_PDKS_COMMIT
    facts, rows, comparison = [], [], []
    for stem, (vid, age, sel, points) in sorted(declared.items()):
        job = f"klt-sim-{len(facts):012x}"
        corners = []
        for c, t in points:
            corner_id = f"{c}/novdd/{t}C"
            corners.append({"corner_id": corner_id, "process": c, "temperature_c": t, "status": "pass",
                            "artifacts": {"waveform": {"bytes": 10, "sha256": hashlib.sha256(
                                f"{stem} {corner_id}".encode()).hexdigest()}, "raw": {"bytes": 10, "sha256": "0" * 64}}})
            cases = []
            for p in range(16):
                r = {"variant_id": vid, "corner": c, "temp_c": t, "age_label": age, "sel_row": sel,
                     "pattern_rows3210": format(p, "04b"), "pdk_open_pdks_commit": pin, "ngspice_version": "ngspice-47",
                     "repo_git_sha": "abc1234",
                     "notes": f"{vid}_{age}_sel{sel}.spice sha256:{'a' * 64}; {corner_id} waveform "
                              f"sha256:{corners[-1]['artifacts']['waveform']['sha256']}; n"}
                rows.append(r)
                cases.append(dict(r))
            if vid == "baseline":
                comparison += cases
        facts.append({"request": stem, "netlist": f"{vid}_{age}_sel{sel}.spice", "job_id": job, "status": "pass", "pdk_stamp_comparison": "match",
                      "attempts": {job: "returned"},
                      "worker_pdk_stamp": f"open_pdks {pin}", "client_klt_version": "0.10.0",
                      "runner_klt_version": "0.10.0", "engine_version": "47", "models_lib_sha256": FR.MODELS_LIB_SHA256,
                      "runner_models_lib_sha256": FR.MODELS_LIB_SHA256, "models_lib_comparison": "match",
                      "corners": corners})
    return declared, rows, comparison, facts


class FleetCampaignUnits(unittest.TestCase):
    """Issue #301: the campaign recorder qualifies exactly the committed grid."""

    def test_declared_units_are_the_committed_archive(self):
        import record_fleet_campaign as F
        declared = F.jobs_by_request()
        self.assertEqual(len(declared), 220)
        self.assertEqual(len({job[0:3] for job in declared.values()}), 136)
        self.assertEqual(sum(len(job[3]) for job in declared.values()), 636)
        with tarfile.open(HERE / "klt/grid.tar.gz") as tar:
            archive = {m.name[2:] for m in tar if m.isfile()}
        self.assertEqual({f"{stem}.json" for stem in declared}, {n for n in archive if n.endswith(".json")})

    def test_subset_restricts_the_declared_units(self):
        import record_fleet_campaign as F
        jobs = list(F.jobs_by_request().values())[:5]
        original = F.subset_jobs(jobs)
        try:
            self.assertEqual(Q.jobs(), jobs)
        finally:
            Q.jobs = original
        self.assertEqual(sum(1 for _ in Q.jobs()), 220)

    def test_complete_generation_is_qualified(self):
        import record_fleet_campaign as F
        declared, rows, comparison, facts = campaign_world()
        self.assertEqual((len(rows), len(comparison), len(facts)), (10176, 256, 220))
        self.assertEqual(F.qualify(rows, comparison, facts, declared), [])

    def refusals(self, change):
        import record_fleet_campaign as F
        declared, rows, comparison, facts = campaign_world()
        change(declared, rows, comparison, facts)
        return F.qualify(rows, comparison, facts, declared)

    def test_missing_and_duplicated_units_are_refused(self):
        drop = lambda d, r, c, f: f[3]["corners"].pop()
        self.assertEqual(self.refusals(drop), ["returned units differ from the declared grid"])
        twice = lambda d, r, c, f: f[3]["corners"].append(dict(f[3]["corners"][0]))
        self.assertEqual(self.refusals(twice), ["returned units differ from the declared grid"])

    def test_truncated_and_unrelated_rows_are_refused(self):
        self.assertEqual(self.refusals(lambda d, r, c, f: r.pop()), ["10175 variant rows, 10175 distinct"])
        self.assertEqual(self.refusals(lambda d, r, c, f: c.pop()),
                         ["255 Phase 2 comparison rows"])
        stray = lambda d, r, c, f: r.append(dict(r[0], variant_id="nc_write_disabled"))
        self.assertIn("10177 variant rows, 10176 distinct", self.refusals(stray))

    def test_unexpected_pattern_cannot_replace_a_missing_row(self):
        def change(declared, rows, comparison, facts):
            rows[0]["pattern_rows3210"] = "10000"
        self.assertEqual(self.refusals(change), ["variant row keys differ from the declared grid"])

    def test_mixed_or_wrong_pin_generation_is_refused(self):
        self.assertEqual(self.refusals(lambda d, r, c, f: r[0].update(pdk_open_pdks_commit=X.LEGACY_PIN)),
                         ["mixed pdk_open_pdks_commit", "generation is not at the forward pin"])
        self.assertEqual(self.refusals(lambda d, r, c, f: [x.update(pdk_open_pdks_commit=X.LEGACY_PIN) for x in r + c]),
                         ["generation is not at the forward pin"])
        self.assertEqual(self.refusals(lambda d, r, c, f: [x.update(ngspice_version="ngspice-46") for x in c]),
                         ["mixed ngspice_version"])
        self.assertEqual(self.refusals(lambda d, r, c, f: [x.update(repo_git_sha="0" * 7) for x in r[::2]]),
                         ["mixed repo_git_sha"])

    def test_unqualified_report_is_refused(self):
        for field, value in (("status", "fail"), ("pdk_stamp_comparison", "mismatch"),
                             ("worker_pdk_stamp", "open_pdks " + X.LEGACY_PIN), ("client_klt_version", "0.9.2"),
                             ("runner_klt_version", "unknown"), ("runner_klt_version", None), ("engine_version", "46"),
                             ("models_lib_sha256", "0" * 64), ("runner_models_lib_sha256", "0" * 64),
                             ("models_lib_comparison", "mismatch")):
            problems = self.refusals(lambda d, r, c, f, k=field, v=value: f[5].update({k: v}))
            self.assertEqual(len(problems), 1, (field, len(problems)))
            self.assertTrue(problems[0].startswith(f"unqualified report {facts_request(5)} ({facts_job(5)})"), problems)
        corner = lambda d, r, c, f: f[7]["corners"][0].update(status="fail")
        self.assertEqual(self.refusals(corner), [f"unqualified report {facts_request(7)} ({facts_job(7)})"])
        wave = lambda d, r, c, f: f[9]["corners"][0]["artifacts"]["waveform"].update(sha256="0" * 64)
        self.assertEqual(self.refusals(wave), [f"unqualified report {facts_request(9)} ({facts_job(9)})"])

    def test_a_job_id_serving_two_requests_is_refused(self):
        retry = lambda d, r, c, f: f[5]["attempts"].update({f[1]["job_id"]: "cancelled"})
        self.assertEqual(self.refusals(retry), ["a job id serves two requests"])
        self.assertEqual(self.refusals(lambda d, r, c, f: f[5].update(job_id=facts_job(1))),
                         ["a job id serves two requests"])


FAKE_KLT = r"""#!{python}
import json, os, sys
from pathlib import Path
work = Path(os.environ["FAKE_KLT_HOME"])
mode = (work / "mode").read_text()
args = sys.argv[1:]
calls = work / "calls"
if "--job-status" in args or "--cancel" in args:
    flag = "--cancel" if "--cancel" in args else "--job-status"
    job = args[args.index(flag) + 1]
    with calls.open("a") as log:
        print(flag, job, file=log)
    if flag == "--cancel" and mode == "cancel-fails":
        sys.exit(1)
    state = (work / "state").read_text() if flag == "--job-status" else "cancelled"
    if state in ("absent", "access-denied", "wrong-prefix", "wrong-bucket"):
        prefix = "other-jobs" if state == "wrong-prefix" else "jobs"
        bucket = "other-bucket" if state == "wrong-bucket" else "fixture-bucket"
        code = "batch_job_not_found" if state != "access-denied" else "batch_transport_error"
        message = f"no batch job {job!r} under {bucket}/{prefix}/"
        print(json.dumps({"schema_version": 1, "error": {"command": "sim", "code": code, "message": message}}),
              file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"job_id": job, "state": state}))
    sys.exit(0)
if "--attach" in args:
    job = args[args.index("--attach") + 1]
    with calls.open("a") as log:
        print("--attach", job, file=log)
    if mode == "attach-fails":
        sys.exit(1)
    report = json.loads((work / "report-template.json").read_text())
    report["environment"]["remote"]["job_id"] = job
    Path(args[args.index("--report-out") + 1]).write_text(json.dumps(report))
    sys.exit(0)
job = "klt-sim-" + format(len(calls.read_text().splitlines()) + 1, "012x")
with calls.open("a") as log:
    print("submit", job, file=log)
if mode == "upload-fails":
    print(f"klt: batch job {job} submitting to s3://<bucket>/jobs/{job}", file=sys.stderr)
    sys.exit(1)
print(f"klt: batch job {job} submitting to s3://<bucket>/jobs/{job}", file=sys.stderr)
if mode in ("cancel-fails", "refuse-once"):
    if mode == "refuse-once":
        (work / "mode").write_text("pass")
    sys.exit(1)
out = Path(args[args.index("--report-out") + 1])
receipt = json.loads((work / "receipt-template.json").read_text())
(out.parent / "batch-receipt.json").write_text(json.dumps(dict(receipt, job_id=job)))
report = json.loads((work / "report-template.json").read_text())
report["environment"]["remote"]["job_id"] = job
if mode == "error-once":
    (work / "mode").write_text("pass")
    report["status"] = "error"
out.write_text(json.dumps(report))
"""


def uploading(job):
    return f"klt: batch job {job} submitting to s3://<bucket>/jobs/{job}"


def write_submit_log(out, request, job, wait=600):
    header = FA.SUBMIT_HEADER + json.dumps(FA.settings(request, wait))
    (out / "submit1.stderr.log").write_text(header + "\n" + uploading(job) + "\n")


class FleetCampaignSubmit(unittest.TestCase):
    """Exercise the blocking client, cancellation and restart against a local executable."""

    def setUp(self):
        import submit_fleet_campaign as S
        self.S = S
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.home = Path(td.name)
        grid = self.home / "grid"
        grid.mkdir()
        with tarfile.open(FR.GRID) as archive:
            for member in archive:
                if member.isfile():
                    (grid / Path(member.name).name).write_bytes(archive.extractfile(member).read())
        client = self.home / "klt"
        client.write_text(FAKE_KLT.replace("{python}", sys.executable))
        self.calls = self.home / "calls"
        self.calls.touch()
        self.mode = self.home / "mode"
        self.mode.write_text("pass")
        (self.home / "state").write_text("pending")
        self.lines = []
        env = mock.patch.dict(os.environ, FAKE_KLT_HOME=str(self.home), KLT_BATCH_JOB_BUCKET="fixture-bucket")
        env.start()
        self.addCleanup(env.stop)
        self.klt = [sys.executable, str(client)]
        self.campaign = S.Campaign(self.home, self.klt, self.lines.append)
        self.stem = next(iter(self.campaign.requests))
        self.request = self.campaign.requests[self.stem]
        self.out = self.campaign.results / self.stem
        self.out.mkdir(parents=True)
        report, receipt = self.native_return(self.request, "template")
        (self.home / "report-template.json").write_text(json.dumps(report))
        (self.home / "receipt-template.json").write_text(json.dumps(receipt))

    def native_return(self, request, job):
        out = self.campaign.results / request.stem
        out.mkdir(exist_ok=True)
        report = worker_report(job, RV.PDK_OPEN_PDKS_COMMIT, request=request)
        diagnostics, wave = synthetic_waveform(request.variant, request.age)
        wave_bytes = json.dumps(wave).encode()
        for c in report["corners"]:
            c.update(diagnostics, artifacts={"raw_bytes": len(b"artifact")})
            for kind, data in (("raw", b"artifact"), ("waveform", wave_bytes)):
                path = out / f"{c['process']}_{c['temperature_c']}_{kind}"
                path.write_bytes(data)
                c["artifacts"][kind] = str(path)
        receipt = {"job_id": job, "request_sha256": request.canonical_sha256,
                   "netlist_sha256": request.netlist_sha256}
        return report, receipt

    def drive(self, attempts=8):
        return self.S.run(self.campaign, [self.stem], 1, float("inf"), attempts)

    def batch_set_return(self, job, *, earlier=(), work=None, stem=None, index=0):
        """The pinned client's final manifest drops the earlier jobs that survive in shards."""
        work = work or self.home
        stem = stem or self.stem
        member = work / "results" / stem
        entry = {"index": index, "request": str(work / "grid" / (stem + ".json")),
                 "status": "pass", "job_id": job, "job_ids": [job]}
        manifest = entry | {"dir": str(member), "attempts": len(earlier) + 1}
        aggregate = entry | {"report": str(member / "report.json"),
                             "shards": [{"job_id": j} for j in (*earlier, job)]}
        return manifest, aggregate

    def write_manifest(self, *entries):
        path = self.campaign.results / "set-manifest.json"
        path.write_text(json.dumps({"schema_version": 1, "requests": entries}))
        return path

    def test_foreign_batch_set_cannot_claim_or_cancel_a_job(self):
        self.assertEqual(self.drive(), [])
        report = self.out / "report.json"
        job = json.loads((self.out / "batch-receipt.json").read_bytes())["job_id"]
        manifest, local = self.batch_set_return(job)
        self.write_manifest(manifest)
        foreign = self.home / "other"
        grid = foreign / "grid"
        grid.mkdir(parents=True)
        row1 = next(r for r in self.campaign.requests.values() if r.selected_row == 1)
        for name, data in row1.read_inputs(self.campaign.grid).items():
            (grid / (self.stem + ".json" if name.endswith(".json") else name)).write_bytes(data)
        other_job = facts_job(90)
        _, other = self.batch_set_return(other_job, work=foreign)
        ledger = self.out / "owned-jobs.json"
        before = ledger.read_bytes()
        self.calls.write_text("")
        for entry in (other, local | {"request": other["request"]}, local | {"report": other["report"]},
                      local | {"job_id": other_job, "job_ids": [other_job], "shards": other["shards"]},
                      local | {"shards": other["shards"] + local["shards"]}):
            with self.subTest(entry=entry):
                self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
                self.assertEqual(self.drive(), [self.stem])
                self.assertEqual(self.calls.read_text(), "")
                self.assertEqual(ledger.read_bytes(), before)
                with self.assertRaises(ValueError):
                    record_fleet_campaign.report_facts(report, self.request)

    def test_batch_set_history_needs_matching_inputs_and_a_local_job(self):
        self.assertEqual(self.drive(), [])
        job = json.loads((self.out / "batch-receipt.json").read_bytes())["job_id"]
        manifest, entry = self.batch_set_return(job, earlier=[facts_job(80)])
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
        self.calls.write_text("")
        ledger = self.out / "owned-jobs.json"
        before = ledger.read_bytes()
        # A receipt proves only its own job. Without the manifest or a
        # saved retry count, the other job cannot be attributed to it.
        self.assertEqual(self.drive(), [self.stem])
        self.write_manifest(manifest)
        for name in (self.stem + ".json", self.request.netlist):
            path = self.campaign.grid / name
            original = path.read_bytes()
            path.write_bytes(original + b"\n")
            with self.assertRaisesRegex(ValueError, "differs from the committed grid"):
                record_fleet_campaign.report_facts(self.out / "report.json", self.request)
            path.write_bytes(original)
        self.assertEqual(self.calls.read_text(), "")
        self.assertEqual(ledger.read_bytes(), before)

    def test_empty_aggregate_counts_only_members_with_complete_history(self):
        other = next(r for r in self.campaign.requests.values() if r.selected_row == 1)
        job, retried = facts_job(10), facts_job(20)
        for request, current in ((self.request, job), (other, retried)):
            report, receipt = self.native_return(request, current)
            out = self.campaign.results / request.stem
            (out / "report.json").write_text(json.dumps(report))
            (out / "batch-receipt.json").write_text(json.dumps(receipt))
        finished, _ = self.batch_set_return(job)
        inputs = self.out.parent / ("grid-" + "1" * 32)
        inputs.symlink_to(self.campaign.grid)
        finished["request"] = str(inputs / (self.stem + ".json"))
        (self.out / FA.SET_CAPTURE).write_text(json.dumps({
            "settings": FA.settings(self.request, 600), "dir": str(self.out), "request": finished["request"]}))
        retry, _ = self.batch_set_return(retried, stem=other.stem, index=1, earlier=[facts_job(19)])
        manifest = self.write_manifest(finished, retry)
        self.campaign.aggregate.touch()
        self.assertEqual(self.S.run(self.campaign, [self.stem, other.stem], 2, float("inf"), 1), [other.stem])
        facts, _ = record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(facts["attempts"], {job: "returned"})
        with self.assertRaisesRegex(ValueError, "earlier jobs"):
            record_fleet_campaign.report_facts(self.campaign.results / other.stem / "report.json", other)
        manifest.unlink()
        self.assertEqual(self.campaign.submit(other.stem), "failed")
        self.assertEqual(self.calls.read_text(), "")

    def failed_member(self, *, attempts, jobs, code):
        """A native member whose final attempt raised, as the manifest and aggregate record it."""
        manifest, entry = self.batch_set_return(facts_job(99))
        for record in (manifest, entry):
            record.update(status="error", job_id=None)
        manifest.update(job_ids=list(jobs), attempts=attempts)
        entry.update(job_ids=[], report=None, shards=[{"job_id": j} for j in jobs],
                     error={"message": "fixture", "code": code})
        return manifest, entry

    def captured_set(self, manifest, member, wait=600):
        # Emulate the pinned CLI's files at the process boundary. Derive the
        # observed wait from argv, independently of the evidence writer.
        artifacts = self.home / "template-artifacts"
        self.out.rename(artifacts)

        def native(cmd, *, stdout, pass_fds):
            self.assertEqual(int(cmd[cmd.index("--wait-for-capacity") + 1]), wait)
            source = cmd[cmd.index("--batch-set") + 1]
            self.assertEqual(Path(source).resolve(), Path(manifest["request"]))
            self.assertEqual(Path(cmd[cmd.index("-o") + 1]), self.out.parent)
            self.write_manifest(manifest | {"request": source})
            stdout.write(json.dumps({"schema_version": 1, "requests": [member | {"request": source}]}).encode())
            return subprocess.CompletedProcess(cmd, 0 if member["status"] == "pass" else 1)
        with mock.patch.object(FA, "CAPACITY_WAIT_S", wait), mock.patch.object(subprocess, "run", side_effect=native):
            rc = submit_fleet_set.submit_set(self.home, {self.stem: self.request}, self.klt, 1)
        for path in artifacts.iterdir():
            path.rename(self.out / path.name)
        return rc

    def test_foreign_relative_lock_error_cannot_release_an_unnamed_upload(self):
        manifest, ambiguous = self.failed_member(attempts=1, jobs=[], code=None)
        manifest["request"] = ambiguous["request"] = "grid/" + self.stem + ".json"
        manifest["dir"] = "results/" + self.stem
        self.write_manifest(manifest)
        other = self.home / "another-run"
        other.mkdir()
        self.campaign.aggregate = other / "campaign.json"
        locked = ambiguous | {"error": {"code": "outdir_locked", "message": f"output directory '{other}' is owned"}}
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [locked]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        # Even a subsequent valid return cannot cover the unaccounted attempt.
        job = facts_job(71)
        report, receipt = self.native_return(self.request, job)
        (self.out / "report.json").write_text(json.dumps(report))
        (self.out / "batch-receipt.json").write_text(json.dumps(receipt))
        write_submit_log(self.out, self.request, job)
        with self.assertRaisesRegex(ValueError, "earlier jobs"):
            record_fleet_campaign.report_facts(self.out / "report.json", self.request, aggregate=self.campaign.aggregate)
        # The saved count alone cannot join an unrelated passing aggregate
        # to the unnamed attempt if the manifest is later unavailable.
        (self.out.parent / "set-manifest.json").unlink()
        _, passed = self.batch_set_return(job)
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [passed]}))
        self.assertEqual(self.drive(), [self.stem])
        with self.assertRaises(ValueError):
            record_fleet_campaign.report_facts(self.out / "report.json", self.request, aggregate=self.campaign.aggregate)

    def test_captured_input_copy_failure_allows_one_replacement(self):
        manifest, entry = self.failed_member(attempts=1, jobs=[], code=None)
        entry["error"]["message"] = "batch backend failed: aws s3 cp (3 input(s)) failed (exit 1): transfer interrupted"
        self.assertEqual(self.captured_set(manifest, entry), 1)
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        facts, _ = record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(facts["capacity_wait_s"], 600)

    def test_captured_lost_job_ack_is_held_even_with_an_input_copy_diagnostic(self):
        manifest, entry = self.failed_member(attempts=1, jobs=[], code=None)
        entry["error"]["message"] = ("batch backend failed: aws s3 cp (job.json) failed (exit 1): "
                                     "batch backend failed: aws s3 cp (3 input(s)) failed (exit 1): timeout")
        self.assertEqual(self.captured_set(manifest, entry), 1)
        self.assertEqual(self.drive(), [self.stem])
        # Substitute another completed run's aggregate, for the same request.
        foreign = entry | {"error": {"code": "outdir_locked", "message": "locked"}}
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [foreign]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")

    def test_zero_wait_set_return_and_missing_settings_cannot_be_published(self):
        job = facts_job(70)
        manifest, entry = self.batch_set_return(job)
        self.assertEqual(self.captured_set(manifest, entry, wait=0), 0)
        report, receipt = self.native_return(self.request, job)
        (self.out / "report.json").write_text(json.dumps(report))
        (self.out / "batch-receipt.json").write_text(json.dumps(receipt))
        for missing in (False, True):
            if missing:
                (self.out / FA.SET_CAPTURE).unlink()
                write_submit_log(self.out, self.request, facts_job(99))  # another invocation's 600s
                (self.out / "settled-jobs").mkdir(exist_ok=True)
                (self.out / "settled-jobs" / facts_job(99)).write_text("failed\n")
            self.assertEqual(self.drive(), [self.stem])
            output = self.home / "record"
            jobs = {self.stem: record_fleet_campaign.jobs_by_request()[self.stem]}
            with mock.patch.object(record_fleet_campaign, "jobs_by_request", return_value=jobs), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                args = ["--run-id", "test", "--reports", str(self.out.parent), "--out", str(output)]
                self.assertEqual(record_fleet_campaign.main(args), 1)
                self.assertIn("capacity wait", err.getvalue())
            self.assertFalse(output.exists())
            self.assertEqual(self.calls.read_text(), "")

    def test_unacknowledged_batch_set_upload_is_held(self):
        manifest, entry = self.failed_member(attempts=1, jobs=[], code=None)
        path = self.write_manifest(manifest)
        for aggregate in ("", json.dumps({"schema_version": 1, "requests": [entry]})):
            self.campaign.aggregate.write_text(aggregate)
            self.assertEqual(self.drive(), [self.stem])
            self.assertEqual(self.drive(), [self.stem])
        path.unlink()
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        # A replacement's return cannot be published over the unnamed job.
        job = facts_job(5)
        report, receipt = self.native_return(self.request, job)
        (self.out / "report.json").write_text(json.dumps(report))
        (self.out / "batch-receipt.json").write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "earlier jobs"):
            record_fleet_campaign.report_facts(self.out / "report.json", self.request)

    def test_retry_stopped_before_upload_reconciles_the_known_job(self):
        first = facts_job(30)
        manifest, entry = self.failed_member(attempts=2, jobs=[first], code="outdir_locked")
        self.write_manifest(manifest)
        self.campaign.aggregate.touch()
        self.assertEqual(self.drive(), [self.stem])
        self.campaign.aggregate.write_text(json.dumps(
            {"schema_version": 1, "requests": [entry | {"error": {"message": "fixture", "code": None}}]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
        self.assertEqual(self.drive(), [])
        calls = [line.split()[0] for line in self.calls.read_text().splitlines()]
        self.assertEqual(calls, ["--job-status", "--cancel", "submit"])
        self.assertEqual(self.drive(), [])
        facts, _ = record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(facts["attempts"][first], "cancelled")

    def test_batch_set_relative_paths_resolve_from_the_invocation_directory(self):
        self.assertEqual(self.drive(), [])
        job = json.loads((self.out / "batch-receipt.json").read_bytes())["job_id"]
        native = self.batch_set_return(job)
        report = self.out / "report.json"
        for cwd in (self.home, self.home.parent, self.home / "results"):
            manifest, entry = (
                {k: os.path.relpath(v, cwd) if k in ("request", "dir", "report") else v for k, v in r.items()}
                for r in native)
            with self.subTest(cwd=cwd):
                path = self.write_manifest(manifest)
                self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
                self.assertEqual(self.drive(), [])
                facts, _ = record_fleet_campaign.report_facts(report, self.request)
                self.assertEqual(facts["attempts"], {job: "returned"})
                path.unlink()
        # All three paths must agree on one invocation directory.
        entry = native[1] | {"request": "grid/" + self.stem + ".json",
                             "report": os.path.relpath(report, self.home.parent)}
        self.campaign.aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
        with self.assertRaisesRegex(ValueError, "conflicting request or output path"):
            record_fleet_campaign.report_facts(report, self.request)

    def test_heaviest_requests_go_first_and_the_grid_is_covered(self):
        stems = self.S.request_stems()
        self.assertEqual(len(stems), 220)
        self.assertEqual(len(set(stems)), 220)
        self.assertEqual(stems[0], "request_rem_rwl_m0p2_refresh_bound_sel0_ff_125")
        ages = ["refresh_bound" if "_refresh_bound_" in s else "fresh" for s in stems]
        self.assertEqual(ages, sorted(ages, key=lambda a: a != "refresh_bound"))

    def test_returned_request_is_not_submitted_again(self):
        self.assertEqual(self.drive(), [])
        first = self.calls.read_text()
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.S.run(self.campaign, [self.stem], 1, 0, 1), [])
        self.assertEqual(self.calls.read_text(), first)
        facts, _ = record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(facts["request_sha256"], self.request.request_sha256)
        self.assertEqual(facts["submitted_request_sha256"], self.request.canonical_sha256)
        self.assertEqual(facts["netlist_sha256"], self.request.netlist_sha256)

    def test_refused_submit_is_cancelled_then_retried(self):
        self.mode.write_text("refuse-once")
        self.assertEqual(self.drive(), [])
        calls = [line.split() for line in self.calls.read_text().splitlines()]
        self.assertEqual([op for op, _ in calls], ["submit", "--job-status", "--cancel", "submit"])
        self.assertEqual(len({job for _, job in calls[:3]}), 1)

    def test_cancel_failure_blocks_resubmission_across_restart(self):
        self.mode.write_text("cancel-fails")
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        self.campaign = self.S.Campaign(self.home, self.klt, self.lines.append)
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        self.mode.write_text("pass")
        (self.home / "state").write_text("cancelled")
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 2)

    def test_existing_submitted_log_is_reconciled_before_first_submit(self):
        self.mode.write_text("cancel-fails")
        job = facts_job(24)
        (self.out / "submit1.stderr.log").write_text(uploading(job))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().splitlines(), [f"--job-status {job}", f"--cancel {job}"])

    def test_batch_set_ids_are_reconciled_before_replacement_or_completion(self):
        self.mode.write_text("cancel-fails")
        first, second, unrelated = (facts_job(i) for i in (24, 25, 26))
        manifest = self.campaign.results / "set-manifest.json"
        manifest.write_text(json.dumps({"schema_version": 1, "requests": [
            {"index": 0, "dir": str(self.out), "request": str(self.campaign.grid / (self.stem + ".json")),
             "status": "running", "attempts": 1, "job_id": first, "job_ids": [first, second]},
            {"index": 1, "dir": "results/other", "request": "grid/other.json",
             "status": "running", "attempts": 1, "job_id": unrelated, "job_ids": [unrelated]},
        ]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().splitlines(),
                         [f"--job-status {first}", f"--cancel {first}", f"--job-status {second}", f"--cancel {second}"])
        self.mode.write_text("pass")
        (self.home / "state").write_text("cancelled")
        self.assertEqual(self.drive(), [])
        # A usable local return still has to account for a new native ID.
        entries = json.loads(manifest.read_bytes())
        entries["requests"][0]["job_ids"].append(facts_job(27))
        manifest.write_text(json.dumps(entries))
        (self.home / "state").write_text("access-denied")
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().count("submit "), 1)

    def test_failed_upload_retries_only_after_absence_in_the_original_store(self):
        state = self.home / "state"
        self.mode.write_text("upload-fails")
        state.write_text("access-denied")
        self.assertEqual(self.drive(attempts=1), [self.stem])
        self.mode.write_text("pass")
        self.campaign = self.S.Campaign(self.home, self.klt, self.lines.append)
        for wrong_store in ("wrong-prefix", "wrong-bucket"):
            state.write_text(wrong_store)
            self.assertEqual(self.drive(), [self.stem])
        state.write_text("absent")
        with mock.patch.dict(os.environ, KLT_BATCH_JOB_BUCKET="different-bucket"):
            self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        self.assertNotIn("--cancel", self.calls.read_text())
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 2)
        self.assertEqual((self.out / "settled-jobs" / facts_job(1)).read_text().strip(), "never-uploaded")

    def test_external_work_directory_accepts_native_redacted_deck_path(self):
        template = self.home / "report-template.json"
        report = json.loads(template.read_bytes())
        report["netlist"] = {"path": None, "scope": "external"}
        template.write_text(json.dumps(report))
        self.assertEqual(self.drive(), [])
        facts, _ = record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(facts["netlist"], self.request.netlist)

    def test_old_upload_log_requires_original_store_before_absence_counts(self):
        job = facts_job(77)
        (self.out / "submit1.stderr.log").write_text(f"klt: batch job {job} submitting to s3://<bucket>/jobs/{job}\n")
        (self.home / "state").write_text("absent")
        self.assertEqual(self.drive(), [self.stem])
        self.assertNotIn("submit ", self.calls.read_text())
        self.campaign = self.S.Campaign(self.home, self.klt, self.lines.append,
                                        legacy_store=(self.S.job_store_stamp(), "jobs"))
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 1)

    def test_returned_request_still_reconciles_other_job_ids(self):
        self.assertEqual(self.drive(), [])
        self.mode.write_text("cancel-fails")
        earlier = [facts_job(80), facts_job(81)]
        (self.out / "submit0.stderr.log").write_text("\n".join(map(uploading, earlier)))
        self.assertEqual(self.drive(), [self.stem])
        calls = self.calls.read_text().splitlines()
        self.assertEqual([line for line in calls if line.startswith("--cancel")], [f"--cancel {j}" for j in earlier])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        self.mode.write_text("pass")
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 1)

    def test_report_that_is_not_a_pass_is_kept_and_retried(self):
        self.mode.write_text("error-once")
        self.assertEqual(self.drive(), [])
        self.assertEqual(json.loads((self.out / "report.not-pass1.json").read_bytes())["status"], "error")

    def test_cutoff_and_attempt_limit_leave_the_request_open(self):
        self.assertEqual(self.S.run(self.campaign, [self.stem], 1, 0, 8), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        self.mode.write_text("refuse-once")
        self.assertEqual(self.drive(attempts=1), [self.stem])
        self.assertEqual(self.calls.read_text().count("--cancel "), 1)

    def test_grid_drift_blocks_even_the_first_launch(self):
        args = ["--work", str(self.home), "--cutoff", "2099-01-01T00:00:00Z", "--klt", *self.klt]
        for name in (self.stem + ".json", self.request.netlist):
            with self.subTest(name=name):
                path = self.home / "grid" / name
                original = path.read_bytes()
                path.write_bytes(original.replace(b"5.000e-10", b"2.500e-10") if name.endswith(".json") else original + b"\n")
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(self.S.main(args), 1)
                self.assertEqual(self.calls.read_text(), "")
                path.write_bytes(original)

    def test_resume_and_recorder_reject_the_same_unusable_return(self):
        self.assertEqual(self.drive(), [])
        first = self.calls.read_text()
        receipt = self.out / "batch-receipt.json"
        native = json.loads(receipt.read_bytes())
        for field in ("request_sha256", "netlist_sha256", "job_id"):
            receipt.write_text(json.dumps(dict(native, **{field: "different"})))
            with self.assertRaises(ValueError):
                record_fleet_campaign.report_facts(self.out / "report.json", self.request)
            self.assertEqual(self.drive(), [self.stem])
        receipt.write_text(json.dumps(native))
        report = json.loads((self.out / "report.json").read_bytes())
        Path(report["corners"][0]["artifacts"]["raw"]).unlink()
        with self.assertRaises(ValueError):
            record_fleet_campaign.report_facts(self.out / "report.json", self.request)
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), first)

    def test_raw_requires_its_native_positive_byte_count_on_resume_and_recording(self):
        self.assertEqual(self.drive(), [])
        calls = self.calls.read_text()
        path = self.out / "report.json"
        report = json.loads(path.read_bytes())
        artifacts = report["corners"][0]["artifacts"]
        Path(artifacts["raw"]).write_bytes(b"x")
        for size in (None, True, 0, "1", 8):
            with self.subTest(size=size):
                if size is None:
                    artifacts.pop("raw_bytes")
                else:
                    artifacts["raw_bytes"] = size
                path.write_text(json.dumps(report))
                self.assertEqual(self.drive(), [self.stem])
                with self.assertRaisesRegex(ValueError, "raw artifact"):
                    record_fleet_campaign.report_facts(path, self.request, validate_waveforms=False)
        self.assertEqual(self.calls.read_text(), calls)

    def test_resume_checks_waveform_json_vectors_and_stop_time_before_counting_return(self):
        self.assertEqual(self.drive(), [])
        calls = self.calls.read_text()
        report_path = self.out / "report.json"
        report = json.loads(report_path.read_bytes())
        waveform = Path(report["corners"][0]["artifacts"]["waveform"])
        original = waveform.read_bytes()
        parsed = json.loads(original)
        for damaged in (b"{", json.dumps(parsed | {"variables": parsed["variables"][:-1]}).encode(),
                        json.dumps(parsed | {"points": parsed["points"][:-10]}).encode()):
            with self.subTest(size=len(damaged)):
                waveform.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError, "unusable waveform"):
                    record_fleet_campaign.report_facts(report_path, self.request)
                self.assertEqual(self.drive(), [self.stem])
                self.assertEqual(self.S.run(self.campaign, [self.stem], 1, 0, 1), [self.stem])
                self.assertEqual(self.calls.read_text(), calls)
        waveform.write_bytes(original)
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text(), calls)

    def interrupted_after_launch(self):
        """A native receipt for a launched job, with nothing collected yet."""
        job = facts_job(50)
        receipt = json.loads((self.home / "receipt-template.json").read_text()) | {"job_id": job}
        (self.out / "batch-receipt.json").write_text(json.dumps(receipt))
        write_submit_log(self.out, self.request, job)
        return job

    def test_conflicting_receipt_without_report_preserves_ownership_and_blocks_dispatch(self):
        foreign = next(r for r in self.campaign.requests.values() if r.selected_row == 1)
        path = self.out / "batch-receipt.json"
        ledger = self.out / "owned-jobs.json"
        ledger.write_text(json.dumps({"jobs": [], "batch_set": []}))
        original_ledger = ledger.read_bytes()
        (self.home / "state").write_text("running")
        for request_sha, deck_sha in ((foreign.canonical_sha256, foreign.netlist_sha256),
                                      (self.request.canonical_sha256, foreign.netlist_sha256),
                                      (foreign.canonical_sha256, self.request.netlist_sha256)):
            receipt = json.dumps({"job_id": facts_job(90), "request_sha256": request_sha,
                                  "netlist_sha256": deck_sha}).encode()
            path.write_bytes(receipt)
            self.assertEqual(self.drive(), [self.stem])
            self.assertEqual(self.calls.read_text(), "")
            self.assertEqual(path.read_bytes(), receipt)
            self.assertEqual(ledger.read_bytes(), original_ledger)

    def test_legacy_ledger_only_imports_corroborated_jobs(self):
        prior = facts_job(90)
        ledger = self.out / "owned-jobs.json"
        ledger.write_text(json.dumps({"jobs": [prior], "batch_set": []}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        (self.out / "submit1.stderr.log").write_text(uploading(prior))
        self.assertEqual(self.drive(), [])
        self.assertIn(f"--cancel {prior}", self.calls.read_text())
        self.assertEqual(json.loads(ledger.read_bytes())["request_sha256"], self.request.canonical_sha256)

    def test_recorder_waits_for_every_attempt_and_preserves_failed_records(self):
        F = record_fleet_campaign
        self.mode.write_text("error-once")
        self.assertEqual(self.drive(), [])
        failed, returned = [line.split()[1] for line in self.calls.read_text().splitlines() if line.startswith("submit ")]
        pending = facts_job(90)
        aggregate = self.home / "batch-set.json"
        manifest, entry = self.batch_set_return(returned, earlier=[pending])
        self.write_manifest(manifest)
        aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
        self.campaign.aggregate = aggregate
        output = self.home / "record"
        args = ["--run-id", "test", "--reports", str(self.out.parent), "--out", str(output),
                "--batch-set-report", str(aggregate)]
        jobs = {self.stem: F.jobs_by_request()[self.stem]}
        row_count = 16 * len(self.request.points)
        with mock.patch.object(F, "jobs_by_request", return_value=jobs), \
                mock.patch.multiple(F, VARIANT_ROWS=row_count, PHASE2_ROWS=row_count):
            # The recorder sees even an ID not yet imported into the driver's ledger.
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(F.main(args), 1)
                self.assertIn(f"unresolved fleet job {pending}", err.getvalue())
            self.mode.write_text("cancel-fails")
            self.assertEqual(self.drive(), [self.stem])
            aggregate.unlink()  # the unresolved ID now survives in the ledger
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(F.main(args), 1)
                self.assertIn(pending, err.getvalue())
            self.assertFalse(output.exists())
            self.mode.write_text("pass")
            self.assertEqual(self.drive(), [])
            with self.S.attempts.request_lock(self.out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(F.main(args), 1)
                self.assertFalse(output.exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(F.main(args), 0)
        facts, = json.loads((output / "receipt.json").read_bytes())["reports"]
        self.assertEqual(facts["attempts"], {failed: "done", pending: "cancelled", returned: "returned"})
        prior_names = {f"receipt.{failed}.json", "report.not-pass1.json"}
        self.assertEqual({Path(record["name"]).stem for record in facts["prior_records"]}, prior_names)
        import check_evidence_index as C
        with tarfile.open(output / F.ARCHIVE) as tar:
            C.archived_attempts(tar, self.request, facts)
            for name in prior_names:
                raw = gzip.decompress(tar.extractfile(f"{self.stem}/{name}.gz").read())
                self.assertEqual(raw, (self.out / name).read_bytes())
        self.assertEqual(len(X.read_csv(output / "variant-rows.csv")), row_count)
        self.assertEqual(len(X.read_csv(output / "phase2-rows.csv")), row_count)

    def test_admitted_job_is_reattached_not_cancelled_or_resubmitted(self):
        for state in ("running", "pending", "done"):
            with self.subTest(state=state):
                job = self.interrupted_after_launch()
                (self.home / "state").write_text(state)
                self.calls.write_text("")
                self.assertEqual(self.drive(), [])
                self.assertEqual(self.calls.read_text().splitlines(), [f"--job-status {job}", f"--attach {job}"])
                (self.out / "report.json").unlink()

    def test_failed_collection_keeps_the_receipt_and_blocks_resubmission(self):
        job = self.interrupted_after_launch()
        receipt = (self.out / "batch-receipt.json").read_bytes()
        (self.home / "state").write_text("done")
        self.mode.write_text("attach-fails")
        self.assertEqual(self.drive(), [self.stem])
        self.assertNotIn("submit ", self.calls.read_text())
        self.assertNotIn("--cancel", self.calls.read_text())
        self.assertEqual((self.out / "batch-receipt.json").read_bytes(), receipt)
        self.mode.write_text("pass")
        self.assertEqual(self.drive(), [])
        self.assertNotIn("submit ", self.calls.read_text())
        self.assertEqual(json.loads((self.out / "report.json").read_bytes())["environment"]["remote"]["job_id"], job)

    def test_failed_admitted_job_is_replaced_and_its_receipt_kept(self):
        job = self.interrupted_after_launch()
        (self.home / "state").write_text("failed")
        self.assertEqual(self.drive(), [])
        self.assertEqual(self.calls.read_text().count("submit "), 1)
        self.assertEqual(json.loads((self.out / f"receipt.{job}.json").read_bytes())["job_id"], job)

    def test_batch_set_retry_history_comes_from_the_aggregate_and_is_kept(self):
        self.assertEqual(self.drive(), [])
        self.calls.write_text("")
        self.mode.write_text("cancel-fails")
        first = facts_job(30)
        second = json.loads((self.out / "batch-receipt.json").read_bytes())["job_id"]
        member, entry = self.batch_set_return(second, earlier=[first])
        manifest = self.write_manifest(member)
        # Without the aggregate the earlier retry is unknown: nothing is launched.
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        manifest.unlink()
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        aggregate = self.campaign.aggregate
        # The reported job alone does not fill the gap left by the retry.
        aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry | {"shards": []}]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")
        aggregate.write_text(json.dumps({"schema_version": 1, "requests": [entry]}))
        self.assertEqual(self.drive(), [self.stem])
        self.assertIn(f"--cancel {first}", self.calls.read_text())
        self.assertNotIn("submit ", self.calls.read_text())
        # The IDs outlive both batch-set records.
        aggregate.unlink()
        self.calls.write_text("")
        self.assertEqual(self.drive(), [self.stem])
        self.assertIn(f"--cancel {first}", self.calls.read_text())

    def test_ids_in_diagnostic_text_are_not_owned(self):
        other = facts_job(60)
        (self.out / "submit1.stderr.log").write_text(f"error: quota held by {other}; see batch job {other} state=done\n")
        self.assertEqual(self.drive(), [])
        self.assertNotIn(other, self.calls.read_text())

    def test_concurrent_driver_leaves_the_inflight_request_open(self):
        with self.S.attempts.request_lock(self.out, shared=True):
            self.assertFalse((self.out / "submit.lock").exists())
            self.assertEqual(self.drive(), [self.stem])
        with (self.out / "submit.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.drive(), [self.stem])
        self.assertEqual(self.calls.read_text(), "")


if __name__ == "__main__":
    unittest.main()
