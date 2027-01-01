# manifests/artifacts

Manifests for sim and signoff evidence stored in the fleet artifact store
(issue #218). Git keeps, per run, a `<bench>-<run-id>.manifest.json` and a
`<bench>-<run-id>.summary.md` (name, size, sha256 per object). The raw bytes
are not in the repo.

- Write them with [`sim/store_evidence.py`](../../sim/store_evidence.py), which
  calls `klt artifact put` on files staged in the git-ignored
  `evidence-scratch/<bench>-<run-id>/` directory. It fails closed: no broker
  (`$KLT_ARTIFACT_BROKER`), no `klt artifact put`, or an unreachable broker
  means a nonzero exit and nothing written.
- Every entry's `uri` must start with `artifact:`. No file here may name a
  storage bucket, cloud account or `s3://` URI, and the broker URL is never
  written down: `git grep -nE 's3://|arn:aws:' -- 'manifests/**/*.json'` must be empty.
- CI runs [`scripts/check_artifact_manifests.py`](../../scripts/check_artifact_manifests.py)
  (schema, `artifact:` URIs, and no stored object's bytes committed). It never
  contacts the broker. On a fleet worker, confirm the bytes with
  `klt artifact verify manifests/artifacts/<name>.manifest.json`.
- Manifest-forward only: evidence already committed under `sim/` stays put.

## Layout revisions over 5 MB (issue #642)

Issue #642 records the fleet rule, effective 2027-01-01. The limit is 5 MB per
generated file, as produced; a repository may only lower it. A larger file
goes to the artifact store. Compressing it, splitting it or using Git LFS does
not bring it under the limit. Layouts committed before the rule stay where
they are.

For each stored revision, commit in one change:

1. **A new manifest**, `<design>-pnr-<revision>.manifest.json`, written by
   `klt artifact put FILE --manifest PATH --name NAME --media-type TYPE`.
   `NAME` is the repository path the file is named by, for example
   `digital/control-integration/pnr/run/gc_ctrl_top.gds`, even while git still
   tracks an earlier revision there. Keep the `kind` of `evidence` and the
   complete `producer` object written by klt. Each entry carries `sha256`,
   a positive `size`, `media_type` and an `artifact:<key>` URI. The key
   has no leading slash or whitespace and ends in the SHA-256. Earlier
   manifests stay intact.
2. **A summary** beside it, `<design>-pnr-<revision>.summary.md`: the design
   revision (commit of the RTL and netlist), the tool and PDK pins, the
   producing command, the checks run on the stored bytes, and each object's
   name, size and SHA-256.
3. **The revision index entry**
   (`digital/control-integration/pnr/gc_ctrl_top.layout-revisions.json`): the
   new revision with `source: "stored"` and this manifest for each stored
   file, and `selected` moved to it. The reports, the item 2 envelope, the
   block pins and the grade are regenerated against the stored bytes in the
   same change, through `layout_revision.py exec`, whose stdout is the
   command's. Then run `digital/control-integration/pnr/replay_selected_revision.sh`
   on a store-connected worker.

`scripts/check_artifact_manifests.py` lets a manifest entry name a tracked
path only when `gc_ctrl_top.layout-revisions.json` is valid as a whole and
lists that manifest, path, size and SHA-256 as a stored input, and the
tracked bytes have another digest. That index may name only the routed
GDS, DEF and Verilog paths. The checker and the P&R audit both validate
every entry because one malformed entry prevents klt from reading the
manifest. The stored bytes themselves may not be committed at any path.

A committed manifest entry is a committed output, for a spec, a T1 item or an
acceptance criterion, only with broker-backed verification of the stored
bytes: `klt artifact verify MANIFEST` reports `ok` for that name and digest
(`layout_revision.py custody`). Whether the flow regenerates the bytes and
whether a public copy exists are separate checks.

### Publication

The store is private, so a stored layout is not readable by the public. The
first change that stores a layout revision also:

1. Publishes the GDS as a GitHub release asset. It may be compressed.
2. States, in the release notes and in the summary, the SHA-256 of the
   **uncompressed** GDS. It must equal the manifest entry's `sha256`:
   `gunzip -c ASSET | sha256sum`.
3. Links the asset from the top-level `README.md`. That file is hashed by
   `attest/item10.json`, so the item 10 envelope and the grade are refreshed
   in the same change.
4. Points every preview or rendering of that layout at the asset, not at the
   earlier tracked file.

A published asset does not establish custody, and custody does not publish
anything. The wider Bronze release is issue #640.
