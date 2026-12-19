#!/usr/bin/env python3
"""Reduce committed retention, loaded-column, and closed-loop refresh records
into a reproducible T1 item 8 evidence table (issue #603, part of #13).

Read-only replay of committed CSV/JSON simulation artifacts and their linked
provenance reports. Runs no simulation, modifies no spec or signoff manifest,
and keeps proposed macro thresholds provisional.

Clean-checkout commands:
    python3 -I scripts/build_item8_retention_table.py --check
    python3 -I scripts/build_item8_retention_table.py --write
    python3 -I scripts/build_item8_retention_table.py --format json
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "sim"))
from _evidence_common import (
    NGSPICE_VERSION_PIN,
    PDK_OPEN_PDKS_COMMIT,
    ngspice_major_version,
)

DEFAULT_OUT_MD = "docs/item8-retention-evidence.md"

BLOCK_MANIFEST_REL = "block-manifest.json"
SIGNOFF_RECORD_REL = "block-manifest.signoff.json"

BITCELL_CSV_REL = "sim/bitcell-transient/results/bitcell_transient_results.csv"
BITCELL_RESULTS_DIR_REL = "sim/bitcell-transient/results"
BITCELL_LATEST_TS = "2026-11-02T18:46:05+00:00"
BITCELL_LATEST_SHA = "42e53c1"

AGED_READ_RUN_ID = "20261118T201556Z"
AGED_READ_POINTS_REL = f"sim/aged-read/results/aged_points_{AGED_READ_RUN_ID}.csv"
AGED_READ_SUMMARY_REL = f"sim/aged-read/results/aged_summary_{AGED_READ_RUN_ID}.json"
AGED_READ_REPORT_REL = f"sim/aged-read/results/klt_report_{AGED_READ_RUN_ID}.json"

CLOSED_LOOP_RUN_ID = "20261118T220449Z"
CLOSED_LOOP_VARIANTS = ("d2500", "d5030", "d8000", "d60000")
CLOSED_LOOP_EXCESS_VARIANT = "d60000"

SIGNOFF_KLT_PIN = "0.9.2"
ALL_CORNERS = ("tt", "ss", "ff", "sf", "fs")
ALL_TEMPS_C = (-40, 27, 125)
WARM_TEMPS_C = (27, 125)

BITCELL_REQUIRED_COLUMNS = (
    "timestamp_utc",
    "repo_git_sha",
    "pdk_open_pdks_commit",
    "ngspice_version",
    "corner",
    "temp_c",
    "stored_value",
    "c_sn_ff",
    "c_sn_source",
    "vdd_v",
    "vrbl_bias_v",
    "t_edge_ns",
    "t_wl_pulse_ns",
    "t_rwl_pulse_ns",
    "tmax_s",
    "tstop_s",
    "v_sn_end_wl_pulse_v",
    "v_sn_after_write_settled_v",
    "v_sn_read_gate_v",
    "i_read_a",
    "i_rbl_deselect_a",
    "i_read_ratio_1_over_0",
    "v_sn_read_disturb_v",
    "v_sn_hold_start_v",
    "v_sn_hold_end_v",
    "hold_window_s",
    "dvdt_hold_start_v_per_s",
    "delta_v_sense_margin_v_ASSUMPTION",
    "t_ret_tran_s",
    "t_ret_linear_extrap_s",
    "notes",
)

AGED_READ_REQUIRED_COLUMNS = (
    "corner",
    "temperature_c",
    "kind",
    "case",
    "age_ns",
    "selected_row",
    "value",
    "neighbour_pattern",
    "write_order",
    "written_v",
    "pre_read_v",
    "post_sense_v",
    "droop_v",
    "read_disturb_v",
    "din_v",
    "dend_v",
    "tdec_s",
    "decision",
    "correct",
    "resolves",
    "within_refresh_bound",
    "meets_refresh_bound",
)

CLOSED_LOOP_REQUIRED_COLUMNS = (
    "corner",
    "temperature_c",
    "variant",
    "dwell_ns",
    "kind",
    "waveform",
    "case",
    "row",
    "data",
    "cycle",
    "written_v",
    "refop_sn_ref_v",
    "pre_read_v",
    "dec_v",
    "decision",
    "correct",
    "post_refresh_v",
    "restore_fraction",
    "restore_fraction_vs_written",
    "restored_090",
    "restored_095",
    "restored_098",
    "interval_loss_v",
)

BITCELL_ONLY_COLUMNS = frozenset(
    {
        "t_ret_tran_s",
        "t_ret_linear_extrap_s",
        "c_sn_source",
        "v_sn_hold_start_v",
        "delta_v_sense_margin_v_ASSUMPTION",
    }
)
AGED_READ_ONLY_COLUMNS = frozenset(
    {
        "age_ns",
        "selected_row",
        "neighbour_pattern",
        "resolves",
        "within_refresh_bound",
        "meets_refresh_bound",
    }
)
CLOSED_LOOP_ONLY_COLUMNS = frozenset(
    {
        "variant",
        "dwell_ns",
        "waveform",
        "cycle",
        "post_refresh_v",
        "restore_fraction",
        "restored_095",
    }
)


class ValidationError(RuntimeError):
    """Raised when a required evidence artifact is missing, mis-typed, or fails provenance checks."""

    def __init__(self, input_path: str, evidence_level: str, message: str) -> None:
        self.input_path = input_path
        self.evidence_level = evidence_level
        self.detail = message
        super().__init__(f"[{evidence_level}] {input_path}: {message}")


def _require_file(repo: Path, rel: str, evidence_level: str) -> Path:
    path = repo / rel
    if not path.is_file():
        raise ValidationError(rel, evidence_level, "required input file is missing")
    return path


def _load_json_file(repo: Path, rel: str, evidence_level: str) -> dict[str, Any]:
    path = _require_file(repo, rel, evidence_level)
    try:
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
        else:
            data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, EOFError) as exc:
        raise ValidationError(rel, evidence_level, f"unreadable or invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationError(rel, evidence_level, "JSON root must be an object")
    return data


def _load_csv_file(
    repo: Path,
    rel: str,
    evidence_level: str,
    expected_columns: tuple[str, ...],
    forbidden_columns: frozenset[str],
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    path = _require_file(repo, rel, evidence_level)
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            fieldnames = list(reader.fieldnames or [])
            rows: list[tuple[int, dict[str, str]]] = []
            for line_no, row in enumerate(reader, start=2):
                if None in row or any(v is None for v in row.values()):
                    raise ValidationError(
                        rel,
                        evidence_level,
                        f"malformed CSV row at line {line_no} (column count mismatch)",
                    )
                rows.append((line_no, row))
    except OSError as exc:
        raise ValidationError(rel, evidence_level, f"unreadable CSV: {exc}") from exc

    if not fieldnames:
        raise ValidationError(rel, evidence_level, "CSV has no header row")
    header_set = set(fieldnames)
    unexpected_level_cols = sorted(header_set & forbidden_columns)
    missing_cols = [c for c in expected_columns if c not in header_set]
    if unexpected_level_cols or missing_cols:
        parts = []
        if unexpected_level_cols:
            parts.append(
                "contains columns from a different evidence level: "
                + ", ".join(unexpected_level_cols)
            )
        if missing_cols:
            parts.append("missing required columns: " + ", ".join(missing_cols))
        raise ValidationError(rel, evidence_level, "source-type mismatch; " + "; ".join(parts))
    if not rows:
        raise ValidationError(rel, evidence_level, "CSV contains zero data rows")
    return fieldnames, rows


def _parse_float(raw: str, rel: str, evidence_level: str, field: str, line_no: int) -> float:
    try:
        val = float(raw)
    except ValueError as exc:
        raise ValidationError(
            rel, evidence_level, f"line {line_no}: non-numeric {field}={raw!r}"
        ) from exc
    if not math.isfinite(val):
        raise ValidationError(rel, evidence_level, f"line {line_no}: non-finite {field}={raw!r}")
    return val


def _parse_bool(raw: str, rel: str, evidence_level: str, field: str, line_no: int) -> bool:
    if raw == "True":
        return True
    if raw == "False":
        return False
    raise ValidationError(rel, evidence_level, f"line {line_no}: invalid boolean {field}={raw!r}")


def _close(a: float | None, b: float | None, tol: float = 1e-9) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(a - b) <= tol


def _instant(raw: str, rel: str, field: str, evidence_level: str) -> datetime:
    try:
        at = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(rel, evidence_level, f"invalid {field} {raw!r}") from exc
    if at.tzinfo is None:
        raise ValidationError(rel, evidence_level, f"{field} {raw!r} carries no time zone")
    return at


def _reports_reduced_into(
    repo: Path,
    hits: list[Path],
    row_ts: str,
    collected_cache: dict[str, str],
    evidence_level: str,
) -> list[Path]:
    """The one report of `hits` a CSV row stamped `row_ts` was reduced from.

    The archive keeps one `klt_report_<stem>_<RUN_ID>.json` per fleet run of
    the same request, so a stem alone stops identifying a report once a
    second run is archived. A row can only be reduced from reports collected
    before its own `timestamp_utc`: the latest such run is its own.
    """
    row_at = _instant(row_ts, BITCELL_CSV_REL, "timestamp_utc", evidence_level)
    collected: list[tuple[datetime, str]] = []
    for hit in hits:
        rel = hit.relative_to(repo).as_posix()
        if rel not in collected_cache:
            report = _load_json_file(repo, rel, evidence_level)
            remote = (report.get("environment") or {}).get("remote") or {}
            collected_cache[rel] = str(remote.get("client_collected_at") or "")
        if not collected_cache[rel]:
            raise ValidationError(
                rel, evidence_level, "klt report has no environment.remote.client_collected_at"
            )
        collected.append(
            (_instant(collected_cache[rel], rel, "client_collected_at", evidence_level), rel)
        )
    eligible = [(at, rel) for at, rel in collected if at <= row_at]
    if not eligible:
        return []
    newest = max(at for at, _ in eligible)
    own = [repo / rel for at, rel in eligible if at == newest]
    if len(own) != 1:
        raise ValidationError(
            ", ".join(p.name for p in own),
            evidence_level,
            f"several klt reports were collected at {newest.isoformat()}, before the CSV row's "
            f"{row_ts}: cannot tell which run the row was reduced from",
        )
    return own


def _extract_klt_fleet_provenance(
    report: dict[str, Any], rel: str, evidence_level: str
) -> dict[str, Any]:
    prov = report.get("provenance")
    env = report.get("environment")
    if not isinstance(prov, dict) or not isinstance(env, dict):
        raise ValidationError(rel, evidence_level, "klt report missing provenance or environment")
    remote = env.get("remote") or {}
    fleet = remote.get("fleet")
    worker_envs: list[dict[str, Any]] = []
    if isinstance(fleet, list) and fleet:
        for entry in fleet:
            if isinstance(entry, dict) and isinstance(entry.get("worker_environment"), dict):
                worker_envs.append(entry["worker_environment"])
    elif isinstance(remote, dict) and isinstance(remote.get("worker_environment"), dict):
        worker_envs.append(remote["worker_environment"])

    pdk_statuses = sorted(
        {
            str((w.get("pdk_stamp_comparison") or {}).get("status", "unavailable"))
            for w in worker_envs
        }
    )
    worker_pdk_stamps = sorted(
        {str((w.get("pdk") or {}).get("stamp_text", "unavailable")) for w in worker_envs}
    )
    sim_statuses = sorted(
        {
            str((w.get("engine_build_comparison") or {}).get("status", "unavailable"))
            for w in worker_envs
        }
    )
    worker_sims = sorted(
        {
            ngspice_major_version(str((w.get("simulator") or {}).get("version_banner", "")))
            or "unknown"
            for w in worker_envs
        }
    )
    netlist_obj = report.get("netlist")
    netlist_path = netlist_obj.get("path") if isinstance(netlist_obj, dict) else str(netlist_obj)
    pdk_prov = prov.get("pdk") or {}
    deck_prov = prov.get("deck") or {}
    input_prov = prov.get("input") or {}
    if report.get("status") != "pass":
        raise ValidationError(
            rel, evidence_level, f"klt report status={report.get('status')!r}, expected 'pass'"
        )
    nl_sha = env.get("netlist_sha256")
    inp_hash = input_prov.get("content_hash")
    if inp_hash and nl_sha and inp_hash != f"sha256:{nl_sha}":
        raise ValidationError(
            rel,
            evidence_level,
            f"provenance.input.content_hash ({inp_hash}) disagrees with environment.netlist_sha256 ({nl_sha})",
        )
    return {
        "report_path": rel,
        "status": report.get("status"),
        "corner_count": report.get("corner_count"),
        "netlist_path": netlist_path,
        "netlist_sha256": env.get("netlist_sha256"),
        "netlist_identity": env.get("netlist_identity"),
        "input_content_hash": input_prov.get("content_hash"),
        "models_lib_sha256": env.get("models_lib_sha256"),
        "engine_version": env.get("engine_version"),
        "klt_version": prov.get("klt_version"),
        "klayout_version": prov.get("klayout_version"),
        "declared_pdk_version": pdk_prov.get("version"),
        "pdk_ambiguous_sources": list(pdk_prov.get("ambiguous_sources") or []),
        "deck_released": deck_prov.get("released"),
        "job_ids": sorted(remote.get("job_ids") or ([remote["job_id"]] if remote.get("job_id") else [])),
        "worker_count": len(worker_envs),
        "worker_pdk_stamp_statuses": pdk_statuses,
        "worker_pdk_stamps": worker_pdk_stamps,
        "worker_sim_comparison_statuses": sim_statuses,
        "worker_simulators": worker_sims,
    }


def _pin_flags_from_klt(klt_prov: dict[str, Any]) -> list[str]:
    flags: list[str] = ["design_git_revision_unavailable_in_record"]
    statuses = klt_prov["worker_pdk_stamp_statuses"]
    if statuses != ["match"]:
        flags.append(f"pdk_stamp_comparison={','.join(statuses) or 'unavailable'}")
    if any(PDK_OPEN_PDKS_COMMIT not in s for s in klt_prov["worker_pdk_stamps"]):
        flags.append(f"worker_pdk_mismatch_vs_pin({PDK_OPEN_PDKS_COMMIT[:7]})")
    if klt_prov["worker_simulators"] != [NGSPICE_VERSION_PIN]:
        flags.append(
            f"simulator_mismatch({','.join(klt_prov['worker_simulators']) or 'unknown'}_vs_{NGSPICE_VERSION_PIN})"
        )
    klt_ver = str(klt_prov.get("klt_version") or "")
    if klt_ver != SIGNOFF_KLT_PIN:
        flags.append(f"klt_version={klt_ver or 'unavailable'}_vs_signoff_pin({SIGNOFF_KLT_PIN})")
    if klt_prov["pdk_ambiguous_sources"]:
        flags.append(
            "pdk_ambiguous_sources=" + ",".join(klt_prov["pdk_ambiguous_sources"])
        )
    if klt_prov["deck_released"] is False:
        flags.append("pdk_deck_released=false")
    return flags


def _load_signoff_item8_status(repo: Path) -> dict[str, Any]:
    manifest = _load_json_file(repo, BLOCK_MANIFEST_REL, "signoff_context")
    signoff = _load_json_file(repo, SIGNOFF_RECORD_REL, "signoff_context")
    evidence = manifest.get("evidence") or {}
    item8_rows = [
        {
            "partition": item.get("partition"),
            "status": item.get("status"),
            "reason": item.get("reason"),
            "citation": item.get("citation"),
        }
        for item in signoff.get("items") or []
        if isinstance(item, dict) and item.get("id") == 8
    ]
    return {
        "block_manifest_path": BLOCK_MANIFEST_REL,
        "signoff_record_path": SIGNOFF_RECORD_REL,
        "manifest_has_8_analog": "8.analog" in evidence,
        "manifest_has_8_digital": "8.digital" in evidence,
        "t1_met_count": signoff.get("t1_met_count"),
        "t1_item_count": signoff.get("t1_item_count"),
        "tier": signoff.get("tier"),
        "item8_rows": item8_rows,
    }


def _classify_bitcell_blank_reason(stored_value: int, notes: str) -> str:
    lower = notes.lower()
    if stored_value == 0:
        return "undefined_for_stored_0"
    if "write-margin failure" in lower or "0.05 v floor" in lower:
        return "write_margin_failure_threshold_below_0p05v_floor"
    if "blank" in lower:
        return "blank_recorded_in_notes"
    return "blank_without_classified_reason"


def _reduce_isolated_cell(repo: Path) -> dict[str, Any]:
    level = "isolated_cell"
    _, raw_rows = _load_csv_file(
        repo,
        BITCELL_CSV_REL,
        level,
        BITCELL_REQUIRED_COLUMNS,
        AGED_READ_ONLY_COLUMNS | CLOSED_LOOP_ONLY_COLUMNS,
    )

    klt_cache: dict[str, dict[str, Any]] = {}
    collected_cache: dict[str, str] = {}
    parsed_rows: list[dict[str, Any]] = []
    by_group: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)

    for line_no, r in raw_rows:
        corner = r["corner"].strip()
        if corner not in ALL_CORNERS:
            raise ValidationError(BITCELL_CSV_REL, level, f"line {line_no}: unknown corner {corner!r}")
        stored_raw = r["stored_value"].strip()
        if stored_raw not in ("0", "1"):
            raise ValidationError(
                BITCELL_CSV_REL, level, f"line {line_no}: invalid stored_value={stored_raw!r}"
            )
        stored_value = int(stored_raw)
        temp_c = int(_parse_float(r["temp_c"], BITCELL_CSV_REL, level, "temp_c", line_no))
        c_sn_ff = _parse_float(r["c_sn_ff"], BITCELL_CSV_REL, level, "c_sn_ff", line_no)
        vdd_v = _parse_float(r["vdd_v"], BITCELL_CSV_REL, level, "vdd_v", line_no)
        vrbl_v = _parse_float(r["vrbl_bias_v"], BITCELL_CSV_REL, level, "vrbl_bias_v", line_no)
        t_wl_ns = _parse_float(r["t_wl_pulse_ns"], BITCELL_CSV_REL, level, "t_wl_pulse_ns", line_no)
        v_written = _parse_float(
            r["v_sn_after_write_settled_v"], BITCELL_CSV_REL, level, "v_sn_after_write_settled_v", line_no
        )
        v_hold_start = _parse_float(
            r["v_sn_hold_start_v"], BITCELL_CSV_REL, level, "v_sn_hold_start_v", line_no
        )
        v_hold_end = _parse_float(
            r["v_sn_hold_end_v"], BITCELL_CSV_REL, level, "v_sn_hold_end_v", line_no
        )
        hold_window_s = _parse_float(
            r["hold_window_s"], BITCELL_CSV_REL, level, "hold_window_s", line_no
        )
        delta_v = _parse_float(
            r["delta_v_sense_margin_v_ASSUMPTION"],
            BITCELL_CSV_REL,
            level,
            "delta_v_sense_margin_v_ASSUMPTION",
            line_no,
        )
        t_tran_raw = r["t_ret_tran_s"].strip()
        t_lin_raw = r["t_ret_linear_extrap_s"].strip()
        t_ret_tran_s = (
            _parse_float(t_tran_raw, BITCELL_CSV_REL, level, "t_ret_tran_s", line_no)
            if t_tran_raw != ""
            else None
        )
        t_ret_lin_s = (
            _parse_float(t_lin_raw, BITCELL_CSV_REL, level, "t_ret_linear_extrap_s", line_no)
            if t_lin_raw != ""
            else None
        )
        notes = r["notes"].strip()
        blank_reason = None
        if t_ret_tran_s is None:
            if not notes:
                raise ValidationError(
                    BITCELL_CSV_REL,
                    level,
                    f"line {line_no}: blank t_ret_tran_s has no recorded reason in notes",
                )
            blank_reason = _classify_bitcell_blank_reason(stored_value, notes)

        pdk_stamp = r["pdk_open_pdks_commit"].strip()
        sim_banner = r["ngspice_version"].strip()
        sim_major = ngspice_major_version(sim_banner) or "unknown"
        if not r["timestamp_utc"].strip() or not r["repo_git_sha"].strip():
            raise ValidationError(
                BITCELL_CSV_REL, level, f"line {line_no}: missing timestamp_utc or repo_git_sha"
            )

        linked_reports: list[str] = []
        linked_netlist_sha: str | None = None
        linked_klt_version: str | None = None
        pdk_cmp_status: str | None = None
        m = re.search(r"hold\s+(request_\S+)\s*;\s*read\s+(request_\S+?)(?:;|$)", notes)
        if m:
            bt_dir = repo / BITCELL_RESULTS_DIR_REL
            for stem_idx, stem in enumerate((m.group(1), m.group(2))):
                suffix = stem.removeprefix("request_")
                hits = sorted(bt_dir.glob(f"klt_report_{suffix}_*.json"))
                if hits:
                    hits = _reports_reduced_into(
                        repo, hits, r["timestamp_utc"], collected_cache, level
                    )
                if len(hits) != 1:
                    raise ValidationError(
                        f"{BITCELL_RESULTS_DIR_REL}/klt_report_{suffix}_*.json",
                        level,
                        f"line {line_no}: expected 1 linked klt report for {stem}, found {len(hits)}",
                    )
                rel_rep = hits[0].relative_to(repo).as_posix()
                linked_reports.append(rel_rep)
                if rel_rep not in klt_cache:
                    rep_json = _load_json_file(repo, rel_rep, level)
                    klt_cache[rel_rep] = _extract_klt_fleet_provenance(rep_json, rel_rep, level)
                kp = klt_cache[rel_rep]
                expected_nl = f"sim/bitcell-transient/bitcell_d{stored_value}.spice"
                if kp["netlist_path"] != expected_nl:
                    raise ValidationError(
                        rel_rep,
                        level,
                        f"linked report netlist {kp['netlist_path']!r} != expected {expected_nl!r}",
                    )
                if stem_idx == 0:
                    linked_netlist_sha = kp["netlist_sha256"]
                    linked_klt_version = kp["klt_version"]
                    pdk_cmp_status = ",".join(kp["worker_pdk_stamp_statuses"])

        pin_flags: list[str] = []
        if pdk_stamp != PDK_OPEN_PDKS_COMMIT:
            if pdk_cmp_status == "mismatch" or "pdk_stamp_comparison=mismatch" in notes:
                pin_flags.append(f"pdk_stamp_comparison=mismatch({pdk_stamp}_vs_pin_{PDK_OPEN_PDKS_COMMIT[:7]})")
            else:
                pin_flags.append(f"pdk_mismatch({pdk_stamp[:12]}_vs_pin_{PDK_OPEN_PDKS_COMMIT[:7]})")
        if sim_major != NGSPICE_VERSION_PIN:
            pin_flags.append(f"simulator_mismatch({sim_major}_vs_{NGSPICE_VERSION_PIN})")
        if not linked_reports:
            pin_flags.append("no_linked_klt_report_or_netlist_digest")
        elif linked_klt_version and linked_klt_version != SIGNOFF_KLT_PIN:
            pin_flags.append(f"klt_version={linked_klt_version}_vs_signoff_pin({SIGNOFF_KLT_PIN})")

        entry = {
            "row_id": f"line_{line_no}",
            "csv_line": line_no,
            "source_path": BITCELL_CSV_REL,
            "linked_reports": linked_reports,
            "timestamp_utc": r["timestamp_utc"].strip(),
            "repo_git_sha": r["repo_git_sha"].strip(),
            "netlist_sha256": linked_netlist_sha,
            "pdk_stamp": pdk_stamp,
            "pdk_stamp_comparison": pdk_cmp_status
            or ("mismatch" if "pdk_stamp_comparison=mismatch" in notes else "not_recorded"),
            "simulator_raw": sim_banner,
            "simulator_major": sim_major,
            "corner": corner,
            "temp_c": temp_c,
            "stored_value": stored_value,
            "c_sn_ff": c_sn_ff,
            "c_sn_source": r["c_sn_source"].strip(),
            "vdd_v": vdd_v,
            "vrbl_bias_v": vrbl_v,
            "t_wl_pulse_ns": t_wl_ns,
            "v_sn_after_write_settled_v": v_written,
            "v_sn_hold_start_v": v_hold_start,
            "v_sn_hold_end_v": v_hold_end,
            "hold_window_s": hold_window_s,
            "delta_v_sense_margin_v_ASSUMPTION": delta_v,
            "t_ret_tran_s": t_ret_tran_s,
            "t_ret_linear_extrap_s": t_ret_lin_s,
            "blank_reason": blank_reason,
            "pin_flags": pin_flags,
            "notes": notes,
        }
        parsed_rows.append(entry)
        gkey = (
            entry["timestamp_utc"],
            entry["repo_git_sha"],
            r["c_sn_ff"].strip(),
            entry["c_sn_source"],
            r["t_wl_pulse_ns"].strip(),
        )
        by_group[gkey].append(entry)

    run_groups: list[dict[str, Any]] = []
    for (ts, sha, c_sn_str, c_sn_src, twl_str), items in by_group.items():
        d1 = [x for x in items if x["stored_value"] == 1]
        d0 = [x for x in items if x["stored_value"] == 0]
        d1_tran = [x for x in d1 if x["t_ret_tran_s"] is not None]
        d1_blank = [x for x in d1 if x["t_ret_tran_s"] is None]
        lim_tran = min(d1_tran, key=lambda x: x["t_ret_tran_s"]) if d1_tran else None
        lim_lin = (
            min(
                (x for x in d1 if x["t_ret_linear_extrap_s"] is not None),
                key=lambda x: x["t_ret_linear_extrap_s"],
            )
            if any(x["t_ret_linear_extrap_s"] is not None for x in d1)
            else None
        )
        run_groups.append(
            {
                "timestamp_utc": ts,
                "repo_git_sha": sha,
                "c_sn_ff": float(c_sn_str),
                "c_sn_source": c_sn_src,
                "t_wl_pulse_ns": float(twl_str),
                "total_rows": len(items),
                "stored1_rows": len(d1),
                "stored0_rows": len(d0),
                "stored1_with_t_ret_tran": len(d1_tran),
                "stored1_blank_t_ret_tran": len(d1_blank),
                "blank_stored1_corners": [f"{x['corner']}/{x['temp_c']}C" for x in d1_blank],
                "pdk_stamp": items[0]["pdk_stamp"],
                "pdk_stamp_comparison": items[0]["pdk_stamp_comparison"],
                "simulator_major": items[0]["simulator_major"],
                "has_linked_klt_reports": bool(items[0]["linked_reports"]),
                "limiting_t_ret_tran": (
                    {
                        "row_id": lim_tran["row_id"],
                        "corner": lim_tran["corner"],
                        "temp_c": lim_tran["temp_c"],
                        "v_sn_hold_start_v": lim_tran["v_sn_hold_start_v"],
                        "t_ret_tran_s": lim_tran["t_ret_tran_s"],
                        "t_ret_linear_extrap_s": lim_tran["t_ret_linear_extrap_s"],
                    }
                    if lim_tran
                    else None
                ),
                "limiting_t_ret_linear_extrap": (
                    {
                        "row_id": lim_lin["row_id"],
                        "corner": lim_lin["corner"],
                        "temp_c": lim_lin["temp_c"],
                        "t_ret_linear_extrap_s": lim_lin["t_ret_linear_extrap_s"],
                    }
                    if lim_lin
                    else None
                ),
                "pin_flags": sorted({f for x in items for f in x["pin_flags"]}),
            }
        )

    latest_rows = [
        x
        for x in parsed_rows
        if x["timestamp_utc"] == BITCELL_LATEST_TS and x["repo_git_sha"] == BITCELL_LATEST_SHA
    ]
    if len(latest_rows) != 30:
        raise ValidationError(
            BITCELL_CSV_REL,
            level,
            f"expected 30 rows for latest batch run ({BITCELL_LATEST_TS}, {BITCELL_LATEST_SHA}), "
            f"found {len(latest_rows)}",
        )
    latest_d1_tran = [x for x in latest_rows if x["stored_value"] == 1 and x["t_ret_tran_s"] is not None]
    latest_limiting = min(latest_d1_tran, key=lambda x: x["t_ret_tran_s"])

    return {
        "evidence_level": level,
        "source_path": BITCELL_CSV_REL,
        "linked_report_count": len(klt_cache),
        "total_rows": len(parsed_rows),
        "run_groups": run_groups,
        "latest_run": {
            "timestamp_utc": BITCELL_LATEST_TS,
            "repo_git_sha": BITCELL_LATEST_SHA,
            "c_sn_ff": latest_rows[0]["c_sn_ff"],
            "c_sn_source": latest_rows[0]["c_sn_source"],
            "delta_v_sense_margin_v_ASSUMPTION": latest_rows[0]["delta_v_sense_margin_v_ASSUMPTION"],
            "loading": "Isolated single 2T bitcell (design/gain_cell_2t.spice); lumped C_SN=0.672741 fF extracted + intrinsic device C; ideal VRBL=0.9 V voltage source; no column/neighbour/latch loading",
            "criterion": "Elapsed hold time for V(sn) to droop by ASSUMED delta_V=0.9 V below v_sn_hold_start_v (transient cubic ladder crossing vs linear initial-slope extrapolation); threshold <= 0.05 V floor is a write-margin failure (t_ret_tran_s blank)",
            "tested_corners": list(ALL_CORNERS),
            "tested_temps_c": list(ALL_TEMPS_C),
            "netlist_sha256_by_stored_value": {
                str(sv): sorted({x["netlist_sha256"] for x in latest_rows if x["stored_value"] == sv and x["netlist_sha256"]})
                for sv in (1, 0)
            },
            "limiting_corner": f"{latest_limiting['corner']}/{latest_limiting['temp_c']}C",
            "limiting_row_id": latest_limiting["row_id"],
            "limiting_v_sn_hold_start_v": latest_limiting["v_sn_hold_start_v"],
            "limiting_t_ret_tran_s": latest_limiting["t_ret_tran_s"],
            "limiting_t_ret_linear_extrap_s": latest_limiting["t_ret_linear_extrap_s"],
            "blank_stored1_count": sum(
                1 for x in latest_rows if x["stored_value"] == 1 and x["t_ret_tran_s"] is None
            ),
            "pin_flags": sorted({f for x in latest_rows for f in x["pin_flags"]}),
            "rows": latest_rows,
        },
    }


def _reduce_loaded_column(repo: Path) -> dict[str, Any]:
    level = "loaded_column"
    summary = _load_json_file(repo, AGED_READ_SUMMARY_REL, level)
    klt_raw = _load_json_file(repo, AGED_READ_REPORT_REL, level)
    klt_prov = _extract_klt_fleet_provenance(klt_raw, AGED_READ_REPORT_REL, level)

    if summary.get("run_id") != AGED_READ_RUN_ID:
        raise ValidationError(
            AGED_READ_SUMMARY_REL,
            level,
            f"unexpected run_id={summary.get('run_id')!r}, expected {AGED_READ_RUN_ID!r}",
        )
    sources = summary.get("sources")
    assumptions = summary.get("assumptions")
    corners_meta = summary.get("corners")
    if (
        not isinstance(sources, dict)
        or sources.get("deck") != "aged_read.spice"
        or not isinstance(assumptions, dict)
        or not isinstance(corners_meta, list)
        or not corners_meta
    ):
        raise ValidationError(
            AGED_READ_SUMMARY_REL,
            level,
            "summary JSON does not match aged-read schema or expected deck 'aged_read.spice'",
        )

    if klt_prov["netlist_path"] != "sim/aged-read/aged_read.spice":
        raise ValidationError(
            AGED_READ_REPORT_REL,
            level,
            f"klt report netlist {klt_prov['netlist_path']!r} != 'sim/aged-read/aged_read.spice'",
        )
    if summary.get("netlist_sha256") != klt_prov["netlist_sha256"]:
        raise ValidationError(
            AGED_READ_SUMMARY_REL,
            level,
            "netlist_sha256 disagrees with linked klt_report provenance",
        )
    if summary.get("models_lib_sha256") != klt_prov["models_lib_sha256"]:
        raise ValidationError(
            AGED_READ_SUMMARY_REL,
            level,
            "models_lib_sha256 disagrees with linked klt_report provenance",
        )
    if sorted(summary.get("batch_fleet_jobs") or []) != klt_prov["job_ids"]:
        raise ValidationError(
            AGED_READ_SUMMARY_REL,
            level,
            "batch_fleet_jobs disagrees with linked klt_report remote.job_ids",
        )

    _, raw_rows = _load_csv_file(
        repo,
        AGED_READ_POINTS_REL,
        level,
        AGED_READ_REQUIRED_COLUMNS,
        BITCELL_ONLY_COLUMNS | CLOSED_LOOP_ONLY_COLUMNS,
    )

    allowed_ages = {int(a) for a in assumptions.get("ages_ns") or []}
    allowed_patterns = set(assumptions.get("neighbour_patterns") or [])
    by_corner: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)

    for line_no, r in raw_rows:
        corner = r["corner"].strip()
        if corner not in ALL_CORNERS:
            raise ValidationError(
                AGED_READ_POINTS_REL, level, f"line {line_no}: unknown corner {corner!r}"
            )
        temp_c = int(_parse_float(r["temperature_c"], AGED_READ_POINTS_REL, level, "temperature_c", line_no))
        kind = r["kind"].strip()
        if kind not in ("main", "control_weak_write"):
            raise ValidationError(
                AGED_READ_POINTS_REL, level, f"line {line_no}: unexpected kind={kind!r}"
            )
        age_ns = int(_parse_float(r["age_ns"], AGED_READ_POINTS_REL, level, "age_ns", line_no))
        if age_ns not in allowed_ages:
            raise ValidationError(
                AGED_READ_POINTS_REL, level, f"line {line_no}: age_ns={age_ns} not in summary ages_ns"
            )
        sel_row = int(_parse_float(r["selected_row"], AGED_READ_POINTS_REL, level, "selected_row", line_no))
        val = int(_parse_float(r["value"], AGED_READ_POINTS_REL, level, "value", line_no))
        pat = r["neighbour_pattern"].strip()
        if pat not in allowed_patterns:
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"line {line_no}: neighbour_pattern={pat!r} not in summary neighbour_patterns",
            )
        entry = {
            "corner": corner,
            "temperature_c": temp_c,
            "kind": kind,
            "case": r["case"].strip(),
            "age_ns": age_ns,
            "selected_row": sel_row,
            "value": val,
            "neighbour_pattern": pat,
            "written_v": _parse_float(r["written_v"], AGED_READ_POINTS_REL, level, "written_v", line_no),
            "pre_read_v": _parse_float(r["pre_read_v"], AGED_READ_POINTS_REL, level, "pre_read_v", line_no),
            "post_sense_v": _parse_float(r["post_sense_v"], AGED_READ_POINTS_REL, level, "post_sense_v", line_no),
            "droop_v": _parse_float(r["droop_v"], AGED_READ_POINTS_REL, level, "droop_v", line_no),
            "read_disturb_v": _parse_float(r["read_disturb_v"], AGED_READ_POINTS_REL, level, "read_disturb_v", line_no),
            "din_v": _parse_float(r["din_v"], AGED_READ_POINTS_REL, level, "din_v", line_no),
            "dend_v": _parse_float(r["dend_v"], AGED_READ_POINTS_REL, level, "dend_v", line_no),
            "tdec_s": _parse_float(r["tdec_s"], AGED_READ_POINTS_REL, level, "tdec_s", line_no)
            if r["tdec_s"].strip() != ""
            else None,
            "decision": r["decision"].strip(),
            "correct": _parse_bool(r["correct"].strip(), AGED_READ_POINTS_REL, level, "correct", line_no),
            "resolves": _parse_bool(r["resolves"].strip(), AGED_READ_POINTS_REL, level, "resolves", line_no),
            "within_refresh_bound": _parse_bool(
                r["within_refresh_bound"].strip(), AGED_READ_POINTS_REL, level, "within_refresh_bound", line_no
            ),
            "meets_refresh_bound": _parse_bool(
                r["meets_refresh_bound"].strip(), AGED_READ_POINTS_REL, level, "meets_refresh_bound", line_no
            ),
        }
        by_corner[(corner, temp_c)].append(entry)

    expected_corner_keys = {(c["process"], int(c["temperature_c"])) for c in corners_meta}
    if set(by_corner.keys()) != expected_corner_keys:
        raise ValidationError(
            AGED_READ_POINTS_REL,
            level,
            f"corner set {sorted(by_corner.keys())} disagrees with summary {sorted(expected_corner_keys)}",
        )

    corner_rows: list[dict[str, Any]] = []
    all_main: list[dict[str, Any]] = []
    for cm in corners_meta:
        ckey = (cm["process"], int(cm["temperature_c"]))
        rows_c = by_corner[ckey]
        main_c = [x for x in rows_c if x["kind"] == "main"]
        ctl_c = [x for x in rows_c if x["kind"] != "main"]
        all_main.extend(main_c)
        if len(rows_c) != cm["points"] or len(main_c) != cm["main_points"]:
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"corner {ckey}: row count ({len(rows_c)}/{len(main_c)}) disagrees with summary "
                f"({cm['points']}/{cm['main_points']})",
            )
        within_c = [x for x in main_c if x["within_refresh_bound"]]
        fail_within = sum(1 for x in within_c if not x["resolves"])
        fail_total = sum(1 for x in main_c if not x["resolves"])
        if fail_within != cm["failing_points_within_bound"] or fail_total != cm["failing_points_total"]:
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"corner {ckey}: failing point counts disagree with summary JSON",
            )
        min_pre_bound = min(x["pre_read_v"] for x in within_c if x["value"] == 1)
        max_age = max(allowed_ages)
        min_pre_max = min(x["pre_read_v"] for x in main_c if x["value"] == 1 and x["age_ns"] == max_age)
        max_droop_bound = max(x["droop_v"] for x in within_c if x["value"] == 1)
        if not (
            _close(min_pre_bound, cm["min_pre_read_stored1_within_bound_v"])
            and _close(min_pre_max, cm["min_pre_read_stored1_longest_age_v"])
            and _close(max_droop_bound, cm["max_droop_stored1_within_bound_v"])
        ):
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"corner {ckey}: storage-node metrics disagree with summary JSON",
            )

        recomputed_bounds: dict[str, dict[str, int | None]] = {}
        for bkey in sorted({(x["value"], x["selected_row"], x["neighbour_pattern"]) for x in main_c}):
            series = sorted(
                (x for x in main_c if (x["value"], x["selected_row"], x["neighbour_pattern"]) == bkey),
                key=lambda x: x["age_ns"],
            )
            bad = [x["age_ns"] for x in series if not x["resolves"]]
            first_bad = bad[0] if bad else None
            ok_below = [
                x["age_ns"] for x in series if x["resolves"] and (first_bad is None or x["age_ns"] < first_bad)
            ]
            recomputed_bounds[f"v{bkey[0]}_r{bkey[1]}_{bkey[2]}"] = {
                "last_resolving_age_ns": ok_below[-1] if ok_below else None,
                "first_failing_age_ns": first_bad,
            }
        if recomputed_bounds != cm["failure_boundary_by_case"]:
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"corner {ckey}: failure_boundary_by_case disagrees with summary JSON",
            )

        ctl_detected = bool(ctl_c) and not any(x["resolves"] for x in ctl_c)
        if ctl_detected != cm["negative_control_detected"] or len(ctl_c) != cm["negative_control_points"]:
            raise ValidationError(
                AGED_READ_POINTS_REL,
                level,
                f"corner {ckey}: negative control detection disagrees with summary JSON",
            )

        v1_main = [x for x in main_c if x["value"] == 1]
        v1_at_max = [x for x in v1_main if x["age_ns"] == max_age]
        worst_din_v1 = max(v1_main, key=lambda x: x["din_v"])
        last_ok_vals = [b["last_resolving_age_ns"] for b in recomputed_bounds.values() if b["last_resolving_age_ns"] is not None]
        first_bad_vals = [b["first_failing_age_ns"] for b in recomputed_bounds.values() if b["first_failing_age_ns"] is not None]

        corner_rows.append(
            {
                "corner": cm["process"],
                "temp_c": int(cm["temperature_c"]),
                "main_points": len(main_c),
                "written_stored1_min_v": min(x["written_v"] for x in v1_main),
                "min_pre_read_stored1_within_bound_v": min_pre_bound,
                "max_droop_stored1_within_bound_v": max_droop_bound,
                "min_pre_read_stored1_longest_age_v": min_pre_max,
                "max_droop_stored1_longest_age_v": max(x["droop_v"] for x in v1_at_max),
                "worst_din_stored1_v": worst_din_v1["din_v"],
                "worst_din_stored1_case": worst_din_v1["case"],
                "worst_din_stored1_dend_v": worst_din_v1["dend_v"],
                "last_resolving_age_ns_min": min(last_ok_vals) if last_ok_vals else None,
                "first_failing_age_ns_min": min(first_bad_vals) if first_bad_vals else None,
                "failing_points_within_bound": fail_within,
                "failing_points_total": fail_total,
                "zero_hold_all_resolve": cm["zero_hold_all_resolve"],
                "negative_control_detected": ctl_detected,
                "negative_control_points": len(ctl_c),
            }
        )

    main_v1 = [x for x in all_main if x["value"] == 1]
    lim_droop = max(main_v1, key=lambda x: x["droop_v"])
    lim_pre_bound = min((x for x in main_v1 if x["within_refresh_bound"]), key=lambda x: x["pre_read_v"])
    lim_pre_all = min(main_v1, key=lambda x: x["pre_read_v"])
    lim_din_v1 = max(main_v1, key=lambda x: x["din_v"])

    return {
        "evidence_level": level,
        "run_id": AGED_READ_RUN_ID,
        "source_paths": {
            "points_csv": AGED_READ_POINTS_REL,
            "summary_json": AGED_READ_SUMMARY_REL,
            "klt_report": AGED_READ_REPORT_REL,
        },
        "design_revision": None,
        "design_input_digest": {
            "netlist_sha256": summary["netlist_sha256"],
            "netlist_identity": klt_prov["netlist_identity"],
            "models_lib_sha256": summary["models_lib_sha256"],
        },
        "klt_provenance": klt_prov,
        "pin_flags": _pin_flags_from_klt(klt_prov),
        "loading": {
            "rows_per_column": 4,
            "c_rbl_ff": assumptions["c_rbl_ff"],
            "c_sn_ff_array_min_wiring": assumptions["c_sn_ff_array_min_wiring"],
            "vrbl_v": assumptions["vrbl_v"],
            "dvref_v": assumptions["dvref_v"],
            "drivers": assumptions["drivers"],
            "mismatch": assumptions["mismatch"],
            "selected_rows": [0, 1, 2, 3],
            "neighbour_patterns": list(assumptions["neighbour_patterns"]),
            "ages_ns": list(assumptions["ages_ns"]),
            "selected_row_axis_note": "Lumped C_RBL with no per-row RC makes rows 0-3 degenerate (0/800 groups differ across rows)",
        },
        "criterion": (
            f"PROVISIONAL ASSUMPTION (sense-stage criterion): correct polarity, |dend| >= {assumptions['resolve_v']} V, "
            f"0 < tdec <= {assumptions['t_window_s'] * 1e9:.1f} ns; refresh bound {assumptions['refresh_bound_s_ratified_read_only'] * 1e6:.2f} us read-only"
        ),
        "tested_corners": list(ALL_CORNERS),
        "tested_temps_c": list(WARM_TEMPS_C),
        "untested_temps_c": [-40],
        "total_points": len(raw_rows),
        "total_main_points": len(all_main),
        "failing_main_points_total": sum(c["failing_points_total"] for c in corner_rows),
        "all_corners_all_within_bound_resolve": summary["all_corners_all_within_bound_resolve"],
        "zero_hold_control_ok_all_corners": summary["zero_hold_control_ok_all_corners"],
        "negative_control_detected_all_corners": summary["negative_control_detected_all_corners"],
        "sampled_last_resolving_age_ns": min(c["last_resolving_age_ns_min"] for c in corner_rows),
        "sampled_first_failing_age_ns": None
        if all(c["first_failing_age_ns_min"] is None for c in corner_rows)
        else min(c["first_failing_age_ns_min"] for c in corner_rows if c["first_failing_age_ns_min"] is not None),
        "limiting_results": {
            "max_droop_and_min_pre_read_at_12us": {
                "corner": f"{lim_pre_all['corner']}/{lim_pre_all['temperature_c']}C",
                "age_ns": lim_pre_all["age_ns"],
                "selected_row": lim_pre_all["selected_row"],
                "neighbour_pattern": lim_pre_all["neighbour_pattern"],
                "written_v": lim_pre_all["written_v"],
                "pre_read_v": lim_pre_all["pre_read_v"],
                "droop_v": lim_pre_all["droop_v"],
                "din_v": lim_pre_all["din_v"],
                "dend_v": lim_pre_all["dend_v"],
                "resolves": lim_pre_all["resolves"],
            },
            "min_pre_read_within_5p03us_bound": {
                "corner": f"{lim_pre_bound['corner']}/{lim_pre_bound['temperature_c']}C",
                "age_ns": lim_pre_bound["age_ns"],
                "selected_row": lim_pre_bound["selected_row"],
                "neighbour_pattern": lim_pre_bound["neighbour_pattern"],
                "written_v": lim_pre_bound["written_v"],
                "pre_read_v": lim_pre_bound["pre_read_v"],
                "droop_v": lim_pre_bound["droop_v"],
                "resolves": lim_pre_bound["resolves"],
            },
            "max_droop_within_5p03us_bound": {
                "corner": f"{lim_droop['corner']}/{lim_droop['temperature_c']}C",
                "age_ns": 5030,
                "max_droop_v": next(
                    c["max_droop_stored1_within_bound_v"]
                    for c in corner_rows
                    if c["corner"] == lim_droop["corner"] and c["temp_c"] == lim_droop["temperature_c"]
                ),
                "min_pre_read_v": next(
                    c["min_pre_read_stored1_within_bound_v"]
                    for c in corner_rows
                    if c["corner"] == lim_droop["corner"] and c["temp_c"] == lim_droop["temperature_c"]
                ),
            },
            "smallest_abs_din_stored1": {
                "corner": f"{lim_din_v1['corner']}/{lim_din_v1['temperature_c']}C",
                "age_ns": lim_din_v1["age_ns"],
                "selected_row": lim_din_v1["selected_row"],
                "neighbour_pattern": lim_din_v1["neighbour_pattern"],
                "din_v": lim_din_v1["din_v"],
                "dend_v": lim_din_v1["dend_v"],
                "resolves": lim_din_v1["resolves"],
            },
        },
        "corners": corner_rows,
    }


def _reduce_closed_loop_variant(repo: Path, variant: str) -> dict[str, Any]:
    level = "closed_loop_refresh"
    pts_rel = f"sim/closed-loop-refresh/results/closed_loop_points_{variant}_{CLOSED_LOOP_RUN_ID}.csv"
    sum_rel = f"sim/closed-loop-refresh/results/closed_loop_summary_{variant}_{CLOSED_LOOP_RUN_ID}.json"
    rep_rel = f"sim/closed-loop-refresh/results/klt_report_{variant}_{CLOSED_LOOP_RUN_ID}.json.gz"

    summary = _load_json_file(repo, sum_rel, level)
    klt_raw = _load_json_file(repo, rep_rel, level)
    klt_prov = _extract_klt_fleet_provenance(klt_raw, rep_rel, level)

    if summary.get("run_id") != CLOSED_LOOP_RUN_ID or summary.get("variant") != variant:
        raise ValidationError(
            sum_rel,
            level,
            f"unexpected run_id/variant ({summary.get('run_id')!r}, {summary.get('variant')!r})",
        )
    expected_deck = f"closed_loop_{variant}.spice"
    if (summary.get("sources") or {}).get("deck") != expected_deck:
        raise ValidationError(sum_rel, level, f"unexpected sources.deck != {expected_deck!r}")
    expected_nl_path = f"sim/closed-loop-refresh/{expected_deck}"
    if klt_prov["netlist_path"] != expected_nl_path:
        raise ValidationError(
            rep_rel, level, f"klt report netlist {klt_prov['netlist_path']!r} != {expected_nl_path!r}"
        )
    if summary.get("netlist_sha256") != klt_prov["netlist_sha256"]:
        raise ValidationError(sum_rel, level, "netlist_sha256 disagrees with linked klt_report")
    if summary.get("models_lib_sha256") != klt_prov["models_lib_sha256"]:
        raise ValidationError(sum_rel, level, "models_lib_sha256 disagrees with linked klt_report")
    if sorted(summary.get("batch_fleet_jobs") or []) != klt_prov["job_ids"]:
        raise ValidationError(sum_rel, level, "batch_fleet_jobs disagrees with linked klt_report")

    _, raw_rows = _load_csv_file(
        repo,
        pts_rel,
        level,
        CLOSED_LOOP_REQUIRED_COLUMNS,
        BITCELL_ONLY_COLUMNS | AGED_READ_ONLY_COLUMNS,
    )

    expected_dwell = float(summary["dwell_ns"])
    expected_cycles = int(summary["cycles"])
    by_corner_kind: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)

    for line_no, r in raw_rows:
        if r["variant"].strip() != variant:
            raise ValidationError(
                pts_rel, level, f"line {line_no}: variant={r['variant']!r} != {variant!r}"
            )
        dwell_ns = _parse_float(r["dwell_ns"], pts_rel, level, "dwell_ns", line_no)
        if not _close(dwell_ns, expected_dwell):
            raise ValidationError(
                pts_rel, level, f"line {line_no}: dwell_ns={dwell_ns} != {expected_dwell}"
            )
        corner = r["corner"].strip()
        if corner not in ALL_CORNERS:
            raise ValidationError(pts_rel, level, f"line {line_no}: unknown corner {corner!r}")
        temp_c = int(_parse_float(r["temperature_c"], pts_rel, level, "temperature_c", line_no))
        kind = r["kind"].strip()
        wf = r["waveform"].strip()
        row_idx = int(_parse_float(r["row"], pts_rel, level, "row", line_no))
        data_bit = int(_parse_float(r["data"], pts_rel, level, "data", line_no))
        cycle = int(_parse_float(r["cycle"], pts_rel, level, "cycle", line_no))
        if not (1 <= cycle <= expected_cycles):
            raise ValidationError(
                pts_rel, level, f"line {line_no}: cycle={cycle} outside 1..{expected_cycles}"
            )
        rf_raw = r["restore_fraction"].strip()
        entry = {
            "corner": corner,
            "temperature_c": temp_c,
            "kind": kind,
            "waveform": wf,
            "case": r["case"].strip(),
            "row": row_idx,
            "data": data_bit,
            "cycle": cycle,
            "written_v": _parse_float(r["written_v"], pts_rel, level, "written_v", line_no),
            "pre_read_v": _parse_float(r["pre_read_v"], pts_rel, level, "pre_read_v", line_no),
            "dec_v": _parse_float(r["dec_v"], pts_rel, level, "dec_v", line_no),
            "decision": r["decision"].strip(),
            "correct": _parse_bool(r["correct"].strip(), pts_rel, level, "correct", line_no),
            "post_refresh_v": _parse_float(
                r["post_refresh_v"], pts_rel, level, "post_refresh_v", line_no
            ),
            "restore_fraction": _parse_float(rf_raw, pts_rel, level, "restore_fraction", line_no)
            if rf_raw != ""
            else None,
            "restored_090": _parse_bool(
                r["restored_090"].strip(), pts_rel, level, "restored_090", line_no
            ),
            "restored_095": _parse_bool(
                r["restored_095"].strip(), pts_rel, level, "restored_095", line_no
            ),
            "restored_098": _parse_bool(
                r["restored_098"].strip(), pts_rel, level, "restored_098", line_no
            ),
        }
        by_corner_kind[(corner, temp_c, kind)].append(entry)

    corners_meta = summary.get("corners") or []
    expected_ck_keys = {
        (c["process"], int(c["temperature_c"]), k)
        for c in corners_meta
        for k in (c.get("by_kind") or {})
    }
    if set(by_corner_kind.keys()) != expected_ck_keys:
        raise ValidationError(
            pts_rel,
            level,
            "set of (corner, temp, kind) keys in CSV disagrees with summary JSON",
        )

    kind_agg: dict[str, dict[str, Any]] = {}
    for c in corners_meta:
        proc = c["process"]
        temp_c = int(c["temperature_c"])
        c_label = f"{proc}/{temp_c}C"
        for kind, km in (c.get("by_kind") or {}).items():
            rows_k = by_corner_kind[(proc, temp_c, kind)]
            per_row: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for x in rows_k:
                per_row[f"{x['case']}_r{x['row']}"].append(x)
            for series in per_row.values():
                series.sort(key=lambda x: x["cycle"])
            bad_read = {
                rk: next((s["cycle"] for s in ser if not s["correct"]), None)
                for rk, ser in per_row.items()
            }
            bad_read = {rk: cyc for rk, cyc in bad_read.items() if cyc is not None}
            bad_rest = {
                rk: next((s["cycle"] for s in ser if not s["restored_095"]), None)
                for rk, ser in per_row.items()
            }
            bad_rest = {rk: cyc for rk, cyc in bad_rest.items() if cyc is not None}
            s1 = [x for x in rows_k if x["data"] == 1]
            min_pre1 = min(x["pre_read_v"] for x in s1)
            min_post1 = min(x["post_refresh_v"] for x in s1)
            min_rf1 = min(x["restore_fraction"] for x in s1 if x["restore_fraction"] is not None)
            if (
                len(per_row) != km["rows"]
                or len(bad_read) != km["rows_with_wrong_read"]
                or len(bad_rest) != km["rows_unrestored_095"]
                or (len(bad_read) == 0) != km["all_reads_correct"]
                or (len(bad_rest) == 0) != km["all_restored_095"]
                or bad_read != km["first_failure_cycle_by_row"]
                or bad_rest != km["first_unrestored_cycle_by_row"]
                or not _close(min_pre1, km["min_pre_read_stored1_v"])
                or not _close(min_post1, km["min_post_refresh_stored1_v"])
                or not _close(min_rf1, km["min_restore_fraction_stored1"])
            ):
                raise ValidationError(
                    pts_rel,
                    level,
                    f"corner {c_label} kind {kind}: CSV metrics disagree with summary JSON",
                )

            wfs = sorted({x["waveform"] for x in rows_k})
            agg = kind_agg.setdefault(
                kind,
                {
                    "kind": kind,
                    "waveforms": wfs,
                    "rows_per_corner": km["rows"],
                    "cycles": expected_cycles,
                    "corners_tested": 0,
                    "corners_all_reads_correct": 0,
                    "corners_all_restored_090": 0,
                    "corners_all_restored_095": 0,
                    "corners_all_restored_098": 0,
                    "min_written_stored1_v": None,
                    "min_pre_read_stored1_v": None,
                    "min_post_refresh_stored1_v": None,
                    "min_restore_fraction_stored1": None,
                    "failing_read_corners": [],
                    "failing_restore_095_corners": [],
                },
            )
            agg["corners_tested"] += 1
            if km["all_reads_correct"]:
                agg["corners_all_reads_correct"] += 1
            else:
                agg["failing_read_corners"].append(
                    {
                        "corner": c_label,
                        "rows_with_wrong_read": km["rows_with_wrong_read"],
                        "total_rows": km["rows"],
                        "first_failure_cycle_by_row": bad_read,
                    }
                )
            if all(x["restored_090"] for x in rows_k):
                agg["corners_all_restored_090"] += 1
            if km["all_restored_095"]:
                agg["corners_all_restored_095"] += 1
            else:
                agg["failing_restore_095_corners"].append(
                    {
                        "corner": c_label,
                        "rows_unrestored_095": km["rows_unrestored_095"],
                        "total_rows": km["rows"],
                        "first_unrestored_cycle_by_row": bad_rest,
                    }
                )
            if all(x["restored_098"] for x in rows_k):
                agg["corners_all_restored_098"] += 1
            min_wr1 = min(x["written_v"] for x in s1)
            for field, val in (
                ("min_written_stored1_v", min_wr1),
                ("min_pre_read_stored1_v", min_pre1),
                ("min_post_refresh_stored1_v", min_post1),
                ("min_restore_fraction_stored1", min_rf1),
            ):
                if agg[field] is None or val < agg[field]:
                    agg[field] = val

    assumptions = summary.get("assumptions") or {}
    return {
        "variant": variant,
        "run_id": CLOSED_LOOP_RUN_ID,
        "is_excess_dwell_control": variant == CLOSED_LOOP_EXCESS_VARIANT,
        "role": summary.get("role"),
        "dwell_ns": expected_dwell,
        "dwell_us": expected_dwell / 1000.0,
        "cycles": expected_cycles,
        "source_paths": {
            "points_csv": pts_rel,
            "summary_json": sum_rel,
            "klt_report": rep_rel,
        },
        "design_revision": None,
        "design_input_digest": {
            "netlist_sha256": summary["netlist_sha256"],
            "netlist_identity": klt_prov["netlist_identity"],
            "models_lib_sha256": summary["models_lib_sha256"],
        },
        "loading": {
            "rows_per_column": 4,
            "c_rbl_ff": assumptions.get("c_rbl_ff"),
            "c_sn_ff_array_min_wiring": assumptions.get("c_sn_ff_array_min_wiring"),
            "c_wbl_ff_not_extracted": assumptions.get("c_wbl_ff_not_extracted"),
            "vrbl_v": assumptions.get("vrbl_v"),
            "dvref_v": assumptions.get("dvref_v"),
            "drivers": assumptions.get("drivers"),
            "mismatch": assumptions.get("mismatch"),
        },
        "verdicts": summary.get("verdicts"),
        "klt_provenance": klt_prov,
        "pin_flags": _pin_flags_from_klt(klt_prov),
        "by_kind": [kind_agg[k] for k in sorted(kind_agg.keys())],
    }


def _reduce_closed_loop(repo: Path) -> dict[str, Any]:
    variants = [_reduce_closed_loop_variant(repo, v) for v in CLOSED_LOOP_VARIANTS]
    normal = [v for v in variants if not v["is_excess_dwell_control"]]
    excess = [v for v in variants if v["is_excess_dwell_control"]]
    d5030 = next(v for v in normal if v["variant"] == "d5030")
    d5030_main = next(k for k in d5030["by_kind"] if k["kind"] == "main")
    return {
        "evidence_level": "closed_loop_refresh",
        "run_id": CLOSED_LOOP_RUN_ID,
        "tested_corners": list(ALL_CORNERS),
        "tested_temps_c": list(WARM_TEMPS_C),
        "untested_temps_c": [-40],
        "criterion_read": (
            "PROVISIONAL ASSUMPTION: correct polarity against original written data with |dec_v| >= 0.9 V "
            "before write-back WWL rises, across all recorded cycles (finite horizon, not indefinite stability)"
        ),
        "criterion_restore": (
            "PROVISIONAL ASSUMPTION (open decision #578): stored '1' post_refresh_v / sn_ref >= 0.95 "
            "(also tracked at 0.90/0.98 against sim/refresh-replay 20261115T120746Z sn_ref); "
            "stored '0' post_refresh_v <= 0.05 V"
        ),
        "limiting_normal_result": {
            "variant": "d5030",
            "dwell_us": 5.03,
            "waveform": "ana",
            "kind": "main",
            "failing_corners": d5030_main["failing_read_corners"],
        },
        "normal_variants": normal,
        "excess_dwell_control_variants": excess,
    }


def build_evidence(repo: Path) -> dict[str, Any]:
    """Validate all fixed committed inputs and return the structured evidence inventory."""
    signoff_ctx = _load_signoff_item8_status(repo)
    isolated = _reduce_isolated_cell(repo)
    loaded_col = _reduce_loaded_column(repo)
    closed_loop = _reduce_closed_loop(repo)
    return {
        "schema_version": 1,
        "issue": 603,
        "tracker_issue": 13,
        "pinned_pdk_open_pdks_commit": PDK_OPEN_PDKS_COMMIT,
        "pinned_simulator": NGSPICE_VERSION_PIN,
        "signoff_klt_pin": SIGNOFF_KLT_PIN,
        "signoff_context": signoff_ctx,
        "isolated_cell": isolated,
        "loaded_column": loaded_col,
        "closed_loop_refresh": closed_loop,
        "remaining_gaps": [
            {
                "category": "toolchain_and_provenance",
                "summary": (
                    "Isolated-cell transient records (sim/bitcell-transient) are all ngspice-46 under open_pdks "
                    "c6d73a3 (pdk_stamp_comparison=mismatch on the 42e53c1 batch run), awaiting re-qualification "
                    "under pinned f6eeac7 + ngspice-47 (#182). Loaded-column aged-read and closed-loop-refresh "
                    "summaries record netlist_sha256/netlist_identity but no repo_git_sha, and ran under dev "
                    "klt 0.9.3.dev1601 with ambiguous ~/.volare search root reported."
                ),
            },
            {
                "category": "extracted_macro_loading_and_drivers",
                "summary": (
                    "Loaded-column aged-read and closed-loop-refresh simulate a 4-row column proxy with ideal "
                    "wordline/bitline/precharge drivers, ideal 100 ohm switches, ideal matched dummy reference "
                    "(VREF=0.8 V), lumped C_RBL (no per-row RC), and unextracted C_WBL=10 fF ASSUMPTION; "
                    "full-macro extracted parasitics and physical row/column drivers are pending (#24)."
                ),
            },
            {
                "category": "pattern_corner_and_mismatch_coverage",
                "summary": (
                    "-40 C is untested in both aged-read and closed-loop-refresh (confined to the unratified "
                    "27/125 C restricted range in spec/operating-range-decision-PROPOSED.md). Aged-read stops at "
                    "12 us with no failure boundary observed, has a degenerate selected-row axis under lumped C_RBL, "
                    "and covers only 4 starting neighbour patterns. Closed-loop-refresh covers 8 patterns over a finite "
                    "10-cycle horizon and already fails 6/32 main rows at cycle 1 at sf/125 C at the ratified 5.03 us "
                    "dwell. None of the three retention benches includes mismatch/offset Monte Carlo "
                    "(offset_yield_validated=false)."
                ),
            },
            {
                "category": "unratified_macro_pass_criteria",
                "summary": (
                    "All macro-level thresholds in spec/macro-pass-conditions-PROPOSED.md (rows 2a-2e, 3a-3c, 6a-6d) "
                    "and the operating-range restriction in spec/operating-range-decision-PROPOSED.md remain "
                    "PROPOSED, NOT RATIFIED. Restore threshold selection (0.90/0.95/0.98 of sn_ref for rows 3c/6c) "
                    "is open in #578, row 2d sampling and macro pattern coverage (Q9) are open in #581, and full-macro "
                    "post-layout PVT signoff is tracked in #24."
                ),
            },
        ],
    }


def _fmt_sci(val: float | None) -> str:
    return "BLANK" if val is None else f"{val:.6e}"


def _fmt_v(val: float | None, digits: int = 6) -> str:
    return "n/a" if val is None else f"{val:.{digits}f}"


def render_markdown(data: dict[str, Any]) -> str:
    """Render deterministic Markdown tables from the validated evidence dictionary."""
    sc = data["signoff_context"]
    iso = data["isolated_cell"]
    iso_latest = iso["latest_run"]
    col = data["loaded_column"]
    cl = data["closed_loop_refresh"]

    lines: list[str] = [
        "# T1 Item 8 Retention Evidence Inventory (Isolated Cell vs Loaded Column vs Closed-Loop Refresh)",
        "",
        "> **Generated deterministically from committed simulation records** by",
        "> `scripts/build_item8_retention_table.py` (issue #603, part of tracker #13).",
        "> Read-only replay: **no new simulation was run, no spec decision was resolved, and no",
        "> signoff citation was added.** All thresholds in `spec/macro-pass-conditions-PROPOSED.md`",
        "> and `spec/operating-range-decision-PROPOSED.md` remain **PROPOSED, NOT RATIFIED** (provisional).",
        "",
        "**Core distinction:** A single-cell retention time cannot establish a working refresh interval",
        "for a macro. Isolated-cell decay, single-shot loaded-column aged reads, and repeated closed-loop",
        "refresh cycles have different storage-node histories, bitline/neighbour loading, and read/restore",
        "pass criteria, so each level is reported separately under its own conditions.",
        "",
        "## Current T1 Item 8 Signoff Status",
        "",
        (
            f"- Manifest (`{sc['block_manifest_path']}`): `8.analog` cited = `{sc['manifest_has_8_analog']}`, "
            f"`8.digital` cited = `{sc['manifest_has_8_digital']}`."
        ),
        (
            f"- Committed signoff record (`{sc['signoff_record_path']}`): `tier = {sc['tier']}`, "
            f"`t1_met_count = {sc['t1_met_count']}/{sc['t1_item_count']}`."
        ),
    ]
    for row in sc["item8_rows"]:
        lines.append(
            f"  - Item 8 (`{row['partition']}`): `status = {row['status']}`, `reason = {row['reason']}`."
        )

    lines.extend(
        [
            "",
            "## Clean-Checkout Reproduction & Verification Commands",
            "",
            "```bash",
            "# Verify this committed table matches a fresh replay of the committed records",
            "python3 -I scripts/build_item8_retention_table.py --check",
            "",
            "# Emit structured JSON from the same validated records",
            "python3 -I scripts/build_item8_retention_table.py --format json",
            "",
            "# Run regression tests (isolated-cell fixture check, missing-input and substituted-source failures)",
            "python3 -I scripts/tests/test_item8_retention_table.py",
            "```",
            "",
            "## 1. Cross-Level Comparison & Limiting Results",
            "",
            "| Evidence level | Run / variant ID | Originating path(s) | Recorded design rev / input digest | Loading & circuit model | Read / restore / retention criterion (provisional where proposed) | Tested corners & temps | Limiting result & corner | Provenance / pin flags |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    iso_lim_str = (
        f"`{iso_latest['limiting_corner']}` ({iso_latest['limiting_row_id']}): "
        f"`v_sn_hold_start = {_fmt_v(iso_latest['limiting_v_sn_hold_start_v'])}` V, "
        f"`t_ret_tran = {_fmt_sci(iso_latest['limiting_t_ret_tran_s'])}` s, "
        f"`t_ret_linear_extrap = {_fmt_sci(iso_latest['limiting_t_ret_linear_extrap_s'])}` s; "
        f"{iso_latest['blank_stored1_count']}/15 stored-'1' corners blank (write-margin failure)"
    )
    d1_shas = ", ".join(s[:12] for s in iso_latest["netlist_sha256_by_stored_value"]["1"]) or "unavailable"
    d0_shas = ", ".join(s[:12] for s in iso_latest["netlist_sha256_by_stored_value"]["0"]) or "unavailable"
    lines.append(
        f"| Isolated cell (latest batch) | `{iso_latest['timestamp_utc']}` | "
        f"`{iso['source_path']}` (+ {iso['linked_report_count']} `klt_report_*.json`) | "
        f"git `{iso_latest['repo_git_sha']}`; netlist `{d1_shas}` (`d1`) / `{d0_shas}` (`d0`) | "
        f"Single 2T cell; `C_SN = {iso_latest['c_sn_ff']:.6f}` fF extracted + intrinsic C; ideal `VRBL = 0.9` V; no column/latch | "
        f"ASSUMED `delta_V = {iso_latest['delta_v_sense_margin_v_ASSUMPTION']}` V droop below `v_sn_hold_start_v`; transient ladder crossing vs linear extrapolation | "
        f"5 corners (`tt,ss,ff,sf,fs`) x `-40, 27, 125` C (30 rows: stored 1 & 0) | "
        f"{iso_lim_str} | "
        f"{'; '.join(iso_latest['pin_flags'])} |"
    )

    col_lim_12 = col["limiting_results"]["max_droop_and_min_pre_read_at_12us"]
    col_lim_5 = col["limiting_results"]["min_pre_read_within_5p03us_bound"]
    col_lim_5d = col["limiting_results"]["max_droop_within_5p03us_bound"]
    lines.append(
        f"| Loaded-column aged read | `{col['run_id']}` | "
        f"`{col['source_paths']['points_csv']}`, `{col['source_paths']['summary_json']}`, `{col['source_paths']['klt_report']}` | "
        f"git rev: **unavailable**; `netlist_sha256={col['design_input_digest']['netlist_sha256'][:12]}`; `netlist_identity={col['design_input_digest']['netlist_identity'][:19]}` | "
        f"4-row column; `C_RBL = {col['loading']['c_rbl_ff']:.6f}` fF; `C_SN = {col['loading']['c_sn_ff_array_min_wiring']:.6f}` fF; `VREF = 0.8` V; ideal drivers; no mismatch | "
        f"PROVISIONAL latch resolve: correct sign, `|dend| >= 0.9` V, `0 < tdec <= 5` ns; ages 5 ns..12 us | "
        f"5 corners x `27, 125` C (`-40` C **untested**); 3,200 main + 20 weak-write controls | "
        f"0/3,200 main failures through `12000` ns (`first_failing_age = null`, `> 12` us **untested**). "
        f"Max droop / min 12 us `pre_read`: `{col_lim_12['corner']}` (`{_fmt_v(col_lim_12['pre_read_v'])}` V, droop `{_fmt_v(col_lim_12['droop_v'])}` V; at 5.03 us `{_fmt_v(col_lim_5d['min_pre_read_v'])}` V, droop `{_fmt_v(col_lim_5d['max_droop_v'])}` V). "
        f"Min `<= 5.03` us `pre_read`: `{col_lim_5['corner']}` (`{_fmt_v(col_lim_5['pre_read_v'])}` V) | "
        f"{'; '.join(col['pin_flags'])} |"
    )

    for v in cl["normal_variants"]:
        main_k = next(k for k in v["by_kind"] if k["kind"] == "main")
        if main_k["failing_read_corners"]:
            fdesc = ", ".join(
                f"`{fc['corner']}` ({fc['rows_with_wrong_read']}/{fc['total_rows']} rows, first fail cycle "
                f"{min(fc['first_failure_cycle_by_row'].values())})"
                for fc in main_k["failing_read_corners"]
            )
            lim_txt = (
                f"**FAIL** (`ana` main): read `{main_k['corners_all_reads_correct']}/10`, "
                f"restore(0.95) `{main_k['corners_all_restored_095']}/10`; failing: {fdesc}; "
                f"min stored-'1' `pre_read = {_fmt_v(main_k['min_pre_read_stored1_v'])}` V, "
                f"`post_refresh = {_fmt_v(main_k['min_post_refresh_stored1_v'])}` V"
            )
        else:
            lim_txt = (
                f"PASS over {v['cycles']} cycles (`ana` main): read `{main_k['corners_all_reads_correct']}/10`, "
                f"restore(0.95) `{main_k['corners_all_restored_095']}/10`; "
                f"min stored-'1' `pre_read = {_fmt_v(main_k['min_pre_read_stored1_v'])}` V, "
                f"`post_refresh = {_fmt_v(main_k['min_post_refresh_stored1_v'])}` V, "
                f"min `restore_fraction = {main_k['min_restore_fraction_stored1']:.4f}`"
            )
        lines.append(
            f"| Repeated refresh (normal `{v['variant']}`) | `{v['run_id']}` / `{v['variant']}` | "
            f"`{v['source_paths']['points_csv']}`, `{v['source_paths']['summary_json']}`, `{v['source_paths']['klt_report']}` | "
            f"git rev: **unavailable**; `netlist_sha256={v['design_input_digest']['netlist_sha256'][:12]}`; `netlist_identity={v['design_input_digest']['netlist_identity'][:19]}` | "
            f"4-row column; `C_RBL = {v['loading']['c_rbl_ff']:.6f}` fF; `C_SN = {v['loading']['c_sn_ff_array_min_wiring']:.6f}` fF; `C_WBL = {v['loading']['c_wbl_ff_not_extracted']:.1f}` fF (ASSUMPTION); ideal drivers; no mismatch | "
            f"Dwell `{v['dwell_us']:.2f}` us x `{v['cycles']}` cycles (finite horizon). Separate PROVISIONAL gates: read correct (`|dec| >= 0.9` V vs original data) & restore (`post/sn_ref >= 0.95`, #578; `'0' <= 0.05` V) | "
            f"5 corners x `27, 125` C (`-40` C **untested**); waveforms `ana`, `nowb`, `rtl`, `late` | "
            f"{lim_txt} | "
            f"{'; '.join(v['pin_flags'])} |"
        )

    for v in cl["excess_dwell_control_variants"]:
        ctrl_k = v["by_kind"][0]
        fdesc = ", ".join(
            f"`{fc['corner']}` ({fc['rows_with_wrong_read']}/{fc['total_rows']} rows, cycle {min(fc['first_failure_cycle_by_row'].values())})"
            for fc in ctrl_k["failing_read_corners"]
        )
        lines.append(
            f"| Repeated refresh (**excess-dwell control** `{v['variant']}`) | `{v['run_id']}` / `{v['variant']}` | "
            f"`{v['source_paths']['points_csv']}`, `{v['source_paths']['summary_json']}`, `{v['source_paths']['klt_report']}` | "
            f"git rev: **unavailable**; `netlist_sha256={v['design_input_digest']['netlist_sha256'][:12]}`; `netlist_identity={v['design_input_digest']['netlist_identity'][:19]}` | "
            f"Same 4-row closed-loop column (`C_RBL = {v['loading']['c_rbl_ff']:.6f}` fF, `C_SN = {v['loading']['c_sn_ff_array_min_wiring']:.6f}` fF, `C_WBL = {v['loading']['c_wbl_ff_not_extracted']:.1f}` fF) | "
            f"EXCESSIVE-DWELL control (`{v['dwell_us']:.1f}` us = 12x bound, `{v['cycles']}` cycles, `ana` waveform); expected to detect decay corruption at hot corners | "
            f"5 corners x `27, 125` C (`-40` C **untested**); 12 rows/corner | "
            f"Detected at 5/5 125 C corners ({fdesc}); 5/5 27 C corners uncorrupted in 2 cycles (hot-corner control only) | "
            f"{'; '.join(v['pin_flags'])} |"
        )

    lines.extend(
        [
            "",
            "## 2. Isolated Cell Evidence (`sim/bitcell-transient`)",
            "",
            f"- Originating CSV: `{iso['source_path']}` ({iso['total_rows']} committed rows across {len(iso['run_groups'])} run groups).",
            f"- Pinned repo targets: PDK `open_pdks {data['pinned_pdk_open_pdks_commit']}`, simulator `{data['pinned_simulator']}`.",
            "- Transient measurements (`t_ret_tran_s`) and linear initial-slope extrapolations (`t_ret_linear_extrap_s`) are kept distinct in every table below; blanks are preserved with their recorded reasons.",
            "",
            "### 2a. All Committed Isolated-Cell Run Groups",
            "",
            "| Timestamp (UTC) | Design rev (`repo_git_sha`) | `C_SN` (fF) | `c_sn_source` | `t_wl_pulse` (ns) | Rows (`d1`/`d0`) | PDK stamp (`pdk_stamp_comparison`) | Simulator | Linked `klt_report`? | Limiting `t_ret_tran_s` (s) | Limiting `t_ret_linear_extrap_s` (s) | Blank `t_ret_tran_s` (stored `'1'`) |",
            "| --- | --- | ---: | --- | ---: | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for g in iso["run_groups"]:
        lt = g["limiting_t_ret_tran"]
        ll = g["limiting_t_ret_linear_extrap"]
        lt_str = f"`{lt['corner']}/{lt['temp_c']}C`: `{_fmt_sci(lt['t_ret_tran_s'])}` ({lt['row_id']})" if lt else "none"
        ll_str = f"`{ll['corner']}/{ll['temp_c']}C`: `{_fmt_sci(ll['t_ret_linear_extrap_s'])}` ({ll['row_id']})" if ll else "none"
        blanks_str = (
            f"{g['stored1_blank_t_ret_tran']}/{g['stored1_rows']} ({', '.join(g['blank_stored1_corners'])})"
            if g["stored1_blank_t_ret_tran"]
            else f"0/{g['stored1_rows']}"
        )
        lines.append(
            f"| `{g['timestamp_utc']}` | `{g['repo_git_sha']}` | `{g['c_sn_ff']:.6f}` | `{g['c_sn_source']}` | "
            f"`{g['t_wl_pulse_ns']:.1f}` | `{g['total_rows']}` (`{g['stored1_rows']}`/`{g['stored0_rows']}`) | "
            f"`{g['pdk_stamp']}` (`{g['pdk_stamp_comparison']}`) | `{g['simulator_major']}` | "
            f"`{g['has_linked_klt_reports']}` | {lt_str} | {ll_str} | {blanks_str} |"
        )

    lines.extend(
        [
            "",
            f"### 2b. Latest Isolated-Cell Sweep (`{iso_latest['timestamp_utc']}`, design `{iso_latest['repo_git_sha']}`, `C_SN = {iso_latest['c_sn_ff']:.6f}` fF extracted)",
            "",
            "> **Pin mismatch qualification:** Every row in this run executed on a fleet worker stamped",
            "> `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b` (`pdk_stamp_comparison = mismatch`;",
            "> repo pin `f6eeac7` NOT confirmed) with `ngspice-46` (vs pinned `ngspice-47`) under",
            "> `klt 0.8.1.dev1084+g7eebf2d2d867`.",
            "",
            "| Row ID | Path | Design rev | Corner | Temp (C) | Stored | `C_SN` (fF) | `v_sn_hold_start` (V) | `v_sn_hold_end` (V) | Assumed droop `delta_V` (V) | `t_ret_tran_s` (s) | `t_ret_linear_extrap_s` (s) | Blank / failure reason | Provenance & pin status |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for row in iso_latest["rows"]:
        reason = row["blank_reason"] or "measured"
        lines.append(
            f"| `{row['row_id']}` | `{row['source_path']}` | `{row['repo_git_sha']}` | `{row['corner']}` | "
            f"`{row['temp_c']}` | `{row['stored_value']}` | `{row['c_sn_ff']:.6f}` | "
            f"`{_fmt_v(row['v_sn_hold_start_v'])}` | `{_fmt_v(row['v_sn_hold_end_v'])}` | "
            f"`{row['delta_v_sense_margin_v_ASSUMPTION']:.1f}` | `{_fmt_sci(row['t_ret_tran_s'])}` | "
            f"`{_fmt_sci(row['t_ret_linear_extrap_s'])}` | `{reason}` | "
            f"`pdk_stamp_comparison={row['pdk_stamp_comparison']}`, `{row['simulator_major']}` |"
        )

    lines.extend(
        [
            "",
            "## 3. Loaded-Column Aged-Read Evidence (`sim/aged-read`)",
            "",
            f"- Run ID: `{col['run_id']}`.",
            f"- Originating paths: `{col['source_paths']['points_csv']}`, `{col['source_paths']['summary_json']}`, `{col['source_paths']['klt_report']}`.",
            "- Recorded design revision: **unavailable** (neither summary JSON nor `klt_report` records `repo_git_sha`; artifact-addition commit is not substituted).",
            f"- Design-input digests: `netlist_sha256 = {col['design_input_digest']['netlist_sha256']}`, `netlist_identity = {col['design_input_digest']['netlist_identity']}`, `models_lib_sha256 = {col['design_input_digest']['models_lib_sha256']}`.",
            f"- Tooling & pin status: worker PDK `open_pdks {PDK_OPEN_PDKS_COMMIT}` (`pdk_stamp_comparison = match`, 10/10 fleet jobs), simulator `{NGSPICE_VERSION_PIN}` (`engine_build_comparison = match`, 10/10), `klt_version = {col['klt_provenance']['klt_version']}` (dev build vs signoff pin `{SIGNOFF_KLT_PIN}`), `pdk.ambiguous_sources = {col['klt_provenance']['pdk_ambiguous_sources']}`, `deck.released = {col['klt_provenance']['deck_released']}`.",
            f"- Loading & circuit: 4-row column (ASSUMPTION), `C_RBL = {col['loading']['c_rbl_ff']:.6f}` fF (extracted 4-row worst total), `C_SN = {col['loading']['c_sn_ff_array_min_wiring']:.6f}` fF (extracted array-min wiring), `VRBL = {col['loading']['vrbl_v']}` V, `VREF = {col['loading']['vrbl_v'] - col['loading']['dvref_v']:.1f}` V (`dVref = {col['loading']['dvref_v']}` V ASSUMPTION), ideal drivers and 100 ohm precharge switch, no mismatch. Selected rows `0..3` ({col['loading']['selected_row_axis_note']}); neighbour patterns `{', '.join(col['loading']['neighbour_patterns'])}`; tested ages `{col['loading']['ages_ns']}` ns.",
            f"- Read criterion: {col['criterion']}.",
            f"- Controls: zero-hold (5 ns) ok all corners = `{col['zero_hold_control_ok_all_corners']}`; weak-write negative control (`wl = 0.55` V, 2 pts/corner) detected all corners = `{col['negative_control_detected_all_corners']}`.",
            "- **Untested conditions:** `-40` C (0 points tested; sits under unratified `spec/operating-range-decision-PROPOSED.md` 27/125 C range) and hold ages `> 12000` ns (no failure boundary observed on the tested grid).",
            "",
            "| Corner | Temp (C) | Main pts | Written `V(sn)` min `'1'` (V) | Pre-read `V(sn)` min `<= 5.03` us (V) | Max droop `<= 5.03` us (V) | Pre-read `V(sn)` min at 12 us (V) | Max droop at 12 us (V) | Worst stored-`'1'` `din` / `dend` (V) | Sampled `last_resolving_age` (ns) | Sampled `first_failing_age` (ns) | Failing pts (`<= 5.03` us / total) | Weak-write control detected |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- | --- |",
        ]
    )
    for c in col["corners"]:
        first_fail = "none_in_tested_grid (>12000 untested)" if c["first_failing_age_ns_min"] is None else str(c["first_failing_age_ns_min"])
        lines.append(
            f"| `{c['corner']}` | `{c['temp_c']}` | `{c['main_points']}` | `{_fmt_v(c['written_stored1_min_v'])}` | "
            f"`{_fmt_v(c['min_pre_read_stored1_within_bound_v'])}` | `{_fmt_v(c['max_droop_stored1_within_bound_v'])}` | "
            f"`{_fmt_v(c['min_pre_read_stored1_longest_age_v'])}` | `{_fmt_v(c['max_droop_stored1_longest_age_v'])}` | "
            f"`{_fmt_v(c['worst_din_stored1_v'])}` / `{_fmt_v(c['worst_din_stored1_dend_v'])}` (`{c['worst_din_stored1_case']}`) | "
            f"`{c['last_resolving_age_ns_min']}` | `{first_fail}` | "
            f"`{c['failing_points_within_bound']}` / `{c['failing_points_total']}` | "
            f"`{c['negative_control_detected']}` (`{c['negative_control_points']}` pts) |"
        )
    lines.append(
        "| `tt,ss,ff,sf,fs` | `-40` | `0` | `untested` | `untested` | `untested` | `untested` | `untested` | `untested` | `untested` | `untested` | `untested` | `untested` |"
    )

    lines.extend(
        [
            "",
            "## 4. Repeated Closed-Loop Refresh Evidence (`sim/closed-loop-refresh`, run `20261118T220449Z`)",
            "",
            "- Fixed committed variants reduced: normal dwell runs `d2500` (2.50 us, 10 cycles), `d5030` (5.03 us, 10 cycles), `d8000` (8.00 us, 10 cycles) and **excess-dwell control** `d60000` (60.00 us, 2 cycles). (The single-corner paired diagnostic `d5030nbr` from run `20261119T024944Z` is outside this fixed 4-variant set.)",
            "- Recorded design revision: **unavailable** across all 4 variants (per-variant `netlist_sha256` and `netlist_identity` are reported below; artifact-addition commit is not substituted).",
            f"- Tooling & pin status: worker PDK `open_pdks {PDK_OPEN_PDKS_COMMIT}` (`pdk_stamp_comparison = match`, 10/10 per variant), simulator `{NGSPICE_VERSION_PIN}` (`engine_build_comparison = match`, 10/10 per variant), `klt_version = {cl['normal_variants'][0]['klt_provenance']['klt_version']}` (dev build vs signoff pin `{SIGNOFF_KLT_PIN}`), `pdk.ambiguous_sources = {cl['normal_variants'][0]['klt_provenance']['pdk_ambiguous_sources']}`, `deck.released = {cl['normal_variants'][0]['klt_provenance']['deck_released']}`.",
            f"- Read criterion: {cl['criterion_read']}.",
            f"- Restore criterion: {cl['criterion_restore']}.",
            "- **Untested conditions:** `-40` C (0 points tested), cycles beyond the recorded 10-cycle (normal) or 2-cycle (control) horizon, physical row/column drivers, and mismatch.",
            "",
            "### 4a. Normal Dwell Runs (`d2500`, `d5030`, `d8000` — 10 Cycles)",
            "",
            "| Variant (role) | Dwell (us) | Cycles | Kind | Waveform | Rows/corner | `netlist_sha256` | Read pass (corners) | Restore 0.90 / 0.95 / 0.98 pass (corners) | Min stored-`'1'` written (V) | Min stored-`'1'` pre-read (V) | Min stored-`'1'` post-refresh (V) | Min stored-`'1'` restore frac | Failing corners & rows (first-failure cycle) |",
            "| --- | ---: | ---: | --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )

    def _format_cl_failure_summary(k: dict[str, Any]) -> str:
        parts: list[str] = []
        if k["failing_read_corners"]:
            rtxt = ", ".join(
                f"{fc['corner']} ({fc['rows_with_wrong_read']}/{fc['total_rows']} rows, min cyc {min(fc['first_failure_cycle_by_row'].values())})"
                for fc in k["failing_read_corners"]
            )
            parts.append(f"read fail: {rtxt}")
        if k["failing_restore_095_corners"]:
            if len(k["failing_restore_095_corners"]) == k["corners_tested"]:
                rows_u = sorted({fc["rows_unrestored_095"] for fc in k["failing_restore_095_corners"]})
                tot_u = k["rows_per_corner"]
                parts.append(f"restore(0.95) fail: all {k['corners_tested']}/10 corners ({'/'.join(map(str, rows_u))}/{tot_u} rows, cyc 1)")
            else:
                stxt = ", ".join(
                    f"{fc['corner']} ({fc['rows_unrestored_095']}/{fc['total_rows']} rows, min cyc {min(fc['first_unrestored_cycle_by_row'].values())})"
                    for fc in k["failing_restore_095_corners"]
                )
                parts.append(f"restore(0.95) fail: {stxt}")
        return "; ".join(parts) if parts else "none"

    for v in cl["normal_variants"]:
        for k in v["by_kind"]:
            lines.append(
                f"| `{v['variant']}` ({v['role']}) | `{v['dwell_us']:.2f}` | `{k['cycles']}` | `{k['kind']}` | "
                f"`{','.join(k['waveforms'])}` | `{k['rows_per_corner']}` | `{v['design_input_digest']['netlist_sha256'][:12]}` | "
                f"`{k['corners_all_reads_correct']}/{k['corners_tested']}` | "
                f"`{k['corners_all_restored_090']}/{k['corners_tested']}` / `{k['corners_all_restored_095']}/{k['corners_tested']}` / `{k['corners_all_restored_098']}/{k['corners_tested']}` | "
                f"`{_fmt_v(k['min_written_stored1_v'])}` | `{_fmt_v(k['min_pre_read_stored1_v'])}` | "
                f"`{_fmt_v(k['min_post_refresh_stored1_v'])}` | `{k['min_restore_fraction_stored1']:.6f}` | "
                f"{_format_cl_failure_summary(k)} |"
            )

    lines.extend(
        [
            "",
            "### 4b. Excess-Dwell Control Run (`d60000` — 60.00 us, 2 Cycles; Distinct from Normal Runs)",
            "",
            "| Variant (role) | Dwell (us) | Cycles | Kind | Waveform | Rows/corner | `netlist_sha256` | Read pass (corners) | Restore 0.90 / 0.95 / 0.98 pass (corners) | Min stored-`'1'` written (V) | Min stored-`'1'` pre-read (V) | Min stored-`'1'` post-refresh (V) | Min stored-`'1'` restore frac | Detected corruption (hot corners) vs 27 C |",
            "| --- | ---: | ---: | --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for v in cl["excess_dwell_control_variants"]:
        for k in v["by_kind"]:
            lines.append(
                f"| `{v['variant']}` ({v['role']}) | `{v['dwell_us']:.2f}` | `{k['cycles']}` | `{k['kind']}` | "
                f"`{','.join(k['waveforms'])}` | `{k['rows_per_corner']}` | `{v['design_input_digest']['netlist_sha256'][:12]}` | "
                f"`{k['corners_all_reads_correct']}/{k['corners_tested']}` | "
                f"`{k['corners_all_restored_090']}/{k['corners_tested']}` / `{k['corners_all_restored_095']}/{k['corners_tested']}` / `{k['corners_all_restored_098']}/{k['corners_tested']}` | "
                f"`{_fmt_v(k['min_written_stored1_v'])}` | `{_fmt_v(k['min_pre_read_stored1_v'])}` | "
                f"`{_fmt_v(k['min_post_refresh_stored1_v'])}` | `{k['min_restore_fraction_stored1']:.6f}` | "
                f"{_format_cl_failure_summary(k)} (5/5 27 C corners stay uncorrupted over 2 cycles) |"
            )

    d5030 = next(v for v in cl["normal_variants"] if v["variant"] == "d5030")
    d5030_main = next(k for k in d5030["by_kind"] if k["kind"] == "main")
    d5030_sf = d5030_main["failing_read_corners"][0]
    d8000 = next(v for v in cl["normal_variants"] if v["variant"] == "d8000")
    d8000_main = next(k for k in d8000["by_kind"] if k["kind"] == "main")
    d8000_sf = d8000_main["failing_read_corners"][0]

    lines.extend(
        [
            "",
            "### 4c. Preserved Main-Waveform Failures at `sf/125C`",
            "",
            f"- `d5030` (`5.03` us, ratified bound, `ana` waveform, `sf/125C`): "
            f"`{d5030_sf['rows_with_wrong_read']}/{d5030_sf['total_rows']}` rows fail at cycle 1 read and cycle 1 restore: "
            + ", ".join(f"`{rk}` (cycle {cyc})" for rk, cyc in sorted(d5030_sf["first_failure_cycle_by_row"].items()))
            + ".",
            f"- `d8000` (`8.00` us, `ana` waveform, `sf/125C`): "
            f"`{d8000_sf['rows_with_wrong_read']}/{d8000_sf['total_rows']}` rows fail at cycle 1 read and cycle 1 restore: "
            + ", ".join(f"`{rk}` (cycle {cyc})" for rk, cyc in sorted(d8000_sf["first_failure_cycle_by_row"].items()))
            + ".",
            (
                "- `control_rtl_unchanged` (`rtl` waveform) illustrates why read and restore must stay separate: "
                "reads stay correct in `10/10` corners across 10 cycles at `d2500`, `d5030`, and `d8000`, "
                "while the `0.95 x sn_ref` restore gate fails in `10/10` corners (8/16 rows per corner, cycle 1)."
            ),
            "",
            "## 5. Outcome Classification & Remaining Gaps Before T1 Item 8 Signoff",
            "",
            "### Classification of Non-Passing / Absent Entries",
            "",
            "1. **Missing required input:** Fails reducer validation immediately naming the missing path (0 missing in the committed tree; verified by negative regression fixture).",
            "2. **Recorded failing measurement:** Preserved verbatim in the tables above — isolated-cell write-margin failures (`ss/-40C`, `fs/-40C`, `fs/27C` on `42e53c1` where `v_sn_hold_start_v - 0.9 V <= 0.05 V`), closed-loop `d5030` (`6/32` rows) and `d8000` (`9/32` rows) first-read failures at `sf/125C`, and control failures (`control_weak_write`, `control_missing_writeback`, `control_rtl_unchanged`, `control_excessive_dwell`).",
            "3. **Untested condition:** Explicitly marked as untested rather than pass or missing-file — `-40` C in `sim/aged-read` and `sim/closed-loop-refresh`, hold ages `> 12` us in `sim/aged-read`, cycles `> 10` in `sim/closed-loop-refresh`, and mismatch / Monte Carlo across all three retention benches.",
            "",
            "### Remaining Gaps Blocking T1 Item 8",
            "",
        ]
    )
    for idx, gap in enumerate(data["remaining_gaps"], start=1):
        lines.append(f"{idx}. **`{gap['category']}`:** {gap['summary']}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=REPO_ROOT, help="Repository root path")
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help=f"Markdown output path (default: <repo>/{DEFAULT_OUT_MD})",
    )
    ap.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format when writing to stdout (default: markdown)",
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help=f"Write generated Markdown table to --out (default: {DEFAULT_OUT_MD})",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help=f"Fail if --out (default: {DEFAULT_OUT_MD}) differs from freshly generated output",
    )
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    out_path = args.out.resolve() if args.out is not None else repo / DEFAULT_OUT_MD

    try:
        evidence = build_evidence(repo)
    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.write:
        md = render_markdown(evidence)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"Wrote {out_path}")
        return 0

    if args.check:
        md = render_markdown(evidence)
        if not out_path.is_file():
            print(f"ERROR: committed table missing: {out_path}", file=sys.stderr)
            return 1
        existing = out_path.read_text(encoding="utf-8")
        if existing != md:
            print(
                f"ERROR: {out_path} is out of date; run `python3 -I scripts/build_item8_retention_table.py --write`",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {out_path} matches freshly reduced evidence records.")
        return 0

    if args.format == "json":
        print(json.dumps(evidence, indent=2, sort_keys=True))
    else:
        sys.stdout.write(render_markdown(evidence))
    return 0


if __name__ == "__main__":
    sys.exit(main())
