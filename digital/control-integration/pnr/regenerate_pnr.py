#!/usr/bin/env python3
"""Cold-run the committed gc_ctrl_top request and compare the routed GDS."""

import argparse
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
REQUEST = "gc_ctrl_top.pnr.json"
NETLIST = Path("synth/run/gc_ctrl_top_synth.v")
GDS = Path("run/gc_ctrl_top.gds")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=2, help="OpenROAD threads (reference: 2)")
    args = parser.parse_args()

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

    expected = hashlib.sha256((HERE / GDS).read_bytes()).hexdigest()
    actual = hashlib.sha256((pnr / GDS).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"GDS SHA-256 mismatch: regenerated {actual}, committed {expected}")
    print(f"GDS SHA-256 matches the committed stream: {actual}")


if __name__ == "__main__":
    main()
