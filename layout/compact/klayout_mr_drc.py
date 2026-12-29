#!/usr/bin/env python3
"""klayout_mr_drc.py -- run the `sky130A_mr.drc` KLayout runset that ships
with the pinned PDK (libs.tech/klayout/drc) over a GDS and summarise its
report (issue #100). Stricter than `klt drc --deck sky130` (a curated subset)
on li1/met1/met2/via enclosure and grid rules; like it, it has no gate-level
rules (those are covered by check_extra_rules.py and magic_drc.py).

    python3 -I layout/compact/klayout_mr_drc.py GDS TOPCELL [--json OUT]

Needs the `klayout` binary on PATH and PDK_ROOT/PDK. At most 2 threads.
Exit 0 = zero violations, 1 = violations, 2 = PDK_ROOT unset or run failed.

This module is also home to the helpers the compact DRC scripts share
(parse_pdk_drc_args, emit_drc_report, merged_region), so the CLI, PDK_ROOT,
report and exit contract is written once. It never imports klayout itself --
the run above shells out to the binary and merged_region takes the caller's
`klayout.db` module -- so it imports under a stdlib-only `python3 -I`.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def parse_pdk_drc_args(description: str,
                       argv: list[str] | None = None) -> tuple[argparse.Namespace, str, str]:
    """The PDK-backed DRC scripts' shared CLI: `GDS TOPCELL [--json OUT]`,
    then the PDK_ROOT check. Returns `(args, pdk_root, pdk)`; with PDK_ROOT
    unset it prints the FAIL line and raises SystemExit(2), the code a usage
    error gets too."""
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("gds")
    ap.add_argument("top")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    pdk_root, pdk = os.environ.get("PDK_ROOT"), os.environ.get("PDK", "sky130A")
    if not pdk_root:
        print("FAIL: PDK_ROOT not set (source design/env.sh)", file=sys.stderr)
        raise SystemExit(2)
    return a, pdk_root, pdk


def emit_drc_report(json_path: str | None, report: dict) -> int:
    """Write `report` to `json_path` (indent 2, trailing newline) when a path
    was given, and return the script's exit code: 1 when `report["total"]` is
    non-zero, else 0."""
    if json_path:
        Path(json_path).write_text(json.dumps(report, indent=2) + "\n")
    return 1 if report["total"] else 0


def merged_region(kdb: Any, ly: Any, cell: Any, l: int, d: int) -> Any:
    """Merged Region of every l/d shape under `cell`, recursive; an empty
    Region when the GDS does not carry that layer at all."""
    i = ly.find_layer(l, d)
    return kdb.Region(cell.begin_shapes_rec(i)).merged() if i is not None else kdb.Region()


def main() -> int:
    a, pdk_root, pdk = parse_pdk_drc_args(__doc__.split("\n")[0])
    deck = Path(pdk_root) / pdk / "libs.tech/klayout/drc" / f"{pdk}_mr.drc"
    with tempfile.TemporaryDirectory() as td:
        rep = Path(td, "report.lyrdb")
        proc = subprocess.run(
            ["klayout", "-b", "-rd", f"input={Path(a.gds).resolve()}", "-rd", f"top_cell={a.top}",
             "-rd", f"report={rep}", "-rd", "thr=2", "-rd", "feol=true", "-rd", "beol=true",
             "-rd", "offgrid=true", "-r", str(deck)],
            capture_output=True, text=True, timeout=600)
        if proc.returncode != 0 or not rep.exists():
            print(proc.stdout[-1500:], proc.stderr[-1500:], file=sys.stderr)
            print("FAIL: klayout DRC did not complete", file=sys.stderr)
            return 2
        items = ET.parse(rep).getroot().find("items")
        counts = collections.Counter(it.find("category").text.strip("'") for it in (items or []))
    total = sum(counts.values())
    for k, v in sorted(counts.items()):
        print(f"FAIL {k}: {v}")
    print(f"{'FAIL' if total else 'PASS'}: {total} {deck.name} violation(s)")
    return emit_drc_report(a.json, {
        "tool": f"klayout -b -r {deck.name} (feol, beol, offgrid enabled)",
        "gds": os.path.basename(a.gds), "top": a.top,
        "rules_fired": dict(counts), "total": total})


if __name__ == "__main__":
    sys.exit(main())
