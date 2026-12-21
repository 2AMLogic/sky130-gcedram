#!/usr/bin/env python3
"""Cold-read variant campaign driver (issue #534). Stdlib only.

Renders the committed loaded-column `klt sim` decks/requests
(``../gen_column_requests.py``) for the cold screen and full PVT grid. Each
variant has eight requests (four selected rows at two ages). The committed
reducer (``../reduce_column_results.py``) checks the worker PDK pin. Complete
runs in the append-only CSV can be graded against proposed rows 2a, 2b and 2d.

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
import fcntl
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LC = HERE.parent
sys.path.insert(0, str(LC))
sys.path.insert(0, str(LC.parent))
import analyze_loaded_column as A  # noqa: E402
import gen_column_requests as G  # noqa: E402
import reduce_column_results as RR  # noqa: E402
import run_loaded_column as R  # noqa: E402
from _evidence_common import load_json, sha256_prefixed  # noqa: E402

POINTS = [("fs", -40), ("ss", -40)]
RESULTS_CSV = HERE / "results" / "cold_read_results.csv"
SEP_MIN_V = 0.1
DISTURB_MAX_V = 0.1
STORED1_MIN_V = 0.9  # row 2d stored-'1' floor
VREF = 0.825097  # committed centred reference (ideal source)

# Each variant: one declared change from the baseline. rd_w_0p84 is the shared
# #507 read-device sizing experiment (2x W); the other two are the supply-assist
# levers from the earlier cold-corner study, re-run on the current deck.
RWL_ASSIST = {"vrwl_sel_v": -0.2}
VWL_ASSIST = {"vwl_v": 2.0}
VARIANTS = {
    "baseline": {},
    "rd_w_0p84": {"rd_w_um": 0.84},
    "rwl_m0p2": RWL_ASSIST,
    "vwl_2p0": VWL_ASSIST,
    # full 15-point grid (5 corners x -40/27/125 C) for the two candidates that
    # clear the cold screen: regression check at 27 and 125 C
    "rwl_m0p2_grid": RWL_ASSIST,
    "vwl_2p0_grid": VWL_ASSIST,
}
FULL_GRID = [(c, t) for c in ("tt", "ss", "ff", "sf", "fs") for t in (-40, 27, 125)]

# The two archived runs declare their variant sets in the campaign table.
CAMPAIGN_VARIANTS = {
    "20261203T100124Z": {"baseline", "rd_w_0p84", "rwl_m0p2", "vwl_2p0"},
    "20261203T100915Z": {"rwl_m0p2_grid", "vwl_2p0_grid"},
}


def points(v: str):
    return FULL_GRID if v.endswith("_grid") else POINTS


def knobs(v: str) -> dict:
    k = dict(G.BASELINE_KNOBS)
    k.update(VARIANTS[v])
    return k


def jobs(v: str) -> list[dict]:
    return [{"name": f"lc_{age}_sel{sel}", "knobs": knobs(v), "age": age, "sel": sel,
             "points": points(v)} for age in G.AGES for sel in range(G.N_ROWS)]


def cmd_gen(a):
    c_sn = G.c_sn_farads()
    for v in VARIANTS:
        d = HERE / "klt" / v
        for job in jobs(v):
            deck, req = G.write_job(job, c_sn, d)
            print(f"wrote {req.relative_to(HERE)}")


def validate_report(report, variant):
    age, sel = RR.job_of(report)
    deck = HERE / "klt" / variant / f"lc_{age}_sel{sel}.spice"
    expected_path = deck.relative_to(G.REPO).as_posix()
    netlist = report["netlist"]
    if netlist.get("scope") != "repo" or netlist.get("path") != expected_path:
        raise RR.GateError(f"{variant} expects netlist {expected_path}, got {netlist}")
    digest = sha256_prefixed(deck)
    provenance_input = (report.get("provenance") or {}).get("input") or {}
    if provenance_input.get("content_hash") != digest:
        raise RR.GateError(f"provenance.input.content_hash does not match {expected_path}")
    if (report.get("environment") or {}).get("netlist_sha256") != digest.removeprefix("sha256:"):
        raise RR.GateError(f"environment.netlist_sha256 does not match {expected_path}")
    corners = report.get("corners") or []
    actual = [(c.get("process"), c.get("temperature_c")) for c in corners]
    expected = points(variant)
    if len(actual) != len(expected) or set(actual) != set(expected):
        raise RR.GateError(f"{variant} expects corners {expected}, got {actual}")
    if report.get("status") != "pass" or any(c.get("status") != "pass" for c in corners):
        raise RR.GateError(f"unsuccessful report for {expected_path}")
    return age, sel


def cmd_reduce(a):
    c_sn = G.c_sn_farads()
    batch = []
    selected_jobs = set()
    for p in a.reports:
        report = load_json(Path(p))
        job = validate_report(report, a.variant)
        if job in selected_jobs:
            raise RR.GateError(f"duplicate report for {a.variant} {job}")
        selected_jobs.add(job)
        rows = RR.reduce_report_dict(report, run_id=a.run_id, knobs=knobs(a.variant), c_sn_f=c_sn,
                                     notes_extra=f"issue #534 cold-read variant {a.variant} "
                                                 f"changes={json.dumps(VARIANTS[a.variant])}")
        for r in rows:
            r["variant"] = a.variant
        batch.extend(rows)
        print(f"{Path(p).name}: {len(rows)} rows, {sum(r['status'] != 'ok' for r in rows)} sim_failed")

    # Hold the lock across duplicate detection and append so concurrent retries are safe.
    path = a.results_dir / RESULTS_CSV.name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        for row in csv.DictReader(f):
            if row["run_id"] == a.run_id and row["variant"] == a.variant:
                job = (row["age_label"], int(row["sel_row"]))
                if job in selected_jobs:
                    raise RR.GateError(f"duplicate report for {a.variant} {job} in run {a.run_id}")
        writer = csv.DictWriter(f, fieldnames=R.FIELDS + ["variant"], lineterminator="\n")
        if f.tell() == 0:
            writer.writeheader()
        writer.writerows(batch)
    print(f"appended {len(batch)} rows -> {path}")


def check_variant(v, rows):
    # Both campaign scopes span the full cross product of their declared axes.
    corners, temps = zip(*points(v))
    cov = A.check_coverage(rows, set(corners), set(temps), G.AGES, range(G.N_ROWS), G.PATTERNS)
    for problem in ("missing", "duplicates", "unexpected", "missing_provenance"):
        if cov[problem]:
            raise RR.GateError(f"{v}: {len(cov[problem])} {problem} cases, first {cov[problem][0]}")
    for r in rows:
        case = tuple(r[k] for k in A.KEY)
        if r["status"] != "ok":
            raise RR.GateError(f"{v} {case}: {r['status']} {r['reason']}")
        bit = int(r["pattern_rows3210"], 2) >> int(r["sel_row"]) & 1
        if r["stored_value"] != str(bit):
            raise RR.GateError(f"{v} {case}: stored_value disagrees with pattern")


def measured(row, field):
    value = float(row[field])
    if not math.isfinite(value):
        raise ValueError(f"non-finite {field} at {tuple(row[k] for k in A.KEY)}")
    return value


def grade_group(rs):
    s1 = [r for r in rs if r["stored_value"] == "1"]
    s0 = [r for r in rs if r["stored_value"] == "0"]
    v1max = max(measured(r, "v_rbl_sense_v") for r in s1)
    v0min = min(measured(r, "v_rbl_sense_v") for r in s0)
    lats = [measured(r, "latency_s") for r in s1 if r["latency_s"] != ""]
    dist = max(abs(measured(r, field)) for r in rs
               for field in ("dv_sn_sel_read_disturb_v", "dv_sn_unsel_worst_signed_v"))
    pre1 = min(measured(r, f"v_sn_r{r['sel_row']}_preread_v") for r in s1)
    aw1 = min(measured(r, f"v_sn_r{r['sel_row']}_after_write_v") for r in s1)
    sep = v0min - v1max
    max_lat = max(lats, default=None)
    return {
        "n_ok": len(rs), "n": len(rs),
        "separation_v": sep, "signed_margin_v_at_vref": min(v0min - VREF, VREF - v1max),
        "v0_min_v": v0min, "v1_max_v": v1max,
        "min_stored1_after_write_v": aw1, "min_stored1_preread_v": pre1,
        "stored1_cases_missing_droop": len(s1) - len(lats), "stored1_cases": len(s1),
        "max_latency_s": max_lat, "max_read_disturb_v": dist,
        "pass_2a": sep >= SEP_MIN_V,
        "pass_2b": len(lats) == len(s1) and max_lat <= 10e-9 and dist <= DISTURB_MAX_V,
        "pass_2d": min(pre1, aw1) >= STORED1_MIN_V,
    }


def summarize(rows, run_id):
    variants = {}
    for r in rows:
        variants.setdefault(r["variant"], []).append(r)
    if not variants:
        raise RR.GateError(f"no evidence for run {run_id}")
    unknown = variants.keys() - VARIANTS.keys()
    if unknown:
        raise RR.GateError(f"unknown variants in run {run_id}: {sorted(unknown)}")
    expected = CAMPAIGN_VARIANTS.get(run_id, variants.keys())
    if variants.keys() != expected:
        raise RR.GateError(f"unexpected variant coverage for run {run_id}: {sorted(variants)} "
                           f"(expected {sorted(expected)})")

    out = []
    for v, variant_rows in sorted(variants.items()):
        check_variant(v, variant_rows)
        groups = {}
        for r in variant_rows:
            key = (r["corner"], int(r["temp_c"]), r["age_label"])
            groups.setdefault(key, []).append(r)
        for (corner, temp, age), rs in sorted(groups.items()):
            out.append({"variant": v, "corner": corner, "temp_c": temp, "age": age, **grade_group(rs)})
    return {"run_id": run_id, "vref_v": VREF, "groups": out}


def cmd_summarize(a):
    with (a.results_dir / RESULTS_CSV.name).open(newline="") as f:
        fcntl.flock(f, fcntl.LOCK_SH)
        summary = summarize((r for r in csv.DictReader(f) if r["run_id"] == a.run_id), a.run_id)
    path = a.results_dir / f"grades_{a.run_id}.json"
    contents = json.dumps(summary, indent=2) + "\n"
    try:
        with path.open("x") as f:
            f.write(contents)
    except FileExistsError:
        if path.read_text() != contents:
            raise RR.GateError(f"existing grades differ at {path}")
    for g in summary["groups"]:
        print(f"{g['variant']:10s} {g['corner']}/{g['temp_c']} {g['age']:13s} sep={g['separation_v']*1e3:8.1f}mV "
              f"margin@ref={g['signed_margin_v_at_vref']*1e3:8.1f}mV pre1={g['min_stored1_preread_v']:.4f} "
              f"nodroop={g['stored1_cases_missing_droop']}/{g['stored1_cases']} "
              f"dist={g['max_read_disturb_v']:.3f} 2a={g['pass_2a']} 2b={g['pass_2b']} 2d={g['pass_2d']}")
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
    for parser in (r, s):
        parser.add_argument("--results-dir", type=Path, default=RESULTS_CSV.parent,
                            help="directory for the rows CSV and grades (default: results/)")
    a = ap.parse_args()
    try:
        a.fn(a)
    except (RR.GateError, OSError, ValueError) as exc:
        ap.exit(2, f"{a.cmd}: {exc}\n")


if __name__ == "__main__":
    main()
