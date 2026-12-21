#!/usr/bin/env python3
"""Row 2c latch-decision grade at the cold-read ``vwl_2p0`` achieved levels (issue #534).

Stdlib only. Grades proposed spec row 2c (``spec/macro-pass-conditions-PROPOSED.md``)
for the write-wordline-boost variant of the cold-read campaign, at the levels that
variant actually achieved, on the Q6 15-point grid x both ages.

One `klt sim` deck per (process, temperature) point -- 15 decks, one corner unit
each -- holds the 2 ages x 64 (selected row, stored pattern) cases of the committed
cold-read run ``SOURCE_RUN`` (variant ``SOURCE_VARIANT``) as 128 independent
end-to-end instances: the nominal sense-stage topology (4-row column + the
``design/sense_latch.spice`` latch, emitted by the shared helpers of
``../gen_sense_stage.py``; issue #456), with each instance's four storage nodes
starting at ITS source case's measured pre-read levels (``v_sn_r<r>_preread_v``),
the committed centred reference (``gen_sense_mismatch.centred_reference()``,
0.825097 V), the 10 fF ``C_RBL`` and the nominal timing. The storage-node initial
conditions are corner-specific, so a deck cannot span corners.

Decision criterion (row 2c, the sense-stage "Inputs" criterion): ``d = V(rbl) -
V(ref)``; a stored '1' resolves NEGATIVE and a stored '0' POSITIVE, ``|d| >= 0.9 V``
within 5 ns of the latch enable (``analyze_sense_stage.resolves``). A group passes
when every one of its 64 cases resolves; the negative control is that no stored
'0' reads as '1'. Failures and missing measurements are preserved in the rows
CSV, never dropped.

Start-up: the operating point, NOT ``uic`` (the #484 finding recorded in
``sim/sense-mismatch/README.md``): with ``uic`` the read-wordline source start-up
kicks every floating storage node up by the gate coupling that the select edge
then knocks down, so the read sees the labelled level instead of the disturbed
one. The operating-point start reproduces the committed 2a sense level; the
reducer reports that cross-check (``vrbl_en_v`` against the source case's
``v_rbl_sense_v``).

    cold_latch.py gen
    klt sim --backend batch --wait-for-capacity 600 --batch-set klt/request_*.json -o OUT
    cold_latch.py reduce --run-id RUN reports/*.json
    cold_latch.py summarize --run-id RUN
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENSE_STAGE = HERE.parent
SIM = SENSE_STAGE.parent
REPO = SIM.parent
sys.path.insert(0, str(SENSE_STAGE))
sys.path.insert(0, str(SIM / "sense-mismatch"))
sys.path.insert(0, str(SIM))
import analyze_sense_stage as A  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402
import gen_sense_stage as G  # noqa: E402
from _evidence_common import (NGSPICE_VERSION_PIN, PDK_OPEN_PDKS_COMMIT, PROPOSED_RANGE_STATUS,  # noqa: E402
                              fmt_g6, load_json, measurements_of, sha256_prefixed, worker_pdk_stamp_problems)
from _evidence_common import parse_cards  # noqa: E402
from klt_request import build_request as klt_request, find_at  # noqa: E402

SOURCE_RUN = "20261203T100915Z"
SOURCE_VARIANT = "vwl_2p0_grid"
SOURCE_CSV = SIM / "loaded-column" / "cold-read" / "results" / "cold_read_results.csv"
POINTS = [(c, t) for c in M.CENTRED_PROCESSES for t in M.CENTRED_TEMPS_C]   # Q6 15-point grid (one deck each)
AGES = ("fresh", "refresh_bound")
AGE_TAG = {"fresh": "fr", "refresh_bound": "rb"}
N_ROWS = G.N_ROWS
PATTERNS = list(range(16))
T_STOP_S = G.T_STOP_S            # 40 ns: the nominal sense-stage deck's stop
T_WINDOW_S = A.T_WINDOW_S        # 5 ns after enable (row 2c)
RESOLVE_V = A.RESOLVE_V          # 0.9 V (row 2c)
TIMEOUT_S = 300
MEAS_INIT = ["set measureprec=12", "set numdgt=12"]   # the cold-read campaign's precision
ANALYSIS_ARGS = f"10p {fmt_g6(T_STOP_S * 1e9)}n 0 50p"   # NO uic (see module docstring)

KLT_DIR = HERE / "klt"
RESULTS = HERE / "results"
POINTS_CSV = RESULTS / "latch_points.csv"


class GateError(RuntimeError):
    """The report may not be recorded (wrong deck, corner set, PDK pin or simulator)."""


# --------------------------------------------------------------------------- #
# inputs: the cold-read campaign's per-case pre-read levels
# --------------------------------------------------------------------------- #
def source_rows() -> dict[tuple[str, int, str], list[dict]]:
    """``{(corner, temp_c, age): the 64 source cases}`` of ``SOURCE_RUN`` / ``SOURCE_VARIANT``,
    ordered by selected row then pattern. Refuses a row that is not ``ok``."""
    out: dict[tuple[str, int, str], list[dict]] = {}
    with SOURCE_CSV.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["run_id"] != SOURCE_RUN or r["variant"] != SOURCE_VARIANT:
                continue
            if r["status"] != "ok":
                raise GateError(f"source case {r['corner']}/{r['temp_c']} {r['age_label']} is {r['status']}")
            out.setdefault((r["corner"], int(r["temp_c"]), r["age_label"]), []).append(r)
    expected = {(c, t, age) for c, t in POINTS for age in AGES}
    if set(out) != expected:
        raise GateError(f"source coverage {sorted(out)} is not the Q6 grid x {list(AGES)}")
    for key, rows in out.items():
        cases = {(int(r["sel_row"]), int(r["pattern_rows3210"], 2)) for r in rows}
        if len(rows) != N_ROWS * len(PATTERNS) or cases != {(s, p) for s in range(N_ROWS) for p in PATTERNS}:
            raise GateError(f"source group {key} does not hold the 64 distinct (row, pattern) cases")
        rows.sort(key=lambda r: (int(r["sel_row"]), int(r["pattern_rows3210"], 2)))
    return out


def point_stem(corner: str, temp: int) -> str:
    return f"{corner}_{'m%d' % -temp if temp < 0 else temp}"


def deck_path(corner: str, temp: int) -> Path:
    return KLT_DIR / f"latch_{point_stem(corner, temp)}.spice"


def request_path(corner: str, temp: int) -> Path:
    return KLT_DIR / f"request_latch_{point_stem(corner, temp)}.json"


def instances(rows: dict[tuple[str, int, str], list[dict]], corner: str, temp: int) -> list[dict]:
    """The 128 instances of the ``(corner, temp)`` deck: both ages x 64 source cases, each
    carrying its source row and the four pre-read levels (V) its storage nodes start at."""
    pts = []
    for age in AGES:
        for r in rows[(corner, temp, age)]:
            sel, pattern = int(r["sel_row"]), int(r["pattern_rows3210"], 2)
            pts.append(dict(
                name=f"{AGE_TAG[age]}_s{sel}p{pattern:02d}", age=age, sel=sel, pattern=pattern,
                stored=r["stored_value"], source=r,
                sn=[float(r[f"v_sn_r{k}_preread_v"]) for k in range(N_ROWS)]))
    return pts


# --------------------------------------------------------------------------- #
# deck and request
# --------------------------------------------------------------------------- #
def _header(corner: str, temp: int, vref: float) -> list[str]:
    return [
        f"* {deck_path(corner, temp).name} -- row 2c latch decision at the cold-read {SOURCE_VARIANT} achieved levels",
        "* (issue #534). GENERATED by sim/sense-stage/cold-latch/cold_latch.py; do not edit by hand.",
        "*",
        "* PROPOSED/UNRATIFIED SCOPE: one point of the Q6 15-point grid (tt/ss/ff/sf/fs x -40/27/125 C,",
        "* spec/macro-pass-conditions-q6-fallback-decision.md), VDD = 1.8 V. This deck simulates",
        f"* {corner}/{temp} C ONLY: the storage-node initial conditions are that corner's measured levels.",
        "* CIRCUIT BODY for `klt sim`: no .control/.end; klt appends the PDK .lib/.temp cards.",
        "*",
        "* TOPOLOGY: the nominal end-to-end sense-stage instance (sim/sense-stage/gen_sense_stage.py",
        "* cell1/cell0: 4-row column + design/sense_latch.spice latch, shared emitters) with its four",
        "* storage nodes starting at ONE source case's measured pre-read levels instead of one swept",
        "* level: source = sim/loaded-column/cold-read/results/cold_read_results.csv, run",
        f"* {SOURCE_RUN}, variant {SOURCE_VARIANT} (write wordline 2.0 V), fields v_sn_r<r>_preread_v.",
        "* 128 independent instances = 2 ages x 64 (selected row, stored pattern) cases; they share only",
        "* ideal voltage sources, so no instance loads another. Instance <age>_s<row>p<pp>: age fr = fresh,",
        "* rb = refresh_bound (5.029945 us); row = the selected row whose read wordline falls; pp = the",
        "* stored pattern, rows 3210. The latch decides rbl against the reference.",
        "*",
        "* START-UP: the operating point, NOT `uic` (the #484 finding, sim/sense-mismatch/README.md): with",
        "* `uic` the read-wordline source start-up kicks every floating storage node up by the gate",
        "* coupling that the select edge then knocks down, so the read sees the labelled level instead of",
        "* the disturbed one. The operating-point start reproduces the committed 2a sense level.",
        "*",
        "* ASSUMPTIONS (labelled; none is a spec value): C_RBL 10 fF (schematic, not extracted), VRBL,",
        "* sense instant, latch/footer/header sizes (first pass), ideal precharge switch, ideal drivers,",
        "* ideal matched dummy load on the reference side, the centred reference (NOT VALIDATED), global",
        "* corners only (no mismatch: row 2e is not graded here).",
        "",
        f".param VDD     = {fmt_g6(G.VDD_V)}",
        f".param VRBL    = {fmt_g6(G.VRBL_V)}   $ ASSUMPTION (contract)",
        f".param TEDGE   = {fmt_g6(G.T_EDGE_S)}",
        f".param T_READ  = {fmt_g6(G.T_READ_S)}   $ select edge",
        f".param T_PGAP  = {fmt_g6(G.T_PRE_GAP_S)}   $ precharge released this long before T_READ",
        f".param T_EN    = {fmt_g6(G.T_EN_S)}   $ ASSUMPTION: latch enable = contract sense instant (T_READ+10n)",
        f".param C_RBL   = {fmt_g6(G.C_RBL_F)}   $ ASSUMPTION (contract; not extracted)",
        f".param VREF_C  = {fmt_g6(vref)}   $ ASSUMPTION: the ONE committed centred reference; NOT VALIDATED",
        "",
        "* ---- shared drivers (ideal) ----",
        "vdd   vdd 0 dc {VDD}",
        "vctl  ctl 0 pwl(0 {VDD} {T_READ-T_PGAP} {VDD} {T_READ-T_PGAP+TEDGE} 0)",
        "ven   en  0 pwl(0 0 {T_EN} 0 {T_EN+TEDGE} {VDD})",
        "venb  enb 0 pwl(0 {VDD} {T_EN} {VDD} {T_EN+TEDGE} 0)",
        "vrwls rwl_sel 0 pwl(0 {VDD} {T_READ} {VDD} {T_READ+TEDGE} 0)",
        "vrwld rwl_des 0 dc {VDD}",
        "vpre  prea 0 dc {VRBL}",
        "vrefc pref 0 dc {VREF_C}   $ the committed centred reference",
        ".model swpre sw(vt=0.9 vh=0.1 ron=100 roff=1e12)",
        "",
    ]


def build_netlist(corner: str, temp: int, c_sn_f: float, rows, vref: float) -> str:
    (wr_m, wr_p), (rd_m, rd_p) = G.design_cell_cards()
    latch = parse_cards(G.LATCH_SPICE)
    L = _header(corner, temp, vref)
    a = L.append
    a(f".param C_SN    = {fmt_g6(c_sn_f)}   $ extracted-from-netlist (layout/gain_cell_2t.extract.parasitics.json)")
    a("")
    ics: list[str] = []
    for p in instances(rows, corner, temp):
        n = p["name"]
        rb, rf = f"rbl_{n}", f"ref_{n}"
        bits = format(p["pattern"], f"0{N_ROWS}b")
        a(f"* ---- {n}: source {corner}/{temp} C {p['age']}, selected row {p['sel']}, pattern {bits}, "
          f"stored '{p['stored']}', source v(rbl) at t_sense {p['source']['v_rbl_sense_v']} V ----")
        a(f"*      pre-read SN r0..r3 (V): " + " ".join(f"{v:.6f}" for v in p["sn"]))
        a(f"spa_{n} prea {rb} ctl 0 swpre")
        ics.append(f"v({rb})={fmt_g6(G.VRBL_V)}")
        G.emit_column_cells(a, ics, n, rb, "0", (wr_m, wr_p), (rd_m, rd_p),
                            rwl=lambda r, sel=p["sel"]: "rwl_sel" if r == sel else "rwl_des",
                            sn_ic=lambda r, sn=p["sn"]: sn[r])
        a(f"crbl_{n} {rb} 0 {{C_RBL}}")
        a(f"spr_{n} pref {rf} ctl 0 swpre")
        a(f"cref_{n} {rf} 0 {{C_RBL}}   $ ASSUMPTION: ideal matched dummy load")
        ics.append(f"v({rf})={fmt_g6(vref)}")
        G.emit_sense_latch(a, ics, n, rb, rf, latch)
        a("")
    a("* initial conditions: held during the operating point, then released (NO uic; see header)")
    L += G.ic_lines(ics)
    a("")
    return "\n".join(L)


def measurements(corner: str, temp: int, rows) -> list[dict]:
    """Per instance the nominal decision triplet (``gen_sense_stage.sense_stage_meas``: ``din`` at
    the enable instant, ``dend`` at the stop, ``tdec`` enable -> |d| = 0.9 V) plus ``vrbl`` (rbl at
    the enable instant, the cross-check against the source case's sense level) and ``vsn`` (the
    selected row's storage node at the enable instant: the level actually read). An unreached
    ``tdec`` is a recorded null -- a 2c failure to preserve -- never a failed corner."""
    pts = instances(rows, corner, temp)
    names = [p["name"] for p in pts]
    base = G.sense_stage_meas(names, t_stop_s=T_STOP_S)
    t_en_ns = fmt_g6(G.T_EN_S * 1e9)
    meas: list[dict] = []
    for k, p in enumerate(pts):
        block = {m["name"]: m for m in base[3 * k: 3 * k + 3]}
        block[f"tdec_{p['name']}"]["on_unreached"] = "null"
        meas += [block[f"{f}_{p['name']}"] for f in ("din", "dend", "tdec")]
        meas.append(find_at(f"vrbl_{p['name']}", f"rbl_{p['name']}", f"{t_en_ns}n"))
        meas.append(find_at(f"vsn_{p['name']}", f"sn_{p['name']}_{p['sel']}", f"{t_en_ns}n"))
    return meas


def build_request(corner: str, temp: int, rows) -> dict:
    return klt_request(deck_path(corner, temp).name,
                       {"process": [corner], "temperature_c": [temp]},
                       ANALYSIS_ARGS, measurements(corner, temp, rows), TIMEOUT_S,
                       extra_options={"ngspice_init": list(MEAS_INIT)})


def render(corner: str, temp: int, rows, vref: float) -> tuple[str, str]:
    c_sn_ff, _prov = G.load_extracted_c_sn(G.EXTRACT_JSON, "sn")
    net = build_netlist(corner, temp, c_sn_ff * 1e-15, rows, vref)
    req = json.dumps(build_request(corner, temp, rows), indent=1) + "\n"
    return net, req


def cmd_gen(a):
    rows = source_rows()
    vref = M.centred_reference(M.column_groups())["reference_v"]
    KLT_DIR.mkdir(parents=True, exist_ok=True)
    for corner, temp in POINTS:
        net, req = render(corner, temp, rows, vref)
        deck_path(corner, temp).write_text(net)
        request_path(corner, temp).write_text(req)
        print(f"wrote {deck_path(corner, temp).relative_to(HERE)} and {request_path(corner, temp).name} "
              f"({len(instances(rows, corner, temp))} instances)")


# --------------------------------------------------------------------------- #
# reduction
# --------------------------------------------------------------------------- #
def point_of(report: dict) -> tuple[str, int]:
    """The (corner, temp) a report's netlist path names; refuses a path that is not one of the decks."""
    path = str((report.get("netlist") or {}).get("path") or "")
    for corner, temp in POINTS:
        if path == deck_path(corner, temp).relative_to(REPO).as_posix():
            return corner, temp
    raise GateError(f"not a cold-latch deck path: {path!r}")


def validate_report(report: dict, point: tuple[str, int]) -> dict:
    corner, temp = point
    expected_path = deck_path(corner, temp).relative_to(REPO).as_posix()
    netlist = report.get("netlist") or {}
    if netlist.get("scope") != "repo" or netlist.get("path") != expected_path:
        raise GateError(f"{point} expects netlist {expected_path}, got {netlist}")
    digest = sha256_prefixed(deck_path(corner, temp))
    if ((report.get("provenance") or {}).get("input") or {}).get("content_hash") != digest:
        raise GateError(f"provenance.input.content_hash does not match {expected_path}")
    if (report.get("environment") or {}).get("netlist_sha256") != digest.removeprefix("sha256:"):
        raise GateError(f"environment.netlist_sha256 does not match {expected_path}")
    corners = report.get("corners") or []
    actual = [(c.get("process"), c.get("temperature_c")) for c in corners]
    if actual != [point]:
        raise GateError(f"{point} expects exactly the corner unit {[point]}, got {actual}")
    if report.get("status") != "pass" or any(c.get("status") != "pass" for c in corners):
        raise GateError(f"unsuccessful report for {expected_path}")
    problems = worker_pdk_stamp_problems(report)
    if problems:
        raise GateError("; ".join(problems))
    if (report.get("environment") or {}).get("engine_version") != NGSPICE_VERSION_PIN.removeprefix("ngspice-"):
        raise GateError(f"{expected_path}: simulator is not {NGSPICE_VERSION_PIN}")
    return corners[0]


def point_rows(report: dict, run_id: str, rows) -> list[dict]:
    """One row per instance of the report's deck, joined to its source case by name."""
    point = point_of(report)
    corner, temp = point
    c = validate_report(report, point)
    meas = measurements_of(c, strict=True)
    out = []
    for p in instances(rows, corner, temp):
        n = p["name"]
        src = p["source"]
        d = A.point(meas, n)
        out.append(dict(
            run_id=run_id, corner=corner, temp_c=temp, age=p["age"], instance=n, sel_row=p["sel"],
            pattern_rows3210=format(p["pattern"], "04b"), stored_value=p["stored"],
            source_run_id=src["run_id"], source_variant=src["variant"],
            **{f"source_sn_r{k}_preread_v": src[f"v_sn_r{k}_preread_v"] for k in range(N_ROWS)},
            source_v_rbl_sense_v=src["v_rbl_sense_v"],
            din_v=d["din"], dend_v=d["dend"], tdec_s=d["tdec"],
            vrbl_en_v=meas.get(f"vrbl_{n}"), vsn_en_v=meas.get(f"vsn_{n}"),
            decided=A.decided(d["dend"]), resolves=A.resolves(d, p["stored"])))
    return out


def cmd_reduce(a):
    rows = source_rows()
    batch, seen = [], set()
    for p in a.reports:
        report = load_json(Path(p))
        pr = point_of(report)
        if pr in seen:
            raise GateError(f"duplicate report for {pr}")
        seen.add(pr)
        batch += point_rows(report, a.run_id, rows)
        print(f"{Path(p).name}: {pr} {len(batch)} rows so far")
    path = a.results_dir / POINTS_CSV.name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        for r in csv.DictReader(f):
            if r["run_id"] == a.run_id and (r["corner"], int(r["temp_c"])) in seen:
                raise GateError(f"duplicate report for {(r['corner'], r['temp_c'])} in run {a.run_id}")
        writer = csv.DictWriter(f, fieldnames=list(batch[0]), lineterminator="\n")
        if f.tell() == 0:
            writer.writeheader()
        writer.writerows(batch)
    print(f"appended {len(batch)} rows -> {path}")


# --------------------------------------------------------------------------- #
# grading
# --------------------------------------------------------------------------- #
def _num(r: dict, field: str) -> float | None:
    """A row's measurement as a float; ``None`` for a missing one (an empty CSV cell, or the
    literal ``None`` the writer emits for a null klt value)."""
    v = r.get(field)
    if v in ("", None, "None"):
        return None
    return float(v)


def _resolves(r: dict) -> bool:
    """The row's row-2c verdict, DERIVED from its raw measurements (never read from the reducer's
    ``decided``/``resolves`` columns, so a grade is a true re-grade of the committed values):
    correct sign, ``|dend| >= 0.9 V``, and a measured ``tdec`` inside the window."""
    return A.resolves({"dend": _num(r, "dend_v"), "tdec": _num(r, "tdec_s")}, r["stored_value"])


def _decided(r: dict) -> str:
    return A.decided(_num(r, "dend_v"))


def _state(rows: list[dict]) -> dict:
    din = [_num(r, "din_v") for r in rows]
    dend = [_num(r, "dend_v") for r in rows]
    tdec = [_num(r, "tdec_s") for r in rows]
    return dict(
        n=len(rows), n_resolves=sum(_resolves(r) for r in rows),
        min_abs_din_v=min(map(abs, din)) if din and None not in din else None,
        min_abs_dend_v=min(map(abs, dend)) if dend and None not in dend else None,
        max_tdec_s=max(tdec) if tdec and None not in tdec else None,
        missing_tdec=[r["instance"] for r in rows if _num(r, "tdec_s") is None],
        wrong_sign=[r["instance"] for r in rows if _decided(r) in ("0", "1") and _decided(r) != r["stored_value"]],
        unresolved=[r["instance"] for r in rows if _decided(r) == "unresolved"],
        outside_window=[r["instance"] for r in rows
                        if _num(r, "tdec_s") is not None and not A.tdec_in_window(_num(r, "tdec_s"), T_WINDOW_S)],
    )


def grade_group(rs: list[dict]) -> dict:
    s0 = [r for r in rs if r["stored_value"] == "0"]
    s1 = [r for r in rs if r["stored_value"] == "1"]
    x0, x1 = _state(s0), _state(s1)
    v0 = [_num(r, "vrbl_en_v") for r in s0]
    v1 = [_num(r, "vrbl_en_v") for r in s1]
    separation = min(v0) - max(v1) if v0 and v1 and None not in v0 and None not in v1 else None
    pairs = [(_num(r, "vrbl_en_v"), _num(r, "source_v_rbl_sense_v")) for r in rs]
    drift = [abs(loaded - source) for loaded, source in pairs if loaded is not None and source is not None]
    return {
        "n": len(rs), "n_resolves": sum(_resolves(r) for r in rs),
        "stored0": x0, "stored1": x1,
        "negative_control_pass": not x0["wrong_sign"],
        "max_abs_vrbl_drift_vs_source_v": max(drift) if drift and len(drift) == len(rs) else None,
        # the column's separation AT THE ENABLE INSTANT with the real latch loaded (row 2a's own
        # caveat is "re-run with the real sense cell loaded"); None if a level is missing
        "latch_loaded_separation_at_enable_v": separation,
        "pass_2c": (all(_resolves(r) for r in rs) and not x0["wrong_sign"] and not x1["wrong_sign"]),
    }


def check_run(rows: list[dict], run_id: str, source=None) -> None:
    """A run is gradable only when it holds exactly the 30 groups x 64 source cases -- every
    instance once, none foreign, none duplicated -- each row citing the committed source run
    and variant."""
    src = source_rows() if source is None else source
    got: dict[tuple, list[str]] = {}
    for r in rows:
        got.setdefault((r["corner"], int(r["temp_c"]), r["age"]), []).append(r["instance"])
        if r["source_run_id"] != SOURCE_RUN or r["source_variant"] != SOURCE_VARIANT:
            raise GateError(f"run {run_id}: {r['instance']} cites source {r['source_run_id']}/{r['source_variant']}")
    want = {key: [p["name"] for p in instances(src, key[0], key[1]) if p["age"] == key[2]] for key in src}
    missing = sorted(k for k in want if k not in got)
    if missing:
        raise GateError(f"run {run_id}: {len(missing)} groups missing, first {missing[:3]}")
    unexpected = sorted(set(got) - set(want))
    if unexpected:
        raise GateError(f"run {run_id}: unexpected groups {unexpected[:3]}")
    bad = sorted(k for k in want if sorted(got[k]) != sorted(want[k]))
    if bad:
        raise GateError(f"run {run_id}: instances differ from the source cases (missing, foreign or "
                        f"duplicated) at {bad[:3]}")


def summarize(rows: list[dict], run_id: str) -> dict:
    source = source_rows()
    check_run(rows, run_id, source)
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((r["corner"], int(r["temp_c"]), r["age"]), []).append(r)
    out = []
    for key in sorted(groups, key=lambda k: (POINTS.index(k[:2]), AGES.index(k[2]))):
        out.append({"corner": key[0], "temp_c": key[1], "age": key[2], **grade_group(groups[key])})
    passed = sum(g["pass_2c"] for g in out)
    return {
        "run_id": run_id,
        "row": "2c",
        "status": PROPOSED_RANGE_STATUS,
        "variant_under_test": {"write_wordline_v": 2.0, "vdd_v": G.VDD_V, "adopted": False},
        "inputs": {"source_run_id": SOURCE_RUN, "source_variant": SOURCE_VARIANT,
                   "source_csv": SOURCE_CSV.relative_to(REPO).as_posix(),
                   "source_fields": [f"v_sn_r{k}_preread_v" for k in range(N_ROWS)],
                   "pdk_open_pdks_commit": PDK_OPEN_PDKS_COMMIT, "ngspice_version_pin": NGSPICE_VERSION_PIN},
        "criteria": {"d": "V(rbl) - V(ref)", "resolve_v": RESOLVE_V, "t_window_s": T_WINDOW_S,
                     "stored1": "negative", "stored0": "positive",
                     "pass": "every one of the 64 cases resolves; no stored '0' reads as '1'"},
        "assumptions": {"vref_v": M.centred_reference(M.column_groups())["reference_v"], "c_rbl_f": G.C_RBL_F,
                        "vrbl_v": G.VRBL_V, "t_en_after_select_s": G.T_EN_S - G.T_READ_S,
                        "t_stop_s": T_STOP_S, "startup": "operating point (no uic)", "n_rows": N_ROWS},
        "groups": out,
        "verdict": {"groups_pass_2c": passed, "groups_total": len(out), "all_groups_pass": passed == len(out),
                    "cases_pass_2c": sum(g["n_resolves"] for g in out), "cases_total": sum(g["n"] for g in out)},
        "claims": {"spec_changed": False, "row_2e_graded": False, "reference_validated": False,
                   "boost_adopted": False, "write_gate_reliability_resolved": False,
                   "mismatch_or_offset_validated": False, "extracted_load": False},
    }


def display(value: float | None, scale: float, decimals: int, unit: str) -> str:
    return "none" if value is None else f"{value * scale:.{decimals}f}{unit}"


def cmd_summarize(a):
    with (a.results_dir / POINTS_CSV.name).open(newline="") as f:
        fcntl.flock(f, fcntl.LOCK_SH)
        summary = summarize([r for r in csv.DictReader(f) if r["run_id"] == a.run_id], a.run_id)
    path = a.results_dir / f"grades_2c_{a.run_id}.json"
    contents = json.dumps(summary, indent=2) + "\n"
    try:
        with path.open("x") as f:
            f.write(contents)
    except FileExistsError:
        if path.read_text() != contents:
            raise GateError(f"existing grades differ at {path}")
    for g in summary["groups"]:
        s0, s1 = g["stored0"], g["stored1"]
        print(f"{g['corner']}/{g['temp_c']:4d} {g['age']:13s} "
              f"|din|0>={display(s0['min_abs_din_v'], 1e3, 1, 'mV')} "
              f"|din|1>={display(s1['min_abs_din_v'], 1e3, 1, 'mV')} "
              f"tdec0<={display(s0['max_tdec_s'], 1e9, 3, 'ns')} "
              f"tdec1<={display(s1['max_tdec_s'], 1e9, 3, 'ns')} "
              f"sep@en={display(g['latch_loaded_separation_at_enable_v'], 1e3, 1, 'mV')} "
              f"drift<={display(g['max_abs_vrbl_drift_vs_source_v'], 1e3, 2, 'mV')} "
              f"resolves={g['n_resolves']}/{g['n']} 2c={g['pass_2c']}")
    print(f"{summary['verdict']}")
    print(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("gen").set_defaults(fn=cmd_gen)
    r = sp.add_parser("reduce")
    r.add_argument("--run-id", required=True)
    r.add_argument("reports", nargs="+")
    r.set_defaults(fn=cmd_reduce)
    s = sp.add_parser("summarize")
    s.add_argument("--run-id", required=True)
    s.set_defaults(fn=cmd_summarize)
    for parser in (r, s):
        parser.add_argument("--results-dir", type=Path, default=POINTS_CSV.parent,
                            help="directory for the rows CSV and grades (default: results/)")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (GateError, OSError, ValueError, KeyError) as exc:
        ap.exit(2, f"{a.cmd}: {exc}\n")
    return 0


if __name__ == "__main__":
    main()
