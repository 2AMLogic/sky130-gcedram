#!/usr/bin/env python3
"""Generate the cold-corner waveform requests for klayout-tools 0.10.0.

One corner unit contains the 16 patterns for one selected row. The same
independent-column deck can serve multiple PVT points. Each request is
bounded to at most four corner units; the probes each have a single unit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import gen_column_requests as G
import variants as V

MAX_CORNERS = 4
PROBES = [
    ("baseline", "ss", -40, "refresh_bound", 0),
    ("attr_force_sn1_0p9", "fs", -40, "fresh", 1),
    ("rem_wr_lvt", "ss", -40, "fresh", 0),
]


def vectors(pattern):
    """Column order used by run_loaded_column.measure (ammeter sign reversed)."""
    tag = G.tag(pattern)
    return [
        *(f"v(sn_r{r}_{tag})" for r in range(G.N_ROWS)),
        f"v(rbl_{tag})",
        *(f"i(vam_r{r}_{tag})" for r in range(G.N_ROWS)),
    ]


def jobs(probes=False):
    if probes:
        for vid, corner, temp, age, sel in PROBES:
            yield vid, age, sel, [(corner, temp)]
        return
    for vid in V.BY_ID:
        for age in G.AGES:
            points = [(c, t) for c, t, a in V.points(vid) if a == age]
            for sel in range(G.N_ROWS):
                for start in range(0, len(points), MAX_CORNERS):
                    yield vid, age, sel, points[start:start + MAX_CORNERS]


def render(vid, age, sel, points, c_sn_f):
    knobs = V.knobs(vid)
    deck_name = f"{vid}_{age}_sel{sel}.spice"
    deck = G.deck_text(knobs, age, sel, c_sn_f)
    deck += f"* cold-corner variant {vid}, variant_sha={V.variant_sha(vid)}\n"
    for p in G.PATTERNS:
        deck += ".save " + " ".join(vectors(p)) + "\n"

    # Request construction shares the Phase 2 transient, model library,
    # sparse corner exclusions and ngspice precision. Its scalar reduction
    # is replaced by one per-case diagnostic and full waveform capture.
    req = G.request(deck_name, knobs, age, sel, points, patterns=[])
    t_sense = G.instants(G.params(knobs), knobs, age)["t_sense"]
    req["measurements"] = [G.find_at("rbl_sense_{case}", "rbl_{case}", f"{t_sense:.9e}")]
    req["options"].update(measurement_cases=[G.tag(p) for p in G.PATTERNS],
                          save_mode="netlist", waveforms=True, keep_artifacts=True)
    return deck_name, deck, req


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--outdir", type=Path, required=True)
    ap.add_argument("--probes", action="store_true", help="emit only the three preflight requests")
    args = ap.parse_args(argv)
    args.outdir.mkdir(parents=True, exist_ok=True)
    c_sn = G.c_sn_farads()
    for vid, age, sel, points in jobs(args.probes):
        name, deck, req = render(vid, age, sel, points, c_sn)
        (args.outdir / name).write_text(deck)
        c, t = points[0]
        path = args.outdir / f"request_{Path(name).stem}_{c}_{t}.json"
        path.write_text(json.dumps(req, indent=2) + "\n")


if __name__ == "__main__":
    main()
