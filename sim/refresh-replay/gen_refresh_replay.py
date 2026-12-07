#!/usr/bin/env python3
"""Generate the RTL-strobe replay deck + `klt sim` request for one run (issue #128).

Stdlib only. Inputs: a golden RTL trace (export_rtl_trace.py). Writes a NEW run directory
``results/<RUN_ID>/`` (refuses to reuse one) holding:

* ``rtl_trace.json``          copy of the golden trace
* ``refresh_replay.spice``    flat circuit body for `klt sim` (same circuit as sim/refresh-op)
* ``request.json``            5 process corners x {27, 125} C, one `tran`, backend batch
* ``waveforms.json``          every converted control waveform, incl. the latch-hold adapter waveform
* ``consistency_check.json``  deck-vs-trace and trace-vs-golden findings per variant
* ``manifest.json``           variants, instances, timing, assumptions and source/tool pins

Variants (same circuit, initial levels, loads, restore criteria; only the control waveform differs):
  baseline_analog  the existing sim/refresh-op sequence at SENSE 10 ns, WWL 20 ns (re-created from its generator)
  rtl_raw          RTL edges converted 1:1 through PIN_MAP (1-cycle sample pulse drives the latch enable)
  rtl_hold         rtl_raw + the explicit latch-hold adapter (enable set at sense_en rise, held to busy fall)
  neg_missing_wb   rtl_hold with the wwl_en/bl_drive edges deleted         (negative control, must fail restore)
  neg_short_wb     rtl_hold with a 0.2 ns write-back pulse                  (negative control, must fail restore)
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "sim" / "refresh-op"))
sys.path.insert(0, str(REPO / "sim" / "sense-stage"))
sys.path.insert(0, str(REPO / "sim"))
from _evidence_common import (  # noqa: E402
    DEFAULT_PDK_VARIANT, PDK_OPEN_PDKS_COMMIT, PROPOSED_RANGE_STATUS, c_sn_provenance_json,
    fmt_g6, load_json, parse_cards, sha256_hex as sha256, write_summary_json,
)
from klt_request import build_request as klt_request, find_at  # noqa: E402
import replay_lib as L  # noqa: E402
import gen_refresh_op as G  # noqa: E402
import gen_sense_stage as S  # noqa: E402

BASE_SENSE_S, BASE_WB_S = 10e-9, 20e-9        # the existing contract-sense / ideal-reference pulse point
PATTERNS = [("op1", v) for v in G.SN1_PRE_V] + [("op0", v) for v in G.SN0_PRE_V]
BASE_VARIANTS = ["baseline_analog", "rtl_raw", "rtl_hold", "neg_missing_wb", "neg_short_wb"]
# Issue #131 controlled release-order experiments. EXPERIMENTAL waveforms, NOT approved overlap-rule changes.
# Each moves ONLY the named release edge(s) of its parent variant (nodes: rwls = read select, en = latch enable);
# ``intended`` is node -> new release time (ns). Enforced by experiment_diff() and by the consistency check.
RWL_LATE_NS = 34.0         # read-select release 2 ns after WWL falls (32 ns) = the baseline offset; coincident with BL release
LATCH_EARLY_NS = 30.0      # latch-enable release 2 ns BEFORE WWL falls
LATCH_LATE_NS = 36.0       # latch-enable release 2 ns after WWL falls / BL-drive release (34 ns)
EXPERIMENTS = {
    "rwl_late_raw":    dict(parent="rtl_raw",  adapter=False, rwl_release=RWL_LATE_NS, latch_release=None,
                            intended={"rwls": RWL_LATE_NS}, what="RWL release 12 -> 34 ns; 1-cycle sample pulse unchanged (no hold)"),
    "rwl_late_hold":   dict(parent="rtl_hold", adapter=True,  rwl_release=RWL_LATE_NS, latch_release=None,
                            intended={"rwls": RWL_LATE_NS}, what="RWL release 12 -> 34 ns; latch-hold adapter unchanged"),
    "latch_early_hold": dict(parent="rtl_hold", adapter=True, rwl_release=None, latch_release=LATCH_EARLY_NS,
                             intended={"en": LATCH_EARLY_NS}, what="latch-enable release 34 -> 30 ns (before WWL fall); RWL unchanged"),
    "latch_late_hold": dict(parent="rtl_hold", adapter=True,  rwl_release=None, latch_release=LATCH_LATE_NS,
                            intended={"en": LATCH_LATE_NS}, what="latch-enable release 34 -> 36 ns (after WWL fall and BL release); RWL unchanged"),
    "combined_hold":   dict(parent="rtl_hold", adapter=True,  rwl_release=RWL_LATE_NS, latch_release=LATCH_LATE_NS,
                            intended={"rwls": RWL_LATE_NS, "en": LATCH_LATE_NS}, what="rwl_late_hold + latch_late_hold composed (both controls, run after the individual ones)"),
}
VARIANTS = BASE_VARIANTS + list(EXPERIMENTS)
NEGATIVE = {"neg_missing_wb": "missing_wb", "neg_short_wb": "short_wb"}
T_MEAS_NS = G.T_MEAS_S * 1e9
SN_DEC_LEAD_NS = 0.1       # decision / pre-read probes this long before the reference WWL rise (as sim/refresh-op)
POST_LAG_NS = 0.2          # "immediately after" an edge: just past the 0.1 ns ramp (#131 probes)
SETTLE_EXTRA_NS = 8.0      # extra late-settle probe, this long after the restore-measurement point (#131)
STROBES = list(L.PIN_MAP)


def baseline_trace() -> dict:
    """The sim/refresh-op sequence for (SENSE 10 ns, WWL 20 ns) as a logical strobe edge list."""
    t = G.times(BASE_SENSE_S, BASE_WB_S)
    ns = {k: round(v * 1e9, 6) for k, v in t.items()}
    e = [L.edge(0, "pre_en", 1), L.edge(G.T_PRE_ON_S * 1e9, "pre_en", 0),
         L.edge(G.T_READ_S * 1e9, "rwl_sel", 1), L.edge(ns["t_rel"], "rwl_sel", 0),
         L.edge(ns["t_en"], "sense_en", 1), L.edge(ns["t_rel"], "sense_en", 0),
         L.edge(ns["t_on"], "wwl_en", 1), L.edge(ns["t_off"], "wwl_en", 0),
         L.edge(ns["t_on"], "bl_drive", 1), L.edge(ns["t_rel"], "bl_drive", 0),
         L.edge(0, "busy", 1), L.edge(ns["t_rel"], "busy", 0)]
    return dict(initial={s: 0 for s in L.SIGNALS}, edges=L.sorted_edges(e))


def variant_traces(golden: dict) -> dict:
    """variant -> dict(trace=<logical strobe trace>, adapter=<None|latch hold waveform>, ...)."""
    out = {"baseline_analog": dict(trace=baseline_trace(), adapter=False),
           "rtl_raw": dict(trace=golden, adapter=False),
           "rtl_hold": dict(trace=golden, adapter=True)}
    for name, kind in NEGATIVE.items():
        out[name] = dict(trace=L.mutate_trace(golden, kind), adapter=True)
    for name, ex in EXPERIMENTS.items():
        tr = golden
        if ex["rwl_release"] is not None:
            tr = L.retime_edge(tr, "rwl_sel", 0, ex["rwl_release"])
        out[name] = dict(trace=tr, adapter=ex["adapter"], latch_release=ex["latch_release"])
    return out


def node_waveforms(trace: dict, adapter: bool, latch_release: float | None = None) -> dict:
    """node -> (initial logical value, edges, invert); the enable node optionally replaced by the adapter."""
    nodes = {}
    for sig, pm in L.PIN_MAP.items():
        nodes[pm["node"]] = (trace["initial"].get(sig, 0), L.trace_signal_edges(trace, sig), pm["invert"])
    if adapter:
        ad = L.latch_hold_adapter(trace, latch_release)
        nodes[L.ADAPTER_NODE] = (ad["initial"], ad["edges"], False)
    return nodes


def node_pwl(nodes: dict) -> dict:
    return {n: L.edges_to_pwl(init, edges, inv) for n, (init, edges, inv) in nodes.items()}


def experiment_diff(name: str, node_maps: dict) -> dict:
    """Prove an experiment changed only its intended release edge(s) relative to its parent variant
    (node-level PWL source edges, so the latch-hold adapter waveform is covered)."""
    ex = EXPERIMENTS[name]
    diffs = L.diff_node_waveforms(node_maps[ex["parent"]], node_maps[name])
    got = {d["node"]: d.get("to_ns") for d in diffs if d["kind"] == "shifted"}
    only_shifts = all(d["kind"] == "shifted" for d in diffs)
    ok = only_shifts and got == ex["intended"] and len(diffs) == len(ex["intended"])
    return dict(parent=ex["parent"], intended=ex["intended"], observed=diffs, only_intended_edges=ok)


def timing(trace: dict, golden: dict, nodes: dict) -> dict:
    """Probe times (ns). The decision / pre-read probes use the GOLDEN WWL rise so the negative controls
    (which delete or shorten the write-back) are still probed at the instant the write would start."""
    wr = [t for t, v in L.trace_signal_edges(trace, "wwl_en") if v == 1]
    wf = [t for t, v in L.trace_signal_edges(trace, "wwl_en") if v == 0]
    gwr = [t for t, v in L.trace_signal_edges(golden, "wwl_en") if v == 1]
    ref_rise = (wr or gwr)[0]
    ctl_last = max((t for _, edges, _ in nodes.values() for t, _ in edges), default=0.0)
    rwl_rel = [t for t, v in L.trace_signal_edges(trace, "rwl_sel") if v == 0]
    en_edges = nodes["en"][1]
    latch_rel = max(t for t, v in en_edges if v == 0) if any(v == 0 for _, v in en_edges) else None
    wfp = (wf[0] if wf else ref_rise + 1.0)
    return dict(t_rwl_release_ns=rwl_rel[-1] if rwl_rel else None, t_latch_release_ns=latch_rel,
                t_after_wwl_fall_ns=round(wfp + POST_LAG_NS, 6),
                t_before_rwl_rel_ns=round(rwl_rel[-1] - SN_DEC_LEAD_NS, 6) if rwl_rel else None,
                t_after_rwl_rel_ns=round(rwl_rel[-1] + POST_LAG_NS, 6) if rwl_rel else None,
                t_settle_ns=round(ctl_last + T_MEAS_NS + SETTLE_EXTRA_NS, 6),
                t_dec_ns=round(ref_rise - SN_DEC_LEAD_NS, 6), t_wwl_rise_ns=wr[0] if wr else None,
                t_wwl_fall_ns=wf[0] if wf else None, t_release_ns=ctl_last, t_meas_ns=round(ctl_last + T_MEAS_NS, 6),
                t_wbl_probe_ns=round((wf[0] if wf else ref_rise + 1.0) - SN_DEC_LEAD_NS, 6))


def inst_name(kind: str, sn: float, variant: str) -> str:
    return f"{kind}_{S.sn_mv_tag(sn)}_{variant}"


def build_instances(golden: dict) -> list[dict]:
    vt = variant_traces(golden)
    insts = []
    for variant in VARIANTS:
        tr, ad = vt[variant]["trace"], vt[variant]["adapter"]
        nodes = node_waveforms(tr, ad, vt[variant].get("latch_release"))
        tm = timing(tr, golden, nodes)
        for kind, sn in PATTERNS:
            insts.append(dict(name=inst_name(kind, sn, variant), kind=kind, sn=sn, variant=variant, trace=tr,
                              adapter=ad, nodes=nodes, **tm))
    # in-deck reference write: SN from 0 V, ideal 1.8 V WBL, 20 ns WWL (as sim/refresh-op `refw`)
    bt = baseline_trace()
    nodes = node_waveforms(bt, False)
    tm = timing(bt, golden, nodes)
    insts.append(dict(name="refw", kind="ref", sn=0.0, variant="reference_write", trace=bt, adapter=False,
                      nodes=nodes, **tm))
    return insts


def src_line(prefix: str, node: str, name: str, pts) -> str:
    return f"{prefix}_{name} {node}_{name} 0 {L.pwl_text(pts)}"


def build_netlist(c_sn_f: float, insts: list[dict]) -> str:
    (wr_m, wr_p), (rd_m, rd_p) = S.design_cell_cards()
    latch = parse_cards(REPO / "design" / "sense_latch.spice")
    Ln: list[str] = []
    a = Ln.append
    a("* refresh_replay.spice -- RTL-strobe replay of one REFRESH op in the refresh-op circuit, issue #128")
    a("* GENERATED by gen_refresh_replay.py; do not edit by hand.")
    a("*")
    a("* PROPOSED/UNRATIFIED SCOPE: 27 C and 125 C, tt/ss/ff/sf/fs global corners, 1.8 V, no mismatch.")
    a("* Circuit body identical to sim/refresh-op/refresh_op.spice (ideal drivers, 100 ohm switches,")
    a("* C_RBL = C_WBL = 10 fF assumed, 4-row column, ref = VRBL - 100 mV, same latch); ONLY the control")
    a("* PWL sources differ. Sources per instance: ctl<-pre_en, rwls<-rwl_sel (inverted), en/enb<-sense_en")
    a("* (or the latch-hold adapter waveform), wwl<-wwl_en, wbc<-bl_drive. Instance suffix = variant.")
    a("")
    a(f".param VDD   = {fmt_g6(G.VDD_V)}")
    a(f".param VRBL  = {fmt_g6(G.VRBL_V)}   $ ASSUMPTION (contract)")
    a(f".param C_RBL = {fmt_g6(S.C_RBL_F)}   $ ASSUMPTION (contract; not extracted)")
    a(f".param C_WBL = {fmt_g6(G.C_WBL_F)}   $ ASSUMPTION (not extracted)")
    a(f".param C_SN  = {fmt_g6(c_sn_f)}   $ extracted-from-netlist (layout/gain_cell_2t.extract.parasitics.json)")
    a("")
    a("* ---- shared static drivers (ideal) ----")
    a("vdd   vdd 0 dc {VDD}")
    a("vrwld rwl_des 0 dc {VDD}")
    a("vwwld wwl_des 0 dc 0")
    a("vpre  prea 0 dc {VRBL}")
    a(f"vref  pref 0 dc {fmt_g6(G.VRBL_V - G.DREF_V)}   $ reference = VRBL - {fmt_g6(G.DREF_V)} (ASSUMPTION)")
    a(".model swpre sw(vt=0.9 vh=0.1 ron=100 roff=1e12)")
    a(f".model swwbl sw(vt=0.9 vh=0.1 ron={G.R_WBL_SW} roff=1e12)")
    a("")
    ics: list[str] = []
    for i, p in enumerate(insts):
        n = p["name"]
        rb, rf, wb = f"rbl_{n}", f"ref_{n}", f"wbl_{n}"
        a(f"* ---- instance {i}: {n} (variant {p['variant']}; probe dec {p['t_dec_ns']:.4g} ns, release {p['t_release_ns']:.4g} ns, meas {p['t_meas_ns']:.4g} ns) ----")
        pw = node_pwl(p["nodes"])
        a(src_line("vctl", "ctl", n, pw["ctl"]))
        a(src_line("vrs", "rwls", n, pw["rwls"]))
        a(src_line("ven", "en", n, pw["en"]))
        a(src_line("venb", "enb", n, L.complement_pts(pw["en"])))
        a(src_line("vww", "wwl", n, pw["wwl"]))
        a(src_line("vwc", "wbc", n, pw["wbc"]))
        if p["kind"] == "ref":
            a("* reference write: ideal 1.8 V WBL; rbl/ref/latch idle (no read)")
            a(f"vwbr_{n} {wb} 0 dc {{VDD}}")
            ics.append(f"v({wb})={fmt_g6(G.VDD_V)}")
        else:
            ics.append(f"v({wb})=0")
            a(f"swb_{n} {rf} {wb} wbc_{n} 0 swwbl")
        a(f"cwbl_{n} {wb} 0 {{C_WBL}}")
        a(f"spa_{n} prea {rb} ctl_{n} 0 swpre")
        a(f"spr_{n} pref {rf} ctl_{n} 0 swpre")
        a(f"crbl_{n} {rb} 0 {{C_RBL}}")
        a(f"cref_{n} {rf} 0 {{C_RBL}}   $ ASSUMPTION: ideal matched dummy load")
        ics.append(f"v({rb})={fmt_g6(G.VDD_V)}")
        ics.append(f"v({rf})=0")
        S.emit_column_cells(a, ics, n, rb, wb, (wr_m, wr_p), (rd_m, rd_p), rwl=(f"rwls_{n}", "rwl_des"),
                            wwl=(f"wwl_{n}", "wwl_des"), sn_ic=lambda _r: p["sn"], n_rows=G.N_ROWS)
        S.emit_sense_latch(a, ics, n, rb, rf, latch, en=f"en_{n}", enb=f"enb_{n}", bdabs=False)
        a("")
    a("* initial conditions (tran uic)")
    Ln += S.ic_lines(ics)
    a("")
    return "\n".join(Ln)


def t_stop_ns(insts) -> float:
    return max(p["t_settle_ns"] for p in insts) + 1.0


def build_request(insts: list[dict], *, netlist="refresh_replay.spice", extra_meas=None, stop_ns=None) -> dict:
    meas = []
    for p in insts:
        n = p["name"]
        sn0 = f"sn_{n}_0"
        meas += [
            find_at(f"snend_{n}", sn0, f"{p['t_meas_ns']:.6g}n"),
            find_at(f"snrd_{n}", sn0, f"{p['t_dec_ns']:.6g}n"),
            find_at(f"dec_{n}", f"d_{n}", f"{p['t_dec_ns']:.6g}n"),
            find_at(f"wblp_{n}", f"wbl_{n}", f"{p['t_wbl_probe_ns']:.6g}n"),
            find_at(f"snwf_{n}", sn0, f"{p['t_wbl_probe_ns']:.6g}n"),
            # issue #131: SN just after WWL falls, around the RWL release, WBL / latch state after WWL falls, late settle
            find_at(f"snwa_{n}", sn0, f"{p['t_after_wwl_fall_ns']:.6g}n"),
            find_at(f"wbla_{n}", f"wbl_{n}", f"{p['t_after_wwl_fall_ns']:.6g}n"),
            find_at(f"dla_{n}", f"d_{n}", f"{p['t_after_wwl_fall_ns']:.6g}n"),
            find_at(f"snrb_{n}", sn0, f"{p['t_before_rwl_rel_ns']:.6g}n"),
            find_at(f"snra_{n}", sn0, f"{p['t_after_rwl_rel_ns']:.6g}n"),
            find_at(f"snset_{n}", sn0, f"{p['t_settle_ns']:.6g}n"),
            find_at(f"dend_{n}", f"d_{n}", f"{p['t_meas_ns']:.6g}n"),
        ]
    if extra_meas is not None:
        for p in insts:
            if p["kind"] != "ref":
                meas.extend(extra_meas(p))
    if stop_ns is None:
        stop_ns = t_stop_ns(insts)
    return klt_request(netlist, {"process": G.PROCESS_CORNERS, "temperature_c": G.TEMPS_C},
                       f"10p {stop_ns:.6g}n 0 50p uic", meas, 1800)


def edges_match(init_a, edges_a, init_b, edges_b, *, sort=False) -> bool:
    if init_a != init_b or len(edges_a) != len(edges_b):
        return False
    if sort:
        edges_a, edges_b = sorted(edges_a), sorted(edges_b)
    return all(va == vb and abs(ta - tb) <= L.TIME_TOL_NS for (ta, va), (tb, vb) in zip(edges_a, edges_b))


def verify_deck(deck: str, insts: list[dict], golden: dict) -> dict:
    """Parse the generated deck back and compare with the variant traces and the golden RTL trace."""
    srcs = {}
    src_rx = re.compile(r"(" + "|".join(p[:-1] for p in L.SRC_PREFIXES) + r")_(\S+)\s+\S+\s+0\s+(pwl\(.*\))")
    for ln in deck.splitlines():
        m = src_rx.match(ln)
        if m:
            srcs[(m.group(1), m.group(2))] = m.group(3)
    node_src = {node: pre[:-1] for pre, node in L.SRC_NODE_MAP.items()}
    res = {}
    for p in insts:
        name = p["name"]
        findings = []
        for sig, pm in L.PIN_MAP.items():
            node = pm["node"]
            exp_init, exp_edges, inv = p["nodes"][node]
            try:
                g_init, g_edges = L.pwl_to_edges(srcs[(node_src[node], name)], inv)
            except (KeyError, ValueError) as ex:
                findings.append(dict(kind="deck_unparsable", node=node, detail=str(ex)))
                continue
            exp_init, exp_edges = L.absorb_t0(exp_init, exp_edges)
            expt = dict(initial={sig: exp_init}, edges=[L.edge(t, sig, v) for t, v in exp_edges])
            got = dict(initial={sig: g_init}, edges=[L.edge(t, sig, v) for t, v in g_edges])
            for f in L.check_trace_consistency(expt, got, [sig]):
                findings.append(dict(f, node=node, check="deck_vs_variant_trace"))
        # complement of the enable
        try:
            ei, ee = L.pwl_to_edges(srcs[("ven", name)], False)
            ci, ce = L.pwl_to_edges(srcs[("venb", name)], True)
            if ei != ci or ee != ce:
                findings.append(dict(kind="enb_not_complement", node="enb"))
        except (KeyError, ValueError) as ex:
            findings.append(dict(kind="deck_unparsable", node="enb", detail=str(ex)))
        # trace vs golden RTL (strobes only); baseline is compared against itself (no RTL golden)
        if p["variant"] in ("baseline_analog", "reference_write"):
            tv = []
        else:
            tv = L.check_trace_consistency(golden, p["trace"])
        res[name] = dict(variant=p["variant"], deck_matches_trace=not findings, deck_findings=findings,
                         trace_matches_golden_rtl=not tv, trace_findings=tv)
        if p["variant"] in EXPERIMENTS:
            maps = {v: next(i for i in insts if i["variant"] == v and i["kind"] == p["kind"] and i["sn"] == p["sn"])["nodes"]
                    for v in (EXPERIMENTS[p["variant"]]["parent"], p["variant"])}
            res[name]["experiment_diff"] = experiment_diff(p["variant"], maps)
    return res


def merge_control_checks(check, deck, controls, golden, *, include_experiment_diff=False):
    for name, control in verify_deck(deck, controls, golden).items():
        check[name].update(deck_matches_trace=control["deck_matches_trace"],
                           trace_matches_golden_rtl=control["trace_matches_golden_rtl"])
        if include_experiment_diff:
            check[name]["experiment_diff"] = control.get("experiment_diff")


def git(*a) -> str:
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True).stdout.strip()


def pins(golden: dict, extra_files=()) -> dict:
    files = ["digital/phase-control/phase_seq.v", "digital/phase-control/tb_trace_export.v",
             "sim/refresh-replay/replay_lib.py", "sim/refresh-replay/gen_refresh_replay.py",
             "sim/refresh-replay/export_rtl_trace.py", "sim/refresh-replay/analyze_refresh_replay.py", "sim/refresh-op/gen_refresh_op.py",
             "sim/sense-stage/gen_sense_stage.py", "design/gain_cell_2t.spice",
             "layout/gain_cell_2t.extract.parasitics.json"]
    try:
        klt = subprocess.run(["klt", "--version"], capture_output=True, text=True).stdout.strip()
    except OSError:
        klt = "unknown"
    hashes = {f: sha256(REPO / f) for f in files if (REPO / f).exists()}
    for f in extra_files:
        if f not in hashes:
            path = REPO / f
            hashes[f] = sha256(path) if path.exists() else None
    return dict(git_head=git("rev-parse", "HEAD"), source_tree_dirty=bool(git("status", "--porcelain", "--", "sim", "digital")),
                source_sha256=hashes, rtl_trace_pins=golden.get("pins"), klt_client=klt, pdk_variant=DEFAULT_PDK_VARIANT,
                pdk_open_pdks_commit=PDK_OPEN_PDKS_COMMIT, pdk_pin_doc="docs/pdk-pin.md")


def open_gen_run(argv, *, description, default_results_dir, only_help=None):
    """Load inputs for a new run, or return None if its directory already exists."""
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("trace", type=Path, help="golden RTL trace JSON (export_rtl_trace.py)")
    ap.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    ap.add_argument("--results-dir", type=Path, default=default_results_dir)
    if only_help is not None:
        ap.add_argument("--only", help=only_help)
    a = ap.parse_args(argv)
    run_dir = a.results_dir / a.run_id
    if run_dir.exists():
        print(f"refusing to reuse existing run directory {run_dir}", file=sys.stderr)
        return None
    golden = load_json(a.trace)
    c_sn_ff, prov = S.load_extracted_c_sn(S.EXTRACT_JSON, "sn")
    return a, run_dir, golden, c_sn_ff, prov


def write_run_files(run_dir, *, golden, deck, req, check, waveforms=None):
    run_dir.mkdir(parents=True)
    deck_path = run_dir / req["netlist"]
    request_path = run_dir / "request.json"
    write_summary_json(run_dir / "rtl_trace.json", golden)
    deck_path.write_text(deck)
    write_summary_json(request_path, req)
    if waveforms is not None:
        write_summary_json(run_dir / "waveforms.json", waveforms)
    write_summary_json(run_dir / "consistency_check.json", check)
    return sha256(deck_path), sha256(request_path)


def main(argv=None) -> int:
    opened = open_gen_run(argv, description=__doc__.split("\n")[0], default_results_dir=HERE / "results")
    if opened is None:
        return 2
    a, run_dir, golden, c_sn_ff, prov = opened
    insts = build_instances(golden)
    deck = build_netlist(c_sn_ff * 1e-15, insts)
    req = build_request(insts)
    check = verify_deck(deck, insts, golden)
    wf = {}
    for v in VARIANTS + ["reference_write"]:
        p = next(i for i in insts if i["variant"] == v)
        wf[v] = {"pin_map": {s: L.PIN_MAP[s] for s in STROBES} | {"latch_en_held": dict(node="en", adapter="set at sense_en rise, cleared at busy fall (explicit adapter)")},
                 "adapter_applied": p["adapter"],
                 "pwl_points_ns_level": {n: [[t, lv] for t, lv in pts] for n, pts in node_pwl(p["nodes"]).items()},
                 "strobe_edges": {n: [[t, val] for t, val in ed] for n, (_, ed, _) in p["nodes"].items()}}
    deck_hash, request_hash = write_run_files(run_dir, golden=golden, deck=deck, req=req, check=check, waveforms=wf)
    man = dict(
        run_id=a.run_id, status=PROPOSED_RANGE_STATUS, issue=131,
        experiments=EXPERIMENTS, deck_sha256=deck_hash, request_sha256=request_hash,
        variants=VARIANTS, negative_controls=NEGATIVE, patterns=[dict(kind=k, sn_v=v) for k, v in PATTERNS],
        instances=[dict(name=p["name"], kind=p["kind"], sn_v=p["sn"], variant=p["variant"],
                        t_dec_ns=p["t_dec_ns"], t_wwl_rise_ns=p["t_wwl_rise_ns"], t_wwl_fall_ns=p["t_wwl_fall_ns"],
                        t_release_ns=p["t_release_ns"], t_meas_ns=p["t_meas_ns"],
                        t_rwl_release_ns=p["t_rwl_release_ns"], t_latch_release_ns=p["t_latch_release_ns"],
                        digital=L.digital_duration(p["trace"]) if p["variant"] not in ("baseline_analog", "reference_write") else None)
                   for p in insts],
        assumptions=dict(
            cycle_ns=1.0, t_edge_ns=L.T_EDGE_NS, vdd_v=L.VDD_V, launch_adapter_latency_ns=0.0,
            latch_hold_adapter="enable set at sense_en rise, cleared at busy fall; no delay; RWL is NOT held (RTL timing)",
            t_meas_after_release_ns=T_MEAS_NS, decision_probe_lead_ns=SN_DEC_LEAD_NS,
            baseline=dict(sense_ns=BASE_SENSE_S * 1e9, wwl_ns=BASE_WB_S * 1e9, from_="sim/refresh-op generator constants"),
            c_rbl_f=S.C_RBL_F, c_wbl_f=G.C_WBL_F, c_sn_ff=c_sn_ff, c_sn_provenance=c_sn_provenance_json(prov),
            budget_cycles_provisional=34, shared_circuit="sim/refresh-op circuit body (ideal drivers; column driver is #114/#117)"),
        pins=pins(golden))
    write_summary_json(run_dir / "manifest.json", man)
    bad = [n for n, c in check.items() if not c["deck_matches_trace"]]
    print(f"wrote {run_dir} ({len(insts)} instances); deck-vs-trace mismatches: {bad or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
