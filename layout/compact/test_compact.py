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
    report bytes.

Byte-for-byte regeneration of the GDS needs KLayout and is gated by
`layout/compact/generate.sh --check`.

Run: python3 -I layout/compact/test_compact.py
"""
from __future__ import annotations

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
