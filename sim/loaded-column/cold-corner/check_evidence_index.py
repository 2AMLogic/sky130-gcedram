#!/usr/bin/env python3
"""Check that the issue #49 evidence package resolves and is consistent.

Stdlib only; no simulation. Exit 0 = all checks pass, 1 = any failure.
`--online` additionally re-fetches the SkyWater PDK page (network; optional).

The issue #301 fleet evidence is registered by WORKER_PROBES, FORWARD_RUN and
FORWARD_SUMMARY_STAMP. A part left as None is not checked; rows naming an
unregistered run id are still refused.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(HERE))
from _evidence_common import sha256_hex as sha  # noqa: E402
import analyze_variants as A  # noqa: E402
import fleet_attempts as attempts
import fleet_reports as F  # noqa: E402

RES = HERE / "results"

DOCS = [
    HERE / "EVIDENCE_INDEX.md",
    HERE / "STRESS_LIMIT_INVENTORY.md",
    HERE / "SENSE_INPUT_CONTRACT.md",
    HERE / "sources" / "skywater-pdk-device-details-excerpt.md",
    ROOT / "spec" / "supply-reliability-decision-PROPOSED.md",
    HERE / "sources" / "reliability-search-log-issue51.md",
    HERE.parent / "extracted-crbl" / "README.md",
]
# Evidence-era pin: the open_pdks revision the committed records in this
# directory were produced under (append-only; NOT the repo's forward pin in
# docs/pdk-pin.md). Re-qualification under the forward pin is #166.
OPEN_PDKS = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
# Forward pin (docs/pdk-pin.md, sim/_evidence_common.py), post re-pin #165.
FORWARD_OPEN_PDKS = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
# The committed probe receipt predates external-path support in the reducer.
PROBE_GENERATION = "worker_probes_20261225T233454Z"
PROBE_REDUCER_SHA = "1ba1dd27a093f87a3fd48b4f2b250ce99dc7ed039b3188c9fa4567a7f65dc31b"
HASHES = {
    "closure_20261220.json.gz": "1599129085c1b4c269d07482250fe93ca46685629d1505c36425d41baa1549cb",
    "preflight_20261220T232457Z/receipt.json": "4aa40af5836e729ac30abd1664b36038adb6bccc2f29ce7568ed00290c266d3d",
    A.LEGACY_SUMMARY: "5c449e87c4b492d8a746a7e5edbdf1f247204b57e4ea87b10112570b85d15df4",
    "pass_fail_20261005T145658Z.csv": "42fc77a6d56f82822520ecbc5bd0d0fcb7905e88eeadcedd698885f0a202ae99",
    f"{PROBE_GENERATION}/receipt.json": "db5435c0553e4e4793834513a7c42db8f1471b012f356e11c640e3b0e2fb9499",
}
LIB_SHA = "48de7c677e2c6e7d09b2559279de9f818be71010a4aa933d728eb4db3b133c84"
FORWARD_RUN = None
FORWARD_SUMMARY_STAMP = None
WORKER_PROBES = RES / PROBE_GENERATION
LEGACY_REPRO_RUN = "20261005T135350Z"
FORWARD_ROWS = 10176
FORWARD_PHASE2_COMPARISON_ROWS = 256
MIN_ROWS = {"variant_results.csv": 10176 + (FORWARD_ROWS if FORWARD_RUN else 0),
            "phase2_reproduction.csv": 256 + (FORWARD_PHASE2_COMPARISON_ROWS if FORWARD_RUN else 0),
            "vth_results.csv": 60}
RUN_IDS = {"20261005T135553Z": 3456, "20261005T141748Z": 6720, **({FORWARD_RUN: FORWARD_ROWS} if FORWARD_RUN else {})}
FORWARD_DIR = RES / f"forward_{FORWARD_RUN}" if FORWARD_RUN else None
FORWARD_SUMMARY = f"summary_{FORWARD_SUMMARY_STAMP}.json" if FORWARD_SUMMARY_STAMP else None
FORWARD_PASS_FAIL = f"pass_fail_{FORWARD_SUMMARY_STAMP}.csv" if FORWARD_SUMMARY_STAMP else None
GRID_UNITS = 220
GRID_CORNERS = 636
GRID_UNITS_BY_AGE = {"fresh": 448, "refresh_bound": 188}
LOCAL_PREFLIGHT = RES / "preflight_20261220T232457Z"
STAMP = f"open_pdks {FORWARD_OPEN_PDKS}"


def harness_hashes() -> dict:
    """The one definition, shared with the verifier that writes the receipts."""
    import verify_worker_probes as W
    return W.harness_hashes()


def archived_json(data: bytes, record: dict) -> dict:
    raw = gzip.decompress(data)
    if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError("archived bytes differ from receipt")
    return json.loads(raw)


def archived_report(data: bytes, facts: dict, request: F.GridRequest | None = None, submission: bytes = b"") -> bool:
    """Bind the archived native bytes to the job, worker and declared request."""
    try:
        report = archived_json(data, facts.get("report", facts))
        F.verify_worker(report, facts["job_id"])
        if request is not None:
            submitted = archived_json(submission, facts["submission"])
            request.verify_return(report, submitted)
            keys = ("corner_id", "process", "temperature_c", "status")
            corners = lambda rows: [tuple(c[k] for k in keys) for c in rows]
            return (facts["request_sha256"] == request.request_sha256 and facts["netlist"] == request.netlist
                    and facts["netlist_sha256"] == submitted["netlist_sha256"]
                    and facts["submitted_request_sha256"] == submitted["request_sha256"]
                    and facts["runner_models_lib_sha256"] == report["environment"]["remote"]["runner_models_lib_sha256"]
                    and facts["models_lib_comparison"] == "match"
                    and corners(facts["corners"]) == corners(report["corners"]))
        native, = report["corners"]
        return F.raw_size_matches(native["artifacts"], facts["files"]["raw"]["bytes"])
    except (OSError, EOFError, ValueError, KeyError, TypeError, RuntimeError, AttributeError):
        return False


ROW_NOTE = re.compile(r"klt batch (\S+), .*?; (\S+\.spice) sha256:([0-9a-f]{64}); "
                      r"(\S+) waveform sha256:([0-9a-f]{64});")


def replayable(corner: dict, native: dict) -> bool:
    """The receipt names the waveform and raw bytes that replay this corner."""
    for kind in ("waveform", "raw"):
        f = corner["artifacts"][kind]
        if not (type(f["bytes"]) is int and f["bytes"] > 0 and re.fullmatch(r"[0-9a-f]{64}", f["sha256"])):
            return False
    return F.raw_size_matches(native["artifacts"], corner["artifacts"]["raw"]["bytes"])


def native_units(request: F.GridRequest, facts: dict, report: dict) -> dict:
    """{(variant, corner, temp, age, sel, pattern): what the archived worker report says about that row}."""
    out = {}
    for corner, native in zip(facts["corners"], report["corners"], strict=True):
        if not replayable(corner, native):
            raise ValueError(f"{request.stem}: {corner['corner_id']} lacks a replayable artifact identity")
        values = {m["case"]: m for m in native["measurements"]}
        if len(native["measurements"]) != len(F.Q.G.PATTERNS) or len(values) != len(F.Q.G.PATTERNS):
            raise ValueError(f"{request.stem}: missing or duplicate sense measurements")
        for p in F.Q.G.PATTERNS:
            m = values[F.Q.G.tag(p)]
            if m["name"] != f"rbl_sense_{m['case']}" or m["status"] != "pass":
                raise ValueError(f"{request.stem}: invalid sense measurement {m['case']}")
            key = (request.variant, native["process"], str(native["temperature_c"]), request.age,
                   str(request.selected_row), f"{p:04b}")
            out[key] = (facts["job_id"], request.netlist, request.netlist_sha256, native["corner_id"],
                        corner["artifacts"]["waveform"]["sha256"], float(m["value"]))
    return out


def unsupported_rows(rows: list, units: dict, variant: str | None = None) -> list:
    """Rows that do not carry their archived job, deck, corner, waveform and sense value."""
    bad = []
    for row in rows:
        key = F.case_key(row, variant or row["variant_id"])
        note = ROW_NOTE.search(row.get("notes") or "")
        unit = units.get(key)
        try:
            # CSV values carry seven significant digits ("%.6e").
            ok = (unit is not None and note is not None and note.groups() == unit[:5]
                  and abs(float(row["v_rbl_sense_v"]) - unit[5]) <= 5e-7 * abs(unit[5]) + 1e-9)
        except (KeyError, TypeError, ValueError):
            ok = False
        if not ok:
            bad.append(key)
    return bad


def unregistered_runs(rows: list) -> set:
    """Run ids held by evidence rows but registered by no generation (issue #301)."""
    return {r["run_id"] for r in rows} - set(RUN_IDS)


def appended(name: str, run_id: str) -> bytes:
    """The run's rows in an append-only CSV, re-serialized as the reducer wrote them."""
    with open(RES / name, newline="") as fh:
        reader = csv.reader(fh)
        head = next(reader)
        rows = [r for r in reader if r[head.index("run_id")] == run_id]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(head)
    writer.writerows(rows)
    return out.getvalue().encode()


def worker_probes() -> None:
    """Issue #301: the three fleet worker probes against the committed local preflight."""
    rec = json.loads((WORKER_PROBES / "receipt.json").read_bytes())
    check(rec["backend"] == "batch" and rec["ok"] and rec["client_klt_version"] == "0.10.0"
          and rec["pdk_open_pdks_commit"] == FORWARD_OPEN_PDKS, "worker probe receipt is a qualified batch run")
    expected_harness = harness_hashes()
    if WORKER_PROBES.name == PROBE_GENERATION:
        expected_harness["reduce_variant_results.py"] = PROBE_REDUCER_SHA
    check(rec["harness_sha256"] == expected_harness, "worker probes used the recorded probe harness")
    check(rec["local_receipt_sha256"] == sha(LOCAL_PREFLIGHT / "receipt.json"),
          "worker probes cite the committed local receipt")
    check(len(rec["probes"]) == 3 and len({p["job_id"] for p in rec["probes"]}) == 3
          and {p["variant_id"] for p in rec["probes"]} == {"baseline", "attr_force_sn1_0p9", "rem_wr_lvt"},
          "three distinct worker probe jobs")
    local = {p["variant_id"]: p for p in json.loads((LOCAL_PREFLIGHT / "receipt.json").read_bytes())["probes"]}
    for p in rec["probes"]:
        try:
            data = (WORKER_PROBES / p["report"]["name"]).read_bytes()
        except OSError:
            data = b""
        check(archived_report(data, p),
              f"{p['variant_id']} native worker report matches the receipt and the worker gate")
        lp = local[p["variant_id"]]
        check(p["ok"] and p["cases"] == 16 and p["vectors"] == 145 and p["timepoints"] == lp["timepoints"]
              and p["tstop_s"] == lp["tstop_s"]
              and p["files"]["waveform"]["sha256"] == lp["files"]["waveform"]["sha256"]
              and p["files"]["waveform"]["bytes"] == lp["files"]["waveform"]["bytes"]
              and p["files"]["raw"]["bytes"] == lp["files"]["raw"]["bytes"],
              f"{p['variant_id']} worker waveform is the committed local waveform, 16 cases x 145 vectors")


def archived_attempts(tar: tarfile.TarFile, request: F.GridRequest, facts: dict) -> list[str]:
    """Check each previous job's disposition and each retained native record, returning their member names."""
    states = facts["attempts"]
    returned = facts["job_id"]
    if states.get(returned) != "returned":
        raise ValueError(f"{returned}: missing returned attempt")
    capacity = f"{request.stem}/capacity.json.gz"
    record = facts["capacity_evidence"]
    if record["name"] != capacity:
        raise ValueError(f"{returned}: unexpected capacity evidence path")
    evidence = archived_json(tar.extractfile(capacity).read(), record)
    if attempts.verified_wait(evidence, request, returned) != facts["capacity_wait_s"]:
        raise ValueError(f"{returned}: capacity wait differs from archived submission")
    members = [capacity]
    for job, state in states.items():
        if job == returned:
            continue
        if not F.JOB_ID.fullmatch(job) or state not in attempts.SETTLED:
            raise ValueError(f"{job}: invalid disposition {state}")
        marker = f"{request.stem}/settled-jobs/{job}"
        if tar.extractfile(marker).read().decode().strip() != state:
            raise ValueError(f"{job}: archived disposition differs from receipt")
        members.append(marker)
    for record in facts["prior_records"]:
        name = Path(record["name"])
        if name.parent != Path(request.stem) or name.suffix != ".gz":
            raise ValueError(f"{name}: invalid prior record path")
        native = archived_json(tar.extractfile(record["name"]).read(), record)
        attempts.verify_prior_record(request, name.stem, native, states)
        members.append(record["name"])
    return members


def forward_campaign() -> None:
    """Issue #301: the forward-pin G2b generation, its archived reports and appended rows."""
    rec = json.loads((FORWARD_DIR / "receipt.json").read_bytes())
    check(rec["backend"] == "batch" and rec["run_id"] == FORWARD_RUN and rec["client_klt_version"] == "0.10.0"
          and rec["pdk_open_pdks_commit"] == FORWARD_OPEN_PDKS and rec["capacity_wait_s"] == 600,
          "campaign receipt names the registered forward run")
    check(rec["harness_sha256"] == harness_hashes(), "campaign used the committed harness")
    check(sha(HERE / "klt/grid.tar.gz") == rec["grid_archive_sha256"], "campaign ran the committed sparse grid archive")
    check(rec["requests"] == GRID_UNITS and rec["corners"] == GRID_CORNERS
          and rec["units_by_age"] == GRID_UNITS_BY_AGE, "campaign covers every declared corner unit")
    check(rec["runner_klt_versions"] == ["0.10.0"] and rec["worker_pdk_stamps"] == [STAMP]
          and len(rec["ngspice_versions"]) == 1 and "ngspice-47" in rec["ngspice_versions"][0],
          "one client, runner, worker PDK stamp and simulator across the campaign")
    expected = F.expected_cases(F.Q.jobs())
    appended_rows = {}
    for name, csv_name in (("variant-rows.csv", "variant_results.csv"), ("phase2-rows.csv", "phase2_reproduction.csv")):
        data = appended(csv_name, FORWARD_RUN)
        check(hashlib.sha256(data).hexdigest() == rec["rows"][name]["sha256"] == sha(FORWARD_DIR / name),
              f"appended {csv_name} forward rows are byte-identical to the reduced {name}")
        rows = appended_rows[name] = list(csv.DictReader(io.StringIO(data.decode())))
        if name == "phase2-rows.csv":
            wanted = {k for k in expected if k[0] == "baseline"}
            keys = {F.case_key(row, "baseline") for row in rows}
        else:
            wanted = expected
            keys = {F.case_key(row, row["variant_id"]) for row in rows}
        check(keys == wanted and len(rows) == len(wanted), f"{name} has every declared row/pattern key exactly once")
    declared = F.grid_requests()
    archive = FORWARD_DIR / "reports.tar"
    check(sha(archive) == rec["rows"]["reports.tar"]["sha256"], "campaign report archive matches its receipt")
    with tarfile.open(archive) as tar:
        members = [m.name for m in tar if m.isfile()]
        stems = [f["request"] for f in rec["reports"]]
        expected_members = [f"{stem}/{name}" for stem in declared for name in ("report.json.gz", "batch-receipt.json.gz")]
        bad, units, seen_jobs = [], {}, set()
        for facts in rec["reports"]:
            stem = facts["request"]
            name = f"{stem}/report.json.gz"
            submission = f"{stem}/batch-receipt.json.gz"
            if (stem not in declared or facts["report"]["name"] != name or name not in members
                    or facts["submission"]["name"] != submission or submission not in members
                    or not archived_report(tar.extractfile(name).read(), facts, declared[stem],
                                           tar.extractfile(submission).read())):
                bad.append(stem)
                continue
            try:
                expected_members.extend(archived_attempts(tar, declared[stem], facts))
                if seen_jobs.intersection(facts["attempts"]):
                    raise ValueError("job ID belongs to multiple requests")
                seen_jobs.update(facts["attempts"])
                report = archived_json(tar.extractfile(name).read(), facts["report"])
                units.update(native_units(declared[stem], facts, report))
            except (OSError, EOFError, KeyError, TypeError, ValueError, AttributeError) as exc:
                bad.append(f"{stem}: {exc}")
        check(not bad and sorted(stems) == sorted(declared) and sorted(members) == sorted(expected_members)
              and len(expected_members) == len(set(expected_members)),
              "every native campaign report is archived, hash-pinned and passes the worker gate for its grid units"
              + (f" ({bad[:3]})" if bad else ""))
    for name, rows in appended_rows.items():
        wrong = unsupported_rows(rows, units, "baseline" if name == "phase2-rows.csv" else None)
        check(not wrong, f"every {name} row matches its archived job, deck, corner, waveform and sense measurement"
              + (f" ({len(wrong)} differ, first {wrong[0]})" if wrong else ""))
    forward_analysis()


def forward_analysis() -> None:
    summary = json.loads((RES / FORWARD_SUMMARY).read_bytes())
    try:
        by_variant, phase2, replay = A.select_generation(
            A.read_csv(RES / "variant_results.csv"), A.read_csv(A.PHASE2_CSV),
            A.read_csv(RES / "phase2_reproduction.csv"), "forward", FORWARD_RUN)
    except ValueError as exc:
        check(False, f"cannot reproduce registered forward analysis: {exc}")
        return
    selected = {A.PHASE2_ID: phase2, **by_variant}
    evaluated = {vid: A.evaluate_variant(vid, rows) for vid, rows in selected.items()}
    reference = {tuple(row[k] for k in A.KEY): row for row in phase2}
    expected_reproduction = A.forward_reproduction(replay, by_variant["baseline"], reference, FORWARD_RUN)
    latency_diagnostic = A.reproduce(by_variant["baseline"], reference, fields=["latency_s"])
    coverage, reproduction, controls = summary["coverage"], summary["reproduction"], summary["negative_controls"]
    check(summary["generation"] == {"pin": FORWARD_OPEN_PDKS, "phase2_run": A.FORWARD_PHASE2_RUN, "variant_run": FORWARD_RUN}
          and not summary["errors"] and coverage == {vid: A.coverage(vid, rows) for vid, rows in selected.items()}
          and reproduction == expected_reproduction and all(r["ok"] for r in expected_reproduction.values())
          and summary.get("relative_vs_absolute_latency") == latency_diagnostic
          and set(controls) == set(A.NC_IDS)
          and all(v.get("behaves_as_expected") is True and v.get("all_points_fail") is True
                  and v.get("all_separations_negative") is True for v in controls.values())
          and all(not p["PASS"] and p["worst_case_separation_v"] is not None
                  and p["worst_case_separation_v"] < 0 for vid in A.NC_IDS for p in evaluated[vid]["points"]),
          "forward summary: complete coverage, matched-definition reproduction, negative controls fail")
    check(summary.get("variants") == evaluated,
          "forward variants and Phase 2 results reproduce from the registered runs")

    legacy = RES / A.LEGACY_SUMMARY
    check(sha(legacy) == HASHES[A.LEGACY_SUMMARY], "comparison uses the pinned October summary")
    old = json.loads(legacy.read_bytes())["variants"]
    expected_comparison = A.compare_groups(old, evaluated)
    check(summary.get("legacy_comparison") == expected_comparison,
          "forward summary compares every declared physical group with the October generation, including deltas and flips")

    # Every column (criteria, values, locators), as the analyzer writes it from
    # the verified rows. Row order is not evidence.
    out = io.StringIO()
    A.write_pass_fail(out, evaluated)
    expected_table = sorted(csv.reader(io.StringIO(out.getvalue())))
    with open(RES / FORWARD_PASS_FAIL, newline="") as fh:
        table = sorted(csv.reader(fh))
    check(table == expected_table and len(table) == len(expected_comparison["groups"]) + 1,
          "forward pass/fail rows name the declared groups and agree with their verdicts, values and locators")


DOC_LINE = "V_DS = 0 to 1.95V   V_GS = 0 to 1.95V   V_BS = +0.3 to -1.95V"

fails: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)


def close(a: float, b: float, tol: float = 6e-4) -> bool:
    return abs(a - b) <= tol


def links() -> None:
    pat = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)")
    for d in DOCS:
        if not d.exists():
            check(False, f"document exists: {d}")
            continue
        bad = []
        for m in pat.finditer(d.read_text()):
            t = m.group(1)
            if re.match(r"[a-z]+://", t):
                continue
            if not (d.parent / t).resolve().exists():
                bad.append(t)
        check(not bad, f"links resolve in {d.name}" + (f" (missing {bad})" if bad else ""))


def pins() -> None:
    for name, p in {
        "cold-corner README": HERE / "README.md",
        "EVIDENCE_INDEX.md": HERE / "EVIDENCE_INDEX.md",
    }.items():
        check(OPEN_PDKS in p.read_text(), f"open_pdks pin present in {name}")
    for name, p in {
        "docs/pdk-pin.md": ROOT / "docs" / "pdk-pin.md",
        "sim/_evidence_common.py": ROOT / "sim" / "_evidence_common.py",
    }.items():
        check(FORWARD_OPEN_PDKS in p.read_text(), f"forward open_pdks pin present in {name}")
    for f, h in HASHES.items():
        check(sha(RES / f) == h, f"sha256 {f}")
    for f, n in MIN_ROWS.items():
        with open(RES / f) as fh:
            rows = sum(1 for _ in csv.reader(fh)) - 1
        check(rows >= n, f"{f} rows {rows} >= {n}")
    with open(RES / "variant_results.csv") as fh:
        rr = list(csv.DictReader(fh))
    for rid, n in RUN_IDS.items():
        got = sum(1 for r in rr if r["run_id"] == rid)
        check(got == n, f"run {rid} has {got} rows (expect {n})")
    check(not unregistered_runs(rr), "only registered variant evidence runs")
    check(all(r["pdk_open_pdks_commit"] in {OPEN_PDKS, FORWARD_OPEN_PDKS} for r in rr),
          "every variant row uses a named PDK")
    check(all(r["pdk_open_pdks_commit"] == OPEN_PDKS for r in rr if r["run_id"] in
              {"20261005T135553Z", "20261005T141748Z"}), "legacy variant runs retain the evidence-era pin")
    if FORWARD_RUN is not None:
        forward = [r for r in rr if r["run_id"] == FORWARD_RUN]
        check(bool(forward) and all(r["pdk_open_pdks_commit"] == FORWARD_OPEN_PDKS
                                    and "ngspice-47" in r["ngspice_version"] for r in forward),
              "forward variant rows carry the forward pin and ngspice-47")
    phase2_registration()
    root = Path(os.environ.get("PDK_ROOT", "~/.ciel")).expanduser() / "sky130A"
    src, lib = root / "SOURCES", root / "libs.tech/combined/sky130.lib.spice"
    if src.exists() and OPEN_PDKS not in src.read_text():
        print(
            f"SKIP installed PDK at {root} is not the evidence-era open_pdks {OPEN_PDKS[:8]}; "
            "installed-tree hash check applies only to that revision (see docs/pdk-pin.md)"
        )
    elif src.exists():
        check(OPEN_PDKS in src.read_text(), "installed PDK SOURCES matches pin")
        check(sha(lib) == LIB_SHA, "installed model library sha256 matches the recorded one")
    else:
        print("SKIP installed PDK not found (set PDK_ROOT to verify SOURCES and library hash)")


def phase2_registration() -> None:
    with open(RES / "phase2_reproduction.csv") as fh:
        pr = list(csv.DictReader(fh))
    expected = {(LEGACY_REPRO_RUN, OPEN_PDKS): 256}
    if FORWARD_RUN is not None:
        expected[FORWARD_RUN, FORWARD_OPEN_PDKS] = FORWARD_PHASE2_COMPARISON_ROWS
    check(Counter((r["run_id"], r["pdk_open_pdks_commit"]) for r in pr) == expected,
          "phase2 reproduction holds exactly the registered comparisons at their pins")


def forward_preflight() -> None:
    probe = RES / "preflight_20261220T232457Z"
    rec = json.loads((probe / "receipt.json").read_bytes())
    check(rec["backend"] == "local" and rec["pdk_open_pdks_commit"] == FORWARD_OPEN_PDKS
          and rec["klt_version"] == "klt 0.10.0", "forward preflight tool and local PDK stamp")
    check(len(rec["probes"]) == 3 and all(p["cases"] == 16 and p["vectors"] == 145 for p in rec["probes"]),
          "exactly three 16-pattern probes with full vector coverage")
    for p in rec["probes"]:
        for kind in ("request", "netlist", "control", "report"):
            f = p["files"][kind]
            if kind in ("control", "report"):
                data = gzip.decompress((probe / (f["name"] + ".gz")).read_bytes())
            else:
                data = (HERE / "klt/probes" / f["name"]).read_bytes()
            check(len(data) == f["bytes"] and hashlib.sha256(data).hexdigest() == f["sha256"],
                  f"{p['variant_id']} {kind} matches native preflight bytes")
    check(sha(HERE / "klt/grid.tar.gz") == F.GRID_SHA256,
          "sparse forward campaign input archive")
    closure = json.loads(gzip.decompress((RES / "closure_20261220.json.gz").read_bytes()))
    check(closure["verdict"] == "all-deltas-outside-instantiated-set"
          and set(closure["corner_sections"]) == {"tt", "ss", "ff", "sf", "fs"}
          and {m["name"] for m in closure["instantiated_models"]}
          == {"sky130_fd_pr__nfet_01v8", "sky130_fd_pr__nfet_01v8_lvt"}, "cold-corner model closure")


def numbers() -> None:
    s = json.loads((RES / "summary_20261005T145658Z.json").read_text())["variants"]

    def pts(v):
        return s[v]["points"]

    def pt(v, c, t, a):
        return next(p for p in pts(v) if p["corner"] == c and p["temp_c"] == t and p["age"] == a)

    for v in ("phase2_baseline", "rem_vwl_2p0", "rem_rwl_m0p2"):
        check(len(pts(v)) == 30, f"{v}: 30 points")
    mnf = lambda v, f: min(f(p) for p in pts(v))
    mxf = lambda v, f: max(f(p) for p in pts(v))
    check(close(mnf("rem_vwl_2p0", lambda p: p["stored0_after_write_v"]["min"]), -0.1393), "A stored '0' min -0.139 V")
    check(close(mnf("phase2_baseline", lambda p: p["stored0_after_write_v"]["min"]), -0.13465), "baseline stored '0' min -0.135 V")
    check(close(mnf("phase2_baseline", lambda p: p["stored1_after_write_v"]["min"]), 0.8637), "baseline stored '1' min 0.864 V")
    check(close(mxf("phase2_baseline", lambda p: p["stored1_after_write_v"]["max"]), 1.2219), "baseline stored '1' max 1.222 V")
    check(close(mnf("rem_vwl_2p0", lambda p: p["stored1_after_write_v"]["min"]), 1.0238), "A stored '1' min 1.024 V")
    check(close(mxf("rem_vwl_2p0", lambda p: p["stored1_after_write_v"]["max"]), 1.3823), "A stored '1' max 1.382 V")
    check(close(pt("rem_vwl_2p0", "fs", -40, "refresh_bound")["stored1_preread_v"]["min"], 1.0198), "A cold at bound 1.020 V")
    check(close(pt("rem_vwl_2p0", "sf", 125, "refresh_bound")["stored1_preread_v"]["min"], 1.0861), "A hot at bound 1.086 V")
    check(close(pt("phase2_baseline", "sf", 125, "refresh_bound")["stored1_preread_v"]["min"], 0.9555), "baseline hot at bound 0.956 V")
    check(close(pt("phase2_baseline", "fs", -40, "refresh_bound")["stored1_preread_v"]["min"], 0.8604), "baseline cold at bound 0.860 V")
    check(close(pt("phase2_baseline", "fs", -40, "fresh")["worst_case_separation_v"], 0.018, 6e-4), "baseline fs/-40 fresh separation 0.018 V")
    check(close(pt("phase2_baseline", "fs", -40, "refresh_bound")["worst_case_separation_v"], 0.017, 6e-4), "baseline fs/-40 aged separation 0.017 V")
    check(close(s["rem_vwl_2p0"]["min_point_separation_v"], 0.4125), "A min separation 0.413 V")
    check(close(s["rem_rwl_m0p2"]["min_point_separation_v"], 0.6040), "B min separation 0.604 V")
    check(close(pt("phase2_baseline", "sf", 125, "fresh")["worst_case_separation_v"], 0.515), "baseline hot separation 0.515 V")
    check(close(pt("rem_vwl_2p0", "sf", 125, "fresh")["worst_case_separation_v"], 0.435), "A hot separation 0.435 V")
    check(close(mxf("rem_rwl_m0p2", lambda p: p["read_disturb_sel_abs_max_v"]), 0.0816), "B read disturb 0.082 V")
    check(close(mxf("phase2_baseline", lambda p: p["read_disturb_sel_abs_max_v"]), 0.0673), "baseline read disturb 0.067 V")
    n_clamped = sum(1 for p in pts("rem_rwl_m0p2") if p["v_rbl_sense_stored1_v"]["min"] <= -0.1990)
    check(n_clamped == 28, f"B: rbl reaches -0.2 V in {n_clamped}/30 points (doc says 28)")
    cold = [pt("rem_rwl_m0p2", "fs", -40, a)["v_rbl_sense_stored1_v"]["min"] for a in ("fresh", "refresh_bound")]
    check(close(cold[0], -0.0252, 5e-4) and close(cold[1], -0.0077, 5e-4), "B fs/-40 rbl reaches -0.025 / -0.008 V")
    check(not any(p["v_rbl_sense_stored1_v"]["min"] < -0.2001 for p in pts("rem_rwl_m0p2")), "B rbl never below -0.2 V")
    check(abs(s["phase2_baseline"]["points"][0]["level_chain"]["v_sn1_after_write_min_v"] - 0.9594) < 1e-3, "baseline tt/-40 sanity")
    with open(RES / "variant_results.csv") as fh:
        r0 = next(csv.DictReader(fh))
    check(close(float(r0["c_sn_ff"]), 0.605354, 1e-6), "study C_SN = 0.605354 fF")
    check(float(r0["vrbl_precharge_v"]) == 0.9, "VRBL = 0.9 V")
    ratified = (ROOT / "spec" / "retention-refresh-budget.md").read_text()
    for tok in ("1.106463", "9.898880e-11", "~5.03", "1.005989e-05", "RATIFIED"):
        check(tok in ratified, f"ratified spec still contains {tok}")


def status() -> None:
    d = (ROOT / "spec" / "supply-reliability-decision-PROPOSED.md").read_text()
    check("STATUS: PROPOSED. NOT RATIFIED." in d, "decision record is conspicuously PROPOSED")
    check("MISSING EVIDENCE" in d, "decision record carries a verdict")
    for tok in ("1.106463", "9.898880e-11", "~5.03 us", "~10.06 us"):
        check(tok in d, f"decision record preserves {tok}")
    ex = (HERE / "sources" / "skywater-pdk-device-details-excerpt.md").read_text()
    check(DOC_LINE in ex.replace("\n", " ") or "V_DS = 0 to 1.95V" in ex, "excerpt carries the verbatim validity line")
    check("995acd5dfa0589d156619694db011873796a5d2d" in ex, "excerpt pins the skywater-pdk commit")


SW_PDK_HEAD = "7198cf647113f56041e02abf3eb623692820c5e1"
SW_FILES = {
    "docs/rules/hv.rst": "f355ddf478c129661e96b44d4c4509a124e85e2e44d51bd3b072b43aee7e1f98",
    "docs/rules/assumptions.rst": "99981cebb004a90f7947abc9461f03cdacc4b1906c94f340359c7aeb13f62edc",
    "docs/rules/device-details/diodes/diodes-table0.rst": "3f16c7dd4f2d9a24c6db99e7750ae588b12664e8c0d350e1a180f49bb8dc0b06",
    "docs/rules/device-details.rst": "506021827f52b26673daf8b580f8d79d408724af3138a65695bde86e5c1c6e49",
}
OP_HEAD = "801834fcbf9119e6fd4462f97da9e637f284539a"
OP_TECH = "5f96a22bd00169807b2228742e17a27e3624e5fb010c523447bbc4fee30a4f97"
# verbatim excerpts quoted in the #51 log: (path in skywater-pdk, text)
SW_EXCERPTS = [
    ("docs/rules/hv.rst", "High Voltage is defined as a voltage outside the range of GND to Vcc."),
    ("docs/rules/hv.rst", "The biasing conditions of these high voltage devices are detailed in the ETD."),
    ("docs/rules/hv.rst", "a. Any HV NMOS device: 7.3 V @ 25C."),
    ("docs/rules/hv.rst", "These voltages are not operating voltages, but points of failure."),
    ("docs/rules/assumptions.rst", "Minimum n+ or p+ - nwell spacing to prevent latch-up,um,0.23,NPNWLU"),
    ("docs/rules/device-details.rst", "Reverse-active mode operation of the BJT"),
]


def issue51() -> None:
    log_p = HERE / "sources" / "reliability-search-log-issue51.md"
    log = log_p.read_text()
    flat = re.sub(r"\s+", " ", log)
    for h in [SW_PDK_HEAD, OP_HEAD, OP_TECH, *SW_FILES.values()]:
        check(h in log, f"#51 log pins {h[:12]}...")
    for path, text in SW_EXCERPTS:
        check(re.sub(r"\s+", " ", text) in flat, f"#51 log quotes: {text[:50]}")
    for tok in ("not found", "**No match**", "NOT-APPLICABLE", "Unretrievable"):
        check(tok in log, f"#51 log records negative/unretrievable result marker: {tok}")
    check(log.count("\n| ") >= 12 and "| 12 |" in log, "#51 log has the 12 recorded searches")
    d = (ROOT / "spec" / "supply-reliability-decision-PROPOSED.md").read_text()
    check("## 8. Evidence status update (issue #51" in d, "decision record has the #51 evidence status")
    check("Outcome supported: C" in d, "decision record states the supported outcome")
    check("STATUS: PROPOSED. NOT RATIFIED." in d and "RATIFIED" not in d.split("## 8.")[1].replace("NOT RATIFIED", "").replace("ratified", "").replace("ratification", ""), "section 8 does not claim ratification")
    inv = (HERE / "STRESS_LIMIT_INVENTORY.md").read_text()
    check("### 5.1 Issue #51 search update" in inv and "**UNAVAILABLE**" in inv, "inventory section 5 preserved and 5.1 appended")
    check("Issue #51 addendum" in (HERE / "EVIDENCE_INDEX.md").read_text(), "index has the #51 addendum")


EXT_DIR = HERE.parent / "extracted-crbl"
EXT_RUN = EXT_DIR / "results" / "20261011T015419Z"
SS_RES = ROOT / "sim" / "sense-stage" / "results"
ISSUE88_HASHES = {
    EXT_RUN / "summary.json": "77d07c21bcf59aa3c5b81e64c2ceb90026e2ff79788c57a808d4acdd72efe464",
    EXT_RUN / "cases.csv.gz": "48a83f9e2ef56f7f0617eb4c33d241215b35a0ccb549952c9138af8a71f3dbc4",
    SS_RES / "sense_summary_20261011T015836Z.json": "d171548c93997aa1bd1207f2511d2585eef33bdb1bef4b00781d9779214caa0b",
    SS_RES / "sense_summary_20261011T020128Z.json": "5a913667308f99335046eb930ecfb5d655e30ba1bb508848ab382deab94a1bda",
    SS_RES / "sense_summary_20261011T020422Z.json": "39b06ab5d4acba1aa01af6b9b9b8ff5a73c049e87350825312c060a82ff03bad",
}
ARRAY_NETLIST_SHA = "dd2cca26de34d6b7cd39a0d794db64993d6440c5ca7f248cf4d657b6f6b88d33"


def _check_run_summary(tag: int, s: dict, c_rbl: float) -> None:
    """The summary.json invariants every extracted-`C_RBL` re-run shares."""
    check(not s["errors"], f"#{tag} loaded-column summary has no errors")
    check(s["reproduction"]["ok"] and s["reproduction"]["cases_compared"] == 1920,
          f"#{tag} 10 fF harness reproduces committed Phase 2 (1920 cases)")
    check(s["negative_control"]["behaves_as_expected"], f"#{tag} negative control fails as required")
    check(not s["claims"]["spec_changed"] and not s["claims"]["n_rows_ratified"]
          and not s["claims"]["real_periphery_used"], f"#{tag} claims: no spec change, N_rows not ratified, ideal periphery")
    check(close(s["c_rbl_source"]["value_ff"], c_rbl, 1e-9), f"#{tag} run used the cited C_RBL")


def _check_sense_stage(tag: int, sense_summary: str) -> dict:
    """The paired sense-stage summary checks; returned for per-run corner checks."""
    ss = json.loads((SS_RES / sense_summary).read_text())
    td = [c["stage_tdec_at_1mv_ns_minus"] for c in ss["corners"]]
    check(close(min(td), 0.11, 6e-3) and close(max(td), 0.23, 6e-3), f"#{tag} sense-stage t_dec at 1 mV 0.11-0.23 ns")
    check({c["temp_c"] for c in ss["corners"]} == {27, 125}, f"#{tag} sense stage has no -40 C result")
    return ss


def _check_contract_quotes(tag: int, add: str, tokens: tuple) -> None:
    """Every token the dated contract addendum must quote, and the index entry."""
    for tok in tokens:
        check(tok in add, f"#{tag} contract addendum quotes {tok}")
    check(f"Issue #{tag} addendum" in (HERE / "EVIDENCE_INDEX.md").read_text(), f"index has the #{tag} addendum")


def issue88() -> None:
    """Issue #88: extracted C_RBL re-run, contract addendum numbers, pins."""
    for p, h in ISSUE88_HASHES.items():
        check(p.exists() and sha(p) == h, f"#88 sha256 {p.relative_to(ROOT)}")
    # Pre-#244 history: the 2026-10-11 run recorded the cited value and netlist hash itself
    # (the live layout summary moved to the post-#244 value; see issue261()).
    s = json.loads((EXT_RUN / "summary.json").read_text())
    c_rbl = s["c_rbl_source"]["value_ff"]
    check(close(c_rbl, 0.859179, 1e-6), "#88 extracted C_RBL is 0.859179 fF at the cited key")
    check(s["c_rbl_source"]["netlist_sha256"] == ARRAY_NETLIST_SHA, "#88 extracted netlist sha256 pinned")
    _check_run_summary(88, s, c_rbl)
    V = s["variants"]

    def pt(v, c, t, a):
        return next(p for p in V[v]["points"] if (p["corner"], p["temp_c"], p["age"]) == (c, t, a))

    ext_min = V["crbl_ext4row"]["min_point_separation_v"]
    check(close(ext_min, 0.075, 6e-4), "#88 extracted min separation 0.075 V")
    check(close(pt("crbl_ext4row", "fs", -40, "refresh_bound")["worst_case_separation_v"], ext_min, 1e-12),
          "#88 extracted min is at fs/-40 aged")
    a = pt("crbl_ext4row", "fs", -40, "refresh_bound")
    check(not a["PASS"] and close(a["latency_stored1_s"]["max"] * 1e9, 12.97, 6e-3), "#88 fs/-40 aged FAIL, latency 12.97 ns")
    check(V["crbl_ext4row"]["n_points_pass"] == 28 and V["ref_crbl_10f"]["n_points_pass"] == 28, "#88 28/30 at 10 fF and extracted")
    for age, sep, lat in (("refresh_bound", 0.370, 1.69), ("fresh", 0.388, 1.56)):
        p = pt("crbl_ext4row", "ss", -40, age)
        check(p["PASS"] and close(p["worst_case_separation_v"], sep, 6e-4) and close(p["latency_stored1_s"]["max"] * 1e9, lat, 6e-3),
              f"#88 ss/-40 {age} {sep} V / {lat} ns")
    check(close(V["crbl_2f"]["min_point_separation_v"], 0.052, 6e-4), "#88 2 fF min 0.052 V")
    check(close(pt("crbl_2f", "ss", -40, "refresh_bound")["worst_case_separation_v"], 0.288, 6e-4), "#88 2 fF ss/-40 aged 0.288 V")
    check(V["crbl_ext4row_layoutcard"]["n_points_pass"] == 30
          and close(V["crbl_ext4row_layoutcard"]["min_point_separation_v"], 0.108, 6e-4), "#88 layout card 30/30, min 0.108 V")
    _check_sense_stage(88, "sense_summary_20261011T015836Z.json")
    con = (HERE / "SENSE_INPUT_CONTRACT.md").read_text()
    head, _, add = con.partition("## 2026-10-11 addendum: extracted `C_RBL` row (issue #88, PROPOSED)")
    check(bool(add), "#88 contract has the dated addendum")
    check("| `C_RBL` | 10 fF | same | same | ASSUMPTION (not extracted)" in head and "4. Any new multi-corner" in head,
          "#88 original contract row and rules preserved")
    _check_contract_quotes(88, add, ("0.859179 fF", "EXTRACTED-4-ROW", "not ratified", ARRAY_NETLIST_SHA, "0.075 V", "0.370 V", "0.288 V",
                                     "0.108 V", "12.97 ns", "0.11-0.23 ns", "comparison.c_rbl.extracted_4row_worst_total_ff", "**ideal**"))


EXT_RUN261 = EXT_DIR / "results" / "20261029T203633Z"
ISSUE261_HASHES = {
    EXT_RUN261 / "summary.json": "74243b13d42e702582fcb0bb73db41a64ea71d113a17096f2395db5eae163244",
    EXT_RUN261 / "cases.csv.gz": "7ab7d170c747e55217f561e269ffb3b19371c65bd657a0ef29deabaafeb49f70",
    SS_RES / "sense_summary_20261029T194412Z.json": "35762c8fc4a43ed996ab0180d271bd5cc766c5b972835551a1b307e2442fd7ef",
    SS_RES / "sense_summary_20261029T194413Z.json": "95f2a0116c974f7f8b82955cdef45bb80b91ce094578fb99db30ce136807d71a",
    SS_RES / "sense_summary_20261029T194414Z.json": "03a33440ef47b82edcc3d15b6b5b5f20b57e0347cf09e643b90d18fcd2c1d66a",
}
ARRAY_NETLIST_SHA_P244 = "6469896a403d9da6ba5f7d0ba10616fd0aa1a04470699460893c67b8e44f9e1f"


def issue261() -> None:
    """Issue #261: the #88 evidence re-run on the post-#244 layout (C_RBL 0.955559 fF)."""
    for p, h in ISSUE261_HASHES.items():
        check(p.exists() and sha(p) == h, f"#261 sha256 {p.relative_to(ROOT)}")
    par = json.loads((ROOT / "layout" / "gain_cell_2t_array.parasitics.summary.json").read_text())
    c_rbl = par["comparison"]["c_rbl"]["extracted_4row_worst_total_ff"]
    check(close(c_rbl, 0.955559, 1e-6), "#261 extracted C_RBL is 0.955559 fF at the cited key")
    check(par["source"]["netlist_sha256"] == ARRAY_NETLIST_SHA_P244, "#261 extracted netlist sha256 pinned")
    s = json.loads((EXT_RUN261 / "summary.json").read_text())
    _check_run_summary(261, s, c_rbl)
    V = s["variants"]

    def pt(v, c, t, a):
        return next(p for p in V[v]["points"] if (p["corner"], p["temp_c"], p["age"]) == (c, t, a))

    ext_min = V["crbl_ext4row"]["min_point_separation_v"]
    check(close(ext_min, 0.102, 6e-4), "#261 extracted min separation 0.102 V")
    a = pt("crbl_ext4row", "fs", -40, "refresh_bound")
    check(close(a["worst_case_separation_v"], ext_min, 1e-12) and a["PASS"]
          and close(a["latency_stored1_s"]["max"] * 1e9, 9.145, 6e-3), "#261 extracted min is fs/-40 aged, PASS, latency 9.145 ns")
    check(V["crbl_ext4row"]["n_points_pass"] == 30 and V["ref_crbl_10f"]["n_points_pass"] == 28,
          "#261 30/30 at extracted, 28/30 at 10 fF")
    for age, sep, lat in (("refresh_bound", 0.439, 1.315), ("fresh", 0.457, 1.235)):
        p = pt("crbl_ext4row", "ss", -40, age)
        check(p["PASS"] and close(p["worst_case_separation_v"], sep, 6e-4) and close(p["latency_stored1_s"]["max"] * 1e9, lat, 6e-3),
              f"#261 ss/-40 {age} {sep} V / {lat} ns")
    check(V["crbl_2f"]["n_points_pass"] == 28 and close(V["crbl_2f"]["min_point_separation_v"], 0.075, 6e-4),
          "#261 2 fF 28/30, min 0.075 V")
    check(V["crbl_ext4row_layoutcard"]["n_points_pass"] == 30
          and close(V["crbl_ext4row_layoutcard"]["min_point_separation_v"], 0.138, 6e-4), "#261 layout card 30/30, min 0.138 V")
    ss = _check_sense_stage(261, "sense_summary_20261029T194412Z.json")
    sf = next(c for c in ss["corners"] if (c["corner"], c["temp_c"]) == ("sf", 125))
    check(sf["best_swept_reference"]["verdict"] == "met", "#261 sense-stage sf/125 C best-reference droop verdict is met")
    con = (HERE / "SENSE_INPUT_CONTRACT.md").read_text()
    head, _, add = con.partition("## 2026-10-29 addendum: post-#244 re-run of the extracted `C_RBL` row (issue #261, PROPOSED)")
    check(bool(add) and "## 2026-10-11 addendum" in head, "#261 contract has the dated addendum after the #88 one")
    _check_contract_quotes(261, add, ("0.955559 fF", "EXTRACTED-4-ROW", "not ratified", ARRAY_NETLIST_SHA_P244, "0.102 V", "0.439 V", "0.075 V",
                                      "0.138 V", "9.145 ns", "0.11-0.23 ns", "comparison.c_rbl.extracted_4row_worst_total_ff", "**ideal**"))


def issue51_online() -> None:
    import urllib.request
    base = f"https://raw.githubusercontent.com/google/skywater-pdk/{SW_PDK_HEAD}/"
    got = {}
    for path, h in SW_FILES.items():
        try:
            b = urllib.request.urlopen(urllib.request.Request(base + path, headers={"User-Agent": "curl/8"}), timeout=30).read()
        except Exception as e:  # network failure is a failure of the online check
            check(False, f"fetch {path}: {e}")
            continue
        got[path] = re.sub(r"\s+", " ", b.decode("utf8", "ignore"))
        check(hashlib.sha256(b).hexdigest() == h, f"online sha256 {path} at pinned commit")
    for path, text in SW_EXCERPTS:
        if path in got:
            check(re.sub(r"\s+", " ", text) in got[path], f"online excerpt in {path}: {text[:40]}")
    try:
        b = urllib.request.urlopen(urllib.request.Request(
            f"https://raw.githubusercontent.com/RTimothyEdwards/open_pdks/{OP_HEAD}/sky130/magic/sky130.tech",
            headers={"User-Agent": "curl/8"}), timeout=60).read()
        check(hashlib.sha256(b).hexdigest() == OP_TECH, "online sha256 open_pdks sky130/magic/sky130.tech")
    except Exception as e:
        check(False, f"fetch open_pdks tech: {e}")


def online() -> None:
    import html
    import urllib.request
    url = "https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html"
    t = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=30).read().decode("utf8", "ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    check("V_{DS} = 0" in t and "1.95V" in t, "live PDK page still states the V_DS range")
    check("V_{GS} = 0" in t and "to -1.95V" in t, "live PDK page still states the V_GS range")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--online", action="store_true")
    a = ap.parse_args()
    links()
    pins()
    forward_preflight()
    if WORKER_PROBES is not None:
        worker_probes()
    if FORWARD_RUN is not None:
        forward_campaign()
    numbers()
    status()
    issue51()
    issue88()
    issue261()
    if a.online:
        online()
        issue51_online()
    print("RESULT:", "FAIL" if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
