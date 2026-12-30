#!/usr/bin/env python3
"""The committed routed netlist has a passing gate-level replay (issue #619).

Fails when pnr/run/gc_ctrl_top.v changes (a new route) without a new
``run_gate_level.sh --netlist`` result under results/. It compares hashes and
reads the recorded verdict; it simulates nothing, so it needs no PDK or
simulator, and it makes no timing claim.

Usage: python3 -I digital/control-integration/test_routed_replay.py
"""
import glob
import hashlib
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NETLIST = os.path.join("pnr", "run", "gc_ctrl_top.v")
RESULTS = os.path.join("results", "run_gate_level_routed_*.txt")


def replayed(base):
    """Result files under ``base`` that pass on its current routed netlist."""
    with open(os.path.join(base, NETLIST), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    found = []
    for path in sorted(glob.glob(os.path.join(base, RESULTS))):
        with open(path) as f:
            lines = f.read().splitlines()
        if (
            "netlist: digital/control-integration/pnr/run/gc_ctrl_top.v" in lines
            and "netlist_sha256: " + digest in lines
            and lines[-1] == "GATE-LEVEL ALL PASS"
            # a --no-mutation run also ends ALL PASS; require the mutant
            and any(l.startswith("MUTANT ") and l.endswith(": killed at gate level")
                    for l in lines)
        ):
            found.append(path)
    return found


class RoutedReplay(unittest.TestCase):
    def test_committed_netlist_was_replayed(self):
        self.assertTrue(
            replayed(HERE),
            "no passing result records the SHA-256 of " + NETLIST + "; run "
            "run_gate_level.sh --netlist " + NETLIST + " and commit its output "
            "as " + RESULTS,
        )

    def scratch(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.makedirs(os.path.join(tmp.name, os.path.dirname(NETLIST)))
        shutil.copy(os.path.join(HERE, NETLIST), os.path.join(tmp.name, NETLIST))
        shutil.copytree(os.path.join(HERE, "results"), os.path.join(tmp.name, "results"))
        self.assertTrue(replayed(tmp.name))
        return tmp.name

    def test_changed_netlist_fails(self):
        base = self.scratch()
        with open(os.path.join(base, NETLIST), "a") as f:
            f.write("// re-routed\n")
        self.assertEqual(replayed(base), [])

    def test_failed_or_partial_result_does_not_count(self):
        for old, new in (("GATE-LEVEL ALL PASS", "GATE-LEVEL SOME FAIL"),
                         (": killed at gate level", ": SURVIVED")):
            base = self.scratch()
            for path in glob.glob(os.path.join(base, RESULTS)):
                with open(path) as f:
                    text = f.read()
                with open(path, "w") as f:
                    f.write(text.replace(old, new))
            self.assertEqual(replayed(base), [], new)


if __name__ == "__main__":
    unittest.main()
