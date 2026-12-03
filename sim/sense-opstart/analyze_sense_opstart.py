#!/usr/bin/env python3
"""Reduce a `klt sim` report of sim/sense-opstart/ into the pre-read-level findings (issue #501).

Stdlib only. Reads a committed ``results/klt_report_opstart_<deck>_<RUN_ID>.json[.gz]`` and
writes NEW files next to it (never overwrites; refuses if they exist):

* ``opstart_<deck>_points_<RUN_ID>.csv``    one row per (corner, instance), or per
                                            (Monte Carlo sample, instance) for the cell deck,
                                            with ``vsn_t0/preread/sense/end`` per cell instance
* ``opstart_<deck>_summary_<RUN_ID>.json``  per-corner findings on the PRE-READ level axis,
                                            every quoted value set next to the committed ``uic``
                                            run's value it replaces (``uic_run`` blocks)

Definitions are the ``uic`` analyzers', reused by import so they cannot drift:
``analyze_sense_stage.summarize_corner`` reduces the sense-stage decks and
``analyze_sense_mismatch.sample_rows`` / ``summarize_cell`` the Monte Carlo cell deck (a point
resolves when the final |d| >= 0.9 V with the correct sign within 5 ns of enable; the minimum
resolvable stored-'1' level is the lowest swept level from which every higher level resolves).
What changes is the AXIS. Without ``uic`` the labelled ``.ic`` level is the pre-read level
(``vsn_t0`` and ``vsn_preread`` confirm it per instance) and ``vsn_sense`` is the level the
latch actually reads; with ``uic`` the labelled level was the level DURING the read.

Gates (fail closed, exit 1): a report that is not ``pass`` with no errored unit, a report whose
netlist is not the committed operating-point-start deck (by path and content hash), a committed
``uic`` summary whose hash is not the committed ``uic`` deck's, a deck pair whose circuit bodies
differ beyond comment lines, a cell report without a Monte Carlo block, or a batch worker that
did not execute the pinned open_pdks revision (``worker_pdk_stamp_problems``). Exit 2: an output
exists, or the report name does not name a deck and run id of this study.

Usage:
    python3 -I sim/sense-opstart/analyze_sense_opstart.py results/klt_report_opstart_<deck>_<RUN_ID>.json.gz
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "sim" / "sense-stage"))
sys.path.insert(0, str(REPO / "sim" / "sense-mismatch"))
sys.path.insert(0, str(REPO / "sim"))
import gen_sense_opstart as OG  # noqa: E402
import gen_sense_stage as G  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402
import analyze_sense_stage as A  # noqa: E402
import analyze_sense_mismatch as AM  # noqa: E402
from _evidence_common import DELTA_V_V  # noqa: E402
from _evidence_common import PROPOSED_RANGE_SCOPE, PROPOSED_RANGE_STATUS  # noqa: E402
from _evidence_common import check_clean_report, check_new_outputs  # noqa: E402
from _evidence_common import klt_provenance, load_json, measurements_of  # noqa: E402
from _evidence_common import report_run_id, sha256_hex, worker_pdk_stamp_problems  # noqa: E402
from _evidence_common import write_dict_csv, write_summary_json  # noqa: E402

T_WINDOW_S = A.T_WINDOW_S
RESOLVE_V = A.RESOLVE_V
VDD_HALF_V = DELTA_V_V
REPORT_PREFIX = "klt_report_opstart_"
RUN_ID_RE = re.compile(r"\d{8}T\d{6}Z")
STARTUP_BASIS = ("operating point: the .ic levels are held during it, then released (no uic); "
                 "the labelled .ic level is the PRE-READ level")
AXIS_MEANING = ("minimum resolvable level on the pre-read axis minus the uic run's minimum "
                "resolvable level (its axis: the level during the read)")
READ_MEANING = ("vsn_sense at the new minimum resolvable pre-read level minus the uic run's "
                "minimum resolvable level; near zero means the uic axis was the level during the read")
DISTURB_DEFINITION = ("vsn_preread - vsn_sense of the selected row: its level just before the "
                      "select edge minus its level at the latch enable instant")

#: the committed ``uic`` run each deck re-runs: the latest run of that committed deck on the
#: corrected latch (issue #293), ngspice-47, open_pdks f6eeac7 -- so old and new differ in the
#: start-up alone. ``deck_id`` (``gen_sense_opstart.DECKS``) -> committed summary path.
UIC_SUMMARIES = {
    "default": "sim/sense-stage/results/sense_summary_20261115T115315Z.json",
    "crbl_ext4row_p244_l293": "sim/sense-stage/results/sense_summary_20261118T194931Z.json",
    "crbl_2f_p244_l293": "sim/sense-stage/results/sense_summary_20261118T194857Z.json",
    "crbl_ext4row_layoutcard_p244_l293": "sim/sense-stage/results/sense_summary_20261118T194901Z.json",
    "cell": "sim/sense-mismatch/results/mismatch_cell_summary_20261115T115950Z.json",
}
#: the operating-point-start run of the default deck, whose fs/27 C minimum resolvable pre-read
#: level the cell summary quotes next to the ``uic`` #60 value the ``uic`` cell summary quoted.
OPSTART_DEFAULT_SUMMARY = "sim/sense-opstart/results/opstart_default_summary_20261202T045915Z.json"
CELL_CORNER = ("fs", 27)      # the cell deck's one corner (M.CELL_CORNERS), base process name


def parse_report(path: Path) -> tuple[str, str]:
    """``(deck_id, run_id)`` of a report file ``klt_report_opstart_<deck>_<YYYYMMDDTHHMMSSZ>.json[.gz]``."""
    deck_id, sep, run_id = report_run_id(path, REPORT_PREFIX).rpartition("_")
    if not sep or deck_id not in OG.DECKS or not RUN_ID_RE.fullmatch(run_id):
        raise ValueError(f"report name {path.name!r} is not {REPORT_PREFIX}<deck>_<YYYYMMDDTHHMMSSZ>.json[.gz] "
                         f"with a deck of {sorted(OG.DECKS)}")
    return deck_id, run_id


def outputs(report: Path, deck_id: str, run_id: str) -> tuple[Path, Path]:
    return (report.with_name(f"opstart_{deck_id}_points_{run_id}.csv"),
            report.with_name(f"opstart_{deck_id}_summary_{run_id}.json"))


def _r4(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def _minmax(v: list[float]) -> list[float]:
    return [round(min(v), 4), round(max(v), 4)]


# --------------------------------------------------------------------------- #
# gates and provenance blocks
# --------------------------------------------------------------------------- #
def deck_problems(rep: dict, deck_id: str, uic_summary: dict) -> list[str]:
    """Mismatch messages (empty = the report ran the committed operating-point-start deck, that
    deck is the committed ``uic`` deck modulo comment lines, and the ``uic`` summary to be quoted
    ran that committed ``uic`` deck)."""
    d = OG.DECKS[deck_id]
    op_deck, _req = OG.paths(deck_id)
    want_path = f"sim/sense-opstart/{op_deck.name}"
    got_path = (rep.get("netlist") or {}).get("path")
    out = []
    if got_path != want_path:
        out.append(f"report netlist path {got_path!r} is not {want_path!r}")
    got_hash = (rep.get("environment") or {}).get("netlist_sha256")
    if got_hash != sha256_hex(op_deck):
        out.append(f"report netlist_sha256 {got_hash!r} is not the committed {want_path}'s")
    uic_rel = d["uic_deck"].relative_to(REPO).as_posix()
    if uic_summary.get("netlist_sha256") != sha256_hex(d["uic_deck"]):
        out.append(f"the committed uic summary's netlist_sha256 is not {uic_rel}'s")
    if OG.strip_comments(op_deck.read_text()) != OG.strip_comments(d["uic_deck"].read_text()):
        out.append(f"{want_path} and {uic_rel} differ beyond comment lines")
    return out


def startup_block(deck_id: str) -> dict:
    t_stop = OG.t_stop_s(deck_id)
    return dict(
        tran_args=json.loads(OG.paths(deck_id)[1].read_text())["analysis"]["args"],
        basis=STARTUP_BASIS,
        stored_level_axis="pre-read (the labelled .ic level; vsn_t0 and vsn_preread record it per instance)",
        vsn_node="selected row (row 0, on rwl_sel)",
        vsn_instants_s={k: float(v) for k, v in OG.vsn_instants_s(t_stop).items()},
        disturb_definition=DISTURB_DEFINITION,
    )


def deck_block(deck_id: str, uic_summary: dict) -> dict:
    d = OG.DECKS[deck_id]
    op_deck, op_req = OG.paths(deck_id)
    return dict(
        id=deck_id, kind=d["kind"],
        opstart_deck=op_deck.relative_to(REPO).as_posix(), opstart_deck_sha256=sha256_hex(op_deck),
        opstart_request=op_req.relative_to(REPO).as_posix(),
        uic_deck=d["uic_deck"].relative_to(REPO).as_posix(), uic_deck_sha256=sha256_hex(d["uic_deck"]),
        uic_request=d["uic_request"].relative_to(REPO).as_posix(),
        uic_run_id=uic_summary["run_id"], uic_summary=UIC_SUMMARIES[deck_id],
        circuit_body_identical_modulo_comments=True,
    )


def opstart_nominal_fs27() -> dict:
    """``{reference: minimum resolvable pre-read level}`` at fs/27 C from the operating-point-start
    run of the default deck (the value the cell summary quotes next to the ``uic`` #60 one)."""
    c = next(c for c in load_json(REPO / OPSTART_DEFAULT_SUMMARY)["corners"]
             if (c["corner"], c["temp_c"]) == CELL_CORNER)
    return {k: e["sn1_min_resolvable_upper_bound_v"] for k, e in c["end_to_end"].items()}


# --------------------------------------------------------------------------- #
# sense-stage decks (one transient per corner)
# --------------------------------------------------------------------------- #
def stage_corner(c: dict, deck_id: str, uic_corner: dict, uic_run_id: str) -> tuple[list[dict], dict]:
    """``analyze_sense_stage.summarize_corner`` of one corner (the ``uic`` definitions, now on the
    pre-read axis), plus the ``vsn`` columns on its rows and the ``uic_run`` / ``disturb`` blocks."""
    rows, res = A.summarize_corner(c, A.load_phase3_writes())
    meas = measurements_of(c, strict=True)
    insts = OG.instances(deck_id)
    cells = {i["name"]: i for i in insts if OG.is_cell(i)}
    for row, inst in zip(rows, insts):
        for tag in OG.VSN_TAGS:
            row[f"vsn_{tag}_v"] = meas.get(f"vsn_{inst['name']}_{tag}") if OG.is_cell(inst) else None
    for dref in G.DVREF_V:
        k = f"{round(dref * 1000)}mV"
        e, old = res["end_to_end"][k], uic_corner["end_to_end"][k]
        hi, old_hi = e["sn1_min_resolvable_upper_bound_v"], old["sn1_min_resolvable_upper_bound_v"]
        sense = None
        if hi is not None:
            n = f"cell1_r{round(dref * 1000):03d}_{G.sn_mv_tag(hi)}"
            pre, sen, end = meas[f"vsn_{n}_preread"], meas[f"vsn_{n}_sense"], meas[f"vsn_{n}_end"]
            sense = _r4(sen)
            e["vsn_at_min_resolvable"] = dict(preread_v=_r4(pre), sense_v=sense, end_v=_r4(end),
                                              disturb_v=_r4(pre - sen))
        e["uic_run"] = dict(
            run_id=uic_run_id, sn1_min_resolvable_v=old_hi,
            usable_dv_sn_v=[old.get("usable_dv_sn_lower_bound_v"), old.get("usable_dv_sn_upper_bound_v")],
            usable_dv_vs_vdd_half=old.get("usable_dv_vs_vdd_half"),
            stored1_at_vdd_half_resolves=old.get("stored1_at_vdd_half_resolves"),
            axis_shift_v=None if hi is None or old_hi is None else _r4(hi - old_hi),
            level_during_read_at_new_limit_minus_uic_limit_v=(
                None if sense is None or old_hi is None else _r4(sense - old_hi)),
        )
    ones = [(i, n) for n, i in cells.items() if i["kind"] == "cell1"]
    zeros = [(i, n) for n, i in cells.items() if i["kind"] == "cell0"]
    dist = lambda n: meas[f"vsn_{n}_preread"] - meas[f"vsn_{n}_sense"]  # noqa: E731
    at = lambda lvl: [dist(n) for i, n in ones if abs(i["sn"] - lvl) < 1e-9]  # noqa: E731
    decay = [meas[f"vsn_{n}_sense"] - meas[f"vsn_{n}_end"] for i, n in ones if abs(i["sn"] - 1.0) < 1e-9]
    aw = res["end_to_end"]["20mV"].get("phase3_stored1_after_write_min_v")
    written_label = None if aw is None else min((i["sn"] for i, _ in ones), key=lambda s: abs(s - aw))
    d1 = [dist(n) for _, n in ones]
    res["disturb"] = dict(
        definition=DISTURB_DEFINITION,
        cell1_min_v=_r4(min(d1)), cell1_max_v=_r4(max(d1)),
        at_sn_1p0v_v=_minmax(at(1.0)), at_sn_0p9v_v=_minmax(at(0.9)),
        at_written_level=(None if written_label is None else
                          dict(written_min_v=aw, swept_label_v=written_label, disturb_v=_minmax(at(written_label)))),
        cell0_v=_minmax([dist(n) for _, n in zeros]),
        vsn_t0_minus_label_max_abs_v=_r4(max(abs(meas[f"vsn_{n}_t0"] - i["sn"]) for i, n in ones + zeros)),
        vsn_preread_minus_label_max_abs_v=_r4(max(abs(meas[f"vsn_{n}_preread"] - i["sn"]) for i, n in ones + zeros)),
        ongoing_decay_enable_to_end_at_sn_1p0v_v=_minmax(decay),
    )
    old_best = uic_corner["best_swept_reference"]
    res["uic_best_swept_reference"] = dict(reference_offset=old_best["reference_offset"],
                                           usable_dv_sn_v=old_best["usable_dv_sn_v"], verdict=old_best["verdict"])
    res["vdd_half_droop_reading"] = dict(
        uic=old_best["verdict"], opstart=res["best_swept_reference"]["verdict"],
        changed=old_best["verdict"] != res["best_swept_reference"]["verdict"])
    res["vdd_half_droop_fraction_upper"] = dict(
        uic=_r4(old_best["usable_dv_sn_v"][1] / VDD_HALF_V),
        opstart=_r4(res["best_swept_reference"]["usable_dv_sn_v"][1] / VDD_HALF_V))
    return rows, res


def stage_restatement(corners: list[dict], uic_summary: dict) -> dict:
    """The #60 ``VDD``/2 reading recomputed from both runs' best swept reference per corner."""
    new = {f"{c['corner']}/{c['temp_c']}": c for c in corners}
    old = {f"{c['corner']}/{c['temp_c']}": c for c in uic_summary["corners"]}
    shifts = [e["uic_run"]["axis_shift_v"] for c in corners for e in c["end_to_end"].values()]
    reads = [e["uic_run"]["level_during_read_at_new_limit_minus_uic_limit_v"]
             for c in corners for e in c["end_to_end"].values()]
    return dict(
        best_swept_reference_droop_fraction_of_vdd_half_upper=dict(
            uic={k: _r4(old[k]["best_swept_reference"]["usable_dv_sn_v"][1] / VDD_HALF_V) for k in new},
            opstart={k: new[k]["vdd_half_droop_fraction_upper"]["opstart"] for k in new}),
        corners_not_violated_at_best_reference=dict(
            uic=[k for k in new if old[k]["best_swept_reference"]["verdict"] != "violated"],
            opstart=[k for k in new if new[k]["best_swept_reference"]["verdict"] != "violated"]),
        best_reference_verdict_changes=[dict(corner=c["corner"], temp_c=c["temp_c"], **c["vdd_half_droop_reading"],
                                             reference_offset=c["best_swept_reference"]["reference_offset"])
                                        for c in corners if c["vdd_half_droop_reading"]["changed"]],
        stored1_at_vdd_half_resolves=dict(
            uic=all(e["stored1_at_vdd_half_resolves"] for c in uic_summary["corners"] for e in c["end_to_end"].values()),
            opstart=all(e["stored1_at_vdd_half_resolves"] for c in corners for e in c["end_to_end"].values())),
        axis_shift_v=dict(min=_r4(min(shifts)), max=_r4(max(shifts)),
                          over="every corner x reference of this deck", meaning=AXIS_MEANING),
        level_during_read_at_new_limit_minus_uic_limit_v=dict(min=_r4(min(reads)), max=_r4(max(reads)),
                                                              meaning=READ_MEANING),
        disturb_at_enable_instant_v=dict(min=_r4(min(c["disturb"]["cell1_min_v"] for c in corners)),
                                         max=_r4(max(c["disturb"]["cell1_max_v"] for c in corners))),
    )


# --------------------------------------------------------------------------- #
# Monte Carlo cell deck
# --------------------------------------------------------------------------- #
def cell_rows(rep: dict) -> list[dict]:
    """``analyze_sense_mismatch.sample_rows`` of the cell deck with the ``vsn`` columns added."""
    rows = AM.sample_rows(rep, "cell")
    insts = M.cell_instances()
    k = 0
    for c in rep["corners"]:
        meas = measurements_of(c)
        for inst in insts:
            row = rows[k]
            if row["instance"] != inst["name"]:
                raise RuntimeError("sample_rows and cell_instances disagree on instance order")
            k += 1
            for tag in OG.VSN_TAGS:
                row[f"vsn_{tag}_v"] = meas.get(f"vsn_{inst['name']}_{tag}")
    return rows


def _stats(v: list[float | None]) -> dict:
    v = [x for x in v if x is not None]
    if not v:
        return dict(mean=None, min=None, max=None)
    return dict(mean=round(statistics.fmean(v), 4), min=round(min(v), 4), max=round(max(v), 4))


def cell_corner(rows: list[dict], uic_corner: dict, uic_run_id: str, opstart_nominal: dict) -> dict:
    """``analyze_sense_mismatch.summarize_cell`` (the ``uic`` definitions, now on the pre-read
    axis), plus the ``vsn`` statistics per level and the ``uic_run`` block per reference."""
    res = AM.summarize_cell(rows)
    by_key: dict[tuple, list[dict]] = {}
    for r in rows:
        by_key.setdefault((r["kind"], round(r["ref_offset_v"] * 1000), r["sn_level_v"]), []).append(r)
    old_levels = {(e["kind"], e["ref_offset_mv"], e["sn_level_v"]): e for e in uic_corner["per_level"]}
    for e in res["per_level"]:
        rr = by_key[(e["kind"], e["ref_offset_mv"], e["sn_level_v"])]
        col = lambda tag: [r[f"vsn_{tag}_v"] for r in rr]  # noqa: E731
        s = {f"vsn_{tag}": _stats(col(tag)) for tag in OG.VSN_TAGS}
        pre, sen = col("preread"), col("sense")
        e["vsn_t0_mean_v"], e["vsn_preread_mean_v"] = s["vsn_t0"]["mean"], s["vsn_preread"]["mean"]
        e["vsn_sense_min_v"], e["vsn_sense_mean_v"], e["vsn_sense_max_v"] = (
            s["vsn_sense"]["min"], s["vsn_sense"]["mean"], s["vsn_sense"]["max"])
        e["vsn_end_mean_v"] = s["vsn_end"]["mean"]
        e["disturb_mean_v"] = round(s["vsn_preread"]["mean"] - s["vsn_sense"]["mean"], 4)
        e["uic_p_resolves_in_window"] = old_levels[(e["kind"], e["ref_offset_mv"], e["sn_level_v"])]["p_resolves_in_window"]
    lv = sorted({e["sn_level_v"] for e in res["per_level"] if e["kind"] == "cell1"})
    at = lambda ref, lvl: next(x for x in res["per_level"]  # noqa: E731
                               if x["kind"] == "cell1" and f"{x['ref_offset_mv']}mV" == ref and x["sn_level_v"] == lvl)
    for k, e in res["per_reference"].items():
        old = uic_corner["per_reference"][k]
        lo, old_lo = e["sn1_lowest_level_all_higher_zero_errors_v"], old["sn1_lowest_level_all_higher_zero_errors_v"]
        written = e["phase2_written_1_min_v"]
        below = max((l for l in lv if l < written), default=None)
        above = min((l for l in lv if l > written), default=None)
        e["top_swept_level_v"] = lv[-1]
        e["p_resolves_at_top_level"] = at(k, lv[-1])["p_resolves_in_window"]
        e["usable_droop_status"] = ("on_grid" if lo is not None else
                                    "none_on_this_grid: the highest swept pre-read level still has errors")
        e["p_resolves_bracketing_written_level"] = {
            s: None if l is None else dict(sn_level_v=l, p_resolves_in_window=at(k, l)["p_resolves_in_window"],
                                           p_resolves_in_window_ci95=at(k, l)["p_resolves_in_window_ci95"])
            for s, l in (("below", below), ("above", above))}
        e["nominal_global_corner_min_resolvable_opstart_v"] = opstart_nominal.get(k)
        e["uic_run"] = dict(
            run_id=uic_run_id, sn1_lowest_level_all_higher_zero_errors_v=old_lo,
            usable_droop_v=old["usable_droop_v"],
            nominal_global_corner_min_resolvable_v=old["nominal_global_corner_min_resolvable_v"],
            axis_shift_v=None if lo is None or old_lo is None else _r4(lo - old_lo),
            level_during_read_at_uic_limit_v=at(k, old_lo)["vsn_sense_mean_v"] if old_lo in lv else None)
    return res


def cell_restatement(corner: dict) -> dict:
    per_ref = corner["per_reference"]
    d1 = [e["disturb_mean_v"] for e in corner["per_level"]
          if e["kind"] == "cell1" and e["disturb_mean_v"] is not None]
    return dict(
        lowest_zero_error_pre_read_level_v={k: e["sn1_lowest_level_all_higher_zero_errors_v"] for k, e in per_ref.items()},
        uic_lowest_zero_error_level_v={k: e["uic_run"]["sn1_lowest_level_all_higher_zero_errors_v"] for k, e in per_ref.items()},
        usable_droop_against_written_level_v={k: dict(uic=e["uic_run"]["usable_droop_v"], opstart=e["usable_droop_v"],
                                                       status=e["usable_droop_status"]) for k, e in per_ref.items()},
        p_resolves_bracketing_written_level={k: e["p_resolves_bracketing_written_level"] for k, e in per_ref.items()},
        disturb_at_enable_instant_v=dict(min=_r4(min(d1)), max=_r4(max(d1)),
                                         per="mean over the trials of one (reference, level)"),
        stored0_all_resolve=all(e["stored0_all_resolve"] for e in per_ref.values()),
    )


# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report", type=Path, help="results/klt_report_opstart_<deck>_<RUN_ID>.json[.gz]")
    a = ap.parse_args(argv)
    try:
        deck_id, run_id = parse_report(a.report)
    except ValueError as exc:
        print(f"{exc}: results not produced", file=sys.stderr)
        return 2
    kind = OG.DECKS[deck_id]["kind"]
    pts_csv, sum_json = outputs(a.report, deck_id, run_id)
    if not check_new_outputs(pts_csv, sum_json):
        return 2
    rep = load_json(a.report)
    if not check_clean_report(rep):
        return 1
    uic_summary = load_json(REPO / UIC_SUMMARIES[deck_id])
    problems = worker_pdk_stamp_problems(rep) + deck_problems(rep, deck_id, uic_summary)
    if kind == "cell" and not all(c.get("monte_carlo") for c in rep["corners"]):
        problems.append("report is not a Monte Carlo report")
    if problems:
        for p in problems:
            print(f"ERROR: {p}", file=sys.stderr)
        print("results not produced", file=sys.stderr)
        return 1
    uic_run_id = uic_summary["run_id"]
    t_stop = OG.t_stop_s(deck_id)
    claims = dict(spec_changed=False, stored_level_axis_is_preread=True, uic_evidence_untouched=True)
    if kind == "stage":
        old = {(c["corner"], c["temp_c"]): c for c in uic_summary["corners"]}
        rows, corners = [], []
        for c in rep["corners"]:
            r, s = stage_corner(c, deck_id, old[(c["process"], c["temperature_c"])], uic_run_id)
            rows += r
            corners.append(s)
        summary = dict(
            run_id=run_id, status=PROPOSED_RANGE_STATUS, scope=PROPOSED_RANGE_SCOPE,
            **klt_provenance(rep),
            startup=startup_block(deck_id), deck=deck_block(deck_id, uic_summary),
            assumptions=dict(t_window_s=T_WINDOW_S, resolve_v=RESOLVE_V, c_rbl_f=uic_summary["assumptions"]["c_rbl_f"],
                             vrbl_v=G.VRBL_V, dvref_v=G.DVREF_V, t_en_after_select_s=G.T_EN_S - G.T_READ_S,
                             t_stop_s=t_stop, n_rows=G.N_ROWS, all_four_rows_at_one_level=True),
            claims=dict(uic_summary["claims"], **claims),
            corners=corners, restatement=stage_restatement(corners, uic_summary),
        )
        if "variant" in uic_summary:
            summary["variant"] = uic_summary["variant"]
    else:
        rows = cell_rows(rep)
        corners = [cell_corner(rows, uic_summary["corners"][0], uic_run_id, opstart_nominal_fs27())]
        summary = dict(
            run_id=run_id, study="cell", status=PROPOSED_RANGE_STATUS, scope=uic_summary["scope"],
            **klt_provenance(rep, pre_batch=dict(klt_errored=rep.get("errored"),
                                                 monte_carlo=(rep.get("environment") or {}).get("monte_carlo"))),
            startup=startup_block(deck_id), deck=deck_block(deck_id, uic_summary),
            assumptions=dict(uic_summary["assumptions"], t_stop_s=t_stop),
            claims=dict(uic_summary["claims"], **claims),
            corners=corners, restatement=cell_restatement(corners[0]),
        )
    write_dict_csv(pts_csv, rows)
    write_summary_json(sum_json, summary)
    print(f"wrote {pts_csv.name} and {sum_json.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
