#!/usr/bin/env python3
"""Tests for gen_bitcell_transient.py / reduce_bitcell_transient.py (issue #182).
Run: python3 -I sim/bitcell-transient/test_gen_bitcell_transient.py"""
import contextlib
import csv
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_bitcell_transient as G  # noqa: E402
import reduce_bitcell_transient as RED  # noqa: E402
import run_bitcell_transient as R  # noqa: E402
import _evidence_common as EC  # noqa: E402  # after R: R puts sim/ on sys.path

RESULTS = HERE / "results"
MISMATCH_RUN = "20261102T1845Z"  # the worker stamped the retired pin: fleet-stamp rows
MATCH_RUN = "20261219T1846Z"  # the worker stamped the repo pin: qualified rows
# Report stems of the 20 requests: `klt_report_<stem>_<RUN_ID>.json` drops the
# requests' `request_` prefix (the README's archive naming).
REQUESTS = (
    [G.read_name(d)[:-5].removeprefix("request_") for d in (1, 0)]
    + [G.hold_name(1, t, c)[:-5].removeprefix("request_") for t in G.TEMPS_C for c in G.PROCESS_CORNERS]
    + [G.hold_name(0, t)[:-5].removeprefix("request_") for t in G.TEMPS_C]
)


def run_stem(report: Path, run_id: str) -> str:
    """The request stem of `klt_report_<stem>_<run_id>.json` (no `request_` prefix)."""
    suffix = f"_{run_id}.json"
    name = report.name
    if not (name.startswith("klt_report_") and name.endswith(suffix)):
        raise ValueError(f"{name} is not a klt_report_<stem>_{run_id}.json")
    return name[len("klt_report_"):-len(suffix)]


def run_reports(results: Path, run_id: str) -> list[Path]:
    """The committed reports of one fleet run. `results/` archives one report
    set per run of the same requests (`klt_report_<stem>_<RUN_ID>.json`), so a
    stem is unique only within a run."""
    reports = sorted(results.glob(f"klt_report_*_{run_id}.json"))
    if len(reports) != len(REQUESTS):
        raise AssertionError(f"{results}: run {run_id} has {len(reports)} reports, expected {len(REQUESTS)}")
    return reports


@contextlib.contextmanager
def run_dir(results: Path, run_id: str) -> Iterator[Path]:
    """A scratch directory holding only one run's reports: what the reducer's
    `--reports-dir` takes once the archive holds several runs per stem."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for report in run_reports(results, run_id):
            shutil.copyfile(report, root / report.name)
        yield root


class Generator(unittest.TestCase):
    def render_stimulus(self, template):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "template.spice"
            path.write_text(template)
            with mock.patch.object(G, "TEMPLATE", path):
                return G.single_cell_stimulus().splitlines()

    def test_template_stimulus_requires_one_card_per_name(self):
        cards = {
            "vwl": "vwl wl 0 0",
            "vbl": "vbl bl 0 1",
            "vrwl": "vrwl rwl 0 2",
            "vrbl": "vrbl rbl 0 3",
            ".ic v(sn)": ".ic v(sn)=4",
        }
        template = "\n".join([*cards.values(), "vwl_aux aux 0 0", ".ic v(aux)=0"])
        self.assertEqual(self.render_stimulus(template), list(cards.values()))
        for name, card in cards.items():
            for problem, replacement in (
                ("missing", f"* {card}"),
                ("duplicate", f"{card}\n{card.upper()}"),
            ):
                with self.subTest(name=name, problem=problem):
                    with self.assertRaises(G.GenError) as caught:
                        self.render_stimulus(template.replace(card, replacement))
                    self.assertIn(name, str(caught.exception))

    def test_only_active_top_level_definitions_count(self):
        template = G.TEMPLATE.read_text()
        for name in ("vwl", "vbl", "vrwl", "vrbl", ".ic v(sn)"):
            card = next(line for line in template.splitlines() if line.startswith(name))
            for scope in (
                ".SUBCKT helper unused\n{}\n.ENDS helper",
                ".subckt outer a\n.subckt inner b\n.ends inner\n{}\n.ends outer",
                ".macro helper unused\n{}\n.eom",
                ".control\n{}\n.endc",
                ".if (0)\n{}\n.endif",
                ".if (1)\n.elseif (1)\n{}\n.else\n{}\n.endif",
                ".if (0)\n.if (VDD)\n{}\n.endif\n.endif",
            ):
                hidden = scope.replace("{}", card)
                with self.subTest(name=name, scope=scope):
                    with self.assertRaises(G.GenError) as caught:
                        self.render_stimulus(template.replace(card, hidden))
                    self.assertIn(f"one {name} stimulus definition, found 0", str(caught.exception))
                    active = card + " ; top level"
                    cards = self.render_stimulus(template.replace(card, hidden + "\n" + active))
                    self.assertIn(active, cards)
                    self.assertNotIn(card, cards)

    def test_conditional_definitions_use_the_selected_branch_or_name_the_card(self):
        template = G.TEMPLATE.read_text()
        for name in ("vwl", "vbl", "vrwl", "vrbl", ".ic v(sn)"):
            card = next(line for line in template.splitlines() if line.startswith(name))
            chosen = card + " ; selected"
            branches = f".IF(0)\n{card}\n.ELSEIF (1)\n{chosen}\n.ELSE\n{card}\n.ENDIF"
            with self.subTest(name=name):
                self.assertIn(chosen, self.render_stimulus(template.replace(card, branches)))
                for guarded in (f".if (VDD)\n{card}\n.endif", f".if (VDD)\n.else\n{card}\n.endif"):
                    with self.assertRaises(G.GenError) as caught:
                        self.render_stimulus(template.replace(card, guarded))
                    self.assertIn(name, str(caught.exception))
                    self.assertIn("conditional", str(caught.exception))

    def test_waveforms_include_continuations_across_comments_and_blanks(self):
        continuation = r"\\"
        cards = [
            f"{source} {source[1:]} 0 pwl(0 0\n* rising edge\n+ 2n 1.8\n\n+ 3n 1.8 "
            f"{continuation}\n4n 1.8)"
            for source in ("vwl", "vbl", "vrwl", "vrbl")
        ]
        cards.append(".ic v(sn)=0")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "template.spice"
            path.write_text("\n* between cards\n".join(cards))
            with mock.patch.object(G, "TEMPLATE", path):
                self.assertEqual(G.single_cell_stimulus(), "\n".join(cards))

    def test_storage_node_assignments_on_logical_ic_cards(self):
        continuation = r"\\"
        template = G.TEMPLATE.read_text()
        original = next(line for line in template.splitlines() if line.startswith(".ic "))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "template.spice"
            with mock.patch.object(G, "TEMPLATE", path):
                for card in (
                    ".ic v(bl)=0 V(SN)=1.2",
                    ".ic v(sn) 1.2",
                    ".ic v(sn)1.2",
                    f".ic v(bl)=0 {continuation}\nV(SN) 1.2",
                    ".ic v(bl)=0 ; v(sn)=8\n* v(sn)=9 is a comment\n+ V(SN) = 1.2",
                    ".ic; initial voltages\n+ v(bl)=0,v(sn)=1.2",
                ):
                    with self.subTest(card=card):
                        path.write_text(template.replace(original, card))
                        self.assertIn(card, G.single_cell_stimulus())
                for duplicate in (
                    original + "\n.ic v(bl)=0 v(sn)=1.2",
                    original + "\n.ic v(sn) 1.2",
                    original + " V(SN)1.2",
                    f"{original} {continuation}\nV(SN) 1.2",
                    original + "\n+ V(SN)=1.2",
                ):
                    with self.subTest(duplicate=duplicate):
                        path.write_text(template.replace(original, duplicate))
                        with self.assertRaisesRegex(G.GenError, r"\.ic v\(sn\).*found 2"):
                            G.single_cell_stimulus()

    def test_unavailable_request_tokens_name_the_card_and_token(self):
        template = G.TEMPLATE.read_text()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "template.spice"
            with mock.patch.object(G, "TEMPLATE", path):
                for name in ("vwl", "vbl", "vrwl", "vrbl", ".ic v(sn)"):
                    original = next(line for line in template.splitlines() if line.startswith(name))
                    for token in ("@@TMAX@@", "@@TSTOP@@"):
                        with self.subTest(name=name, token=token):
                            card = (f".ic v(sn)={token}" if name.startswith(".ic")
                                    else f"{name} {name[1:]} 0 pwl(0 0\n+ {token} 1)")
                            path.write_text(template.replace(original, card))
                            with self.assertRaises(G.GenError) as caught:
                                G.render_deck(1, 0.6)
                            self.assertIn(f"{name} stimulus", str(caught.exception))
                            self.assertIn(token, str(caught.exception))

    def test_capacitance_token_uses_the_batch_load_and_requires_one_on_pex(self):
        template = G.TEMPLATE.read_text()
        original = next(line for line in template.splitlines() if line.startswith("vbl "))
        card = "vbl bl 0 dc @@C_SN_F@@ ; request uses @@TMAX@@"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "template.spice"
            path.write_text(template.replace(original, card))
            with mock.patch.object(G, "TEMPLATE", path):
                self.assertIn("vbl bl 0 dc 6.000000e-16", G.render_deck(1, 0.6))
                with self.assertRaisesRegex(G.GenError, "vbl stimulus.*@@C_SN_F@@"):
                    G.single_cell_stimulus()

    def test_committed_files_are_current_and_byte_identical_on_rerun(self):
        first, second = G.render_all(), G.render_all()
        self.assertEqual(first, second)
        for name, text in first.items():
            self.assertEqual((HERE / name).read_text(), text, f"{name} is stale: re-run gen_bitcell_transient.py")

    def test_no_absolute_include_or_control_block(self):
        for d in (1, 0):
            deck = (HERE / f"bitcell_d{d}.spice").read_text()
            self.assertNotIn(".include", deck)
            self.assertNotIn(".control", deck)
            self.assertNotIn("/home/", deck)

    def test_design_devices_inlined_verbatim(self):
        deck = (HERE / "bitcell_d1.spice").read_text()
        for line in G.design_device_lines():
            self.assertIn(line, deck)

    def test_read_request_uses_fine_tmax_not_hold_tmax(self):
        req = G.build_read(1)
        self.assertTrue(req["analysis"]["args"].endswith("1.000000e-11"))
        hold = G.build_hold(1, 125, 1e-4, "tt")
        self.assertNotEqual(hold["analysis"]["args"].split()[-1], "1.000000e-11")

    def test_pvt_coverage(self):
        self.assertEqual(len(G.PROCESS_CORNERS) * len(G.TEMPS_C), 15)
        self.assertEqual(G.build_read(1)["corners"]["temperature_c"], [-40, 27, 125])

    def test_leakage_loader_ignores_other_pin(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "l.csv"
            with p.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["pdk_open_pdks_commit", "corner", "temp_c", "ileak_a"])
                w.writerow(["c6d73a35f524070e85faff4a6a9eef49553ebc2b", "tt", "27", "9e-9"])
                w.writerow([G.PIN, "tt", "27", "2e-12"])
            self.assertEqual(G.load_leakage_current_pin(p), {("tt", 27): 2e-12})

    def test_leakage_loader_skips_malformed_rows(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "l.csv"
            with p.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["pdk_open_pdks_commit", "corner", "temp_c", "ileak_a"])
                w.writerow([G.PIN, "tt", "27", "NaN"])
                w.writerow([G.PIN, "tt"])
                w.writerow([G.PIN, "tt", "27"])
                w.writerow([G.PIN, "ss", "125", "not-a-float"])
                w.writerow([G.PIN, "ff", "12x5", "1e-12"])
                w.writerow([G.PIN, "ff", "27", "inf"])
                w.writerow([G.PIN, "ss", "27", "-inf"])
                w.writerow([G.PIN, "tt", "27", "2e-12"])
                w.writerow([G.PIN, "tt", "27", "1e-12"])
            leak = G.load_leakage_current_pin(p)
            self.assertEqual(leak, {("tt", 27): 2e-12})
            self.assertEqual(G.hold_window_s(leak, 27, 1.0, corner="tt"),
                             R.seed_hold_window(2e-12, 1.0))

    def test_hold_end_instant_inside_tstop(self):
        req = G.build_hold(1, 27, 5e-3, "tt")
        stop = float(req["analysis"]["args"].split()[1])
        end = [m for m in req["measurements"] if m["name"] == "v_sn_hold_end_v"][0]["spice"]
        self.assertLess(float(end.split("AT=")[1]), stop)

    def test_read_sample_instants_track_tedge(self):
        # issue #510: the 5*TEDGE read-phase settle is one definition.
        p = {"TRWL_ON": 30e-9, "TRWL_OFF": 50e-9, "TEDGE": 1e-9}
        self.assertEqual(R.read_sample_instants(p), (25e-9, 45e-9))

    def test_deck_cards_and_driver_share_the_read_sample_instants(self):
        t_pre, t_rend = R.read_sample_instants(G.params())
        hold = {m["name"]: m["spice"] for m in G.hold_measurements(1, 1e-3)}
        self.assertTrue(hold["v_sn_after_write_settled_v"].endswith(f"AT={G.g(t_pre)}"))
        self.assertTrue(hold["v_sn_read_gate_v"].endswith(f"AT={G.g(t_rend)}"))
        read = {m["name"]: m["spice"] for m in G.read_measurements()}
        self.assertTrue(read["i_rbl_deselect_raw_a"].endswith(f"AT={G.g(t_pre)}"))
        self.assertTrue(read["i_read_raw_a"].endswith(f"AT={G.g(t_rend)}"))


class CsvRow(unittest.TestCase):
    """Issue #510: the 31-column results row is built once (R.build_csv_row)
    for the local driver and the batch reducer."""

    PROV = {
        "timestamp_utc": "2026-01-01T00:00:00+00:00",
        "repo_git_sha": "0" * 40,
        "pdk_open_pdks_commit": G.PIN,
        "ngspice_version": "ngspice-42",
        "corner": "tt",
        "temp_c": 27,
        "stored_value": 1,
        "c_sn_ff": 0.396396,
        "c_sn_source": "extracted",
        "vdd_v": 1.8,
        "vrbl_bias_v": 0.9,
    }
    M = {
        "v_sn_end_wl_pulse_v": 1.5,
        "v_sn_after_write_settled_v": 1.4,
        "v_sn_read_gate_v": 1.3,
        "v_sn_hold_start_v": 1.2,
        "v_sn_hold_end_v": 1.1,
        "dvdt_hold_start_v_per_s": -2e-3,
        "i_read_a": 2e-6,
        "i_rbl_deselect_a": 1e-9,
        "t_ret_tran_s": 3.5e-5,
    }

    def _row(self, prov=None, m=None, **kw):
        args = dict(tmax=5e-9, tstop=1e-3, hold_window=1e-3, delta_v=0.9, ratio=2.5, notes="n")
        args.update(kw)
        return R.build_csv_row({**self.PROV, **(prov or {})}, G.params(), {**self.M, **(m or {})}, **args)

    def test_key_order_is_csv_fields(self):
        self.assertEqual(len(R.CSV_FIELDS), 31)
        self.assertEqual(list(self._row()), R.CSV_FIELDS)

    def test_stored_one_formats_every_field(self):
        row = self._row()
        p = G.params()
        self.assertEqual(row["c_sn_ff"], "0.396396")
        self.assertEqual(row["t_edge_ns"], round(p["TEDGE"] * 1e9, 6))
        self.assertEqual(row["t_wl_pulse_ns"], round((p["TWL_OFF"] - p["TWL_ON"]) * 1e9, 6))
        self.assertEqual(row["t_rwl_pulse_ns"], round((p["TRWL_OFF"] - p["TRWL_ON"]) * 1e9, 6))
        self.assertEqual(row["v_sn_read_disturb_v"], f"{1.2 - 1.4:.6f}")
        self.assertEqual(row["i_read_a"], "2.000000e-06")
        self.assertEqual(row["i_read_ratio_1_over_0"], "2.500000e+00")
        self.assertEqual(row["t_ret_tran_s"], "3.500000e-05")
        self.assertEqual(row["t_ret_linear_extrap_s"], f"{0.9 / 2e-3:.6e}")
        self.assertEqual(row["delta_v_sense_margin_v_ASSUMPTION"], 0.9)
        self.assertEqual(row["tmax_s"], "5.000000e-09")
        self.assertEqual(row["notes"], "n")

    def test_stored_zero_blanks_the_retention_columns_only(self):
        # a stored '0' has no charge to decay: both t_ret_* blank, all
        # sampled levels still recorded
        row = self._row(prov={"stored_value": 0})
        self.assertEqual(row["stored_value"], 0)
        self.assertEqual(row["t_ret_tran_s"], "")
        self.assertEqual(row["t_ret_linear_extrap_s"], "")
        self.assertEqual(row["v_sn_hold_start_v"], "1.200000")
        self.assertEqual(row["dvdt_hold_start_v_per_s"], "-2.000000e-03")

    def test_unresolved_crossing_blanks_only_t_ret_tran(self):
        row = self._row(m={"t_ret_tran_s": None})
        self.assertEqual(row["t_ret_tran_s"], "")
        self.assertNotEqual(row["t_ret_linear_extrap_s"], "")

    def test_flat_dvdt_blanks_the_extrapolation(self):
        row = self._row(m={"dvdt_hold_start_v_per_s": -1e-4})
        self.assertEqual(row["t_ret_linear_extrap_s"], "")
        self.assertEqual(row["t_ret_tran_s"], "3.500000e-05")

    def test_none_ratio_is_blank(self):
        self.assertEqual(self._row(ratio=None)["i_read_ratio_1_over_0"], "")


class DeltaVSingleSource(unittest.TestCase):
    def test_default_delta_v_is_the_canonical_constant(self):
        # issue #314: DEFAULT_DELTA_V must be the single canonical DELTA_V_V
        # (sim/_evidence_common.py), not a hand-synchronized numeric copy.
        # Direct identity, not a monkeypatch -- the runner binds DELTA_V_V at
        # import time and gen_bitcell_transient binds the hold-window default
        # argument at def time, so patching module attributes reaches neither.
        self.assertEqual(R.DEFAULT_DELTA_V, EC.DELTA_V_V)
        self.assertEqual(R.DEFAULT_DELTA_V.hex(), EC.DELTA_V_V.hex())
        self.assertEqual(G.hold_window_s.__defaults__[0], EC.DELTA_V_V)


class HoldSlopeWindowSingleSource(unittest.TestCase):
    """Issue #542: the hold-slope interval (the first 2 % of the hold window
    the README defines t_ret_linear_extrap_s on) is one definition,
    R.HOLD_SLOPE_WINDOW_FRACTION, behind the driver's measure(), the
    generator's slope-end `.meas` card and the reducer's divisor. Patched to
    another fraction, all three must follow."""

    WINDOW = 1e-3
    K = 1e6

    def test_default_is_the_documented_two_percent(self):
        self.assertEqual(R.HOLD_SLOPE_WINDOW_FRACTION, 0.02)
        self.assertEqual(R.HOLD_SLOPE_WINDOW_FRACTION.hex(), (0.02).hex())

    def test_generator_slope_end_instant_follows_the_runner_fraction(self):
        th = G.params()["THOLD_START"]
        window = G.hold_tstop(self.WINDOW) - th
        with mock.patch.object(R, "HOLD_SLOPE_WINDOW_FRACTION", 0.05):
            hold = {m["name"]: m["spice"] for m in G.hold_measurements(1, self.WINDOW)}
        self.assertTrue(hold["v_sn_slope_end_v"].endswith(f"AT={G.g(th + 0.05 * window)}"))

    def test_driver_secant_slope_follows_the_runner_fraction(self):
        """On V(sn) = V0 - K (t - THOLD_START)^2 the secant slope over the
        first f of the window is -K f W, so it tells the fraction apart (a
        linear ramp's slope would not)."""
        p = G.params()
        th = p["THOLD_START"]
        t = [0.0, th] + [th + (k / 1000) * self.WINDOW for k in range(1, 1001)]
        vsn = [1.2 if ti <= th else 1.2 - self.K * (ti - th) ** 2 for ti in t]
        with mock.patch.object(R, "HOLD_SLOPE_WINDOW_FRACTION", 0.05):
            m = R.measure(t, vsn, p, self.WINDOW, 0.9)
        self.assertAlmostEqual(m["dvdt_hold_start_v_per_s"], -self.K * 0.05 * self.WINDOW, delta=1e-9)

    def test_reducer_divisor_follows_the_runner_fraction(self):
        """Every row's dvdt is (v_sn_slope_end_v - v_sn_hold_start_v) over
        fraction x hold window, with the fraction taken from the runner."""
        with (mock.patch.object(R, "HOLD_SLOPE_WINDOW_FRACTION", 0.05),
              mock.patch.object(R, "build_csv_row", wraps=R.build_csv_row) as spy,
              run_dir(RESULTS, MISMATCH_RUN) as root):
            rows, _ = RED.build_rows(root)
        self.assertEqual(len(rows), 30)
        self.assertEqual(spy.call_count, 30)
        for call in spy.call_args_list:
            m, w = call.args[2], call.kwargs["hold_window"]
            self.assertEqual(m["dvdt_hold_start_v_per_s"],
                             (m["v_sn_slope_end_v"] - m["v_sn_hold_start_v"]) / (0.05 * w))


class Reducer(unittest.TestCase):
    def test_ladder_crossing_cubic_exact_on_cubic(self):
        f = lambda v: 3e-3 - 2e-3 * v + 1e-3 * v * v - 5e-4 * v ** 3
        ladder = {mv / 1000: f(mv / 1000) for mv in G.LADDER_MV}
        self.assertAlmostEqual(RED.ladder_crossing(0.1362, ladder), f(0.1362), places=12)

    def test_ladder_crossing_outside_or_uncrossed_is_none(self):
        ladder = {mv / 1000: 1e-3 for mv in G.LADDER_MV}
        self.assertIsNone(RED.ladder_crossing(0.9, ladder))
        self.assertIsNone(RED.ladder_crossing(0.1, {0.05: None, 0.075: None, 0.1: None, 0.125: None}))

    @staticmethod
    def _hold_ms(vhs: float, crossed: dict[float, float]) -> dict:
        m = {G.ladder_name(mv): crossed.get(mv / 1000) for mv in G.LADDER_MV}
        m["v_sn_hold_start_v"] = vhs
        return m

    def test_resolve_ladder_t_ret_crosses_at_hold_start_minus_delta_v(self):
        # issue #510: the ladder/threshold/floor unpacker shared with pex_bench.
        f = lambda v: 3e-3 - 2e-3 * v + 1e-3 * v * v - 5e-4 * v ** 3
        res = RED.resolve_ladder_t_ret(self._hold_ms(1.2, {mv / 1000: f(mv / 1000) for mv in G.LADDER_MV}), 0.9)
        self.assertEqual(res["threshold_v"], 1.2 - 0.9)
        self.assertTrue(res["threshold_reachable"])
        self.assertAlmostEqual(res["t_ret_tran_s"], f(0.3), places=12)
        self.assertEqual(sorted(res["ladder"]), [mv / 1000 for mv in G.LADDER_MV])

    def test_resolve_ladder_t_ret_floor_is_unreachable_even_if_rungs_crossed(self):
        res = RED.resolve_ladder_t_ret(self._hold_ms(0.94, {mv / 1000: 1e-3 for mv in G.LADDER_MV}))
        self.assertFalse(res["threshold_reachable"])
        self.assertIsNone(res["t_ret_tran_s"])

    def test_resolve_ladder_t_ret_reachable_but_uncrossed_is_none(self):
        res = RED.resolve_ladder_t_ret(self._hold_ms(1.2, {}))
        self.assertTrue(res["threshold_reachable"])
        self.assertIsNone(res["t_ret_tran_s"])

    def test_load_report_reads_gzipped_reports(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "klt_report_request_hold_d1_tt_t27.json.gz"
            with gzip.open(p, "wt") as fh:
                json.dump({"status": "pass"}, fh)
            self.assertEqual(RED.load_report(p), {"status": "pass"})
            with gzip.open(p, "wt") as fh:
                json.dump({"status": "fail", "failed": 1}, fh)
            with self.assertRaises(RED.ReduceError):
                RED.load_report(p)

    @mock.patch.object(RED.datetime, "datetime")
    def test_build_rows_matches_plain_reports_for_each_gzip_layout(self, clock):
        clock.now.return_value = datetime(2026, 11, 2, tzinfo=timezone.utc)
        with run_dir(RESULTS, MISMATCH_RUN) as results:
            expected_rows, expected_warnings = RED.build_rows(results)
            self.assertEqual(len(expected_rows), 30)
            read_report, = results.glob("klt_report_read_d1_*.json")
            compressed = gzip.compress(read_report.read_bytes())
            plain = [p for p in results.glob("klt_report_*.json") if p != read_report]
            for name in ("request_read_d1/report.json.gz", "klt_report_request_read_d1.json.gz",
                         read_report.name + ".gz"):
                with self.subTest(name=name), tempfile.TemporaryDirectory() as td:
                    root = Path(td)
                    for report in plain:
                        shutil.copyfile(report, root / report.name)
                    path = root / name
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(compressed)
                    self.assertEqual(RED.build_rows(root), (expected_rows, expected_warnings))

    def test_exact_report_precedence_and_ambiguous_timestamped_reports(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stem = "request_read_d1"
            (root / stem).mkdir()
            exact = [root / stem / "report.json", root / stem / "report.json.gz",
                     root / f"klt_report_{stem}.json", root / f"klt_report_{stem}.json.gz"]
            timestamped = [root / "klt_report_read_d1_first.json", root / "klt_report_read_d1_second.json.gz"]
            for path in exact + timestamped:
                path.touch()
            for path in exact:
                self.assertEqual(RED.find_report(root, stem), path)
                path.unlink()
            with self.assertRaisesRegex(RED.ReduceError, "no unique report for request_read_d1"):
                RED.find_report(root, stem)


class ReducerStampGate(unittest.TestCase):
    """Issue #439: `pdk_open_pdks_commit` may carry the repo pin only when
    the comparison status is "match" AND the worker stamp text names the
    pin. A "match" against another revision (a submitter on a stale PDK
    matched against a worker on that same stale PDK) must fall back to the
    fleet stamp, never record the pin. The committed 2026-11-02 reports
    (a real "mismatch" run on the old revision) are the fixture base."""

    RESULTS = HERE / "results"
    OLD_PIN = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"

    def _copy_reports(self, stamp_status, stamp_text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for src in run_reports(self.RESULTS, MISMATCH_RUN):
            rep = json.loads(src.read_text())
            worker = rep["environment"]["remote"]["worker_environment"]
            worker["pdk_stamp_comparison"]["status"] = stamp_status
            worker["pdk"]["stamp_text"] = stamp_text
            (root / src.name).write_text(json.dumps(rep))
        return root

    def _commits(self, root):
        rows, _ = RED.build_rows(root)
        return {r["pdk_open_pdks_commit"] for r in rows}

    def test_match_on_the_pin_stamps_the_repo_pin(self):
        root = self._copy_reports("match", f"open_pdks {G.PIN}")
        self.assertEqual(self._commits(root), {G.PIN})

    def test_match_against_another_revision_falls_back_to_the_fleet_stamp(self):
        root = self._copy_reports("match", f"open_pdks {self.OLD_PIN}")
        self.assertEqual(self._commits(root), {f"fleet-stamp:{self.OLD_PIN}"})

    def test_null_and_missing_stamp_text_share_the_unknown_fleet_stamp(self):
        root = self._copy_reports("match", None)
        path = next(root.glob("klt_report_*.json"))
        report = json.loads(path.read_text())
        del report["environment"]["remote"]["worker_environment"]["pdk"]["stamp_text"]
        path.write_text(json.dumps(report))

        rows, _ = RED.build_rows(root)
        self.assertEqual({row["pdk_open_pdks_commit"] for row in rows}, {"fleet-stamp:unknown"})
        for row in rows:
            self.assertIn(f"repo pin {G.PIN[:7]} NOT confirmed on the worker", row["notes"])


class CommittedFleetRuns(unittest.TestCase):
    """Issue #182: the archive holds two fleet runs of the same 20 requests. The
    worker's PDK stamp, not the client's, decides which run is pin-qualified."""

    OLD_PIN = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
    GRID = {(c, t, d) for c in G.PROCESS_CORNERS for t in G.TEMPS_C for d in (1, 0)}
    # Written by the reduce step, not derived from a report.
    REDUCE_ONLY = {"timestamp_utc", "repo_git_sha"}

    @staticmethod
    def _key(row):
        return row["corner"], int(row["temp_c"]), int(row["stored_value"])

    @staticmethod
    def _as_committed(rows):
        """Rows as the CSV stores them: through the DictWriter `append_result` uses."""
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=R.CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return list(csv.DictReader(io.StringIO(buf.getvalue())))

    def test_each_run_archives_every_request_once(self):
        for run_id in (MISMATCH_RUN, MATCH_RUN):
            with self.subTest(run_id=run_id):
                reports = run_reports(RESULTS, run_id)
                stems = {run_stem(p, run_id) for p in reports}
                self.assertEqual(stems, set(REQUESTS))

    def test_stamp_matched_run_qualifies_thirty_rows_under_the_pin(self):
        with run_dir(RESULTS, MATCH_RUN) as root:
            rows, warnings = RED.build_rows(root)
        self.assertEqual(len(rows), 30)
        self.assertEqual(warnings, [])
        self.assertEqual({self._key(r) for r in rows}, self.GRID)
        self.assertEqual({r["pdk_open_pdks_commit"] for r in rows}, {G.PIN})
        self.assertEqual({r["ngspice_version"] for r in rows}, {"ngspice-47 (klt sim batch)"})
        for row in rows:
            self.assertIn("pdk_stamp_comparison=match", row["notes"])
            self.assertNotIn("NOT confirmed", row["notes"])

    def test_stamp_mismatched_run_stays_on_the_fleet_stamp(self):
        with run_dir(RESULTS, MISMATCH_RUN) as root:
            rows, _ = RED.build_rows(root)
        self.assertEqual(len(rows), 30)
        self.assertEqual({r["pdk_open_pdks_commit"] for r in rows}, {f"fleet-stamp:{self.OLD_PIN}"})

    def test_committed_csv_rows_are_the_reduction_of_the_stamp_matched_reports(self):
        """The 30 append-only rows the re-qualification appended equal a fresh
        reduction of its committed reports in every column a report derives."""
        with run_dir(RESULTS, MATCH_RUN) as root:
            fresh, _ = RED.build_rows(root)
        with R.RESULTS_CSV.open(newline="") as fh:
            committed = [
                r for r in csv.DictReader(fh)
                if (r["timestamp_utc"], r["repo_git_sha"]) == ("2026-12-19T20:22:25+00:00", "8c3b2c32")
            ]
        self.assertEqual(len(committed), 30)
        by_key = {self._key(r): r for r in committed}
        for row in self._as_committed(fresh):
            for field in R.CSV_FIELDS:
                if field not in self.REDUCE_ONLY:
                    self.assertEqual(by_key[self._key(row)][field], row[field],
                                     f"{self._key(row)} {field}")


class ScratchCleanup(unittest.TestCase):
    def _call_run_tran(self):
        return R.run_tran(
            Path("/nonexistent/sky130.lib.spice"),
            "tt",
            27,
            6.0e-16,
            0.9,
            1.8,
            0.0,
            1.0e-6,
            1.0e-9,
            "tt_27_d1",
        )

    def test_render_error_propagates_and_leaves_scratch_root_empty(self):
        bad_tmpl = R.TEMPLATE_PATH.read_text() + "\n* @@UNRESOLVED_TEST_TOKEN@@\n"
        stub = mock.MagicMock(side_effect=AssertionError("subprocess must not run on render failure"))
        with tempfile.TemporaryDirectory() as root:
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(R, "_TEMPLATE_TEXT", bad_tmpl),
                mock.patch.object(R.subprocess, "run", stub),
            ):
                with self.assertRaisesRegex(RuntimeError, "unsubstituted template tokens remain"):
                    self._call_run_tran()
            stub.assert_not_called()
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_subprocess_run_cleans_scratch_and_keeps_best_effort_cleanup(self):
        good_tmpl = R.TEMPLATE_PATH.read_text()

        def write_wrdata(cmd, **_kwargs):
            deck_path = Path(cmd[2])
            self.assertTrue(deck_path.is_file())
            (deck_path.parent / "tran.dat").write_text(
                "0.0 0.0 0.0 0.0\n"
                "5.0e-7 0.9 5.0e-7 -1.0e-6\n"
                "1.0e-6 0.8 1.0e-6 -1.0e-6\n"
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as root:
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(R, "_TEMPLATE_TEXT", good_tmpl),
                mock.patch.object(R.subprocess, "run", side_effect=write_wrdata),
            ):
                t, vsn, irbl = self._call_run_tran()
            self.assertEqual(len(t), 3)
            self.assertEqual(vsn[1], 0.9)
            self.assertEqual(irbl[1], -1.0e-6)
            self.assertEqual(list(Path(root).iterdir()), [])

            real_rmdir = os.rmdir
            with (
                mock.patch.object(tempfile, "tempdir", root),
                mock.patch.object(R, "_TEMPLATE_TEXT", good_tmpl),
                mock.patch.object(R.subprocess, "run", side_effect=write_wrdata),
                mock.patch("os.rmdir", side_effect=OSError("simulated busy scratch dir")),
            ):
                t2, _, _ = self._call_run_tran()
            self.assertEqual(len(t2), 3)
            for leftover in Path(root).iterdir():
                for child in leftover.iterdir():
                    child.unlink()
                real_rmdir(leftover)


if __name__ == "__main__":
    unittest.main()
