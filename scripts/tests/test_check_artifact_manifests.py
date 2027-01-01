#!/usr/bin/env python3
"""Fixtures for scripts/check_artifact_manifests.py (issue #218).

Each test builds a throwaway git repo and runs the checker as CI does.
Stdlib only; needs `git`. Run: python3 -I scripts/tests/test_check_artifact_manifests.py
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path(__file__).resolve().parent.parent / "check_artifact_manifests.py"
PNR = "digital/control-integration/pnr"
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}
BODY = b"stored object bytes\n"
SHA = hashlib.sha256(BODY).hexdigest()


def entry(name="b-r/out.csv", uri=None, sha=SHA, size=len(BODY)):
    return {"name": name, "sha256": sha, "size": size, "kind": "evidence",
            "producer": {"tool": "klt", "version": "0.9.2", "loom.repo": "o/r", "commit": None},
            "media_type": "application/octet-stream",
            "uri": uri or f"artifact:evidence/x/{sha[:2]}/{sha}"}


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.repo = Path(self.td.name)
        self.git("init", "-q")

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.repo), *a], check=True, env=GIT_ENV,
                       capture_output=True)

    def write(self, rel, data):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())

    def commit_manifest(self, entries, extra=None, schema=1):
        doc = {"schema_version": schema, "entries": entries, **(extra or {})}
        self.write("manifests/artifacts/b-r.manifest.json", json.dumps(doc))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "m")

    def run_check(self):
        r = subprocess.run([sys.executable, "-I", str(CHECKER), "check", "--repo", str(self.repo)],
                           capture_output=True, text=True, env=GIT_ENV)
        return r.returncode, r.stdout

    def test_valid_manifest_passes(self):
        self.commit_manifest([entry()])
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)

    def test_no_manifests_passes(self):
        self.write("README.md", "x")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "m")
        self.assertEqual(self.run_check()[0], 0)

    def test_non_artifact_uri_fails(self):
        self.commit_manifest([entry(uri="https://example.invalid/x")])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("artifact:", out)

    def test_uri_key_of_another_digest_fails(self):
        self.commit_manifest([entry(uri=f"artifact:evidence/x/00/{'0' * 64}")])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("key does not end in the entry's sha256", out)

    def test_bucket_string_fails(self):
        self.commit_manifest([entry()], extra={"note": "s3://bucket/key"})
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("bucket", out)

    def test_duplicate_name_fails(self):
        self.commit_manifest([entry(), entry()])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("duplicate", out)

    def test_bad_sha_and_schema_fail(self):
        self.commit_manifest([entry(sha="abc")], schema=2)
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("schema_version", out)
        self.assertIn("sha256", out)

    def test_tracked_path_name_fails(self):
        self.write("sim/x/out.csv", b"different bytes\n")
        self.commit_manifest([entry(name="sim/x/out.csv")])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("tracked path", out)

    def test_committed_bytes_under_other_name_fail(self):
        self.write("sim/x/renamed.csv", BODY)
        self.commit_manifest([entry()])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("also committed", out)

    def test_same_size_different_bytes_passes(self):
        self.write("sim/x/other.csv", b"X" * len(BODY))
        self.commit_manifest([entry()])
        self.assertEqual(self.run_check()[0], 0)

    # A layout revision stored under the path of an earlier tracked one (issue #642).
    LAYOUT = f"{PNR}/run/gc_ctrl_top.gds"
    INDEX = f"{PNR}/gc_ctrl_top.layout-revisions.json"
    MANIFEST = "manifests/artifacts/b-r.manifest.json"

    def write_index(self, rel=INDEX, change=lambda doc: None, **gds):
        """A valid index whose GDS is stored, then `change`d."""
        def tracked(ext):
            return {"path": f"{PNR}/run/gc_ctrl_top.{ext}", "sha256": "1" * 64, "size": 1,
                    "source": "tracked"}
        inputs = {"gds": {"path": self.LAYOUT, "sha256": SHA, "size": len(BODY),
                          "source": "stored", "manifest": self.MANIFEST, **gds},
                  "def": tracked("def"), "verilog": tracked("v")}
        doc = {"schema_version": 1, "kind": "layout-revision-index", "design": "gc_ctrl_top",
               "selected": "r2", "revisions": [{"id": "r2", "inputs": inputs}]}
        change(doc)
        self.write(rel, json.dumps(doc))

    def assert_rejected(self, name, *needles):
        self.commit_manifest([entry(name=name)])
        rc, out = self.run_check()
        self.assertEqual(rc, 1, out)
        for needle in ("is a tracked path", *needles):
            self.assertIn(needle, out)

    def test_listed_layout_revision_may_name_an_earlier_tracked_path(self):
        self.write(self.LAYOUT, b"earlier revision, still tracked\n")
        self.write_index()
        self.commit_manifest([entry(name=self.LAYOUT)])
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)

    def test_listed_layout_revision_committed_in_place_fails(self):
        self.write(self.LAYOUT, BODY)
        self.write_index()
        self.assert_rejected(self.LAYOUT, "also committed")

    def test_listed_layout_revision_committed_under_other_name_fails(self):
        self.write(self.LAYOUT, b"earlier revision, still tracked\n")
        self.write(f"{PNR}/run/copy.gds", BODY)
        self.write_index()
        self.commit_manifest([entry(name=self.LAYOUT)])
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn(f"also committed at '{PNR}/run/copy.gds'", out)

    def test_overstated_size_does_not_hide_committed_bytes(self):
        # Index and manifest agree on a size one byte too large.
        for path in (self.LAYOUT, f"{PNR}/run/copy.gds"):
            with self.subTest(path):
                self.setUp()
                self.write(self.LAYOUT, b"earlier revision, still tracked\n")
                self.write(path, BODY)
                self.write_index(size=len(BODY) + 1)
                self.commit_manifest([entry(name=self.LAYOUT, size=len(BODY) + 1)])
                rc, out = self.run_check()
                self.assertEqual(rc, 1, out)
                self.assertIn(f"also committed at {path!r}", out)

    def test_tracked_path_needs_the_exact_listed_manifest_and_digest(self):
        for kwargs in ({"sha256": "0" * 64}, {"size": 1},
                       {"manifest": "manifests/artifacts/o.manifest.json"},
                       {"source": "tracked", "manifest": None}):
            with self.subTest(kwargs):
                self.setUp()
                self.write(self.LAYOUT, b"earlier revision, still tracked\n")
                self.write_index(**kwargs)
                self.assert_rejected(self.LAYOUT)

    def test_no_other_index_file_grants_an_exception(self):
        self.write(self.LAYOUT, b"earlier revision, still tracked\n")
        self.write_index(rel=f"{PNR}/other.layout-revisions.json")
        self.assert_rejected(self.LAYOUT)

    def test_index_cannot_except_a_file_that_is_not_the_layout(self):
        name = "sim/x/out.csv"
        for rel in (self.INDEX, "sim/x/any.layout-revisions.json"):
            with self.subTest(rel):
                self.setUp()
                self.write(name, b"tracked evidence\n")
                self.write_index(rel=rel, path=name)
                self.assert_rejected(name)

    def test_index_with_any_defect_grants_nothing(self):
        def second_defective(doc):
            doc["revisions"].append({"id": "r3", "inputs": {}})
        for change in (second_defective, lambda d: d.pop("schema_version"),
                       lambda d: d.update(selected="r9"),
                       lambda d: d["revisions"][0]["inputs"].pop("def"),
                       lambda d: d["revisions"][0]["inputs"]["verilog"].update(size=None)):
            self.setUp()
            self.write(self.LAYOUT, b"earlier revision, still tracked\n")
            self.write_index(change=change)
            self.assert_rejected(self.LAYOUT, f"FAIL {self.INDEX}")
        self.setUp()
        self.write(self.LAYOUT, b"earlier revision, still tracked\n")
        self.write(self.INDEX, "{not json")
        self.assert_rejected(self.LAYOUT, f"FAIL {self.INDEX}")


if __name__ == "__main__":
    unittest.main()
