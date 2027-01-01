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
              Stored: in a disposable clone of HEAD where every stored input
              was restored with `klt artifact get` and re-hashed here.

A stored input is never replaced by whatever file sits at its path. Stdlib
plus `git`; `custody` and `exec` also need `klt` and $KLT_ARTIFACT_BROKER when
the selected revision has stored inputs.

Usage: python3 -I digital/control-integration/pnr/layout_revision.py check
"""
from __future__ import annotations

import argparse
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
ENVELOPE = "attest/item2.digital.envelope.json"
BLOCK_MANIFEST = "block-manifest.json"
SIGNOFF_RECORD = "block-manifest.signoff.json"
MANIFEST_DIR = "manifests/artifacts"
ROLES = ("gds", "def", "verilog")
REPORT_KEYS = {"gds": "gds_path", "def": "def_path", "verilog": "verilog_path"}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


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
            errs += [f"{tag} ({rev['id']}) {role}: {m}" for m in _input_shape_errors(inputs[role])]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errs.append(f"revision id {dup!r} is listed more than once (ambiguous)")
    selected = data.get("selected")
    if not isinstance(selected, str) or ids.count(selected) != 1:
        errs.append(f"`selected` ({selected!r}) must name exactly one listed revision, "
                    f"found {ids.count(selected) if isinstance(selected, str) else 0}")
    if errs:
        raise RevisionError("\n".join(f"{INDEX}: {m}" for m in errs))
    return data


def _input_shape_errors(inp) -> list[str]:
    if not isinstance(inp, dict):
        return ["not an object"]
    errs = []
    if not _repo_path(inp.get("path")):
        errs.append("`path` must be a normalized repository-relative path")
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
    if not isinstance(entry.get("uri"), str) or not entry["uri"].startswith("artifact:"):
        errs.append(f"{manifest}: entry {name!r} has no `artifact:` URI")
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


def input_errors(repo: Path, inp: dict) -> list[str]:
    """Why the selected input does not resolve to the recorded bytes."""
    if inp["source"] == "stored":
        return stored_entry_errors(repo, inp)
    path = inp["path"]
    if not _is_tracked(repo, path):
        return [f"{path}: not a tracked file, and the revision index records it as tracked"]
    try:
        sha, size = sha256_file(repo / path)
    except OSError as exc:
        return [f"{path}: tracked but unreadable in this checkout: {exc}"]
    if sha != inp["sha256"] or size != inp["size"]:
        return [f"{path}: the checkout holds sha256 {sha} ({size} bytes), the selected "
                f"revision records {inp['sha256']} ({inp['size']} bytes)"]
    return []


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
    spec = _at(erc, "spec")
    try:
        spec_hash = "sha256:" + sha256_file(repo / spec)[0] if _repo_path(spec) else None
    except OSError:
        spec_hash = None
    expect(ERC_REPORT, f"supply spec {spec!r} content hash", spec_hash,
           _at(erc, "provenance", "spec", "content_hash"))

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

    evidence = _at(docs[BLOCK_MANIFEST], "evidence") or {}
    pins = {
        "2.digital": [ENVELOPE],
        "3.digital": [DRC_REPORT],
        "4.digital": [LVS_REPORT],
        "11.digital": [ERC_REPORT, LVS_REPORT],
    }
    for row, files in pins.items():
        cited = evidence.get(row)
        cited = cited if isinstance(cited, list) else [cited]
        for rel in files:
            got = [c.get("content_hash") for c in cited
                   if isinstance(c, dict) and c.get("file") == rel]
            expect(BLOCK_MANIFEST, f"evidence {row} pin for {rel}", got, [pin])

    graded = set()
    for item in _at(docs[SIGNOFF_RECORD], "items") or []:
        if not isinstance(item, dict) or item.get("partition") != "digital":
            continue
        row = f"{item.get('id')}.digital"
        citation = item.get("citation") or {}
        for part in citation.get("parts") or [citation]:
            if part.get("file") in pins.get(row, ()):
                graded.add((row, part["file"]))
                expect(SIGNOFF_RECORD, f"row {row} citation for {part['file']}",
                       (part.get("content_hash"), part.get("input_verified")), (pin, True))
    for row, files in pins.items():
        for rel in files:
            if (row, rel) not in graded:
                errs.append(f"{SIGNOFF_RECORD}: row {row} does not cite {rel}")
    return errs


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
    """Make `tree` a clone of HEAD whose stored inputs are the store's bytes.

    Each stored input is fetched with `klt artifact get` (which writes only
    hash-verified bytes) and re-hashed here. Any failure removes the file at
    that path, so no reader can fall back to an earlier revision.
    """
    if not os.environ.get("KLT_ARTIFACT_BROKER"):
        raise RevisionError("the selected revision is held in the artifact store and "
                            "$KLT_ARTIFACT_BROKER is unset; no byte reader is run against "
                            "the checkout's earlier file")
    head = _git(repo, "rev-parse", "HEAD")
    if not (tree / ".git").exists():
        common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
        subprocess.run(["git", "clone", "-q", "--no-checkout", "--local", common, str(tree)],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tree), "checkout", "-q", "--detach", head],
                       check=True, capture_output=True)
    elif _git(tree, "rev-parse", "HEAD") != head:
        raise RevisionError(f"{tree} is not at this checkout's HEAD {head}; remove it")
    if load_index(tree) != index:
        raise RevisionError(f"{INDEX} differs from the committed one at HEAD {head}; "
                            "commit it before replaying a stored revision")
    stale = [m for inp in stored_inputs(selected_revision(index))
             for m in stored_entry_errors(tree, inp)]
    if stale:
        raise RevisionError("the record committed at HEAD does not resolve:\n"
                            + "\n".join(stale))
    for inp in stored_inputs(selected_revision(index)):
        dest = tree / inp["path"]
        proc = subprocess.run(
            [klt, "artifact", "get", f"{inp['manifest']}#{inp['path']}", "-o", inp["path"],
             "--force", "--format", "json"], cwd=tree, capture_output=True, text=True)
        problem = None
        if proc.returncode != 0:
            problem = (f"`klt artifact get` failed (exit {proc.returncode}: "
                       f"{_error_code(proc.stderr or proc.stdout)})")
        else:
            try:
                sha, size = sha256_file(dest)
            except OSError:
                sha, size = None, None
            if (sha, size) != (inp["sha256"], inp["size"]):
                problem = (f"fetched bytes are sha256 {sha} ({size} bytes), the selected "
                           f"revision records {inp['sha256']} ({inp['size']} bytes)")
        if problem:
            dest.unlink(missing_ok=True)
            raise RevisionError(f"{inp['path']}: {problem}")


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
            fh.write(f"layout_bytes={'store' if stored else 'checkout'}\n")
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
        errs = selection_errors(repo, index)
        if errs:
            raise RevisionError("\n".join(errs))
        root = repo
        if stored_inputs(selected_revision(index)):
            if args.tree:
                root = args.tree.resolve()
            else:
                scratch = tempfile.mkdtemp(prefix="gc-ctrl-layout-")
                root = Path(scratch) / "tree"
            restore_tree(repo, root, index, args.klt)
            print(f"layout revision: running in {root} with hash-verified stored inputs",
                  file=sys.stderr)
        return subprocess.run(command, cwd=root / args.cwd).returncode
    except (RevisionError, subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None) or exc
        print(f"FAIL {detail}\nNot run: {' '.join(command)}", file=sys.stderr)
        return 1
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, func, text in (
        ("check", cmd_check, "validate the selection and its records (no broker)"),
        ("custody", cmd_custody, "broker-backed verification of the stored inputs"),
        ("exec", cmd_exec, "run a byte reader against the selected revision"),
    ):
        p = sub.add_parser(name, help=text)
        p.set_defaults(func=func)
        p.add_argument("--repo", type=Path, default=REPO, help=argparse.SUPPRESS)
        if name == "check":
            p.add_argument("--github-output", metavar="FILE",
                           help="append layout_bytes=checkout|store to FILE")
        else:
            p.add_argument("--klt", default="klt", help="klt executable (default: klt)")
        if name == "exec":
            p.add_argument("--cwd", default=".", help="directory under the repository root")
            p.add_argument("--tree", type=Path, help="reuse this clone instead of a "
                           "temporary one (stored revisions only)")
            p.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND [ARG...]")
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
