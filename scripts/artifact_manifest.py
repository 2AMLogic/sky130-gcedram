"""Offline validation shared by the evidence and routed-layout checks.

klt 0.9.2 parses the whole manifest before resolving a selector, and can
fetch only evidence entries. The repository also requires unique names and
a media type for routed files. This does not verify custody.
"""
from __future__ import annotations

import json
import re

SHA_RE = re.compile(r"[0-9a-f]{64}")
URI_RE = re.compile(r"artifact:([^/\s]\S*)")
REPO_RE = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
ENTRY_FIELDS = {"name", "sha256", "size", "kind", "producer", "uri", "media_type"}


def _nonempty(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_fetch_repo(key: str, producer) -> bool:
    # klt takes the repository from an evidence/owner__repo/... key when
    # present and falls back to the producer for other key layouts.
    parts = key.split("/")
    if len(parts) >= 3 and parts[0] == "evidence" and parts[1].count("__") == 1:
        repo = parts[1].replace("__", "/")
    else:
        repo = producer.get("loom.repo") if isinstance(producer, dict) else None
    return (isinstance(repo, str) and bool(REPO_RE.fullmatch(repo))
            and all(part not in (".", "..") and "__" not in part for part in repo.split("/")))


def manifest_errors(data, layout_paths) -> list[str]:
    if not isinstance(data, dict):
        return ["top level is not a JSON object"]
    errs = []
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        errs.append("schema_version must be 1")
    if re.search(r"s3://|arn:aws:", json.dumps(data)):
        errs.append("names a bucket or cloud account")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        return errs + ["`entries` must be a non-empty list"]
    seen = set()
    for i, entry in enumerate(entries):
        tag = f"entries[{i}]"
        if not isinstance(entry, dict):
            errs.append(f"{tag}: not an object")
            continue
        name = entry.get("name")
        if not _nonempty(name):
            errs.append(f"{tag}: `name` must be a non-empty string")
            continue
        if name in seen:
            errs.append(f"{tag}: duplicate name {name!r}")
        seen.add(name)
        tag += f" ({name})"
        extra = entry.keys() - ENTRY_FIELDS
        if extra:
            errs.append(f"{tag}: unknown fields {sorted(extra)}")
        if entry.get("kind") != "evidence":
            errs.append(f"{tag}: `kind` must be 'evidence'")
        producer = entry.get("producer")
        if (not isinstance(producer, dict)
                or producer.keys() != {"tool", "version", "loom.repo", "commit"}
                or not all(_nonempty(producer[k]) for k in ("tool", "version", "loom.repo"))
                or not isinstance(producer["commit"], (str, type(None)))):
            errs.append(f"{tag}: producer needs tool, version, loom.repo and commit (string or null)")
        size = entry.get("size")
        if type(size) is not int or size <= 0:
            errs.append(f"{tag}: `size` must be a positive integer")
        sha = entry.get("sha256")
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            errs.append(f"{tag}: `sha256` must be 64 lowercase hex digits")
        uri = entry.get("uri")
        match = URI_RE.fullmatch(uri) if isinstance(uri, str) else None
        if not match:
            errs.append(f"{tag}: invalid `artifact:` URI")
        elif match[1].rsplit("/", 1)[-1] != sha:
            errs.append(f"{tag}: URI key does not end in the entry's sha256")
        elif not _valid_fetch_repo(match[1], producer):
            errs.append(f"{tag}: URI and producer do not resolve to a valid owner/repo")
        if ("media_type" in entry or name in layout_paths) and not _nonempty(entry.get("media_type")):
            errs.append(f"{tag}: no `media_type`")
    return errs
