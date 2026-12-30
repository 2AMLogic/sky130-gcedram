#!/usr/bin/env python3
"""Reduce full-sampling cold-corner fleet reports to a new candidate CSV.

Run from the submission directory with the collected artifacts in place.
Validate a complete, disjoint campaign (or the three worker preflight probes)
before publishing any rows. The caller archives the input reports and artifacts
and appends the validated campaign separately.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_variant_requests as Q
import reduce_column_results as D
import run_variants as RV
from gen_variant_requests import G, V
from _evidence_common import ngspice_version_problems

EXPECTED_TAGS = {G.tag(p) for p in G.PATTERNS}


def measurements(corner, wave, knobs, age, sel, *, phase2_comparison=False):
    """Adapt a klt waveform to the original runner's ten wrdata columns."""
    diagnostics = corner["measurements"]
    if (len(diagnostics) != len(EXPECTED_TAGS)
            or {m.get("case") for m in diagnostics} != EXPECTED_TAGS):
        raise ValueError("duplicate, missing or unexpected measurement case")
    rbl_at_sense = {}
    for m in diagnostics:
        case = m["case"]
        if m["name"] != f"rbl_sense_{case}" or m["status"] != "pass":
            raise ValueError(f"invalid sense measurement for {case}")
        rbl_at_sense[case] = m["value"]
    if corner.get("waveform_decimate", 1) != 1 or wave["plotname"] != "Transient Analysis":
        raise ValueError("expected a full-sampling transient")
    names = [v["name"] for v in wave["variables"]]
    want = {"time", *(v for p in G.PATTERNS for v in Q.vectors(p))}
    if len(names) != len(want) or set(names) != want:
        raise ValueError("duplicate, missing or unexpected waveform vector")
    if any(v["index"] != i for i, v in enumerate(wave["variables"])):
        raise ValueError("waveform vector index mismatch")
    points = wave["points"]
    if len(points) < G.R.MIN_TIMEPOINTS or any(len(pt) != len(names) for pt in points):
        raise ValueError("incomplete waveform samples")
    cols = dict(zip(names, zip(*points, strict=True), strict=True))
    if any(not math.isfinite(x) for col in cols.values() for x in col):
        raise ValueError("non-finite waveform")
    P = G.params(knobs)
    t = cols["time"]
    t_read = G.read_time(P, age)
    if t[0] != 0 or any(not 0 < b - a <= G.TMAX_S * (1 + 1e-8) for a, b in zip(t, t[1:])):
        raise ValueError("incomplete or unordered time axis")
    G.R.check_complete(t, G.R.case_tstop(P, t_read))
    out = {}
    for p in G.PATTERNS:
        data = [t] + [cols[v] for v in Q.vectors(p)]
        # The positive terminal of the per-copy ammeter faces the wordline.
        # measure() itself negates the original wordline-source currents.
        data[6:] = [[-i for i in col] for col in data[6:]]
        m = G.R.measure(data, P, t_read, sel, knobs["t_sense_s"])
        m["v_sn_sel_sense_v"] = RV.interp_at(t, data[1 + sel], t_read + knobs["t_sense_s"])
        if not math.isclose(m["v_rbl_sense_v"], rbl_at_sense[G.tag(p)], abs_tol=1e-9):
            raise ValueError(f"waveform does not match sense measurement for {G.tag(p)}")
        if phase2_comparison:
            # Phase 2 (#302) recorded the time to VRBL - 0.1 V. Only the
            # separate comparison file uses this definition.
            m["latency_s"] = G.R.first_below(t, data[5], t_read, P["VRBL"] - G.R.DV_LATENCY_V)
            m["latency_reason"] = "" if m["latency_s"] is not None else "absolute threshold not reached"
        out[p] = m
    return out


def read_reports(paths, run_id, probes, phase2_comparison=False):
    c_sn_f = G.c_sn_farads()
    expected = set()
    decks = {}
    for vid, age, sel, points in Q.jobs(probes):
        if phase2_comparison and vid != "baseline":
            continue
        name, deck, _ = Q.render(vid, age, sel, points, c_sn_f)
        decks[name] = vid, age, sel, hashlib.sha256(deck.encode()).hexdigest()
        for c, t in points:
            expected.add((name, c, t))
    seen = set()
    errors = []
    rows = []
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    git_sha = RV.repo_git_sha(G.REPO)
    for path in paths:
        try:
            report = json.loads(path.read_bytes())
            prov = D.gate(report)
            worker = report["environment"]["remote"]["worker_environment"]
            if (report["environment"]["backend"]["resolved"] != "batch"
                    or ngspice_version_problems(worker.get("simulator", {}).get("version_banner") or "")
                    or prov["client_klt_version"] != "0.10.0" or prov["runner_klt_version"] == "unknown"
                    or prov["job_id"] == "unknown" or report["environment"]["engine_version"] != "47"):
                raise ValueError("missing worker provenance or unexpected client/simulator version")
            netlist = report["netlist"]
            if netlist["path"] is None and netlist.get("scope") == "external":
                # klt omits paths outside the checkout. Resolve the generated
                # deck by hash and still check each corner against its grid.
                names = [name for name, deck in decks.items()
                         if deck[3] == report["environment"]["netlist_sha256"]]
                if len(names) != 1:
                    raise ValueError("external report deck hash does not identify a unique generated deck")
                name = names[0]
            else:
                name = Path(netlist["path"]).name
            vid, age, sel, sha = decks[name]
            if report["environment"]["netlist_sha256"] != sha:
                raise ValueError(f"report deck differs from generated {name}")
            knobs = V.knobs(vid)
            P = G.params(knobs)
            if report.get("status") != "pass" or report.get("corner_count") != len(report["corners"]):
                errors.append(f"{path}: invalid report status or corner count ({report.get('status')})")
            for corner in report["corners"]:
                c, t = corner["process"], corner["temperature_c"]
                key = name, c, t
                if key not in expected or key in seen:
                    raise ValueError(f"unexpected or duplicate corner {key}")
                seen.add(key)
                try:
                    if corner["status"] != "pass":
                        raise ValueError(D.corner_failure(corner))
                    artifact = Path(corner["artifacts"]["waveform"])
                    raw = artifact.read_bytes()
                    results = measurements(corner, json.loads(raw), knobs, age, sel,
                                           phase2_comparison=phase2_comparison)
                    notes = (f"klt batch {prov['job_id']}, client {prov['client_klt_version']}, "
                             f"runner {prov['runner_klt_version']}, pdk_stamp_comparison match; "
                             f"{name} sha256:{sha}; {corner['corner_id']} waveform "
                             f"sha256:{hashlib.sha256(raw).hexdigest()}; {G.R.NOTES}")
                    if phase2_comparison:
                        notes += "; Phase 2 comparison only, latency at absolute VRBL - 0.1 V"
                    for pattern, measured in results.items():
                        row = RV.case_row(vid, pattern, sel, c, t, age, P, G.read_time(P, age),
                                          c_sn_f, run_id, sha[:16], notes)
                        row.update(timestamp_utc=now, repo_git_sha=git_sha,
                                   pdk_open_pdks_commit=RV.PDK_OPEN_PDKS_COMMIT,
                                   ngspice_version=prov["ngspice_version"], status="ok")
                        for field, value in measured.items():
                            row[field] = ("" if value is None else value if isinstance(value, str)
                                          else f"{value:.6e}")
                        rows.append(row)
                except (KeyError, OSError, RuntimeError, TypeError, ValueError) as e:
                    errors.append(f"{key} (all 16 cases): {e}")
        except (KeyError, OSError, RuntimeError, TypeError, ValueError) as e:
            errors.append(f"{path}: {e}")
    missing = expected - seen
    if missing:
        errors.extend(f"missing {key} (all 16 cases)" for key in sorted(missing))
    if errors:
        raise ValueError("\n".join(errors))
    return sorted(rows, key=lambda r: (r["variant_id"], r["corner"], r["temp_c"], r["age_label"],
                                      r["sel_row"], r["pattern_rows3210"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reports", type=Path, nargs="+")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", type=Path, required=True, help="new candidate CSV")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--phase2-comparison", action="store_true",
                       help="read only baseline reports, replay the Phase 2 absolute latency definition")
    group.add_argument("--probes", action="store_true", help="require only the worker preflight set")
    a = ap.parse_args()
    try:
        rows = read_reports(a.reports, a.run_id, a.probes, a.phase2_comparison)
        # Publish an entire file without replacing a prior run, including
        # when a second reducer finishes while this one is writing.
        with tempfile.NamedTemporaryFile(mode="w", dir=a.out.parent, newline="") as fh:
            writer = csv.DictWriter(fh, G.R.FIELDS if a.phase2_comparison else RV.FIELDS,
                                    extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            fh.flush()
            os.link(fh.name, a.out)
    except (OSError, ValueError) as e:
        ap.exit(1, f"{e}\n")


if __name__ == "__main__":
    main()
