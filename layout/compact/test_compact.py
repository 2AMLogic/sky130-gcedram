#!/usr/bin/env python3
"""Stdlib-only consistency checks for the compaction variants (issue #100).

No klt, KLayout, magic or PDK needed. It re-derives what can be re-derived
from committed bytes:

  * each variant's committed GDS/layout/mos files are the ones its recorded
    density result was computed from (sha256), and the recorded areas equal
    an independent recomputation from the committed artifacts;
  * the GDS extents equal the layout.json bbox;
  * the committed check results are all clean (klt drc, klt lvs, KLayout
    sky130A_mr, gate-level rules, magic drc(full));
  * layout/area_density.py with default arguments still reproduces the
    committed baseline result (the --layout-json/--mos-json/--gds flags did
    not change the default behaviour);
  * variants keep the ratified topology (32 devices, W=0.42, L=0.15 in the
    LVS reference) and never re-use the committed baseline's files;
  * the v1/v2 LVS reference netlists and `klt lvs` requests are byte-identical
    to what layout/array_topology.py's shared render_array_subckt /
    lvs_request_dict emit through gen_compact.py (issue #490);
  * the generator and the three DRC scripts import under this stdlib-only
    interpreter (klayout.db is lazy, issue #491), Builder threads the
    `klayout.db` module it is given, and the shared DRC CLI/report helpers
    keep their exit codes, the exact missing-PDK_ROOT line and the committed
    report bytes;
  * the shared Builder geometry helpers (issue #492) emit exactly the shapes
    V1.build / V2.build delegate to them, and both builds keep their
    per-layer shape-insertion order (what the committed GDS bytes pin),
    their `device_ports` and `V2.plan` -- read off a recording fake `kdb`.

Byte-for-byte regeneration of the GDS needs KLayout and is gated by
`layout/compact/generate.sh --check`.

Run: python3 -I layout/compact/test_compact.py
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
LAYOUT = HERE.parent
REPO = LAYOUT.parent
sys.path.insert(0, str(LAYOUT))
sys.path.insert(0, str(HERE))
import area_density as A  # noqa: E402
import array_topology as AT  # noqa: E402
import check_extra_rules as EXTRA  # noqa: E402  (klayout.db is lazy: imports without it)
import gen_compact as GEN  # noqa: E402
import klayout_mr_drc as MR  # noqa: E402  (holds the shared DRC helpers)
import magic_drc as MAGIC  # noqa: E402
sys.path.insert(0, str(REPO / "sim"))
from _evidence_common import sha256_hex  # noqa: E402

VARIANTS = ("v1", "v2")
SRAM_PRIMARY_UM2 = 2.0698  # 1.31 x 1.58, quoted-not-measured (spec/density-vs-sram.md S4)
PDK_FAIL = "FAIL: PDK_ROOT not set (source design/env.sh)\n"
LAZY_MODULES = (GEN, MAGIC, EXTRA, MR)   # must import without klayout (issue #491)


def stem(v: str) -> str:
    return f"gain_cell_2t_{v}_array"


def result_path(v: str) -> Path:
    found = sorted((LAYOUT / "results").glob(f"density_*_{v}.json"))
    assert len(found) == 1, f"expected exactly one density result for {v}: {found}"
    return found[0]


def env_without_pdk_root() -> dict:
    return {k: v for k, v in os.environ.items() if k != "PDK_ROOT"}


class VariantTests(unittest.TestCase):
    def test_density_result_matches_committed_inputs(self):
        for v in VARIANTS:
            with self.subTest(v=v):
                res = json.loads(result_path(v).read_text())
                s = stem(v)
                self.assertEqual(res["issue"], 100)
                self.assertEqual(res["inputs"]["gds_sha256"], sha256_hex(HERE / f"{s}.gds"))
                self.assertEqual(res["inputs"]["layout_json_sha256"], sha256_hex(HERE / f"{s}.layout.json"))
                self.assertEqual(res["inputs"]["mos_json_sha256"], sha256_hex(HERE / f"{s}_mos.json"))
                mos = json.loads((HERE / f"{s}_mos.json").read_text())
                lay = json.loads((HERE / f"{s}.layout.json").read_text())
                px, py = A.derive_pitch(mos)
                a = res["a_drawn_bitcell_pitch"]
                self.assertEqual((a["pitch_x_um"], a["pitch_y_um"]), (px, py))
                self.assertAlmostEqual(a["area_um2"], round(px * py, 4), places=4)
                b = lay["bbox_um"]
                ext = A.gds_extents(HERE / f"{s}.gds")
                self.assertAlmostEqual(ext["x1"] - ext["x0"], b["x1"] - b["x0"], places=2)
                self.assertAlmostEqual(ext["y1"] - ext["y0"], b["y1"] - b["y0"], places=2)
                bits = 16
                self.assertAlmostEqual(
                    res["b_array_per_bit_with_shared_tap"]["um2_per_bit"],
                    round((b["x1"] - b["x0"]) * (b["y1"] - b["y0"]) / bits, 4), places=4)
                primary = res["sram_comparators"][0]
                self.assertEqual(primary["kind"], "quoted-not-measured")
                self.assertAlmostEqual(primary["area_um2"], SRAM_PRIMARY_UM2, places=4)
                self.assertEqual(res["verdict"]["2T_beats_sram_cell_on_area"],
                                 px * py < SRAM_PRIMARY_UM2)

    def test_committed_checks_are_clean(self):
        for v in VARIANTS:
            with self.subTest(v=v):
                s = stem(v)
                drc = json.loads((HERE / f"{s}.drc.result.json").read_text())
                self.assertEqual((drc["status"], drc["violation_count"]), ("clean", 0))
                lvs = json.loads((HERE / f"{s}.lvs.result.json").read_text())
                self.assertEqual(lvs["status"], "match")
                self.assertEqual(lvs["counts"]["devices"],
                                 {"layout": 32, "reference": 32, "matched": 32})
                for name in ("mr_drc", "extra_rules", "magic_drc"):
                    r = json.loads((HERE / f"{s}.{name}.result.json").read_text())
                    self.assertEqual(r["total"], 0, f"{s}.{name}: {r}")

    def test_topology_is_the_ratified_two_transistor_cell(self):
        for v in VARIANTS:
            with self.subTest(v=v):
                ref = (HERE / f"{stem(v)}.lvs_reference.spice").read_text()
                devs = [l for l in ref.splitlines() if l.startswith("M_")]
                self.assertEqual(len(devs), 32)
                for l in devs:
                    self.assertTrue(re.search(r" nfet L=0\.15U W=0\.42U$", l), l)
                self.assertEqual(sum(l.startswith("M_WR_") for l in devs), 16)
                self.assertEqual(sum(l.startswith("M_RD_") for l in devs), 16)

    def test_baseline_files_untouched_by_variants(self):
        # variants write only new files; the baseline GDS hash is the one
        # recorded in the newest committed baseline density result (issue #244
        # regenerated the baseline GDS; density_20261009.json describes the old one)
        base = json.loads((LAYOUT / "results" / "density_20261028_v244.json").read_text())
        self.assertEqual(base["inputs"]["gds_sha256"], sha256_hex(LAYOUT / "gain_cell_2t_array.gds"))

    def test_default_area_density_run_unchanged(self):
        out = subprocess.run([sys.executable, "-I", str(LAYOUT / "area_density.py"), "--dry-run", "--issue", "244"],
                             capture_output=True, text=True, check=True).stdout
        new, old = json.loads(out), json.loads((LAYOUT / "results" / "density_20261028_v244.json").read_text())
        for d in (new, old):
            d.pop("generated_utc"), d.pop("klt_version_on_host")
        self.assertEqual(new, old)

    def test_variant_flags_accepted_by_area_density(self):
        r = subprocess.run(
            [sys.executable, "-I", str(LAYOUT / "area_density.py"), "--tag", "v2", "--issue", "100",
             "--layout-json", str(HERE / f"{stem('v2')}.layout.json"),
             "--mos-json", str(HERE / f"{stem('v2')}_mos.json"),
             "--gds", str(HERE / f"{stem('v2')}.gds"), "--dry-run"],
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class LvsEmitterTests(unittest.TestCase):
    """gen_compact.py writes its LVS reference netlist and `klt lvs` request
    through layout/array_topology.py's shared render_array_subckt /
    lvs_request_dict (issue #490); the committed v1/v2 files must stay
    byte-identical to what those helpers emit, so the compaction variants and
    the committed 4x4 array can never drift apart in device set or shape."""

    def test_lvs_reference_and_request_match_the_committed_bytes(self):
        for v in VARIANTS:
            with self.subTest(v=v):
                s = stem(v)
                self.assertEqual(GEN.lvs_reference(4, 4, f"{s}_4x4").encode(),
                                 (HERE / f"{s}.lvs_reference.spice").read_bytes())
                self.assertEqual((json.dumps(GEN.lvs_request(s, 4, 4), indent=2) + "\n").encode(),
                                 (HERE / f"{s}.lvs.request.json").read_bytes())

    def test_lvs_request_follows_stem_rows_and_cols(self):
        self.assertEqual(GEN.lvs_request("s", 2, 3), {
            "layout": {"file": "s.gds", "deck": "sky130", "top": "s_2x3_layout_0"},
            "reference": {"netlist": "s.lvs_reference.spice", "top": "s_2x3"}})

    def test_emitters_are_array_topologys_helpers(self):
        self.assertIs(GEN.render_array_subckt, AT.render_array_subckt)
        self.assertIs(GEN.lvs_request_dict, AT.lvs_request_dict)


class LazyKlayoutImportTests(unittest.TestCase):
    """The generator and the DRC scripts import under a stdlib-only
    `python3 -I` (issue #491): the three that need klayout.db import it
    lazily, and importing none of the four pulls klayout in."""

    def test_modules_import_under_isolated_python_without_klayout(self):
        names = [m.__name__ for m in LAZY_MODULES]
        code = ("import sys; sys.path.insert(0, sys.argv[1]); "
                f"import {', '.join(names)}; "
                "assert 'klayout.db' not in sys.modules, 'klayout.db imported eagerly'; "
                "assert not any(hasattr(sys.modules[m], 'db') for m in "
                f"{names!r}), 'a module-global db survives'")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)],
                           capture_output=True, text=True, cwd=str(REPO))
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)


class BuilderTests(unittest.TestCase):
    """Builder threads the `klayout.db` module it is given through every use;
    only a Builder made without one calls require_klayout (issue #491)."""

    def test_builder_without_kdb_calls_require_klayout(self):
        with mock.patch.object(GEN, "require_klayout") as req:
            GEN.Builder("top")
        req.assert_called_once_with()

    def test_builder_uses_the_kdb_it_is_given(self):
        kdb = mock.MagicMock()
        with mock.patch.object(GEN, "require_klayout") as req:
            b = GEN.Builder("top", kdb=kdb)
            b.rect("diff", 0.0, 0.0, 1.0, 2.0)
            b.text("poly_lbl", "wl_0", 0.5, 0.25)
        req.assert_not_called()
        kdb.Layout.assert_called_once_with()
        self.assertIs(b.ly, kdb.Layout.return_value)
        self.assertIs(b.top, b.ly.create_cell.return_value)
        b.ly.create_cell.assert_called_once_with("top")
        self.assertIs(b.li["diff"], b.ly.layer.return_value)
        b.ly.layer.assert_any_call(65, 20)
        kdb.Box.assert_called_once_with(0, 0, 1000, 2000)
        kdb.Text.assert_called_once_with("wl_0", 500, 250)
        self.assertEqual(b.top.shapes.return_value.insert.call_args_list,
                         [mock.call(kdb.Box.return_value), mock.call(kdb.Text.return_value)])


LAYER_NAME = {v: k for k, v in GEN.LAYERS.items()}


class _FakeShapes(list):
    def __init__(self, kdb, layer):
        super().__init__()
        self.kdb, self.layer = kdb, layer

    def insert(self, shape):
        self.append(shape)
        self.kdb.log.append((self.layer, shape))


class _FakeCell:
    def __init__(self, kdb):
        self.kdb, self.by_layer = kdb, {}

    def shapes(self, layer):
        return self.by_layer.setdefault(layer, _FakeShapes(self.kdb, layer))


class _FakeLayout:
    def __init__(self, kdb):
        self.kdb, self.dbu, self.cells = kdb, None, {}

    def create_cell(self, name):
        return self.cells.setdefault(name, _FakeCell(self.kdb))

    def layer(self, layer, datatype):
        return LAYER_NAME[(layer, datatype)]


class FakeKdb:
    """Stand-in for klayout.db that needs no KLayout: Box and Text are plain
    tuples, and every insert is appended to `log` as (layer, shape), so a
    build's per-layer shape-insertion order can be read off it."""

    def __init__(self):
        self.log = []

    def Layout(self):
        return _FakeLayout(self)

    @staticmethod
    def Box(x0, y0, x1, y1):
        return ("box", x0, y0, x1, y1)

    @staticmethod
    def Text(s, x, y):
        return ("text", s, x, y)


def fake_builder():
    kdb = FakeKdb()
    return GEN.Builder("top", kdb=kdb), kdb


def box(layer, x0, y0, x1, y1):
    """Expected log entry for Builder.rect(layer, x0, y0, x1, y1), in um."""
    return (layer, ("box", GEN.nm(x0), GEN.nm(y0), GEN.nm(x1), GEN.nm(y1)))


def build_log(variant, rows, cols):
    """(full log, per-layer shape lists) of a build, in insertion order."""
    b, kdb = fake_builder()
    GEN.VARIANTS[variant].build(b, rows, cols)
    per_layer = {}
    for layer, shape in kdb.log:
        per_layer.setdefault(layer, []).append(shape)
    return kdb.log, per_layer


def log_digest(per_layer) -> str:
    return hashlib.sha256(json.dumps(per_layer, sort_keys=True).encode()).hexdigest()


class BuilderGeometryTests(unittest.TestCase):
    """The shared Builder helpers V1.build and V2.build delegate to (issue
    #492): each emits exactly the shapes it replaced, in the same order."""

    def test_rd_gate_pad_upward_puts_the_pad_above_the_gate(self):
        for d in (1, None):
            with self.subTest(direction=d):
                b, kdb = fake_builder()
                pcx, pcy = b.rd_gate_pad(0.0, 0.0) if d is None else b.rd_gate_pad(0.0, 0.0, d)
                self.assertEqual((GEN.nm(pcx), GEN.nm(pcy)), (695, 525))
                self.assertEqual(kdb.log, [
                    box("poly", -0.13, 0.0, 0.645, 0.15),      # strip over the gate
                    box("poly", 0.495, 0.0, 0.645, 0.36),      # riser, flush with the strip end
                    box("poly", 0.495, 0.36, 0.86, 0.69),      # landing pad, flush with the riser
                    box("licon", 0.61, 0.44, 0.78, 0.61),
                    box("li1", 0.61, 0.36, 0.78, 0.69),        # vertical li1 pad over the licon
                ])

    def test_rd_gate_pad_downward_puts_the_pad_below_the_gate(self):
        b, kdb = fake_builder()
        pcx, pcy = b.rd_gate_pad(0.0, 0.0, -1)
        self.assertEqual((GEN.nm(pcx), GEN.nm(pcy)), (695, -375))
        self.assertEqual(kdb.log, [
            box("poly", -0.13, 0.0, 0.645, 0.15),
            box("poly", 0.495, -0.21, 0.645, 0.15),        # riser hangs below the gate
            box("poly", 0.495, -0.54, 0.86, -0.21),
            box("licon", 0.61, -0.46, 0.78, -0.29),
            box("li1", 0.61, -0.54, 0.78, -0.21),
        ])

    def test_sn_jog_with_the_pad_below_the_sn(self):
        b, kdb = fake_builder()
        b.sn_jog(0.21, 1.135, 0.695, 0.81)
        self.assertEqual(kdb.log, [
            box("li1", 0.045, 1.05, 0.78, 1.22),      # SN pad -> right to the RD pad lane
            box("li1", 0.61, 0.81, 0.78, 1.22),       # down the lane to the RD pad
        ])

    def test_sn_jog_with_the_pad_above_the_sn(self):
        b, kdb = fake_builder()
        b.sn_jog(0.21, 1.995, 0.695, 2.32)
        self.assertEqual(kdb.log, [
            box("li1", 0.045, 1.91, 0.78, 2.08),
            box("li1", 0.61, 1.995, 0.78, 2.405),     # up the lane to the RD pad
        ])

    def test_rbl_tap(self):
        b, kdb = fake_builder()
        b.rbl_tap(0.21, 0.66, 0.145)
        self.assertEqual(kdb.log, [
            box("mcon", 0.125, 0.06, 0.295, 0.23),
            box("met1", 0.065, 0.06, 0.805, 0.23),    # jog out to the RBL via
            box("met1", 0.5, 0.015, 0.82, 0.275),     # via pad at x_rbl
            box("met1", 0.065, 0.0, 0.355, 0.29),     # pad over the mcon
            box("via", 0.585, 0.07, 0.735, 0.22),
        ])

    def test_bl_via_stack(self):
        b, kdb = fake_builder()
        b.bl_via_stack(0.21, 1.565)
        self.assertEqual(kdb.log, [
            box("mcon", 0.125, 1.48, 0.295, 1.65),
            box("met1", 0.05, 1.435, 0.37, 1.695),
            box("via", 0.135, 1.49, 0.285, 1.64),
        ])

    def test_row_bus(self):
        for r, cols, gx1, mx1 in ((0, 1, 0.55, 0.355), (1, 2, 1.535, 1.34)):
            with self.subTest(r=r, cols=cols):
                b, kdb = fake_builder()
                b.row_bus(r, cols, 0.985, 1.275, 0.575)
                self.assertEqual(kdb.log, [
                    box("poly", -0.13, 1.275, gx1, 1.425),    # WL bar through the WR gates
                    box("met1", -0.145, 0.49, mx1, 0.66),     # RWL bar through the RWL contacts
                    ("poly_lbl", ("text", f"wl_{r}", -110, 1350)),
                    ("met1_lbl", ("text", f"rwl_{r}", 0, 575)),
                ])

    def test_col_buses(self):
        b, kdb = fake_builder()
        b.col_buses(2, 0.985, (1.565, 7.505), (0.145, 6.085))
        self.assertEqual(kdb.log, [
            box("met2", 0.08, 1.405, 0.34, 7.665),        # bl_0: first..last via +- M2_END
            box("met2", 0.53, -0.015, 0.79, 6.245),       # rbl_0
            ("met2_lbl", ("text", "bl_0", 210, 7505)),    # labels at the highest via
            ("met2_lbl", ("text", "rbl_0", 660, 6085)),
            box("met2", 1.065, 1.405, 1.325, 7.665),
            box("met2", 1.515, -0.015, 1.775, 6.245),
            ("met2_lbl", ("text", "bl_1", 1195, 7505)),
            ("met2_lbl", ("text", "rbl_1", 1645, 6085)),
        ])


# SHA-256 of the per-layer shape-insertion log of each build (see log_digest),
# captured from the generator before issue #492 extracted the Builder helpers,
# whose GDS output under klayout==0.30.12 is the committed one. Any change to
# what V1.build / V2.build emit, or to the order they emit it in, moves these.
INSERTION_ORDER_DIGESTS = {
    ("v1", 4, 4): "643b4b724dc3b3626a5b682808e89d972b3f2267c4b0c9ec3f0c4027ba7f8d89",
    ("v1", 2, 3): "e84c2cf3e50555c1cad8f36209775454b02fa9cea4a1eb3b88fb1197ff6ea03a",
    ("v2", 4, 4): "58036fb528adeb19a8d4dfe25eb5009d5b5577b11f70edee91bd4a267686a110",
    ("v2", 2, 2): "0b3aa2b2bc29867ecec7eed831bbc481e4d8138db1eb1a37d6a3b1e4082f6223",
}

RWL_BAR_X0 = -GEN.nm(GEN.M1_PAD / 2)


class BuildInsertionOrderTests(unittest.TestCase):
    """What V1.build / V2.build emit, layer by layer, in insertion order.
    KLayout writes each layer in the order its shapes were inserted (for the
    big licon / li1 collections, a deterministic function of that order), so
    the per-layer insertion sequence is what the committed GDS bytes pin."""

    def test_per_layer_insertion_order_is_pinned(self):
        for (v, rows, cols), want in INSERTION_ORDER_DIGESTS.items():
            with self.subTest(v=v, rows=rows, cols=cols):
                _, per_layer = build_log(v, rows, cols)
                self.assertEqual(log_digest(per_layer), want)

    def test_v1_interleaves_each_rows_bars_after_its_cells(self):
        rows, cols = 2, 2
        _, per_layer = build_log("v1", rows, cols)
        gx1 = GEN.nm((cols - 1) * GEN.V1.X + GEN.W + GEN.ENDCAP)
        for layer, per_cell, is_bar in (("poly", 3, lambda s: s[3] == gx1),
                                        ("met1", 5, lambda s: s[1] == RWL_BAR_X0)):
            with self.subTest(layer=layer):
                self.assertEqual(["bar" if is_bar(s) else "cell" for s in per_layer[layer]],
                                 ["cell"] * (cols * per_cell) + ["bar"] + ["cell"] * (cols * per_cell) + ["bar"])
        wl_y0 = [s[2] for s in per_layer["poly"] if s[3] == gx1]
        self.assertEqual(wl_y0, [GEN.nm(r * GEN.V1.Y + GEN.V1.DEV + GEN.DIFF_SPACE + GEN.EXT) for r in range(rows)])
        self.assertEqual([s[1] for s in per_layer["poly_lbl"]], ["wl_0", "wl_1"])
        self.assertEqual([s[1] for s in per_layer["met1_lbl"]], ["rwl_0", "rwl_1"])

    def test_v2_emits_all_cells_before_the_row_bars(self):
        rows, cols = 4, 2
        _, per_layer = build_log("v2", rows, cols)
        gx1 = GEN.nm((cols - 1) * GEN.V2.X + GEN.W + GEN.ENDCAP)
        bars, cells = per_layer["poly"][-rows:], per_layer["poly"][:-rows]
        self.assertTrue(all(s[3] == gx1 for s in bars) and not any(s[3] == gx1 for s in cells))
        self.assertEqual(len(cells), cols * 12)
        wl_y = {}
        for kind, y0, gate_rows in GEN.V2.plan(rows)[0]:
            if kind == "wr2":
                wl_y[gate_rows[0]] = y0 + GEN.EXT
                wl_y[gate_rows[1]] = y0 + GEN.EXT + GEN.L + GEN.GATE_GAP
        self.assertEqual([s[2] for s in bars], [GEN.nm(wl_y[r]) for r in range(rows)])
        bars, cells = per_layer["met1"][-rows:], per_layer["met1"][:-rows]
        self.assertTrue(all(s[1] == RWL_BAR_X0 for s in bars) and not any(s[1] == RWL_BAR_X0 for s in cells))
        self.assertEqual([s[1] for s in per_layer["poly_lbl"]], [f"wl_{r}" for r in range(rows)])
        self.assertEqual([s[1] for s in per_layer["met1_lbl"]], [f"rwl_{r}" for r in range(rows)])

    def test_column_buses_close_both_builds(self):
        for v, rows, cols in (("v1", 2, 2), ("v2", 4, 2)):
            with self.subTest(v=v):
                log, _ = build_log(v, rows, cols)
                tail = log[-4 * cols:]
                self.assertEqual([layer for layer, _ in tail], ["met2", "met2", "met2_lbl", "met2_lbl"] * cols)
                for c in range(cols):
                    bl_x, rbl_x = c * GEN.VARIANTS[v].X + GEN.W / 2, c * GEN.VARIANTS[v].X + 0.66
                    wire, rwire, bl_lbl, rbl_lbl = tail[4 * c:4 * c + 4]
                    self.assertEqual((wire[1][1], wire[1][3]),
                                     (GEN.nm(bl_x - GEN.M2_W / 2), GEN.nm(bl_x + GEN.M2_W / 2)))
                    self.assertEqual((rwire[1][1], rwire[1][3]),
                                     (GEN.nm(rbl_x - GEN.M2_W / 2), GEN.nm(rbl_x + GEN.M2_W / 2)))
                    self.assertEqual((bl_lbl[1][1], bl_lbl[1][2]), (f"bl_{c}", GEN.nm(bl_x)))
                    self.assertEqual((rbl_lbl[1][1], rbl_lbl[1][2]), (f"rbl_{c}", GEN.nm(rbl_x)))


class VariantMetadataTests(unittest.TestCase):
    """device_ports and V2.plan stay as they were through the extraction."""

    def test_device_ports_reproduce_the_committed_mos_json(self):
        for v in VARIANTS:
            with self.subTest(v=v):
                mos = json.loads((HERE / f"{stem(v)}_mos.json").read_text())
                self.assertEqual(GEN.VARIANTS[v].device_ports(4, 4), mos["ports"])

    def test_v1_device_ports_are_the_wr_bl_licons(self):
        rows, cols = 2, 3
        ports = GEN.V1.device_ports(rows, cols)
        self.assertEqual([p["name"] for p in ports],
                         [f"U{2 * r * cols + 2 * c}_S" for r in range(rows) for c in range(cols)])
        for i, p in enumerate(ports):
            r, c = divmod(i, cols)
            self.assertEqual(p["x_um"], round(c * GEN.V1.X + GEN.W / 2, 6))
            self.assertEqual(p["y_um"], round(
                r * GEN.V1.Y + GEN.V1.DEV + GEN.DIFF_SPACE + GEN.V1.DEV - GEN.EXT + 0.055 + GEN.LICON / 2, 6))

    def test_v2_device_ports_are_the_periodic_grid(self):
        rows, cols = 4, 2
        ports = GEN.V2.device_ports(rows, cols)
        self.assertEqual([p["name"] for p in ports],
                         [f"U{2 * r * cols + 2 * c}_S" for r in range(rows) for c in range(cols)])
        self.assertEqual([(p["x_um"], p["y_um"]) for p in ports],
                         [(round(c * GEN.V2.X, 6), round(r * GEN.V2.Y, 6)) for r in range(rows) for c in range(cols)])

    def test_v2_plan_stack(self):
        for rows, stack, ytop in (
            (2, [("rd1_up", 0, [0]), ("wr2", 990, [0, 1]), ("rd1_dn", 2410, [1])], 3130),
            (4, [("rd1_up", 0, [0]), ("wr2", 990, [0, 1]), ("rd2", 2410, [1, 2]),
                 ("wr2", 3830, [2, 3]), ("rd1_dn", 5250, [3])], 5970),
            (6, [("rd1_up", 0, [0]), ("wr2", 990, [0, 1]), ("rd2", 2410, [1, 2]), ("wr2", 3830, [2, 3]),
                 ("rd2", 5250, [3, 4]), ("wr2", 6670, [4, 5]), ("rd1_dn", 8090, [5])], 8810)):
            with self.subTest(rows=rows):
                got, got_top = GEN.V2.plan(rows)
                self.assertEqual([(k, GEN.nm(y), g) for k, y, g in got], stack)
                self.assertEqual(GEN.nm(got_top), ytop)

    def test_v2_plan_needs_an_even_row_count_of_at_least_two(self):
        for rows in (0, 1, 3):
            with self.subTest(rows=rows), self.assertRaises(AssertionError):
                GEN.V2.plan(rows)


class DrcHelperTests(unittest.TestCase):
    """Shared parse_pdk_drc_args / emit_drc_report contract (issue #491): the
    exact missing-PDK_ROOT line, exit codes 2 / 1 / 0, and unchanged report
    bytes for the committed results."""

    def test_missing_pdk_root_exits_2_with_the_exact_fail_line(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ), mock.patch("sys.stderr", err):
            os.environ.pop("PDK_ROOT", None)
            with self.assertRaises(SystemExit) as cm:
                MR.parse_pdk_drc_args("d", ["a.gds", "top"])
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(err.getvalue(), PDK_FAIL)

    def test_returns_the_args_and_the_pdk_paths(self):
        for env, want in (({}, "sky130A"), ({"PDK": "sky130B"}, "sky130B")):
            with self.subTest(env=env), mock.patch.dict(os.environ, {"PDK_ROOT": "/pdk", **env}):
                a, root, pdk = MR.parse_pdk_drc_args("d", ["a.gds", "top", "--json", "r.json"])
            self.assertEqual((a.gds, a.top, a.json), ("a.gds", "top", "r.json"))
            self.assertEqual((root, pdk), ("/pdk", want))

    def test_usage_error_exits_2(self):
        with mock.patch.dict(os.environ, {"PDK_ROOT": "/pdk"}), \
                mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as cm:
            MR.parse_pdk_drc_args("d", [])
        self.assertEqual(cm.exception.code, 2)

    def test_emit_drc_report_exit_code_and_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td, "r.json")
            self.assertEqual(MR.emit_drc_report(p, {"gds": "a.gds", "total": 0}), 0)
            self.assertEqual(p.read_text(), '{\n  "gds": "a.gds",\n  "total": 0\n}\n')
            self.assertEqual(MR.emit_drc_report(p, {"gds": "a.gds", "total": 3}), 1)
            p.unlink()
            self.assertEqual(MR.emit_drc_report(None, {"total": 3}), 1)
            self.assertEqual(MR.emit_drc_report(None, {"total": 0}), 0)
            self.assertFalse(p.exists(), "no --json: nothing may be written")

    def test_emit_drc_report_reproduces_the_committed_report_bytes(self):
        """The frozen per-variant results were written by the old inline
        writers; the shared writer must emit the same bytes for the same dict."""
        for v in VARIANTS:
            for name in ("mr_drc", "extra_rules", "magic_drc"):
                with self.subTest(v=v, name=name):
                    committed = HERE / f"{stem(v)}.{name}.result.json"
                    with tempfile.TemporaryDirectory() as td:
                        out = Path(td, "r.json")
                        self.assertEqual(MR.emit_drc_report(out, json.loads(committed.read_text())), 0)
                        self.assertEqual(out.read_bytes(), committed.read_bytes())

    def test_pdk_backed_scripts_exit_2_on_missing_pdk_root(self):
        """End to end through the two PDK-backed CLIs, before any tool is
        needed, under this stdlib-only interpreter."""
        for script in ("magic_drc.py", "klayout_mr_drc.py"):
            with self.subTest(script=script):
                r = subprocess.run([sys.executable, "-I", str(HERE / script), "a.gds", "top"],
                                   capture_output=True, text=True, env=env_without_pdk_root(), cwd=str(REPO))
                self.assertEqual((r.returncode, r.stdout, r.stderr), (2, "", PDK_FAIL))


if __name__ == "__main__":
    unittest.main(verbosity=2)
