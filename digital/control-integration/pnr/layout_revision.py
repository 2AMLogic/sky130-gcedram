#!/usr/bin/env python3
"""Select the gc_ctrl_top layout revision under review (issue #642).

A routed layout over 5 MB is held in the fleet artifact store, not in git, so
the checkout can still carry an earlier GDS at the very path a newer revision
is named by. `gc_ctrl_top.layout-revisions.json` (next to this file) is the
committed record of which revision the evidence is about: it lists every
revision's GDS, DEF and Verilog by repository path, SHA-256 and size, says for
each whether the bytes are `tracked` (in git) or `stored` (an entry of a
manifest under manifests/artifacts/), and names the one `selected` revision.

    check     no broker, no klt: validate the index, resolve the selected
              revision (tracked bytes are hashed, a stored input must be
              exactly one manifest entry with that name, digest and size) and
              fail on any disagreement with the DRC, LVS and ERC reports, the
              item 2 envelope, the block pins or the committed grade.
    custody   store-connected worker: broker-backed `klt artifact verify
              MANIFEST` must report `ok` for each stored input's exact name
              and digest. Nothing else establishes custody.
    exec      run a byte reader (`klt drc --check`, the PDN replay, a regrade)
              against the selected revision. Tracked: in this checkout.
              Stored: in a new temporary clone of HEAD, removed afterwards,
              where every stored input was restored with `klt artifact get`.
              All three inputs are hashed in that tree before the command
              starts and again after it ends.
    grade     compare a fresh `klt signoff --manifest` report with the
              committed one. `--hosted` allows for a stored GDS the runner
              does not have, and for nothing else.

A stored input is never replaced by whatever file sits at its path, and no
command here writes to the checkout. Stdlib
plus `git`; `custody` and `exec` also need `klt` and $KLT_ARTIFACT_BROKER when
the selected revision has stored inputs.

Usage: python3 -I digital/control-integration/pnr/layout_revision.py check
"""
from __future__ import annotations

import argparse
import copy
import difflib
import functools
import hashlib
import json
import os
import posixpath
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "sim")]  # `python -I` safe
from _evidence_common import DEFAULT_PDK_VARIANT, PDK_OPEN_PDKS_COMMIT  # noqa: E402
from artifact_manifest import SHA_RE, manifest_errors  # noqa: E402

PNR = "digital/control-integration/pnr"
INDEX = f"{PNR}/gc_ctrl_top.layout-revisions.json"
PNR_REPORT = f"{PNR}/gc_ctrl_top.pnr.report.json"
DRC_REPORT = f"{PNR}/gc_ctrl_top.drc.result.json"
LVS_REPORT = f"{PNR}/gc_ctrl_top.lvs.result.json"
ERC_REPORT = f"{PNR}/gc_ctrl_top.erc.result.json"
ERC_SPEC = f"{PNR}/gc_ctrl_top.erc-supply-spec.json"
INVENTORY = "attest/item2.digital.json"
ENVELOPE = "attest/item2.digital.envelope.json"
BLOCK_MANIFEST = "block-manifest.json"
SIGNOFF_RECORD = "block-manifest.signoff.json"
MANIFEST_DIR = "manifests/artifacts"
DESIGN = "gc_ctrl_top"
# klt lvs --check silently skips legacy reports with no pin-order hash.
# Pin the source from docs/pdk-pin.md even where the PDK isn't installed.
PIN_LIBRARY = "sky130_fd_sc_hd"
PIN_SPICE = (f"$PDK_ROOT/ciel/sky130/versions/{PDK_OPEN_PDKS_COMMIT}/{DEFAULT_PDK_VARIANT}"
             f"/libs.ref/{PIN_LIBRARY}/spice/{PIN_LIBRARY}.spice")
PIN_SHA256 = "6dec6626decd1ee15afacafab9925b1a336ab344b7b5e1bec9d7483f2a6badc3"
# The only paths a revision may name, so the index cannot speak for other files.
PATHS = {"gds": f"{PNR}/run/gc_ctrl_top.gds", "def": f"{PNR}/run/gc_ctrl_top.def",
         "verilog": f"{PNR}/run/gc_ctrl_top.v"}
ROLES = tuple(PATHS)
REPORT_KEYS = {"gds": "gds_path", "def": "def_path", "verilog": "verilog_path"}
# klt 0.9.2 reports these item 2 reasons and layout verification flags together.
UNREADABLE_GDS = {"stale_evidence": False, "unverifiable_provenance": None}


class RevisionError(Exception):
    """The index cannot name a revision under review."""


def sha256_file(path: Path) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _load_json(repo: Path, rel: str):
    try:
        return json.loads((repo / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RevisionError(f"{rel}: unreadable or invalid JSON: {exc}") from None


def _repo_path(value) -> bool:
    return (isinstance(value, str) and bool(value) and not value.startswith("/")
            and posixpath.normpath(value) == value and not value.startswith(".."))


def load_index(repo: Path) -> dict:
    """The validated revision index. Raises RevisionError naming every defect."""
    data = _load_json(repo, INDEX)
    errs = []
    if not isinstance(data, dict):
        raise RevisionError(f"{INDEX}: top level is not a JSON object")
    if data.get("schema_version") != 1 or data.get("kind") != "layout-revision-index":
        errs.append("schema_version must be 1 and kind 'layout-revision-index'")
    if data.get("design") != DESIGN:
        errs.append(f"`design` must be {DESIGN!r}")
    revisions = data.get("revisions")
    if not isinstance(revisions, list) or not revisions:
        raise RevisionError(f"{INDEX}: `revisions` must be a non-empty list")
    ids = []
    for i, rev in enumerate(revisions):
        tag = f"revisions[{i}]"
        if not isinstance(rev, dict) or not isinstance(rev.get("id"), str) or not rev["id"]:
            errs.append(f"{tag}: needs a non-empty string `id`")
            continue
        ids.append(rev["id"])
        inputs = rev.get("inputs")
        if not isinstance(inputs, dict) or sorted(inputs) != sorted(ROLES):
            errs.append(f"{tag} ({rev['id']}): `inputs` must have exactly {', '.join(ROLES)}")
            continue
        for role in ROLES:
            errs += [f"{tag} ({rev['id']}) {role}: {m}"
                     for m in _input_shape_errors(role, inputs[role])]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errs.append(f"revision id {dup!r} is listed more than once (ambiguous)")
    selected = data.get("selected")
    if not isinstance(selected, str) or ids.count(selected) != 1:
        errs.append(f"`selected` ({selected!r}) must name exactly one listed revision, "
                    f"found {ids.count(selected) if isinstance(selected, str) else 0}")
    if errs:
        raise RevisionError("\n".join(f"{INDEX}: {m}" for m in errs))
    return data


def _input_shape_errors(role: str, inp) -> list[str]:
    if not isinstance(inp, dict):
        return ["not an object"]
    errs = []
    if inp.get("path") != PATHS[role]:
        errs.append(f"`path` must be {PATHS[role]!r}")
    if not isinstance(inp.get("sha256"), str) or not SHA_RE.fullmatch(inp["sha256"]):
        errs.append("`sha256` must be 64 lowercase hex digits")
    size = inp.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        errs.append("`size` must be a positive integer")
    source, manifest = inp.get("source"), inp.get("manifest")
    if source == "tracked":
        if manifest is not None:
            errs.append("a tracked input takes no `manifest`")
    elif source == "stored":
        if not (_repo_path(manifest) and manifest.startswith(MANIFEST_DIR + "/")
                and manifest.endswith(".manifest.json")):
            errs.append(f"a stored input needs `manifest` under {MANIFEST_DIR}/ "
                        "ending .manifest.json")
    else:
        errs.append("`source` must be 'tracked' or 'stored'")
    return errs


def selected_revision(index: dict) -> dict:
    return next(r for r in index["revisions"] if r["id"] == index["selected"])


def stored_inputs(revision: dict) -> list[dict]:
    return [revision["inputs"][r] for r in ROLES if revision["inputs"][r]["source"] == "stored"]


@functools.cache
def _local_git_vars() -> frozenset[str]:
    # Hook callers can export GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE, etc.
    # These override even an explicit git -C or a child's working directory.
    return frozenset(subprocess.check_output(
        ["git", "rev-parse", "--local-env-vars"], text=True).splitlines())


def _run(*args, **kwargs):
    """Let Git, the artifact client and the reader discover their own repository."""
    local = _local_git_vars()
    env = {name: value for name, value in os.environ.items() if name not in local}
    return subprocess.run(*args, env=env, **kwargs)


def _is_tracked(repo: Path, rel: str) -> bool:
    return _run(["git", "-C", str(repo), "ls-files", "--error-unmatch", "--", rel],
                capture_output=True).returncode == 0


def stored_entry_errors(repo: Path, inp: dict) -> list[str]:
    """Why `inp` is not exactly one intact manifest entry. Reads no layout bytes:
    a file at `inp['path']`, tracked or not, is never consulted."""
    manifest, name = inp["manifest"], inp["path"]
    try:
        data = _load_json(repo, manifest)
    except RevisionError as exc:
        return [f"missing or invalid manifest: {exc}"]
    errs = [f"{manifest}: {msg}" for msg in manifest_errors(data, PATHS.values())]
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return errs
    named = [e for e in entries if isinstance(e, dict) and e.get("name") == name]
    if not named:
        return errs + [f"{manifest}: missing entry named {name!r}"]
    if len(named) > 1:
        return errs + [f"{manifest}: ambiguous, {len(named)} entries are named {name!r}"]
    entry = named[0]
    if entry.get("sha256") != inp["sha256"]:
        errs.append(f"{manifest}: wrong digest for {name!r}: the entry records "
                    f"{entry.get('sha256')}, the revision index {inp['sha256']}")
    if entry.get("size") != inp["size"]:
        errs.append(f"{manifest}: wrong size for {name!r}: the entry records "
                    f"{entry.get('size')}, the revision index {inp['size']}")
    summary = manifest[: -len(".manifest.json")] + ".summary.md"
    try:
        text = (repo / summary).read_text(encoding="utf-8")
    except OSError:
        text = None
    if text is None:
        errs.append(f"{summary}: missing (each stored revision carries a summary)")
    elif inp["sha256"] not in text:
        errs.append(f"{summary}: does not state the SHA-256 of {name!r}")
    return errs


def confined(root: Path, rel: str) -> Path:
    """`root/rel`, refused if it lies outside `root` (an absolute path, `..`) or
    is reached through a symbolic link. `root` must already be resolved."""
    path = Path(os.path.normpath(root / rel))
    if not path.is_relative_to(root) or path.resolve() != path:
        raise RevisionError(f"{rel}: not a plain path inside {root}")
    return path


def byte_errors(root: Path, inp: dict) -> list[str]:
    """Why the file at the input's path under `root` is not the recorded bytes."""
    path = inp["path"]
    try:
        sha, size = sha256_file(confined(root, path))
    except RevisionError as exc:
        return [str(exc)]
    except OSError as exc:
        return [f"{path}: unreadable in {root}: {exc}"]
    if sha != inp["sha256"] or size != inp["size"]:
        return [f"{path}: {root} holds sha256 {sha} ({size} bytes), the selected "
                f"revision records {inp['sha256']} ({inp['size']} bytes)"]
    return []


def input_errors(repo: Path, inp: dict) -> list[str]:
    """Why the selected input does not resolve to the recorded bytes."""
    if inp["source"] == "stored":
        return stored_entry_errors(repo, inp)
    path = inp["path"]
    if not _is_tracked(repo, path):
        return [f"{path}: not a tracked file, and the revision index records it as tracked"]
    return byte_errors(repo, inp)


def selection_errors(repo: Path, index: dict) -> list[str]:
    """Selected inputs must resolve; every listed stored entry must stay intact."""
    rev = selected_revision(index)
    errs = [f"selected revision {rev['id']} {role}: {m}"
            for role in ROLES for m in input_errors(repo, rev["inputs"][role])]
    for other in index["revisions"]:
        if other is rev:
            continue
        errs += [f"earlier revision {other['id']}: {m}"
                 for inp in stored_inputs(other) for m in stored_entry_errors(repo, inp)]
    return errs


def _at(doc, *keys):
    for key in keys:
        doc = doc.get(key) if isinstance(doc, dict) else None
    return doc


def pnr_reference_errors(report: dict, role: str, inp: dict) -> list[str]:
    """The power audit must name the same DEF as the route."""
    keys = [(REPORT_KEYS[role],)]
    if role == "def":
        keys.append(("power", "placed", "def_path"))
    expected = {"scope": "repo", "path": inp["path"]}
    return [f"{PNR_REPORT}: {'.'.join(key)} must name {expected!r}"
            for key in keys if _at(report, *key) != expected]


def _item2_citation(env, inventory, inventory_pin, path, pin, expect) -> dict:
    """Check what klt cannot grade without the stream, including the byte claim.

    The worker re-attests one stream and runs the inventory's P&R audit. A
    hosted grade with an unreadable input stops before klt checks regeneration
    or emits a citation, so derive the complete expected citation here.
    """
    expect(INVENTORY, "inventory header",
           tuple(_at(inventory, k) for k in ("schema_version", "kind", "t1_item")),
           (1, "t1-attestation-inventory", 2))
    specs = _at(inventory, "checks")
    audit = (specs[0] if isinstance(specs, list) and len(specs) == 1
             and isinstance(specs[0], dict) else {})
    argv = ["python3", "-I", f"{PNR}/check_pnr_report.py"]
    expect(INVENTORY, "mandatory P&R audit",
           (audit.get("name"), audit.get("argv"), audit.get("cwd", "."), audit.get("local_only", False)),
           ("pnr-report-audit", argv, ".", False))

    attestation = _at(env, "attestation")
    checks = _at(attestation, "checks")
    checks = checks if isinstance(checks, list) else []
    expect(ENVELOPE, "layout checks",
           [(_at(c, "check"), _at(c, "role"), _at(c, "passed")) for c in checks[:3]],
           [(name, "layout", True) for name in
            ("stream_readable", "top_cell_non_empty", "dbu_on_grid")])
    expect(ENVELOPE, "stream_readable content_hash",
           _at(checks[0], "content_hash") if checks else None, pin)
    expect(ENVELOPE, "inventory checks", checks[3:], [{
        "check": "command", "role": "audit", "name": audit.get("name"), "argv": argv,
        "cwd": ".", "exit_status": 0, "passed": True,
    }])
    expect(ENVELOPE, "attestation.inventory", _at(attestation, "inventory"), {
        "path": {"scope": "repo", "path": INVENTORY},
        "content_hash": inventory_pin, "schema_version": 1,
    })
    producer = "klt signoff --attest"
    counts = {"producer": producer, "check_count": len(checks), "passed_count": len(checks)}
    for key, value in {**counts, "hash_algorithm": "sha256-raw-bytes"}.items():
        expect(ENVELOPE, f"attestation.{key}", _at(attestation, key), value)
    # The stream attester puts the inventory schema under attestation.inventory.
    # The corresponding top-level field is absent and cited as null.
    expect(ENVELOPE, "attestation.inventory_schema_version",
           _at(attestation, "inventory_schema_version"), None)
    summary = f"T1 item 2 (Layout): {len(checks)}/{len(checks)} attestation checks passed ({producer})"
    for key, value in {"schema_version": 1, "kind": "generic", "status": "pass",
                       "t1_item": 2, "summary": summary, "source": path}.items():
        expect(ENVELOPE, key, _at(env, key), value)
    stream = {"path": {"path": path, "scope": "repo"}, "content_hash": pin}
    expect(ENVELOPE, "provenance.input", _at(env, "provenance", "input"), stream)
    # klt omits hash_kind for raw bytes. A geometry digest is a different claim.
    claim = {"generator": f"python3 -I {PNR}/regenerate_pnr.py --threads 2",
             "regenerated_hash": pin}
    expect(ENVELOPE, "provenance.regeneration", _at(env, "provenance", "regeneration"), claim)
    return {
        "file": ENVELOPE, "command": None, "kind": "generic", "check_status": "pass",
        "content_hash": pin, "input_verified": True, "exit_status": 0,
        "artifact_binding": {
            **stream, "t1_item": 2, "input_verified": True, "summary": summary, "source": path,
            "attestation": {**counts, "inventory_schema_version": None},
            "regeneration": {**claim, "executed_by_klt": False},
        },
    }


def binding_errors(repo: Path, index: dict, committed: dict) -> list[str]:
    """Disagreement between the selected digests and the committed records."""
    inputs = selected_revision(index)["inputs"]
    gds, ver = inputs["gds"], inputs["verilog"]
    pin = "sha256:" + gds["sha256"]
    errs: list[str] = []

    def expect(rel, what, actual, wanted):
        # JSON distinguishes true/false from 1/0, unlike Python equality.
        if json.dumps(actual, sort_keys=True) != json.dumps(wanted, sort_keys=True):
            errs.append(f"{rel}: {what} is {actual!r}, expected {wanted!r}")

    def file_hash(rel):
        try:
            return "sha256:" + sha256_file(repo / rel)[0]
        except OSError as exc:
            errs.append(f"{rel}: unreadable: {exc}")
            return "the hash of a readable file"

    docs = {}
    for rel in (PNR_REPORT, DRC_REPORT, LVS_REPORT, ERC_REPORT, ENVELOPE,
                INVENTORY, BLOCK_MANIFEST):
        try:
            docs[rel] = _load_json(repo, rel)
        except RevisionError as exc:
            errs.append(str(exc))
            docs[rel] = {}

    for role in ROLES:
        errs += pnr_reference_errors(docs[PNR_REPORT], role, inputs[role])

    drc, lvs, erc, env = (docs[r] for r in (DRC_REPORT, LVS_REPORT, ERC_REPORT, ENVELOPE))
    expect(DRC_REPORT, "file.path", _at(drc, "file", "path"), gds["path"])
    expect(DRC_REPORT, "provenance.input.content_hash",
           _at(drc, "provenance", "input", "content_hash"), pin)

    expect(LVS_REPORT, "layout.path", _at(lvs, "layout", "path"), gds["path"])
    expect(LVS_REPORT, "reference.path", _at(lvs, "reference", "path"), ver["path"])
    expect(LVS_REPORT, "environment.layout_sha256",
           _at(lvs, "environment", "layout_sha256"), gds["sha256"])
    expect(LVS_REPORT, "environment.reference_sha256",
           _at(lvs, "environment", "reference_sha256"), ver["sha256"])
    expect(LVS_REPORT, "provenance.input.content_hash",
           _at(lvs, "provenance", "input", "content_hash"), pin)
    sources = _at(lvs, "provenance", "pin_order_sources")
    expect(LVS_REPORT, "provenance.pin_order_sources (library, path, sha256)",
           [(_at(s, "library"), _at(s, "path"), _at(s, "sha256")) for s in sources]
           if isinstance(sources, list) else sources, [(PIN_LIBRARY, PIN_SPICE, PIN_SHA256)])
    def_pins = _at(lvs, "def_pins")
    expect(LVS_REPORT, "def_pins (resolved from the request directory)",
           posixpath.normpath(posixpath.join(PNR, def_pins)) if isinstance(def_pins, str)
           else def_pins, inputs["def"]["path"])

    expect(ERC_REPORT, "file.path", _at(erc, "file", "path"), gds["path"])
    expect(ERC_REPORT, "provenance.input.content_hash",
           _at(erc, "provenance", "input", "content_hash"), pin)
    expect(ERC_REPORT, "spec", _at(erc, "spec"), ERC_SPEC)
    expect(ERC_REPORT, "supply spec hash (provenance.spec.content_hash)",
           _at(erc, "provenance", "spec", "content_hash"), file_hash(ERC_SPEC))

    layout_citation = _item2_citation(env, docs[INVENTORY], file_hash(INVENTORY),
                                      gds["path"], pin, expect)

    netlist_pin = _at(docs[PNR_REPORT], "provenance", "input", "content_hash")
    if not isinstance(netlist_pin, str):
        errs.append(f"{PNR_REPORT}: no provenance.input.content_hash")
    # Every evidence file of the rows that rest on the layout, with its pin.
    # The P&R report is pinned to the netlist it placed, not to the GDS.
    pins = {
        "2.digital": {ENVELOPE: pin},
        "3.digital": {DRC_REPORT: pin},
        "4.digital": {LVS_REPORT: pin},
        "11.digital": {ERC_REPORT: pin, PNR_REPORT: netlist_pin, LVS_REPORT: pin},
    }
    evidence = _at(docs[BLOCK_MANIFEST], "evidence") or {}
    rows: dict[str, list] = {}
    for item in _at(committed, "items") or []:
        if isinstance(item, dict) and item.get("partition") == "digital":
            rows.setdefault(f"{item.get('id')}.digital", []).append(item)

    def cited_pins(citations):
        return sorted((str(_at(c, "file")), str(_at(c, "content_hash"))) for c in citations)

    for row, wanted in pins.items():
        cited = _at(evidence, row)
        if len(rows.get(row, [])) != 1:
            errs.append(f"{SIGNOFF_RECORD}: {len(rows.get(row, []))} rows for {row}, expected 1")
            continue
        item = rows[row][0]
        expect(SIGNOFF_RECORD, f"row {row} status", (item.get("status"), item.get("reason", "")),
               ("met", None))
        if row == "2.digital":
            expect(BLOCK_MANIFEST, "evidence 2.digital", cited,
                   {"file": ENVELOPE, "content_hash": pin})
            expect(SIGNOFF_RECORD, "row 2.digital citation", item.get("citation"), layout_citation)
            continue
        want = sorted((rel, str(value)) for rel, value in wanted.items())
        expect(BLOCK_MANIFEST, f"evidence {row} (file, pin)",
               cited_pins(cited if isinstance(cited, list) else [cited]), want)
        citation = item.get("citation") or {}
        parts = citation.get("parts") or [citation]
        expect(SIGNOFF_RECORD, f"row {row} citation (file, pin)", cited_pins(parts), want)
        # A multi-file row repeats one of its parts at the top level.
        expect(SIGNOFF_RECORD, f"row {row} top-level citation pin", citation.get("content_hash"),
               wanted.get(citation.get("file"), "the pin of a cited file"))
        for part in [citation, *parts]:
            expect(SIGNOFF_RECORD, f"row {row} input_verified for {_at(part, 'file')}",
                   _at(part, "input_verified"), None if _at(part, "file") == PNR_REPORT else True)

    return errs


def expected_hosted_grade(committed: dict, reason: str, pin: str) -> dict:
    """Project the validated record to klt's exact missing/old GDS result.

    Never rewrite the fresh grade. Extra details, inconsistent verification
    flags and any other differences must remain visible in the diff.
    """
    out = copy.deepcopy(committed)
    out["t1_met_count"] -= 1
    if out["tier"] == "T1" and all(i["status"] in ("met", "not_applicable")
                                   for i in out["items"] if i["tier"] == "T1"):
        out["tier"] = None
    for item in out["items"]:
        if item["partition"] != "digital":
            continue
        if item["id"] == 2:
            item.update(status="unmet", reason=reason, citation=None)
        if item["id"] not in (3, 4, 11):
            continue
        citation = item["citation"]
        for part in [citation, *(citation.get("parts") or [])]:
            if part.get("content_hash") == pin:
                part["input_verified"] = UNREADABLE_GDS[reason]
    return out


def _error_code(text: str) -> str:
    """The `error.code` of a klt JSON error envelope, else the last line."""
    start = text.find("{")
    if start >= 0:
        try:
            err = json.loads(text[start:]).get("error") or {}
            if err.get("code"):
                return str(err["code"])
        except (ValueError, AttributeError):
            pass
    lines = text.strip().splitlines()
    return lines[-1][:200] if lines else "no output"


def custody_errors(repo: Path, revision: dict, klt: str = "klt") -> list[str]:
    """Why custody of the revision's stored inputs is not established.

    Only a broker-backed `klt artifact verify MANIFEST` that reports `ok` for
    the exact name and digest counts. `--local` is never passed, and a report
    that says it was local is refused.
    """
    stored = stored_inputs(revision)
    if stored and not os.environ.get("KLT_ARTIFACT_BROKER"):
        return ["$KLT_ARTIFACT_BROKER is unset: custody needs the artifact broker"]
    errs = []
    for manifest in sorted({inp["manifest"] for inp in stored}):
        try:
            proc = _run([klt, "artifact", "verify", manifest, "--format", "json"],
                        cwd=repo, capture_output=True, text=True)
        except OSError as exc:
            errs.append(f"{manifest}: cannot run `{klt} artifact verify`: {exc}")
            continue
        try:
            report = json.loads(proc.stdout)
        except ValueError:
            report = None
        if not isinstance(report, dict) or not isinstance(report.get("entries"), list):
            errs.append(f"{manifest}: broker-backed verify gave no report "
                        f"(exit {proc.returncode}: {_error_code(proc.stderr or proc.stdout)})")
            continue
        if report.get("mode") is not None:
            errs.append(f"{manifest}: the verify report is mode {report['mode']!r}, "
                        "not a broker-backed verification")
            continue
        for inp in (i for i in stored if i["manifest"] == manifest):
            hits = [e for e in report["entries"] if isinstance(e, dict)
                    and e.get("name") == inp["path"] and e.get("sha256") == inp["sha256"]]
            status = hits[0].get("status") if len(hits) == 1 else f"{len(hits)} matching entries"
            # Exit 3 is a completed verify in which some entry failed; this
            # input is judged by its own entry.
            if status != "ok" or proc.returncode not in (0, 3):
                errs.append(f"{manifest}: {inp['path']} ({inp['sha256']}) is {status!r} in the "
                            f"store (verify exit {proc.returncode})")
    return errs


def _git(repo: Path, *args: str) -> str:
    return _run(["git", "-C", str(repo), *args], check=True,
                capture_output=True, text=True).stdout.strip()


def restore_tree(repo: Path, tree: Path, index: dict, klt: str = "klt") -> None:
    """Create `tree`, a clone of HEAD with the store's bytes at each stored path.

    `tree` must not exist: a replay never reuses a directory, so it cannot
    write into the checkout or read what an earlier command left behind.
    """
    if not os.environ.get("KLT_ARTIFACT_BROKER"):
        raise RevisionError("the selected revision is held in the artifact store and "
                            "$KLT_ARTIFACT_BROKER is unset; no byte reader is run against "
                            "the checkout's earlier file")
    head = _git(repo, "rev-parse", "HEAD")
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    _run(["git", "clone", "-q", "--no-checkout", "--local", common, str(tree)],
         check=True, capture_output=True, text=True)
    _git(tree, "checkout", "-q", "--detach", head)
    if load_index(tree) != index:
        raise RevisionError(f"{INDEX} differs from the committed one at HEAD {head}; "
                            "commit it before replaying a stored revision")
    for inp in stored_inputs(selected_revision(index)):
        stale = stored_entry_errors(tree, inp)
        if stale:
            raise RevisionError("the record committed at HEAD does not resolve:\n"
                                + "\n".join(stale))
        # git does not create a directory whose files are all stored.
        confined(tree, inp["path"]).parent.mkdir(parents=True, exist_ok=True)
        proc = _run(
            [klt, "artifact", "get", f"{inp['manifest']}#{inp['path']}", "-o", inp["path"],
             "--force", "--format", "json"], cwd=tree, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RevisionError(f"{inp['path']}: `klt artifact get` failed (exit "
                                f"{proc.returncode}: {_error_code(proc.stderr or proc.stdout)})")


def cmd_check(args) -> int:
    repo = args.repo.resolve()
    try:
        index = load_index(repo)
        committed = _load_json(repo, SIGNOFF_RECORD)
    except RevisionError as exc:
        print(f"FAIL {exc}")
        return 1
    rev = selected_revision(index)
    errs = selection_errors(repo, index) + binding_errors(repo, index, committed)
    for msg in errs:
        print(f"FAIL {msg}")
    stored = stored_inputs(rev)
    for role in ROLES:
        inp = rev["inputs"][role]
        where = f"stored in {inp['manifest']}" if inp["source"] == "stored" else "tracked"
        print(f"selected {rev['id']} {role}: {inp['path']} sha256 {inp['sha256']} ({where})")
    if stored:
        print("custody: not verified by this check. A stored input counts as a committed "
              "output only after `layout_revision.py custody` passes on a store-connected "
              "worker.")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            for role in ROLES:
                held = rev["inputs"][role]["source"] == "stored"
                fh.write(f"{role}={'store' if held else 'checkout'}\n")
    print("layout revision check: " + (f"{len(errs)} problem(s)" if errs else "consistent"))
    return 1 if errs else 0


def cmd_custody(args) -> int:
    repo = args.repo.resolve()
    try:
        index = load_index(repo)
    except RevisionError as exc:
        print(f"FAIL {exc}")
        return 1
    rev = selected_revision(index)
    errs = selection_errors(repo, index)
    if not errs:
        errs = custody_errors(repo, rev, args.klt)
    for msg in errs:
        print(f"FAIL {msg}")
    if errs:
        return 1
    stored = stored_inputs(rev)
    for inp in stored:
        print(f"PASS custody {inp['path']} sha256 {inp['sha256']}: broker-verified in "
              f"{inp['manifest']}")
    if not stored:
        print(f"revision {rev['id']} has no stored input: its bytes are the tracked files")
    return 0


def cmd_exec(args) -> int:
    repo = args.repo.resolve()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        print("FAIL no command given", file=sys.stderr)
        return 2
    scratch = None
    try:
        index = load_index(repo)
        revision = selected_revision(index)

        def require(errs, context=""):
            if errs:
                raise RevisionError(context + "\n".join(errs))

        require(selection_errors(repo, index))
        root = repo
        if stored_inputs(revision):
            scratch = Path(tempfile.mkdtemp(prefix="gc-ctrl-layout-")).resolve()
            root = scratch / "tree"
            restore_tree(repo, root, index, args.klt)
        cwd = confined(root, args.cwd)
        # Hash what the command will read, where it will read it.
        require([m for role in ROLES for m in byte_errors(root, revision["inputs"][role])])
        print(f"layout revision {revision['id']}: inputs hash-verified in {root}",
              file=sys.stderr, flush=True)
    except (RevisionError, subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None) or exc
        print(f"FAIL {detail}\nNot run: {' '.join(command)}", file=sys.stderr)
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
        return 1
    try:
        rc = _run(command, cwd=cwd).returncode
        changed = [m for role in ROLES for m in byte_errors(root, revision["inputs"][role])]
        for msg in changed:
            print(f"FAIL the command changed a selected input: {msg}", file=sys.stderr)
        return rc or int(bool(changed))
    except OSError as exc:
        print(f"FAIL cannot run {command[0]}: {exc}", file=sys.stderr)
        return 1
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)


def cmd_grade(args) -> int:
    repo = args.repo.resolve()
    try:
        index = load_index(repo)
        gds = selected_revision(index)["inputs"]["gds"]
        committed = _load_json(repo, SIGNOFF_RECORD)
        regraded = _load_json(Path.cwd(), args.report)
    except RevisionError as exc:
        print(f"FAIL {exc}")
        return 1
    expected = committed
    if args.hosted and gds["source"] == "stored":
        errs = selection_errors(repo, index) + binding_errors(repo, index, committed)
        if errs:
            for msg in errs:
                print(f"FAIL {msg}")
            return 1
        reason = next((i.get("reason") for i in regraded.get("items", [])
                       if (i.get("partition"), i.get("id")) == ("digital", 2)), None)
        if reason in UNREADABLE_GDS:
            expected = expected_hosted_grade(committed, reason, "sha256:" + gds["sha256"])
            print(f"grade: allowing only the stored GDS difference (2.digital: {reason})")
    texts = [json.dumps(d, indent=2, sort_keys=True).splitlines() for d in (regraded, expected)]
    diff = list(difflib.unified_diff(*texts, "regraded", SIGNOFF_RECORD, lineterm=""))
    print("\n".join(diff) if diff else "Signoff record matches the current grade.")
    return 1 if diff else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, func, text in (
        ("check", cmd_check, "validate the selection and its records (no broker)"),
        ("custody", cmd_custody, "broker-backed verification of the stored inputs"),
        ("exec", cmd_exec, "run a byte reader against the selected revision"),
        ("grade", cmd_grade, "compare a fresh signoff report with the committed one"),
    ):
        p = sub.add_parser(name, help=text)
        p.set_defaults(func=func)
        p.add_argument("--repo", type=Path, default=REPO, help=argparse.SUPPRESS)
        if name == "check":
            p.add_argument("--github-output", metavar="FILE",
                           help="append gds=, def= and verilog=checkout|store to FILE")
        elif name == "grade":
            p.add_argument("--hosted", action="store_true",
                           help="this runner has no artifact broker: allow for a stored GDS")
            p.add_argument("report", help="output of klt signoff --manifest")
        else:
            p.add_argument("--klt", default="klt", help="klt executable (default: klt)")
        if name == "exec":
            p.add_argument("--cwd", default=".", help="directory under the repository root")
            p.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND [ARG...]")
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
