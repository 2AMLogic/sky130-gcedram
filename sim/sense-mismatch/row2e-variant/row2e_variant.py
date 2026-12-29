#!/usr/bin/env python3
"""Row 2e design-variant campaign driver (issue #507). Stdlib only.

Measures one bitcell / read-path design variant the way spec row 2e is graded: at the
COMMITTED centred reference, with the baseline's own decks, sampling and grader, so the
variant's 30 grid points compare with the committed baseline grade point for point.
Nothing here is a spec value and nothing is adopted (README.md, section 1).

``VARIANTS`` declares one change from the baseline knob set per variant. ``rd_w_0p84`` is
the read-device sizing experiment that sim/loaded-column/cold-read measured at the cold
corners (issue #534) and named the shared sizing variant of #507. ``CAMPAIGN`` records, per
variant, the run ids of its two committed summaries and the digests the grader must find in
them (the baseline's ``ROW2E_*_SHA256`` pins are its own pair).

Two campaigns per variant, both `klt sim` on the batch fleet:

* row 2a levels: the committed loaded-column deck generator (``gen_column_requests.py``)
  with the variant's knob set, on the full Q6 15-point grid at both ages -- eight requests
  (four selected rows x fresh / refresh-bound). Reduced with the committed reducer (whose
  worker PDK-pin gate applies) and summarised with the committed loaded-column analyser.
* centred mismatch: the committed centred-reference deck generator
  (``gen_sense_mismatch.build_centred_netlist``) with the variant's read-device card and the
  variant's own stored-'1' pre-read levels, at the committed reference and with the
  baseline's sampling (n, seed, probe offsets, replicas, sharding). Reduced with the
  committed centred reduction.

The grade is the committed grader (``analyze_sense_mismatch.py grade-row2e``) on the
variant's two summaries.

    row2e_variant.py gen-column
    klt sim --backend batch --wait-for-capacity 600 klt/<v>/request_lc_<age>_sel<r>.json \\
        --report-out results/klt_report_lc_<age>_sel<r>_<RUN_A>.json.gz      (eight requests)
    row2e_variant.py reduce-column --run-id RUN_A results/klt_report_lc_*_RUN_A.json.gz
    row2e_variant.py gen-centred --column-run-id RUN_A
    klt sim --backend batch --wait-for-capacity 600 klt/<v>/request_row2e_centred_<v>.json \\
        --report-out results/klt_report_centred_<v>_<RUN_B>.json.gz
    row2e_variant.py reduce-centred --run-id RUN_B results/klt_report_centred_<v>_RUN_B.json.gz
    row2e_variant.py grade --grade-run-id RUN_G [--out-dir DIR]
    row2e_variant.py table
    row2e_variant.py stored1-table
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENSE = HERE.parent
SIM = SENSE.parent
LC = SIM / "loaded-column"
REPO = SIM.parent
for _p in (SENSE, SIM, LC, LC / "cold-corner"):
    sys.path.insert(0, str(_p))
import gen_column_requests as LCQ  # noqa: E402
import reduce_column_results as RR  # noqa: E402
import analyze_loaded_column as AL  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402
import analyze_sense_mismatch as A  # noqa: E402
from _evidence_common import (  # noqa: E402
    check_new_outputs, load_json, sha256_hex, sha256_prefixed, worker_pdk_stamp_problems,
)

RESULTS = HERE / "results"
BASELINE_GRADE = SENSE / "results" / "row2e_grade_20261203T195415Z.json"
VARIANTS = {
    "rd_w_0p84": dict(changes={"rd_w_um": 0.84}, device="M_RD",
                      why="read-device sizing: M_RD W 0.42 -> 0.84 um at L = 0.15 um, model unchanged"),
}
CAMPAIGN = {
    "rd_w_0p84": dict(column_run_id="20261205T073328Z", column_summary_sha256="a0fc66f9cc14fe3473bcbf26e1687f5ccf0dc4dce6ca1831a63a90404793545e",
                    centred_run_id="20261205T073943Z", centred_summary_sha256="b93676ffa65010cd7a33357f57afe53ba2aeb63912cf6749c0d525bbd84dca17",
                    grade_run_id="20261205T080141Z"),
}
FULL_GRID = [(c, t) for c in LCQ.CORNERS for t in LCQ.TEMPS_C]
NOTES = ("issue #507 row 2e design variant {v} ({why}); a candidate measured beside the baseline "
         "at the committed reference, not adopted; pre-registered in "
         "sim/sense-mismatch/row2e-variant/README.md")


def knobs(v: str) -> dict:
    """The baseline knob set with the variant's declared change applied; nothing else differs."""
    k = dict(LCQ.BASELINE_KNOBS)
    k.update(VARIANTS[v]["changes"])
    return k


def klt_dir(v: str) -> Path:
    return HERE / "klt" / v


def jobs(v: str) -> list[dict]:
    """The variant's row 2a requests: four selected rows at two ages, each over the full grid."""
    return [dict(name=f"lc_{age}_sel{sel}", knobs=knobs(v), age=age, sel=sel, points=FULL_GRID)
            for age in LCQ.AGES for sel in range(LCQ.N_ROWS)]


def read_card(v: str) -> tuple[str, str]:
    """``(model, params)`` of the variant's read device: the committed design card re-sized by
    the cold-corner study's rule (``run_variants.device_card``). The row 2a deck generator
    emits the same card through the same call, so both generated inputs carry one geometry."""
    model, params = LCQ.device_cards(knobs(v))[1].split(" ", 1)
    return model, params


def column_groups(summary: Path) -> list[dict]:
    """The 30 ``column_all_rows`` groups of a loaded-column summary."""
    return [g for g in load_json(summary)["groups"] if g["scope"] == "column_all_rows"]


def centred_setup(groups: list[dict]) -> tuple[dict, dict[str, float], list[dict]]:
    """``(reference, stored-1 levels, instances)`` of a variant's centred deck: the COMMITTED
    reference of the baseline 2a summary, and the stored-'1' pre-read levels of the variant's
    own 2a summary by the baseline deck's rule (the window-edge group and the
    smallest-separation 2a-failing group)."""
    ref = M.centred_reference()
    levels = {k: g["stored1_preread_v"]["min"] for k, g in M.centred_stored1_groups(groups, ref).items()}
    if len(set(levels.values())) != len(levels):
        raise ValueError(f"the two stored-'1' pre-read levels coincide: {levels}")
    return ref, levels, M.centred_instances(groups, ref)


def centred_paths(v: str) -> tuple[Path, Path]:
    """``(deck, request)`` of the variant's centred campaign."""
    deck = klt_dir(v) / f"sense_mismatch_centred_{v}.spice"
    return deck, klt_dir(v) / f"request_row2e_centred_{v}.json"


def column_summary_path(v: str, run_id: str, results_dir: Path = RESULTS) -> Path:
    return Path(results_dir) / f"column_summary_{v}_{run_id}.json"


def centred_summary_path(v: str, run_id: str, results_dir: Path = RESULTS) -> Path:
    return Path(results_dir) / f"centred_summary_{v}_{run_id}.json"


def grade_path(v: str, run_id: str, results_dir: Path = RESULTS) -> Path:
    return Path(results_dir) / f"row2e_grade_{v}_{run_id}.json"


def column_report_paths(v: str, run_id: str, results_dir: Path = RESULTS) -> list[Path]:
    """The eight row 2a reports of a campaign, in the generator's job order."""
    return [Path(results_dir) / f"klt_report_lc_{job['age']}_sel{job['sel']}_{run_id}.json.gz"
            for job in jobs(v)]


def _repo_rel(path: Path) -> str:
    resolved = Path(path).resolve()
    return resolved.relative_to(REPO).as_posix() if resolved.is_relative_to(REPO) else str(resolved)


def centred_deck_text(v: str, column_summary: Path) -> str:
    """The variant's centred deck: a pure function of the variant and of its row 2a summary."""
    groups = column_groups(column_summary)
    ref, _levels, _insts = centred_setup(groups)
    banner = [
        f"* DESIGN VARIANT {v} (issue #507): NOT the baseline design and NOT adopted. A candidate measured",
        "* beside the baseline at the COMMITTED reference; a failing grade is reported as failing.",
        f"* Read device {VARIANTS[v]['device']}: {VARIANTS[v]['why']}. The XMRD cards are the design/gain_cell_2t.spice",
        "* M_RD card re-sized by the cold-corner rule (sim/loaded-column/cold-corner/run_variants.py, device_card),",
        "* the same card the variant's row 2a decks carry. M_WR and every latch device are the design cards.",
        "* C_SN is the BASELINE layout's extraction: no layout exists for the variant.",
        f"* Stored-'1' pre-read levels are the variant's OWN row 2a levels ({_repo_rel(column_summary)}, run",
        f"* {load_json(column_summary)['run_id']}, sha256:{sha256_hex(column_summary)[:16]}...), taken by the baseline",
        "* deck's rule: the window-edge group and the smallest-separation 2a-failing group. The reference is",
        f"* the committed {ref['reference_v']} V of the BASELINE summary, held fixed.",
        "* Pre-registered rationale and expectations: sim/sense-mismatch/row2e-variant/README.md.",
    ]
    deck, _req = centred_paths(v)
    _baseline_title, rest = M.build_centred_netlist(
        LCQ.c_sn_farads(), groups=groups, ref=ref, rd_card=read_card(v), extra_header=banner).split("\n", 1)
    return f"* {deck.name} -- DESIGN VARIANT {v} of the centred-reference deck (issue #507)\n" + rest


def centred_request(v: str, column_summary: Path) -> dict:
    """The variant's request: the baseline campaign's request on the variant's deck."""
    groups = column_groups(column_summary)
    ref, _levels, _insts = centred_setup(groups)
    deck, _req = centred_paths(v)
    return M.build_centred_request(groups=groups, ref=ref, netlist_name=deck.name)


def cmd_gen_column(a) -> int:
    for job in jobs(a.variant):
        deck, req = LCQ.write_job(job, LCQ.c_sn_farads(), klt_dir(a.variant))
        print(f"wrote {_repo_rel(deck)} and {_repo_rel(req)}")
    return 0


def cmd_gen_centred(a) -> int:
    summary = column_summary_path(a.variant, a.column_run_id)
    if not summary.is_file():
        print(f"no variant row 2a summary at {summary}: run the row 2a campaign first", file=sys.stderr)
        return 1
    deck, req = centred_paths(a.variant)
    deck.parent.mkdir(parents=True, exist_ok=True)
    deck.write_text(centred_deck_text(a.variant, summary))
    req.write_text(json.dumps(centred_request(a.variant, summary), indent=1) + "\n")
    print(f"wrote {_repo_rel(deck)} and {_repo_rel(req)}")
    return 0


def validate_column_report(report: dict, v: str) -> tuple[str, int]:
    """(age, selected row) of a row 2a report, after binding it to the variant's own deck:
    netlist path, deck digest, the full grid and a passing status. Anything else is refused."""
    age, sel = RR.job_of(report)
    deck = klt_dir(v) / f"lc_{age}_sel{sel}.spice"
    expected_path = _repo_rel(deck)
    netlist = report.get("netlist") or {}
    if netlist.get("scope") != "repo" or netlist.get("path") != expected_path:
        raise RR.GateError(f"{v} expects netlist {expected_path}, got {netlist}")
    digest = sha256_prefixed(deck)
    if ((report.get("provenance") or {}).get("input") or {}).get("content_hash") != digest:
        raise RR.GateError(f"provenance.input.content_hash does not match {expected_path}")
    if (report.get("environment") or {}).get("netlist_sha256") != digest.removeprefix("sha256:"):
        raise RR.GateError(f"environment.netlist_sha256 does not match {expected_path}")
    corners = report.get("corners") or []
    actual = [(c.get("process"), c.get("temperature_c")) for c in corners]
    if len(actual) != len(FULL_GRID) or set(actual) != set(FULL_GRID):
        raise RR.GateError(f"{v} expects corners {FULL_GRID}, got {actual}")
    if report.get("status") != "pass" or any(c.get("status") != "pass" for c in corners):
        raise RR.GateError(f"unsuccessful report for {expected_path}")
    return age, sel


def reduce_column_rows(v: str, run_id: str, reports: list[Path]) -> list[dict]:
    """Every row 2a result row of one variant campaign: eight reports, one per job, each bound
    to the variant's deck and passed through the committed reducer (worker PDK-pin gate)."""
    rows: list[dict] = []
    seen: set[tuple[str, int]] = set()
    k, c_sn = knobs(v), LCQ.c_sn_farads()
    for p in reports:
        report = load_json(Path(p))
        job = validate_column_report(report, v)
        if job in seen:
            raise RR.GateError(f"duplicate report for {v} {job}")
        seen.add(job)
        out = RR.reduce_report_dict(report, run_id=run_id, knobs=k, c_sn_f=c_sn,
                                    notes_extra=NOTES.format(v=v, why=VARIANTS[v]["why"]))
        for r in out:
            r["variant"] = v
        rows.extend(out)
    expected = {(age, sel) for age in LCQ.AGES for sel in range(LCQ.N_ROWS)}
    if seen != expected:
        raise RR.GateError(f"{v}: reports for {sorted(seen)}, missing {sorted(expected - seen)}")
    return rows


def cmd_reduce_column(a) -> int:
    a.results_dir.mkdir(parents=True, exist_ok=True)
    csv_path = a.results_dir / f"loaded_column_{a.variant}_{a.run_id}.csv"
    summary = column_summary_path(a.variant, a.run_id, a.results_dir)
    if not check_new_outputs(csv_path, summary):
        return 2
    try:
        rows = reduce_column_rows(a.variant, a.run_id, [Path(p) for p in a.reports])
    except (RR.GateError, OSError, ValueError, EOFError) as exc:
        print(f"REFUSED {a.variant}: {exc}", file=sys.stderr)
        return 2
    with csv_path.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LCQ.R.FIELDS + ["variant"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {csv_path} ({len(rows)} rows)")
    return AL.main(["--results-csv", str(csv_path), "--run-id", a.run_id, "--summary-out", str(summary)])


def reduce_centred(v: str, report_path: Path, run_id: str) -> dict:
    """The centred summary of a variant's campaign: the committed reduction of the committed
    campaign, over the variant's own instances and its own 2a groups (the committed row 2a
    summary at the digest ``CAMPAIGN`` pins). Refuses a report that is not a passing Monte
    Carlo run of the variant's committed deck on the baseline's sampling, on the pinned PDK."""
    rep = load_json(report_path)
    deck, _req = centred_paths(v)
    env = rep.get("environment") or {}
    if env.get("netlist_sha256") != hashlib.sha256(deck.read_bytes()).hexdigest():
        raise RR.GateError(f"{report_path.name}: environment.netlist_sha256 is not the committed {deck.name}")
    mc = env.get("monte_carlo") or {}
    if (mc.get("n"), mc.get("seed")) != (M.CENTRED_MC_N, M.CENTRED_MC_SEED):
        raise RR.GateError(f"{report_path.name}: Monte Carlo {mc}, not the baseline sampling "
                           f"(n {M.CENTRED_MC_N}, seed {M.CENTRED_MC_SEED})")
    corners = rep.get("corners") or []
    actual = sorted({(c.get("process"), c.get("temperature_c")) for c in corners})
    if actual != sorted(M.CENTRED_CORNERS) or len(corners) != len(M.CENTRED_CORNERS) * M.CENTRED_MC_N:
        raise RR.GateError(f"{report_path.name}: {len(corners)} units on {len(actual)} corners, not the Q6 grid "
                           f"x {M.CENTRED_MC_N} samples")
    if rep.get("status") != "pass" or rep.get("errored") or not all(c.get("monte_carlo") for c in corners):
        raise RR.GateError(f"{report_path.name}: status {rep.get('status')!r}, errored {rep.get('errored')}: "
                           "not a passing Monte Carlo report")
    for shard in env.get("remote", {}).get("fleet") or []:
        problems = worker_pdk_stamp_problems({"environment": {"remote": shard}})
        if problems:
            raise RR.GateError(f"{report_path.name}: shard {shard.get('job_id')}: {'; '.join(problems)}")
    summary_path = column_summary_path(v, CAMPAIGN[v]["column_run_id"])
    if sha256_hex(summary_path) != CAMPAIGN[v]["column_summary_sha256"]:
        raise RR.GateError(f"{summary_path.name}: SHA-256 differs from the pinned variant record")
    groups = column_groups(summary_path)
    _ref, levels, insts = centred_setup(groups)
    by: dict[tuple[str, int], list[dict]] = {}
    for r in A.centred_rows(rep, insts=insts):
        by.setdefault((r["corner"], r["temp_c"]), []).append(r)
    order = {k: i for i, k in enumerate(M.CENTRED_CORNERS)}
    summ = [A.summarize_centred_corner(rows, groups=groups, levels=levels)
            for _k, rows in sorted(by.items(), key=lambda kv: order.get(kv[0], 99))]
    return A.centred_summary(rep, summ, run_id, levels=levels, extra=dict(
        design_variant=dict(id=v, changes=dict(VARIANTS[v]["changes"]), device=VARIANTS[v]["device"],
                            why=VARIANTS[v]["why"], issue="#507", adopted=False,
                            statement=("a candidate bitcell / read-path change measured at the committed reference "
                                       "with the baseline's sampling; not the baseline design and not adopted")),
        two_a_summary=dict(path=_repo_rel(summary_path), sha256=sha256_hex(summary_path),
                           run_id=load_json(summary_path)["run_id"]),
    ))


def cmd_reduce_centred(a) -> int:
    out = centred_summary_path(a.variant, a.run_id, a.results_dir)
    if not check_new_outputs(out):
        return 2
    try:
        summary = reduce_centred(a.variant, Path(a.report), a.run_id)
    except (RR.GateError, OSError, ValueError, EOFError, KeyError) as exc:
        print(f"REFUSED {a.report}: {exc}", file=sys.stderr)
        return 2
    with out.open("x") as f:
        f.write(json.dumps(summary, indent=1) + "\n")
    print(f"wrote {out}")
    return 0


def grade_argv(v: str, run_id: str, results_dir: Path = RESULTS, out_dir: Path | None = None) -> list[str]:
    """The committed grader's argv for a variant: its two summaries, the digests ``CAMPAIGN``
    pins for them and the variant id. The one path to a variant grade, for the CLI and tests."""
    c = CAMPAIGN[v]
    return [
        str(centred_summary_path(v, c["centred_run_id"], results_dir)),
        "--loaded-column-summary", str(column_summary_path(v, c["column_run_id"], results_dir)),
        "--input-sha256", f"{c['centred_summary_sha256']},{c['column_summary_sha256']}",
        "--design-variant", v, "--run-id", run_id, "--out-dir", str(out_dir or results_dir),
    ]


def cmd_grade(a) -> int:
    """Grade the committed summaries (the ones ``CAMPAIGN`` pins) and write the grade to ``out_dir``."""
    return A.grade_row2e_main(grade_argv(a.variant, a.grade_run_id, RESULTS, a.out_dir))


def comparison(variant_grade: dict, baseline_grade: dict | None = None) -> list[dict]:
    """One record per grid point: the baseline's and the variant's signed margin and their
    delta, the variant's limiting state, both sigmas with their intervals, the variant's
    margin over 6 sigma, and whether the reference is inside the variant's window."""
    base = baseline_grade if baseline_grade is not None else load_json(BASELINE_GRADE)

    def points(g: dict) -> dict:
        return {(x["corner"], x["temp_c"], age): p for x in g["corners"] for age, p in x["points"].items()}

    def sigmas(g: dict) -> dict:
        return {(x["corner"], x["temp_c"]): x["latch_offset"] for x in g["corners"]}

    kb, kv, sb, sv = points(base), points(variant_grade), sigmas(base), sigmas(variant_grade)
    out = []
    for corner_mm, temp in M.CENTRED_CORNERS:
        for age in A.ROW2E_AGES:
            b, p = kb[(corner_mm, temp, age)], kv[(corner_mm, temp, age)]
            s, w = sb[(corner_mm, temp)], sv[(corner_mm, temp)]
            out.append(dict(
                corner=corner_mm.removesuffix("_mm"), temp_c=temp, age=age,
                baseline_margin_mv=b["per_state_margin_mv"], variant_margin_mv=p["per_state_margin_mv"],
                delta_mv=p["per_state_margin_mv"] - b["per_state_margin_mv"],
                limiting_state=p["limiting_state"], reference_inside_window=p["reference_inside_window"],
                baseline_sigma_mv=s["sigma_mv"], baseline_sigma_ci95_mv=s["sigma_ci95_mv"],
                variant_sigma_mv=w["sigma_mv"], variant_sigma_ci95_mv=w["sigma_ci95_mv"],
                variant_margin_ratio=p["per_state_margin_ratio"],
            ))
    return out


def cmd_table(a) -> int:
    v = a.variant
    grade = load_json(grade_path(v, CAMPAIGN[v]["grade_run_id"]))
    print("| Corner | Age | Baseline margin (mV) | Variant margin (mV) | Delta (mV) | Limiting state | "
          "Baseline sigma [95 % CI] (mV) | Variant sigma [95 % CI] (mV) | Variant m / 6 sigma | Inside window |")
    print("|---|---|---:|---:|---:|---|---|---|---:|---|")
    for r in comparison(grade):
        bci, vci = r["baseline_sigma_ci95_mv"], r["variant_sigma_ci95_mv"]
        print(f"| {r['corner']}/{r['temp_c']} C | {r['age']} | {r['baseline_margin_mv']:+.4f} | "
              f"{r['variant_margin_mv']:+.4f} | {r['delta_mv']:+.4f} | {r['limiting_state']} | "
              f"{r['baseline_sigma_mv']:.3f} [{bci[0]:.4f}, {bci[1]:.4f}] | "
              f"{r['variant_sigma_mv']:.3f} [{vci[0]:.4f}, {vci[1]:.4f}] | "
              f"{r['variant_margin_ratio']:.4f} | {'yes' if r['reference_inside_window'] else 'NO'} |")
    return 0


def stored1_decisions(variant_grade: dict, baseline_grade: dict | None = None) -> list[dict]:
    """One record per corner: the stored-'1' decisions at the committed reference, baseline beside
    variant, at the window-edge and at the 2a-failing pre-read level, and the variant's ``din``
    range at the window-edge level. Each design's trials sit at its OWN pre-read levels, so the
    two counts of a row are not at level parity."""
    base = baseline_grade if baseline_grade is not None else load_json(BASELINE_GRADE)

    def by(g: dict) -> dict:
        return {(x["corner"], x["temp_c"]): x["end_to_end_at_reference"]["stored1"] for x in g["corners"]}

    vb, sb = by(variant_grade), by(base)
    return [dict(corner=c.removesuffix("_mm"), temp_c=t,
                 window_edge=[sb[(c, t)]["window_edge"]["correct"], vb[(c, t)]["window_edge"]["correct"]],
                 excluded_worst=[sb[(c, t)]["excluded_worst"]["correct"], vb[(c, t)]["excluded_worst"]["correct"]],
                 din_min_mv=vb[(c, t)]["window_edge"]["din_min_mv"], din_max_mv=vb[(c, t)]["window_edge"]["din_max_mv"])
            for c, t in M.CENTRED_CORNERS]


def cmd_stored1_table(a) -> int:
    grade = load_json(grade_path(a.variant, CAMPAIGN[a.variant]["grade_run_id"]))
    print("| Corner | Stored '1' at the window-edge level | Stored '1' at the 2a-failing level | "
          "`din` range at the window-edge level, variant (mV) |")
    print("|---|---:|---:|---|")
    for r in stored1_decisions(grade):
        print(f"| {r['corner']}/{r['temp_c']} C | {r['window_edge'][0]} -> {r['window_edge'][1]} | "
              f"{r['excluded_worst'][0]} -> {r['excluded_worst'][1]} | "
              f"{r['din_min_mv']:.0f} .. {r['din_max_mv']:+.0f} |")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    def command(name: str, fn, help_: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_)
        p.add_argument("--variant", choices=sorted(VARIANTS), default=sorted(VARIANTS)[0])
        p.set_defaults(fn=fn)
        return p

    command("gen-column", cmd_gen_column, "write the variant's row 2a decks and requests (full grid, both ages)")
    p = command("gen-centred", cmd_gen_centred, "write the variant's centred deck and request from its row 2a summary")
    p.add_argument("--column-run-id", required=True, help="run id of the variant's committed row 2a summary")
    p = command("reduce-column", cmd_reduce_column, "reduce the row 2a campaign's reports (new files only)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--results-dir", type=Path, default=RESULTS)
    p.add_argument("reports", nargs="+")
    p = command("reduce-centred", cmd_reduce_centred, "reduce the centred campaign's report (a new file only)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--results-dir", type=Path, default=RESULTS)
    p.add_argument("report")
    p = command("grade", cmd_grade, "grade-row2e on the variant's two committed summaries (a new file only)")
    p.add_argument("--grade-run-id", required=True)
    p.add_argument("--out-dir", type=Path, default=RESULTS, help="where the grade is written")
    command("table", cmd_table, "print the baseline / variant comparison of all 30 points")
    command("stored1-table", cmd_stored1_table,
            "print the baseline / variant stored-'1' decisions at the committed reference, per corner")
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
