#!/usr/bin/env python3
"""Unit tests for the shared SPICE/waveform helpers in _evidence_common.py
(issue #58). Run: python3 sim/test_evidence_common.py"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -I` safe
import _evidence_common as C  # noqa: E402


class SpiceNumber(unittest.TestCase):
    def test_suffixes(self):
        self.assertEqual(C.spice_number("1k"), 1e3)
        self.assertEqual(C.spice_number("1meg"), 1e6)
        self.assertAlmostEqual(C.spice_number("100p"), 1e-10, places=22)
        self.assertEqual(C.spice_number("1.8"), 1.8)
        self.assertEqual(C.spice_number("1e-9"), 1e-9)

    def test_bad(self):
        with self.assertRaises(ValueError):
            C.spice_number("1x")
        with self.assertRaises(ValueError):
            C.spice_number("@@VRBL@@")


class Interp(unittest.TestCase):
    def test_basic_and_clamp(self):
        t, y = [0.0, 1.0, 2.0], [0.0, 10.0, 20.0]
        self.assertEqual(C.interp_at(t, y, 0.5), 5.0)
        self.assertEqual(C.interp_at(t, y, -1), 0.0)
        self.assertEqual(C.interp_at(t, y, 9), 20.0)

    def test_duplicate_timestamp(self):
        t, y = [0.0, 1.0, 1.0, 2.0], [0.0, 1.0, 5.0, 6.0]
        self.assertEqual(C.interp_at(t, y, 1.0), 5.0)
        self.assertEqual(C.interp_at(t, y, 1.5), 5.5)


class Crossings(unittest.TestCase):
    t, y = [0.0, 1.0, 2.0, 3.0], [1.0, 1.0, 0.5, 0.0]

    def test_semantics_differ(self):
        # absolute vs relative to t0
        self.assertAlmostEqual(C.first_crossing_below(self.t, self.y, 0.25, 1.0), 2.5)
        self.assertAlmostEqual(C.first_below(self.t, self.y, 1.0, 0.25), 1.5)
        # already below at start: first sample time vs 0.0
        self.assertEqual(C.first_crossing_below(self.t, self.y, 2.0, 0.5), 1.0)
        self.assertEqual(C.first_below(self.t, self.y, 0.5, 2.0), 0.0)
        self.assertIsNone(C.first_below(self.t, self.y, 0.0, -1.0))
        self.assertIsNone(C.first_crossing_below(self.t, self.y, -1.0, 0.0))


class ReadWrdata(unittest.TestCase):
    def test_layout_and_min_points(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.dat"
            p.write_text("junk\n" + "".join(
                f"{i} {i*2} {i} {i*3}\n" for i in range(5)))
            cols = C.read_wrdata(p, 3)
            self.assertEqual(cols, [[0, 1, 2, 3, 4], [0, 2, 4, 6, 8], [0, 3, 6, 9, 12]])
            with self.assertRaises(RuntimeError):
                C.read_wrdata(p, 10)


class PdkRevision(unittest.TestCase):
    """PDK resolution defaults to ~/.ciel and verifies the tree's
    open_pdks revision against the pin (issue #165)."""

    def _variant(self, root: Path, sources: str | None) -> Path:
        v = root / "sky130A"
        (v / "libs.tech/combined").mkdir(parents=True)
        (v / "libs.tech/combined/sky130.lib.spice").write_text("* lib\n")
        if sources is not None:
            (v / "SOURCES").write_text(sources)
        return v

    def test_match(self):
        with tempfile.TemporaryDirectory() as d:
            v = self._variant(Path(d), f"open_pdks {C.PDK_OPEN_PDKS_COMMIT}\nskywater-pdk abc\n")
            self.assertEqual(C.pdk_revision_problems(v), [])

    def test_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            v = self._variant(Path(d), "open_pdks " + "c6d73a35f524070e85faff4a6a9eef49553ebc2b\n")
            problems = C.pdk_revision_problems(v)
            self.assertEqual(len(problems), 1)
            self.assertIn("expected open_pdks f6eeac7d", problems[0])
            self.assertIn("actual c6d73a35", problems[0])

    def test_missing_sources_is_a_failure(self):
        with tempfile.TemporaryDirectory() as d:
            v = self._variant(Path(d), None)
            self.assertIn("not found", C.pdk_revision_problems(v)[0])
            v2 = self._variant(Path(d) / "x", "skywater-pdk abc\n")
            self.assertIn("no `open_pdks <sha>` line", C.pdk_revision_problems(v2)[0])

    def test_default_root_is_ciel_not_volare(self):
        old = os.environ.pop("PDK_ROOT", None)
        try:
            self.assertEqual(C.resolve_pdk_root(None), Path("~/.ciel").expanduser())
            self.assertNotEqual(C.resolve_pdk_root(None), Path("~/.volare").expanduser())
            os.environ["PDK_ROOT"] = "/somewhere"
            self.assertEqual(C.resolve_pdk_root(None), Path("/somewhere"))
            self.assertEqual(C.resolve_pdk_root("/cli"), Path("/cli"))
        finally:
            os.environ.pop("PDK_ROOT", None)
            if old is not None:
                os.environ["PDK_ROOT"] = old

    def test_env_check_fails_on_stray_revision(self):
        # check_ngspice_available must reject a present library whose SOURCES
        # names another revision, regardless of whether ngspice is on PATH.
        with tempfile.TemporaryDirectory() as d:
            v = self._variant(Path(d), "open_pdks " + "c6d73a35f524070e85faff4a6a9eef49553ebc2b\n")
            lib = C.resolve_ngspice_lib(Path(d), "sky130A")
            self.assertTrue(lib.is_file())
            self.assertFalse(C.check_ngspice_available(lib))
            (v / "SOURCES").write_text(f"open_pdks {C.PDK_OPEN_PDKS_COMMIT}\n")
            self.assertEqual(C.pdk_revision_problems(v), [])


class WorkerPdkStamp(unittest.TestCase):
    """The fail-closed batch-worker stamp gate (#377/#171): only
    `pdk_stamp_comparison.status == "match"` with the pinned commit in the
    worker stamp text qualifies a report; everything else -- mismatch,
    not_comparable, a missing block, a missing environment -- is a
    failure, never a pass."""

    PIN = "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"

    @staticmethod
    def _rep(status, stamp_text=PIN):
        return {"status": "pass", "environment": {"remote": {"worker_environment": {
            "pdk": {"stamp_text": stamp_text},
            "pdk_stamp_comparison": {"status": status}}}}}

    def test_match(self):
        self.assertEqual(C.worker_pdk_stamp_problems(self._rep("match")), [])

    def test_mismatch_is_a_failure(self):
        problems = C.worker_pdk_stamp_problems(
            self._rep("mismatch", "open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b"))
        self.assertEqual(len(problems), 1)
        self.assertIn("status='mismatch'", problems[0])

    def test_not_comparable_is_a_failure(self):
        # the committed 2026-11-15 refresh-op report carries this status
        problems = C.worker_pdk_stamp_problems(self._rep("not_comparable"))
        self.assertEqual(len(problems), 1)
        self.assertIn("not proven at the pin", problems[0])

    def test_missing_block_fails_closed(self):
        self.assertTrue(C.worker_pdk_stamp_problems({"status": "pass", "environment": {}}))
        self.assertTrue(C.worker_pdk_stamp_problems({"status": "pass"}))

    def test_match_without_the_pin_in_the_stamp_text_is_a_failure(self):
        problems = C.worker_pdk_stamp_problems(
            self._rep("match", "open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b"))
        self.assertEqual(len(problems), 1)
        self.assertIn("does not name the pinned commit", problems[0])


class NgspiceVersion(unittest.TestCase):
    """The simulator major version is pinned and checked exactly like the
    PDK revision (issue #300): ngspice-47, compared by parsed major
    version, `unknown` is a mismatch."""

    def test_match(self):
        self.assertEqual(
            C.ngspice_version_problems("** ngspice-47 : Circuit level simulation program"),
            [],
        )

    def test_mismatch(self):
        problems = C.ngspice_version_problems(
            "** ngspice-46 : Circuit level simulation program"
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("expected ngspice-47", problems[0])
        self.assertIn("actual ngspice-46", problems[0])

    def test_banner_build_detail_is_not_a_mismatch(self):
        # Only the parsed major version is compared, so compile options,
        # creation date and banner formatting differences do not fail.
        banner = (
            "******\n** ngspice-47 : Circuit level simulation program\n"
            "** Compiled with KLU Direct Linear Solver\n"
            "** The U. C. Berkeley CAD Group\n"
            "** Creation Date: Sun Mar 31 20:15:14 UTC 2024\n******"
        )
        self.assertEqual(C.ngspice_version_problems(banner), [])

    def test_unknown_is_a_mismatch(self):
        # ngspice_version() returns "unknown" on any failure; that must
        # be a visible problem, never a pass.
        problems = C.ngspice_version_problems("unknown")
        self.assertEqual(len(problems), 1)
        self.assertIn("cannot verify", problems[0])
        self.assertIn(C.NGSPICE_VERSION_PIN, problems[0])

    def test_unparsable_banner_is_a_mismatch(self):
        problems = C.ngspice_version_problems("** no version here **")
        self.assertEqual(len(problems), 1)
        self.assertIn("cannot verify", problems[0])

    def test_env_check_fails_on_stray_simulator(self):
        # check_ngspice_available must reject a PDK tree at the pin when
        # the ngspice it would stamp rows with is a different major
        # version. ngspice_version/which are patched so the test host's
        # own binary (or its absence) does not decide the outcome.
        with tempfile.TemporaryDirectory() as d:
            PdkRevision()._variant(
                Path(d), f"open_pdks {C.PDK_OPEN_PDKS_COMMIT}\n"
            )
            lib = C.resolve_ngspice_lib(Path(d), "sky130A")
            self.assertTrue(lib.is_file())
            real_version, real_which = C.ngspice_version, C.which
            try:
                C.which = lambda name: "/usr/bin/ngspice"
                C.ngspice_version = lambda: "** ngspice-46 : Circuit level simulation program"
                self.assertFalse(C.check_ngspice_available(lib))
                C.ngspice_version = lambda: "** ngspice-47 : Circuit level simulation program"
                self.assertTrue(C.check_ngspice_available(lib))
            finally:
                C.ngspice_version, C.which = real_version, real_which

    def test_env_check_missing_binary_is_a_clean_failure(self):
        # ngspice absent from PATH must stay a failure, not a crash.
        with tempfile.TemporaryDirectory() as d:
            PdkRevision()._variant(Path(d), f"open_pdks {C.PDK_OPEN_PDKS_COMMIT}\n")
            lib = C.resolve_ngspice_lib(Path(d), "sky130A")
            real = C.which
            try:
                C.which = lambda name: None
                self.assertFalse(C.check_ngspice_available(lib))
            finally:
                C.which = real


class Sha256(unittest.TestCase):
    def test_hex_and_prefixed(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x"
            f.write_bytes(b"abc")
            h = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
            self.assertEqual(C.sha256_hex(f), h)
            self.assertEqual(C.sha256_prefixed(f), "sha256:" + h)


class FmtG6(unittest.TestCase):
    def test_six_significant_digits(self):
        self.assertEqual(C.fmt_g6(1.8), "1.8")
        self.assertEqual(C.fmt_g6(0.0), "0")
        self.assertEqual(C.fmt_g6(1e-9), "1e-09")
        self.assertEqual(C.fmt_g6(2.5e-12), "2.5e-12")
        self.assertEqual(C.fmt_g6(1.23456789), "1.23457")
        self.assertEqual(C.fmt_g6(1234567.0), "1.23457e+06")


class Decided(unittest.TestCase):
    def test_classification_and_edges(self):
        self.assertEqual(C.decided(None, 0.9), "none")
        self.assertEqual(C.decided(-0.9, 0.9), "1")
        self.assertEqual(C.decided(0.9, 0.9), "0")
        self.assertEqual(C.decided(-0.89, 0.9), "unresolved")
        self.assertEqual(C.decided(0.0, 0.9), "unresolved")


class TdecInWindow(unittest.TestCase):
    def test_only_positive_in_window_passes(self):
        w = 5e-9
        self.assertFalse(C.tdec_in_window(None, w))
        self.assertFalse(C.tdec_in_window(-1e-12, w))     # pre-enable crossing
        self.assertFalse(C.tdec_in_window(0.0, w))        # coincident crossings
        self.assertTrue(C.tdec_in_window(1e-11, w))
        self.assertTrue(C.tdec_in_window(w, w))           # upper bound inclusive
        self.assertFalse(C.tdec_in_window(w * 1.001, w))


class LoadJson(unittest.TestCase):
    def test_plain_and_gzip(self):
        import gzip
        import json

        doc = {"corners": [{"name": "tt", "v": 1.5}]}
        with tempfile.TemporaryDirectory() as d:
            plain = Path(d) / "klt_report.json"
            plain.write_text(json.dumps(doc))
            gz = Path(d) / "klt_report.json.gz"
            with gzip.open(gz, "wt") as fh:
                json.dump(doc, fh)
            self.assertEqual(C.load_json(plain), doc)
            self.assertEqual(C.load_json(gz), doc)
            self.assertEqual(C.load_json(str(gz)), doc)


class KltProvenance(unittest.TestCase):
    """Key spellings and field order of the evidence-summary envelope are
    contract (committed summaries are append-only), not style (issue #292)."""

    REP = {
        "status": "pass",
        "corner_count": 6,
        "environment": {
            "remote": {"job_id": "j-1", "instance_type": "c6i.2xlarge"},
            "netlist_sha256": "nl",
            "models_lib_sha256": "ml",
            "engine": "ngspice",
            "engine_version": "42",
        },
    }

    def test_flat_default_spelling(self):
        d = C.klt_provenance(self.REP)
        self.assertEqual(list(d), ["klt_status", "corner_count", "batch_job_id",
                                   "batch_instance_type", "netlist_sha256",
                                   "models_lib_sha256", "engine_version"])
        self.assertEqual(d, {"klt_status": "pass", "corner_count": 6, "batch_job_id": "j-1",
                             "batch_instance_type": "c6i.2xlarge", "netlist_sha256": "nl",
                             "models_lib_sha256": "ml", "engine_version": "42"})

    def test_report_prefix_and_engine_replay_spelling(self):
        d = C.klt_provenance(self.REP, hash_prefix="report_", engine=True)
        self.assertEqual(list(d), ["klt_status", "corner_count", "batch_job_id",
                                   "batch_instance_type", "report_netlist_sha256",
                                   "report_models_lib_sha256", "engine", "engine_version"])

    def test_status_key_and_pre_batch_refresh_energy_spelling(self):
        rep = dict(self.REP, provenance={"klt_version": "klt 1.2.3"})
        d = C.klt_provenance(rep, status_key="status",
                             pre_batch={"klt_version": rep["provenance"]["klt_version"]})
        self.assertEqual(list(d), ["status", "corner_count", "klt_version", "batch_job_id",
                                   "batch_instance_type", "netlist_sha256",
                                   "models_lib_sha256", "engine_version"])

    def test_pre_batch_sits_between_corner_count_and_batch_keys(self):
        d = C.klt_provenance(self.REP, pre_batch={"klt_errored": None, "monte_carlo": {"n": 100}})
        self.assertEqual(list(d)[:4], ["klt_status", "corner_count", "klt_errored", "monte_carlo"])

    def test_missing_environment_yields_nones_not_a_crash(self):
        d = C.klt_provenance({"status": "pass", "corner_count": 0})
        self.assertEqual(d, {"klt_status": "pass", "corner_count": 0, "batch_job_id": None,
                             "batch_instance_type": None, "netlist_sha256": None,
                             "models_lib_sha256": None, "engine_version": None})

    def test_scope_constants_pin_the_current_emitted_spellings(self):
        self.assertEqual(C.PROPOSED_RANGE_STATUS, "OPERATING_RANGE_RATIFIED")
        self.assertEqual(C.PROPOSED_RANGE_SCOPE,
                         "27 C and 125 C, tt/ss/ff/sf/fs global corners, VDD=1.8 V, "
                         "per spec/operating-range-decision-PROPOSED.md (ratified)")
        self.assertEqual(C.PROPOSED_RANGE_SCOPE_REPLAY_PREFIX,
                         "27 C and 125 C, tt/ss/ff/sf/fs global corners, VDD 1.8 V")

    def test_historical_pair_pins_the_pre_ratification_spellings(self):
        self.assertEqual(C.HISTORICAL_PROPOSED_RANGE_STATUS, "PROPOSED_OPERATING_RANGE_NOT_RATIFIED")
        self.assertEqual(C.HISTORICAL_PROPOSED_RANGE_SCOPE,
                         "27 C and 125 C, tt/ss/ff/sf/fs global corners, VDD=1.8 V, "
                         "per spec/operating-range-decision-PROPOSED.md")

    def test_range_scope_tag_maps_both_status_tokens_and_refuses_unknown(self):
        # the historical token must reproduce the committed replay summaries'
        # scope tail byte-for-byte (append-only evidence)
        self.assertEqual(C.range_scope_tag(C.HISTORICAL_PROPOSED_RANGE_STATUS),
                         " (PROPOSED range, not ratified)")
        self.assertEqual(C.range_scope_tag(C.PROPOSED_RANGE_STATUS),
                         " (ratified range)")
        with self.assertRaises(SystemExit) as cm:
            C.range_scope_tag("SOME_FUTURE_STATUS")
        self.assertIn("unrecognized evidence status", str(cm.exception.code))


class CsnProvenanceJson(unittest.TestCase):
    def test_relative_conversion_is_machine_independent_and_non_mutating(self):
        prov = {"extract_json_path": C.REPO_ROOT / "layout" / "gain_cell_2t.extract.parasitics.json",
                "klt_version": "0.8.0", "input_content_hash": "sha256:ab", "ground_c_ff": 0.5,
                "coupling_c_ff": 0.1, "coupled_nets": ["rbl"]}
        out = C.c_sn_provenance_json(prov)
        self.assertEqual(out["extract_json_path"], "layout/gain_cell_2t.extract.parasitics.json")
        for k in ("klt_version", "input_content_hash", "ground_c_ff", "coupling_c_ff", "coupled_nets"):
            self.assertEqual(out[k], prov[k], k)
        self.assertEqual(list(out), list(prov))                      # field order preserved (json.dumps contract)
        self.assertIsInstance(prov["extract_json_path"], Path)       # input dict untouched (loader Path contract)

    def test_out_of_repo_path_refused_with_clear_message_not_a_traceback(self):
        with self.assertRaises(SystemExit) as cm:
            C.c_sn_provenance_json({"extract_json_path": "/etc/passwd"})
        self.assertIn("outside the repo root", str(cm.exception.code))


class ReportRunId(unittest.TestCase):
    """The run-id parse the six analyzers retyped inline in three spellings (issue #487); the
    `.json.gz` spelling is the one aged-read / sense-stage / write-disturb could not read."""

    def test_plain_and_gzip_names(self):
        self.assertEqual(C.report_run_id(Path("results/klt_report_20261118T201556Z.json")), "20261118T201556Z")
        self.assertEqual(C.report_run_id(Path("results/klt_report_20261010T005003Z.json.gz")), "20261010T005003Z")
        self.assertEqual(C.report_run_id("klt_report_X"), "X")            # no suffix: the stem is the run id

    def test_family_prefix_and_absent_prefix(self):
        self.assertEqual(C.report_run_id(Path("klt_report_d5030_RUN.json.gz"), "klt_report_d5030_"), "RUN")
        self.assertEqual(C.report_run_id(Path("klt_report_fine_F.json")), "fine_F")   # refresh-energy's fine run
        with self.assertRaises(ValueError):
            C.report_run_id(Path("klt_report_d5030_RUN.json"), "klt_report_d60000_")
        with self.assertRaises(ValueError):
            C.report_run_id(Path("sense_summary_RUN.json"))


class CheckNewOutputs(unittest.TestCase):
    """The append-only guard (CLAUDE.md: sim/ results are append-only evidence), one definition
    for every analyzer; the message and the caller's exit 2 are the committed CLI contract."""

    def test_all_new_is_silent_and_true(self):
        with tempfile.TemporaryDirectory() as d:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertTrue(C.check_new_outputs(Path(d) / "a.csv", Path(d) / "b.json"))
                self.assertTrue(C.check_new_outputs())
            self.assertEqual(err.getvalue(), "")

    def test_first_existing_path_is_named_once_and_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            new, first, second = Path(d) / "new.csv", Path(d) / "first.json", Path(d) / "second.csv"
            second.write_text("committed")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertFalse(C.check_new_outputs(new, second))
            self.assertEqual(err.getvalue(), f"refusing to overwrite existing evidence file {second}\n")
            first.write_text("committed")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertFalse(C.check_new_outputs(new, first, second))
            self.assertEqual(err.getvalue(), f"refusing to overwrite existing evidence file {first}\n")
            self.assertEqual((first.read_text(), second.read_text()), ("committed", "committed"))
            self.assertFalse(new.exists())


class CheckCleanReport(unittest.TestCase):
    def test_clean_pass_is_silent_and_true(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertTrue(C.check_clean_report({"status": "pass", "errored": 0, "corners": []}))
        self.assertEqual(err.getvalue(), "")

    def test_failed_or_errored_report_names_status_and_count(self):
        for rep in ({"status": "fail", "errored": 3}, {"status": "pass", "errored": 1}, {"status": "error", "errored": 10}):
            with self.subTest(rep=rep), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertFalse(C.check_clean_report(rep))
                self.assertEqual(err.getvalue(), f"report status {rep['status']!r}, {rep['errored']} errored corners: "
                                                 "results not produced\n")


class WriteDictCsv(unittest.TestCase):
    ROWS = [dict(corner="tt", temp_c=27, v=1.5, ok=True), dict(corner="sf", temp_c=125, v=None, ok=False)]

    def test_default_dialect_keeps_crlf_and_the_first_rows_column_order(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "points.csv"
            C.write_dict_csv(p, self.ROWS)
            self.assertEqual(p.read_bytes(),
                             b"corner,temp_c,v,ok\r\ntt,27,1.5,True\r\nsf,125,,False\r\n")

    def test_explicit_line_terminator_is_honoured(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "points.csv"
            C.write_dict_csv(p, self.ROWS, lineterminator="\n")
            self.assertEqual(p.read_bytes(), b"corner,temp_c,v,ok\ntt,27,1.5,True\nsf,125,,False\n")


class WriteSummaryJson(unittest.TestCase):
    def test_indent_one_and_one_trailing_newline(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "summary.json"
            C.write_summary_json(p, {"run_id": "X", "klt": {"klt_status": "pass", "corner_count": 10}})
            self.assertEqual(p.read_text(),
                             '{\n "run_id": "X",\n "klt": {\n  "klt_status": "pass",\n  "corner_count": 10\n }\n}\n')

    def test_default_hook_passes_through_like_refresh_energy(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "summary.json"
            C.write_summary_json(p, {"path": Path("/tmp/x")}, default=str)
            self.assertEqual(json.loads(p.read_text()), {"path": "/tmp/x"})
            with self.assertRaises(TypeError):           # without the hook a Path is still not serialisable
                C.write_summary_json(p, {"path": Path("/tmp/x")})


class BatchFleetJobs(unittest.TestCase):
    def test_sorted_unique_non_empty_job_ids(self):
        rep = {"environment": {"remote": {"fleet": [{"job_id": "j-2"}, {"job_id": "j-1"},
                                                    {"job_id": "j-2"}, {"job_id": None}, {}]}}}
        self.assertEqual(C.batch_fleet_jobs(rep), ["j-1", "j-2"])

    def test_absent_fleet_is_empty_not_a_crash(self):
        for rep in ({}, {"environment": {}}, {"environment": None}, {"environment": {"remote": None}},
                    {"environment": {"remote": {"fleet": None}}}):
            with self.subTest(rep=rep):
                self.assertEqual(C.batch_fleet_jobs(rep), [])


class MinPassingTail(unittest.TestCase):
    """The monotone-from-above search refresh-op (minimal passing pulse) and sense-stage (minimum
    resolvable level) each carried inline; the same cases test_refresh_op.py pins on
    `min_pass_from_above`, which now wraps this."""

    def test_lowest_index_whose_whole_tail_passes(self):
        self.assertEqual(C.min_passing_tail([False, True, False, True, True]), 3)
        self.assertEqual(C.min_passing_tail([True] * 5), 0)
        self.assertEqual(C.min_passing_tail([False, True, True]), 1)

    def test_unfound_when_the_top_of_the_grid_fails_or_nothing_is_swept(self):
        self.assertEqual(C.min_passing_tail([True, True, True, True, False]), None)
        self.assertEqual(C.min_passing_tail([False]), None)
        self.assertEqual(C.min_passing_tail([]), None)


class ParseBitcellCards(unittest.TestCase):
    """Verbatim M_WR/M_RD bitcell card reader shared by loaded-column and sense-stage (issue #529),
    distinct from `parse_cards` which normalizes parameter whitespace."""

    def test_committed_bitcell_netlist_preserves_verbatim_param_spacing(self):
        design = C.REPO_ROOT / "design" / "gain_cell_2t.spice"
        devs = C.parse_bitcell_cards(design)
        self.assertEqual(set(devs), {"M_WR", "M_RD"})
        norm = C.parse_cards(design)
        for dev in ("M_WR", "M_RD"):
            model, params = devs[dev]
            self.assertEqual(model, "sky130_fd_pr__nfet_01v8")
            self.assertIn("nrd=0.69047619047619  nrs=0.69047619047619", params)
            self.assertEqual(" ".join(params.split()), norm[dev][2])

    def test_continuation_joining_and_distinct_write_read_cards(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "gain_cell_2t.spice"
            p.write_text(
                "* header comment\n"
                "**.subckt gain_cell_2t wl bl rwl rbl\n"
                "XM_RD rbl sn rwl GND nfet_rd L=0.18 W=0.84\n"
                "+  nrs=0.35 m=2   \n"
                "XM_OTHER a b c d nfet_aux L=0.15 W=1.0\n"
                "XM_WR sn wl bl GND nfet_wr L=0.15 W=0.42\n"
                "+ nrs=0.69 m=1\n"
                ".end\n"
            )
            self.assertEqual(
                C.parse_bitcell_cards(p),
                {
                    "M_RD": ("nfet_rd", "L=0.18 W=0.84   nrs=0.35 m=2"),
                    "M_WR": ("nfet_wr", "L=0.15 W=0.42  nrs=0.69 m=1"),
                },
            )

    def test_missing_card_preserves_runtime_error(self):
        with tempfile.TemporaryDirectory() as d:
            for name, body in (
                ("empty.spice", "* no cards\n.end\n"),
                ("wr_only.spice", "XM_WR sn wl bl GND nfet L=0.15 W=0.42\n"),
                ("rd_only.spice", "XM_RD rbl sn rwl GND nfet L=0.15 W=0.42\n"),
            ):
                with self.subTest(case=name):
                    p = Path(d) / name
                    p.write_text(body)
                    with self.assertRaisesRegex(
                        RuntimeError,
                        r"^could not parse M_WR/M_RD from design/gain_cell_2t\.spice$",
                    ):
                        C.parse_bitcell_cards(p)

    def test_loaded_column_and_sense_stage_delegate_without_reinlining(self):
        for rel in ("sim/loaded-column/run_loaded_column.py", "sim/sense-stage/gen_sense_stage.py"):
            src = (C.REPO_ROOT / rel).read_text()
            self.assertIn("parse_bitcell_cards(DESIGN_NETLIST)", src, rel)
            self.assertNotIn("X(M_WR|M_RD)", src, rel)
            self.assertNotIn("could not parse M_WR/M_RD", src, rel)


if __name__ == "__main__":
    unittest.main()
