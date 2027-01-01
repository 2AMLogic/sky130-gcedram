#!/usr/bin/env python3
"""Validate manifests/artifacts/*.manifest.json (issue #218).

Evidence bytes for new sim/signoff runs live in the fleet artifact store; git
keeps only a manifest and a summary. This check is stdlib plus `git`, never
contacts the broker (`klt artifact verify` does that, on fleet workers), and
fails when a manifest:

  * is not a schema_version 1 manifest of fetchable klt evidence entries
    (see artifact_manifest.py for the shared broker-free checks);
  * has a `uri` that does not start with `artifact:` or whose key does not end
    in the entry's sha256, or any string naming a bucket / cloud account
    (`s3://`, `arn:aws:`);
  * repeats an entry name;
  * names a tracked path, or a stored object's bytes (matched by size and
    sha256) are also committed anywhere in the tree.

One named exception to the tracked-path rule (issue #642): a layout revision
over 5 MB is stored under its intended repository path while git still tracks
an earlier revision there. An entry may name a tracked path when the tracked
gc_ctrl_top layout revision index lists that manifest, path, size and sha256
as a `stored` input and the tracked bytes are different ones. No other index
file counts, an index with any defect fails and grants nothing
(`layout_revision.load_index`, which also fixes the three paths it may name),
and bytes are compared by digest whatever size is declared. Committing the
stored bytes, at that path or any other, still fails.

Usage: python3 -I scripts/check_artifact_manifests.py check [--repo DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "digital/control-integration/pnr")]
from artifact_manifest import manifest_errors  # noqa: E402
import layout_revision as LR  # noqa: E402

MANIFEST_DIR = LR.MANIFEST_DIR


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True
    ).stdout


def tracked_blobs(repo: Path) -> dict[str, tuple[int, str]]:
    """{path: (size, blob id)} for every file in the index."""
    out = _git(repo, "ls-files", "-z", "--stage")
    blobs = {}
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        blob = meta.split()[1].decode()
        size = int(_git(repo, "cat-file", "-s", blob))
        blobs[path.decode("utf-8", "surrogateescape")] = (size, blob)
    return blobs


def stored_layout_revisions(repo: Path) -> frozenset[tuple[str, str, str, int]]:
    """{(manifest, path, sha256, size)} of every `stored` input in the validated
    layout revision index. Raises LR.RevisionError if the index has any defect."""
    return frozenset((inp["manifest"], inp["path"], inp["sha256"], inp["size"])
                     for rev in LR.load_index(repo)["revisions"]
                     for inp in LR.stored_inputs(rev))


def check_manifest(path: Path, data, blobs, repo: Path, revisions=frozenset()) -> list[str]:
    errs = manifest_errors(data, LR.PATHS.values())
    if errs:
        return errs  # No entry of an unusable manifest can claim an exception.
    rel = path.relative_to(repo).as_posix()
    for i, e in enumerate(data["entries"]):
        tag = f"entries[{i}]"
        name, sha, size = e["name"], e["sha256"], e["size"]
        listed = (rel, name, sha, size) in revisions
        if name in blobs:
            body = _git(repo, "cat-file", "blob", blobs[name][1])
            if not listed or hashlib.sha256(body).hexdigest() == sha:
                errs.append(f"{tag}: name {name!r} is a tracked path (bytes committed)")
        for tpath, (tsize, blob) in blobs.items():
            # The size only saves hashing; an excepted entry gets no such shortcut.
            if tsize != size and not listed:
                continue
            body = _git(repo, "cat-file", "blob", blob)
            if hashlib.sha256(body).hexdigest() == sha:
                errs.append(
                    f"{tag} ({name}): stored object's bytes are also committed at {tpath!r}"
                )
    return errs


def run_check(repo: Path) -> int:
    tracked = tracked_blobs(repo)
    manifests = sorted(
        p
        for p in tracked
        if p.startswith(MANIFEST_DIR + "/") and p.endswith(".manifest.json")
    )
    # Also validate manifests present in the worktree but not yet staged.
    for p in sorted((repo / MANIFEST_DIR).glob("*.manifest.json")):
        rel = p.relative_to(repo).as_posix()
        if rel not in manifests:
            manifests.append(rel)
    bad = 0
    revisions = frozenset()
    if LR.INDEX in tracked:
        try:
            revisions = stored_layout_revisions(repo)
        except LR.RevisionError as exc:
            print(f"FAIL {exc}")
            bad += 1
    for rel in manifests:
        try:
            data = json.loads((repo / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"FAIL {rel}: unreadable or invalid JSON: {exc}")
            bad += 1
            continue
        errs = check_manifest(repo / rel, data, tracked, repo, revisions)
        for msg in errs:
            print(f"FAIL {rel}: {msg}")
        bad += bool(errs)
    print(f"{len(manifests)} manifest(s) checked, {bad} problem file(s)")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="validate every manifest")
    c.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    args = ap.parse_args(argv)
    return run_check(args.repo.resolve())


if __name__ == "__main__":
    sys.exit(main())
