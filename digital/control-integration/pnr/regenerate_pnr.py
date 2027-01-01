#!/usr/bin/env python3
"""Cold-run the committed gc_ctrl_top request and compare the routed GDS.

The expected SHA-256 is that of the layout revision selected in
gc_ctrl_top.layout-revisions.json, and needs no artifact broker: for a tracked
layout it is the digest of the checked-in stream (which must itself match the
selected digest), for a layout held in the artifact store it is the digest of
the selected manifest entry. A stored revision is never compared against the
earlier GDS the checkout may still hold at that path.

`--compare GDS` skips the run and compares an already regenerated stream, for
example the one a previous run left in its scratch directory. A match shows
the flow reproduces the selected bytes; it does not show the store holds them
(`layout_revision.py custody`).
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # `python -I` safe
import layout_revision as LR  # noqa: E402

REQUEST = "gc_ctrl_top.pnr.json"
NETLIST = Path("synth/run/gc_ctrl_top_synth.v")
GDS = Path("run/gc_ctrl_top.gds")


def resolve_revision(repo):
    """Snapshot the selection and validate its GDS without reading the store."""
    try:
        revision = LR.selected_revision(LR.load_index(repo))
    except LR.RevisionError as exc:
        raise SystemExit(str(exc)) from None
    problems = LR.input_errors(repo, revision["inputs"]["gds"])
    if problems:
        raise SystemExit("The selected GDS does not resolve:\n" + "\n".join(problems))
    return revision


def compare(regenerated, repo, revision):
    gds = revision["inputs"]["gds"]
    expected = gds["sha256"]
    what = (f"selected entry of {gds['manifest']}" if gds["source"] == "stored"
            else "committed stream")
    actual = LR.sha256_file(regenerated)[0]
    if resolve_revision(repo) != revision:
        raise SystemExit(f"Layout selection changed during regeneration (started with "
                         f"{revision['id']}, GDS {expected}). Rerun against the new selection.")
    if actual != expected:
        raise SystemExit(f"GDS SHA-256 mismatch: regenerated {actual}, {what} {expected}")
    print(f"GDS SHA-256 matches the {what}: {actual}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--threads", type=int, default=2, help="OpenROAD threads (reference: 2)")
    parser.add_argument("--compare", type=Path, metavar="GDS",
                        help="compare this regenerated GDS instead of running the flow")
    parser.add_argument("--repo", type=Path, default=LR.REPO, help=argparse.SUPPRESS)
    args = parser.parse_args()
    repo = args.repo.resolve()
    revision = resolve_revision(repo)
    if args.compare:
        return compare(args.compare, repo, revision)

    scratch = Path(tempfile.mkdtemp(prefix="gc-ctrl-pnr-"))
    print(f"P&R scratch directory: {scratch}", flush=True)
    pnr = scratch / "pnr"
    pnr.mkdir()
    (scratch / NETLIST).parent.mkdir(parents=True)
    shutil.copyfile(HERE / REQUEST, pnr / REQUEST)
    shutil.copyfile(HERE.parent / NETLIST, scratch / NETLIST)

    report = pnr / "gc_ctrl_top.pnr.report.json"
    with report.open("w") as stdout:
        result = subprocess.run(
            [
                "klt", "place-and-route", REQUEST, "--pdk", "sky130A",
                "--backend", "local", "--threads", str(args.threads), "--format", "json",
            ],
            cwd=pnr,
            stdout=stdout,
            check=False,
        )
    if result.returncode != 0:
        raise SystemExit(f"klt exited {result.returncode}. See {report}")
    if not (pnr / GDS).is_file():
        raise SystemExit(f"No routed GDS was generated. See {report}")
    compare(pnr / GDS, repo, revision)


if __name__ == "__main__":
    main()
