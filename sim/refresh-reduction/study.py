#!/usr/bin/env python3
"""Refresh-overhead reduction study: shorter row time, banks, shorter bitlines (issue #618).

Stdlib only. Runs no simulation: it reads the committed ``sim/refresh-op`` summary
of run BASIS_RUN_ID, the committed overhead record and layout figures, and writes
NEW files (refuses to overwrite):

* ``results/refresh_reduction_<RUN_ID>.csv``   the three options on both refresh intervals
* ``results/refresh_reduction_<RUN_ID>.json``  phase split, per-sense row-time bounds, inputs

    python3 -I sim/refresh-reduction/study.py [--out-dir DIR]

Overhead model (B banks, N total rows, row time t, interval I):

* per-bank unavailable  u = (N / B) * t / I     (what an access to a given address sees)
* whole-macro unavailable, banks refreshed in parallel: u
* whole-macro unavailable, bank refreshes evenly staggered: max(0, B*u - (B-1)); u for B = 1

ASSUMPTIONS: one row refresh occupies one whole bank for t; an access to a
refreshing bank waits; an access to another bank proceeds (each bank has its own
bitlines, sense latches, decoder and refresh sequencing, none of them designed).
The 50 % ceiling (spec row 3c) is an ASSUMPTION there and is not changed here.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
for p in ("sim", "sim/refresh-op", "sim/refresh-overhead"):
    sys.path.insert(0, str(REPO / p))
import analyze_refresh_op as A  # noqa: E402
import gen_refresh_op as OP  # noqa: E402
import refresh_overhead as R  # noqa: E402
import _evidence_common as common  # noqa: E402

CEILING = 0.50
FRAC = "0.95"
N_TOTAL = 128
BASIS_RUN_ID = "20261120T024342Z"
SUMMARY = REPO / "sim" / "refresh-op" / "results" / f"refresh_op_summary_{BASIS_RUN_ID}.json"
MEASURED_CSV = REPO / "sim" / "refresh-overhead" / "results" / "refresh_overhead_measured.csv"
DENSITY_JSON = REPO / "layout" / "results" / "density_20261028_v244.json"
PARASITICS_JSON = REPO / "layout" / "gain_cell_2t_array.parasitics.summary.json"
LATCH_UM = (12.23, 13.07)   # layout/README.md, sense latch footprint
SENSES_NS = (10.0, 2.0)     # contract instant; shortest sense that decides at every corner
# ESTIMATE candidate: every fixed phase of sim/refresh-op halved. Not simulated.
HALVED = dict(precharge_on=OP.T_PRE_ON_S / 2, precharge_gap=OP.T_PRE_GAP_S / 2,
              latch_delay=OP.T_LATCH_S / 2, guard=OP.T_GUARD_S / 2)


def fixed_ns() -> float:
    return (OP.T_PRE_ON_S + OP.T_PRE_GAP_S + OP.T_LATCH_S + OP.T_GUARD_S) * 1e9


def halved_ns() -> float:
    return sum(HALVED.values()) * 1e9


def phase_split_22ns() -> list[dict]:
    """All six phases of the committed 22 ns row time (10 ns sense, 5 ns write pulse)."""
    fixed, searched = "assumed", "searched_in_simulation"
    rows = [("precharge_on", OP.T_PRE_ON_S, fixed), ("precharge_gap", OP.T_PRE_GAP_S, fixed),
            ("sense", A.CONTRACT_SENSE_S, searched), ("latch_delay", OP.T_LATCH_S, fixed),
            ("write_pulse", 5e-9, searched), ("guard", OP.T_GUARD_S, fixed)]
    return [dict(phase=n, ns=round(t * 1e9, 4), basis=b) for n, t, b in rows]


# ---- committed row-time evidence ----

def sense_bounds(summary: dict, sense_ns: float) -> dict:
    """At one sense time, the slowest-corner minimal passing write pulse and the widest pulse that
    failed at any corner, from the committed refresh-op summary."""
    per = {f"{c['corner']}/{c['temp_c']}C": c["by_fraction"][FRAC]["per_sense"][f"{sense_ns:g}ns"]
           for c in summary["corners"]}
    if not all(e["found"] for e in per.values()):
        raise ValueError(f"no passing pulse at every corner for sense {sense_ns} ns")
    worst = max(e["min_pass_pulse_ns"] for e in per.values())
    return dict(sense_ns=sense_ns, worst_min_pass_wb_ns=worst,
                slowest_corners=sorted(k for k, e in per.items() if e["min_pass_pulse_ns"] == worst),
                highest_failing_wb_ns=max(e["highest_failing_pulse_below_ns"] for e in per.values()),
                t_row_pass_ns=round(fixed_ns() + sense_ns + worst, 4))


def classify_row_time(summary: dict, sense_ns: float, t_row_ns: float) -> str:
    """Status of a row time AT THE SIMULATED FIXED PHASES: only ``simulated_pass`` may be claimed
    as meeting 0.95 restore; a too-short one is rejected."""
    b = sense_bounds(summary, sense_ns)
    if t_row_ns >= b["t_row_pass_ns"] - 1e-9:
        return "simulated_pass"
    if t_row_ns <= fixed_ns() + sense_ns + b["highest_failing_wb_ns"] + 1e-9:
        return "rejected_fails_restore_in_simulation"
    return "unverified_estimate"


# ---- committed intervals, banks, area ----

def load_intervals(path: Path = MEASURED_CSV) -> dict:
    """Both refresh intervals, selected by identity from the committed overhead record."""
    out: dict[str, float] = {}
    for r in csv.DictReader(path.open()):
        if (r["refresh_op_run_id"], r["n_rows_ASSUMPTION"], r["restore_fraction_ASSUMPTION"],
                r["sense_basis"]) == (BASIS_RUN_ID, str(N_TOTAL), FRAC, "contract_10ns_sense"):
            key = "extracted" if r["retention_c_sn_basis"].startswith("EXTRACTED") else "assumed"
            out[key] = float(r["refresh_interval_s_ASSUMPTION"])
    if set(out) != {"assumed", "extracted"}:
        raise ValueError(f"interval rows for run {BASIS_RUN_ID} incomplete in {path}")
    return out


def bank_unavailable(n_total: int, banks: int, t_row_s: float, interval_s: float) -> dict:
    if banks < 1 or n_total % banks:
        raise ValueError(f"cannot split {n_total} rows into {banks} banks")
    u = R.overhead(n_total // banks, t_row_s, interval_s)
    return dict(per_bank=u, macro_parallel=u,
                macro_staggered=u if banks == 1 else max(0.0, banks * u - (banks - 1)))


def bitline_load_ff(rows: int) -> float:
    """EXTRAPOLATION: the 4-row extracted read-bitline wiring load scaled linearly."""
    ext4 = common.load_json(PARASITICS_JSON)["comparison"]["c_rbl"]["extracted_4row_worst_total_ff"]
    return ext4 * rows / 4


def added_area(segments: int) -> tuple[float, float]:
    """(added sense-latch um^2 per column, % of the 128-row column's drawn cell area). PARTIAL."""
    cell = common.load_json(DENSITY_JSON)["a_drawn_bitcell_pitch"]["area_um2"]
    add = (segments - 1) * LATCH_UM[0] * LATCH_UM[1]
    return add, 100.0 * add / (N_TOTAL * cell)


# ---- option table ----

def option_rows(summary: dict, intervals: dict) -> list[dict]:
    t22 = sense_bounds(summary, 10.0)["t_row_pass_ns"]
    out: list[dict] = []

    def add(option, variant, key, t_ns, t_basis, banks, total, schedule):
        interval = intervals[key]
        per_bitline = total // banks
        u = bank_unavailable(total, banks, t_ns * 1e-9, interval)
        if schedule == "one_row_at_a_time_no_bank_access":
            # segments without independent access: every refresh blocks the macro
            per_bank = macro = R.overhead(total, t_ns * 1e-9, interval)
        else:
            per_bank = u["per_bank"]
            macro = u["macro_staggered" if schedule == "staggered" else "macro_parallel"]
        load = bitline_load_ff(per_bitline)
        area_um2, area_pct = added_area(banks)
        out.append(dict(
            option=option, variant=variant, interval=key, interval_us=f"{interval * 1e6:.4f}",
            t_row_ns=f"{t_ns:g}", t_row_basis=t_basis, banks_or_segments=banks, rows_total=total,
            rows_per_bitline=per_bitline, refresh_schedule=schedule,
            c_rbl_extrapolated_ff=f"{load:.2f}",
            load_within_simulated_10ff="yes" if load <= OP.S.C_RBL_F * 1e15 else "no",
            per_bank_pct=f"{100 * per_bank:.2f}", whole_macro_pct=f"{100 * macro:.2f}",
            compared_with_50="per_bank", below_50="yes" if per_bank <= CEILING else "no",
            max_t_row_for_50_ns=f"{t_ns * CEILING / per_bank:.2f}",
            added_latch_um2_per_column=f"{area_um2:.2f}", added_latch_pct_of_128row_cells=f"{area_pct:.1f}"))

    for key in ("assumed", "extracted"):
        # 1. shorter row time: one bank, 128 rows
        for s in SENSES_NS:
            b = sense_bounds(summary, s)
            add("1_row_time", f"committed_s{s:g}", key, b["t_row_pass_ns"], "simulated_refresh_op_10fF",
                1, N_TOTAL, "parallel")
            add("1_row_time", f"fixed_phases_halved_s{s:g}", key,
                round(halved_ns() + s + b["worst_min_pass_wb_ns"], 4), "ESTIMATE_not_simulated",
                1, N_TOTAL, "parallel")
        # 2. banked: 128 rows total, committed contract-sense row time
        for banks in (1, 2, 4):
            for sched in ("staggered", "parallel"):
                add("2_banked", f"B{banks}_s10", key, t22, "simulated_refresh_op_10fF", banks, N_TOTAL, sched)
        # 3. fewer rows per bitline
        for per in (32, 64, 128):
            add("3_bitline", f"R{per}_total128_parallel", key, t22, "simulated_refresh_op_10fF",
                N_TOTAL // per, N_TOTAL, "parallel")
            add("3_bitline", f"R{per}_total128_one_at_a_time", key, t22, "simulated_refresh_op_10fF",
                N_TOTAL // per, N_TOTAL, "one_row_at_a_time_no_bank_access")
            add("3_bitline", f"R{per}_total_falls", key, t22, "simulated_refresh_op_10fF", 1, per, "parallel")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", type=Path, default=HERE / "results")
    a = ap.parse_args(argv)
    table = a.out_dir / f"refresh_reduction_{BASIS_RUN_ID}.csv"
    meta = a.out_dir / f"refresh_reduction_{BASIS_RUN_ID}.json"
    if not common.check_new_outputs(table, meta):
        return 2
    summary = common.load_json(SUMMARY)
    intervals = load_intervals()
    common.write_dict_csv(table, option_rows(summary, intervals), lineterminator="\n")
    common.write_summary_json(meta, dict(
        basis_refresh_op_run_id=BASIS_RUN_ID, status=common.PROPOSED_RANGE_STATUS,
        scope=common.PROPOSED_RANGE_SCOPE, restore_fraction_ASSUMPTION=float(FRAC),
        ceiling_ASSUMPTION=CEILING, intervals_s=intervals, phase_split_22ns=phase_split_22ns(),
        row_time_by_sense=[sense_bounds(summary, s) for s in SENSES_NS],
        claims=dict(new_simulation_run=False, mismatch_or_offset_studied=False, spec_changed=False)))
    print(f"wrote {table.name} and {meta.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
