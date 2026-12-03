#!/usr/bin/env python3
"""Cold-read variant campaign driver (issue #534). Stdlib only.

Renders the committed loaded-column `klt sim` decks/requests
(``../gen_column_requests.py``) for a declared variant set at fs and ss, -40 C,
fresh and at the refresh bound (4 selected rows x 2 ages = 8 requests per
variant, 2 corner units each), and reduces the fleet reports with the committed
reducer (``../reduce_column_results.py``, PDK-pin gate included) into a
timestamped, append-only CSV, then summarises it.

Identical load (C_RBL 10 fF), supply, precharge and timing to the baseline; only
the named knob differs. Variants are NOT spec values.

    cold_read.py gen
    klt sim --backend batch --wait-for-capacity 600 --batch-set klt/<variant>/request_*.json -o OUT
    cold_read.py reduce --run-id RUN --variant V reports/*.json
    cold_read.py summarize --run-id RUN
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LC = HERE.parent
sys.path.insert(0, str(LC))
sys.path.insert(0, str(LC.parent))
import gen_column_requests as G  # noqa: E402
import reduce_column_results as RR  # noqa: E402
import run_loaded_column as R  # noqa: E402
from _evidence_common import append_result  # noqa: E402

POINTS = [("fs", -40), ("ss", -40)]
RESULTS_CSV = HERE / "results" / "cold_read_results.csv"
SEP_MIN_V = 0.1
DISTURB_MAX_V = 0.1
V0_V1_FLOOR = 0.9  # row 2d stored-'1' floor
VREF = 0.825097  # committed centred reference (ideal source)

# Each variant: one declared change from the baseline. rd_w_0p84 is the shared
# #507 read-device sizing experiment (2x W); the other two are the supply-assist
# levers from the earlier cold-corner study, re-run on the current deck.
VARIANTS = {
    "baseline": {},
    "rd_w_0p84": {"rd_w_um": 0.84},
    "rwl_m0p2": {"vrwl_sel_v": -0.2},
    "vwl_2p0": {"vwl_v": 2.0},
    # full 15-point grid (5 corners x -40/27/125 C) for the two candidates that
    # clear the cold screen: regression check at 27 and 125 C
    "rwl_m0p2_grid": {"vrwl_sel_v": -0.2},
    "vwl_2p0_grid": {"vwl_v": 2.0},
}
FULL_GRID = [(c, t) for c in ("tt", "ss", "ff", "sf", "fs") for t in (-40, 27, 125)]


def knobs(v: str) -> dict:
    k = dict(G.BASELINE_KNOBS)
    k.update(VARIANTS[v])
    return k


def jobs(v: str) -> list[dict]:
    return [{"name": f"lc_{age}_sel{sel}", "knobs": knobs(v), "age": age, "sel": sel,
             "points": FULL_GRID if v.endswith("_grid") else POINTS} for age in G.AGES for sel in range(G.N_ROWS)]


def cmd_gen(a):
    c_sn = G.c_sn_farads()
    for v in VARIANTS:
        d = HERE / "klt" / v
        for job in jobs(v):
            deck, req = G.write_job(job, c_sn, d)
            print(f"wrote {req.relative_to(HERE)}")


def cmd_reduce(a):
    c_sn = G.c_sn_farads()
    n = 0
    for p in a.reports:
        rows = RR.reduce_report(Path(p), run_id=a.run_id, knobs=knobs(a.variant), c_sn_f=c_sn,
                                notes_extra=f"issue #534 cold-read variant {a.variant} "
                                            f"changes={json.dumps(VARIANTS[a.variant])}")
        for r in rows:
            r["variant"] = a.variant
            append_result(RESULTS_CSV, R.FIELDS + ["variant"], r)
        n += len(rows)
        print(f"{Path(p).name}: {len(rows)} rows, {sum(r['status'] != 'ok' for r in rows)} sim_failed")
    print(f"appended {n} rows -> {RESULTS_CSV}")


def fl(x):
    return float(x) if x not in ("", None) else None


def cmd_summarize(a):
    rows = [r for r in csv.DictReader(RESULTS_CSV.open()) if r["run_id"] == a.run_id]
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["variant"], r["corner"], int(r["temp_c"]), r["age_label"]), []).append(r)
    out = []
    for (v, c, t, age), rs in sorted(groups.items()):
        ok = [r for r in rs if r["status"] == "ok"]
        s1 = [r for r in ok if r["stored_value"] == "1"]
        s0 = [r for r in ok if r["stored_value"] == "0"]
        v1max = max(fl(r["v_rbl_sense_v"]) for r in s1)
        v0min = min(fl(r["v_rbl_sense_v"]) for r in s0)
        lat_missing = sum(1 for r in s1 if r["latency_s"] == "")
        lats = [fl(r["latency_s"]) for r in s1 if r["latency_s"] != ""]
        dist = max(abs(fl(r["dv_sn_sel_read_disturb_v"])) for r in ok)
        dist = max(dist, max(abs(fl(r["dv_sn_unsel_worst_signed_v"])) for r in ok))
        pre1 = min(fl(r[f"v_sn_r{r['sel_row']}_preread_v"]) for r in s1)
        aw1 = min(fl(r[f"v_sn_r{r['sel_row']}_after_write_v"]) for r in s1)
        sep = v0min - v1max
        margin = min(v0min - VREF, VREF - v1max)
        out.append({
            "variant": v, "corner": c, "temp_c": t, "age": age, "n_ok": len(ok), "n": len(rs),
            "separation_v": sep, "signed_margin_v_at_vref": margin,
            "v0_min_v": v0min, "v1_max_v": v1max,
            "min_stored1_after_write_v": aw1, "min_stored1_preread_v": pre1,
            "stored1_cases_missing_droop": lat_missing, "stored1_cases": len(s1),
            "max_latency_s": max(lats) if lats else None, "max_read_disturb_v": dist,
            "pass_2a": len(ok) == len(rs) and sep >= SEP_MIN_V and lat_missing == 0
                       and (not lats or max(lats) <= 10e-9) and dist <= DISTURB_MAX_V,
            "pass_2d_preread_ge_0p9": pre1 >= V0_V1_FLOOR,
        })
    path = HERE / "results" / f"summary_{a.run_id}.json"
    path.write_text(json.dumps({"run_id": a.run_id, "vref_v": VREF, "groups": out}, indent=2) + "\n")
    for g in out:
        print(f"{g['variant']:10s} {g['corner']}/{g['temp_c']} {g['age']:13s} sep={g['separation_v']*1e3:8.1f}mV "
              f"margin@ref={g['signed_margin_v_at_vref']*1e3:8.1f}mV pre1={g['min_stored1_preread_v']:.4f} "
              f"nodroop={g['stored1_cases_missing_droop']}/{g['stored1_cases']} "
              f"dist={g['max_read_disturb_v']:.3f} 2a={g['pass_2a']}")
    print(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("gen").set_defaults(fn=cmd_gen)
    r = sp.add_parser("reduce")
    r.add_argument("--run-id", required=True)
    r.add_argument("--variant", required=True, choices=VARIANTS)
    r.add_argument("reports", nargs="+")
    r.set_defaults(fn=cmd_reduce)
    s = sp.add_parser("summarize")
    s.add_argument("--run-id", required=True)
    s.set_defaults(fn=cmd_summarize)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
