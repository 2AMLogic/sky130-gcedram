#!/usr/bin/env python3
"""Reduce a `klt sim` Monte Carlo report of sim/sense-mismatch/ to statistics (issue #81).

Stdlib only. Reads a committed ``results/klt_report_<RUN_ID>.json[.gz]``
(stage-only offset study, ``request.json``) or
``results/klt_report_cell_<RUN_ID>.json[.gz]`` (end-to-end variant,
``request_cell.json``; ``.gz`` = the klt JSON output gzip-compressed because
the per-sample report is tens of MB) and writes NEW files next to it
(never overwrites; refuses if they exist):

* stage: ``mismatch_points_<RUN_ID>.csv`` + ``mismatch_summary_<RUN_ID>.json``
* cell:  ``mismatch_cell_points_<RUN_ID>.csv`` + ``mismatch_cell_summary_<RUN_ID>.json``
* centred (``results/klt_report_centred_<RUN_ID>.json[.gz]``, the centred-reference
  deck ``request_row2e_centred.json``, issue #484): ``centred_points_<RUN_ID>.csv`` +
  ``centred_summary_<RUN_ID>.json`` -- per Q6 corner: the committed reference placed
  against the 2a window of that corner (inside / outside, per-state margins), the
  latch input-referred offset sigma fitted from the stored-'0' probe sweep (probit,
  profile-likelihood 95 % CIs, decision count), and the end-to-end decisions at the
  committed reference per stored state. Row 2e is NOT graded here.

* ``grade-row2e results/centred_summary_<RUN_ID>.json [--run-id ID] [--out-dir DIR]``
  (issue #485): writes ``row2e_grade_<RUN_ID>.json`` -- row 2e in its per-decision form
  (issue #466, PROPOSED): at the ONE committed reference, every point of the Q6
  15-point grid x fresh/refresh-bound is graded on ``min(V(rbl|0)_min - V_ref,
  V_ref - V(rbl|1)_max) >= 6 sigma`` with the largest fitted latch offset sigma across all
  15 corners. The sensitivity checks use the largest lower and upper 95 % endpoints
  separately. The grade joins the centred summary with the
  committed 2a summary. The per-group half-window (``separation / 2 >= 6 sigma``, i.e.
  ``separation >= 12 sigma``) is reported next to it as the upper bound it is. Pure
  reduction of committed JSON: no report is re-read and nothing above changes.

Every Monte Carlo sample of every corner is one row group in the CSV,
including samples klt reports as failed (values empty) -- failed points are
kept and counted, never dropped silently.

Definitions (ASSUMPTIONS unless stated; parameters at the top):

* d = V(rbl) - V(ref). '0' decision: final d >= +RESOLVE_V; '1': <= -RESOLVE_V.
  Stage-only: correct decision is '0' for d > 0 and '1' for d < 0 (d = 0 has
  no correct answer; it is reported as P(decide '0')).
* resolves = correct decision AND 0 < tdec <= T_WINDOW_S (same rule as
  sim/sense-stage/analyze_sense_stage.py; _evidence_common.tdec_in_window).
* Offset model (probit): P(decide '0' | x) = Phi((x - mu) / sigma), fitted by
  maximum likelihood over every trial that reached a definite polarity.
  sigma is the input-referred offset standard deviation, mu its mean
  (systematic offset). Primary x = nominal d (precharge differential, what the
  column delivers); secondary x = din (differential at the enable instant,
  binned to 0.1 mV for the fit).
  95 % confidence interval on sigma and mu: profile likelihood
  (2 * delta logL = chi2_1(0.95) = 3.841). The usual chi-square interval on a
  sample standard deviation does NOT apply here: the latch offset is never
  observed directly, only binary decisions.
* Differential at an error-rate target p (two-sided Gaussian extrapolation):
  d_p = |mu| + z(1-p) * sigma, with an upper value using the sigma upper CI.
  This is an EXTRAPOLATION of the fitted normal model; the data alone support
  only error rates down to about 3 / (trials per point) (rule of three).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from _evidence_common import DELTA_V_V  # noqa: E402
from _evidence_common import decided as _decided  # noqa: E402
from _evidence_common import measurements_of  # noqa: E402
from _evidence_common import tdec_in_window  # noqa: E402
from _evidence_common import PROPOSED_RANGE_STATUS  # noqa: E402
from _evidence_common import klt_provenance  # noqa: E402
from _evidence_common import check_new_outputs, load_json, report_run_id, write_dict_csv, write_summary_json  # noqa: E402
import gen_sense_mismatch as M  # noqa: E402
import analyze_sense_stage as SS  # noqa: E402  (sim/sense-stage, on sys.path via gen_sense_mismatch)

SENSE_STAGE_SUMMARY = M.REPO / "sim/sense-stage/results/sense_summary_20261009T131831Z.json"


def _nominal_min_resolvable(base: str, temp_c: int) -> dict:
    """min resolvable stored-'1' level per reference at the global (no-mismatch) corner, from the
    committed sense-stage summary (issue #60), for comparison only."""
    d = load_json(SENSE_STAGE_SUMMARY)
    for c in d["corners"]:
        if c["corner"] == base and c["temp_c"] == temp_c:
            return {k: e["sn1_min_resolvable_upper_bound_v"] for k, e in c["end_to_end"].items()}
    return {}

T_WINDOW_S = 5e-9              # ASSUMPTION (as sense-stage): decision within 5 ns of enable
RESOLVE_V = DELTA_V_V          # |d| >= VDD/2 counts as decided
ERROR_RATE_TARGETS = [1e-3, 1e-6]   # ASSUMPTION: no ratified per-decision error-rate target exists
ALPHA = 0.05                   # 95 % intervals
CHI2_1_95 = 3.841458820694124  # chi-square(1 dof) 0.95 quantile
N01 = NormalDist()


# ----------------------------------------------------------------- statistics
def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float] | None:
    """Wilson score 95 % interval for a binomial proportion."""
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 6), round(min(1.0, c + h), 6)]


def rule_of_three_upper(n: int) -> float | None:
    """Exact one-sided 95 % upper bound on p when 0 of n trials fail."""
    return None if n == 0 else 1 - ALPHA ** (1 / n)


SQRT2 = math.sqrt(2.0)
SQRT2PI = math.sqrt(2.0 * math.pi)


def _phi(z: float) -> float:
    return 0.5 * math.erfc(-z / SQRT2)


def _terms(eta: float, k: int, n: int) -> tuple[float, float, float]:
    """(log-likelihood, score d/deta, Fisher weight) of one (k of n) group at eta.

    p and q = 1 - p are both computed with erfc so neither tail loses precision
    (statistics.NormalDist.cdf underflows to 0 below about -8)."""
    p = 0.5 * math.erfc(-eta / SQRT2)
    q = 0.5 * math.erfc(eta / SQRT2)
    f = math.exp(-0.5 * eta * eta) / SQRT2PI
    if p <= 0.0 or q <= 0.0:                     # |eta| > ~38: outcome is certain
        ll = 0.0 if (k == n and q <= 0.0) or (k == 0 and p <= 0.0) else -1e300
        return ll, 0.0, 0.0
    ll = (k * math.log(p) if k else 0.0) + ((n - k) * math.log(q) if n - k else 0.0)
    return ll, f * (k - n * p) / (p * q), n * f * f / (p * q)


def _ll(g: list[tuple[float, int, int]], a: float, b: float) -> float:
    return sum(_terms(a + b * x, k, n)[0] for x, k, n in g)


def _mle(g: list[tuple[float, int, int]], fix_b: float | None = None, fix_mu: float | None = None,
         a: float = 0.0, b: float = 1 / 30) -> tuple[float, float, float]:
    """Fisher scoring for P = Phi(a + b x); optionally with b fixed (profile in sigma)
    or with mu = -a/b fixed (profile in mu). Returns (a, b, logL)."""
    if fix_b is not None:
        b = fix_b
    for _ in range(200):
        if fix_mu is not None:
            a = -b * fix_mu
        ll0 = _ll(g, a, b)
        s0 = s1 = w00 = w01 = w11 = 0.0
        for x, k, n in g:
            _, sc, w = _terms(a + b * x, k, n)
            xx = x if fix_mu is None else x - fix_mu
            s0 += sc
            s1 += sc * xx
            w00 += w
            w01 += w * xx
            w11 += w * xx * xx
        if fix_b is not None:
            da, db = (s0 / w00 if w00 else 0.0), 0.0
        elif fix_mu is not None:
            da, db = 0.0, (s1 / w11 if w11 else 0.0)
        else:
            det = w00 * w11 - w01 * w01
            if det <= 0:
                break
            da, db = (w11 * s0 - w01 * s1) / det, (w00 * s1 - w01 * s0) / det
        step, accepted = 1.0, False
        while step > 1e-9:                      # damped step: never decrease logL, keep b > 0
            na, nb = a + step * da, b + step * db
            if fix_mu is not None:
                na = -nb * fix_mu
            if nb > 0 and _ll(g, na, nb) >= ll0 - 1e-12:
                accepted = True
                break
            step /= 2
        if not accepted:
            break
        a, b = na, nb
        if abs(da) < 1e-10 and abs(db) < 1e-12:   # full scoring step negligible: converged
            break
    if fix_mu is not None:
        a = -b * fix_mu
    return a, b, _ll(g, a, b)


def probit_fit(xs_mv: list[float], ys: list[int]) -> dict:
    """ML probit fit P(y=1) = Phi((x - mu)/sigma), x in mV, with profile-likelihood 95 % CIs."""
    n = len(xs_mv)
    if n < 3 or all(ys) or not any(ys):
        return dict(n=n, fit="not_identifiable")
    grp: dict[float, list[int]] = {}
    for x, y in zip(xs_mv, ys):
        kn = grp.setdefault(round(x, 6), [0, 0])
        kn[0] += y
        kn[1] += 1
    g = [(x, k, m) for x, (k, m) in sorted(grp.items())]
    a, b, llmax = _mle(g)
    sigma, mu = 1 / b, -a / b
    cut = llmax - CHI2_1_95 / 2
    span = max(xs_mv) - min(xs_mv)

    def root(f, inside: float, outside: float) -> float | None:
        if f(outside) > cut:
            return None                      # not closed inside the search range
        for _ in range(50):
            m = (inside + outside) / 2
            if f(m) > cut:
                inside = m
            else:
                outside = m
        return (inside + outside) / 2

    f_sig = lambda s: _mle(g, fix_b=1 / s, a=a)[2]  # noqa: E731
    f_mu = lambda m: _mle(g, fix_mu=m, b=b)[2]  # noqa: E731
    r = lambda v: None if v is None else round(v, 4)  # noqa: E731
    return dict(
        n=n, fit="ok", sigma_mv=r(sigma),
        sigma_ci95_mv=[r(root(f_sig, sigma, sigma / 50)), r(root(f_sig, sigma, sigma * 50))],
        mu_mv=r(mu), mu_ci95_mv=[r(root(f_mu, mu, mu - span)), r(root(f_mu, mu, mu + span))],
        loglik=round(llmax, 6),
    )


def gof(groups: list[tuple[float, int, int]], mu_mv: float, sigma_mv: float) -> dict:
    """Pearson chi-square of observed '0' counts vs the fitted probit, per swept point."""
    chi2, used = 0.0, 0
    for x_mv, k, n in groups:
        p = _phi((x_mv - mu_mv) / sigma_mv)
        e = n * p
        v = n * p * (1 - p)
        if v > 1e-9:
            chi2 += (k - e) ** 2 / v
            used += 1
    return dict(pearson_chi2=round(chi2, 4), points_used=used, dof=max(used - 2, 0))


# --------------------------------------------------------------- report I/O
def decided(dend: float | None) -> str:
    return _decided(dend, RESOLVE_V)


def sample_rows(rep: dict, kind: str) -> list[dict]:
    insts = M.stage_instances() if kind == "stage" else M.cell_instances()
    rows = []
    for c in rep["corners"]:
        mc = c.get("monte_carlo") or {}
        meas = measurements_of(c)
        for i in insts:
            n = i["name"]
            din, dend, tdec = meas.get(f"din_{n}"), meas.get(f"dend_{n}"), meas.get(f"tdec_{n}")
            if kind == "stage":
                expect = "" if i["d_mv"] == 0 else ("0" if i["d_mv"] > 0 else "1")
            else:
                expect = "1" if i["kind"] == "cell1" else "0"
            dec = decided(dend)
            rows.append(dict(
                corner=c["process"], temp_c=c["temperature_c"], sample_index=mc.get("sample_index"),
                mc_seed=mc.get("seed"), klt_status=c["status"], instance=n, kind=i["kind"],
                ref_offset_v=i["dref"], nominal_d_mv=i.get("d_mv", ""), sn_level_v=i.get("sn", ""),
                replica=i["rep"], din_v=din, dend_v=dend, tdec_s=tdec, expected=expect, decided=dec,
                correct="" if not expect else dec == expect,
                resolves_in_window="" if not expect else (dec == expect and tdec_in_window(tdec, T_WINDOW_S))))
    return rows


def _corner_key(r: dict) -> tuple[str, int]:
    return (r["corner"], r["temp_c"])


def _std(v: list[float]) -> float | None:
    if len(v) < 2:
        return None
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def _sample_counts(rows: list[dict]) -> dict:
    samples = {(r["sample_index"], r["klt_status"]) for r in rows}
    seeds = {r["sample_index"]: r["mc_seed"] for r in rows}
    failed = sorted(s for s, st in samples if st != "pass")
    return dict(n_samples=len({s for s, _ in samples}), n_failed_samples=len(failed),
                failed_sample_indices=failed, distinct_seeds=len(set(seeds.values())),
                missing_values=sum(1 for r in rows if r["dend_v"] is None or r["tdec_s"] is None or r["din_v"] is None))


def summarize_stage_corner(rows: list[dict]) -> dict:
    res: dict = dict(corner=rows[0]["corner"], temp_c=rows[0]["temp_c"])
    res.update(_sample_counts(rows))
    res["n_trials"] = len(rows)
    res["n_no_definite_polarity"] = sum(1 for r in rows if r["decided"] in ("none", "unresolved"))
    per_d = []
    groups_nom = []
    for d in sorted(set(M.D_MV)):
        rr = [r for r in rows if r["nominal_d_mv"] == d]
        n = len(rr)
        k0 = sum(1 for r in rr if r["decided"] == "0")
        k1 = sum(1 for r in rr if r["decided"] == "1")
        dins = [r["din_v"] * 1e3 for r in rr if r["din_v"] is not None]
        e = dict(nominal_d_mv=d, trials=n, decided_0=k0, decided_1=k1, no_definite_polarity=n - k0 - k1,
                 din_mean_mv=None if not dins else round(sum(dins) / len(dins), 4),
                 din_std_mv=None if _std(dins) is None else round(_std(dins), 4))
        if d == 0:
            e["p_decide_0"] = round(k0 / n, 6) if n else None
            e["p_decide_0_ci95"] = wilson(k0, n)
        else:
            kc = sum(1 for r in rr if r["correct"] is True)
            kr = sum(1 for r in rr if r["resolves_in_window"] is True)
            e.update(p_correct=round(kc / n, 6) if n else None, p_correct_ci95=wilson(kc, n),
                     p_resolves_in_window=round(kr / n, 6) if n else None,
                     p_resolves_in_window_ci95=wilson(kr, n), errors=n - kc)
            if n and kc == n:
                e["error_rate_upper95_zero_errors"] = round(rule_of_three_upper(n), 6)
        per_d.append(e)
        if k0 + k1:
            groups_nom.append((float(d), k0, k0 + k1))
    res["per_differential"] = per_d
    defin = [r for r in rows if r["decided"] in ("0", "1")]
    fit_nom = probit_fit([float(r["nominal_d_mv"]) for r in defin], [1 if r["decided"] == "0" else 0 for r in defin])
    dd = [r for r in defin if r["din_v"] is not None]
    fit_din = probit_fit([round(r["din_v"] * 1e3, 1) for r in dd], [1 if r["decided"] == "0" else 0 for r in dd])
    if fit_nom.get("fit") == "ok":
        fit_nom["goodness_of_fit"] = gof(groups_nom, fit_nom["mu_mv"], fit_nom["sigma_mv"])
        targets = []
        for p in ERROR_RATE_TARGETS:
            z = N01.inv_cdf(1 - p)
            s_hi = fit_nom["sigma_ci95_mv"][1]
            m_hi = max(abs(v) for v in fit_nom["mu_ci95_mv"] if v is not None) if all(
                v is not None for v in fit_nom["mu_ci95_mv"]) else None
            targets.append(dict(
                error_rate_target_ASSUMPTION=p, z=round(z, 4),
                differential_mv_point=round(abs(fit_nom["mu_mv"]) + z * fit_nom["sigma_mv"], 3),
                differential_mv_upper95=None if s_hi is None or m_hi is None else round(m_hi + z * s_hi, 3),
                basis="Gaussian extrapolation of the probit fit (not observed at this rate)"))
        fit_nom["differential_at_error_rate"] = targets
    res["probit_fit_nominal_d"] = fit_nom
    res["probit_fit_din"] = fit_din
    trials_per_point = min(e["trials"] for e in per_d)
    res["empirical_resolution"] = dict(
        trials_per_point=trials_per_point,
        smallest_error_rate_resolvable_upper95=None if not trials_per_point else round(rule_of_three_upper(trials_per_point), 6),
        smallest_differential_mv_with_zero_errors_both_polarities=next(
            (d for d in sorted({abs(e["nominal_d_mv"]) for e in per_d if e["nominal_d_mv"]})
             if all(e.get("errors") == 0 and e["no_definite_polarity"] == 0 for e in per_d if abs(e["nominal_d_mv"]) >= d)), None),
    )
    # controls: mismatch must actually act (replicas at one point disagree somewhere)
    disagree = 0
    for d in M.D_MV:
        for s in {r["sample_index"] for r in rows}:
            decs = {r["decided"] for r in rows if r["nominal_d_mv"] == d and r["sample_index"] == s and r["decided"] in ("0", "1")}
            disagree += len(decs) > 1
    res["control_replica_disagreements"] = disagree
    return res


def summarize_cell(rows: list[dict]) -> dict:
    res: dict = dict(corner=rows[0]["corner"], temp_c=rows[0]["temp_c"])
    res.update(_sample_counts(rows))
    res["n_trials"] = len(rows)
    out = []
    for dref in M.CELL_DVREF_V:
        for kind, levels in (("cell0", M.CELL_SN0_LEVELS_V), ("cell1", M.CELL_SN1_LEVELS_V)):
            for lvl in levels:
                rr = [r for r in rows if r["kind"] == kind and r["ref_offset_v"] == dref and r["sn_level_v"] == lvl]
                n = len(rr)
                kc = sum(1 for r in rr if r["correct"] is True)
                kr = sum(1 for r in rr if r["resolves_in_window"] is True)
                dins = [r["din_v"] * 1e3 for r in rr if r["din_v"] is not None]
                q = sorted(dins)
                out.append(dict(
                    kind=kind, ref_offset_mv=round(dref * 1000), sn_level_v=lvl, trials=n,
                    p_correct=round(kc / n, 6) if n else None, p_correct_ci95=wilson(kc, n),
                    p_resolves_in_window=round(kr / n, 6) if n else None, p_resolves_in_window_ci95=wilson(kr, n),
                    din_mean_mv=None if not dins else round(sum(dins) / len(dins), 4),
                    din_std_mv=None if _std(dins) is None else round(_std(dins), 4),
                    din_min_mv=None if not q else round(q[0], 4), din_max_mv=None if not q else round(q[-1], 4)))
    res["per_level"] = out
    # per reference: lowest stored-'1' level from which EVERY swept level at or above it had
    # zero errors (resolves in window, all trials), and the empirical bound that zero errors supports
    base = res["corner"].removesuffix("_mm")
    written = SS.load_phase3_writes().get((base, res["temp_c"]))
    nominal = _nominal_min_resolvable(base, res["temp_c"])
    per_ref = {}
    for dref in M.CELL_DVREF_V:
        lv = sorted((e for e in out if e["kind"] == "cell1" and e["ref_offset_mv"] == round(dref * 1000)),
                    key=lambda e: e["sn_level_v"])
        k = len(lv)
        while k > 0 and lv[k - 1]["p_resolves_in_window"] == 1.0:
            k -= 1
        lo = lv[k]["sn_level_v"] if k < len(lv) else None
        at_half = next((e for e in lv if abs(e["sn_level_v"] - 0.9) < 1e-9), None)
        z = [e for e in out if e["kind"] == "cell0" and e["ref_offset_mv"] == round(dref * 1000)]
        per_ref[f"{round(dref * 1000)}mV"] = dict(
            sn1_lowest_level_all_higher_zero_errors_v=lo,
            sn1_highest_level_with_errors_v=lv[k - 1]["sn_level_v"] if 0 < k <= len(lv) else None,
            zero_error_bound_upper95=None if lo is None else round(rule_of_three_upper(lv[k]["trials"]), 6),
            nominal_global_corner_min_resolvable_v=nominal.get(f"{round(dref * 1000)}mV"),
            phase2_written_1_min_v=written,
            # [pessimistic, optimistic] usable droop at this error resolution (0.05 V level grid)
            usable_droop_v=None if lo is None or written is None else [
                round(written - lo, 4),
                round(written - (lv[k - 1]["sn_level_v"] if k > 0 else lo), 4)],
            p_resolves_at_sn_0p9v=None if at_half is None else at_half["p_resolves_in_window"],
            p_resolves_at_sn_0p9v_ci95=None if at_half is None else at_half["p_resolves_in_window_ci95"],
            stored0_all_resolve=all(e["p_resolves_in_window"] == 1.0 for e in z))
    res["per_reference"] = per_ref
    return res


# ------------------------------------------------------ centred reference (issue #484)
def centred_rows(rep: dict, insts: list[dict] | None = None) -> list[dict]:
    """One row per (Monte Carlo sample, instance) of the centred deck. ``nominal_d_mv``
    is the precharge-referenced input differential of a stored-'0' instance
    (VRBL - reference; empty for stored '1', whose differential the column sets).
    ``insts``: the deck's instances (``M.centred_instances()`` by default; a design
    variant passes its own, issue #507)."""
    vref = M.centred_reference()["reference_v"]
    rows = []
    for c in rep["corners"]:
        mc = c.get("monte_carlo") or {}
        meas = measurements_of(c)
        for i in (M.centred_instances() if insts is None else insts):
            n = i["name"]
            din, dend, tdec = meas.get(f"din_{n}"), meas.get(f"dend_{n}"), meas.get(f"tdec_{n}")
            dec = decided(dend)
            expect = "0" if i["kind"] == "cell0" else "1"
            rows.append(dict(
                corner=c["process"], temp_c=c["temperature_c"], sample_index=mc.get("sample_index"),
                mc_seed=mc.get("seed"), klt_status=c["status"], instance=n, kind=i["kind"],
                ref_offset_v=i["roff"], sn_level_v=i["sn"],
                nominal_d_mv=round((M.G.VRBL_V - vref - i["roff"]) * 1e3, 6) if i["kind"] == "cell0" else "",
                sn_at_enable_v=meas.get(f"vsn_{n}"), replica=i["rep"], din_v=din, dend_v=dend, tdec_s=tdec,
                expected=expect, decided=dec, correct="" if dec not in ("0", "1") else dec == expect,
                resolves_in_window="" if dec not in ("0", "1") else (dec == expect and tdec_in_window(tdec, T_WINDOW_S))))
    return rows


def _dec_stats(rr: list[dict]) -> dict:
    n = len(rr)
    kc = sum(1 for r in rr if r["correct"] is True)
    kr = sum(1 for r in rr if r["resolves_in_window"] is True)
    dins = sorted(r["din_v"] * 1e3 for r in rr if r["din_v"] is not None)
    return dict(trials=n, correct=kc, errors=n - kc, p_correct=round(kc / n, 6) if n else None,
                p_correct_ci95=wilson(kc, n), p_resolves_in_window=round(kr / n, 6) if n else None,
                p_resolves_in_window_ci95=wilson(kr, n),
                error_rate_upper95_zero_errors=round(rule_of_three_upper(n), 6) if n and kc == n else None,
                din_mean_mv=None if not dins else round(sum(dins) / len(dins), 4),
                din_std_mv=None if len(dins) < 2 else round(_std(dins), 4),
                din_min_mv=None if not dins else round(dins[0], 4),
                din_max_mv=None if not dins else round(dins[-1], 4))


def summarize_centred_corner(rows: list[dict], groups: list[dict] | None = None,
                             levels: dict[str, float] | None = None) -> dict:
    """One Q6 corner: the committed reference against that corner's 2a window, the latch
    offset fitted from the stored-'0' sweep, and the decisions at the committed reference.
    ``groups`` / ``levels``: the 2a column groups and the stored-'1' pre-read levels of the
    deck the rows came from (``M.column_groups()`` / ``M.centred_stored1_levels()`` by
    default; a design variant passes its own, issue #507). The reference itself is always
    the committed one."""
    vref = M.centred_reference()["reference_v"]
    gs = M.column_groups() if groups is None else groups
    lv = M.centred_stored1_levels() if levels is None else levels
    base, temp = rows[0]["corner"], rows[0]["temp_c"]
    res: dict = dict(corner=base, temp_c=temp)
    res.update(_sample_counts(rows))
    res["n_trials"] = len(rows)
    res["n_no_definite_polarity"] = sum(1 for r in rows if r["decided"] in ("none", "unresolved"))
    win = {}
    for age in ("fresh", "refresh_bound"):
        g = next(g for g in gs if g["corner"] == base.removesuffix("_mm")
                 and g["temp_c"] == temp and g["age"] == age)
        s1, s0 = g["v_rbl_sense_stored1_v"]["max"], g["v_rbl_sense_stored0_v"]["min"]
        m1, m0 = vref - s1, s0 - vref
        win[age] = dict(stored1_rbl_max_v=s1, stored0_rbl_min_v=s0, separation_v=g["worst_case_separation_v"],
                        passes_2a=g["worst_case_separation_v"] >= M.ROW2A_MIN_SEPARATION_V,
                        stored1_margin_v=m1, stored0_margin_v=m0, half_window_v=min(m1, m0),
                        reference_inside_window=bool(m1 > 0 and m0 > 0))
    res["window_2a_at_reference"] = win
    c0 = [r for r in rows if r["kind"] == "cell0"]
    c1 = [r for r in rows if r["kind"] == "cell1"]
    per_off = []
    groups_nom = []
    for off in [0.0] + [o * 1e-3 for o in M.CENTRED_PROBE_OFFSETS_MV]:
        rr = [r for r in c0 if r["ref_offset_v"] == off]
        k0 = sum(1 for r in rr if r["decided"] == "0")
        k1 = sum(1 for r in rr if r["decided"] == "1")
        per_off.append(dict(ref_offset_mv=round(off * 1000), nominal_d_mv=rr[0]["nominal_d_mv"],
                            decided_0=k0, decided_1=k1,
                            no_definite_polarity=sum(1 for r in rr if r["decided"] not in ("0", "1")),
                            **_dec_stats(rr)))
        if k0 + k1:
            groups_nom.append((rr[0]["nominal_d_mv"], k0, k0 + k1))
    res["per_offset"] = per_off
    defin = [r for r in c0 if r["decided"] in ("0", "1")]
    fit_nom = probit_fit([r["nominal_d_mv"] for r in defin], [1 if r["decided"] == "0" else 0 for r in defin])
    dd = [r for r in defin if r["din_v"] is not None]
    fit_din = probit_fit([round(r["din_v"] * 1e3, 1) for r in dd], [1 if r["decided"] == "0" else 0 for r in dd])
    if fit_nom.get("fit") == "ok":
        fit_nom["goodness_of_fit"] = gof(groups_nom, fit_nom["mu_mv"], fit_nom["sigma_mv"])
    by_pair: dict = {}
    for r in c0:
        if r["decided"] in ("0", "1"):
            by_pair.setdefault((r["sample_index"], r["ref_offset_v"]), set()).add(r["decided"])
    disagree = sum(len(decs) > 1 for decs in by_pair.values())
    res["latch_offset"] = dict(
        basis=("stored-'0' instances only (committed reference + probe offsets): the read device is off, so "
               "the delivered differential is the reference position plus the latch's own offset; the "
               "stored-'1' spread (read-device mismatch, post-enable droop) is NOT folded in"),
        n_decisions=len(defin), probit_fit_nominal_d=fit_nom, probit_fit_din=fit_din,
        replica_disagreements=disagree)
    stored1 = {}
    for key, lvl in lv.items():
        rr = [r for r in c1 if r["sn_level_v"] == lvl]
        sns = sorted(r["sn_at_enable_v"] for r in rr if r["sn_at_enable_v"] is not None)
        wrong_sign = sum(1 for r in rr if r["din_v"] is not None and r["din_v"] > 0)
        stored1[key] = dict(sn_level_v=lvl, **_dec_stats(rr),
                            sn_at_enable_mean_v=None if not sns else round(sum(sns) / len(sns), 5),
                            sn_at_enable_min_v=None if not sns else round(sns[0], 5),
                            sn_at_enable_max_v=None if not sns else round(sns[-1], 5),
                            wrong_sign_fraction=round(wrong_sign / len(rr), 6) if rr else None)
    res["committed_reference"] = dict(stored0=_dec_stats([r for r in c0 if r["ref_offset_v"] == 0.0]), stored1=stored1)
    rbl0 = res["committed_reference"]["stored0"]["din_mean_mv"]
    res["rbl_level_at_reference_v"] = dict(
        stored0=None if rbl0 is None else round(vref + rbl0 * 1e-3, 5),
        stored1={k: (None if v["din_mean_mv"] is None else round(vref + v["din_mean_mv"] * 1e-3, 5))
                 for k, v in stored1.items()},
        basis="mean V(rbl) at the enable instant = reference + mean din (latch attached)")
    return res


def _fit_of(c: dict) -> dict:
    return c["latch_offset"]["probit_fit_nominal_d"]


def centred_worst_case(summ: list[dict]) -> dict:
    """The worst Q6 corner on each axis, with its temperature stated. No pass/fail."""
    fitted = [c for c in summ if _fit_of(c).get("fit") == "ok"]

    def ci_upper(c: dict) -> float:
        return _fit_of(c)["sigma_ci95_mv"][1] if _fit_of(c)["sigma_ci95_mv"][1] is not None else -1.0
    sig = max(fitted, key=lambda c: _fit_of(c)["sigma_mv"]) if fitted else None
    sig_u = max(fitted, key=ci_upper) if fitted else None
    ages = [(c, age, w) for c in summ for age, w in c["window_2a_at_reference"].items()]
    inside = [x for x in ages if x[2]["reference_inside_window"]]
    half = min(inside, key=lambda x: x[2]["half_window_v"]) if inside else None
    outside = [dict(corner=c["corner"], temp_c=c["temp_c"], age=age, stored1_margin_v=w["stored1_margin_v"],
                    stored1_rbl_max_v=w["stored1_rbl_max_v"])
               for c, age, w in ages if not w["reference_inside_window"]]

    def corner_of(c: dict | None) -> dict | None:
        if c is None:
            return None
        return dict(corner=c["corner"], temp_c=c["temp_c"], sigma_mv=_fit_of(c)["sigma_mv"],
                    sigma_ci95_mv=_fit_of(c)["sigma_ci95_mv"],
                    n_decisions=c["latch_offset"]["n_decisions"], n_samples=c["n_samples"])
    s1 = [(c, k, v) for c in summ for k, v in c["committed_reference"]["stored1"].items()
          if v["din_mean_mv"] is not None]
    s1w = max(s1, key=lambda x: x[2]["din_mean_mv"]) if s1 else None
    return dict(
        sigma=corner_of(sig), sigma_by_ci_upper=corner_of(sig_u),
        smallest_2a_half_window_inside_window=None if half is None else dict(
            corner=half[0]["corner"], temp_c=half[0]["temp_c"], age=half[1],
            **{k: half[2][k] for k in ("half_window_v", "stored1_margin_v", "stored0_margin_v")}),
        corners_with_reference_outside_2a_window=outside,
        least_stored1_margin_end_to_end=None if s1w is None else dict(
            corner=s1w[0]["corner"], temp_c=s1w[0]["temp_c"], level=s1w[1], din_mean_mv=s1w[2]["din_mean_mv"],
            p_correct=s1w[2]["p_correct"], wrong_sign_fraction=s1w[2]["wrong_sign_fraction"]),
        basis=("worst = largest fitted sigma / smallest per-state 2a margin at the committed reference among the "
               "corners whose window contains it / every corner where it does not / least negative stored-'1' "
               "differential measured end to end; a report of extremes, not a grade"),
    )


def centred_provenance(rep: dict) -> dict:
    """Provenance of the sharded centred campaign: the ``klt_provenance`` fields, with
    the fleet record (one entry per shard job) where a single-job report has one job id."""
    env = rep.get("environment", {})
    remote = env.get("remote") or {}
    fleet = remote.get("fleet") or []
    stamps = sorted({((f.get("worker_environment") or {}).get("pdk") or {}).get("stamp_text", "unknown") for f in fleet})
    cmps = sorted({((f.get("worker_environment") or {}).get("pdk_stamp_comparison") or {}).get("status", "unknown")
                   for f in fleet})
    return dict(
        klt_status=rep.get("status"), corner_count=rep.get("corner_count"),
        klt_errored=rep.get("errored"), monte_carlo=env.get("monte_carlo"),
        batch_job_ids=[f.get("job_id") for f in fleet] or [remote.get("job_id")],
        batch_fleet=[{k: f.get(k) for k in ("job_id", "state", "exit_code", "resumed", "instance_type",
                                            "lifecycle", "elapsed_seconds", "runner_klt_version")}
                     for f in fleet],
        batch_max_concurrent_jobs=remote.get("max_concurrent_jobs"),
        runner_compatibility=remote.get("runner_compatibility"),
        worker_pdk_stamps=stamps, worker_pdk_stamp_comparisons=cmps,
        netlist_sha256=env.get("netlist_sha256"), models_lib_sha256=env.get("models_lib_sha256"),
        engine_version=env.get("engine_version"),
    )


def centred_summary(rep: dict, summ: list[dict], run_id: str, *, levels: dict[str, float] | None = None,
                    extra: dict | None = None) -> dict:
    """``levels``: the stored-'1' pre-read levels of the deck the report came from
    (``M.centred_stored1_levels()`` by default). ``extra``: further top-level fields of a
    design variant's campaign, written after the fixed ones (issue #507)."""
    return dict(
        run_id=run_id, study="centred", status=PROPOSED_RANGE_STATUS,
        scope=("end-to-end 4-row column + latch at ONE committed centred reference over the Q6 15-point grid "
               "(tt/ss/ff/sf/fs x -40/27/125 C), VDD=1.8 V, sky130 *_mm sections (MC_MM_SWITCH=1); PROPOSED, "
               "not ratified (spec/macro-pass-conditions-q6-fallback-decision.md)"),
        **centred_provenance(rep),
        reference=dict(M.centred_reference(),
                       stored1_pre_read_levels_v=M.centred_stored1_levels() if levels is None else levels),
        assumptions=dict(t_window_s=T_WINDOW_S, resolve_v=RESOLVE_V, c_rbl_f=M.G.C_RBL_F, vrbl_v=M.G.VRBL_V,
                         t_en_after_select_s=M.G.T_EN_S - M.G.T_READ_S, t_stop_s=M.T_STOP_S,
                         transient_start="operating point (no uic); .ic levels held, then released",
                         stored0_sn_level_v=M.CENTRED_SN0_LEVEL_V,
                         probe_offsets_mv=list(M.CENTRED_PROBE_OFFSETS_MV),
                         n_probe_replicas=M.CENTRED_N_PROBE_REPLICAS,
                         n_committed_replicas=M.CENTRED_N_COMMITTED_REPLICAS,
                         latch_input_capacitance_on_top_of_c_rbl=("the latch loads rbl on top of the 10 fF C_RBL "
                                                                  "ASSUMPTION, which already stands for sense-input load"),
                         mismatch_on_all_fets=("PDK switch is global per *_mm section: latch, footer/header, "
                                               "write and read devices all carry Vth mismatch")),
        claims=dict(offset_yield_validated=False, array_level_yield=False, spec_changed=False, row_2e_graded=False,
                    reference_validated=False, supply_tolerance_studied=False, extracted_c_rbl=False,
                    read_device_spread_folded_into_latch_sigma=False),
        worst_case=centred_worst_case(summ),
        corners=summ,
        **(extra or {}),
    )


# ------------------------------------------- row 2e per-decision grade (issue #485)
# Operator ruling r23-gcedram466 (issue #466, PROPOSED decision record): row 2e keeps the
# 6-sigma multiplier (#391) and applies it to EACH stored state's margin at the ONE
# committed reference, `m = min(s0 - V_REF, V_REF - s1) >= 6 sigma`, at every point of the
# Q6 15-point grid. Where V_REF is a point's own midpoint, m = separation / 2 and this is
# the ruling's other wording, `separation >= 12 sigma`; at one reference m <= separation / 2,
# so the per-group half-window is an upper bound on the graded quantity, not the grade.
ROW2E_SIGMA_PER_DECISION = 6.0                       # per stored state, at the committed reference
ROW2E_SEPARATION_SIGMA = 2 * ROW2E_SIGMA_PER_DECISION   # the same criterion on the full separation
ROW2E_AGES = ("fresh", "refresh_bound")
ROW2E_GRADE_PREFIX = "row2e_grade"
# The operating-point and control disclosures apply to this pair of archived summaries.
ROW2E_CENTRED_SHA256 = "5001b407c8ec3f56ab865b1d6d41d84ab34a53e61b869cf367e37c4edee32290"
ROW2E_LOADED_COLUMN_SHA256 = "77dbd0535d8e1d4961319784a74c462676aec5059e6d3fe92ce991cea3047855"
ROW2E_DECISION_RECORD = "spec/row-2e-per-decision-threshold-decision-PROPOSED.md"
ROW2E_Q6_RECORD = "spec/macro-pass-conditions-q6-fallback-decision.md"
ROW2E_COLD_RULING = dict(                             # operator ruling r24-gcedram-cold, option 1 (2026-12-03)
    ruling="r24-gcedram-cold", option=1, target_temp_c=-40, disposition="FAIL",
    issue="#534", url="https://github.com/2AMLogic/sky130-gcedram/issues/534",
    statement=("the -40 C target is kept; the -40 C read failures are design work (#534), not a spec relaxation; "
               "row 2e at -40 C is reported as FAIL, not met"))
ROW2E_C_SN_RECORD = "spec/c-sn-re-ratification-PROPOSED.md"   # proposes the 0.672741 fF the 2a summary used
ROW2E_NEGATIVE_CONTROL = dict(                       # disclosure, README "Row 2e re-grade"
    negative_control="not_declared", campaign="centred",
    statement=("the centred campaign (seed 20261202484, 128 samples per corner) declares no seeded-defect or "
               "mismatch-disabled negative control and no row-specific klt yield report; the control and yield "
               "report cited by the block manifest belong to the earlier four-corner stage-only campaign "
               "(run 20261120T203548Z), not to the campaign graded here"),
    earlier_stage_only_campaign=dict(run_id="20261120T203548Z", scope="four corners, stage only"),
    needed_for="a pass or yield claim; this grade makes neither")
ROW2E_CONSISTENCY_V = 1e-9                           # the campaign's margins vs the 2a summary's


def _sig6(x: float | None) -> float | None:
    """Quantize a transcendental result to 6 significant digits for cross-libm reproducibility."""
    return None if x is None else float(f"{x:.6g}")


def grade_row2e_point(stored0_rbl_min_v: float, stored1_rbl_max_v: float, reference_v: float,
                      sigma_mv: float | None, sigma_ci95_mv: list[float | None] | None,
                      *, complete_sigma_grid: bool = True) -> dict:
    """Per-decision grade of ONE grid point (process x temperature x age) at ``reference_v``.

    ``s0`` = min V(rbl|0) and ``s1`` = max V(rbl|1) at ``t_sense`` (the row 2a quantities);
    the full separation is ``S = s0 - s1``, the per-group half-window ``S / 2``. The graded
    quantity is ``m = min(s0 - V_REF, V_REF - s1)``: <= S / 2, equal to it only where
    ``V_REF`` is this point's midpoint, and NEGATIVE when the reference lies outside the
    window (reported as such, never clamped). Each quantity is compared with its multiple of
    sigma on the point estimate, on the sigma upper 95 % bound (conservative: the larger
    requirement) and on the lower bound (optimistic). On an incomplete grid each available
    estimate bounds the corresponding grid maximum from below. Even without a usable fit,
    a negative measured quantity fails for every nonnegative sigma."""
    s0, s1, vref = stored0_rbl_min_v, stored1_rbl_max_v, reference_v
    k, kk = ROW2E_SIGMA_PER_DECISION, ROW2E_SEPARATION_SIGMA
    sep_mv = (s0 - s1) * 1e3
    half_mv = sep_mv / 2
    m0, m1 = (s0 - vref) * 1e3, (vref - s1) * 1e3
    m = min(m0, m1)
    # Compare the recorded decimal voltages before any binary-float subtraction.
    # Keep the historical float representation of the measurements in the JSON.
    d0, d1, ref = (Decimal(str(v)) for v in (s0, s1, vref))
    span = d0 - d1
    margin = min(d0 - ref, ref - d1)
    quantities = (("separation", span * 1000, kk), ("half_window", span * 500, k),
                  ("per_state_margin", margin * 1000, k), ("full_separation_6sigma", span * 1000, k))
    ci = sigma_ci95_mv or [None, None]
    res: dict = dict(
        stored0_rbl_min_v=s0, stored1_rbl_max_v=s1, reference_v=vref,
        separation_mv=sep_mv, half_window_mv=half_mv,
        group_midpoint_v=(s0 + s1) / 2,
        reference_offset_from_midpoint_mv=(vref - (s0 + s1) / 2) * 1e3,
        stored0_margin_mv=m0, stored1_margin_mv=m1, per_state_margin_mv=m,
        limiting_state="stored0" if d0 - ref <= ref - d1 else "stored1",
        reference_inside_window=bool(m0 > 0 and m1 > 0),
        passes_2a=span >= Decimal(str(M.ROW2A_MIN_SEPARATION_V)),
        sigma_mv=sigma_mv, sigma_ci95_mv=sigma_ci95_mv,
        threshold_6sigma_mv=None, threshold_12sigma_mv=None,
        threshold_6sigma_ci95_mv=[None if s is None else k * s for s in ci],
        threshold_12sigma_ci95_mv=[None if s is None else kk * s for s in ci],
        half_window_ratio=None, per_state_margin_ratio=None,
    )
    for q, measured_mv, mult in quantities:
        for suffix, sigma in (("", sigma_mv), ("_ci_upper", ci[1]), ("_ci_lower", ci[0])):
            lower_bound_mv = Decimal(mult) * Decimal(str(sigma)) if sigma is not None else 0
            if measured_mv < lower_bound_mv:
                passed = False
            elif complete_sigma_grid and sigma is not None:
                passed = True
            else:
                passed = None
            res[f"{q}_pass{suffix}"] = passed
    if sigma_mv is None:
        return res
    res["threshold_6sigma_mv"], res["threshold_12sigma_mv"] = k * sigma_mv, kk * sigma_mv
    res["half_window_ratio"] = half_mv / (k * sigma_mv)
    res["per_state_margin_ratio"] = m / (k * sigma_mv)
    return res


def row2e_run_id() -> str:
    """A new run id in the repository's UTC form (``20261202T030351Z``): every grade is a NEW file."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_new_json(path: Path, doc: dict) -> bool:
    """Publish ``doc`` at ``path`` atomically and without overwrite (append-only evidence): the
    bytes are written to a private temp file in the same directory, then hard-linked to ``path``,
    which fails if ``path`` exists, so concurrent writers cannot replace each other and a reader
    never sees a partial file. False (nothing published) for the writer that loses the race."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(doc, indent=1) + "\n")
        try:
            os.link(tmp, path)
        except FileExistsError:
            print(f"refusing to overwrite existing evidence file {path}", file=sys.stderr)
            return False
        return True
    finally:
        os.unlink(tmp)


def grade_row2e_from_files(centred_summary: Path, loaded_column_summary: Path, *, run_id: str,
                           expected_sha256: tuple[str, str] | None = None,
                           variant: dict | None = None) -> dict:
    """Grade the two archived summaries whose campaign conditions are reported in row 2e.
    ``expected_sha256``: the ``(centred, loaded-column)`` digests the two inputs must carry;
    the archived #484 / #485 pair by default, a design variant's own pair otherwise (issue
    #507). ``variant``: the variant's declaration, recorded in the grade."""
    want_centred, want_loaded = expected_sha256 or (ROW2E_CENTRED_SHA256, ROW2E_LOADED_COLUMN_SHA256)

    def read_input(path: Path, expected_sha256: str) -> tuple[dict, dict]:
        resolved = path.resolve()
        data = resolved.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected_sha256:
            raise ValueError(f"{path.name}: expected committed SHA-256 {expected_sha256}, got {digest}")
        doc = json.loads(data)
        source_path = resolved.relative_to(M.REPO) if resolved.is_relative_to(M.REPO) else path
        return doc, dict(path=str(source_path), sha256=digest, run_id=doc["run_id"])

    centred, centred_source = read_input(centred_summary, want_centred)
    loaded, loaded_source = read_input(loaded_column_summary, want_loaded)
    if variant is not None and centred.get("design_variant"):
        variant = dict(variant, declared_in_centred_summary=centred["design_variant"])
    loaded_source["c_sn_ff"] = loaded["assumptions"]["c_sn_ff"]
    groups = [g for g in loaded["groups"] if g["scope"] == "column_all_rows"]
    return grade_row2e_centred(centred, groups, run_id=run_id,
                               sources=dict(centred_summary=centred_source, loaded_column_summary=loaded_source),
                                variant=variant)


def _row2e_fit_problem(c: dict) -> str | None:
    fit = c["latch_offset"]["probit_fit_nominal_d"]
    if fit.get("fit") != "ok":
        return "offset_fit_not_identifiable"
    sigma, ci = fit.get("sigma_mv"), fit.get("sigma_ci95_mv")
    if sigma is None or not ci or len(ci) != 2 or any(v is None for v in ci) or not 0 < ci[0] <= sigma <= ci[1]:
        return "sigma_interval_open"
    if c.get("missing_values"):
        return "missing_values"
    if c.get("n_failed_samples"):
        return "failed_samples"
    if c.get("n_no_definite_polarity"):
        return "unresolved_trials"
    return None


def _row2e_corner(key: tuple[str, int], c: dict, by_group: dict, vref: float, fit_problem: str | None,
                  worst_sigma: float | None, worst_bounds: list[float] | None, complete_sigma_grid: bool) -> dict:
    """Retain this corner's measured fit and grade its two ages on the common sigma basis."""
    base, temp = key[0].removesuffix("_mm"), key[1]
    fit = c["latch_offset"]["probit_fit_nominal_d"]
    points = {}
    for age in ROW2E_AGES:
        g = by_group[(base, temp, age)]
        s1, s0 = g["v_rbl_sense_stored1_v"]["max"], g["v_rbl_sense_stored0_v"]["min"]
        w = c["window_2a_at_reference"][age]
        for name, value in (("stored1_margin_v", vref - s1), ("stored0_margin_v", s0 - vref),
                            ("separation_v", s0 - s1)):
            if w.get(name) is None or abs(w[name] - value) > ROW2E_CONSISTENCY_V:
                raise ValueError(f"centred summary and the loaded-column summary disagree at {key[0]}/{temp} C "
                                 f"{age}: {name} {w.get(name)} vs {value}")
        points[age] = grade_row2e_point(s0, s1, vref, worst_sigma, worst_bounds,
                                        complete_sigma_grid=complete_sigma_grid)

    def decisions(x: dict) -> dict:
        result = {k: x[k] for k in ("trials", "correct", "errors", "p_correct", "p_correct_ci95",
                                    "wrong_sign_fraction", "din_mean_mv", "din_min_mv", "din_max_mv")
                  if x.get(k) is not None}
        trials, errors = x.get("trials"), x.get("errors")
        if trials and errors is not None:
            result["error_rate_ci95"] = wilson(errors, trials)
            if errors == 0:
                result["error_rate_upper95_zero_errors"] = _sig6(rule_of_three_upper(trials))
        return result

    cr = c.get("committed_reference") or {}
    flags = [p["per_state_margin_pass"] for p in points.values()]
    return dict(
        corner=key[0], temp_c=temp, supply_v=M.VDD_V, base_corner=base,
        n_samples=c["n_samples"], n_failed_samples=c["n_failed_samples"],
        failed_sample_indices=list(c.get("failed_sample_indices") or []), distinct_seeds=c["distinct_seeds"],
        missing_values=c.get("missing_values"), n_no_definite_polarity=c.get("n_no_definite_polarity"),
        latch_offset=dict(n_decisions=c["latch_offset"]["n_decisions"], fit=fit.get("fit"), sigma_mv=fit.get("sigma_mv"),
                          sigma_ci95_mv=fit.get("sigma_ci95_mv"), mu_mv=fit.get("mu_mv"),
                          mu_ci95_mv=fit.get("mu_ci95_mv"), goodness_of_fit=fit.get("goodness_of_fit"),
                          basis=c["latch_offset"].get("basis")),
        end_to_end_at_reference=dict(stored0=decisions(cr.get("stored0") or {}),
                                     stored1={lvl: decisions(v) for lvl, v in (cr.get("stored1") or {}).items()}),
        fit_gradeable=fit_problem is None, gradeable=None not in flags,
        not_gradeable_reason=(fit_problem or "worst_corner_unknown") if None in flags else None,
        points=points,
        corner_grade=("fail" if False in flags else "not_gradable" if None in flags else "pass"),
    )


def grade_row2e_centred(summary: dict, groups: list[dict], *, run_id: str, sources: dict | None = None,
                        variant: dict | None = None) -> dict:
    """Grade row 2e in its per-decision form on the Q6 15-point grid: #484's committed centred
    summary (per-corner sigma and the reference) joined with the 30 ``column_all_rows`` groups
    of the committed 2a summary. Pure -- nothing is read or written; the CLI passes the file
    provenance in ``sources``. Refuses (ValueError) a summary that is not the committed
    reference over the full grid, so a restricted-set study is never graded as the Q6 grid.
    ``variant`` (issue #507): the declaration of a design variant whose own two summaries
    are graded the same way at the same reference; it is recorded as ``design_variant``."""
    if summary.get("study") != "centred":
        raise ValueError(f"not a centred-reference summary (study {summary.get('study')!r}): row 2e is graded "
                         "only at the committed reference")
    reference = dict(summary["reference"])
    vref = reference["reference_v"]
    committed = M.centred_reference()["reference_v"]
    if vref != committed:
        raise ValueError(f"summary reference {vref} V is not the committed reference {committed} V")
    corners = {(c["corner"], c["temp_c"]): c for c in summary["corners"]}
    if len(corners) != len(summary["corners"]) or sorted(corners) != sorted(M.CENTRED_CORNERS):
        raise ValueError(f"summary covers {len(corners)} corner(s), not the Q6 15-point grid "
                         f"({len(M.CENTRED_CORNERS)} corners): row 2e is graded on the full grid")
    by_group = {(g["corner"], g["temp_c"], g["age"]): g for g in groups}
    problems = {key: _row2e_fit_problem(c) for key, c in corners.items()}
    fits = [c["latch_offset"]["probit_fit_nominal_d"] for key, c in corners.items() if problems[key] is None]
    worst_sigma = max((f["sigma_mv"] for f in fits), default=None)
    # Maximize each endpoint separately: the widest upper bound can be at a different corner.
    worst_bounds = [max(f["sigma_ci95_mv"][i] for f in fits) for i in (0, 1)] if fits else None
    complete = len(fits) == len(corners)
    out = [_row2e_corner(key, corners[key], by_group, vref, problems[key], worst_sigma, worst_bounds, complete)
           for key in M.CENTRED_CORNERS]
    pts = [(c, age, p) for c in out for age, p in c["points"].items()]
    fitted = [c for c in out if c["fit_gradeable"]]
    ratio_points = [x for x in pts if x[2]["per_state_margin_ratio"] is not None]

    def verdict(flag: str, points: list) -> str:
        flags = {p[flag] for _, _, p in points}
        if False in flags:
            return "FAIL"
        return "PASS" if flags == {True} else "NOT_GRADABLE"

    def short(c: dict, age: str, p: dict) -> dict:
        return dict(corner=c["corner"], temp_c=c["temp_c"], age=age, limiting_state=p["limiting_state"],
                    per_state_margin_mv=p["per_state_margin_mv"], half_window_mv=p["half_window_mv"],
                    separation_mv=p["separation_mv"], sigma_mv=p["sigma_mv"],
                    per_state_margin_ratio=p["per_state_margin_ratio"],
                    shortfall_mv=(None if p["threshold_6sigma_mv"] is None
                                  else p["threshold_6sigma_mv"] - p["per_state_margin_mv"]),
                    reference_inside_window=p["reference_inside_window"])

    def corner_of(c: dict) -> dict:
        f = c["latch_offset"]
        return dict(corner=c["corner"], temp_c=c["temp_c"], sigma_mv=f["sigma_mv"], sigma_ci95_mv=f["sigma_ci95_mv"],
                    mu_mv=f["mu_mv"], n_decisions=f["n_decisions"], n_samples=c["n_samples"])

    def at(items: list, key) -> dict | None:
        return short(*min(items, key=lambda x: key(x[2]))) if items else None

    grade = dict(
        point=verdict("per_state_margin_pass", pts), ci_upper=verdict("per_state_margin_pass_ci_upper", pts),
        ci_lower=verdict("per_state_margin_pass_ci_lower", pts),
        n_points_pass=sum(1 for *_x, p in pts if p["per_state_margin_pass"] is True),
        n_points_fail=sum(1 for *_x, p in pts if p["per_state_margin_pass"] is False),
        n_points_not_gradable=sum(1 for *_x, p in pts if p["per_state_margin_pass"] is None),
        n_points_pass_ci_upper=sum(1 for *_x, p in pts if p["per_state_margin_pass_ci_upper"] is True),
        n_points_fail_ci_upper=sum(1 for *_x, p in pts if p["per_state_margin_pass_ci_upper"] is False),
        n_points_pass_ci_lower=sum(1 for *_x, p in pts if p["per_state_margin_pass_ci_lower"] is True),
        n_points_fail_ci_lower=sum(1 for *_x, p in pts if p["per_state_margin_pass_ci_lower"] is False),
        n_points_separation_pass=sum(1 for *_x, p in pts if p["separation_pass"] is True),
        n_points_half_window_pass=sum(1 for *_x, p in pts if p["half_window_pass"] is True),
        smallest_2a_passing_separation_vs_6sigma=verdict("full_separation_6sigma_pass",
                                                         [x for x in pts if x[2]["passes_2a"]]),
        failing_points=[short(*x) for x in pts if x[2]["per_state_margin_pass"] is False],
        not_gradable_points=[dict(corner=c["corner"], temp_c=c["temp_c"], age=age,
                                  reason=c["not_gradeable_reason"])
                             for c, age, p in pts if p["per_state_margin_pass"] is None],
        basis=("the grade is the point estimate over all 30 grid points, a fail at any one of them failing the "
               "row; ci_upper uses the largest of the individual 95 % upper bounds over the grid, ci_lower "
               "the largest lower bound. An incomplete set of usable fits leaves the row NOT_GRADABLE "
               "unless some other point already fails it"),
    )
    if not complete:
        grade["basis"] = ("Each available maximum (sigma estimate, lower endpoint, upper endpoint) bounds the "
                          "corresponding full-grid maximum from below. Every measured point below its known "
                          "requirement fails. With no usable fit, a negative margin still fails. Other points "
                          "are ungraded until the full-grid requirement is known.")
    sig = max(fitted, key=lambda c: c["latch_offset"]["sigma_mv"]) if fitted else None
    sig_u = max(fitted, key=lambda c: c["latch_offset"]["sigma_ci95_mv"][1]) if fitted else None

    def sigma_range(temp: int) -> list[float] | None:
        at_t = [c["latch_offset"]["sigma_mv"] for c in fitted if c["temp_c"] == temp]
        return [min(at_t), max(at_t)] if at_t else None

    def worst_decisions(key) -> dict | None:
        """The corner with the lowest end-to-end P(correct) at the committed reference for a
        stored state (per stored-'1' level where there are several), with that state's figures."""
        rows = [(c, lvl, v) for c in out for lvl, v in key(c).items() if v.get("p_correct") is not None]
        if not rows:
            return None
        c, lvl, v = min(rows, key=lambda x: x[2]["p_correct"])
        return dict(corner=c["corner"], temp_c=c["temp_c"], level=lvl, **v)

    return dict(
        run_id=run_id, study="row2e_grade", status=PROPOSED_RANGE_STATUS,
        scope=("row 2e in its per-decision form (issue #466, ruling r23-gcedram466, PROPOSED) graded at the "
               "committed centred reference on the Q6 15-point grid (tt/ss/ff/sf/fs x -40/27/125 C), VDD = 1.8 V, "
               "both fresh and refresh-bound, sky130 *_mm sections; PROPOSED, not ratified: a grade against a "
               "PROPOSED criterion, provisional until both keys sign"),
        criterion=dict(
            form="m_i = min(V(rbl|0)_min - V_REF, V_REF - V(rbl|1)_max) >= 6 sigma at every grid point i "
                 "(process x temperature x age); m_i is the row 2a sense level of that state against the ONE "
                 "committed reference, sigma the largest fitted input-referred latch offset sigma over all 15 corners",
            sigma_basis=(f"Stored-'0' probe sweep with the bitline precharged to {M.G.VRBL_V:g} V and the "
                         "reference swept through the decision transition near 0.90 V input common mode. "
                         f"The signed margins use the fixed {vref:g} V reference. At its nominal stored-'0' "
                         f"common mode of {(M.G.VRBL_V + vref) / 2:.4f} V, the trials measure decision probability."),
            sigma_per_decision=ROW2E_SIGMA_PER_DECISION, separation_sigma=ROW2E_SEPARATION_SIGMA,
            decision_record=ROW2E_DECISION_RECORD, grid_record=ROW2E_Q6_RECORD,
            half_window_vs_per_state_margin=("half_window = separation / 2 >= 6 sigma, equivalently separation >= "
                                             "12 sigma, is the margin a reference at the point's OWN midpoint would "
                                             "leave; it is an upper bound on m_i, equal to it only where V_REF is that "
                                             "midpoint. The graded quantity is m_i at the one committed reference"),
            conservative_direction=("pass_ci_upper compares with 6 x sigma at the 95 % upper bound (the larger "
                                    "requirement), pass_ci_lower with the lower bound; the grade is the point estimate"),
            thresholds_fixed_before_results=("the 6-sigma multiplier (2026-10-09, #391 kept it) and the "
                                             "per-decision form (2026-12-01, #466) both precede this grade; neither "
                                             "was fitted to it"),
        ),
        reference=reference,
        grid=dict(process=list(M.CENTRED_PROCESSES), temperature_c=list(M.CENTRED_TEMPS_C), supply_v=M.VDD_V,
                  ages=list(ROW2E_AGES), n_corners=len(out), n_points=len(pts), c_rbl_f=M.G.C_RBL_F,
                  rule="Q6 fallback (r19-q292): grade on the full 15-point grid, report the fs/-40 C failures as failures"),
        operator_disposition=dict(
            ROW2E_COLD_RULING,
            n_points_at_target_temp=sum(1 for c, _a, _p in pts if c["temp_c"] == ROW2E_COLD_RULING["target_temp_c"]),
            n_points_fail_at_target_temp=sum(1 for c, _a, p in pts if c["temp_c"] == ROW2E_COLD_RULING["target_temp_c"]
                                             and p["per_state_margin_pass"] is False)),
        sources=sources or {},
        storage_node_capacitance=dict(
            c_sn_ff=((sources or {}).get("loaded_column_summary") or {}).get("c_sn_ff"),
            source="sources.loaded_column_summary (its assumptions.c_sn_ff): the storage-node extraction the "
                   "2a sense levels, and so every margin here, were generated with, fresh and refresh-bound",
            proposed_by=ROW2E_C_SN_RECORD,
            status="PROPOSED, not ratified: 0.672741 fF is the proposed single-cell extraction (#244)",
            not_the_ratified_retention_value=("the ratified retention budget carries 1.106463 fF ASSUMED and "
                                              "retention-refresh-budget.md carries 0.605354 fF extracted; neither "
                                              "generated these sense levels"),
            not_the_bitline_load="c_rbl_f in grid is the 10 fF bitline ASSUMPTION, a different quantity"),
        negative_control=ROW2E_NEGATIVE_CONTROL,
        provenance={k: summary[k] for k in ("klt_status", "corner_count", "klt_errored", "monte_carlo", "batch_job_ids",
                                            "worker_pdk_stamp_comparisons", "netlist_sha256", "models_lib_sha256",
                                            "engine_version") if summary.get(k) is not None},
        grade=grade,
        worst_case=dict(
            sigma=corner_of(sig) if sig else None, sigma_by_ci_upper=corner_of(sig_u) if sig_u else None,
            temperature_c=sig["temp_c"] if sig else None,
            sigma_range_by_temperature_c_mv={str(t): sigma_range(t) for t in M.CENTRED_TEMPS_C},
            per_state_margin=at(pts, lambda p: p["per_state_margin_mv"]),
            per_state_margin_ratio_inside_window=at([x for x in ratio_points if x[2]["reference_inside_window"]],
                                                    lambda p: p["per_state_margin_ratio"]),
            per_state_margin_ratio_best=at(ratio_points, lambda p: -p["per_state_margin_ratio"]),
            half_window=at(pts, lambda p: p["half_window_mv"]),
            half_window_passing_2a=at([x for x in pts if x[2]["passes_2a"]], lambda p: p["half_window_mv"]),
            end_to_end_at_reference=dict(
                stored0=worst_decisions(lambda c: {"stored0": c["end_to_end_at_reference"]["stored0"]}),
                stored1=worst_decisions(lambda c: c["end_to_end_at_reference"]["stored1"])),
            basis=("worst = largest fitted sigma (its temperature stated) / smallest per-state margin at the "
                   "committed reference over the grid / smallest margin-to-6-sigma ratio among the points whose "
                   "window contains the reference / largest ratio any point reaches / smallest per-group "
                   "half-window, over the grid and over the groups that pass row 2a / lowest end-to-end P(correct) "
                   "at the committed reference per stored state"),
        ),
        unresolved_tail=dict(
            statement=("At a margin of six sigma, Phi(-6) is the one-sided error probability for a zero-mean "
                       "Gaussian offset. This extrapolation omits the fitted systematic offset mu."),
            model_one_sided_error_at_threshold=_sig6(_phi(-ROW2E_SIGMA_PER_DECISION)),
            empirical_resolution=dict(
                source="corners[].end_to_end_at_reference",
                basis="Each corner, stored state and pre-read level has its own error count, trial count and "
                      "two-sided 95 % Wilson error-rate interval. Only zero observed errors in a nonempty "
                      "condition give the exact one-sided 95 % upper bound 1 - 0.05^(1/trials). "
                      "The stored-'0' probe sweep supplies the latch fit."),
            goodness_of_fit_exceptions=[
                dict(corner=c["corner"], temp_c=c["temp_c"], pearson_chi2=g["pearson_chi2"], dof=g["dof"],
                     chi2_per_dof=round(g["pearson_chi2"] / g["dof"], 4) if g["dof"] else None,
                     note="Pearson chi-square per dof above 2: the normal offset model is questioned at this corner")
                for c in out for g in [c["latch_offset"]["goodness_of_fit"]]
                if g and g.get("dof") and g["pearson_chi2"] / g["dof"] > 2],
            not_in_sigma=[
                "read-device mismatch and the post-enable droop of the stored-'1' read: the sigma is the latch's "
                "own offset (stored-'0' sweep); the stored-'1' decision at the committed reference is reported "
                "end to end per corner (end_to_end_at_reference) and is NOT folded into sigma",
                "the reference generator's offset: the reference is an ideal source",
                "C_RBL is the 10 fF ASSUMPTION with ideal precharge and drivers; no extracted bitline, no supply axis",
                "one latch, first-pass sizes; a different latch or reference has a different sigma and window",
            ],
        ),
        claims=dict(row_2e_graded=True, offset_yield_validated=False, array_level_yield=False,
                    reference_validated=False, ratified=False, threshold_lowered=False,
                    operating_range_narrowed=False, status_flipped_to_ratified=False,
                    read_device_spread_folded_into_latch_sigma=False, extracted_c_rbl=False,
                    supply_tolerance_studied=False),
        corners=out,
        **({"design_variant": variant} if variant is not None else {}),
    )


def grade_row2e_main(argv: list[str]) -> int:
    """``grade-row2e <centred_summary.json> [--run-id ID] [--out-dir DIR]``: grade row 2e from the
    committed centred summary and write ``row2e_grade_<RUN_ID>.json`` as a NEW file next to
    it (exit 2 rather than overwrite; exit 1 and nothing written when either input differs
    from the archived campaign).

    A DESIGN VARIANT's campaign (issue #507) is graded with ``--loaded-column-summary``,
    ``--input-sha256 CENTRED,LOADED`` and ``--design-variant ID`` together: its own two
    summaries at the digests the variant's record pins, so nothing is graded against the
    archived baseline pair by accident. Same criterion, same committed reference; the output
    is ``row2e_grade_<ID>_<RUN_ID>.json``."""
    ap = argparse.ArgumentParser(prog="analyze_sense_mismatch.py grade-row2e",
                                 description="Grade spec row 2e (per-decision form, issue #466) at the committed "
                                             "centred reference on the Q6 15-point grid (issue #485).")
    ap.add_argument("centred_summary", type=Path, help="results/centred_summary_<RUN_ID>.json of #484's campaign")
    ap.add_argument("--run-id", default=None, help="run id of the grade file (default: the current UTC stamp)")
    ap.add_argument("--out-dir", type=Path, default=None, help="output directory (default: next to the summary)")
    ap.add_argument("--loaded-column-summary", type=Path, default=None,
                    help="results/summary_<RUN_ID>.json of a design variant's own row-2a campaign (issue #507); "
                         "the committed 2a summary by default")
    ap.add_argument("--input-sha256", default=None, metavar="CENTRED,LOADED",
                    help="expected SHA-256 of a design variant's two inputs, CENTRED,LOADED (64 hex digits each); "
                         "the archived #484/#485 pair by default")
    ap.add_argument("--design-variant", default=None, metavar="ID",
                    help="design variant being graded (issue #507): recorded in the grade and in the file name")
    a = ap.parse_args(argv)
    variant_options = (bool(a.design_variant), bool(a.loaded_column_summary), bool(a.input_sha256))
    if any(variant_options) and not all(variant_options):
        print("--design-variant, --loaded-column-summary and --input-sha256 name a design variant's grade "
              "together: give all three or none", file=sys.stderr)
        return 2
    parts = a.input_sha256.split(",") if a.input_sha256 else []
    if parts and (len(parts) != 2 or not all(len(p) == 64 and all(c in "0123456789abcdef" for c in p) for p in parts)):
        print("--input-sha256 takes two 64-hex-digit SHA-256 digests, CENTRED,LOADED", file=sys.stderr)
        return 2
    run_id = a.run_id or row2e_run_id()
    prefix = f"{ROW2E_GRADE_PREFIX}_{a.design_variant}" if a.design_variant else ROW2E_GRADE_PREFIX
    out = (a.out_dir or a.centred_summary.parent) / f"{prefix}_{run_id}.json"
    if not check_new_outputs(out):
        return 2
    variant = None
    if a.design_variant:
        variant = dict(id=a.design_variant, issue="#507",
                       statement=("a DESIGN VARIANT's two summaries graded with the unchanged row 2e criterion at the "
                                  "committed reference; not the baseline design, not adopted, and no spec value"))
        variant["input_sha256"] = dict(centred_summary=parts[0], loaded_column_summary=parts[1])
    try:
        grade = grade_row2e_from_files(a.centred_summary, a.loaded_column_summary or M.LOADED_COLUMN_SUMMARY,
                                       run_id=run_id, expected_sha256=tuple(parts) if parts else None,
                                       variant=variant)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        print(f"row 2e grade not produced from {a.centred_summary}: {e}", file=sys.stderr)
        return 1
    if not write_new_json(out, grade):
        return 2
    g = grade["grade"]
    print(f"wrote {out.name}: row 2e {g['point']} at V_ref = {grade['reference']['reference_v']} V "
          f"({g['n_points_fail']} of {grade['grid']['n_points']} grid points below 6 sigma)")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["grade-row2e"]:                     # issue #485: the row 2e grade mode
        return grade_row2e_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report", type=Path, help="results/klt_report_[cell_]<RUN_ID>.json[.gz]")
    a = ap.parse_args(argv)
    kind = ("centred" if a.report.name.startswith("klt_report_centred_") else
            "cell" if a.report.name.startswith("klt_report_cell_") else "stage")
    tag = {"centred": "klt_report_centred_", "cell": "klt_report_cell_", "stage": "klt_report_"}[kind]
    run_id = report_run_id(a.report, tag)
    prefix = {"centred": "centred", "cell": "mismatch_cell", "stage": "mismatch"}[kind]
    pts_csv = a.report.with_name(f"{prefix}_points_{run_id}.csv")
    sum_json = a.report.with_name(f"{prefix}_summary_{run_id}.json")
    if not check_new_outputs(pts_csv, sum_json):
        return 2
    try:
        rep = load_json(a.report)
    except (OSError, ValueError, EOFError) as e:
        print(f"unreadable report {a.report}: {e}: results not produced", file=sys.stderr)
        return 1
    corners = rep.get("corners") or []
    if "error" in rep or not corners or all(c.get("status") != "pass" for c in corners):
        print(f"report has no passing sample (status {rep.get('status')!r}): results not produced", file=sys.stderr)
        return 1
    if not all(c.get("monte_carlo") for c in corners):
        print("report is not a Monte Carlo report: results not produced", file=sys.stderr)
        return 1
    rows = centred_rows(rep) if kind == "centred" else sample_rows(rep, kind)
    write_dict_csv(pts_csv, rows)
    by: dict[tuple[str, int], list[dict]] = {}
    for r in rows:
        by.setdefault(_corner_key(r), []).append(r)
    env = rep.get("environment", {})
    cs = {"centred": M.CENTRED_CORNERS, "stage": M.STAGE_CORNERS, "cell": M.CELL_CORNERS}[kind]
    order = {k: i for i, k in enumerate(cs)}
    if kind == "centred":
        summ = [summarize_centred_corner(v) for k, v in sorted(by.items(), key=lambda kv: order.get(kv[0], 99))]
        write_summary_json(sum_json, centred_summary(rep, summ, run_id))
        print(f"wrote {pts_csv.name} and {sum_json.name}")
        return 0
    summ = [summarize_stage_corner(v) if kind == "stage" else summarize_cell(v)
            for k, v in sorted(by.items(), key=lambda kv: order.get(kv[0], 99))]
    summary = dict(
        run_id=run_id, study=kind,
        status=PROPOSED_RANGE_STATUS,
        scope=("latch input-referred offset, stage-only, at " if kind == "stage" else
               "end-to-end cell+column+latch at the least-margin corner ")
        + ", ".join(f"{p}/{t}C" for p, t in cs) + ", VDD=1.8 V, sky130 *_mm sections (MC_MM_SWITCH=1)",
        **klt_provenance(rep, pre_batch=dict(klt_errored=rep.get("errored"), monte_carlo=env.get("monte_carlo"))),
        assumptions=dict(t_window_s=T_WINDOW_S, resolve_v=RESOLVE_V, c_rbl_f=M.G.C_RBL_F, vrbl_v=M.G.VRBL_V,
                         t_en_after_select_s=M.G.T_EN_S - M.G.T_READ_S, t_stop_s=M.T_STOP_S,
                         error_rate_targets_ASSUMPTION=ERROR_RATE_TARGETS,
                         mismatch_on_all_fets="PDK switch is global per *_mm section: latch, footer/header"
                                              + ("" if kind == "stage" else ", write and read devices") + " all carry Vth mismatch"),
        claims=dict(offset_yield_validated=False, array_level_yield=False, spec_changed=False,
                    supply_tolerance_studied=False, extracted_c_rbl=False,
                    read_device_spread_folded_into_latch_sigma=False),
        corners=summ,
    )
    write_summary_json(sum_json, summary)
    print(f"wrote {pts_csv.name} and {sum_json.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
