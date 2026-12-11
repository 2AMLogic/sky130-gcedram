#!/usr/bin/env python3
"""Print the ratified or extracted refresh interval in cycles (1 ns/cycle assumed)."""

import math
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "sim" / "refresh-overhead")
)
from refresh_overhead import SAFETY_MARGIN_ASSUMPTION, qualified_retention_rows

which = sys.argv[1] if len(sys.argv) > 1 else "ratified"
ratified, extracted = qualified_retention_rows()
row = ratified if which == "ratified" else extracted
t_ret = float(row["retention_time_s"])
interval_ns = t_ret / SAFETY_MARGIN_ASSUMPTION * 1e9
print(math.floor(interval_ns))
