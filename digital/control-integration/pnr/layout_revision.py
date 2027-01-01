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
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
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
# The only paths a revision may name, so the index cannot speak for other files.
PATHS = {"gds": f"{PNR}/run/gc_ctrl_top.gds", "def": f"{PNR}/run/gc_ctrl_top.def",
         "verilog": f"{PNR}/run/gc_ctrl_top.v"}
ROLES = tuple(PATHS)
REPORT_KEYS = {"gds": "gds_path", "def": "def_path", "verilog": "verilog_path"}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
# How klt 0.9.2 grades item 2 when other bytes, or none, sit at the GDS path.
UNREADABLE_GDS_REASONS = ("stale_evidence", "unverifiable_provenance")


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
    if not isinstance(inp.get("sha256"), str) or not SHA_RE.match(inp["sha256"]):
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


def _is_tracked(repo: Path, rel: str) -> bool:
    return subprocess.run(["git", "-C", str(repo), "ls-files", "--error-unmatch", "--", rel],
                          capture_output=True).returncode == 0


def stored_entry_errors(repo: Path, inp: dict) -> list[str]:
    """Why `inp` is not exactly one intact manifest entry. Reads no layout bytes:
    a file at `inp['path']`, tracked or not, is never consulted."""
    manifest, name = inp["manifest"], inp["path"]
    try:
        data = _load_json(repo, manifest)
    except RevisionError as exc:
        return [f"missing or invalid manifest: {exc}"]
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return [f"{manifest}: no `entries` list"]
    named = [e for e in entries if isinstance(e, dict) and e.get("name") == name]
    if not named:
        return [f"{manifest}: missing entry named {name!r}"]
    if len(named) > 1:
        return [f"{manifest}: ambiguous, {len(named)} entries are named {name!r}"]
    entry, errs = named[0], []
    if entry.get("sha256") != inp["sha256"]:
        errs.append(f"{manifest}: wrong digest for {name!r}: the entry records "
                    f"{entry.get('sha256')}, the revision index {inp['sha256']}")
    if entry.get("size") != inp["size"]:
        errs.append(f"{manifest}: wrong size for {name!r}: the entry records "
                    f"{entry.get('size')}, the revision index {inp['size']}")
    uri = entry.get("uri")
    if not isinstance(uri, str) or not uri.startswith("artifact:"):
        errs.append(f"{manifest}: entry {name!r} has no `artifact:` URI")
    elif uri.rsplit("/", 1)[-1] != inp["sha256"]:
        errs.append(f"{manifest}: the URI key of {name!r} does not end in its SHA-256: {uri}")
    if not isinstance(entry.get("media_type"), str) or not entry["media_type"]:
        errs.append(f"{manifest}: entry {name!r} has no `media_type`")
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


def binding_errors(repo: Path, index: dict) -> list[str]:
    """Disagreement between the selected digests and the committed records."""
    inputs = selected_revision(index)["inputs"]
    gds, ver = inputs["gds"], inputs["verilog"]
    pin = "sha256:" + gds["sha256"]
    errs: list[str] = []

    def expect(rel, what, actual, wanted):
        if actual != wanted:
            errs.append(f"{rel}: {what} is {actual!r}, expected {wanted!r}")

    def file_hash(rel):
        try:
            return "sha256:" + sha256_file(repo / rel)[0]
        except OSError as exc:
            errs.append(f"{rel}: unreadable: {exc}")
            return "the hash of a readable file"

    docs = {}
    for rel in (PNR_REPORT, DRC_REPORT, LVS_REPORT, ERC_REPORT, ENVELOPE,
                BLOCK_MANIFEST, SIGNOFF_RECORD):
        try:
            docs[rel] = _load_json(repo, rel)
        except RevisionError as exc:
            errs.append(str(exc))
            docs[rel] = {}

    for role in ROLES:
        ref = _at(docs[PNR_REPORT], REPORT_KEYS[role])
        expect(PNR_REPORT, REPORT_KEYS[role],
               ref if not isinstance(ref, dict) else (ref.get("scope"), ref.get("path")),
               ("repo", inputs[role]["path"]))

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

    expect(ENVELOPE, "status", _at(env, "status"), "pass")
    expect(ENVELOPE, "source", _at(env, "source"), gds["path"])
    expect(ENVELOPE, "provenance.input.path.path",
           _at(env, "provenance", "input", "path", "path"), gds["path"])
    expect(ENVELOPE, "provenance.input.content_hash",
           _at(env, "provenance", "input", "content_hash"), pin)
    expect(ENVELOPE, "provenance.regeneration.regenerated_hash",
           _at(env, "provenance", "regeneration", "regenerated_hash"), pin)
    readable = [c.get("content_hash") for c in _at(env, "attestation", "checks") or []
                if isinstance(c, dict) and c.get("check") == "stream_readable"]
    expect(ENVELOPE, "attestation stream_readable content_hash", readable, [pin])

    attestation = _at(env, "attestation") or {}
    checks = attestation.get("checks") or []
    expect(ENVELOPE, "t1_item", _at(env, "t1_item"), 2)
    expect(ENVELOPE, "attestation checks passed", [_at(c, "passed") for c in checks],
           [True] * (len(checks) or 1))
    expect(ENVELOPE, "attestation check_count and passed_count",
           (attestation.get("check_count"), attestation.get("passed_count")),
           (len(checks), len(checks)))
    expect(ENVELOPE, "attestation inventory content_hash",
           _at(attestation, "inventory", "content_hash"), file_hash(INVENTORY))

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
    for item in _at(docs[SIGNOFF_RECORD], "items") or []:
        if isinstance(item, dict) and item.get("partition") == "digital":
            rows.setdefault(f"{item.get('id')}.digital", []).append(item)

    def cited_pins(citations):
        return sorted((str(_at(c, "file")), str(_at(c, "content_hash"))) for c in citations)

    for row, wanted in pins.items():
        want = sorted((rel, str(value)) for rel, value in wanted.items())
        cited = evidence.get(row)
        expect(BLOCK_MANIFEST, f"evidence {row} (file, pin)",
               cited_pins(cited if isinstance(cited, list) else [cited]), want)
        if len(rows.get(row, [])) != 1:
            errs.append(f"{SIGNOFF_RECORD}: {len(rows.get(row, []))} rows for {row}, expected 1")
            continue
        item = rows[row][0]
        citation = item.get("citation") or {}
        parts = citation.get("parts") or [citation]
        expect(SIGNOFF_RECORD, f"row {row} status", (item.get("status"), item.get("reason")),
               ("met", None))
        expect(SIGNOFF_RECORD, f"row {row} citation (file, pin)", cited_pins(parts), want)
        # A multi-file row repeats one of its parts at the top level.
        expect(SIGNOFF_RECORD, f"row {row} top-level citation pin", citation.get("content_hash"),
               wanted.get(citation.get("file"), "the pin of a cited file"))
        for part in [citation, *parts]:
            expect(SIGNOFF_RECORD, f"row {row} input_verified for {_at(part, 'file')}",
                   _at(part, "input_verified"), None if _at(part, "file") == PNR_REPORT else True)

    bound = _at((rows.get("2.digital") or [{}])[0], "citation", "artifact_binding")
    for keys, wanted in (
        (("t1_item",), 2), (("path", "path"), gds["path"]), (("content_hash",), pin),
        (("input_verified",), True), (("source",), gds["path"]),
        (("summary",), _at(env, "summary")),
        (("attestation", "producer"), attestation.get("producer")),
        (("attestation", "check_count"), len(checks)),
        (("attestation", "passed_count"), len(checks)),
        (("regeneration", "generator"), _at(env, "provenance", "regeneration", "generator")),
        (("regeneration", "regenerated_hash"), pin),
    ):
        expect(SIGNOFF_RECORD, f"row 2.digital artifact_binding.{'.'.join(keys)}",
               _at(bound, *keys), wanted)
    return errs


def with_stored_gds(regraded: dict, committed: dict, pin: str) -> dict:
    """`regraded` with what a runner without the stored GDS cannot establish
    taken from `committed`: the verdict and citation of row 2.digital, which
    re-hashes the GDS, and `input_verified` of each citation pinned to it.
    `binding_errors` checks those committed values. Every other field,
    including each row's text, verdict and pins, stays as regraded."""
    out = copy.deepcopy(regraded)
    for new, old in zip(out.get("items") or [], committed.get("items") or []):
        if (new.get("partition"), new.get("id")) != (old.get("partition"), old.get("id")):
            continue
        if (new.get("partition"), new.get("id")) == ("digital", 2) and \
                new.get("reason") in UNREADABLE_GDS_REASONS:
            for key in ("status", "reason", "citation", "detail"):  # detail: unmet rows only
                new.pop(key, None)
                if key in old:
                    new[key] = old[key]
        citation = new.get("citation") or {}
        for part in [citation, *(citation.get("parts") or [])]:
            if part.get("content_hash") == pin and part.get("input_verified") is not True:
                part["input_verified"] = True
    graded = [i for i in out.get("items") or [] if i.get("tier") == "T1"]
    out["t1_met_count"] = sum(i.get("status") == "met" for i in graded)
    if graded and all(i.get("status") in ("met", "not_applicable") for i in graded):
        out["tier"] = "T1"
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
            proc = subprocess.run([klt, "artifact", "verify", manifest, "--format", "json"],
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
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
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
    subprocess.run(["git", "clone", "-q", "--no-checkout", "--local", common, str(tree)],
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
        proc = subprocess.run(
            [klt, "artifact", "get", f"{inp['manifest']}#{inp['path']}", "-o", inp["path"],
             "--force", "--format", "json"], cwd=tree, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RevisionError(f"{inp['path']}: `klt artifact get` failed (exit "
                                f"{proc.returncode}: {_error_code(proc.stderr or proc.stdout)})")


def cmd_check(args) -> int:
    repo = args.repo.resolve()
    try:
        index = load_index(repo)
    except RevisionError as exc:
        print(f"FAIL {exc}")
        return 1
    rev = selected_revision(index)
    errs = selection_errors(repo, index) + binding_errors(repo, index)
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
        rc = subprocess.run(command, cwd=cwd).returncode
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
        gds = selected_revision(load_index(repo))["inputs"]["gds"]
        committed = _load_json(repo, SIGNOFF_RECORD)
        regraded = _load_json(Path.cwd(), args.report)
    except RevisionError as exc:
        print(f"FAIL {exc}")
        return 1
    if args.hosted and gds["source"] == "stored":
        regraded = with_stored_gds(regraded, committed, "sha256:" + gds["sha256"])
        print("grade: the GDS is stored, so row 2.digital and input_verified for its digest "
              "are taken from the committed record (bound by `check`)")
    texts = [json.dumps(d, indent=2, sort_keys=True).splitlines() for d in (regraded, committed)]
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
