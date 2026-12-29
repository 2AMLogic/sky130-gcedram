#!/usr/bin/env python3
"""Boosted write-wordline rail cost: device figures from the shipped models and a reproducible
first-order area / power estimate (issue #534).

Part 1 -- a small `klt sim` deck (``klt/rail_cost_probe.spice``, three corners) measures, from
the pinned sky130 models and nothing else, the few figures the estimate needs:

* the gate charge of the bitcell write device ``M_WR`` (0.42/0.15 um, the committed
  ``design/gain_cell_2t.spice`` card) over the baseline 0 -> 1.8 V swing and the boosted
  0 -> 2.0 V swing, in the worst-case '0'-over-'0' write bias (drain = source = bulk = 0: the
  channel forms, the gate charge is maximal) and in a mid-'1'-write bias (source 1.8 V, drain
  1.0 V). Measured as a current-ramp charge, ``Q = I * dt`` (``.meas WHEN`` on the gate ramp), so
  it is the charge a driver must deliver, not a linearised capacitance;
* the same for a 1 um wide NMOS gate (the driver's own input load);
* the drain current per um of width of 1 um / 0.15 um NMOS and PMOS devices at the baseline
  bias (1.8 V) and at the boosted bias (2.0 V; OUTSIDE the documented 0 .. 1.95 V model-validity
  range, recorded with that flag), and their off-state leakage at 2.0 V (125 C matters).

Part 2 -- ``estimate()`` turns those figures plus STATED assumptions into the incremental area
and power of the boosted write-wordline supply, level shifter and driver relative to the 1.8 V
baseline driver. Every assumption is a module constant with its source; nothing is simulated
beyond Part 1. The estimate is an order-of-magnitude engineering figure for the operator
finding, not a design.

    rail_cost.py gen
    klt sim --backend local --pdk-root ~/.ciel klt/request_rail_cost.json --report-out OUT
    rail_cost.py reduce --run-id RUN REPORT
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLD_READ = HERE.parent
LOADED_COLUMN = COLD_READ.parent
SIM = LOADED_COLUMN.parent
REPO = SIM.parent
sys.path.insert(0, str(LOADED_COLUMN / "cold-corner"))
sys.path.insert(0, str(SIM / "sense-stage"))
sys.path.insert(0, str(SIM))
import gen_sense_stage as G  # noqa: E402
import run_variants as V2  # noqa: E402
from _evidence_common import (NGSPICE_VERSION_PIN, PDK_OPEN_PDKS_COMMIT, fmt_g6, load_json,  # noqa: E402
                              measurements_of, sha256_prefixed, worker_pdk_stamp_problems)
from _evidence_common import parse_cards  # noqa: E402
from klt_request import build_request as klt_request  # noqa: E402

NETLIST = HERE / "klt" / "rail_cost_probe.spice"
REQUEST = HERE / "klt" / "request_rail_cost.json"
RESULTS = HERE / "results"
CORNERS = [("ss", -40), ("tt", 27), ("ss", 125)]   # cold and hot slow devices, and nominal
V_BASELINE_V = G.VDD_V            # 1.8 V
V_BOOST_V = 2.0                   # the cold-read vwl_2p0 variant's write wordline
V_MODEL_VALID_MAX_V = 1.95        # documented model-validity bound (STRESS_LIMIT_INVENTORY.md section 1)
T_RAMP_S = 10e-9                  # gate-ramp length; the per-instance current is I_GATE_A below
T_EDGE_S = 100e-12
T_SETTLE_S = 10e-9                # the biased devices are read here (fF loads on ideal sources: settled)
T_STOP_S = T_RAMP_S + T_SETTLE_S
TIMEOUT_S = 300

# ---- stated assumptions of the estimate (none is a spec value) ----
N_COLS_EXAMPLE = 1024                     # columns per wordline (NOT ratified; the committed decks are 4-row columns)
EXAMPLE_ROWS = (4, 1024)                  # example wordline counts per macro: the committed deck's, and 1 kbit-wide rows x 1 k
CELL_PITCH_UM = 2.98                      # drawn x pitch of the committed 4x4 array (spec/density-vs-sram.md (a))
WL_WIRE_SOURCE = REPO / "layout" / "gain_cell_2t_array.parasitics.summary.json"
WRITE_PULSE_S = 20e-9                     # loaded-column deck TWPULSE; serialize writes on the shared rail
T_RISE_S = 1e-9                           # assumed 10–90% rise / 90–10% fall design target
SHIFTER_MIN_W_PER_DEVICE_UM = 2.0         # ASSUMPTION: functionality floor per device of a cross-coupled shifter
RIPPLE_V = (0.05, 0.1, 0.2)               # ASSUMPTION: allowed droop of the 2.0 V rail during one write pulse
PUMP_CLOCK_HZ = 50e6                      # ASSUMPTION: charge-pump clock (no operating clock is declared)
PUMP_DROP_V = 0.2                         # ASSUMPTION: flying-capacitor voltage swing per pump cycle
PUMP_ETA = (0.5, 0.8)                     # charge-pump / boost efficiency bounds (ASSUMPTION; no circuit simulated)
TOXE_M = 4.148e-9                         # sky130_fd_pr__nfet_01v8 model card `toxe` (pinned PDK, open_pdks f6eeac7)
REFRESH_INTERVAL_S = 5.029945e-6          # ratified refresh bound: one write-back per row per interval
AREA_UM2_PER_UM_W = {"compact_2t_cell": 1.399 / 0.84, "sense_latch_generator": 146.0262 / 12.0}
DIFFUSION_UM = 0.29                       # design card convention: ad = as = 0.29 um * W

# High-side supply connections. The PMOS rail feeds its source and well.
RAIL_TERMINALS = {"n18": "d", "n20": "d", "p18": "s", "p20": "s", "kn20": "d", "kp20": "s"}

# ---- the estimate's device figures, keyed by the measurement names ----
BIASES = {"n18": ("nfet", V_BASELINE_V), "n20": ("nfet", V_BOOST_V),
          "p18": ("pfet", V_BASELINE_V), "p20": ("pfet", V_BOOST_V)}


class GateError(RuntimeError):
    pass


def wl_wire_ff_per_cell() -> tuple[float, str]:
    d = load_json(WL_WIRE_SOURCE)
    v = d["per_row"]["wl"]["wl_0"]
    return v["total_ff"] / 4, (f"{WL_WIRE_SOURCE.relative_to(REPO).as_posix()} per_row.wl.wl_0 "
                               f"(total {v['total_ff']} fF over 4 cells: ground {v['ground_ff']} + coupling "
                               f"{v['coupling_ff']}; wiring only, device gates excluded)")


# --------------------------------------------------------------------------- #
# deck
# --------------------------------------------------------------------------- #
def device_cards() -> dict[str, str]:
    """Committed cards: ``wr`` is the design write device verbatim; ``n1`` / ``p1`` are the
    design's own NMOS / PMOS cards re-sized to W = 1 um by the cold-corner runner's rule."""
    (wr_m, wr_p), _ = G.design_cell_cards()
    latch = parse_cards(G.LATCH_SPICE)
    pf_m, pf_p = latch["MP1"][1], latch["MP1"][2]
    return {"wr": f"{wr_m} {wr_p}", "n1": V2.device_card(wr_p, wr_m, 1.0), "p1": V2.device_card(pf_p, pf_m, 1.0)}


def _ramp(name: str, i_gate_a: float) -> list[str]:
    return [f"ig_{name} 0 g_{name} pwl(0 {fmt_g6(i_gate_a)} {fmt_g6(T_RAMP_S)} {fmt_g6(i_gate_a)} "
            f"{fmt_g6(T_RAMP_S + T_EDGE_S)} 0)"]


# Gate currents place both rail crossings inside the 10 ns constant-current interval.
I_GATE_A = {"gwr0": 120e-9, "gwr1": 120e-9, "gn1": 300e-9}
RAMPED = tuple(I_GATE_A)


def build_netlist() -> str:
    c = device_cards()
    L = [
        "* rail_cost_probe.spice -- device figures for the boosted write-wordline rail cost (issue #534).",
        "* GENERATED by sim/loaded-column/cold-read/rail-cost/rail_cost.py; do not edit by hand.",
        "* CIRCUIT BODY for `klt sim`: no .control/.end; klt appends the PDK .lib/.temp cards.",
        "*",
        "* Every device is a committed card: the bitcell write device (design/gain_cell_2t.spice, 0.42/0.15 um)",
        "* and the design NMOS / PMOS re-sized to W = 1 um by run_variants.device_card (the cold-corner",
        "* runner's rule, which reproduces the committed card at 0.42 um). Nine independent instances:",
        "*   gwr0  M_WR, drain = source = bulk = 0 ('0' over '0' write: channel forms, gate charge maximal)",
        "*   gwr1  M_WR, source 1.8 V, drain 1.0 V (mid '1'-write bias)",
        "*   gn1   NMOS 1 um, drain = source = bulk = 0 (a driver input gate)",
        "*   n18 / n20   NMOS 1 um on: VGS = VDS = 1.8 V / 2.0 V (2.0 V is OUTSIDE the model-validity range)",
        "*   p18 / p20   PMOS 1 um on: VSG = VSD = 1.8 V / 2.0 V (same flag)",
        "*   kn20 / kp20  NMOS / PMOS 1 um OFF at 2.0 V (current drawn from the high rail, including bulk leakage)",
        "* Gate charge: constant I from t=0, with .ic holding each gate at 0 V in the operating point.",
        "* Q = I * t_cross at 1.8 and 2.0 V, before the ramp current turns off. ASSUMPTION: none of the",
        "* bias values here is a spec value; the 2.0 V bias is the vwl_2p0 variant's write wordline.",
        "",
    ]
    ics: list[str] = []
    for name in RAMPED:
        card = c["wr"] if name != "gn1" else c["n1"]
        if name == "gwr0":
            L += [f"* ---- {name} ----", f"XM_{name} 0 g_{name} 0 0 {card}"]
        elif name == "gwr1":
            L += [f"* ---- {name} ----", "vd_gwr1 d_gwr1 0 dc 1", "vs_gwr1 s_gwr1 0 dc 1.8",
                  f"XM_{name} d_gwr1 g_{name} s_gwr1 0 {card}"]
        else:
            L += [f"* ---- {name} ----", f"XM_{name} 0 g_{name} 0 0 {card}"]
        L += _ramp(name, I_GATE_A[name])
        ics.append(f"v(g_{name})=0")
        L.append("")
    for name, (kind, v) in BIASES.items():
        card = c["n1"] if kind == "nfet" else c["p1"]
        L += [f"* ---- {name}: {kind} 1 um on at {v} V (gate and drain at the rail for the NMOS; source at the rail,",
              f"*      gate and drain at 0 for the PMOS: |VGS| = |VDS| = {v} V) ----"]
        if kind == "nfet":
            L += [f"vd_{name} d_{name} 0 dc {fmt_g6(v)}", f"vg_{name} g_{name} 0 dc {fmt_g6(v)}",
                  f"XM_{name} d_{name} g_{name} 0 0 {card}"]
        else:
            L += [f"vs_{name} s_{name} 0 dc {fmt_g6(v)}", f"XM_{name} 0 0 s_{name} s_{name} {card}"]
        L.append("")
    for name, kind in (("kn20", "nfet"), ("kp20", "pfet")):
        card = c["n1"] if kind == "nfet" else c["p1"]
        L += [f"* ---- {name}: {kind} 1 um off with 2.0 V across drain-source ----"]
        if kind == "nfet":
            L += [f"vd_{name} d_{name} 0 dc {fmt_g6(V_BOOST_V)}", f"XM_{name} d_{name} 0 0 0 {card}"]
        else:
            L += [f"vs_{name} s_{name} 0 dc {fmt_g6(V_BOOST_V)}", f"vg_{name} g_{name} 0 dc {fmt_g6(V_BOOST_V)}",
                  f"XM_{name} 0 g_{name} s_{name} s_{name} {card}"]
        L.append("")
    L += ["* initial conditions (operating point, no uic): the three ramped gates start at 0 V"]
    L += G.ic_lines(ics)
    L.append("")
    return "\n".join(L)


def measurements() -> list[dict]:
    out: list[dict] = []
    for name in RAMPED:
        for tag, lvl in (("t180", V_BASELINE_V), ("t200", V_BOOST_V)):
            out.append({"name": f"{name}_{tag}", "unit": "s", "on_unreached": "null",
                        "spice": f".meas tran {name}_{tag} WHEN v(g_{name})={fmt_g6(lvl)} RISE=1"})
        out.append({"name": f"{name}_vgmax", "unit": "V",
                    "spice": f".meas tran {name}_vgmax MAX v(g_{name}) FROM=0 TO={fmt_g6(T_STOP_S)}"})
    for name, terminal in RAIL_TERMINALS.items():
        # a current, so not `find_at` (which wraps its node in v()): the loaded-column decks' spelling
        out.append({"name": f"{name}_i{terminal}", "unit": "A",
                    "spice": f".meas tran {name}_i{terminal} FIND i(v{terminal}_{name}) AT={fmt_g6(T_SETTLE_S)}"})
    return out


def build_request() -> dict:
    procs = sorted({c for c, _ in CORNERS})
    temps = sorted({t for _, t in CORNERS})
    excl = [{"process": c, "temperature_c": t} for c in procs for t in temps if (c, t) not in CORNERS]
    return klt_request(NETLIST.name, {"process": procs, "temperature_c": temps},
                       f"10p {fmt_g6(T_STOP_S * 1e9)}n 0 50p", measurements(), TIMEOUT_S, exclude=excl)


def cmd_gen(a):
    NETLIST.parent.mkdir(parents=True, exist_ok=True)
    NETLIST.write_text(build_netlist())
    REQUEST.write_text(json.dumps(build_request(), indent=1) + "\n")
    print(f"wrote {NETLIST.relative_to(HERE)} and {REQUEST.name}")


# --------------------------------------------------------------------------- #
# reduction: the device figures per corner
# --------------------------------------------------------------------------- #
def validate_report(report: dict) -> None:
    expected = NETLIST.relative_to(REPO).as_posix()
    net = report.get("netlist") or {}
    if net.get("scope") != "repo" or net.get("path") != expected:
        raise GateError(f"expects netlist {expected}, got {net}")
    digest = sha256_prefixed(NETLIST)
    if ((report.get("provenance") or {}).get("input") or {}).get("content_hash") != digest:
        raise GateError("provenance.input.content_hash does not match the committed deck")
    if (report.get("environment") or {}).get("netlist_sha256") != digest.removeprefix("sha256:"):
        raise GateError("environment.netlist_sha256 does not match the committed deck")
    if report.get("status") != "pass" or report.get("errored") or any(c.get("status") != "pass" for c in report.get("corners") or []):
        raise GateError(f"report status {report.get('status')!r}, {report.get('errored')} errored corners")
    actual = sorted((c.get("process"), c.get("temperature_c")) for c in report.get("corners") or [])
    if actual != sorted(CORNERS):
        raise GateError(f"expects corners {sorted(CORNERS)}, got {actual}")
    env = report["environment"]
    if (env.get("backend") or {}).get("resolved") == "local":
        pdk = report["provenance"].get("pdk") or {}
        if (env.get("engine_host") != "local" or env.get("remote") is not None
                or pdk.get("name") != "sky130A" or pdk.get("version") != f"open_pdks {PDK_OPEN_PDKS_COMMIT}"):
            raise GateError("local simulation requires the pinned sky130A model provenance")
    else:
        problems = worker_pdk_stamp_problems(report)
        if problems:
            raise GateError("; ".join(problems))
    if (report.get("environment") or {}).get("engine_version") != NGSPICE_VERSION_PIN.removeprefix("ngspice-"):
        raise GateError(f"simulator is not {NGSPICE_VERSION_PIN}")


def _q(meas: dict, name: str, crossing: str) -> float | None:
    t = meas.get(f"{name}_{crossing}")
    if t is None:
        return None
    if not 0 < t <= T_RAMP_S:
        raise GateError(f"{name}_{crossing} outside the constant-current ramp: {t}")
    return I_GATE_A[name] * t


def figures(corner: dict) -> dict:
    """The device figures of one corner from its measurements; a missing crossing is a None, kept."""
    meas = measurements_of(corner, strict=True)
    if corner.get("status") != "pass":
        raise GateError(f"corner {corner.get('corner_id')} status {corner.get('status')}")
    out = {"temp_c": corner["temperature_c"], "process": corner["process"]}
    for name in RAMPED:
        out[f"qgate_{name}_0to1p8_c"] = _q(meas, name, "t180")
        out[f"qgate_{name}_0to2p0_c"] = _q(meas, name, "t200")
        out[f"vgmax_{name}_v"] = meas.get(f"{name}_vgmax")
    for name, terminal in RAIL_TERMINALS.items():
        v = meas.get(f"{name}_i{terminal}")
        out[f"i_{name}_a_per_um"] = None if v is None else abs(v)
    return out


def cmd_reduce(a):
    report = load_json(Path(a.report))
    validate_report(report)
    wire_ff, wire_src = wl_wire_ff_per_cell()
    rows = []
    for c in report["corners"]:
        f = figures(c)
        remote = (report.get("environment") or {}).get("remote") or {}
        f.update(run_id=a.run_id, job_id=remote.get("job_id"), instance_type=remote.get("instance_type"),
                 runner_klt_version=remote.get("runner_klt_version") or report["provenance"]["klt_version"],
                 backend=report["environment"]["backend"]["resolved"],
                 pdk_open_pdks_commit=PDK_OPEN_PDKS_COMMIT, ngspice_version=NGSPICE_VERSION_PIN,
                 netlist_sha256=sha256_prefixed(NETLIST).removeprefix("sha256:"))
        rows.append(f)
    a.results_dir.mkdir(parents=True, exist_ok=True)
    path = a.results_dir / f"rail_cost_figures_{a.run_id}.csv"
    out = a.results_dir / f"rail_cost_{a.run_id}.json"
    for result in (path, out):
        if result.exists():
            raise GateError(f"refusing to overwrite {result}")
    summary = estimate(rows, a.run_id, wire_ff, wire_src)
    with path.open("x", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for f in rows:
        print(f"{f['process']}/{f['temp_c']:4d} Qg(wr,0-1.8)={f['qgate_gwr0_0to1p8_c']!s:>14s} Qg(wr,0-2.0)={f['qgate_gwr0_0to2p0_c']!s:>14s} "
              f"Id n18={f['i_n18_a_per_um']!s:>12s} n20={f['i_n20_a_per_um']!s:>12s} p18={f['i_p18_a_per_um']!s:>12s} "
              f"p20={f['i_p20_a_per_um']!s:>12s} leak kn20={f['i_kn20_a_per_um']!s:>11s} kp20={f['i_kp20_a_per_um']!s:>11s}")
    with out.open("x") as fh:
        fh.write(json.dumps(summary, indent=2) + "\n")
    print(path)
    print(out)


# --------------------------------------------------------------------------- #
# the estimate
# --------------------------------------------------------------------------- #
def estimate(rows: list[dict], run_id: str, wire_ff: float, wire_src: str) -> dict:
    """Incremental area and power of the boosted write-wordline path versus the 1.8 V baseline
    driver, from the measured figures and the stated assumptions, in the three parts the issue
    names: the wordline drive, the level shifter and the boosted supply. ``rows``: the
    per-corner figures (figures() output). Use each corner's own charge/current
    ratio for an edge. Size each baseline pull for its slowest measured edge
    and check the same geometry on the boosted rail."""
    by = {(r["process"], r["temp_c"]): r for r in rows}
    if set(by) != set(CORNERS) or len(rows) != len(CORNERS):
        raise GateError("estimate requires one set of figures per probe corner")
    hot = by[("ss", 125)]
    need = ("qgate_gwr0_0to1p8_c", "qgate_gwr0_0to2p0_c", "qgate_gn1_0to1p8_c", "qgate_gn1_0to2p0_c",
            "i_n18_a_per_um", "i_n20_a_per_um", "i_p18_a_per_um", "i_p20_a_per_um",
            "i_kn20_a_per_um", "i_kp20_a_per_um")
    for corner, r in by.items():
        for k in need:
            if r.get(k) is None:
                raise GateError(f"figures missing for the estimate: {corner} {k}")
    n = N_COLS_EXAMPLE
    c_wire_f = wire_ff * 1e-15 * n
    # Smallest full-swing effective gate density of the three measured corners.
    c_mos = min(r["qgate_gn1_0to1p8_c"] for r in rows) / V_BASELINE_V / 0.15
    c_mos_model = 3.9 * 8.8541878128e-12 / TOXE_M / 1e12

    def rail(v: float, q_gate_c: float) -> dict:
        q_total = q_gate_c * n + c_wire_f * v           # the charge the final stage delivers for 0 -> v
        return {"v_wl_v": v, "q_gate_per_cell_c": q_gate_c, "q_gate_total_c": q_gate_c * n,
                "c_wire_total_f": c_wire_f, "q_total_c": q_total, "energy_per_write_j": q_total * v}

    def width(q: float, i_per_um: float) -> float:
        return max(q / T_RISE_S / i_per_um, 0.42)       # never below the design's minimum drawn width

    edges = []
    for r in rows:
        base_q = rail(V_BASELINE_V, r["qgate_gwr0_0to1p8_c"])["q_total_c"]
        boost_q = rail(V_BOOST_V, r["qgate_gwr0_0to2p0_c"])["q_total_c"]
        edges.append({"process": r["process"], "temp_c": r["temp_c"],
                      "baseline_n_pull_um": width(base_q, r["i_n18_a_per_um"]),
                      "baseline_p_pull_um": width(base_q, r["i_p18_a_per_um"]),
                      "boost_n_pull_um": width(boost_q, r["i_n20_a_per_um"]),
                      "boost_p_pull_um": width(boost_q, r["i_p20_a_per_um"])})

    w = {k: max(e[k] for e in edges) for k in ("baseline_n_pull_um", "baseline_p_pull_um")}
    w["total_um"] = w["baseline_n_pull_um"] + w["baseline_p_pull_um"]
    w["width_required_at_each_corner"] = edges
    w["geometry_assumption"] = ("The same final-stage widths are assumed at both rails for all area, energy, "
                                "leakage and pump estimates. Meeting the edge target requires a loaded transient.")
    for polarity in ("n", "p"):
        if max(e[f"boost_{polarity}_pull_um"] for e in edges) > w[f"baseline_{polarity}_pull_um"]:
            raise GateError(f"reused baseline {polarity}-pull fails the constant-current sizing approximation at the boosted rail")
    w["incremental_width_um"] = 0.0

    # Size the baseline pre-stage across the same corners. The measured 1 um
    # NMOS gate charge is a proxy for both polarities of final-stage gate.
    pre_base = {f"{pol}_um": max(width(r["qgate_gn1_0to1p8_c"] * w["total_um"], r[f"i_{pol}18_a_per_um"])
                                 for r in rows) for pol in ("n", "p")}
    # Use the largest measured switched charge (WL plus final-stage input)
    # for reservoir and pump sizing. Compare baseline energy at that same PVT.
    cost = max(rows, key=lambda r: n * r["qgate_gwr0_0to2p0_c"] + w["total_um"] * r["qgate_gn1_0to2p0_c"])
    base = rail(V_BASELINE_V, cost["qgate_gwr0_0to1p8_c"])
    boost = rail(V_BOOST_V, cost["qgate_gwr0_0to2p0_c"])
    q_in_base = cost["qgate_gn1_0to1p8_c"] * w["total_um"]
    shifter = {"devices": 4, "w_per_device_um": SHIFTER_MIN_W_PER_DEVICE_UM,
               "total_um": 4 * SHIFTER_MIN_W_PER_DEVICE_UM,
               "floor_source": "ASSUMPTION (functionality floor of a cross-coupled shifter; not simulated)"}
    q_in_boost = cost["qgate_gn1_0to2p0_c"] * w["total_um"]
    e_base = {"final_stage_j": base["energy_per_write_j"], "prestage_output_j": q_in_base * V_BASELINE_V}
    e_boost = {"final_stage_j": boost["energy_per_write_j"], "shifter_output_j": q_in_boost * V_BOOST_V}
    e_base["total_j"], e_boost["total_j"] = sum(e_base.values()), sum(e_boost.values())
    d_w = shifter["total_um"] - (pre_base["n_um"] + pre_base["p_um"])
    area = {k: d_w * v for k, v in AREA_UM2_PER_UM_W.items()}
    act = {"refresh_only_per_row_hz": 1 / REFRESH_INTERVAL_S,
           "refresh_x10_per_row_hz": 10 / REFRESH_INTERVAL_S, "refresh_x100_per_row_hz": 100 / REFRESH_INTERVAL_S}
    # off-state leakage of the two paths at 125 C (per-um figures measured at 2.0 V; the 1.8 V
    # rail's own off-state figure is not measured, so credit the baseline with the same per-um figure).
    final_leak = w["baseline_n_pull_um"] * hot["i_kn20_a_per_um"] + w["baseline_p_pull_um"] * hot["i_kp20_a_per_um"]
    shifter_leak = 2 * shifter["w_per_device_um"] * (hot["i_kn20_a_per_um"] + hot["i_kp20_a_per_um"])
    pre_leak = pre_base["n_um"] * hot["i_kn20_a_per_um"] + pre_base["p_um"] * hot["i_kp20_a_per_um"]
    boosted_leak_a = final_leak + shifter_leak
    baseline_leak_w = V_BASELINE_V * (pre_leak + final_leak)
    power = {}
    for label, hz in act.items():
        power[label] = {
            "activity_per_row_hz": hz,
            "incremental_switching_w_from_1p8_supply": {
                f"eta_{int(eta * 100)}": (e_boost["total_j"] / eta - e_base["total_j"]) * hz for eta in PUMP_ETA},
            "incremental_leakage_w_from_1p8_supply_at_125c": {
                f"eta_{int(eta * 100)}": V_BOOST_V * boosted_leak_a / eta - baseline_leak_w for eta in PUMP_ETA},
        }

    q_write = boost["q_total_c"] + q_in_boost
    macros = {}
    for n_rows in EXAMPLE_ROWS:
        i_static = n_rows * boosted_leak_a
        # One serialized pulse and up to one pump clock of leakage between replenishments.
        q_res = q_write + i_static / PUMP_CLOCK_HZ
        reservoir = {f"ripple_{int(rip * 1e3)}mv": {"c_f": q_res / rip, "area_um2": q_res / rip / c_mos}
                     for rip in RIPPLE_V}
        pump = {}
        for label, hz in act.items():
            slot = 1 / (n_rows * hz)
            i_switch = q_write * n_rows * hz
            c_fly = (i_switch + i_static) / (PUMP_CLOCK_HZ * PUMP_DROP_V)
            fits = slot >= WRITE_PULSE_S
            area_macro = n_rows * area["compact_2t_cell"] + reservoir["ripple_100mv"]["area_um2"] + c_fly / c_mos
            pump[label] = {"row_slot_s": slot, "write_pulse_fits": fits, "switching_current_a": i_switch,
                           "rail_average_current_a": i_switch + i_static, "flying_cap_f": c_fly,
                           "flying_cap_area_um2": c_fly / c_mos,
                           "incremental_area_um2_per_bit": area_macro / (n_rows * n) if fits else None}
        macros[f"{n_rows}x{n}"] = {"n_rows": n_rows, "rail_static_current_a_at_125c": i_static,
                                  "reservoir": reservoir, "pump": pump}

    return {
        "run_id": run_id, "kind": "boosted-write-wordline-rail-cost-estimate",
        "status": "ESTIMATE (ASSUMPTION-DRIVEN; no driver, shifter or pump circuit simulated)",
        "purpose": "operator finding for issue #534: incremental area and power of the 2.0 V write-wordline path",
        "measured": {"source_csv": f"results/rail_cost_figures_{run_id}.csv",
                     "switched_charge_corner": [cost["process"], cost["temp_c"]],
                     "c_mos_f_per_um2_from_gate_charge": c_mos, "c_ox_f_per_um2_from_model_toxe": c_mos_model,
                     "pdk_open_pdks_commit": PDK_OPEN_PDKS_COMMIT, "ngspice_version": NGSPICE_VERSION_PIN,
                     "model_validity_note": f"the 2.0 V biased figures lie outside the documented 0..{V_MODEL_VALID_MAX_V} V "
                                           "model-validity range (STRESS_LIMIT_INVENTORY.md section 1)"},
        "assumptions": {"n_cols": n, "n_cols_source": "ASSUMPTION: 1024 cells per wordline, gate count and wire length proportional to columns",
                        "wl_wire_ff_per_cell": wire_ff, "wl_wire_source": wire_src,
                        "t_rise_s": T_RISE_S, "t_rise_source": "ASSUMPTION: 10–90% rise and 90–10% fall, 5% of the 20 ns pulse",
                        "sizing_rule": "W = max over measured corners of Q_corner / edge_time / Id_corner_per_um for each pull, floored at 0.42 um. Full-swing Q and full-bias current give a sizing proxy; current falls as the output approaches the rail",
                        "shifter_min_w_per_device_um": SHIFTER_MIN_W_PER_DEVICE_UM,
                        "ripple_v": list(RIPPLE_V), "ripple_source": "ASSUMPTION: allowed droop of the 2.0 V rail during one write",
                        "pump_clock_hz": PUMP_CLOCK_HZ, "pump_drop_v": PUMP_DROP_V,
                        "pump_eta": list(PUMP_ETA), "pump_eta_source": "ASSUMPTION bounds; no boost circuit simulated",
                        "sharing": "one 2.0 V rail, reservoir and pump per macro; one shifter + driver per row; one row written at a time",
                        "refresh_interval_s": REFRESH_INTERVAL_S, "write_pulse_s": WRITE_PULSE_S,
                        "refresh_interval_source": "spec/retention-refresh-budget.md section 7 (one write-back per row per interval)",
                        "area_um2_per_um_w": AREA_UM2_PER_UM_W,
                        "area_source": "this repo's own layouts: the compact 2T cell (spec/density-vs-sram.md) and the "
                                       "sense_latch.gds bbox (146.0262 um^2) over its 12 um of device width",
                        "not_modelled": ["charge-pump / bootstrap circuit and its own device stress", "decoder changes",
                                         "IR drop and routing of the 2.0 V rail", "driver layout parasitics", "mismatch",
                                         "wordline wire beyond the 4x4 array's extracted wl", "a per-row bootstrap alternative"]},
        "rail": {"baseline": base, "boost": boost},
        "wordline_drive": w, "level_shifter_per_row": shifter, "baseline_prestage_width_um": pre_base,
        "incremental_width_um_per_row": d_w,
        "incremental_area_um2_per_row": area,
        "incremental_area_um2_per_bit_at_n_cols": {k: v / n for k, v in area.items()},
        "boosted_supply_per_macro": macros,
        "boosted_rail_charge_per_write_c": q_write,
        "energy_per_write_j": {"baseline": e_base, "boost": e_boost, "increment": e_boost["total_j"] - e_base["total_j"]},
        "power_increment_per_row": power,
        "claims": {"spec_changed": False, "boost_adopted": False, "circuit_simulated": False},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("gen").set_defaults(fn=cmd_gen)
    r = sp.add_parser("reduce")
    r.add_argument("--run-id", required=True)
    r.add_argument("report")
    r.add_argument("--results-dir", type=Path, default=RESULTS, help="output directory for the CSV and estimate")
    r.set_defaults(fn=cmd_reduce)
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (GateError, OSError, ValueError, KeyError) as exc:
        ap.exit(2, f"{a.cmd}: {exc}\n")
    return 0


if __name__ == "__main__":
    main()
