#!/usr/bin/env python3
"""The selected routed netlist has a passing gate-level replay (issue #619).

Fails when a layout revision with a new routed netlist is selected
(pnr/gc_ctrl_top.layout-revisions.json) without a new ``run_gate_level.sh
--netlist`` result under results/. The digest comes from the index, so a
netlist held in the artifact store is checked without its bytes and the file
at its path is not read; a tracked netlist must also hash to that digest. It
compares hashes and reads the recorded verdict; it simulates nothing, so it
needs no PDK, simulator or artifact broker, and it makes no timing claim.

Usage: python3 -I digital/control-integration/test_routed_replay.py
"""
import glob
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / "pnr"))  # `python -I` safe
import layout_revision as LR  # noqa: E402

NETLIST = LR.PATHS["verilog"]
RESULTS = "digital/control-integration/results/run_gate_level_routed_*.txt"


def replayed(repo):
    """Result files under ``repo`` that pass on its selected routed netlist."""
    netlist = LR.selected_revision(LR.load_index(repo))["inputs"]["verilog"]
    if netlist["source"] == "tracked" and LR.byte_errors(repo, netlist):
        return []
    found = []
    for path in sorted(glob.glob(str(repo / RESULTS))):
        lines = Path(path).read_text().splitlines()
        if (
            "netlist: " + NETLIST in lines
            and "netlist_sha256: " + netlist["sha256"] in lines
            and lines[-1] == "GATE-LEVEL ALL PASS"
            # a --no-mutation run also ends ALL PASS; require the mutant
            and any(l.startswith("MUTANT ") and l.endswith(": killed at gate level")
                    for l in lines)
        ):
            found.append(path)
    return found


class RoutedReplay(unittest.TestCase):
    OLD, NEW = b"module old; endmodule\n", b"module rerouted; endmodule\n"

    def test_selected_netlist_was_replayed(self):
        self.assertTrue(
            replayed(REPO),
            "no passing result records the SHA-256 of the selected " + NETLIST + "; run "
            "run_gate_level.sh --netlist on it and commit its output as " + RESULTS,
        )

    def scratch(self, selected=OLD, source="tracked", on_disk=OLD, replayed_on=OLD):
        """A repository selecting ``selected``, with ``on_disk`` at the netlist
        path (None: no file) and this repository's result for ``replayed_on``."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(os.path.realpath(tmp.name))
        index = json.loads((REPO / LR.INDEX).read_text())
        inputs = LR.selected_revision(index)["inputs"]
        real = inputs["verilog"]["sha256"]
        inputs["verilog"] = {"path": NETLIST, "source": source, "size": len(selected),
                             "sha256": hashlib.sha256(selected).hexdigest()}
        if source == "stored":
            inputs["verilog"]["manifest"] = LR.MANIFEST_DIR + "/r2.manifest.json"
        (repo / LR.INDEX).parent.mkdir(parents=True)
        (repo / LR.INDEX).write_text(json.dumps(index))
        if on_disk is not None:
            (repo / NETLIST).parent.mkdir()
            (repo / NETLIST).write_bytes(on_disk)
        (repo / RESULTS).parent.mkdir()
        for path in replayed(REPO):
            text = Path(path).read_text().replace(real, hashlib.sha256(replayed_on).hexdigest())
            ((repo / RESULTS).parent / Path(path).name).write_text(text)
        return repo

    def test_tracked_netlist(self):
        self.assertTrue(replayed(self.scratch()))
        self.assertEqual(replayed(self.scratch(on_disk=self.NEW)), [], "file changed")
        self.assertEqual(replayed(self.scratch(selected=self.NEW, on_disk=self.NEW)), [],
                         "new route selected, old replay")

    def test_stored_netlist_is_judged_by_the_selected_digest(self):
        for on_disk in (self.OLD, None):
            stored = {"selected": self.NEW, "source": "stored", "on_disk": on_disk}
            self.assertEqual(replayed(self.scratch(**stored)), [], "only the old replay exists")
            self.assertTrue(replayed(self.scratch(**stored, replayed_on=self.NEW)))

    def test_failed_or_partial_result_does_not_count(self):
        for old, new in (("GATE-LEVEL ALL PASS", "GATE-LEVEL SOME FAIL"),
                         (": killed at gate level", ": SURVIVED")):
            repo = self.scratch()
            for path in glob.glob(str(repo / RESULTS)):
                Path(path).write_text(Path(path).read_text().replace(old, new))
            self.assertEqual(replayed(repo), [], new)


if __name__ == "__main__":
    unittest.main()
