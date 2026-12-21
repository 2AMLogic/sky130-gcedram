#!/usr/bin/env python3
"""Generate the sense-stage Monte Carlo mismatch decks and `klt sim` requests (issue #81).

Stdlib only. Writes, next to this file:

* ``sense_mismatch.spice`` + ``request.json`` -- STAGE-ONLY latch offset study:
  the latch of ``sim/sense-stage`` (same devices, sizes, timing and bias, taken
  from ``gen_sense_stage.py`` by import so the two cannot drift), replicated
  ``N_REPLICAS`` times at every swept input differential. Run over the
  mismatch-enabled ``*_mm`` sections of the pinned sky130 library at the
  corners in ``STAGE_CORNERS`` with ``monte_carlo`` (``vary: mismatch``).
* ``sense_mismatch_cell.spice`` + ``request_cell.json`` -- END-TO-END variant
  (``cell1``/``cell0`` instances: 4-row column + latch) at the least-margin
  corner only (fs/27 C). It reports the READ-DEVICE (cell/column) induced
  spread of the differential delivered to the latch separately from the latch
  offset; it is never folded into the latch sigma.
* ``sense_mismatch_centred_ref.spice`` + ``request_row2e_centred.json`` -- the
  CENTRED-REFERENCE deck (issue #484): end-to-end like the cell deck, with ONE
  committed reference level (``centred_reference()``, recomputed from the
  committed 2a summary, labelled ASSUMPTION), run with ``monte_carlo`` over the
  Q6 15-point grid. Stored-'0' instances at the committed reference grade the
  reference against the column's stored-'0' level; stored-'0' instances at PROBE
  offsets of the reference fit the latch input-referred offset sigma per corner
  (probit); stored-'1' instances at the committed reference grade it against the
  stored-'1' level, including the 2a-failing fs/-40 C group. Nothing here grades
  row 2e (that is issue #485). A design variant (issue #507) is rendered from the same builder
  with its read-device card and its own row 2a summary at the committed reference;
  ``sim/sense-mismatch/row2e-variant/`` drives that.

Why replicas inside one deck: the sky130 ``*_mm`` sections draw the Vth
mismatch term with ``AGAUSS`` inside each device subcircuit's ``.param``
block, so every device INSTANCE gets its own draw. ``R`` replicas at the same
differential are therefore ``R`` independent latches per Monte Carlo sample,
and one ``tran`` per sample yields ``R x len(D_MV)`` Bernoulli decisions.
The analysis checks this (replicas must disagree somewhere, samples must
differ) instead of assuming it.

PROPOSED, NOT RATIFIED: corners/temperatures are inside the restricted range
of ``spec/operating-range-decision-PROPOSED.md`` (27 C and 125 C, VDD = 1.8 V).
Nothing outside it is simulated. Re-run after editing any constant;
``test_sense_mismatch.py`` fails if the committed files are stale.

Exception (issue #484): the centred-reference request covers the full Q6 15-point
grid (tt/ss/ff/sf/fs x -40/27/125 C) of
``spec/macro-pass-conditions-q6-fallback-decision.md`` -- the grid row 2e is
graded on when the restricted range is not ratified -- and is the only request
here that simulates -40 C.
"""
from __future__ import annotations

import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "sim" / "sense-stage"))
import gen_sense_stage as G  # noqa: E402
sys.path.insert(0, str(REPO / "sim"))
from _evidence_common import VDD_V, fmt_g6, load_json, parse_cards  # noqa: E402
from klt_request import build_request as klt_request, find_at, mc_block  # noqa: E402

STAGE_NETLIST_PATH = HERE / "sense_mismatch.spice"
STAGE_REQUEST_PATH = HERE / "request.json"
CELL_NETLIST_PATH = HERE / "sense_mismatch_cell.spice"
CELL_REQUEST_PATH = HERE / "request_cell.json"

# ---- scope (subset of the PROPOSED restricted range; nothing outside it) ----
# (mismatch-enabled .lib section, temperature C). Base corners chosen from the
# committed sense-stage summary (sim/sense-stage/README.md results table):
#   ss/125 and tt/27 (named in issue #81), fs/27 (least margin: min resolvable SN
#   0.7-0.8 V), sf/125 (ratified worst-case retention corner; cheap to add).
STAGE_CORNERS = [("tt_mm", 27), ("fs_mm", 27), ("ss_mm", 125), ("sf_mm", 125)]
CELL_CORNERS = [("fs_mm", 27)]

# ---- Monte Carlo (recorded in the request and echoed in the report) ----
MC_SEED = 20261009_81          # base seed; klt derives per-sample seeds from it (SHA-256)
MC_N_STAGE = 40                # samples per stage corner
MC_N_CELL = 40                 # samples at the cell corner

# ---- T1 item 6 / spec row 2e yield campaign (issue #384) ----
# Same stage deck, corners and measurement set as the study above, with a
# larger n (klt yield's zero-failure sample-size verdict needs >= 183 pooled
# samples; 4 corners x 64 = 256) and its own recorded seed, plus a NEGATIVE
# CONTROL deck: the committed stage deck with one seeded defect -- the shared
# reference source (and its .ic) forced high by CONTROL_REF_OFFSET_V, a
# deterministic input-referred offset of about 6.8 sigma_worst on every
# instance (d_eff = d - offset). Same seed and n as the nominal campaign
# (common random numbers), so the degradation is attributable to the defect
# alone and a re-run reproduces it exactly.
ROW2E_MC_N = 64                            # samples per corner (256 pooled)
ROW2E_MC_SEED = 20261120_384               # new seed, recorded here and in the request
CONTROL_REF_OFFSET_V = 0.130               # seeded reference offset (V), see README
ROW2E_MARGIN_D_MV = 150                    # graded differential: largest swept |d| at or
                                           # below the committed 2a worst-case half-separation
                                           # (fs/27 C aged 0.3289 V / 2 = 164.5 mV)
CONTROL_NETLIST_PATH = HERE / "sense_mismatch_control.spice"
ROW2E_REQUEST_PATH = HERE / "request_row2e.json"
CONTROL_REQUEST_PATH = HERE / "request_row2e_control.json"

# ---- row 2e per-decision form: centred-reference deck + Q6 15-corner campaign (issue #484) ----
# Operator ruling r23-gcedram466 (issue #466): row 2e is graded at a COMMITTED
# centred reference. This deck commits ONE reference level, derived by rule from
# the committed 2a evidence (`centred_reference()` below recomputes it; nothing
# is retyped) and labelled ASSUMPTION until validated. The stage-only deck
# cannot place a reference against the column's sense levels, so the topology is
# the end-to-end cell deck. Nothing here grades row 2e (issue #485 does).
CENTRED_NETLIST_PATH = HERE / "sense_mismatch_centred_ref.spice"
CENTRED_REQUEST_PATH = HERE / "request_row2e_centred.json"
LOADED_COLUMN_SUMMARY = REPO / "sim" / "loaded-column" / "results" / "summary_20261114T091445Z.json"
ROW2A_MIN_SEPARATION_V = 0.10              # spec row 2a pass threshold (PROPOSED): selects the groups
CENTRED_PROCESSES = ["tt", "ss", "ff", "sf", "fs"]   # Q6 15-point grid: 5 corners x 3 temperatures,
CENTRED_TEMPS_C = [-40, 27, 125]                     # spec/macro-pass-conditions-q6-fallback-decision.md
CENTRED_CORNERS = [(p + "_mm", t) for p in CENTRED_PROCESSES for t in CENTRED_TEMPS_C]
CENTRED_MC_N = 128                          # samples per corner (1920 units; row2e's 64 was insufficient)
CENTRED_MC_SEED = 20261202_484              # base seed; klt derives per-sample seeds (SHA-256), as above
# Fleet whole-job ceiling is 3600 s: split into shard jobs and keep the wait for capacity.
# 160 units per job is about 8 min at the measured ~25 s/unit on 8 cores: the first attempt
# (480-unit shards, 23-28 min) had two of four shards reclaimed by Spot and the fleet's
# reconcile did not relaunch them within the client's 30 min grace.
CENTRED_BATCH = {"max_units_per_job": 160, "max_concurrent_jobs": 12, "capacity_wait_s": 600}
# Stored-'0' reference probe offsets (mV, ADDED to the committed reference; not committed levels).
# The stored-'0' rbl level sits about 74 mV above the reference, so these move the latch's input
# differential from about +54 mV to about -61 mV, through the decision transition (+/-3 sigma).
CENTRED_PROBE_OFFSETS_MV = [20, 40, 55, 65, 70, 75, 80, 85, 90, 100, 115, 135]
CENTRED_N_PROBE_REPLICAS = 6
CENTRED_N_COMMITTED_REPLICAS = 12           # per stored state at the committed reference itself
CENTRED_SN0_LEVEL_V = 0.00                  # stored '0': the cell deck's convention (read device off)
# NO `uic`: the transient starts from the operating point (the `.ic` levels are held
# during it, then released), exactly as the 2a evidence deck does. With `uic` the
# start-up of the read-wordline source kicks every floating storage node up by the
# coupling (0.12 .. 0.21 V) that the select edge then knocks it down by, so the read
# sees the labelled level instead of the disturbed one and overstates the read: at
# ss/-40 C with SN 0.8989448 V a latch-free column reads V(rbl) = 0.217 V with `uic`
# against the committed 2a 0.7514844 V, which the operating-point start reproduces.
CENTRED_ANALYSIS_ARGS = "10p 30n 0 50p"

# ---- stage-only sweep (ASSUMPTION: grid; same common mode as sense-stage st_*) ----
STAGE_DREF_V = G.STAGE_ONLY_DREF_V          # ref = VRBL - 0.1 V, rbl = ref + d (as in sense-stage)
D_MV = [0, 2, -2, 5, -5, 10, -10, 15, -15, 20, -20, 30, -30, 40, -40,
        50, -50, 60, -60, 80, -80, 100, -100, 150, -150]
N_REPLICAS = 6                 # independent latches per differential per sample

# ---- end-to-end (cell) variant at fs/27 (ASSUMPTION: grid) ----
CELL_DVREF_V = [0.05, 0.10]    # 50 mV = best swept reference at fs/27; 100 mV = placeholder separation
CELL_SN1_LEVELS_V = [round(0.60 + 0.05 * k, 2) for k in range(9)]   # 0.60 .. 1.00 V stored '1'
CELL_SN0_LEVELS_V = [0.00]     # stored '0' negative control
N_CELL_REPLICAS = 4

# ---- timing: as sense-stage, but stop 10 ns after enable (window is 5 ns) ----
T_STOP_S = G.T_EN_S + 10e-9


def _mv_tag(d: int) -> str:
    return ("z" if d == 0 else "p" if d > 0 else "m") + f"{abs(d):03d}"


def stage_instances() -> list[dict]:
    pts = []
    for d in D_MV:
        for r in range(N_REPLICAS):
            pts.append(dict(kind="stage", dref=STAGE_DREF_V, d_mv=d, rep=r,
                            name=f"s{_mv_tag(d)}_{r}"))
    return pts


def cell_instances() -> list[dict]:
    pts = []
    for dref in CELL_DVREF_V:
        for kind, levels in (("cell0", CELL_SN0_LEVELS_V), ("cell1", CELL_SN1_LEVELS_V)):
            for lvl in levels:
                for r in range(N_CELL_REPLICAS):
                    pts.append(dict(kind=kind, dref=dref, sn=lvl, rep=r,
                                    name=f"{'c1' if kind == 'cell1' else 'c0'}_r{round(dref * 1000):03d}_{G.sn_mv_tag(lvl)}_{r}"))
    return pts


def _param_cards() -> list[str]:
    return [
        f".param VDD     = {fmt_g6(VDD_V)}",
        f".param VRBL    = {fmt_g6(G.VRBL_V)}   $ ASSUMPTION (contract)",
        f".param TEDGE   = {fmt_g6(G.T_EDGE_S)}",
        f".param T_READ  = {fmt_g6(G.T_READ_S)}   $ select edge",
        f".param T_PGAP  = {fmt_g6(G.T_PRE_GAP_S)}   $ precharge released this long before T_READ",
        f".param T_EN    = {fmt_g6(G.T_EN_S)}   $ ASSUMPTION: latch enable = contract sense instant (T_READ+10n)",
        f".param C_RBL   = {fmt_g6(G.C_RBL_F)}   $ ASSUMPTION (contract; not extracted)",
    ]


def _drivers() -> list[str]:
    return [
        "* ---- shared drivers (ideal) ----",
        "vdd   vdd 0 dc {VDD}",
        "vctl  ctl 0 pwl(0 {VDD} {T_READ-T_PGAP} {VDD} {T_READ-T_PGAP+TEDGE} 0)",
        "ven   en  0 pwl(0 0 {T_EN} 0 {T_EN+TEDGE} {VDD})",
        "venb  enb 0 pwl(0 {VDD} {T_EN} {VDD} {T_EN+TEDGE} 0)",
        ".model swpre sw(vt=0.9 vh=0.1 ron=100 roff=1e12)",
    ]


def _header(title: str, kinds: str) -> list[str]:
    return [
        f"* {title}",
        "* GENERATED by sim/sense-mismatch/gen_sense_mismatch.py (issue #81); do not edit by hand.",
        "*",
        "* PROPOSED/UNRATIFIED SCOPE: corners/temperatures from spec/operating-range-decision-PROPOSED.md.",
        "* CIRCUIT BODY for `klt sim`: no .control/.end; klt appends the .lib (a *_mm mismatch section,",
        "* MC_MM_SWITCH=1), .temp and the per-sample `.options seed` cards.",
        "* Latch/footer/header devices, sizes, timing and bias are those of sim/sense-stage/gen_sense_stage.py.",
        "* Every sky130 FET instance gets its own AGAUSS Vth-mismatch draw (the PDK switch is global per",
        "* section: footer/header/cell devices also carry mismatch, see README).",
        f"* Instance kinds: {kinds}",
        "*",
        "* ASSUMPTIONS (labelled; none is a spec value): C_RBL, VRBL, reference level, sense instant,",
        "* latch/footer/header sizes, ideal precharge switch, ideal drivers, ideal matched dummy load.",
        "",
        *_param_cards(),
        "",
        *_drivers(),
    ]


def build_stage_netlist(ref_offset_v: float = 0.0) -> str:
    """Stage deck; ``ref_offset_v != 0`` emits the NEGATIVE-CONTROL variant
    (issue #384): the same deck with the shared reference (source and .ic)
    forced by that offset -- a deterministic input-referred offset of
    ``ref_offset_v`` on every instance. At ``0`` the output is byte-identical
    to the committed study deck (test_sense_mismatch.py checks this)."""
    control = ref_offset_v != 0.0
    title = ("sense_mismatch_control.spice -- NEGATIVE CONTROL of the stage-only latch offset"
             if control else "sense_mismatch.spice -- stage-only latch offset Monte Carlo (sense-stage latch, R replicas)")
    L = _header(title, "s<p|m|z><mV>_<r>: rbl precharged to VREF+d, no cells, replica r")
    a = L.append
    if control:
        a(f"* SEEDED DEFECT (issue #384 negative control): shared reference forced +{fmt_g6(ref_offset_v)} V")
        a(f"* (input-referred offset on every instance; d_eff = d - {fmt_g6(ref_offset_v)}). Deterministic:")
        a("* same corners, n and seed as request_row2e.json (common random numbers).")
        a("")
    ref = f"pref_{round(STAGE_DREF_V * 1000):03d}"
    ref_level = G.VRBL_V - STAGE_DREF_V + ref_offset_v
    a(f"vref_{round(STAGE_DREF_V * 1000):03d} {ref} 0 dc {fmt_g6(ref_level)}   $ reference = VRBL - {fmt_g6(STAGE_DREF_V)} (ASSUMPTION)"
      + (f" + seeded defect {fmt_g6(ref_offset_v)} V" if control else ""))
    for d in D_MV:
        va = G.VRBL_V - STAGE_DREF_V + d * 1e-3
        a(f"vpa_{_mv_tag(d)} pa_{_mv_tag(d)} 0 dc {va:.6f}")
    a("")
    latch = parse_cards(G.REPO / "design" / "sense_latch.spice")
    ics: list[str] = []
    for p in stage_instances():
        n = p["name"]
        rb, rf = f"rbl_{n}", f"ref_{n}"
        va = G.VRBL_V - STAGE_DREF_V + p["d_mv"] * 1e-3
        a(f"* ---- {n}: d = {p['d_mv']} mV, replica {p['rep']} ----")
        a(f"spa_{n} pa_{_mv_tag(p['d_mv'])} {rb} ctl 0 swpre")
        a(f"crbl_{n} {rb} 0 {{C_RBL}}")
        a(f"spr_{n} {ref} {rf} ctl 0 swpre")
        a(f"cref_{n} {rf} 0 {{C_RBL}}   $ ASSUMPTION: ideal matched dummy load")
        ics.append(f"v({rb})={va:.6f}")
        ics.append(f"v({rf})={ref_level:.6f}")
        G.emit_sense_latch(a, ics, n, rb, rf, latch)
        a("")
    a("* initial conditions (tran uic): precharged rails, stored levels, tail nodes")
    L += G.ic_lines(ics)
    a("")
    return "\n".join(L)


def _cell_drivers() -> list[str]:
    """The three read-driver cards shared by the end-to-end decks (cell and centred): the
    selected read wordline pulse, the deselected read wordline and the precharge supply."""
    return [
        "vrwls rwl_sel 0 pwl(0 {VDD} {T_READ} {VDD} {T_READ+TEDGE} 0)",
        "vrwld rwl_des 0 dc {VDD}",
        "vpre  prea 0 dc {VRBL}",
    ]


def _emit_end_to_end_instances(L: list[str], insts: list[dict], wr_card: tuple[str, str],
                               rd_card: tuple[str, str], *, comment_fn, pref_tag_fn, ref_ic_fn) -> None:
    """The instance block shared by the end-to-end decks (``build_cell_netlist`` and
    ``build_centred_netlist``): per instance the precharge switch, the 4-row column
    (``G.emit_column_cells``; read device on ``rwl_sel`` / ``rwl_des``), ``C_RBL``, the dummy
    reference load and the sense latch, then the ``.ic`` footer. Each deck supplies its own
    ``comment_fn(p)`` (the instance banner), ``pref_tag_fn(p)`` (the tag of the ``pref_<tag>``
    reference-precharge node) and ``ref_ic_fn(p)`` (the formatted reference level of its ``.ic``)."""
    a = L.append
    latch = parse_cards(G.REPO / "design" / "sense_latch.spice")
    ics: list[str] = []
    for p in insts:
        n = p["name"]
        rb, rf = f"rbl_{n}", f"ref_{n}"
        a(comment_fn(p))
        a(f"spa_{n} prea {rb} ctl 0 swpre")
        ics.append(f"v({rb})={fmt_g6(G.VRBL_V)}")
        G.emit_column_cells(a, ics, n, rb, "0", wr_card, rd_card,
                            rwl=("rwl_sel", "rwl_des"), sn_ic=lambda _r: p["sn"])
        a(f"crbl_{n} {rb} 0 {{C_RBL}}")
        a(f"spr_{n} pref_{pref_tag_fn(p)} {rf} ctl 0 swpre")
        a(f"cref_{n} {rf} 0 {{C_RBL}}   $ ASSUMPTION: ideal matched dummy load")
        ics.append(f"v({rf})={ref_ic_fn(p)}")
        G.emit_sense_latch(a, ics, n, rb, rf, latch)
        a("")
    a("* initial conditions (tran uic): precharged rails, stored levels, tail nodes")
    L += G.ic_lines(ics)
    a("")


def build_cell_netlist(c_sn_f: float) -> str:
    (wr_m, wr_p), (rd_m, rd_p) = G.design_cell_cards()
    L = _header("sense_mismatch_cell.spice -- end-to-end (4-row column + latch) Monte Carlo at fs/27 C",
                "c1_* stored '1', c0_* stored '0'; r<mV> = reference offset; last field = replica")
    a = L.append
    a(f".param C_SN    = {fmt_g6(c_sn_f)}   $ extracted-from-netlist (layout/gain_cell_2t.extract.parasitics.json)")
    L += _cell_drivers()
    for dref in CELL_DVREF_V:
        a(f"vref_{round(dref * 1000):03d} pref_{round(dref * 1000):03d} 0 dc {fmt_g6(G.VRBL_V - dref)}   $ reference = VRBL - {fmt_g6(dref)} (ASSUMPTION)")
    a("")
    _emit_end_to_end_instances(
        L, cell_instances(), (wr_m, wr_p), (rd_m, rd_p),
        comment_fn=lambda p: f"* ---- {p['name']}: {p['kind']} SN = {p['sn']} V, ref offset {p['dref']} V, replica {p['rep']} ----",
        pref_tag_fn=lambda p: f"{round(p['dref'] * 1000):03d}",
        ref_ic_fn=lambda p: f"{G.VRBL_V - p['dref']:.6f}")
    return "\n".join(L)


def _corners(cs: list[tuple[str, int]]) -> tuple[dict, list[dict]]:
    procs = list(dict.fromkeys(p for p, _ in cs))
    temps = sorted({t for _, t in cs})
    excl = [{"process": p, "temperature_c": t} for p in procs for t in temps if (p, t) not in cs]
    out: dict = {"process": procs, "temperature_c": temps}
    return out, excl


def _request(netlist: str, cs: list[tuple[str, int]], n_mc: int, meas: list[dict],
             seed: int = MC_SEED) -> dict:
    corners, excl = _corners(cs)
    return klt_request(netlist, corners, f"10p {fmt_g6(T_STOP_S * 1e9)}n 0 50p uic", meas, 900,
                       exclude=excl, monte_carlo=mc_block(n_mc, seed))


def _stage_request(netlist: str, n_mc: int, seed: int = MC_SEED) -> dict:
    """A stage-deck request: the committed stage measurements, the stage corners, ``n_mc``
    samples per corner and the base ``seed``."""
    names = [p["name"] for p in stage_instances()]
    return _request(netlist, STAGE_CORNERS, n_mc, G.sense_stage_meas(names, t_stop_s=T_STOP_S), seed=seed)


def build_stage_request() -> dict:
    return _stage_request(STAGE_NETLIST_PATH.name, MC_N_STAGE)


def build_row2e_request() -> dict:
    """Nominal campaign for the row-2e yield evidence: the committed stage deck
    (netlist unchanged, same measurements), larger n, its own seed."""
    return _stage_request(STAGE_NETLIST_PATH.name, ROW2E_MC_N, seed=ROW2E_MC_SEED)


def build_control_request() -> dict:
    """Negative-control campaign: the seeded-defect deck, same n and seed as
    the nominal row-2e campaign (common random numbers)."""
    return _stage_request(CONTROL_NETLIST_PATH.name, ROW2E_MC_N, seed=ROW2E_MC_SEED)


def build_cell_request() -> dict:
    names = [p["name"] for p in cell_instances()]
    return _request(CELL_NETLIST_PATH.name, CELL_CORNERS, MC_N_CELL,
                    G.sense_stage_meas(names, t_stop_s=T_STOP_S))


# ------------------------------------------------- centred reference (issue #484)
def _group_key(g: dict) -> list:
    return [g["corner"], g["temp_c"], g["age"]]


def _midpoint(lo: float, hi: float) -> tuple[float, float]:
    """(exact midpoint, rounded to 1 uV) of two committed summary levels. Decimal
    arithmetic on the floats' shortest repr, so a half-way case rounds half-up
    instead of on the binary representation."""
    m = (Decimal(repr(lo)) + Decimal(repr(hi))) / 2
    return float(m), float(m.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _half_window_mv_text(lo: float, hi: float) -> str:
    """Exact decimal half-window in mV of two 7-decimal summary levels (no float noise)."""
    half = (Decimal(repr(hi)) - Decimal(repr(lo))) / 2 * 1000
    return format(half.quantize(Decimal("0.00001")), "f")


def _s7(x: float) -> str:
    """A summary level/separation as the summary wrote it (7 decimals), not its float repr."""
    return f"{x:.7f}"


def column_groups() -> list[dict]:
    return [g for g in load_json(LOADED_COLUMN_SUMMARY)["groups"] if g["scope"] == "column_all_rows"]


def centred_reference(groups: list[dict] | None = None) -> dict:
    """The ONE committed centred reference (issue #484), recomputed from the committed
    2a summary (`LOADED_COLUMN_SUMMARY`, scope ``column_all_rows``: the Q6 15-point
    grid x fresh/refresh-bound). Rule: midpoint of the common sense window
    [max V(rbl|stored '1'), min V(rbl|stored '0')] at ``t_sense`` over the groups that
    pass row 2a (separation >= ``ROW2A_MIN_SEPARATION_V``); the 2a-failing groups
    (fs/-40 C) are excluded, and their exclusion is reported. ASSUMPTION, not validated.
    ``groups``: ``column_groups()`` preloaded by a caller that reads the summary once."""
    gs = groups if groups is not None else column_groups()
    passing = [g for g in gs if g["worst_case_separation_v"] >= ROW2A_MIN_SEPARATION_V]
    excluded = [g for g in gs if g["worst_case_separation_v"] < ROW2A_MIN_SEPARATION_V]

    def window(groups: list[dict]) -> tuple[float, float, dict, dict]:
        lo_g = max(groups, key=lambda g: g["v_rbl_sense_stored1_v"]["max"])
        hi_g = min(groups, key=lambda g: g["v_rbl_sense_stored0_v"]["min"])
        return lo_g["v_rbl_sense_stored1_v"]["max"], hi_g["v_rbl_sense_stored0_v"]["min"], lo_g, hi_g

    lo, hi, lo_g, hi_g = window(passing)
    mid, ref = _midpoint(lo, hi)
    lo_all, hi_all, _lo, _hi = window(gs)
    mid_all, ref_all = _midpoint(lo_all, hi_all)
    return dict(
        status="ASSUMPTION (NOT VALIDATED)",
        source=str(LOADED_COLUMN_SUMMARY.relative_to(REPO)),
        scope="column_all_rows of the committed 2a summary: Q6 15-point grid x fresh/refresh-bound",
        rule=("midpoint of the common sense window [max V(rbl|stored1), min V(rbl|stored0)] at t_sense over "
              "the groups passing row 2a (worst_case_separation_v >= 0.1 V); the 2a-failing groups are excluded"),
        n_groups=len(gs), n_groups_passing_2a=len(passing),
        window_v=[lo, hi], lower_edge_group=_group_key(lo_g), upper_edge_group=_group_key(hi_g),
        reference_v_unrounded=mid, reference_v=ref, half_window_v=(hi - lo) / 2,
        half_window_mv_text=_half_window_mv_text(lo, hi),
        excluded_groups=[_group_key(g) + [g["worst_case_separation_v"], g["v_rbl_sense_stored1_v"]["max"]]
                         for g in excluded],
        all_groups_window_v=[lo_all, hi_all], all_groups_reference_v_unrounded=mid_all,
        all_groups_reference_v=ref_all, all_groups_half_window_v=(hi_all - lo_all) / 2,
        all_groups_half_window_mv_text=_half_window_mv_text(lo_all, hi_all),
    )


def centred_stored1_groups(groups: list[dict] | None = None, ref: dict | None = None) -> dict[str, dict]:
    """The two summary groups whose pre-read stored-'1' level the deck's stored-'1'
    instances reproduce: the group that sets the window's lower edge, and the
    2a-failing group with the smallest separation (its stored-'1' sense level lies
    above the committed reference). ``groups`` / ``ref``: ``column_groups()`` /
    ``centred_reference()`` preloaded by a caller that reads the summary once."""
    r = ref if ref is not None else centred_reference(groups)
    gs = groups if groups is not None else column_groups()
    edge = next(g for g in gs if _group_key(g) == r["lower_edge_group"])
    failing = [g for g in gs if _group_key(g) in [e[:3] for e in r["excluded_groups"]]]
    return {"window_edge": edge, "excluded_worst": min(failing, key=lambda g: g["worst_case_separation_v"])}


def centred_stored1_levels(groups: list[dict] | None = None, ref: dict | None = None) -> dict[str, float]:
    """``{instance level key: pre-read stored-'1' level (V)}`` of ``centred_stored1_groups()``."""
    return {k: g["stored1_preread_v"]["min"] for k, g in centred_stored1_groups(groups, ref).items()}


def centred_instances(groups: list[dict] | None = None, ref: dict | None = None) -> list[dict]:
    pts = [dict(kind="cell0", roff=0.0, sn=CENTRED_SN0_LEVEL_V, rep=r, name=f"c0_{_mv_tag(0)}_{r}")
           for r in range(CENTRED_N_COMMITTED_REPLICAS)]
    for off in CENTRED_PROBE_OFFSETS_MV:
        for r in range(CENTRED_N_PROBE_REPLICAS):
            pts.append(dict(kind="cell0", roff=off * 1e-3, sn=CENTRED_SN0_LEVEL_V, rep=r,
                            name=f"c0_{_mv_tag(off)}_{r}"))
    for key, lvl in centred_stored1_levels(groups, ref).items():
        for r in range(CENTRED_N_COMMITTED_REPLICAS):
            pts.append(dict(kind="cell1", roff=0.0, sn=lvl, rep=r, level=key,
                            name=f"c1_{_mv_tag(0)}_{G.sn_mv_tag(lvl)}_{r}"))
    return pts


def _centred_header(ref: dict | None = None) -> list[str]:
    if ref is None:
        ref = centred_reference()
    lo, hi = ref["window_v"]
    ex = ref["excluded_groups"]
    ex_s1 = [g[4] for g in ex]
    nc, np_ = CENTRED_N_COMMITTED_REPLICAS, CENTRED_N_PROBE_REPLICAS
    return [
        "* sense_mismatch_centred_ref.spice -- end-to-end (4-row column + latch) at ONE committed centred reference",
        "* GENERATED by sim/sense-mismatch/gen_sense_mismatch.py (issue #484); do not edit by hand.",
        "*",
        "* SCOPE: the Q6 15-point grid (tt/ss/ff/sf/fs x -40/27/125 C, VDD = 1.8 V) of",
        "* spec/macro-pass-conditions-q6-fallback-decision.md. PROPOSED, NOT RATIFIED. Nothing here grades row 2e.",
        "* CIRCUIT BODY for `klt sim`: no .control/.end; klt appends the .lib (a *_mm mismatch section,",
        "* MC_MM_SWITCH=1), .temp and the per-sample `.options seed` cards.",
        "*",
        f"* REFERENCE LEVEL -- ASSUMPTION, ONE COMMITTED LEVEL: VREF_C = {ref['reference_v']} V. NOT VALIDATED:",
        "* a starting reference that makes reference placement gradable, not a spec value.",
        f"*   Rule: midpoint of the common sense window of the {ref['n_groups_passing_2a']} column_all_rows groups of the",
        "*   committed 2a evidence (sim/loaded-column/results/summary_20261114T091445Z.json; 15 corners x",
        "*   fresh/refresh-bound) that PASS row 2a (separation >= 0.1 V). Window = [max V(rbl|1), min V(rbl|0)] at",
        f"*   t_sense = [{_s7(lo)}, {_s7(hi)}] V (lower edge ss/-40 C refresh-bound, upper edge ff/-40 C refresh-bound);",
        f"*   midpoint {ref['reference_v_unrounded']} V -> {ref['reference_v']} V committed; common half-window",
        f"*   {ref['half_window_mv_text']} mV (73.6121 mV as quoted in #484).",
        "*   EXCLUDED (2a-failing): "
        + ", ".join(f"{g[0]}/{g[1]} C {g[2]} (separation {_s7(g[3])} V)" for g in ex) + ".",
        f"*   Their stored-'1' level ({_s7(min(ex_s1))} .. {_s7(max(ex_s1))} V) lies ABOVE this reference: at fs/-40 C the",
        "*   reference sits OUTSIDE the per-corner window (reported by the analysis, not hidden). Over all 30 groups",
        f"*   the window would be [{_s7(ref['all_groups_window_v'][0])}, {_s7(ref['all_groups_window_v'][1])}] V, midpoint",
        f"*   {ref['all_groups_reference_v_unrounded']} V, half-window {ref['all_groups_half_window_mv_text']} mV",
        "*   (context only; NOT used).",
        "*",
        "* TOPOLOGY: end-to-end, following sense_mismatch_cell.spice (4-row column + latch, design cards via",
        "* parse_cards). The stage-only sense_mismatch.spice precharges rbl to reference + d and so cannot place",
        "* a reference against the column's sense levels; here every rbl is driven by real cells and the latch",
        "* decides it against the reference.",
        "* Instance kinds:",
        f"*   c0_z000_<r>        stored '0' (all rows SN = {fmt_g6(CENTRED_SN0_LEVEL_V)} V), reference = VREF_C: the",
        f"*                      committed-reference stored-'0' decision ({nc} replicas).",
        "*   c0_p<mV>_<r>       stored '0', reference = VREF_C + <mV>: PROBE OFFSETS (not committed levels) that carry",
        "*                      the stored-'0' differential through the decision transition, so the latch",
        f"*                      input-referred offset sigma is fitted per corner (probit; "
        f"{len(CENTRED_PROBE_OFFSETS_MV)} offsets x {np_} replicas).",
        f"*   c1_z000_<sn>_<r>   stored '1' (all rows), reference = VREF_C: the committed-reference stored-'1' decision",
        f"*                      at two pre-read levels of the same summary ({nc} replicas each):",
    ]


def build_centred_netlist(c_sn_f: float, *, groups: list[dict] | None = None,
                          ref: dict | None = None, rd_card: tuple[str, str] | None = None,
                          extra_header: list[str] | None = None) -> str:
    """``groups`` / ``ref``: ``column_groups()`` / ``centred_reference()`` preloaded by a caller
    (``render``) that reads the committed 2a summary once for every centred file.

    ``rd_card`` (issue #507): a DESIGN VARIANT's read-device ``(model, params)`` card that
    replaces the design ``M_RD`` card, so a bitcell / read-path change is measured at the
    committed reference. ``extra_header``: banner lines inserted after the title line that
    name the variant. Both default to the committed deck, byte for byte."""
    (wr_m, wr_p), (rd_m, rd_p) = G.design_cell_cards()
    if rd_card is not None:
        (rd_m, rd_p) = rd_card
    if ref is None:
        ref = centred_reference(groups)
    vref = ref["reference_v"]
    L = _centred_header(ref)
    if extra_header:
        L[1:1] = extra_header
    a = L.append
    for key, g in centred_stored1_groups(groups, ref).items():
        rbl1 = _s7(g["v_rbl_sense_stored1_v"]["max"])
        what = (f"the window-edge group (V(rbl|1) max {rbl1} V)" if key == "window_edge"
                else f"the 2a-failing group with the smallest separation "
                     f"({_s7(g['worst_case_separation_v'])} V; V(rbl|1) max {rbl1} V, ABOVE the reference)")
        sn = g["stored1_preread_v"]["min"]
        a(f"*                      sn tag {G.sn_mv_tag(sn)} = {_s7(sn)} V: "
          f"{g['corner']}/{g['temp_c']} C {g['age']}, {what}.")
    a("* Timing, bias, C_RBL, C_SN, precharge and drivers are those of sense_mismatch_cell.spice (ASSUMPTIONS: C_RBL,")
    a("* VRBL, sense instant, latch/footer/header sizes, ideal precharge switch, ideal drivers, ideal matched dummy")
    a("* load). Every sky130 FET instance gets its own AGAUSS Vth-mismatch draw (PDK switch global per section).")
    a("*")
    a("* START-UP: the operating point, NOT `uic` (unlike the other decks here). With `uic` the start-up of the")
    a("* read-wordline source kicks every floating storage node up by the gate coupling (0.12 .. 0.21 V) that the")
    a("* select edge then knocks it down by, so the read sees the labelled level instead of the disturbed one: a")
    a("* latch-free column at ss/-40 C with SN 0.8989448 V then reads V(rbl) = 0.217 V, against the committed 2a")
    a("* 0.7514844 V, which the operating-point start reproduces. vsn_<c1 instance> records the selected row's")
    a("* storage node at the enable instant (the level actually read).")
    a("")
    L += _param_cards()
    a(f".param VREF_C  = {vref}   $ ASSUMPTION: the ONE committed centred reference (see header); NOT VALIDATED")
    a(f".param C_SN    = {fmt_g6(c_sn_f)}   $ extracted-from-netlist (layout/gain_cell_2t.extract.parasitics.json)")
    a("")
    L += _drivers()
    L += _cell_drivers()
    a(f"vref_{_mv_tag(0)} pref_{_mv_tag(0)} 0 dc {{VREF_C}}   $ the committed centred reference")
    for off in CENTRED_PROBE_OFFSETS_MV:
        t = _mv_tag(off)
        a(f"vref_{t} pref_{t} 0 dc {{VREF_C+{fmt_g6(off * 1e-3)}}}   $ PROBE: committed reference + {off} mV "
          "(latch-offset sweep; not a committed level)")
    a("")
    _emit_end_to_end_instances(
        L, centred_instances(groups, ref), (wr_m, wr_p), (rd_m, rd_p),
        comment_fn=lambda p: (f"* ---- {p['name']}: stored '{p['kind'][-1]}' SN = {p['sn']} V, reference = VREF_C + "
                              f"{round(p['roff'] * 1000)} mV, replica {p['rep']} ----"),
        pref_tag_fn=lambda p: _mv_tag(round(p["roff"] * 1000)),
        ref_ic_fn=lambda p: fmt_g6(vref + p["roff"]))
    return "\n".join(L)


def build_centred_request(*, groups: list[dict] | None = None, ref: dict | None = None,
                          netlist_name: str | None = None) -> dict:
    """Q6 15-corner Monte Carlo campaign of the centred-reference deck: all 15 points
    (cold corners included, no ``exclude``), ``CENTRED_MC_N`` samples per corner with the
    recorded base seed, sharded into fleet jobs under the whole-job ceiling. The
    transient starts from the operating point (``CENTRED_ANALYSIS_ARGS``, no ``uic``).
    ``groups`` / ``ref``: as ``build_centred_netlist``. ``netlist_name``: the deck a
    design variant's request points at (issue #507); the committed deck by default."""
    names = [p["name"] for p in centred_instances(groups, ref)]
    corners, excl = _corners(CENTRED_CORNERS)
    base = G.sense_stage_meas(names, t_stop_s=T_STOP_S)
    t_en_ns = fmt_g6(G.T_EN_S * 1e9)
    meas = []
    for k, n in enumerate(names):
        meas += base[3 * k: 3 * k + 3]
        if n.startswith("c1_"):        # the level actually read (the select edge disturbs it)
            meas.append(find_at(f"vsn_{n}", f"sn_{n}_0", f"{t_en_ns}n"))
    req = klt_request(netlist_name or CENTRED_NETLIST_PATH.name, corners, CENTRED_ANALYSIS_ARGS, meas, 900,
                      exclude=excl, monte_carlo=mc_block(CENTRED_MC_N, CENTRED_MC_SEED))
    req["batch"] = dict(CENTRED_BATCH)
    return req


def render() -> dict[Path, str]:
    c_sn_ff, _prov = G.load_extracted_c_sn(G.EXTRACT_JSON, "sn")
    groups = column_groups()                 # the committed 2a summary, read once for every centred file
    ref = centred_reference(groups)
    return {
        STAGE_NETLIST_PATH: build_stage_netlist(),
        STAGE_REQUEST_PATH: json.dumps(build_stage_request(), indent=1) + "\n",
        CELL_NETLIST_PATH: build_cell_netlist(c_sn_ff * 1e-15),
        CELL_REQUEST_PATH: json.dumps(build_cell_request(), indent=1) + "\n",
        CONTROL_NETLIST_PATH: build_stage_netlist(CONTROL_REF_OFFSET_V),
        ROW2E_REQUEST_PATH: json.dumps(build_row2e_request(), indent=1) + "\n",
        CONTROL_REQUEST_PATH: json.dumps(build_control_request(), indent=1) + "\n",
        CENTRED_NETLIST_PATH: build_centred_netlist(c_sn_ff * 1e-15, groups=groups, ref=ref),
        CENTRED_REQUEST_PATH: json.dumps(build_centred_request(groups=groups, ref=ref), indent=1) + "\n",
    }


def main() -> int:
    for path, text in render().items():
        path.write_text(text)
        print(f"wrote {path.name}")
    print(f"{len(stage_instances())} stage instances, {len(cell_instances())} cell instances, "
          f"{len(centred_instances())} centred-reference instances")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
