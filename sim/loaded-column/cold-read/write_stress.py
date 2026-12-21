"""Replay row 0 across the boosted campaign grid and print time-coincident terminal samples (CSV).

Run with python3 -I write_stress.py. Uses the pinned ngspice and sky130A PDK.
The second run writes the same physical row in two successive 25 ns slots.
"""
import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cold_read import FULL_GRID  # also sets up shared simulation modules
from _evidence_common import (  # noqa: E402
    DEFAULT_PDK_VARIANT, check_ngspice_version, check_pdk_revision, interp_at,
    ngspice_version, read_wrdata, resolve_ngspice_lib, resolve_pdk_root,
)

DECK = HERE / "klt/vwl_2p0_grid/lc_fresh_sel0.spice"


def samples(lib, corner, temp, repeat, max_step="500p"):
    circuit = DECK.read_text()
    stop_ns = 47 if repeat else 100
    patterns = range(4) if repeat else [0]
    if repeat:
        # Move the second write select from row 1 to row 0. BL already drives
        # bit 0 in slot 0 and bit 1 in slot 1, covering all four transitions.
        row0, row1 = [next(s for s in circuit.splitlines() if s.startswith(f"vwl_{i} ")) for i in (0, 1)]
        if not row0.endswith(" 1)"):
            raise ValueError(f"unexpected row 0 pulse: {row0}")
        circuit = circuit.replace(row0, row0.removesuffix(" 1)") + " {TWSTEP})").replace(row1, "vwl_1 wl_1 0 dc 0")
    probes = " ".join(f"v(bl_p{p:02}) v(sn_r0_p{p:02})" for p in patterns)
    circuit += f"""
.lib "{lib}" {corner}
.temp {temp}
.control
set numdgt=12
tran 10p {stop_ns}n 0 {max_step}
wrdata trace v(wl_0) {probes}
quit
.endc
.end
"""
    with tempfile.TemporaryDirectory() as tmp:
        bench = Path(tmp) / "stress.spice"
        bench.write_text(circuit)
        subprocess.run(["ngspice", "-b", bench.name], cwd=tmp, stdout=subprocess.DEVNULL,
                       check=True, timeout=120)
        t, wl, *nodes = read_wrdata(Path(tmp) / "trace", min_points=10)
    if t[-1] < (stop_ns - 0.01) * 1e-9:
        raise ValueError("incomplete write transient")
    for p in patterns:
        bl, sn = nodes[2 * p:2 * p + 2]
        start = 26e-9 if repeat else 1e-9
        idx = max((i for i, ti in enumerate(t) if start <= ti <= start + 20.1e-9),
                  key=lambda i: wl[i] - sn[i])
        label = f"{p & 1}->{p >> 1}" if repeat else "first write 0"
        yield label, t[idx], wl[idx], bl[idx], sn[idx]
        if not repeat:
            at = 99.5e-9
            yield "after write 0", at, *(interp_at(t, y, at) for y in (wl, bl, sn))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refine", action="store_true",
                        help="repeat the largest first-write sample and the ss/27 C control at a 10 ps maximum step")
    args = parser.parse_args()
    grid = [("fs", -40), ("ss", 27)] if args.refine else FULL_GRID
    max_step = "10p" if args.refine else "500p"
    root = resolve_pdk_root(None)
    if not check_pdk_revision(root / DEFAULT_PDK_VARIANT) or not check_ngspice_version(ngspice_version()):
        return 1
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["corner", "temp_c", "write", "time_s", "wl_v", "bl_v", "sn_v", "wl_minus_sn_v", "bl_minus_sn_v",
                     "wl_minus_bl_v", "bulk_minus_sn_v"])
    lib = resolve_ngspice_lib(root, DEFAULT_PDK_VARIANT)
    for corner, temp in grid:
        for repeat in (False, True):
            for label, t, wl, bl, sn in samples(lib, corner, temp, repeat, max_step):
                values = (t, wl, bl, sn, wl - sn, bl - sn, wl - bl, -sn)
                writer.writerow([corner, temp, label, *(f"{v:.9g}" for v in values)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
