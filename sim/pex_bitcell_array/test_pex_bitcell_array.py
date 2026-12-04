#!/usr/bin/env python3
"""Offline checks for the pex_bitcell_array study (issue #383).

No klt, PDK or network required. When ngspice is available, the edited
stimulus also runs in a small transient circuit. The offline checks keep the
schematic-leg reference netlists fresh against their named sources, pin the bench
geometry the measure-command harness builds, and exercise the crossing
reduction on synthetic corner data. Stdlib only.
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

STUDY_DIR = Path(__file__).resolve().parent
SIM_DIR = STUDY_DIR.parent
REPO_ROOT = SIM_DIR.parent

sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "bitcell-transient"))
sys.path.insert(0, str(SIM_DIR / "retention"))
sys.path.insert(0, str(STUDY_DIR))

import gen_bitcell_transient as G  # noqa: E402
import gen_reference_netlists as GEN  # noqa: E402
import measure_pex_retention as M  # noqa: E402
import pex_bench  # noqa: E402

FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {name}")
    else:
        FAILURES.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def test_references_fresh() -> None:
    for path, text in GEN.render_all().items():
        check(
            f"reference fresh: {Path(path).name}",
            Path(path).read_text() == text,
            "committed file differs from a regeneration; run "
            "python3 -I sim/pex_bitcell_array/gen_reference_netlists.py",
        )


def test_bitcell_reference() -> None:
    cell = pex_bench.CELLS["bitcell"]
    text = cell["reference"].read_text()
    check("bitcell reference passes DUT checks", not pex_bench.dut_problems(text, cell),
          str(pex_bench.dut_problems(text, cell)))
    cards = [ln for ln in text.splitlines() if ln.startswith("XM_")]
    check("bitcell reference carries the two source X cards verbatim",
          cards == [ln.rstrip() for ln in (REPO_ROOT / "design" / "gain_cell_2t.spice")
                    .read_text().splitlines() if ln.startswith("XM_")],
          f"{cards!r}")
    check("bitcell reference omits the source terminator",
          ".end" not in [ln.strip().lower() for ln in text.splitlines()])


def test_array_reference() -> None:
    cell = pex_bench.CELLS["array"]
    text = cell["reference"].read_text()
    problems = pex_bench.dut_problems(text, cell)
    check("array reference passes DUT checks", not problems, str(problems))
    x_cards = [ln for ln in text.splitlines() if ln.startswith("X_")]
    check("array reference instantiates 32 SKY130 X cards",
          len(x_cards) == 32 and all(pex_bench.NFET_MODEL in c for c in x_cards),
          f"{len(x_cards)} cards")
    check("array cards use bare-micrometre L/W (SKY130 convention)",
          all(" L=0.15 W=0.42 " in c for c in x_cards))
    check("array cards keep the source schematic geometry",
          all("ad=0.1218" in c and "pd=1.42" in c and "sa=0 sb=0 sd=0" in c for c in x_cards))
    lvs_tuples = sorted(
        tuple(ln.split()[1:5])
        for ln in (REPO_ROOT / "layout" / "gain_cell_2t_array.lvs_reference.spice")
        .read_text().splitlines()
        if ln.startswith("M_")
    )
    ref_tuples = sorted(tuple(c.split()[1:5]) for c in x_cards)
    check("array D/G/S/B tuples match the LVS reference exactly",
          lvs_tuples == ref_tuples, "tuple sets differ")


def test_committed_extracts() -> None:
    """The committed extractions document connectivity only (unbound M nfet
    cards); their headers are the ordered-pin contract both legs assert
    against, and their bodies ground through the tap/tie resistors."""
    for name in ("bitcell", "array"):
        cell = pex_bench.CELLS[name]
        text = cell["committed_extract"].read_text()
        hdr = pex_bench.subckt_header(text)
        check(f"committed {name} extract header is the expected ordered interface",
              hdr == (cell["top"], cell["pins"]), str(hdr))
        problems = pex_bench.dut_problems(text, cell)
        only_unbound = [p for p in problems if "instance count" in p]
        check(f"committed {name} extract: header + grounded bodies, unbound devices only",
              problems == only_unbound and len(only_unbound) == 1, str(problems))
        m_nfet = [c for c in pex_bench.device_cards(text)
                  if c[0] == "M" and c[3].lower() == "nfet"]
        check(f"committed {name} extract holds {'2' if name == 'bitcell' else '32'} unbound nfet cards",
              len(m_nfet) == cell["nfet_count"], f"{len(m_nfet)}")


def test_hold_measurements_for() -> None:
    for name, node in (("bitcell", "sn"), ("array", "sn_0_0")):
        cell = pex_bench.CELLS[name]
        ms = pex_bench.hold_measurements_for(cell, 1e-3)
        base = G.hold_measurements(1, 1e-3)
        check(f"{name} measurement set size matches the study's",
              len(ms) == len(base), f"{len(ms)} != {len(base)}")
        check(f"{name} every card re-pointed at v({node})",
              all(f"v({node})" in m["spice"] and "v(sn)" not in m["spice"].replace(f"v({node})", "")
                  for m in ms))
        check(f"{name} cards differ from the study's only in the node name",
              all(a["spice"].replace(f"v({node})", "v(sn)") == b["spice"]
                  for a, b in zip(ms, base)))


def test_bench_shape() -> None:
    cell = pex_bench.CELLS["bitcell"]
    dut = cell["reference"].read_text()
    a = pex_bench.build_bench(dut, cell, "schematic", "ref.spice", "0" * 64)
    b = pex_bench.build_bench(dut, cell, "extracted", "ext.spice", "1" * 64)
    tail_a = a[a.index("Xdut"):]
    tail_b = b[b.index("Xdut"):]
    check("both legs' stimulus identical from the X instantiation on",
          tail_a == tail_b)
    check("GND formal bound to SPICE node 0",
          "Xdut 0 bl rbl rwl sn wl gain_cell_2t_layout_0" in a)
    check("substrate anchor present on both legs", "Vvsubs vsubs 0 DC 0" in a)
    check("no lumped c_sn card on either leg",
          not any(ln.lower().startswith("c_sn") for ln in (a + "\n" + b).splitlines()))
    check("DUT inlined verbatim", dut.rstrip("\n") in a)
    p = G.params()
    check("phase timing parsed from the committed template",
          f".param THOLD_START = {p['THOLD_START']:.6e}" in a
          and f".param VDD    = {p['VDD']:g}" in a)
    arr_cell = pex_bench.CELLS["array"]
    arr = pex_bench.build_bench(arr_cell["reference"].read_text(), arr_cell,
                                "schematic", "ref.spice", "0" * 64)
    check("array X instantiation uses the ordered 33-pin interface",
          f"Xdut 0 {' '.join(arr_cell['pins'][1:])} {arr_cell['top']}" in arr)
    check("array bench biases unselected rows/columns",
          "vwl_1 wl_1 0 dc 0" in arr and "vrwl_1 rwl_1 0 dc {VDD}" in arr
          and "vrbl_3 rbl_3 0 dc {VRBL}" in arr)
    check("array bench initialises every storage node", arr.count(".ic v(sn_") == 16)


def test_write_wordline_tracks_template() -> None:
    template = G.TEMPLATE.read_text()
    original = next(line for line in template.splitlines() if line.split()[:1] == ["vwl"])
    continuation = r"\\"
    waveform = f"0 pwl(0 0 1n 0\n* rising edge\n\n+ 2n 1.8 {continuation}\n4n 1.8)"
    pulse = f"VWL\n+ WL {continuation}\n{waveform}"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "template.spice"
        path.write_text(template.replace(original, pulse))
        with (
            mock.patch.object(G, "TEMPLATE", path),
            mock.patch.object(G.R, "_TEMPLATE_TEXT", path.read_text()),
        ):
            local = G.R.render_netlist(
                Path("lib.spice"), "tt", 27, 6e-16, 0.9, 1.8, 0, 1e-6, 1e-9, Path("out")
            )
            check("local write pulse follows the template", pulse in local)
            for stored in (0, 1):
                check(
                    f"batch d{stored} write pulse follows the template",
                    pulse in G.render_deck(stored, 0.6),
                )
            for name, cell in pex_bench.CELLS.items():
                dut = cell["reference"].read_text()
                bench = pex_bench.build_bench(
                    dut, cell, "schematic", "ref.spice", "0" * 64
                )
                if name == "bitcell":
                    check(
                        "PEX bitcell write pulse follows the template", pulse in bench
                    )
                else:
                    check(
                        "PEX selected row receives the template write pulse",
                        f"vwl_0 wl_0 {waveform}" in bench,
                    )
                    check(
                        "PEX idle write wordlines stay low",
                        all(
                            f"vwl_{r} wl_{r} 0 dc 0" in bench.splitlines()
                            for r in (1, 2, 3)
                        ),
                    )


def check_stimulus_voltages(label: str, deck: str, expected: dict[str, float], work: Path) -> None:
    """Measure the emitted cards at 2 ns in a PDK-independent circuit."""
    cards = [line for line in deck.splitlines()
             if line.startswith((".param ", "vwl", "vbl", "vrwl", "vrbl", ".ic "))]
    # Give every initialized storage node a capacitor, including the 16 array nodes.
    caps = [f"c_{node} {node} 0 1p" for node in re.findall(r"^\.ic v\((\w+)\)", deck, re.MULTILINE)]
    measures = [f".meas tran probe_{node} find v({node}) at=2n" for node in expected]
    (work / "probe.cir").write_text("\n".join([
        "stimulus regression", *cards, *caps, ".tran 10p 5n uic", *measures, ".end", "",
    ]))
    run = subprocess.run(["ngspice", "-ipn"], input="source probe.cir\nrun\nquit\n",
                         cwd=work, text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=20, check=False)
    measured = {node: float(value) for node, value in
                re.findall(r"^probe_(\w+)\s*=\s*(\S+)", run.stdout, re.MULTILINE)}
    check(f"{label} stimulus voltages in ngspice",
          run.returncode == 0 and measured.keys() == expected.keys()
          and all(math.isclose(measured[n], v, abs_tol=1e-6) for n, v in expected.items()),
          f"expected {expected}, measured {measured}\n{run.stdout}")


def test_array_source_terminals() -> None:
    template = G.TEMPLATE.read_text()
    cell = pex_bench.CELLS["array"]
    levels = {"wl": 1.2, "bl": 0.8, "rwl": 0.4}
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "template.spice"
        for terminals in ("{} gnd", "({} 0)", "({} GND)"):
            edited = template
            selected = []
            for net, value in levels.items():
                source = f"v{net}"
                original = next(line for line in template.splitlines() if line.startswith(source + " "))
                wave = f"pwl(0 0 1n 0 2n {value} 4n {value})"
                edited = edited.replace(original, f"{source} {terminals.format(net)} {wave}")
                selected.append(f"{source}_0 {terminals.format(net + '_0')} {wave}")
            path.write_text(edited)
            with mock.patch.object(G, "TEMPLATE", path):
                deck = pex_bench.build_bench(cell["reference"].read_text(), cell,
                                             "schematic", "ref.spice", "0" * 64)
            check(f"array renames all three selected terminals in {terminals}",
                  all(card in deck.splitlines() for card in selected))
            if shutil.which("ngspice"):
                expected = {f"{net}_0": value for net, value in levels.items()}
                expected.update(wl_1=0, bl_1=0, rwl_1=G.params()["VDD"])
                check_stimulus_voltages(f"PEX array {terminals}", deck, expected, path.parent)


def test_bias_tokens_in_stimulus() -> None:
    params = [line for line in G.TEMPLATE.read_text().splitlines() if line.startswith(".param ")]
    template = "\n".join([
        *params,
        "vwl wl 0 pwl(0 0 @@TSTEP@@ -@@VRBL@@)",
        "vbl bl 0 dc +@@VBL_DATA@@",
        "vrwl rwl 0 dc @@VSN_INIT@@",
        "vrbl rbl 0 dc -@@VBL_DATA@@",
        ".ic v(sn)=-@@VRBL@@",
    ])
    vdd = G.params()["VDD"]
    simulate = shutil.which("ngspice") is not None
    if not simulate:
        print("skip ngspice voltage measurements (ngspice unavailable)")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "template.spice"
        path.write_text(template)
        with (mock.patch.object(G, "TEMPLATE", path), mock.patch.object(G.R, "_TEMPLATE_TEXT", template),
              mock.patch.object(G.R, "TSTEP", "4n")):
            for stored, data, initial in ((0, 0, vdd), (1, vdd, 0)):
                local = G.R.render_netlist(Path("lib"), "tt", 27, 6e-16, vdd / 2,
                                           data, initial, 5e-9, 1e-11, Path("out"))
                stimulus = [line for line in local.splitlines() if not line.startswith(".param ")]
                expected = {"wl": -vdd / 4, "bl": data, "rwl": initial, "rbl": -data, "sn": -vdd / 2}
                batch = G.render_deck(stored, 0.6)
                check(f"batch d{stored} supplies the corresponding stored-value biases",
                      f".param VBL_DATA = {data:g}" in batch and f".param VSN_INIT = {initial:g}" in batch)
                benches = {f"batch d{stored}": batch}
                if simulate:
                    check_stimulus_voltages(f"local d{stored}", local, expected, path.parent)
                if stored == 1:  # PEX measures a write of one.
                    for name, cell in pex_bench.CELLS.items():
                        benches[f"PEX {name}"] = pex_bench.build_bench(
                            cell["reference"].read_text(), cell, "schematic", "ref.spice", "0" * 64,
                        )
                for label, deck in benches.items():
                    voltages = expected
                    if label == "PEX array":
                        for card in stimulus:
                            if card.split()[0] in ("vwl", "vbl", "vrwl"):
                                source, net, tail = card.split(maxsplit=2)
                                check(f"PEX selected array {source} follows the local driver",
                                      f"{source}_0 {net}_0 {tail}" in deck.splitlines())
                        check("PEX array keeps its read-bitline bias and initial conditions",
                              all(f"vrbl_{c} rbl_{c} 0 dc {{VRBL}}" in deck for c in range(4))
                              and all(f".ic v({sn})={{VSN_INIT}}" in deck
                                      for sn in pex_bench.CELLS["array"]["sn_nets"]))
                        voltages = {"wl_0": -vdd / 4, "bl_0": vdd, "rwl_0": 0,
                                    "rbl_0": vdd / 2, "sn_0_0": 0}
                    else:
                        check(f"{label} binds all five cards as the local driver does",
                              all(card in deck.splitlines() for card in stimulus))
                    if simulate:
                        check_stimulus_voltages(label, deck, voltages, path.parent)


def test_reduce_t_ret() -> None:
    def ladder_ms(crossed: dict[float, float]) -> dict:
        m = {G.ladder_name(mv): crossed.get(mv / 1000) for mv in G.LADDER_MV}
        m["v_sn_hold_start_v"] = 1.2
        return m

    # threshold 0.3 V inside the crossed rungs -> value, pass/fail vs the
    # ratified benchmark
    crossed = {lv: 1.0 - 2.0 * lv for lv in (0.25, 0.275, 0.3, 0.325, 0.35)}
    row = pex_bench.reduce_t_ret(ladder_ms(crossed), 5e-3)
    check("resolved crossing yields a value", row["value"] is not None, str(row))
    check("resolved long retention passes the ratified benchmark",
          row["status"] == "pass", row["status"])
    fast = {lv: 1.0 - 2.0 * lv for lv in (0.25, 0.275, 0.3, 0.325, 0.35)}
    fast = {lv: 9.0e-6 * (1.0 - lv) for lv in fast}
    row = pex_bench.reduce_t_ret(ladder_ms(fast), 5e-3)
    check("measured retention below the benchmark is a numerical failure",
          row["status"] == "fail" and row["value"] < pex_bench.T_RET_MIN_S, str(row))
    # written level below delta_v -> unreachable threshold, null + cause
    m = ladder_ms({})
    m["v_sn_hold_start_v"] = 0.87
    row = pex_bench.reduce_t_ret(m, 5e-3)
    check("unreachable threshold is null with cause and window",
          row["value"] is None and row["status"] == "error"
          and "floor" in row["message"] and "5.000000e-03" in row["message"], str(row))
    # reachable threshold but no crossed rungs -> null with cause and window
    m = ladder_ms({})
    row = pex_bench.reduce_t_ret(m, 4e-4)
    check("uncrossed ladder is null with cause and window",
          row["value"] is None and row["status"] == "error"
          and "ladder" in row["message"] and "4.000000e-04" in row["message"], str(row))


def test_param_block_tracks_vdd() -> None:
    """Issue #441: the bench's `.param VBL_DATA` / `VRBL` must be derived
    from the template's VDD through gen_bitcell_transient.param_block (the
    shared single definition), not hardcoded -- an overridden or updated
    VDD must propagate into the rendered bench."""
    cell = pex_bench.CELLS["bitcell"]
    dut = cell["reference"].read_text()
    base = G.params()
    for vdd in (1.8, 1.2):
        with mock.patch.object(G, "params", return_value=dict(base, VDD=vdd)):
            bench = pex_bench.build_bench(dut, cell, "schematic", "ref.spice", "0" * 64)
        stale = ".param VBL_DATA = 1.8" in bench and vdd != 1.8
        check(f"VBL_DATA/VRBL track the template VDD ({vdd:g})",
              f".param VBL_DATA = {vdd:g}" in bench
              and f".param VRBL   = {vdd / 2.0:g}" in bench
              and not stale,
              "bench does not derive VBL_DATA/VRBL from VDD")


def test_check_pdk_root_fails_closed() -> None:
    """Issue #441: check_pdk_root goes through _evidence_common's
    pdk_revision_problems, so an unidentifiable tree (missing SOURCES) or
    one at another revision fails closed; only the pinned revision
    passes."""
    other = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
    cases = [
        ("missing SOURCES", None),
        ("mismatched SOURCES", f"open_pdks {other}\n"),
        ("pinned revision", f"open_pdks {G.PIN}\n"),
    ]
    for label, body in cases:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            variant = root / "sky130A"
            variant.mkdir()
            if body is not None:
                (variant / "SOURCES").write_text(body)
            with mock.patch.object(M, "resolve_pdk_root", return_value=root):
                try:
                    result: object = M.check_pdk_root()
                except SystemExit as e:
                    result = e
            if body == f"open_pdks {G.PIN}\n":
                check(f"check_pdk_root passes on the {label}",
                      result == root, str(result))
            else:
                check(f"check_pdk_root fails closed on {label}",
                      isinstance(result, SystemExit) and "sky130A" in str(result),
                      str(result))


# Distinctive exit the recording klt stand-in returns on --version. The
# runner's `set -e` turns it into the script's own status, so a scratch run
# stops at the version invocation, before extraction or simulation.
KLT_STUB_EXIT = 86
# Every klt on the path -- the GCEDRAM_KLT_BIN override, a cached
# study-local venv binary, and the one the uv stand-in "installs" -- is
# this stand-in, logging "its path, argv, GCEDRAM_KLT_BIN=value".
KLT_STUB_BODY = (
    """printf '%s %s GCEDRAM_KLT_BIN=%s\\n' "$0" "$*" "${GCEDRAM_KLT_BIN-UNSET}" >>"$KLT_LOG"
[ "${1:-}" = --version ] && exit """
    + str(KLT_STUB_EXIT)
    + "\nexit 0\n"
)
PINNED_INSTALL = "pip install --quiet --python {venv}/bin/python klayout-tools==0.9.1"


def _run_pex_scratch(tools: dict[str, str], klt_env: str | None,
                     cached: bool, with_uv: bool) -> dict[str, object]:
    """Run a copy of run_pex.sh in a scratch git checkout (issue #546).

    PATH holds only git, date and mkdir plus, when ``with_uv``, a recording
    uv stand-in -- so uv is genuinely absent otherwise. ``klt_env`` is the
    GCEDRAM_KLT_BIN the runner sees: "override" names a stand-in outside
    the study, "" is an empty override, None leaves it unset. ``cached``
    seeds work/klt-0.9.1/bin/klt. Returns the exit status, stderr, each
    stand-in's logged calls, and the paths it used.
    """
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        scratch = root / "repo"
        study = scratch / "sim" / "pex_bitcell_array"
        study.mkdir(parents=True)
        shutil.copy2(STUDY_DIR / "run_pex.sh", study / "run_pex.sh")
        # run_pex.sh names the venv relative to the toplevel, so that is how
        # the stand-ins see it too.
        venv_rel = "sim/pex_bitcell_array/work/klt-0.9.1"
        venv = scratch / venv_rel
        venv_klt = venv / "bin" / "klt"
        override = root / "override-klt"
        bin_dir = root / "bin"
        bin_dir.mkdir()
        for name in ("git", "date", "mkdir"):
            (bin_dir / name).symlink_to(tools[name])

        def write_executable(path: Path, body: str) -> None:
            path.write_text(f"#!{tools['bash']}\n{body}")
            path.chmod(0o755)

        write_executable(root / "klt-stub", KLT_STUB_BODY)
        write_executable(override, KLT_STUB_BODY)
        if cached:
            venv_klt.parent.mkdir(parents=True)
            write_executable(venv_klt, KLT_STUB_BODY)
        if with_uv:
            write_executable(
                bin_dir / "uv",
                'printf \'%s\\n\' "$*" >>"$UV_LOG"\n'
                'if [ "${1:-}" = venv ]; then\n'
                f'    "{tools["mkdir"]}" -p "$2/bin"\n'
                f'    "{tools["cp"]}" "$KLT_STUB_SRC" "$2/bin/klt"\n'
                "fi\n"
                "exit 0\n",
            )
        env = {
            "PATH": str(bin_dir),
            "HOME": str(root),
            "KLT_LOG": str(root / "klt.log"),
            "UV_LOG": str(root / "uv.log"),
            "KLT_STUB_SRC": str(root / "klt-stub"),
        }
        subprocess.run([tools["git"], "init", "-q", str(scratch)], env=env, check=True)
        if klt_env == "override":
            env["GCEDRAM_KLT_BIN"] = str(override)
        elif klt_env is not None:
            env["GCEDRAM_KLT_BIN"] = klt_env
        proc = subprocess.run(
            [tools["bash"], str(study / "run_pex.sh")],
            cwd=scratch, env=env, capture_output=True, text=True, timeout=120,
        )

        def logged(name: str) -> list[str]:
            path = root / name
            return path.read_text().splitlines() if path.exists() else []

        return {
            "rc": proc.returncode,
            "stderr": proc.stderr,
            "klt_calls": logged("klt.log"),
            "uv_calls": logged("uv.log"),
            "venv_exists": venv.exists(),
            "override": str(override),
            "venv_klt": f"{venv_rel}/bin/klt",
            "venv_dir": venv_rel,
        }


def test_run_pex_klt_resolution() -> None:
    """Issue #546: run_pex.sh resolves GCEDRAM_KLT_BIN first and requires
    uv only when the study-local klt needs installing, so an override or a
    cached venv reaches klt's --version with uv absent; a missing default
    still runs the pinned 0.9.1 bootstrap, or fails closed without uv."""
    tools = {name: shutil.which(name) for name in ("bash", "git", "date", "mkdir", "cp")}
    missing = sorted(name for name, found in tools.items() if found is None)
    if missing:
        check("run_pex scratch checkout prerequisites", False, f"not on PATH: {missing}")
        return

    # An explicit override, no cached venv: the override runs whether uv is
    # absent or present -- never a download of a second copy.
    for with_uv in (False, True):
        r = _run_pex_scratch(tools, "override", cached=False, with_uv=with_uv)
        label = "uv present" if with_uv else "uv absent"
        check(f"override reaches --version with {label}",
              r["rc"] == KLT_STUB_EXIT
              and r["klt_calls"] == [f"{r['override']} --version GCEDRAM_KLT_BIN={r['override']}"],
              f"rc={r['rc']} calls={r['klt_calls']} stderr={r['stderr']!r}")
        check(f"override with {label} bootstraps no study-local venv",
              not r["venv_exists"] and r["uv_calls"] == [],
              f"venv_exists={r['venv_exists']} uv_calls={r['uv_calls']}")

    # The override still wins when a cached venv is present.
    r = _run_pex_scratch(tools, "override", cached=True, with_uv=False)
    check("override takes precedence over a cached venv",
          r["rc"] == KLT_STUB_EXIT
          and r["klt_calls"] == [f"{r['override']} --version GCEDRAM_KLT_BIN={r['override']}"],
          f"rc={r['rc']} calls={r['klt_calls']}")

    # No override, uv absent, cached venv: the cached klt runs and is the
    # one exported to the harness.
    r = _run_pex_scratch(tools, None, cached=True, with_uv=False)
    check("cached venv reaches --version with uv absent",
          r["rc"] == KLT_STUB_EXIT
          and r["klt_calls"] == [f"{r['venv_klt']} --version GCEDRAM_KLT_BIN={r['venv_klt']}"],
          f"rc={r['rc']} calls={r['klt_calls']} stderr={r['stderr']!r}")
    check("cached venv is not rebuilt", r["uv_calls"] == [], str(r["uv_calls"]))

    # Empty override, no cache: the pinned bootstrap runs, then the
    # installed klt's --version.
    r = _run_pex_scratch(tools, "", cached=False, with_uv=True)
    check("missing default runs the pinned 0.9.1 bootstrap",
          r["uv_calls"] == [f"venv {r['venv_dir']}",
                            PINNED_INSTALL.format(venv=r["venv_dir"])],
          str(r["uv_calls"]))
    check("bootstrapped klt reaches --version",
          r["rc"] == KLT_STUB_EXIT and r["venv_exists"]
          and r["klt_calls"] == [f"{r['venv_klt']} --version GCEDRAM_KLT_BIN={r['venv_klt']}"],
          f"rc={r['rc']} calls={r['klt_calls']}")

    # No override, no cache, uv absent: still fails closed before klt.
    r = _run_pex_scratch(tools, None, cached=False, with_uv=False)
    check("missing default without uv fails closed",
          r["rc"] == 1 and "uv is required to build the pinned klt" in r["stderr"]
          and r["klt_calls"] == [] and not r["venv_exists"],
          f"rc={r['rc']} stderr={r['stderr']!r} calls={r['klt_calls']}")


def main() -> int:
    test_references_fresh()
    test_bitcell_reference()
    test_array_reference()
    test_committed_extracts()
    test_hold_measurements_for()
    test_bench_shape()
    test_write_wordline_tracks_template()
    test_array_source_terminals()
    test_bias_tokens_in_stimulus()
    test_param_block_tracks_vdd()
    test_check_pdk_root_fails_closed()
    test_reduce_t_ret()
    test_run_pex_klt_resolution()
    if FAILURES:
        print(f"\n{len(FAILURES)} failure(s)")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
