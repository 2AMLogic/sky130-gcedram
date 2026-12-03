#!/usr/bin/env python3
"""Stdlib-only checks for the array generation pin and baseline comparison
(issue #91): layout/compare_array_layout.py, layout/generation_toolchain.py
and the preflight in layout/generate_array.sh / extract_array_parasitics.sh.
No klt, KLayout or PDK needed: the toolchains are faked, and the GDS
fixtures are byte-level mutations of the committed array GDS.

Also covers the verdict scoping of layout/xor_layout_geometry.py's measure()
(issue #306): measure() takes `kdb` as a parameter and imports klayout only
lazily, so a small area-backed Region stub stands in for klayout here.

Since issue #329 it also re-renders the committed array-level LVS reference
netlist via array_topology.build_lvs_reference -- a pure function of
(n_rows, n_cols, source_spice_path, source_hash), no klt/KLayout/PDK --
using the sha256 computed from design/gain_cell_2t.spice at test time, and
byte-compares it against the committed file, so a design-netlist change
cannot leave a stale provenance pin behind.

Since issue #490 it also pins array_topology.py's shared emitter helpers
(COMPOSE_ROUTING, lvs_request_dict, render_array_subckt), which
sense_latch_topology.py and layout/compact/gen_compact.py reuse instead of
carrying their own copies: the committed array/sense-latch compose and LVS
request files are byte-identical to what the helpers emit, the routing block
is handed out as a copy rather than aliased, and array_topology.py itself
stays stdlib-only with no sibling import (generate_array.sh and
extract_array_parasitics.sh copy it alone into a scratch directory).

Since issue #489 it also covers the shared GDSII UNITS / XY payload decoders
in layout/gdsio.py (gds_dbu_um, gds_xy) that area_density.py,
compact_parasitics.py and compare_array_layout.py use: the decoded values,
and the GdsError a malformed-length body raises at each call site.

Run: python3 -I layout/test_generation_reproducibility.py
"""
from __future__ import annotations

import ast
import io
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import compare_array_layout as C  # noqa: E402
import generation_toolchain as T  # noqa: E402
import xor_layout_geometry as X  # noqa: E402
import array_topology as A  # noqa: E402
import compact_parasitics as CP  # noqa: E402
import sense_latch_topology as L  # noqa: E402
from gdsio import GdsError, gds_dbu_um, gds_records, gds_xy  # noqa: E402
sys.path.insert(0, str(REPO / "sim"))
from _evidence_common import sha256_hex, sha256_prefixed  # noqa: E402

COMMITTED_GDS = HERE / "gain_cell_2t_array.gds"
FLAT_COMPACT_GDS = HERE / "compact" / "gain_cell_2t_v2_array.gds"  # flat: no SREF/AREF
TOP = "gain_cell_2t_array_4x4_layout_0"


# ---------------------------------------------------------------- GDS helpers
def records(data: bytes) -> list[list]:
    out = []
    i = 0
    while i < len(data):
        length, rtype, dtype = struct.unpack(">HBB", data[i:i + 4])
        out.append([rtype, dtype, bytearray(data[i + 4:i + length])])
        i += length
        if rtype == 0x04:
            break
    return out


def serialize(recs: list[list]) -> bytes:
    return b"".join(struct.pack(">HBB", len(p) + 4, t, d) + bytes(p) for t, d, p in recs)


def element_spans(recs: list[list], structure: str):
    """(start, end) record-index spans of each element in `structure`."""
    spans, in_struct, start = [], False, None
    for i, (t, _d, p) in enumerate(recs):
        if t == 0x06:
            in_struct = bytes(p).rstrip(b"\x00").decode() == structure
        elif in_struct and t in C.ELEMENT_START:
            start = i
        elif in_struct and t == 0x11 and start is not None:
            spans.append((start, i))
            start = None
    return spans


def first_element(recs, structure, kind):
    for s, e in element_spans(recs, structure):
        if recs[s][0] == kind:
            return s, e
    raise AssertionError(f"no element 0x{kind:02X} in {structure}")


def record_in(recs, span, rtype):
    for i in range(span[0], span[1]):
        if recs[i][0] == rtype:
            return recs[i]
    raise AssertionError(f"record 0x{rtype:02X} not in element")


class Tmp(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.dir = Path(self._d.name)
        self.base = COMMITTED_GDS.read_bytes()

    def tearDown(self):
        self._d.cleanup()

    def gds_compare(self, mutated: bytes) -> dict:
        a, b = self.dir / "a", self.dir / "b"
        a.mkdir(exist_ok=True)
        b.mkdir(exist_ok=True)
        (a / "x.gds").write_bytes(self.base)
        (b / "x.gds").write_bytes(mutated)
        return C.compare(a, b, [("x.gds", "gds")])["artifacts"][0]


# ------------------------------------------------------- comparison: GDS
class GdsComparison(Tmp):
    def test_identical(self):
        r = self.gds_compare(self.base)
        self.assertTrue(r["match"] and r["raw_identical"])

    def test_timestamp_only_change_matches_with_raw_hash_differing(self):
        recs = records(self.base)
        for t, _d, p in recs:
            if t in (0x01, 0x05):  # BGNLIB / BGNSTR: 12 int2 date fields
                p[:] = struct.pack(">12h", 2026, 10, 11, 6, 0, 0, 2026, 10, 11, 6, 0, 1)
        r = self.gds_compare(serialize(recs))
        self.assertFalse(r["raw_identical"])
        self.assertNotEqual(r["raw_sha256"]["committed"], r["raw_sha256"]["regenerated"])
        self.assertTrue(r["match"], r["differences"])
        self.assertEqual(r["canonical_sha256"]["committed"], r["canonical_sha256"]["regenerated"])

    def test_trailing_null_padding_matches(self):
        r = self.gds_compare(self.base + b"\x00" * 512)
        self.assertTrue(r["match"])
        self.assertFalse(r["raw_identical"])

    def test_moved_polygon_vertex_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x08)  # BOUNDARY
        xy = record_in(recs, span, 0x10)
        x = struct.unpack(">i", xy[2][:4])[0]
        xy[2][:4] = struct.pack(">i", x + 1)  # 1 dbu
        xy[2][-8:-4] = struct.pack(">i", x + 1)  # keep the polygon closed
        r = self.gds_compare(serialize(recs))
        self.assertFalse(r["match"])
        self.assertTrue(any("BOUNDARY" in d for d in r["differences"]), r["differences"])

    def test_changed_route_width_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x09)  # PATH
        w = record_in(recs, span, 0x0F)
        w[2][:] = struct.pack(">i", struct.unpack(">i", bytes(w[2]))[0] - 30)
        r = self.gds_compare(serialize(recs))
        self.assertFalse(r["match"])
        self.assertTrue(any("WIDTH=" in d for d in r["differences"]))

    def test_changed_route_layer_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x09)
        layer = record_in(recs, span, 0x0D)
        layer[2][:] = struct.pack(">h", 69)
        self.assertFalse(self.gds_compare(serialize(recs))["match"])

    def test_renamed_label_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x0C)  # TEXT
        s = record_in(recs, span, 0x19)
        old = bytes(s[2])
        new = bytearray(old)
        new[-1 if old[-1] != 0 else -2] ^= 0x01  # e.g. bl_0 -> bl_1
        s[2][:] = new
        r = self.gds_compare(serialize(recs))
        self.assertFalse(r["match"])
        self.assertTrue(any("STRING=" in d for d in r["differences"]))

    def test_moved_label_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x0C)
        xy = record_in(recs, span, 0x10)
        y = struct.unpack(">i", xy[2][4:8])[0]
        xy[2][4:8] = struct.pack(">i", y + 1640)  # onto the next row
        self.assertFalse(self.gds_compare(serialize(recs))["match"])

    def test_moved_block_instance_fails(self):
        recs = records(self.base)
        span = first_element(recs, TOP, 0x0A)  # SREF of the mos block
        xy = record_in(recs, span, 0x10)
        xy[2][:4] = struct.pack(">i", struct.unpack(">i", xy[2][:4])[0] + 5)
        self.assertFalse(self.gds_compare(serialize(recs))["match"])

    def test_deleted_element_fails(self):
        recs = records(self.base)
        s, e = first_element(recs, TOP, 0x09)
        del recs[s:e + 1]
        r = self.gds_compare(serialize(recs))
        self.assertFalse(r["match"])
        self.assertTrue(any("only in committed" in d for d in r["differences"]))

    def test_duplicated_element_fails(self):
        recs = records(self.base)
        s, e = first_element(recs, TOP, 0x09)
        recs[e + 1:e + 1] = [list(r) for r in recs[s:e + 1]]
        self.assertFalse(self.gds_compare(serialize(recs))["match"])

    def test_element_reorder_matches(self):
        recs = records(self.base)
        spans = element_spans(recs, TOP)
        (s1, e1), (s2, e2) = spans[0], spans[1]
        self.assertEqual(e1 + 1, s2)
        recs[s1:e2 + 1] = recs[s2:e2 + 1] + recs[s1:e1 + 1]
        r = self.gds_compare(serialize(recs))
        self.assertTrue(r["match"], r["differences"])
        self.assertFalse(r["raw_identical"])

    def test_changed_units_fail(self):
        recs = records(self.base)
        for t, _d, p in recs:
            if t == 0x03:
                p[0] ^= 0x01
        self.assertFalse(self.gds_compare(serialize(recs))["match"])

    def test_garbage_fails_cleanly(self):
        r = self.gds_compare(b"\x00\x06\x00\x02\x02\x58" + b"\xff" * 10)
        self.assertFalse(r["match"])
        self.assertTrue(r["differences"][0].startswith("could not parse"))


# --------------------------------------------- shared UNITS / XY decoders
class GdsRecordDecoders(Tmp):
    """gdsio.gds_dbu_um / gdsio.gds_xy are the one UNITS / XY payload decoding
    area_density.py, compact_parasitics.py and compare_array_layout.py share
    (issue #489). A body of the wrong length raises GdsError -- the exception
    gds_records() already uses -- instead of a silent mis-pairing (an odd int
    count), an IndexError out of a partial decode, or a bare 'XY='."""

    def test_units_decodes_database_unit_in_um(self):
        for rtype, _, body in gds_records(self.base):
            if rtype == 0x03:
                self.assertEqual(len(body), 16)
                self.assertEqual(gds_dbu_um(body), 0.001)  # sky130: 1000 dbu per um
                return
        self.fail("no UNITS record in the committed array GDS")

    def test_units_malformed_length_raises_gds_error(self):
        body = next(b for t, _, b in gds_records(self.base) if t == 0x03)
        for n in (0, 1, 8, 15, 17, 32):
            with self.subTest(n=n), self.assertRaises(GdsError):
                gds_dbu_um(body[:n] if n <= 16 else body + b"\x00" * (n - 16))

    def test_xy_decodes_signed_coordinate_pairs(self):
        body = struct.pack(">6i", -5, 7, 0, -2147483648, 2147483647, 1)
        self.assertEqual(gds_xy(body), [(-5, 7), (0, -2147483648), (2147483647, 1)])

    def test_xy_malformed_length_raises_gds_error(self):
        for n in (0, 2, 4, 7, 12, 20):
            with self.subTest(n=n), self.assertRaises(GdsError):
                gds_xy(b"\x00" * n)

    def test_describe_element_xy_format_unchanged(self):
        def xy(*v):
            return "XY:0:" + struct.pack(f">{len(v)}i", *v).hex()

        self.assertEqual(
            C.describe_element("BOUNDARY:0:|LAYER:0:" + struct.pack(">h", 68).hex()
                               + "|DATATYPE:0:" + struct.pack(">h", 20).hex()
                               + "|" + xy(1, 2, 3, 4)),
            "BOUNDARY LAYER=68 DATATYPE=20 XY=(1,2)(3,4)")
        eight = "".join(f"({2 * k},{2 * k + 1})" for k in range(8))
        self.assertEqual(C.describe_element(xy(*range(16))), "XY=" + eight)
        self.assertEqual(C.describe_element(xy(*range(18))), "XY=" + eight + "...")

    def test_describe_element_truncated_xy_raises_gds_error(self):
        for body in (b"", struct.pack(">3i", 1, 2, 3)):
            with self.subTest(n=len(body)), self.assertRaises(GdsError):
                C.describe_element("XY:0:" + body.hex())

    def test_read_flat_gds_fails_safe_on_truncated_units_or_xy(self):
        """compact_parasitics.read_flat_gds catches GdsError and returns None (no
        hand number is claimed from a stream it cannot parse): a truncated UNITS or
        XY body must take that path."""
        self.assertEqual(CP.read_flat_gds(FLAT_COMPACT_GDS)["dbu_um"], 0.001)
        base = records(FLAT_COMPACT_GDS.read_bytes())
        for rtype in (0x03, 0x10):
            with self.subTest(record=f"0x{rtype:02X}"):
                recs = [list(r) for r in base]
                rec = next(r for r in recs if r[0] == rtype)
                rec[2] = rec[2][:4]
                path = self.dir / "truncated.gds"
                path.write_bytes(serialize(recs))
                self.assertIsNone(CP.read_flat_gds(path))


# ------------------------------------------- comparison: reports and texts
class ReportComparison(Tmp):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.dir / "a", self.dir / "b"
        self.a.mkdir()
        self.b.mkdir()
        self.report = json.loads((HERE / "gain_cell_2t_array.layout.json").read_text())

    def run_json(self, mutated) -> dict:
        (self.a / "r.json").write_text(json.dumps(self.report, indent=2))
        (self.b / "r.json").write_text(mutated if isinstance(mutated, str) else json.dumps(mutated, indent=2))
        return C.compare(self.a, self.b, [("r.json", "json")])["artifacts"][0]

    def test_reformatted_json_matches(self):
        r = self.run_json(json.dumps(self.report, sort_keys=True, separators=(",", ":")))
        self.assertTrue(r["match"])
        self.assertFalse(r["raw_identical"])

    def test_changed_pin_connection_fails(self):
        m = json.loads(json.dumps(self.report))
        m["nets"][0]["pins"][0]["port"] = "U1_G"  # pin moved to another device
        r = self.run_json(m)
        self.assertFalse(r["match"])
        self.assertTrue(any("$.nets[0].pins[0].port" in d for d in r["differences"]))

    def test_changed_route_length_fails(self):
        m = json.loads(json.dumps(self.report))
        m["nets"][1]["route_length_um"] += 0.01
        self.assertFalse(self.run_json(m)["match"])

    def test_unrouted_net_fails(self):
        m = json.loads(json.dumps(self.report))
        m["unrouted_nets"] = ["sn_0_0"]
        self.assertFalse(self.run_json(m)["match"])

    def test_text_artifact_change_fails(self):
        ref = (HERE / "gain_cell_2t_array.lvs_reference.spice").read_text()
        (self.a / "n.spice").write_text(ref)
        (self.b / "n.spice").write_text(ref.replace("rbl_0", "rbl_1", 1))
        r = C.compare(self.a, self.b, [("n.spice", "text")])["artifacts"][0]
        self.assertFalse(r["match"])

    def test_missing_regenerated_artifact_fails(self):
        (self.a / "x.gds").write_bytes(self.base)
        rep = C.compare(self.a, self.b, [("x.gds", "gds")])
        self.assertEqual(rep["result"], "mismatch")
        self.assertIn("missing file", rep["artifacts"][0]["differences"][0])

    def test_committed_baseline_against_itself(self):
        rep = C.compare(HERE, HERE, C.BASELINE_ARTIFACTS)
        self.assertEqual(rep["result"], "match")
        self.assertEqual(len(rep["artifacts"]), 7)

    def test_cli_exit_codes(self):
        (self.a / "x.gds").write_bytes(self.base)
        (self.b / "x.gds").write_bytes(self.base)
        args = ["--committed", str(self.a), "--regenerated", str(self.b), "--artifact", "x.gds:gds"]
        with io.StringIO() as buf:
            sys.stdout, old = buf, sys.stdout
            try:
                self.assertEqual(C.main(args), 0)
                (self.b / "x.gds").write_bytes(self.base[:-4] + b"\x00\x00\x00\x00")  # drop ENDLIB
                self.assertEqual(C.main(args), 1)
            finally:
                sys.stdout = old


# --------------------------- LVS-reference provenance pin (issue #329)
class LvsReferenceProvenancePin(unittest.TestCase):
    """The committed array-level LVS reference netlist pins the sha256 of
    design/gain_cell_2t.spice in its header. build_lvs_reference() is a pure
    function of (n_rows, n_cols, source_spice_path, source_hash) -- no klt,
    KLayout or PDK -- so re-rendering it with the hash computed from the live
    netlist at test time (never a literal) and byte-comparing against the
    committed file catches a stale pin the moment the design netlist moves
    without a regeneration."""

    def test_committed_lvs_reference_pins_the_live_design_hash(self):
        # 4x4: layout/generate_array.sh's N_ROWS/N_COLS defaults -- the size
        # of the committed array (TOP names it) and the dimensions its
        # LVS-reference emit passes (generate_array.sh:175-178).
        src = REPO / "design" / "gain_cell_2t.spice"
        live_hash = sha256_hex(src)
        want = A.build_lvs_reference(4, 4, "../design/gain_cell_2t.spice", live_hash)
        got = (HERE / "gain_cell_2t_array.lvs_reference.spice").read_text()
        self.assertEqual(
            got, want,
            "gain_cell_2t_array.lvs_reference.spice is stale: re-run "
            "layout/generate_array.sh (or its --emit lvs-reference step)")


# ----------------------- shared emitter helpers (issue #490)
class SharedEmitterHelpers(unittest.TestCase):
    """array_topology.py is the one emitter of the `gen-compose` routing
    block, the `klt lvs` request dict and the plain-element 2T-array
    .SUBCKT netlist; sense_latch_topology.py and layout/compact/gen_compact.py
    import those helpers instead of carrying copies (issue #490). The
    committed request files are byte-pinned here against the helpers' output
    through the generate_*.sh recipes, and the module itself is pinned
    stdlib-only with no sibling import, since generate_array.sh /
    extract_array_parasitics.sh copy it ALONE into a scratch directory."""

    ARRAY_MOS_REPORT = HERE / "gain_cell_2t_array_mos.json"
    ARRAY_LVS_REQUEST = HERE / "gain_cell_2t_array.lvs.request.json"
    LATCH_LVS_REQUEST = HERE / "sense_latch.lvs.request.json"

    @staticmethod
    def run_isolated(script: Path, *args: str, cwd: Path) -> bytes:
        r = subprocess.run([sys.executable, "-I", str(script), *args], cwd=cwd, capture_output=True)
        assert (r.returncode, r.stderr) == (0, b""), r.stderr.decode()
        return r.stdout

    def test_compose_routing_is_copied_never_aliased(self):
        want = {"layer_role": "metal", "width_um": 0.17, "cross_block_layer_role": "metal2"}
        self.assertEqual(A.COMPOSE_ROUTING, want)
        self.assertEqual(list(A.COMPOSE_ROUTING), list(want))
        parsed = L.parse_sense_latch_spice(str(REPO / "design" / "sense_latch.spice"))
        reports = {b: L.load_block_report(str(HERE / L._report_name(b))) for b in L.BLOCKS}
        requests = {
            "array": A.build_compose_request(4, 4, str(self.ARRAY_MOS_REPORT)),
            "sense_latch": L.build_compose_request(reports, parsed),
        }
        for consumer, req in requests.items():
            with self.subTest(consumer=consumer):
                self.assertEqual(req["routing"], want)
                self.assertIsNot(req["routing"], A.COMPOSE_ROUTING)
                req["routing"]["width_um"] = 99.0
                req["routing"]["layer_role"] = "mutated"
                req["routing"].clear()
        self.assertEqual(A.COMPOSE_ROUTING, want)

    def test_lvs_request_dict_is_a_fresh_dict_in_the_committed_key_order(self):
        first = A.lvs_request_dict("a.gds", "a_layout_0", "a.lvs_reference.spice", "a")
        second = A.lvs_request_dict("a.gds", "a_layout_0", "a.lvs_reference.spice", "a")
        self.assertIsNot(first, second)
        self.assertIsNot(first["layout"], second["layout"])
        self.assertIsNot(first["reference"], second["reference"])
        first["layout"]["top"] = "mutated"
        first["reference"]["netlist"] = "mutated"
        first["extra"] = True
        self.assertEqual(json.dumps(second, indent=2) + "\n",
                         '{\n  "layout": {\n    "file": "a.gds",\n    "deck": "sky130",\n'
                         '    "top": "a_layout_0"\n  },\n  "reference": {\n'
                         '    "netlist": "a.lvs_reference.spice",\n    "top": "a"\n  }\n}\n')

    def test_render_array_subckt_renders_the_topology_behind_the_callers_header(self):
        header = ["* caller header"]
        want = ("* caller header\n"
                ".SUBCKT t wl_0 wl_1 rwl_0 rwl_1 bl_0 bl_1 rbl_0 rbl_1\n"
                "M_WR_0_0 sn_0_0 wl_0 bl_0 GND nfet L=0.15U W=0.42U\n"
                "M_RD_0_0 rbl_0 sn_0_0 rwl_0 GND nfet L=0.15U W=0.42U\n"
                "M_WR_0_1 sn_0_1 wl_0 bl_1 GND nfet L=0.15U W=0.42U\n"
                "M_RD_0_1 rbl_1 sn_0_1 rwl_0 GND nfet L=0.15U W=0.42U\n"
                "M_WR_1_0 sn_1_0 wl_1 bl_0 GND nfet L=0.15U W=0.42U\n"
                "M_RD_1_0 rbl_0 sn_1_0 rwl_1 GND nfet L=0.15U W=0.42U\n"
                "M_WR_1_1 sn_1_1 wl_1 bl_1 GND nfet L=0.15U W=0.42U\n"
                "M_RD_1_1 rbl_1 sn_1_1 rwl_1 GND nfet L=0.15U W=0.42U\n"
                ".ENDS t\n")
        self.assertEqual(A.render_array_subckt(2, 2, "t", header), want)
        self.assertEqual(header, ["* caller header"])
        for rows, cols in ((0, 2), (2, 0)):
            with self.subTest(rows=rows, cols=cols), self.assertRaises(ValueError):
                A.render_array_subckt(rows, cols, "t", header)

    def test_committed_lvs_requests_are_byte_identical(self):
        # generate_array.sh's --emit lvs-request arguments (4x4 = N_ROWS/N_COLS defaults)
        array = json.dumps(A.build_lvs_request(4, 4, "gain_cell_2t_array.gds", TOP,
                                               "gain_cell_2t_array.lvs_reference.spice"), indent=2) + "\n"
        self.assertEqual(array.encode(), self.ARRAY_LVS_REQUEST.read_bytes())
        latch = json.dumps(L.build_lvs_request("sense_latch.lvs_reference.spice"), indent=2) + "\n"
        self.assertEqual(latch.encode(), self.LATCH_LVS_REQUEST.read_bytes())

    def test_committed_compose_requests_are_byte_identical_to_the_scripts_recipes(self):
        # layout/generate_array.sh:160-162 runs `python3 array_topology.py --emit compose-request
        # --mos-report gain_cell_2t_array_mos.json` from the layout directory
        array = self.run_isolated(HERE / "array_topology.py", "--rows", "4", "--cols", "4",
                                  "--emit", "compose-request", "--mos-report", "gain_cell_2t_array_mos.json",
                                  cwd=HERE)
        self.assertEqual(array, (HERE / "gain_cell_2t_array.layout.request.json").read_bytes())
        # layout/generate_sense_latch.sh:130-131 runs `python3 -I sense_latch_topology.py --emit
        # compose-request` from the repo root with --reports-dir ${OUT_DIR}
        latch = self.run_isolated(HERE / "sense_latch_topology.py", "--emit", "compose-request",
                                  "--source-spice", "design/sense_latch.spice", "--reports-dir", str(HERE),
                                  cwd=REPO)
        self.assertEqual(latch, (HERE / "sense_latch.layout.request.json").read_bytes())

    def test_array_topology_imports_stdlib_only(self):
        tree = ast.parse((HERE / "array_topology.py").read_text())
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                roots.add(node.module.split(".")[0])
        self.assertLessEqual(roots, {"__future__", "argparse", "json", "sys", "typing"})

    def test_array_topology_alone_runs_every_emit_mode_under_isolated_python(self):
        with tempfile.TemporaryDirectory() as td:
            scratch = Path(td)
            shutil.copy2(HERE / "array_topology.py", scratch / "array_topology.py")
            ports = []
            for r in range(2):
                for c in range(2):
                    ports.append({"name": f"U{A.mos_idx(2, r, c, False)}_D", "x_um": 1.0 * c, "y_um": 0.0})
                    ports.append({"name": f"U{A.mos_idx(2, r, c, True)}_G", "x_um": 1.0 * c + 0.5, "y_um": 1.0 * r})
            (scratch / "mos.json").write_text(json.dumps({"ports": ports}))
            self.assertEqual(sorted(p.name for p in scratch.glob("*.py")), ["array_topology.py"])

            def emit(*args: str) -> bytes:
                return self.run_isolated(scratch / "array_topology.py", "--rows", "2", "--cols", "2", *args,
                                         cwd=scratch)

            self.assertEqual(emit("--emit", "gen-params"),
                             (json.dumps(A.build_gen_request(2, 2), indent=2) + "\n").encode())
            compose = json.loads(emit("--emit", "compose-request", "--mos-report", "mos.json"))
            want = A.build_compose_request(2, 2, str(scratch / "mos.json"))
            want["blocks"][0]["generator_report"] = "mos.json"
            self.assertEqual(compose, want)
            self.assertEqual(compose["routing"], A.COMPOSE_ROUTING)
            self.assertEqual(emit("--emit", "lvs-reference",
                                  "--source-spice", "../design/gain_cell_2t.spice", "--source-hash", "abc"),
                             A.build_lvs_reference(2, 2, "../design/gain_cell_2t.spice", "abc").encode())
            self.assertEqual(emit("--emit", "lvs-request", "--gds-path", "a.gds", "--top-cell", "a_layout_0",
                                  "--reference-path", "a.spice"),
                             (json.dumps(A.build_lvs_request(2, 2, "a.gds", "a_layout_0", "a.spice"), indent=2)
                              + "\n").encode())

    def test_consumers_run_under_isolated_python_from_any_working_directory(self):
        # layout/generate_sense_latch.sh:163 runs `python3 -I ${LAYOUT_DIR}/sense_latch_topology.py
        # --emit lvs-request` with no cwd of its own; layout/compact/generate.sh:43 runs
        # `${PY} -I ${HERE}/gen_compact.py`. Under -I no script directory is on sys.path, so
        # each must find array_topology.py by itself.
        with tempfile.TemporaryDirectory() as td:
            latch = self.run_isolated(HERE / "sense_latch_topology.py", "--emit", "lvs-request", cwd=Path(td))
            self.assertEqual(latch, self.LATCH_LVS_REQUEST.read_bytes())
            self.run_isolated(HERE / "compact" / "gen_compact.py", "--help", cwd=Path(td))


# --------------------------- latch provenance pin (issue #387)
class SenseLatchReferenceProvenancePin(unittest.TestCase):
    """The committed sense-latch LVS reference netlist pins the sha256 of
    design/sense_latch.spice in its header and is generated -- never
    hand-transcribed -- by sense_latch_topology.build_lvs_reference, a pure
    function of (source text, source hash) with no klt/KLayout/PDK. Tests
    here re-render it with the hash computed from the live netlist at test
    time and byte-compare against the committed file (the array's
    LvsReferenceProvenancePin pattern, extended per issue #387), then pin
    the derivation contract itself: a matched-pair W edit in the source
    follows into both the generation inputs and the reference, a
    comment-only edit still invalidates the committed reference through
    the hash, and a topology edit is refused outright."""

    def render(self, text: str, path: str = "design/sense_latch.spice") -> str:
        src = self.dir / "sense_latch.spice"
        src.write_text(text)
        parsed = L.parse_sense_latch_spice(str(src))
        live_hash = sha256_hex(src)
        return L.build_lvs_reference(path, live_hash, parsed), parsed

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.dir = Path(self._d.name)
        self.live = (REPO / "design" / "sense_latch.spice").read_text()

    def tearDown(self):
        self._d.cleanup()

    def test_committed_lvs_reference_pins_the_live_design_hash(self):
        src = REPO / "design" / "sense_latch.spice"
        parsed = L.parse_sense_latch_spice(str(src))
        live_hash = sha256_hex(src)
        want = L.build_lvs_reference("design/sense_latch.spice", live_hash, parsed)
        got = (HERE / "sense_latch.lvs_reference.spice").read_text()
        self.assertEqual(
            got, want,
            "sense_latch.lvs_reference.spice is stale: re-run "
            "layout/generate_sense_latch.sh (or its --emit lvs-reference step)")

    def test_pair_w_edit_follows_into_gen_params_and_reference(self):
        # XMP1/XMP2 are the only pfet_01v8 W=2 cards (XMNF is an nfet), so
        # this replacement edits exactly the matched pmos pair.
        mutated = self.live.replace(
            "sky130_fd_pr__pfet_01v8 L=0.15 W=2 nf=1",
            "sky130_fd_pr__pfet_01v8 L=0.15 W=2.5 nf=1")
        self.assertEqual(mutated.count("W=2.5"), 2, "mutation must touch both pair devices")
        rendered, parsed = self.render(mutated)
        self.assertEqual(L.build_gen_params(parsed["devices"], "ppair")["w_um"], 2.5)
        self.assertIn("M_XMP1 rbl ref vp vdd pfet L=0.15U W=2.5U", rendered)
        self.assertIn("M_XMP2 ref rbl vp vdd pfet L=0.15U W=2.5U", rendered)
        # an untouched block keeps its own W
        self.assertEqual(L.build_gen_params(parsed["devices"], "header")["w_um"], 4)

    def test_comment_only_edit_invalidates_the_reference_through_the_hash(self):
        rendered_live, _ = self.render(self.live)
        rendered_comment, _ = self.render(self.live + "* a comment-only edit\n")
        committed = (HERE / "sense_latch.lvs_reference.spice").read_text()
        self.assertEqual(rendered_live, committed)
        self.assertNotEqual(rendered_comment, committed,
                            "a comment-only source edit must invalidate the committed reference")

    def test_topology_edits_are_refused(self):
        # break the cross-coupling: XMN2's gate onto its own drain's net
        broken = self.live.replace("XMN2 ref rbl vn GND", "XMN2 ref ref vn GND", 1)
        with self.assertRaises(ValueError):
            self.render(broken)
        # and a missing device
        dropped = "\n".join(ln for ln in self.live.splitlines() if not ln.startswith("XMPH"))
        with self.assertRaises(ValueError):
            self.render(dropped)
        # swapped XMP1/XMP2 drains violate U0/U1 vertical alignment with npair
        swapped_p = (
            self.live
            .replace("XMP1 rbl ref vp vdd", "XMP1 ref rbl vp vdd", 1)
            .replace("XMP2 ref rbl vp vdd", "XMP2 rbl ref vp vdd", 1)
        )
        with self.assertRaisesRegex(ValueError, "U0/U1 order"):
            self.render(swapped_p)
        # shorted enables (en == enb)
        shorted_en = (
            self.live
            .replace("XMPH vp enb vdd vdd", "XMPH vp en vdd vdd", 1)
        )
        with self.assertRaisesRegex(ValueError, "pairwise distinct"):
            self.render(shorted_en)
        # asymmetric matched-pair sizing
        asym = self.live.replace(
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1",
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1.5 nf=1",
            1,
        )
        with self.assertRaisesRegex(ValueError, "must share W/L"):
            self.render(asym)

    def test_unsupported_device_cards_and_models_are_refused(self):
        # seventh device with an unrecognized sky130 model
        lvt = (
            self.live
            + "XLOAD rbl ref vn GND sky130_fd_pr__nfet_01v8_lvt L=0.15 W=1 nf=1 mult=1 m=1\n"
        )
        with self.assertRaisesRegex(ValueError, r"XLOAD.*sky130_fd_pr__nfet_01v8_lvt"):
            self.render(lvt)
        # passive/non-X device card
        cap = self.live + "C1 rbl GND 10f\n"
        with self.assertRaisesRegex(ValueError, "C1"):
            self.render(cap)
        # seventh device with an otherwise-supported model
        extra_nfet = (
            self.live
            + "XLOAD rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 mult=1 m=1\n"
        )
        with self.assertRaisesRegex(ValueError, "XLOAD"):
            self.render(extra_nfet)
        # unexpected SPICE directive
        directive = self.live + ".param foo=1\n"
        with self.assertRaisesRegex(ValueError, r"\.param"):
            self.render(directive)

    def test_unsupported_fingers_and_multiplicities_are_refused(self):
        nf2 = self.live.replace(
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1",
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=2",
            1,
        )
        with self.assertRaisesRegex(ValueError, r"XMN1.*nf=2"):
            self.render(nf2)

        mult2 = self.live.replace(
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29\n"
            "+ nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1",
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29\n"
            "+ nrs=0.29 sa=0 sb=0 sd=0 mult=2 m=2",
            1,
        )
        with self.assertRaisesRegex(ValueError, r"XMN1.*mult=2"):
            self.render(mult2)

        m2 = self.live.replace(
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29\n"
            "+ nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1",
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29\n"
            "+ nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=2",
            1,
        )
        with self.assertRaisesRegex(ValueError, r"XMN1.*m=2"):
            self.render(m2)

        unknown_param = self.live.replace(
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1",
            "XMN1 rbl ref vn GND sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1 par=2",
            1,
        )
        with self.assertRaisesRegex(ValueError, r"XMN1.*par=2"):
            self.render(unknown_param)

    def test_committed_compose_request_renders_from_the_committed_block_reports(self):
        parsed = L.parse_sense_latch_spice(str(REPO / "design" / "sense_latch.spice"))
        reports = {b: L.load_block_report(str(HERE / L._report_name(b))) for b in L.BLOCKS}
        want = L.build_compose_request(reports, parsed)
        got = json.loads((HERE / "sense_latch.layout.request.json").read_text())
        self.assertEqual(got, want,
                         "sense_latch.layout.request.json is stale: re-run "
                         "layout/generate_sense_latch.sh (or its --emit compose-request step)")

    def test_swapped_enable_changes_compose_request_pins(self):
        swapped = (
            self.live
            .replace("XMNF vn en GND GND", "XMNF vn enb GND GND", 1)
            .replace("XMPH vp enb vdd vdd", "XMPH vp en vdd vdd", 1)
        )
        _, parsed = self.render(swapped)
        reports = {b: L.load_block_report(str(HERE / L._report_name(b))) for b in L.BLOCKS}
        req = L.build_compose_request(reports, parsed)
        committed = json.loads((HERE / "sense_latch.layout.request.json").read_text())
        self.assertNotEqual(req, committed)
        self.assertEqual(
            req["pins"],
            [
                {"net": "enb", "block": "footer", "port": "U0_G"},
                {"net": "en", "block": "header", "port": "U0_G"},
            ],
        )

    def _canonical_extract_report(self) -> dict:
        # Matches the committed klt extract output (including D/S order
        # swapped on M$2 and M$5 to prove unordered S/D matching works).
        return {
            "device_count": 6,
            "device_counts": {"nfet": 3, "pfet": 3},
            "devices": [
                {"name": "$1", "class": "nfet", "nets": {"d": "rbl", "g": "ref", "s": "vn", "b": "GND"}, "params": {"w_um": 1.0, "l_um": 0.15}},
                {"name": "$2", "class": "nfet", "nets": {"d": "vn", "g": "rbl", "s": "ref", "b": "GND"}, "params": {"w_um": 1.0, "l_um": 0.15}},
                {"name": "$3", "class": "nfet", "nets": {"d": "vn", "g": "en", "s": "GND", "b": "GND"}, "params": {"w_um": 2.0, "l_um": 0.15}},
                {"name": "$4", "class": "pfet", "nets": {"d": "rbl", "g": "ref", "s": "vp", "b": "vdd"}, "params": {"w_um": 2.0, "l_um": 0.15}},
                {"name": "$5", "class": "pfet", "nets": {"d": "vp", "g": "rbl", "s": "ref", "b": "vdd"}, "params": {"w_um": 2.0, "l_um": 0.15}},
                {"name": "$6", "class": "pfet", "nets": {"d": "vp", "g": "enb", "s": "vdd", "b": "vdd"}, "params": {"w_um": 4.0, "l_um": 0.15}},
            ],
        }

    def _run_extract_check(self, report: dict, spice_text: str | None = None) -> list[str]:
        if spice_text is None:
            parsed = L.parse_sense_latch_spice(str(REPO / "design" / "sense_latch.spice"))
        else:
            _, parsed = self.render(spice_text)
        ext_path = self.dir / "extract.json"
        ext_path.write_text(json.dumps(report))
        return L.check_extract(str(ext_path), parsed)

    def test_extract_check_accepts_canonical_and_rejects_terminal_and_width_mutations(self):
        base = self._canonical_extract_report()
        self.assertEqual(self._run_extract_check(base), [])

        # Tie M$1's gate to its own drain (rbl instead of ref)
        tied = json.loads(json.dumps(base))
        tied["devices"][0]["nets"]["g"] = "rbl"
        probs = self._run_extract_check(tied)
        self.assertTrue(probs, "gate tied to drain must fail check_extract")
        self.assertTrue(any("XMN1" in p for p in probs), probs)

        # Wrong footer width (1.0um matches XMN1/XMN2 class+width, not XMNF's 2.0um)
        wrong_w = json.loads(json.dumps(base))
        wrong_w["devices"][2]["params"]["w_um"] = 1.0
        probs = self._run_extract_check(wrong_w)
        self.assertTrue(probs, "incorrect footer width must fail check_extract")
        self.assertTrue(any("XMNF" in p and "W=2.0" in p for p in probs), probs)

        # Swapped footer/header enables in extracted report
        swapped_ext = json.loads(json.dumps(base))
        swapped_ext["devices"][2]["nets"]["g"] = "enb"
        swapped_ext["devices"][5]["nets"]["g"] = "en"
        probs = self._run_extract_check(swapped_ext)
        self.assertTrue(probs, "swapped enables in extract must fail check_extract")
        self.assertTrue(any("XMNF" in p for p in probs) and any("XMPH" in p for p in probs), probs)

        # Canonical extract checked against a schematic with swapped enables
        swapped_sch = (
            self.live
            .replace("XMNF vn en GND GND", "XMNF vn enb GND GND", 1)
            .replace("XMPH vp enb vdd vdd", "XMPH vp en vdd vdd", 1)
        )
        probs = self._run_extract_check(base, spice_text=swapped_sch)
        self.assertTrue(probs, "canonical extract against swapped-enable schematic must fail")

    def test_generate_sense_latch_xor_fallback_uses_pinned_check_python(self):
        text = (HERE / "generate_sense_latch.sh").read_text()
        self.assertIn('"${KLT_CHECK_PYTHON}" -I "${LAYOUT_DIR}/xor_layout_geometry.py"', text)
        self.assertNotRegex(text, r"python3\s+-I\s+.*xor_layout_geometry\.py")


# ----------------------------------------------------- toolchain guard
CFG = T.load_config()


def fake_toolchain(root: Path, *, commit: str, klayout: str, version: str, with_klt: bool = True) -> Path:
    """A fake interpreter that answers the identity probe, plus a fake klt."""
    bindir = root / "bin"
    bindir.mkdir(parents=True)
    klt = bindir / "klt"
    if with_klt:
        klt.write_text("#!/bin/sh\necho \"fake klt $*\" >&2\nexit 97\n")
        klt.chmod(klt.stat().st_mode | stat.S_IEXEC)
    ident = {
        "python_executable": str(bindir / "python"), "python_version": "3.x",
        "klayout_tools_version": version, "klayout_tools_commit": commit,
        "klayout_tools_url": "https://github.com/2AMLogic/klayout-tools",
        "klayout_version": klayout, "errors": [],
        "klt_path": str(klt) if with_klt else None,
    }
    py = bindir / "python"
    py.write_text("#!/bin/sh\ncat <<'EOF'\n" + json.dumps(ident) + "\nEOF\n")
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    return py


def pinned(role: str, **over) -> dict:
    rc = CFG["toolchains"][role]
    kw = {"commit": rc["klayout_tools"].get("commit"), "klayout": rc["klayout"],
          "version": rc["klayout_tools"]["package_version"]}
    kw.update(over)
    return kw


def fake_pdk(root: Path, commit: str) -> tuple[str, str]:
    d = root / "pdk" / "sky130A"
    d.mkdir(parents=True)
    (d / "SOURCES").write_text(f"open_pdks {commit}\nmagic deadbeef\n")
    return str(root / "pdk"), "sky130A"


class ToolchainGuard(Tmp):
    def test_config_pins(self):
        gen, chk = CFG["toolchains"]["generation"], CFG["toolchains"]["check"]
        # since #244 both roles are PyPI release pins (no git commit)
        self.assertNotIn("commit", gen["klayout_tools"])
        self.assertNotIn("commit", chk["klayout_tools"])
        for rc in (gen, chk):
            self.assertRegex(rc["klayout"], r"^\d+\.\d+\.\d+$")
            self.assertRegex(rc["klayout_tools"]["package_version"], r"^\d+\.\d+\.\d+$")
        # The two pins are independent (the module docstring: "kept separate on purpose").
        # They coincided from #244 until #275, which moved `check` to 0.9.1 and left
        # `generation` at 0.8.0 because klt 0.9.1's `gen mos_array` renames the emitted
        # sub-PCell structure, so it no longer reproduces the committed GDS byte-for-byte
        # (identical geometry, different bytes). So instead of asserting they are equal,
        # require the generation pin to carry its own reproduction evidence in `verified`,
        # and -- when the pins differ -- to say why.
        self.assertIn(gen["klayout_tools"]["package_version"], gen["verified"])
        self.assertIn("byte-for-byte", gen["verified"])
        if gen["klayout_tools"]["package_version"] != chk["klayout_tools"]["package_version"]:
            self.assertIn(chk["klayout_tools"]["package_version"], gen["verified"],
                          "generation pin differs from the check pin: `verified` must say why")

    # Prose containment (above) cannot tell a measured justification from a
    # plausible sentence. Issue #284 put a committed artifact behind the
    # geometry half of that sentence; this binds the field to it, so the
    # divergence rests on evidence that goes stale loudly rather than quietly.
    # Stdlib only, and never computes the XOR: .github/workflows/evidence-checks.yml
    # runs this file under a bare `python3 -I`, which has no `klayout`.
    def test_generation_pin_divergence_cites_the_xor_evidence_record(self):
        gen, chk = CFG["toolchains"]["generation"], CFG["toolchains"]["check"]
        cited = re.findall(r"layout/results/[A-Za-z0-9._+-]+\.json", gen["verified"])
        self.assertTrue(cited, "`verified` cites no layout/results/ evidence record")
        records = {}
        for rel in cited:
            path = REPO / rel
            self.assertTrue(path.is_file(), f"`verified` cites {rel}, which does not exist")
            try:
                records[rel] = json.loads(path.read_text())
            except ValueError as exc:
                self.fail(f"`verified` cites {rel}, which does not parse as JSON: {exc}")

        if gen["klayout_tools"]["package_version"] == chk["klayout_tools"]["package_version"]:
            return  # pins agree: byte-for-byte reproduction is the whole claim

        xor = [(rel, r) for rel, r in records.items() if "geometry XOR" in r.get("kind", "")]
        self.assertEqual(len(xor), 1, "the pins differ: `verified` must cite exactly one geometry-XOR "
                                      f"evidence record (cited: {sorted(records)})")
        rel, rec = xor[0]

        # Whatever the verdict, the enumeration, bbox and label set are
        # compared over the asserted set, and every drawn pair reports its
        # counts and an explicit XOR figure -- never an absent key.
        self.assertIs(rec["enumeration"]["match"], True, rel)
        self.assertIs(rec["bbox"]["match"], True, rel)
        self.assertIs(rec["labels"]["match"], True, rel)
        self.assert_xor_citation(rec, gen["verified"], rel)

        drawn = rec["enumeration"]["in_committed"]
        self.assertEqual(sorted(drawn), sorted(rec["enumeration"]["expected"]), rel)
        for pair in drawn:
            self.assertIn(pair, gen["verified"], f"`verified` does not name drawn layer {pair} from {rel}")
        for pair in (p["layer_texttype"] for p in rec["labels"]["pairs"]):
            self.assertNotIn(pair, drawn, f"{rel}: label pair {pair} counted among the drawn layers")

        # The record is about THIS committed GDS and THESE two pins. Regenerate
        # the array or move a pin and the citation fails instead of going quietly
        # stale.
        committed = rec["streams"]["committed"]
        self.assertEqual(committed["path"], "layout/gain_cell_2t_array.gds", rel)
        digest = sha256_prefixed(REPO / committed["path"])
        self.assertEqual(committed["sha256"], digest,
                         f"{rel} measured a different {committed['path']} than the committed one")
        self.assertEqual(rec["toolchains"]["committed"]["klayout_tools_version"],
                         gen["klayout_tools"]["package_version"], rel)
        self.assertEqual(rec["toolchains"]["regenerated"]["klayout_tools_version"],
                         chk["klayout_tools"]["package_version"], rel)
        for role in ("committed", "regenerated"):
            self.assertEqual(rec["toolchains"][role]["klayout_version"], gen["klayout"], rel)
        self.assertEqual(rec["pdk"]["pin"]["open_pdks_commit"], CFG["pdk"]["open_pdks_commit"], rel)
        self.assertEqual(rec["top_cell"], TOP, rel)

        # Committed evidence must not embed somebody's host paths.
        self.assertNotRegex((REPO / rel).read_text(), r"/home/|/Users/|/tmp/|/var/folders",
                            f"{rel} embeds an absolute host path")

    def assert_xor_citation(self, rec, verified, rel):
        differing = []
        for entry in rec["layers"]:
            for key in ("layer_datatype", "committed_polygons", "regenerated_polygons",
                        "xor_polygons", "xor_area_dbu2", "xor_area_um2", "xor_empty"):
                self.assertIn(key, entry, f"{rel}: layer entry missing {key}: {entry}")
            pair = entry["layer_datatype"]
            empty = entry["xor_polygons"] == 0
            self.assertIs(entry["xor_empty"], empty, f"{rel}: {pair} XOR polygon count")
            for area in ("xor_area_dbu2", "xor_area_um2"):
                self.assertEqual(entry[area] == 0, empty, f"{rel}: {pair} {area}")
            if not empty:
                differing.append((pair, f"{entry['xor_area_um2']:.4f}"))

        drawn = rec["enumeration"]["in_committed"]
        self.assertCountEqual([entry["layer_datatype"] for entry in rec["layers"]], drawn, rel)
        self.assertIs(rec["xor_empty_on_every_drawn_layer"], not differing,
                      f"{rel}: XOR summary disagrees with per-layer measurements")
        self.assertEqual(rec["result"], "not-equivalent" if differing else "equivalent",
                         f"{rel}: XOR verdict disagrees with per-layer measurements")

        # Match whole measurement clauses so the enumeration cannot supply the layer name.
        claims = re.findall(r"\blayer (\d+/\d+) has (\d+\.\d+) um\^2 total XOR\b", verified)
        self.assertCountEqual(claims, differing, f"{rel}: total XOR cited for the wrong layer or area")
        empty_claim = r"XOR empty on all (\d+) drawn layers"
        if differing:
            self.assertTrue(rec["problems"], rel)
            self.assertNotRegex(verified, empty_claim)
            count_pattern = r"(\d+) drawn layers"
        else:
            self.assertEqual(rec["problems"], [], rel)
            count_pattern = empty_claim
        stated = re.search(count_pattern, verified)
        self.assertIsNotNone(stated, f"{rel}: missing drawn-layer count for {rec['result']} XOR")
        self.assertEqual(int(stated.group(1)), len(drawn),
                         f"`verified` says {stated.group(1)} drawn layers, {rel} enumerates {len(drawn)}")
        if differing:
            # Bind the empty-pair clause too, in the same whole-clause style:
            # the enumeration can supply neither the phrase nor its count.
            empty_stated = re.search(r"The other (\d+) pairs XOR empty\b", verified)
            self.assertIsNotNone(
                empty_stated,
                f"`verified` does not say how many of {rel}'s drawn pairs XOR empty")
            self.assertEqual(
                int(empty_stated.group(1)), len(drawn) - len(differing),
                f"`verified` says {empty_stated.group(1)} pairs XOR empty, "
                f"{rel} measures {len(drawn) - len(differing)} of {len(drawn)}")

    def test_nonempty_xor_citation_negative_controls(self):
        rel = "layout/results/geometry_xor_klt0.9.2_vs_committed_20261121.json"
        rec = json.loads((REPO / rel).read_text())
        drawn = ", ".join(rec["enumeration"]["in_committed"])
        verified = (f"10 drawn layers ({drawn}). Only layer 95/20 has 0.2336 um^2 total XOR. "
                    f"The other 9 pairs XOR empty.")
        self.assert_xor_citation(rec, verified, rel)

        with self.assertRaisesRegex(AssertionError, "total XOR"):
            self.assert_xor_citation(rec, verified.replace("layer 95/20", "layer 94/20"), rel)
        with self.assertRaisesRegex(AssertionError, "XOR verdict"):
            self.assert_xor_citation({**rec, "result": "inconclusive"}, verified, rel)
        with self.assertRaisesRegex(AssertionError, "XOR summary"):
            self.assert_xor_citation({**rec, "xor_empty_on_every_drawn_layer": True}, verified, rel)
        with self.assertRaisesRegex(AssertionError, "pairs XOR empty"):
            self.assert_xor_citation(rec, verified.replace("The other 9 pairs", "The other 3 pairs"), rel)
        with self.assertRaisesRegex(AssertionError, "pairs XOR empty"):
            self.assert_xor_citation(rec, verified.replace(" The other 9 pairs XOR empty", ""), rel)

    def test_check_pin_matches_signoff_workflow(self):
        wf = (REPO / ".github" / "workflows" / "signoff.yml").read_text()
        ver = re.search(r"KLT_VERSION:\s*\"?(\d+\.\d+\.\d+)\"?\s*$", wf, re.M).group(1)
        self.assertEqual(CFG["toolchains"]["check"]["klayout_tools"]["package_version"], ver)
        self.assertIn("klayout-tools==${KLT_VERSION}", wf)

    def test_pdk_pin_matches_evidence_common(self):
        sys.path.insert(0, str(REPO / "sim"))
        import _evidence_common as E
        self.assertEqual(CFG["pdk"]["open_pdks_commit"], E.PDK_OPEN_PDKS_COMMIT)
        self.assertEqual(CFG["pdk"]["variant"], E.DEFAULT_PDK_VARIANT)
        self.assertIn(E.PDK_OPEN_PDKS_COMMIT, (REPO / "docs" / "pdk-pin.md").read_text())

    def test_both_scripts_use_the_shared_pin_not_path_klt(self):
        for name in ("generate_array.sh", "extract_array_parasitics.sh", "generate_sense_latch.sh"):
            text = (HERE / name).read_text()
            self.assertTrue("generation_toolchain.py\" preflight --role generation --role check --pdk" in text,
                            f"{name} does not run the shared preflight")
            code = [ln for ln in text.splitlines() if not ln.lstrip().startswith(("#", "echo "))]
            for ln in code:
                self.assertNotRegex(ln, r"(^|[\s(])klt (gen|gen-compose|drc|lvs|erc)\b", f"{name}: bare klt: {ln}")
            self.assertNotIn("2dd24b09", text, f"{name} duplicates the pin literal")
            self.assertNotIn("klayout-tools==0.", text, f"{name} duplicates the pin literal")

    def test_matching_identity(self):
        py = fake_toolchain(self.dir / "g", **pinned("generation"))
        ident, err = T.probe(str(py))
        self.assertIsNone(err)
        self.assertEqual(T.identity_problems(CFG["toolchains"]["generation"], ident), [])

    def test_mismatched_commit_klayout_and_missing_klt(self):
        py = fake_toolchain(self.dir / "g", **pinned("generation", commit="0" * 40, klayout="0.30.10"),
                            with_klt=False)  # a git install where a release is pinned
        ident, _ = T.probe(str(py))
        problems = T.identity_problems(CFG["toolchains"]["generation"], ident)
        joined = "\n".join(problems)
        self.assertIn(f"klayout-tools is a git install ({'0' * 40})", joined)
        self.assertIn("klayout (KLayout Python module) version: expected 0.30.12, actual 0.30.10", joined)
        self.assertIn("no executable `klt`", joined)

    def test_old_generation_revision_is_rejected(self):
        # the pre-#244 generation pin (0.4.0 git revision) must no longer pass
        py = fake_toolchain(self.dir / "o", **pinned("generation", commit="2dd24b09e7569581297aabf9738594e9791210f1",
                                                     version="0.4.0"))
        ident, _ = T.probe(str(py))
        self.assertTrue(T.identity_problems(CFG["toolchains"]["generation"], ident))

    def test_check_release_pin_rejects_git_install_and_wrong_version(self):
        chk = CFG["toolchains"]["check"]
        ok = T.probe(str(fake_toolchain(self.dir / "ok", **pinned("check"))))[0]
        self.assertEqual(T.identity_problems(chk, ok), [])
        git = T.probe(str(fake_toolchain(self.dir / "git", **pinned("check", commit="2" * 40))))[0]
        self.assertTrue(any("git install" in p for p in T.identity_problems(chk, git)))
        old = T.probe(str(fake_toolchain(self.dir / "old", **pinned("check", version="0.6.0"))))[0]
        self.assertTrue(any("package version: expected" in p for p in T.identity_problems(chk, old)))
        self.assertEqual(T.requirement_specs(chk)[0], f"klayout-tools=={chk['klayout_tools']['package_version']}")

    def test_absent_interpreter(self):
        ident, err = T.probe(str(self.dir / "nope" / "bin" / "python"))
        self.assertIsNone(ident)
        self.assertIn("interpreter not found", err)

    def test_preflight_diagnostics(self):
        env = {"GCEDRAM_TOOLCHAIN_DIR": str(self.dir / "empty"),
               "GCEDRAM_KLT_CHECK_PYTHON": str(fake_toolchain(self.dir / "c", **pinned("check")))}
        out, err = io.StringIO(), io.StringIO()
        rc = T.preflight(["generation", "check"], False, CFG, env, out, err)
        self.assertEqual(rc, T.EXIT_TOOLCHAIN)
        self.assertEqual(out.getvalue(), "")  # nothing for the caller to eval
        e = err.getvalue()
        self.assertIn("generation toolchain unavailable or mismatched", e)
        self.assertIn("interpreter not found", e)
        self.assertIn("generation_toolchain.py install --role generation", e)
        gen_version = CFG["toolchains"]["generation"]["klayout_tools"]["package_version"]
        self.assertIn(f"klayout-tools=={gen_version}", e)
        self.assertNotIn("check toolchain", e)
        self.assertIn("No artifacts were written.", e)

    def test_preflight_success_prints_assignments(self):
        env = {"GCEDRAM_KLT_GENERATION_PYTHON": str(fake_toolchain(self.dir / "g", **pinned("generation"))),
               "GCEDRAM_KLT_CHECK_PYTHON": str(fake_toolchain(self.dir / "c", **pinned("check")))}
        pdk_root, pdk = fake_pdk(self.dir, CFG["pdk"]["open_pdks_commit"])
        env.update(PDK_ROOT=pdk_root, PDK=pdk)
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(T.preflight(["generation", "check"], True, CFG, env, out, err), 0, err.getvalue())
        self.assertIn(f"KLT_GENERATION={self.dir / 'g' / 'bin' / 'klt'}", out.getvalue())
        self.assertIn("KLT_CHECK=", out.getvalue())

    def test_pdk_mismatch(self):
        pdk_root, pdk = fake_pdk(self.dir, "f" * 40)
        problems = T.pdk_problems(CFG, T.pdk_identity(pdk_root, pdk))
        self.assertTrue(any("expected f6eeac7d" in p and "ciel enable" in p for p in problems))
        self.assertTrue(T.pdk_problems(CFG, T.pdk_identity(None, None)))
        self.assertTrue(T.pdk_problems(CFG, T.pdk_identity(str(self.dir / "none"), "sky130A")))


# ------------------------------------- xor verdict scoping (issue #306)
class _Box:
    def __init__(self, l: int, b: int, r: int, t: int):
        self.left, self.bottom, self.right, self.top = l, b, r, t

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Box) and (self.left, self.bottom, self.right, self.top) == (
            other.left, other.bottom, other.right, other.top)


class _Region:
    """Area-backed stand-in for klayout.db.Region: the only API `measure()`
    needs is `^`, merge, area, count, is_empty and bbox."""

    def __init__(self, area: int = 0):
        self._area = area

    def __xor__(self, other: "_Region") -> "_Region":
        return _Region(abs(self._area - other._area))

    def merge(self) -> None:
        pass

    def area(self) -> int:
        return self._area

    def count(self) -> int:
        return 1 if self._area else 0

    def is_empty(self) -> bool:
        return self._area == 0

    def bbox(self) -> _Box:
        return _Box(0, 0, self._area, self._area)


class _Cell:
    def __init__(self, extent: int = 100):
        self._extent = extent

    def bbox(self) -> _Box:
        return _Box(0, 0, self._extent, self._extent)


class _KDB:
    Region = _Region


class XorEnumerationVerdict(unittest.TestCase):
    """`measure()`'s enumeration verdict must be scoped to the enumeration's
    own findings, not the shared `problems` list (issue #306): the dbu check
    appends to `problems` before the enumeration block, so a dbu mismatch
    must leave `enumeration.match` true when the drawn-pair enumeration
    itself matched -- while `result` stays not-equivalent and exit 1."""

    EXPECTED = ["65/20", "66/20"]

    def streams(self, *, committed_dbu: float = 0.001, regenerated_dbu: float | None = None,
                committed_layers: dict | None = None, regenerated_layers: dict | None = None):
        if committed_layers is None:
            committed_layers = {"65/20": _Region(10), "66/20": _Region(4)}
        if regenerated_layers is None:
            regenerated_layers = dict(committed_layers)
        committed = {"dbu": committed_dbu, "drawn": committed_layers, "labels": {}, "cell": _Cell()}
        regenerated = {"dbu": regenerated_dbu if regenerated_dbu is not None else committed_dbu,
                       "drawn": regenerated_layers, "labels": {}, "cell": _Cell()}
        return committed, regenerated

    def run_measure(self, **kw) -> dict:
        committed, regenerated = self.streams(**kw)
        return X.measure(_KDB, committed, regenerated, self.EXPECTED)

    def test_dbu_mismatch_does_not_flip_enumeration_match(self):
        rec = self.run_measure(regenerated_dbu=0.0005)
        self.assertIs(rec["enumeration"]["match"], True)
        for field in ("unexpected_in_committed", "unexpected_in_regenerated",
                      "expected_but_absent_in_committed", "expected_but_absent_in_regenerated"):
            self.assertEqual(rec["enumeration"][field], [], field)
        self.assertEqual(rec["result"], "not-equivalent")
        self.assertEqual(len(rec["problems"]), 1)
        self.assertTrue(rec["problems"][0].startswith("database unit differs"), rec["problems"])

    def test_added_layer_fails_enumeration(self):
        rec = self.run_measure(regenerated_layers={
            "65/20": _Region(10), "66/20": _Region(4), "70/20": _Region(7)})
        self.assertIs(rec["enumeration"]["match"], False)
        self.assertEqual(rec["enumeration"]["unexpected_in_regenerated"], ["70/20"])
        self.assertIn("drawn layer(s) in the regenerated stream not in "
                      "--expect-drawn-layer: 70/20", rec["problems"])
        self.assertEqual(rec["result"], "not-equivalent")

    def test_dropped_layer_fails_enumeration(self):
        rec = self.run_measure(regenerated_layers={"65/20": _Region(10)})
        self.assertIs(rec["enumeration"]["match"], False)
        self.assertEqual(rec["enumeration"]["expected_but_absent_in_regenerated"], ["66/20"])
        self.assertIn("expected drawn layer(s) absent from the regenerated stream: 66/20",
                      rec["problems"])
        self.assertEqual(rec["result"], "not-equivalent")

    def test_clean_run_is_fully_quiet(self):
        rec = self.run_measure()
        self.assertIs(rec["enumeration"]["match"], True)
        self.assertEqual(rec["problems"], [])
        self.assertEqual(rec["result"], "equivalent")

    def test_dbu_mismatch_plus_added_layer_keeps_problems_ordering(self):
        rec = self.run_measure(regenerated_dbu=0.0005, regenerated_layers={
            "65/20": _Region(10), "66/20": _Region(4), "70/20": _Region(7)})
        self.assertIs(rec["enumeration"]["match"], False)
        self.assertTrue(rec["problems"][0].startswith("database unit differs"), rec["problems"])
        self.assertIn("drawn layer(s) in the regenerated stream not in "
                      "--expect-drawn-layer: 70/20", rec["problems"])

    def test_empty_expectation_with_no_drawn_layers_matches(self):
        committed, regenerated = self.streams(committed_layers={}, regenerated_layers={})
        rec = X.measure(_KDB, committed, regenerated, [])
        self.assertIs(rec["enumeration"]["match"], True)
        self.assertEqual(rec["problems"], [])
        self.assertEqual(rec["result"], "equivalent")


# --------------------------------------- scripts fail before writing
def tree_digest(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): sha256_hex(p)
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


@unittest.skipUnless(shutil.which("bash"), "bash required")
class ScriptsFailBeforeWriting(Tmp):
    def run_script(self, script: str, args: list[str], env_over: dict[str, str]):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GCEDRAM_", "KLT_", "PDK"))}
        env.update(env_over)
        before = tree_digest(HERE)
        proc = subprocess.run(["bash", str(HERE / script), *args], capture_output=True, text=True,
                              env=env, timeout=120)
        self.assertEqual(tree_digest(HERE), before, f"{script} modified layout/:\n{proc.stdout}\n{proc.stderr}")
        return proc

    def mismatched_env(self):
        pdk_root, pdk = fake_pdk(self.dir, CFG["pdk"]["open_pdks_commit"])
        return {
            "PDK_ROOT": pdk_root, "PDK": pdk, "KLT_EXTRACT": "true",
            "GCEDRAM_KLT_GENERATION_PYTHON": str(fake_toolchain(
                self.dir / "g", **pinned("generation", commit="1" * 40,
                                         version=CFG["toolchains"]["check"]["klayout_tools"]["package_version"]))),
            "GCEDRAM_KLT_CHECK_PYTHON": str(fake_toolchain(self.dir / "c", **pinned("check"))),
        }

    def test_mismatched_generation_toolchain(self):
        env = self.mismatched_env()  # generation slot holds the check revision
        for script, args in (("generate_array.sh", []), ("generate_array.sh", ["--check"]),
                             ("extract_array_parasitics.sh", []),
                             ("generate_sense_latch.sh", []), ("generate_sense_latch.sh", ["--check"])):
            with self.subTest(script=script, args=args):
                p = self.run_script(script, args, env)
                self.assertEqual(p.returncode, 2, p.stderr)
                self.assertIn("klayout-tools is a git install", p.stderr)
                self.assertIn("No artifacts were written.", p.stderr)
                self.assertNotIn("== 1/", p.stdout)

    def test_absent_generation_toolchain(self):
        pdk_root, pdk = fake_pdk(self.dir, CFG["pdk"]["open_pdks_commit"])
        env = {"PDK_ROOT": pdk_root, "PDK": pdk, "KLT_EXTRACT": "true",
               "GCEDRAM_TOOLCHAIN_DIR": str(self.dir / "no-toolchains")}
        for script in ("generate_array.sh", "extract_array_parasitics.sh"):
            with self.subTest(script=script):
                p = self.run_script(script, [], env)
                self.assertEqual(p.returncode, 2, p.stderr)
                self.assertIn("interpreter not found", p.stderr)
                self.assertIn("install --role generation", p.stderr)
                self.assertIn("install --role check", p.stderr)

    def test_mismatched_pdk(self):
        pdk_root, pdk = fake_pdk(self.dir, "f" * 40)
        env = {"PDK_ROOT": pdk_root, "PDK": pdk, "KLT_EXTRACT": "true",
               "GCEDRAM_KLT_GENERATION_PYTHON": str(fake_toolchain(self.dir / "g", **pinned("generation"))),
               "GCEDRAM_KLT_CHECK_PYTHON": str(fake_toolchain(self.dir / "c", **pinned("check")))}
        p = self.run_script("generate_array.sh", ["--check"], env)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("open_pdks commit", p.stderr)

    def test_missing_pdk_env(self):
        p = self.run_script("generate_array.sh", [], {})
        self.assertEqual(p.returncode, 1)
        self.assertIn("PDK_ROOT/PDK not set", p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
