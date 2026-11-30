#!/usr/bin/env python3
"""Pure helpers for the RTL-strobe replay experiment (issue #128). Stdlib only.

* trace model: ``{"initial": {sig: 0|1}, "edges": [{"t_ns", "signal", "value"}, ...]}``
* PIN_MAP: the explicit logical-strobe -> SPICE-source mapping (polarity, levels, role)
* edges_to_pwl(): deterministic edge -> PWL conversion (no implicit stretching or holding)
* latch_hold_adapter(): the EXPLICIT adapter that stretches the digital sample pulse into an
  analog latch-enable window (its own recorded waveform; never done inside the converter)
* pwl_to_edges() + check_trace_consistency(): reverse-parse a generated deck source / compare edge
  lists so omitted, reordered or shifted control edges are caught
* mutations (negative controls): drop or shorten the write-back strobes
* failure_reason(): the single source of the committed failure-verdict vocabulary shared by the two
  refresh-replay analyzers (analyze_init_control's ``outcome`` field, analyze_rwl_driver_sweep's ``failure_reason``)
* inst_lines() / ic_tokens() / split_inst_lines() + SRC_PREFIXES / SRC_NODE_MAP: deck-instance parsing of the
  declared-change-only verifiers (gen_init_control, gen_rwl_driver_sweep)
* pattern_key(), compare_prior_results() and open_run() / write_points_csv() / write_summary_json(): the per-pattern
  key, the prior-run reproduction comparison and the run-directory I/O shared by the three analyzers (issue #459)

Conventions (ASSUMPTIONS, declared): one cycle = 1 ns; an edge at time T starts a TEDGE (0.1 ns) linear
ramp at T (same convention as sim/refresh-op, so the baseline is matched); edges at exactly t = 0 set the
initial PWL value (no ramp).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

# VDD_V comes from _evidence_common (the canonical PROPOSED supply, issue
# #294's consolidation of the #37 pattern). This module is itself the
# library its gen_/analyze_ drivers import after doing their own path
# setup, so it resolves sim/ on sys.path here rather than assuming the
# importer did it (test_*.py put only this directory on the path).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _evidence_common import VDD_V, load_json  # noqa: E402

T_EDGE_NS = 0.1
SIGNALS = ["pre_en", "rwl_sel", "sense_en", "wwl_en", "bl_drive", "busy", "done"]
TIME_TOL_NS = 1e-6

# logical strobe -> deck source. role text is documentation; `invert` is the pin polarity.
# bl_drive/wbc: the existing circuit has no separate column driver (that is #114/#117); the only
# write-bitline drive is the latch complement node `ref` connected to WBL through the 100 ohm switch,
# so bl_drive closes that switch. rwl is active-LOW at the pin (read select pulls the source to 0 V).
PIN_MAP = {
    "pre_en":   dict(node="ctl",  invert=False, role="precharge switch control (closed = high)"),
    "rwl_sel":  dict(node="rwls", invert=True,  role="read wordline source, selected row; asserted = 0 V (active-low at the pin)"),
    "sense_en": dict(node="en",   invert=False, role="latch enable (n-footer); enb is its exact complement"),
    "wwl_en":   dict(node="wwl",  invert=False, role="write wordline, selected row (active-high)"),
    "bl_drive": dict(node="wbc",  invert=False, role="WBL connect switch control: latch complement node ref -> WBL (closed = high)"),
}
ADAPTER_NODE = "en"      # the node the latch-hold adapter replaces
COMPLEMENT = {"en": "enb"}


def edge(t: float, sig: str, val: int) -> dict:
    return dict(t_ns=round(float(t), 6), signal=sig, value=int(val))


def sorted_edges(edges: list[dict]) -> list[dict]:
    order = {s: i for i, s in enumerate(SIGNALS)}
    return sorted(edges, key=lambda e: (e["t_ns"], order.get(e["signal"], 99), e["value"]))


def parse_vvp_output(text: str) -> dict:
    meta, init, edges, glitches, end = {}, {}, [], None, None
    for ln in text.splitlines():
        f = ln.split()
        if not f:
            continue
        if f[0] == "TRACE_META":
            meta[f[1]] = int(f[2])
        elif f[0] == "TRACE_INIT":
            init[f[1]] = int(f[2])
        elif f[0] == "TRACE_EDGE":
            edges.append(edge(float(f[1]), f[2], int(f[3])))
        elif f[0] == "TRACE_GLITCHES":
            glitches = int(f[1])
        elif f[0] == "TRACE_END":
            end = float(f[1])
    if not edges or end is None:
        raise ValueError("no TRACE_EDGE / TRACE_END lines in simulator output")
    return dict(initial=init, edges=sorted_edges(edges), meta=meta, delta_glitches_not_exported=glitches, end_ns=end)


def trace_signal_edges(trace: dict, sig: str) -> list[tuple[float, int]]:
    return [(e["t_ns"], e["value"]) for e in sorted_edges(trace["edges"]) if e["signal"] == sig]


def level(sig_node: str, val: int, invert: bool) -> str:
    on = (not val) if invert else bool(val)
    return "{VDD}" if on else "0"


def edges_to_pwl(init: int, edges: list[tuple[float, int]], invert: bool,
                 t_edge_ns: float | None = None) -> list[tuple[float, str]]:
    """Deterministic edge list -> PWL points ``[(t_ns, level), ...]`` (levels are '0' or '{VDD}').

    Value at t=0 is the value after all edges at t<=0. Each later edge at T adds (T, old) and
    (T+TEDGE, new). Edges closer than TEDGE, a repeated value, or a negative time raise ValueError.
    ``t_edge_ns`` (issue #134 driver sweep only; default T_EDGE_NS = unchanged behaviour) replaces TEDGE for this source.
    """
    te = T_EDGE_NS if t_edge_ns is None else float(t_edge_ns)
    val = init
    pts: list[tuple[float, str]] = []
    later = []
    for t, v in edges:
        if t < -TIME_TOL_NS:
            raise ValueError(f"negative edge time {t}")
        if t <= TIME_TOL_NS:
            val = v
        else:
            later.append((t, v))
    pts.append((0.0, level("", val, invert)))
    last_t = 0.0
    ramped = False
    for t, v in later:
        if v == val:
            raise ValueError(f"edge at {t} ns repeats value {v}")
        if t < last_t + (te if ramped else T_EDGE_NS) - TIME_TOL_NS:
            raise ValueError(f"edge at {t} ns closer than TEDGE to previous point {last_t}")
        pts.append((t, level("", val, invert)))
        pts.append((round(t + te, 6), level("", v, invert)))
        last_t = round(t + te, 6)
        ramped = True
        val = v
    return pts


def absorb_t0(init: int, edges: list[tuple[float, int]]) -> tuple[int, list[tuple[float, int]]]:
    """Apply the converter's t = 0 convention to a logical waveform: edges at t<=0 set the initial value."""
    val, rest = init, []
    for t, v in edges:
        if t <= TIME_TOL_NS:
            val = v
        else:
            rest.append((t, v))
    return val, rest


def pwl_text(pts: list[tuple[float, str]]) -> str:
    return "pwl(" + " ".join(f"{t * 1e-9:.4e} {lv}" for t, lv in pts) + ")"


def complement_pts(pts: list[tuple[float, str]]) -> list[tuple[float, str]]:
    return [(t, "0" if lv == "{VDD}" else "{VDD}") for t, lv in pts]


def pwl_to_edges(text: str, invert: bool, t_edge_ns: float | None = None) -> tuple[int, list[tuple[float, int]]]:
    """Reverse of edges_to_pwl for a deck ``pwl(...)`` string -> (initial logical value, edges)."""
    te = T_EDGE_NS if t_edge_ns is None else float(t_edge_ns)
    m = re.search(r"pwl\((.*)\)", text)
    if not m:
        raise ValueError("no pwl() in source")
    tok = m.group(1).split()
    if len(tok) % 2:
        raise ValueError("odd pwl token count")
    pts = [(float(tok[i]) * 1e9, 1 if tok[i + 1] == "{VDD}" else 0 if tok[i + 1] == "0" else None) for i in range(0, len(tok), 2)]
    if any(p[1] is None for p in pts):
        raise ValueError("pwl level is neither 0 nor {VDD}")
    logical = [(t, (1 - v) if invert else v) for t, v in pts]
    init = logical[0][1]
    out = []
    i = 1
    while i < len(logical):
        # a transition is (T, old) then (T+TEDGE, new)
        t0, v0 = logical[i]
        if i + 1 >= len(logical) or abs(logical[i + 1][0] - t0 - te) > 1e-4 or logical[i + 1][1] == v0:
            raise ValueError(f"malformed ramp at {t0} ns")
        out.append((round(t0, 6), logical[i + 1][1]))
        i += 2
    return init, out


def latch_hold_adapter(trace: dict, release_ns: float | None = None) -> dict:
    """EXPLICIT adapter: latch enable = set at the sense_en rising edge, held until busy falls.

    Recorded as its own waveform (``latch_en_held``). The digital sample pulse is 1 cycle; the analog
    sequence of sim/refresh-op holds the enable until after WWL falls (+ guard). Holding to the falling
    edge of ``busy`` is the only choice that does not depend on the write strobes, so the negative
    controls keep a defined release. Adds no delay (0 ns launch/adapter latency, ASSUMPTION).
    """
    rises = [t for t, v in trace_signal_edges(trace, "sense_en") if v == 1]
    busy_fall = [t for t, v in trace_signal_edges(trace, "busy") if v == 0]
    if not rises or not busy_fall:
        raise ValueError("trace lacks sense_en rise or busy fall; cannot apply the latch-hold adapter")
    rel = busy_fall[-1] if release_ns is None else release_ns   # release_ns: experimental #131 override only
    return dict(initial=0, edges=[(rises[0], 1), (rel, 0)])


def retime_edge(trace: dict, signal: str, value: int, new_t_ns: float) -> dict:
    """Experiment helper (#131): move exactly ONE edge (the single ``signal`` edge to ``value``) to ``new_t_ns``.

    Raises unless that edge is unique, so a retiming can never silently touch another edge. All other
    edges, initial levels and signals are copied unchanged.
    """
    hits = [i for i, e in enumerate(trace["edges"]) if e["signal"] == signal and e["value"] == value]
    if len(hits) != 1:
        raise ValueError(f"expected exactly one {signal}->{value} edge, found {len(hits)}")
    edges = [dict(e) for e in trace["edges"]]
    edges[hits[0]]["t_ns"] = round(new_t_ns, 6)
    return dict(trace, edges=sorted_edges(edges))


def diff_node_waveforms(a: dict, b: dict) -> list[dict]:
    """Per-node edge/initial differences between two ``node -> (init, edges, invert)`` maps (b relative to a).
    Used to prove an experiment changed only its intended release edge(s)."""
    out = []
    for node in sorted(set(a) | set(b)):
        if node not in a or node not in b:
            out.append(dict(node=node, kind="node_missing"))
            continue
        (ia, ea, va), (ib, eb, vb) = a[node], b[node]
        if va != vb or ia != ib:
            out.append(dict(node=node, kind="initial_or_polarity"))
        for i in range(max(len(ea), len(eb))):
            x = ea[i] if i < len(ea) else None
            y = eb[i] if i < len(eb) else None
            if x is None or y is None or x[1] != y[1]:
                out.append(dict(node=node, kind="edge_added_removed_or_value", index=i, a=x, b=y))
            elif abs(x[0] - y[0]) > TIME_TOL_NS:
                out.append(dict(node=node, kind="shifted", index=i, from_ns=x[0], to_ns=y[0], value=x[1]))
    return out


def mutate_trace(trace: dict, kind: str) -> dict:
    """Negative-control mutations of an RTL trace (never applied to the golden trace)."""
    edges = [dict(e) for e in trace["edges"]]
    if kind == "missing_wb":
        edges = [e for e in edges if e["signal"] not in ("wwl_en", "bl_drive")]
    elif kind == "short_wb":   # WWL and BL drive collapse to a 0.2 ns pulse, same start
        for sig in ("wwl_en", "bl_drive"):
            rise = [e for e in edges if e["signal"] == sig and e["value"] == 1]
            fall = [e for e in edges if e["signal"] == sig and e["value"] == 0]
            if rise and fall:
                fall[0]["t_ns"] = round(rise[0]["t_ns"] + 0.2, 6)
    elif kind == "shift_wwl":  # shifted control edge (used by the consistency-check tests)
        for e in edges:
            if e["signal"] == "wwl_en":
                e["t_ns"] = round(e["t_ns"] + 1.0, 6)
    elif kind == "reorder":    # WWL rises before RWL falls
        for e in edges:
            if e["signal"] == "wwl_en" and e["value"] == 1:
                e["t_ns"] = round(e["t_ns"] - 1.0, 6)
    else:
        raise ValueError(kind)
    return dict(trace, edges=sorted_edges(edges))


def check_trace_consistency(golden: dict, other: dict, signals: list[str] | None = None) -> list[dict]:
    """Compare two traces; return findings (empty = identical). Kinds: omitted, extra, shifted,
    value_mismatch, reordered, initial_mismatch."""
    sigs = signals or SIGNALS
    out = []
    for s in sigs:
        if golden["initial"].get(s, 0) != other["initial"].get(s, 0):
            out.append(dict(kind="initial_mismatch", signal=s))
        g, o = trace_signal_edges(golden, s), trace_signal_edges(other, s)
        for i in range(max(len(g), len(o))):
            if i >= len(o):
                out.append(dict(kind="omitted", signal=s, index=i, expected=g[i]))
            elif i >= len(g):
                out.append(dict(kind="extra", signal=s, index=i, got=o[i]))
            elif g[i][1] != o[i][1]:
                out.append(dict(kind="value_mismatch", signal=s, index=i, expected=g[i], got=o[i]))
            elif abs(g[i][0] - o[i][0]) > TIME_TOL_NS:
                out.append(dict(kind="shifted", signal=s, index=i, expected=g[i], got=o[i], delta_ns=round(o[i][0] - g[i][0], 6)))
    gseq = [(e["signal"], e["value"]) for e in sorted_edges([e for e in golden["edges"] if e["signal"] in sigs])]
    oseq = [(e["signal"], e["value"]) for e in sorted_edges([e for e in other["edges"] if e["signal"] in sigs])]
    if gseq != oseq and sorted(gseq) == sorted(oseq):
        out.append(dict(kind="reordered", detail="same edges, different cross-signal order"))
    return out



def digital_duration(trace: dict) -> dict:
    """Operation timing from the trace (t = 0 is the accepting clock edge)."""
    busy_rise = [t for t, v in trace_signal_edges(trace, "busy") if v == 1]
    busy_fall = [t for t, v in trace_signal_edges(trace, "busy") if v == 0]
    done_rise = [t for t, v in trace_signal_edges(trace, "done") if v == 1]
    return dict(busy_rise_ns=busy_rise[0] if busy_rise else None, busy_fall_ns=busy_fall[-1] if busy_fall else None,
                done_rise_ns=done_rise[0] if done_rise else None)


# ---- deck-instance parsing shared by the declared-change-only verifiers (gen_init_control, gen_rwl_driver_sweep) ----
# the six PWL control sources every instance carries (gen_refresh_replay.build_netlist) and the circuit node each one drives;
# venb_ is the latch-header half of the enable (the exact complement of ven_), so it has no node of its own in PIN_MAP
SRC_PREFIXES = ("vctl_", "vrs_", "ven_", "venb_", "vww_", "vwc_")
SRC_NODE_MAP = {"vctl_": "ctl", "vrs_": "rwls", "ven_": "en", "vww_": "wwl", "vwc_": "wbc"}


def inst_lines(deck: str, name: str) -> list[str]:
    rx = re.compile(r"(?<=_)" + re.escape(name) + r"(?:_\d+)?(?![A-Za-z0-9_])")
    return [ln.replace(name, "@") for ln in deck.splitlines() if rx.search(ln) and not ln.startswith(("*", ".ic"))]


def ic_tokens(deck: str, name: str) -> dict:
    """``.ic v(node)=value`` tokens of one instance, name masked."""
    rx = re.compile(r"v\((\S+?)\)=(\S+)")
    nrx = re.compile(r"(?<=_)" + re.escape(name) + r"(?:_\d+)?$")
    out = {}
    for ln in deck.splitlines():
        if ln.startswith(".ic"):
            for node, val in rx.findall(ln):
                if nrx.search(node):
                    out[node.replace(name, "@")] = val
    return out


def split_inst_lines(lines: list[str], extra_prefixes=()) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Split an instance's deck lines by name prefix -> ``(sources, extra, other)``.

    ``sources``: the control-source line per ``SRC_PREFIXES``; ``extra``: the line per ``extra_prefixes`` (the init-control
    preparation driver's ``vpw_`` / ``vpc_`` / ``spw_``); ``other``: every remaining line, deck order kept.
    """
    src, extra, other = {}, {}, []
    for ln in lines:
        pre = ln.split("_", 1)[0] + "_"
        if pre in SRC_PREFIXES:
            src[pre] = ln
        elif pre in extra_prefixes:
            extra[pre] = ln
        else:
            other.append(ln)
    return src, extra, other


# ---- failure-verdict classifier shared by the refresh-replay analyzers (analyze_init_control, analyze_rwl_driver_sweep) ----
def failure_reason(sim_ok: bool, sense: bool, r1_ok: bool, r0_ok: bool) -> str:
    """First failing check, in a FIXED precedence order -- the single source of the committed ``failure_reason``/``outcome`` vocabulary.

    simulator_error > sense_incorrect > stored1_below_threshold > stored0_above_50mV > pass (first failing)

    A simulator failure is never reported as a circuit verdict, and a restoration verdict never overrides an incorrect sense
    decision. Argument derivation is deliberately per-bench (the callers differ in how they reduce patterns to ``r1_ok``/``r0_ok``);
    only this classification is shared, so the five recorded strings and their order cannot diverge between the two benches.
    """
    if not sim_ok:
        return "simulator_error"
    if not sense:
        return "sense_incorrect"
    if not r1_ok:
        return "stored1_below_threshold"
    if not r0_ok:
        return "stored0_above_50mV"
    return "pass"


# ---- analyzer helpers shared by analyze_refresh_replay / analyze_init_control / analyze_rwl_driver_sweep (issue #459) ----
def pattern_key(kind: str, sn: float) -> str:
    """Key of every per-pattern dict in the analyzers' results and ``points.csv`` (``op1_0.9``, ``op1_1``, ``op0_-0.1``): a
    committed summary-key spelling, so the three benches cannot drift apart on it."""
    return f"{kind}_{sn:g}"


# recorded runs the reproduction checks compare a fresh analysis against (committed; append-only)
PRIOR_131_SUMMARY = Path(__file__).resolve().parent / "results" / "20261010T130000Z" / "summary.json"
PRIOR_134_SUMMARY = Path(__file__).resolve().parent / "driver_sweep_results" / "20261010T141816Z" / "summary.json"


def _max_abs_diff(cur: float, now: dict, recorded: dict) -> float:
    """Largest |recorded - now| over the keys both pattern dicts carry as a value (None on either side is not comparable)."""
    for k, v in now.items():
        pv = recorded.get(k)
        if pv is not None and v is not None:
            cur = max(cur, abs(pv - v))
    return cur


def compare_prior_results(results: list[dict], prior_results: list[dict], *, select, prior_variant: dict | None = None,
                          verdict_keys=(), flag_only_keys=(), optional_keys=(), missing: str = "missing",
                          extra_diff: tuple[str, str] | None = None, extra_when=None) -> dict:
    """Ingredients of a prior-run reproduction check: this run's ``results`` against a recorded run's ``results``.

    Every record with ``select(r)`` is looked up in ``prior_results`` by (corner, temp_c, variant) -- the variant mapped
    through ``prior_variant`` when the recorded run named it differently. A record without a counterpart is one
    ``what=missing`` mismatch. For a matched pair, in this order: each ``verdict_keys`` entry that differs is a mismatch
    carrying ``now`` / ``recorded``; each ``flag_only_keys`` entry that differs is a mismatch naming the key only; each
    ``optional_keys`` entry the RECORDED record carries that differs is a key-only mismatch too. Then the largest
    |now - recorded| over the patterns of ``snend_by_pattern_v``, and -- over the records where ``extra_when(r)`` holds --
    the same for ``extra_diff = (now key, recorded key)``.

    Returns the unrounded ingredients ``compared``, ``mismatches``, ``max_abs_snend_diff_v``, ``extra_max_abs_diff_v``; each
    analyzer rounds, applies its own tolerance and emits its own committed summary keys and ``missing`` spelling.
    """
    prior = {(r["corner"], r["temp_c"], r["variant"]): r for r in prior_results}
    mism: list[dict] = []
    md = mp = 0.0
    n = 0
    for r in results:
        if not select(r):
            continue
        p = prior.get((r["corner"], r["temp_c"], prior_variant[r["variant"]] if prior_variant else r["variant"]))
        n += 1
        where = dict(corner=f"{r['corner']}/{r['temp_c']}", variant=r["variant"])
        if p is None:
            mism.append(dict(where, what=missing))
            continue
        for w in verdict_keys:
            if r[w] != p[w]:
                mism.append(dict(where, what=w, now=r[w], recorded=p[w]))
        for w in flag_only_keys:
            if r[w] != p[w]:
                mism.append(dict(where, what=w))
        for w in optional_keys:
            if w in p and r.get(w) != p[w]:
                mism.append(dict(where, what=w))
        md = _max_abs_diff(md, r["snend_by_pattern_v"], p["snend_by_pattern_v"])
        if extra_diff and extra_when(r):
            mp = _max_abs_diff(mp, r[extra_diff[0]], p[extra_diff[1]])
    return dict(compared=n, mismatches=mism, max_abs_snend_diff_v=md, extra_max_abs_diff_v=mp)


# ---- run-directory I/O shared by the analyzers' main() (append-only: an existing points.csv / summary.json is never overwritten) ----
def open_run(argv: list[str] | None = None, description: str = "", *, out_dir_help: str | None = None):
    """Shared analyzer prologue -> ``(manifest, consistency_check, report, points_csv, summary_json)``, or None when refused.

    Parses ``run_dir`` and ``--report`` (default ``<run_dir>/klt_report.json.gz``). ``--out-dir`` is offered only when its
    ``out_dir_help`` is given: that analyzer writes into ``--out-dir`` or the run directory and creates it if absent; the
    analyzer without it writes into the run directory and never creates one. Both refuse to overwrite an existing
    ``points.csv`` / ``summary.json`` in the output directory -- None is returned after the refusal is printed on stderr,
    so the caller exits 2 -- then the run's ``manifest.json``, ``consistency_check.json`` and report are loaded.
    """
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--report", type=Path, default=None, help="default: <run_dir>/klt_report.json.gz")
    if out_dir_help is not None:
        ap.add_argument("--out-dir", type=Path, default=None, help=out_dir_help)
    a = ap.parse_args(argv)
    rd = a.run_dir
    out = rd
    if out_dir_help is not None:
        out = a.out_dir or rd
        out.mkdir(parents=True, exist_ok=True)
    pts, summ = out / "points.csv", out / "summary.json"
    for p in (pts, summ):
        if p.exists():
            print(f"refusing to overwrite existing evidence file {p}", file=sys.stderr)
            return None
    man, check, rep = load_json(rd / "manifest.json"), load_json(rd / "consistency_check.json"), load_json(a.report or rd / "klt_report.json.gz")
    return man, check, rep, pts, summ


def write_points_csv(path: Path, rows: list[dict]) -> None:
    """``points.csv``: one row per record under the first record's keys (csv default dialect, no newline translation)."""
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def write_summary_json(path: Path, summary: dict) -> None:
    """``summary.json``: ``json.dumps(indent=1)`` + newline -- the dict insertion order is part of the committed bytes."""
    path.write_text(json.dumps(summary, indent=1) + "\n")
