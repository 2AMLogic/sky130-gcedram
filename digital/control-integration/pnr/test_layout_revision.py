#!/usr/bin/env python3
"""Fixtures for the gc_ctrl_top layout revision selection (issue #642).

Each fixture is a throwaway git repo holding a small routed "layout" and the
records that bind it, in the shapes the real ones have. The stored cases use
two revisions with different digests and a stand-in `klt` that answers
`artifact verify` and `artifact get` from a local directory. The block pins,
item 2 envelope and grade are this repository's own, with the digests
replaced, so the checks see the full citation structure. The stand-in
exercises the selection, custody and replay logic only: nothing here shows
that the fleet artifact store holds any object. `CommittedRecord` runs the
same checks on this repository's own files.

Stdlib only; needs `git`.
Run: python3 -I digital/control-integration/pnr/test_layout_revision.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import layout_revision as LR  # noqa: E402

TOOL = HERE / "layout_revision.py"
AUDIT = HERE / "check_pnr_report.py"
REGENERATE = HERE / "regenerate_pnr.py"
MANIFEST_CHECKER = REPO / "scripts" / "check_artifact_manifests.py"
RUN = f"{LR.PNR}/run"
PATHS, SPEC = LR.PATHS, LR.ERC_SPEC
REPLAY = f"{LR.PNR}/replay_selected_revision.sh"
GIT_ENV = {
    **{k: v for k, v in os.environ.items()
       if not k.startswith("GIT_") and k != "KLT_ARTIFACT_BROKER"},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}
# Bytes of the three revisions. R1 is the one git tracks; R2 and R3 are stored.
BYTES = {
    rev: {"gds": f"{rev} routed stream\n".encode() * 3,
          "def": f"{rev} routed def\n".encode() * 2}
    for rev in ("r1", "r2", "r3")
}
VERILOG = b"module gc_ctrl_top; endmodule\n"
for _rev in BYTES:
    BYTES[_rev]["verilog"] = VERILOG
REAL_GDS = LR.selected_revision(LR.load_index(REPO))["inputs"]["gds"]["sha256"]

# Stand-in for `klt artifact verify|get`: the "store" is a directory of files
# named by sha256. FAKE_KLT_MODE simulates broker and client failures.
FAKE_KLT = r'''#!/usr/bin/env python3
import hashlib, json, os, sys
argv = sys.argv[1:]
if argv == ["--version"]:
    print("klt 0.9.2"); sys.exit(0)
store, mode = os.environ["FAKE_KLT_STORE"], os.environ.get("FAKE_KLT_MODE", "ok")
with open(os.path.join(store, "calls.log"), "a") as log:
    log.write(json.dumps(argv) + "\n")
def refuse(code):
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": " ".join(argv[:2]), "code": code, "message": code}}) + "\n")
    sys.exit(1)
if argv[:1] == ["place-and-route"]:
    from pathlib import Path
    Path("run").mkdir()
    Path("run/gc_ctrl_top.gds").write_bytes(Path(os.environ["FAKE_ROUTE"]).read_bytes())
    if "SWITCH_INDEX" in os.environ:
        path = Path(os.environ["SWITCH_INDEX"])
        index = json.loads(path.read_text())
        index["selected"] = "r1"
        path.write_text(json.dumps(index))
    sys.exit(0)
if argv[0] in ("drc", "lvs", "erc"):
    sys.exit(3 if mode == "stale-" + argv[0] else 0)
if argv[:2] == ["signoff", "--attest"]:  # re-run the inventoried commands, as klt does
    import subprocess
    inventory = json.load(open(argv[argv.index("--inventory") + 1]))
    sys.exit(max([subprocess.run(c["argv"]).returncode for c in inventory["checks"]] or [0]))
if argv[:2] == ["signoff", "--manifest"]:
    print(open("block-manifest.signoff.json").read()); sys.exit(3)
if argv[:1] != ["artifact"] or not os.environ.get("KLT_ARTIFACT_BROKER"):
    refuse("no_broker")
if mode == "unreachable":
    refuse("broker_unreachable")
def stored(sha):
    path = os.path.join(store, sha)
    return open(path, "rb").read() if os.path.exists(path) else None
if argv[1] == "verify":
    entries = []
    for e in json.load(open(argv[2]))["entries"]:
        data = stored(e["sha256"])
        status = ("missing" if data is None else
                  "hash_mismatch" if hashlib.sha256(data).hexdigest() != e["sha256"] else "ok")
        entries.append({"sha256": e["sha256"], "name": e["name"], "size": e["size"],
                        "status": status})
    failed = sum(e["status"] != "ok" for e in entries)
    report = {"schema_version": 1, "manifest": argv[2],
              "status": "failed" if failed else "ok", "entry_count": len(entries),
              "failed_count": failed, "entries": entries}
    if "--local" in argv or mode == "local-report":
        report["mode"] = "local"
    print(json.dumps(report))
    sys.exit(3 if failed else 0)
if argv[1] == "get":
    manifest, name = argv[2].split("#", 1)
    entry = next(e for e in json.load(open(manifest))["entries"] if e["name"] == name)
    data = stored(entry["sha256"])
    if data is None:
        refuse("broker_refused")
    if mode != "unchecked-client" and hashlib.sha256(data).hexdigest() != entry["sha256"]:
        refuse("hash_mismatch")
    out = argv[argv.index("-o") + 1]
    if not os.path.isdir(os.path.dirname(out)):  # klt 0.9.2 does not create it
        raise FileNotFoundError(out)
    open(out, "wb").write(data)
    print(json.dumps({"schema_version": 1, "status": "verified", "sha256": entry["sha256"],
                      "size": len(data), "name": name, "output": out}))
    sys.exit(0)
refuse("unsupported")
'''


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Fixture(unittest.TestCase):
    """A repo whose tracked layout is r1 and whose records bind `self.bound`."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        self.store = root / "store"
        self.store.mkdir()
        self.bin = root / "bin"
        self.bin.mkdir()
        fake = self.bin / "klt"
        fake.write_text(FAKE_KLT)
        fake.chmod(0o755)
        self.env = {**GIT_ENV, "PATH": f"{self.bin}{os.pathsep}{GIT_ENV['PATH']}",
                    "FAKE_KLT_STORE": str(self.store)}
        self.broker = {**self.env, "KLT_ARTIFACT_BROKER": "http://broker.invalid"}
        self.git("init", "-q")
        for role in LR.ROLES:
            self.write(PATHS[role], BYTES["r1"][role])
        self.write(LR.INVENTORY, (REPO / LR.INVENTORY).read_bytes())
        self.write(SPEC, b'{"nets": []}\n')
        self.revisions = [self.revision("r1")]
        self.select("r1")

    # --- fixture plumbing ---------------------------------------------------
    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, env=GIT_ENV,
                              capture_output=True, text=True).stdout

    def write(self, rel, data):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    def write_json(self, rel, doc):
        self.write(rel, json.dumps(doc, indent=1) + "\n")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "fixture")

    def revision(self, rev, stored=("gds", "def")):
        """Index entry for `rev`: r1 is tracked, others have `stored` roles stored."""
        inputs = {}
        for role in LR.ROLES:
            data, held = BYTES[rev][role], rev != "r1" and role in stored
            inputs[role] = {"path": PATHS[role], "sha256": sha(data), "size": len(data),
                            "source": "stored" if held else "tracked"}
            if held:
                inputs[role]["manifest"] = f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-{rev}.manifest.json"
        return {"id": rev, "inputs": inputs}

    def store_revision(self, rev, stored=("gds", "def")):
        """Commit the manifest and summary of a stored revision; fill the fake store."""
        entries = []
        for role in stored:
            data = BYTES[rev][role]
            entries.append({
                "sha256": sha(data), "size": len(data), "kind": "evidence",
                "producer": {"tool": "klt", "version": "0", "loom.repo": "o/r", "commit": None},
                "uri": f"artifact:evidence/o__r/{sha(data)[:2]}/{sha(data)}",
                "name": PATHS[role], "media_type": "application/octet-stream"})
            (self.store / sha(data)).write_bytes(data)
        stem = f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-{rev}"
        self.write_json(stem + ".manifest.json", {"schema_version": 1, "entries": entries})
        self.write(stem + ".summary.md",
                   "".join(f"| `{e['name']}` | {e['size']} | `{e['sha256']}` |\n" for e in entries))
        self.revisions.append(self.revision(rev, stored))

    def select(self, rev, bind=True):
        """Point the index at `rev` and, with `bind`, rewrite every record to match."""
        self.write_json(LR.INDEX, {"schema_version": 1, "kind": "layout-revision-index",
                                   "design": "gc_ctrl_top", "selected": rev,
                                   "revisions": self.revisions})
        if bind:
            self.bind(sha(BYTES[rev]["gds"]))
        self.commit()

    def bind(self, digest):
        pin = "sha256:" + digest
        gds = {"path": PATHS["gds"], "scope": "repo"}
        routed_def = {"path": PATHS["def"], "scope": "repo"}
        self.write_json(LR.PNR_REPORT, {
            "status": "ok", "stage_reached": "route", "route_drc_violation_count": 0,
            "antenna_violation_count": 0,
            "power": {"pdn": True, "global_connect": True, "tapcell_master": "tap",
                      "tapless": False, "placed": {"status": "complete", "tapcells": 4,
                                                  "def_path": routed_def}},
            "provenance": {"input": {"content_hash": self.netlist_pin()}},
            "gds_path": gds, "def_path": routed_def,
            "verilog_path": {"path": PATHS["verilog"], "scope": "repo"}})
        self.write_json(LR.DRC_REPORT, {"file": gds,
                                        "provenance": {"input": {"content_hash": pin}}})
        sources = json.loads((REPO / LR.LVS_REPORT).read_text())["provenance"]["pin_order_sources"]
        self.write_json(LR.LVS_REPORT, {
            "layout": gds, "reference": {"path": PATHS["verilog"], "scope": "repo"},
            "def_pins": "run/gc_ctrl_top.def",
            "environment": {"layout_sha256": digest, "reference_sha256": sha(VERILOG)},
            "provenance": {"input": {"content_hash": pin}, "pin_order_sources": sources}})
        spec_hash = "sha256:" + sha((self.repo / SPEC).read_bytes())
        self.write_json(LR.ERC_REPORT, {"file": gds, "spec": SPEC, "provenance": {
            "input": {"content_hash": pin}, "spec": {"content_hash": spec_hash}}})
        for rel in (LR.ENVELOPE, LR.BLOCK_MANIFEST, LR.SIGNOFF_RECORD):
            self.write(rel, (REPO / rel).read_text().replace(REAL_GDS, digest))

    @staticmethod
    def netlist_pin():
        parts = json.loads((REPO / LR.BLOCK_MANIFEST).read_text())["evidence"]["11.digital"]
        return next(c["content_hash"] for c in parts if c["file"] == LR.PNR_REPORT)

    def edit_json(self, rel, change):
        doc = json.loads((self.repo / rel).read_text())
        change(doc)
        self.write_json(rel, doc)
        self.commit()

    def run_tool(self, script, *args, env=None):
        # layout_revision.py takes --repo after its subcommand; `exec` passes
        # everything after `--` to the reader untouched.
        head = args[:1] if script == TOOL else ()
        proc = subprocess.run([sys.executable, "-I", str(script), *head, "--repo",
                               str(self.repo), *args[len(head):]],
                              capture_output=True, text=True, env=env or self.env)
        return proc.returncode, proc.stdout + proc.stderr

    def check(self, env=None):
        return self.run_tool(TOOL, "check", env=env)

    def audit(self, *args, env=None):
        return self.run_tool(AUDIT, *args, env=env)

    def manifests(self):
        proc = subprocess.run([sys.executable, "-I", str(MANIFEST_CHECKER), "check",
                               "--repo", str(self.repo)], capture_output=True, text=True,
                              env=GIT_ENV)
        return proc.returncode, proc.stdout

    def calls(self):
        log = self.store / "calls.log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def assert_all_pass(self):
        for name, (rc, out) in (("check", self.check()), ("audit", self.audit("--offline")),
                                ("manifests", self.manifests())):
            self.assertEqual(rc, 0, f"{name}:\n{out}")

    def assert_all_fail(self, needle):
        """Selection check and P&R audit both fail, and neither names a pass for the GDS."""
        for rc, out in (self.check(), self.audit("--offline")):
            self.assertEqual(rc, 1, out)
            self.assertIn(needle, out)
            self.assertNotIn("PASS gds_path", out)
            self.assertNotIn("check: consistent", out)


class RevisionSelection(Fixture):
    def test_tracked_revision_passes(self):
        self.assert_all_pass()
        self.assertIn("PASS gds_path committed", self.audit()[1])

    def test_stale_tracked_bytes_fail_the_audit(self):
        self.write(PATHS["gds"], b"unrelated bytes\n")
        self.commit()
        self.assert_all_fail(f"holds sha256 {sha(b'unrelated bytes' + bytes([10]))}")

    def test_untracked_file_at_the_path_is_not_a_tracked_layout(self):
        self.git("rm", "-q", "--cached", PATHS["gds"])
        self.git("commit", "-q", "-m", "untrack the GDS, leave the file")
        self.assertTrue((self.repo / PATHS["gds"]).is_file())
        self.assert_all_fail("not a tracked file")

    def test_stored_revision_passes_with_the_old_gds_still_tracked(self):
        self.store_revision("r2")
        self.select("r2")
        self.assertEqual((self.repo / PATHS["gds"]).read_bytes(), BYTES["r1"]["gds"])
        self.assert_all_pass()

    def test_stored_revision_passes_with_no_local_copy(self):
        self.store_revision("r2")
        self.git("rm", "-q", PATHS["gds"], PATHS["def"])
        self.select("r2")
        self.assertFalse((self.repo / PATHS["gds"]).exists())
        self.assert_all_pass()

    def test_two_stored_revisions_select_by_digest(self):
        self.store_revision("r2")
        self.store_revision("r3")
        self.assertNotEqual(sha(BYTES["r2"]["gds"]), sha(BYTES["r3"]["gds"]))
        for rev in ("r2", "r3", "r2"):
            self.select(rev)
            self.assert_all_pass()
            self.assertIn(f"selected {rev} gds: {PATHS['gds']} sha256 {sha(BYTES[rev]['gds'])}",
                          self.check()[1])

    def test_selecting_the_other_revision_without_rebinding_fails(self):
        self.store_revision("r2")
        self.store_revision("r3")
        self.select("r2")
        self.select("r3", bind=False)
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        for rel in (LR.DRC_REPORT, LR.LVS_REPORT, LR.ERC_REPORT, LR.ENVELOPE,
                    LR.BLOCK_MANIFEST, LR.SIGNOFF_RECORD):
            self.assertIn(f"FAIL {rel}", out)

    def test_missing_manifest_fails(self):
        self.store_revision("r2")
        (self.repo / f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json").unlink()
        self.select("r2")
        self.assert_all_fail("missing or invalid manifest")

    def test_missing_entry_fails(self):
        self.store_revision("r2")
        self.select("r2")
        self.edit_json(f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json",
                       lambda m: m["entries"].pop(0))
        self.assert_all_fail(f"missing entry named '{PATHS['gds']}'")

    def test_ambiguous_entry_fails(self):
        self.store_revision("r2")
        self.select("r2")

        def duplicate(manifest):
            other = dict(manifest["entries"][0], sha256=sha(BYTES["r3"]["gds"]))
            manifest["entries"].append(other)
        self.edit_json(f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json", duplicate)
        self.assert_all_fail("ambiguous, 2 entries")

    def test_ambiguous_or_unknown_selection_fails(self):
        self.store_revision("r2")
        self.revisions.append(self.revision("r2"))
        self.select("r2", bind=False)
        self.assert_all_fail("listed more than once (ambiguous)")
        self.revisions.pop()
        self.select("r9", bind=False)
        self.assert_all_fail("must name exactly one listed revision")

    def test_wrong_digest_fails_without_falling_back_to_the_old_file(self):
        # The index asks the store for the digest of the old tracked GDS. The
        # manifest holds another one, so the old file must not satisfy it.
        self.store_revision("r2")
        self.revisions[-1]["inputs"]["gds"].update(
            sha256=sha(BYTES["r1"]["gds"]), size=len(BYTES["r1"]["gds"]))
        self.select("r2", bind=False)
        self.bind(sha(BYTES["r1"]["gds"]))
        self.commit()
        self.assert_all_fail("wrong digest")

    def test_wrong_size_uri_media_type_and_summary_fail(self):
        manifest = f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json"
        self.store_revision("r2")
        self.select("r2")
        pristine = (self.repo / manifest).read_text()
        for change, needle in (
            (lambda m: m["entries"][0].update(size=1), "wrong size"),
            (lambda m: m["entries"][0].update(uri="https://example.invalid/x"), "`artifact:` URI"),
            (lambda m: m["entries"][0].update(uri=m["entries"][1]["uri"]), "URI key does not end"),
            (lambda m: m["entries"][0].pop("media_type"), "no `media_type`"),
        ):
            self.edit_json(manifest, change)
            self.assert_all_fail(needle)
            self.write(manifest, pristine)
        self.git("rm", "-q", f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.summary.md")
        self.commit()
        self.assert_all_fail("summary.md: missing")

    def test_earlier_stored_manifest_must_stay_intact(self):
        self.store_revision("r2")
        self.store_revision("r3")
        self.select("r3")
        self.edit_json(f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json",
                       lambda m: m["entries"].pop(0))
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        self.assertIn("earlier revision r2", out)

    def test_unfetchable_manifest_fails_all_offline_checks_with_old_layout_tracked(self):
        self.store_revision("r2")
        self.select("r2")
        manifest = self.revisions[-1]["inputs"]["gds"]["manifest"]
        pristine = (self.repo / manifest).read_text()
        for needle, change in (
            ("artifact:", lambda e: e.update(uri=e["uri"].replace("artifact:", "artifact://"))),
            ("artifact:", lambda e: e.update(uri=e["uri"].replace("o__r", "o r"))),
            ("owner/repo", lambda e: e.update(uri=e["uri"].replace("o__r", "..__r"))),
            ("producer", lambda e: e.pop("producer")),
            ("producer", lambda e: e["producer"].pop("commit")),
            ("producer", lambda e: e["producer"].update(tool="")),
            ("kind", lambda e: e.pop("kind")),
            ("kind", lambda e: e.update(kind="pdk")),
            ("unknown", lambda e: e.update(unknown=0)),
            ("media_type", lambda e: e.pop("media_type")),
        ):
            with self.subTest(needle):
                self.write(manifest, pristine)
                self.edit_json(manifest, lambda m: change(m["entries"][0]))
                self.assert_all_fail(needle)
                rc, out = self.manifests()
                self.assertEqual(rc, 1, out)
                self.assertIn(needle, out)
        self.assertEqual(self.calls(), [])

    def test_unusable_sibling_entry_or_schema_invalidates_the_whole_manifest(self):
        self.store_revision("r2")
        self.select("r2")
        manifest = self.revisions[-1]["inputs"]["gds"]["manifest"]
        self.edit_json(manifest, lambda m: m["entries"].append({"name": "other"}))
        self.assert_all_fail("entries[2]")
        self.edit_json(manifest, lambda m: (m["entries"].pop(), m.update(schema_version=2)))
        self.assert_all_fail("schema_version")

    def test_placed_power_requires_the_selected_repo_def(self):
        self.store_revision("r2")
        self.select("r2")
        pristine = (self.repo / LR.PNR_REPORT).read_text()
        for change in (lambda p: p.pop("def_path"),
                       lambda p: p["def_path"].update(scope="external"),
                       lambda p: p["def_path"].update(path="old.def")):
            self.edit_json(LR.PNR_REPORT, lambda r: change(r["power"]["placed"]))
            for rc, out in (self.check(), self.audit("--offline"), self.audit(env=self.broker)):
                self.assertEqual(rc, 1, out)
                self.assertIn("power.placed.def_path", out)
            self.write(LR.PNR_REPORT, pristine)

    def test_route_power_def_and_verilog_checks_are_preserved(self):
        self.store_revision("r2")
        self.select("r2")
        pristine = (self.repo / LR.PNR_REPORT).read_text()
        for change, needle in (
            (lambda r: r.update(route_drc_violation_count=1), "FAIL route_drc_violation_count 0"),
            (lambda r: r.update(antenna_violation_count=2), "FAIL antenna_violation_count 0"),
            (lambda r: r.update(stage_reached="place"), "FAIL stage_reached route"),
            (lambda r: r["power"].update(pdn=False), "FAIL pdn"),
            (lambda r: r["power"].update(tapless=True), "FAIL tapcell master named"),
            (lambda r: r["power"]["placed"].update(status="partial"),
             "FAIL placed power audit complete"),
            (lambda r: r["def_path"].update(path="elsewhere.def"), "FAIL def_path"),
            (lambda r: r["verilog_path"].update(scope="absolute"), "FAIL verilog_path"),
        ):
            self.edit_json(LR.PNR_REPORT, change)
            rc, out = self.audit("--offline")
            self.assertEqual(rc, 1, out)
            self.assertIn(needle, out)
            self.write(LR.PNR_REPORT, pristine)
        self.write(PATHS["verilog"], VERILOG + b"// edited\n")
        self.commit()
        rc, out = self.audit("--offline")
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL verilog_path committed", out)

    def test_manifest_checker_still_rejects_committed_stored_bytes(self):
        self.store_revision("r2")
        self.select("r2")
        self.write(PATHS["gds"], BYTES["r2"]["gds"])  # the stored bytes, committed in place
        self.commit()
        rc, out = self.manifests()
        self.assertEqual(rc, 1, out)
        self.assertIn("tracked path", out)
        self.assertIn("also committed", out)
        self.write(PATHS["gds"], BYTES["r1"]["gds"])
        self.write("elsewhere/copy.gds", BYTES["r2"]["gds"])  # ... or under another name
        self.commit()
        rc, out = self.manifests()
        self.assertEqual(rc, 1, out)
        self.assertIn("also committed at 'elsewhere/copy.gds'", out)

    def test_manifest_checker_rejects_a_tracked_path_the_index_does_not_list(self):
        self.store_revision("r2")  # committed, but the index still selects r1 ...
        self.revisions.pop()       # ... and does not list r2 at all
        self.select("r1")
        rc, out = self.manifests()
        self.assertEqual(rc, 1, out)
        self.assertIn("is a tracked path", out)


class Custody(Fixture):
    def setUp(self):
        super().setUp()
        self.store_revision("r2")
        self.select("r2")

    def custody(self, env=None):
        return self.run_tool(TOOL, "custody", env=env or self.broker)

    def test_broker_ok_for_exact_name_and_digest_establishes_custody(self):
        rc, out = self.custody()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"PASS custody {PATHS['gds']} sha256 {sha(BYTES['r2']['gds'])}", out)
        rc, out = self.audit(env=self.broker)
        self.assertEqual(rc, 0, out)
        self.assertIn("PASS gds_path committed (stored, broker-verified)", out)
        verify = [c for c in self.calls() if c[:2] == ["artifact", "verify"]]
        self.assertTrue(verify)
        self.assertFalse([c for c in verify if "--local" in c], "custody must not verify locally")

    def test_without_custody_a_stored_output_is_never_reported_committed(self):
        for rc, out in (self.check(), self.audit("--offline")):
            self.assertEqual(rc, 0, out)
            self.assertIn("custody", out)
            self.assertNotIn("committed (stored", out)
            self.assertNotIn("gds_path committed", out)
        self.assertIn("PASS gds_path selected (stored; custody not verified by this run)",
                      self.audit("--offline")[1])
        self.assertEqual(self.calls(), [], "the broker-free checks must not call klt")

    def test_no_broker_configured_fails(self):
        for rc, out in (self.custody(env=self.env), self.audit(env=self.env)):
            self.assertEqual(rc, 1, out)
            self.assertIn("$KLT_ARTIFACT_BROKER is unset", out)

    def test_unreachable_broker_fails(self):
        env = {**self.broker, "FAKE_KLT_MODE": "unreachable"}
        for rc, out in (self.custody(env=env), self.audit(env=env)):
            self.assertEqual(rc, 1, out)
            self.assertIn("broker_unreachable", out)

    def test_missing_object_fails(self):
        (self.store / sha(BYTES["r2"]["gds"])).unlink()
        rc, out = self.custody()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"{PATHS['gds']} ({sha(BYTES['r2']['gds'])}) is 'missing'", out)
        self.assertNotIn(f"{PATHS['def']} (", out, "the DEF is in the store")
        rc, out = self.audit(env=self.broker)
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL gds_path committed (stored, broker-verified)", out)

    def test_digest_mismatch_fails(self):
        (self.store / sha(BYTES["r2"]["gds"])).write_bytes(b"not the routed stream\n")
        rc, out = self.custody()
        self.assertEqual(rc, 1, out)
        self.assertIn("is 'hash_mismatch'", out)

    def test_ok_for_another_digest_under_the_same_name_is_not_custody(self):
        # The store answers `ok`, but for a manifest whose entry is r3's digest.
        self.edit_json(f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json",
                       lambda m: m["entries"][0].update(sha256=sha(BYTES["r3"]["gds"])))
        (self.store / sha(BYTES["r3"]["gds"])).write_bytes(BYTES["r3"]["gds"])
        revision = LR.selected_revision(LR.load_index(self.repo))
        os.environ.update(self.broker)
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in
                                 ("KLT_ARTIFACT_BROKER", "FAKE_KLT_STORE")])
        errs = LR.custody_errors(self.repo, revision, str(self.bin / "klt"))
        self.assertTrue(any("0 matching entries" in e for e in errs), errs)

    def test_local_verify_report_is_not_custody(self):
        # What `klt artifact verify --local` reports when the bytes sit in the checkout.
        env = {**self.broker, "FAKE_KLT_MODE": "local-report"}
        for rc, out in (self.custody(env=env), self.audit(env=env)):
            self.assertEqual(rc, 1, out)
            self.assertIn("mode 'local', not a broker-backed verification", out)

    def test_the_item_2_declared_check_requires_custody(self):
        # The command klt re-runs for T1 item 2 is the audit without --offline.
        argvs = [c["argv"] for c in json.loads((REPO / LR.INVENTORY).read_text())["checks"]]
        self.assertEqual(argvs, [["python3", "-I", f"{LR.PNR}/check_pnr_report.py"]])

    def test_schema_summary_public_copy_and_regeneration_are_not_custody(self):
        # Valid manifest and summary, the bytes at hand (as a release asset
        # would provide them) and a matching regeneration: all pass, and the
        # object is absent from the store, so custody still fails.
        for digest in (sha(BYTES["r2"]["gds"]), sha(BYTES["r2"]["def"])):
            (self.store / digest).unlink()
        public = self.repo.parent / "release-asset.gds"
        public.write_bytes(BYTES["r2"]["gds"])
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.manifests()[0], 0)
        rc, out = self.run_tool(REGENERATE, "--compare", str(public))
        self.assertEqual(rc, 0, out)
        rc, out = self.custody()
        self.assertEqual(rc, 1, out)
        self.assertIn("is 'missing'", out)


class Reproducibility(Fixture):
    def regenerate(self, data):
        fresh = self.repo.parent / "regenerated.gds"
        fresh.write_bytes(data)
        return self.run_tool(REGENERATE, "--compare", str(fresh))  # self.env: no broker

    def test_tracked_layout_compares_with_the_checked_in_stream(self):
        rc, out = self.regenerate(BYTES["r1"]["gds"])
        self.assertEqual(rc, 0, out)
        self.assertIn("matches the committed stream", out)
        rc, out = self.regenerate(BYTES["r1"]["gds"] + b"x")
        self.assertEqual(rc, 1, out)
        self.assertIn("GDS SHA-256 mismatch", out)

    def test_stored_layout_compares_with_the_selected_entry(self):
        self.store_revision("r2")
        self.select("r2")
        rc, out = self.regenerate(BYTES["r2"]["gds"])
        self.assertEqual(rc, 0, out)
        self.assertIn("matches the selected entry of", out)
        rc, out = self.regenerate(BYTES["r2"]["gds"] + b"x")
        self.assertEqual(rc, 1, out)
        # The old GDS is still checked in at that path; reproducing it is a mismatch.
        rc, out = self.regenerate(BYTES["r1"]["gds"])
        self.assertEqual(rc, 1, out)
        self.assertIn(f"selected entry of {LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json "
                      f"{sha(BYTES['r2']['gds'])}", out)
        self.assertEqual(self.calls(), [], "regeneration must not need the broker")

    def test_unresolved_selection_fails_before_comparing(self):
        self.store_revision("r2")
        self.select("r2")
        self.edit_json(f"{LR.MANIFEST_DIR}/gc_ctrl_top-pnr-r2.manifest.json",
                       lambda m: m["entries"].pop(0))
        rc, out = self.regenerate(BYTES["r1"]["gds"])
        self.assertEqual(rc, 1, out)
        self.assertIn("missing entry named", out)

    def test_route_compares_to_preflight_revision_and_rejects_a_mid_run_switch(self):
        self.store_revision("r2")
        output = self.repo.parent / "route.gds"
        # Retained P&R scratch directories live inside the disposable fixture.
        env = {**self.env, "TMPDIR": str(self.repo.parent), "FAKE_ROUTE": str(output)}
        for produced, switch, result in (("r2", False, 0), ("r1", False, 1),
                                         ("r1", True, 1), ("r2", True, 1)):
            with self.subTest(produced=produced, switch=switch):
                self.select("r2")
                output.write_bytes(BYTES[produced]["gds"])
                changes = {"SWITCH_INDEX": str(self.repo / LR.INDEX)} if switch else {}
                rc, out = self.run_tool(REGENERATE, env={**env, **changes})
                self.assertEqual(rc, result, out)
                if switch:
                    self.assertIn("selection changed", out)
                elif result:
                    self.assertIn("GDS SHA-256 mismatch", out)
        self.assertEqual([c[0] for c in self.calls()], ["place-and-route"] * 4)


class Signoff(Fixture):
    """Hosted (no broker) disagreement checks and the store-connected replay."""

    READ = [sys.executable, "-I", "-c",
            "import hashlib,sys;"
            "print(*[hashlib.sha256(open(p,'rb').read()).hexdigest() for p in sys.argv[1:]])",
            "run/gc_ctrl_top.gds", "run/gc_ctrl_top.def"]

    def exec_reader(self, env, *extra):
        return self.run_tool(TOOL, "exec", "--cwd", LR.PNR, *extra, "--", *self.READ, env=env)

    def stored(self):
        self.store_revision("r2")
        self.select("r2")

    def test_each_disagreeing_record_is_detected_without_the_broker(self):
        self.stored()
        other = "sha256:" + sha(BYTES["r3"]["gds"])

        def row(doc, item_id):
            return next(i for i in doc["items"]
                        if i["partition"] == "digital" and i["id"] == item_id)

        def part(doc, rel):
            return next(p for p in row(doc, 11)["citation"]["parts"] if p["file"] == rel)

        def pin(doc, rel):
            return next(c for c in doc["evidence"]["11.digital"] if c["file"] == rel)

        def binding(doc):
            return row(doc, 2)["citation"]["artifact_binding"]

        cases = (
            (LR.DRC_REPORT, lambda d: d["provenance"]["input"].update(content_hash=other)),
            (LR.DRC_REPORT, lambda d: d["file"].update(path="other.gds")),
            (LR.LVS_REPORT, lambda d: d["environment"].update(layout_sha256=other[7:])),
            (LR.LVS_REPORT, lambda d: d["environment"].update(reference_sha256=other[7:])),
            (LR.LVS_REPORT, lambda d: d["provenance"]["input"].update(content_hash=other)),
            (LR.LVS_REPORT, lambda d: d.update(def_pins="run/other.def")),
            (LR.ERC_REPORT, lambda d: d["provenance"]["input"].update(content_hash=other)),
            (LR.ERC_REPORT, lambda d: d["provenance"]["spec"].update(content_hash=other)),
            (LR.ERC_REPORT, lambda d: (d.pop("spec"), d["provenance"].pop("spec"))),
            (LR.PNR_REPORT, lambda d: d["provenance"]["input"].update(content_hash=None)),
            (LR.ENVELOPE, lambda d: d["provenance"]["input"].update(content_hash=other)),
            (LR.ENVELOPE, lambda d: d["attestation"]["checks"][0].update(content_hash=other)),
            (LR.ENVELOPE, lambda d: d["attestation"]["checks"][3].update(passed=False)),
            (LR.ENVELOPE, lambda d: d["attestation"]["inventory"].update(content_hash=other)),
            (LR.ENVELOPE, lambda d: d["provenance"]["regeneration"].update(regenerated_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: d["evidence"]["2.digital"].update(content_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: d["evidence"]["3.digital"].update(content_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: d["evidence"]["4.digital"].update(content_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: pin(d, LR.ERC_REPORT).update(content_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: pin(d, LR.PNR_REPORT).update(content_hash=other)),
            (LR.BLOCK_MANIFEST, lambda d: d["evidence"]["11.digital"].pop()),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 2).update(status="unmet")),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 2)["citation"].update(content_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: binding(d).update(content_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: binding(d)["path"].update(path="other.gds")),
            (LR.SIGNOFF_RECORD, lambda d: binding(d)["regeneration"].update(regenerated_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 2)["citation"].pop("artifact_binding")),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 3)["citation"].update(input_verified=None)),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 11)["citation"].update(content_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: row(d, 11)["citation"].update(file="other.json")),
            (LR.SIGNOFF_RECORD, lambda d: part(d, LR.LVS_REPORT).update(content_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: part(d, LR.PNR_REPORT).update(content_hash=other)),
            (LR.SIGNOFF_RECORD, lambda d: d["items"].remove(row(d, 4))),
        )
        for rel, change in cases:
            pristine = (self.repo / rel).read_text()
            self.edit_json(rel, change)
            rc, out = self.check()
            self.assertEqual(rc, 1, f"{rel} edit was not detected:\n{out}")
            self.assertIn(f"FAIL {rel}", out)
            self.write(rel, pristine)
            self.commit()
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.calls(), [])

    def test_edited_supply_spec_is_detected(self):
        self.write(SPEC, b'{"nets": ["VDD"]}\n')
        self.commit()
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        self.assertIn("supply spec", out)

    def test_github_output_names_where_the_bytes_are(self):
        out_file = self.repo.parent / "gh-output"
        self.assertEqual(self.run_tool(TOOL, "check", "--github-output", str(out_file))[0], 0)
        self.stored()
        self.assertEqual(self.run_tool(TOOL, "check", "--github-output", str(out_file))[0], 0)
        self.assertEqual(out_file.read_text(), "gds=checkout\ndef=checkout\nverilog=checkout\n"
                                               "gds=store\ndef=store\nverilog=checkout\n")

    def regrade(self, change=lambda doc: None, *args):
        """`grade` on the committed record as klt would regrade it after `change`."""
        doc = json.loads((self.repo / LR.SIGNOFF_RECORD).read_text())
        change(doc)
        fresh = self.repo.parent / "signoff.ci.json"
        fresh.write_text(json.dumps(doc))
        return self.run_tool(TOOL, "grade", *args, str(fresh))

    @staticmethod
    def without_the_gds(doc, absent=False):
        """What klt 0.9.2 reports with other bytes or no file at the GDS path."""
        for item in doc["items"]:
            citation = item["citation"] or {}
            if (item["partition"], item["id"]) == ("digital", 2):
                reason = "unverifiable_provenance" if absent else "stale_evidence"
                item.update(status="unmet", reason=reason, citation=None)
            elif item["partition"] == "digital" and item["id"] in (3, 4, 11):
                for part in [citation, *citation.get("parts", [])]:
                    if part["file"] != LR.PNR_REPORT:
                        part["input_verified"] = None if absent else False
        doc["t1_met_count"] -= 1

    def test_hosted_grade_allows_for_the_stored_gds_and_nothing_else(self):
        self.stored()
        self.assertEqual(self.regrade()[0], 0)
        rc, out = self.regrade(self.without_the_gds, "--hosted")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.regrade(self.without_the_gds)[0], 1, "a replay must match exactly")

        def item(doc, partition, item_id):
            return next(i for i in doc["items"]
                        if (i["partition"], i["id"]) == (partition, item_id))

        def lose(doc, partition, item_id):
            item(doc, partition, item_id).update(status="unmet", reason="stale_evidence",
                                                 citation=None)
            doc["t1_met_count"] -= 1

        for name, change in (
            ("another digital row", lambda d: lose(d, "digital", 11)),
            ("an analog row", lambda d: lose(d, "analog", 3)),
            ("row 2 for another reason", lambda d: item(d, "digital", 2).update(
                reason="wrong_kind")),
            ("the checklist", lambda d: d.update(source_doc_content_hash="sha256:0")),
            ("row text", lambda d: item(d, "digital", 2).update(text="other")),
            ("unexpected detail", lambda d: item(d, "digital", 2).update(detail={"error": 1})),
            ("unexpected citation", lambda d: item(d, "digital", 2).update(citation={})),
            ("inconsistent flag", lambda d: item(d, "digital", 3)["citation"].update(
                input_verified=None)),
            ("wrong total", lambda d: d.update(t1_met_count=0)),
            ("a pin", lambda d: item(d, "digital", 3)["citation"].update(content_hash="sha256:0")),
        ):
            with self.subTest(name):
                rc, out = self.regrade(lambda d: (self.without_the_gds(d), change(d)), "--hosted")
                self.assertEqual(rc, 1, out)

    def test_hosted_grade_and_check_require_a_valid_item_2_before_allowing_missing_bytes(self):
        self.stored()

        def citation(doc):
            return next(i["citation"] for i in doc["items"]
                        if (i["partition"], i["id"]) == ("digital", 2))

        for absent in (False, True):
            if absent:
                self.git("rm", "-q", PATHS["gds"])
                self.commit()

            def hosted():
                return self.regrade(lambda d: self.without_the_gds(d, absent), "--hosted")

            rc, out = hosted()
            self.assertEqual(rc, 0, out)
            for rel, change in (
                (LR.ENVELOPE, lambda e: e["provenance"]["regeneration"].update(hash_kind="geometry")),
                (LR.ENVELOPE, lambda e: e["provenance"]["regeneration"].update(generator="")),
                (LR.ENVELOPE, lambda e: e["provenance"]["input"]["path"].update(scope="external")),
                (LR.ENVELOPE, lambda e: e["attestation"]["inventory"]["path"].update(path="old")),
                (LR.ENVELOPE, lambda e: e["attestation"]["checks"][-1].update(argv=["true"])),
                (LR.ENVELOPE, lambda e: e["attestation"]["checks"][-1].update(exit_status=1)),
                (LR.SIGNOFF_RECORD, lambda d: citation(d).update(check_status="fail")),
                (LR.SIGNOFF_RECORD, lambda d: citation(d).update(kind="drc")),
                (LR.SIGNOFF_RECORD, lambda d: citation(d).update(exit_status=1)),
                (LR.SIGNOFF_RECORD, lambda d: citation(d)["artifact_binding"]["regeneration"].update(
                    executed_by_klt=True)),
                (LR.SIGNOFF_RECORD, lambda d: citation(d)["artifact_binding"]["attestation"].update(
                    inventory_schema_version=1)),
            ):
                with self.subTest(absent=absent, rel=rel):
                    pristine = (self.repo / rel).read_text()
                    self.edit_json(rel, change)
                    checks = (self.check(), hosted())
                    self.write(rel, pristine)
                    for rc, out in checks:
                        self.assertEqual(rc, 1, out)
                        self.assertIn(rel, out)
        self.assertEqual(self.calls(), [])

    def test_hosted_grade_is_exact_for_a_tracked_gds(self):
        for stored in ((), ("def",), ("def", "verilog")):
            with self.subTest(stored):
                if stored:
                    self.revisions = [self.revision("r1")]
                    self.store_revision("r2", stored)
                    self.revisions[-1]["inputs"]["gds"] = self.revisions[0]["inputs"]["gds"]
                    self.select("r2", bind=False)
                    self.bind(sha(BYTES["r1"]["gds"]))
                    self.commit()
                    self.assertEqual(self.check()[0], 0, self.check()[1])
                self.assertEqual(self.regrade(lambda d: None, "--hosted")[0], 0)
                self.assertEqual(self.regrade(self.without_the_gds, "--hosted")[0], 1)

    def test_tracked_revision_is_read_from_the_checkout(self):
        rc, out = self.exec_reader(self.env)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{sha(BYTES['r1']['gds'])} {sha(BYTES['r1']['def'])}", out)
        self.assertEqual(self.calls(), [])

    def test_changed_tracked_input_is_not_read(self):
        self.write(PATHS["def"], b"edited def\n")
        rc, out = self.exec_reader(self.env)
        self.assertEqual(rc, 1, out)
        self.assertIn("Not run:", out)

    def test_stored_inputs_are_read_from_hash_verified_fetches(self):
        self.stored()
        rc, out = self.exec_reader(self.broker)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{sha(BYTES['r2']['gds'])} {sha(BYTES['r2']['def'])}", out)
        gets = [c for c in self.calls() if c[:2] == ["artifact", "get"]]
        self.assertEqual(sorted(c[2].split("#")[1] for c in gets),
                         sorted([PATHS["gds"], PATHS["def"]]))
        # The checkout itself is untouched: it still holds the earlier revision.
        self.assertEqual((self.repo / PATHS["gds"]).read_bytes(), BYTES["r1"]["gds"])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_stored_inputs_with_no_local_copy_are_fetched(self):
        self.store_revision("r2")
        self.git("rm", "-q", PATHS["gds"], PATHS["def"])
        self.select("r2")
        rc, out = self.exec_reader(self.broker)
        self.assertEqual(rc, 0, out)
        self.assertIn(sha(BYTES["r2"]["gds"]), out)

    def test_all_three_stored_with_no_run_directory(self):
        self.store_revision("r2", LR.ROLES)
        self.git("rm", "-q", *PATHS.values())
        self.select("r2")
        self.assertFalse((self.repo / RUN).exists())
        self.assert_all_pass()
        rc, out = self.exec_reader(self.broker)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{sha(BYTES['r2']['gds'])} {sha(BYTES['r2']['def'])}", out)

    def assert_not_run(self, env, needle, *extra):
        status = self.git("status", "--porcelain")
        rc, out = self.exec_reader(env, *extra)
        self.assertEqual(rc, 1, out)
        self.assertIn(needle, out)
        self.assertIn("Not run:", out)
        # The reader prints one line of two digests; no such line may appear.
        self.assertIsNone(re.search(r"^[0-9a-f]{64} [0-9a-f]{64}$", out, re.M),
                          "the reader must not have run")
        # Success or failure, a replay leaves the checkout as it was.
        self.assertEqual(self.git("status", "--porcelain"), status)

    def test_no_broker_does_not_fall_back_to_the_checkout(self):
        self.stored()
        self.assert_not_run(self.env, "$KLT_ARTIFACT_BROKER is unset")

    def test_failed_fetch_leaves_the_checkout_untouched(self):
        self.stored()
        self.assert_not_run({**self.broker, "FAKE_KLT_MODE": "unreachable"}, "broker_unreachable")
        (self.store / sha(BYTES["r2"]["def"])).unlink()
        self.assert_not_run(self.broker, "broker_refused")
        self.assertEqual((self.repo / PATHS["gds"]).read_bytes(), BYTES["r1"]["gds"])

    def test_git_environment_cannot_redirect_replay_to_the_source(self):
        self.stored()
        git_dir = self.git("rev-parse", "--absolute-git-dir").strip()
        index = Path(git_dir) / "index"
        self.write("pending", "staged")
        self.git("add", "pending")
        self.write("pending", "unstaged")

        def source():
            return (self.git("symbolic-ref", "HEAD"), self.git("rev-parse", "HEAD"),
                    index.read_bytes(), {p: p.read_bytes() for p in self.repo.rglob("*")
                                         if p.is_file() and ".git" not in p.parts})

        before = source()
        for overrides in ({"GIT_DIR": git_dir},
                          {"GIT_WORK_TREE": str(self.repo), "GIT_DIR": git_dir,
                           "GIT_COMMON_DIR": git_dir, "GIT_INDEX_FILE": str(index)}):
            for mode in ("ok", "unreachable"):
                with self.subTest(mode=mode, git=list(overrides)):
                    env = {**self.broker, **overrides, "FAKE_KLT_MODE": mode}
                    rc, out = self.run_tool(TOOL, "exec", "--", "git", "rev-parse",
                                            "--show-toplevel", env=env)
                    self.assertEqual(source(), before)
                    if mode == "ok":
                        self.assertEqual(rc, 0, out)
                        self.assertNotIn(str(self.repo), out)
                        self.assertIn("gc-ctrl-layout-", out)
                    else:
                        self.assertEqual(rc, 1, out)
                        self.assertIn("broker_unreachable", out)

    def test_no_existing_tree_can_be_named(self):
        self.stored()
        rc, out = self.exec_reader(self.broker, "--tree", str(self.repo))
        self.assertEqual(rc, 2, out)
        self.assertEqual((self.repo / PATHS["gds"]).read_bytes(), BYTES["r1"]["gds"])
        self.assertEqual(self.calls(), [])

    def test_changed_stored_bytes_fail(self):
        self.stored()
        (self.store / sha(BYTES["r2"]["gds"])).write_bytes(BYTES["r3"]["gds"])
        self.assert_not_run(self.broker, "hash_mismatch")
        # Even if the fetching client did not verify, the bytes are re-hashed here.
        self.assert_not_run({**self.broker, "FAKE_KLT_MODE": "unchecked-client"},
                            f"sha256 {sha(BYTES['r3']['gds'])}")

    def test_working_directory_outside_the_tree_is_refused(self):
        self.stored()
        for cwd in (str(self.repo / LR.PNR), "..", f"../../{self.repo.name}/{LR.PNR}"):
            rc, out = self.run_tool(TOOL, "exec", "--cwd", cwd, "--", *self.READ, env=self.broker)
            self.assertEqual(rc, 1, out)
            self.assertIn("not a plain path inside", out)
            self.assertNotIn(sha(BYTES["r1"]["gds"]), out)

    def test_symlink_out_of_the_tree_is_refused(self):
        # A committed link at run/ would send the fetch, or the reader, elsewhere.
        outside = self.repo.parent / "outside"
        outside.mkdir()
        (outside / "gc_ctrl_top.gds").write_bytes(BYTES["r1"]["gds"])
        self.store_revision("r2", LR.ROLES)
        self.git("rm", "-q", *PATHS.values())
        (self.repo / RUN).symlink_to(outside)
        self.select("r2")
        self.assert_not_run(self.broker, "not a plain path inside")
        self.assertEqual((outside / "gc_ctrl_top.gds").read_bytes(), BYTES["r1"]["gds"])
        self.assertEqual([p.name for p in outside.iterdir()], ["gc_ctrl_top.gds"])

    def test_tracked_input_is_hashed_in_the_replay_tree(self):
        # The checkout's Verilog is right; the one committed at HEAD is not.
        self.stored()
        self.write(PATHS["verilog"], VERILOG + b"// other\n")
        self.commit()
        self.write(PATHS["verilog"], VERILOG)
        self.assert_not_run(self.broker, f"{PATHS['verilog']}: ")

    def test_command_that_changes_an_input_fails(self):
        self.stored()
        rc, out = self.run_tool(TOOL, "exec", "--", sys.executable, "-c",
                                f"open({PATHS['verilog']!r}, 'a').write('x')", env=self.broker)
        self.assertEqual(rc, 1, out)
        self.assertIn("the command changed a selected input", out)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_uncommitted_index_is_not_replayed(self):
        self.stored()
        self.store_revision("r3")
        self.write_json(LR.INDEX, {"schema_version": 1, "kind": "layout-revision-index",
                                   "design": "gc_ctrl_top", "selected": "r3",
                                   "revisions": self.revisions})
        self.assert_not_run(self.broker, "commit it before replaying")

    def test_reader_exit_status_is_passed_through(self):
        rc, _ = self.run_tool(TOOL, "exec", "--", sys.executable, "-c", "raise SystemExit(3)")
        self.assertEqual(rc, 3)


class WorkerReplay(Fixture):
    """replay_selected_revision.sh stops at the first failed prerequisite."""

    LAST = "Replay passed"

    def setUp(self):
        super().setUp()
        for helper in ("scripts/artifact_manifest.py", "sim/_evidence_common.py"):
            self.write(helper, (REPO / helper).read_bytes())
        for name in ("layout_revision.py", "check_pnr_report.py", "regenerate_pnr.py",
                     "replay_selected_revision.sh"):
            self.write(f"{LR.PNR}/{name}", (HERE / name).read_bytes())
        self.write("attest/item10.json", '{"checks": []}\n')
        self.write(".gitignore", "__pycache__/\n")
        # Stand-ins for uv (environment and PDN replay) and uvx (the LVS pin).
        for name, body in (
            ("uv", 'case "$1" in venv) mkdir -p "$3/bin";; '
                   f'pip) cp "{self.bin}/klt" "$(dirname "$5")/klt";; esac\n'),
            ("uvx", 'while [ "$1" != klt ]; do shift; done; exec "$@"\n'),
        ):
            (self.bin / name).write_text("#!/bin/sh\n" + body)
            (self.bin / name).chmod(0o755)
        self.store_revision("r2")
        self.select("r2")

    def replay(self, **env):
        proc = subprocess.run(["bash", str(self.repo / REPLAY)], capture_output=True, text=True,
                              env={**self.broker, **env}, cwd=self.repo.parent)
        return proc.returncode, proc.stdout + proc.stderr

    def test_every_check_runs_on_the_selected_revision(self):
        rc, out = self.replay()
        self.assertEqual(rc, 0, out)
        self.assertIn(self.LAST, out)
        ran = [" ".join(c[:2]) for c in self.calls()]
        for call in ("drc --check", "lvs --check", "erc --check", "signoff --attest",
                     "signoff --manifest"):
            self.assertIn(call, ran)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_failed_custody_stops_before_any_reader(self):
        for mode in ("local-report", "unreachable"):
            rc, out = self.replay(FAKE_KLT_MODE=mode)
            self.assertNotEqual(rc, 0, out)
            self.assertNotIn(self.LAST, out)
            self.assertEqual({c[1] for c in self.calls()}, {"verify"}, "only custody ran")

    def test_failed_step_stops_the_replay(self):
        rc, out = self.replay(FAKE_KLT_MODE="stale-drc")
        self.assertEqual(rc, 3, out)
        self.assertNotIn(self.LAST, out)
        self.assertNotIn("signoff", [c[0] for c in self.calls()])

    def test_lvs_must_check_the_pinned_spice_source(self):
        pristine = (self.repo / LR.LVS_REPORT).read_text()
        for change in (lambda p: p.pop("pin_order_sources"),
                       lambda p: p.update(pin_order_sources=[]),
                       lambda p: p["pin_order_sources"][0].pop("sha256"),
                       lambda p: p["pin_order_sources"][0].update(sha256="0" * 64),
                       lambda p: p["pin_order_sources"][0].update(library="other"),
                       lambda p: p["pin_order_sources"][0].update(path="other.spice")):
            self.edit_json(LR.LVS_REPORT, lambda r: change(r["provenance"]))
            for rc, out in (self.check(), self.replay()):
                self.assertEqual(rc, 1, out)
                self.assertIn("pin_order_sources", out)
                self.assertNotIn(self.LAST, out)
            self.write(LR.LVS_REPORT, pristine)
        self.assertNotIn("lvs", [c[0] for c in self.calls()])

    def test_item_2_recheck_fails_without_custody(self):
        # The command of item 2, run in a tree whose bytes all verify.
        rc, out = self.run_tool(
            TOOL, "exec", "--", "klt", "signoff", "--attest", "2", "--inventory", LR.INVENTORY,
            env={**self.broker, "FAKE_KLT_MODE": "local-report"})
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL gds_path committed (stored, broker-verified)", out)


class HostedWorkflow(unittest.TestCase):
    """signoff.yml skips a step only for a file that step reads."""

    def test_step_conditions(self):
        text = (REPO / ".github/workflows/signoff.yml").read_text()
        steps = {}
        for block in text.split("\n      - name: ")[1:]:
            name, _, body = block.partition("\n")
            steps[name] = re.findall(r"^        if: (.*)$", body, re.M)
        gds = "steps.layout.outputs.gds == 'checkout'"
        conditional = {
            "Verify the routed controller DRC report against the committed GDS and deck": gds,
            "Verify committed digital LVS report is fresh against the current artifacts":
                f"{gds} && steps.layout.outputs.verilog == 'checkout'",
            "Verify the routed controller ERC report is fresh against the current artifacts": gds,
            "Re-attest the repo-hygiene inventory (T1 item 10)": gds,
            "Name the checks deferred to a store-connected worker":
                " || ".join(f"steps.layout.outputs.{r} == 'store'" for r in LR.ROLES),
        }
        self.assertEqual({n: c for n, c in steps.items() if c},
                         {n: [c] for n, c in conditional.items()})


class CommittedRecord(unittest.TestCase):
    """The gate on this repository: its own selection, records and audit."""

    def run_real(self, script, *args):
        env = {k: v for k, v in os.environ.items() if k != "KLT_ARTIFACT_BROKER"}
        proc = subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True,
                              text=True, env=env)
        return proc.returncode, proc.stdout + proc.stderr

    def test_selection_agrees_with_reports_envelope_pins_and_grade(self):
        rc, out = self.run_real(TOOL, "check")
        self.assertEqual(rc, 0, out)

    def test_pnr_audit_passes(self):
        rc, out = self.run_real(AUDIT, "--offline")
        self.assertEqual(rc, 0, out)

    # Layout streams over 5 MB that were committed before the per-file limit
    # (issue #642). They stay tracked; nothing is added to this list.
    TRACKED_BEFORE_THE_LIMIT = {
        PATHS["gds"]: "7561679b815a85943dfa9518a464e5665660cb1494203ffe76fa05034ce97c47",
        PATHS["def"]: "4919d4d599b9265fd587a39e7decb031f8a1bae9beb14085761a100064e820a5",
    }

    def test_no_new_layout_stream_over_the_limit_is_tracked(self):
        # 5 MB per generated file, read as 5,000,000 bytes (the stricter
        # reading); a larger GDS, OASIS or DEF goes to the artifact store.
        # This reads the tracked blobs, not the files: a replay tree holds a
        # stored revision's bytes at the path of the earlier tracked one.
        def git(*args):
            return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                                  capture_output=True).stdout
        listing = git("ls-files", "-s", "-z", "--", "*.gds", "*.oas", "*.oasis", "*.def")
        for record in filter(None, listing.decode().split("\0")):
            meta, rel = record.split("\t", 1)
            blob = meta.split()[1]
            if int(git("cat-file", "-s", blob)) > 5_000_000:
                self.assertEqual(hashlib.sha256(git("cat-file", "blob", blob)).hexdigest(),
                                 self.TRACKED_BEFORE_THE_LIMIT.get(rel),
                                 f"{rel} is over 5 MB: store it and list it as a stored "
                                 "revision instead of committing it")


if __name__ == "__main__":
    shutil.which("git") or sys.exit("git is required")
    unittest.main()
