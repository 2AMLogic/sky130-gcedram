#!/usr/bin/env python3
"""Generate the column-periphery comparison deck and `klt sim` request (issue #114).

Stdlib only. Writes, next to this file:

* ``column_periphery.spice`` -- a *circuit body* (no ``.control``/``.end``), as
  ``klt sim`` requires, FLAT and self-contained. The slice and latch device
  cards are copied from ``design/column_periphery.spice`` and
  ``design/sense_latch.spice``; the bitcell cards from
  ``design/gain_cell_2t.spice`` (``design/test_column_periphery.py`` checks the
  deck still equals the schematic-derived netlists).
* ``request.json`` -- the ``klt sim`` request: five global process corners x
  {27 C, 125 C}, one ``tran`` per corner; every case is an independent
  parallel instance inside that one deck.

The 4-row column, the sense latch and the ``.ic`` cards are emitted by the
shared helpers of ``sim/sense-stage/gen_sense_stage.py`` (issue #456). The
shared control sources, column block, slice-device cards and core ``.meas``
templates that ``gen_isolation_study.py`` (issue #117) also emits are the
helpers of this module (issue #468), so the two decks cannot drift.

Instance kinds (each: 4-row column, row 0 written then read, latch enabled):

* ``ideal_w1/w0``  the existing ideal-source setup (100 ohm ideal precharge
                   switch, ideal write-bitline source, latch directly on rbl).
* ``real_w1/w0``   the same column with the designed slice: PMOS precharge,
                   tri-state write driver, rbl/ref isolation gates.
* ``sw_<W>``       precharge-width sweep (real slice, '1' data; only the
                   precharge metrics are used) -- the sizing evidence.

Re-run after editing any constant; the tests fail if committed files are stale.

PROPOSED, NOT RATIFIED: the corner/temperature set is the restricted range of
``spec/operating-range-decision-PROPOSED.md`` (27 C and 125 C, five global
corners, VDD = 1.8 V). Nothing outside it is simulated.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "sim" / "retention"))
from derive_retention import load_extracted_c_sn  # noqa: E402
sys.path.insert(0, str(REPO / "sim"))
from _evidence_common import VDD_V, fmt_g6, parse_cards  # noqa: E402
from klt_request import build_request as klt_request  # noqa: E402
sys.path.insert(0, str(REPO / "sim" / "sense-stage"))
import gen_sense_stage as S  # noqa: E402

NETLIST_PATH = HERE / "column_periphery.spice"
REQUEST_PATH = HERE / "request.json"
DESIGN = REPO / "design"
# The slice device cards exactly as design/column_periphery.spice had them when issue #114 recorded its
# evidence (sha256 of the schematic then: 8f90e5e3...). design/column_periphery.sch has since been
# revised (issue #117), so this generator no longer reads it: the #114 deck and request must stay
# reproducible from the design #114 actually simulated. design/test_column_periphery.py checks the
# recorded deck against the revised schematic only where they still coincide.
SLICE_114_CARDS: dict[str, tuple[list[str], str, str]] = {
    "MPPRE": (['rbl', 'pre_b', 'vpre', 'vpre'], "sky130_fd_pr__pfet_01v8",
        "L=0.15 W=4 nf=1 ad=1.16 as=1.16 pd=8.58 ps=8.58 nrd=0.0725 nrs=0.0725 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MPU1": (['x', 'dinb', 'vdd', 'vdd'], "sky130_fd_pr__pfet_01v8",
        "L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MPU2": (['wbl', 'wenb', 'x', 'vdd'], "sky130_fd_pr__pfet_01v8",
        "L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MND2": (['wbl', 'wen', 'y', 'GND'], "sky130_fd_pr__nfet_01v8",
        "L=0.15 W=0.5 nf=1 ad=0.145 as=0.145 pd=1.58 ps=1.58 nrd=0.58 nrs=0.58 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MND1": (['y', 'dinb', 'GND', 'GND'], "sky130_fd_pr__nfet_01v8",
        "L=0.15 W=0.5 nf=1 ad=0.145 as=0.145 pd=1.58 ps=1.58 nrd=0.58 nrs=0.58 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MNI": (['wbl', 'wenb', 'GND', 'GND'], "sky130_fd_pr__nfet_01v8",
        "L=0.15 W=0.42 nf=1 ad=0.1218 as=0.1218 pd=1.42 ps=1.42 nrd=0.69047619047619 nrs=0.69047619047619 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MNS": (['sbl', 'sel', 'rbl', 'GND'], "sky130_fd_pr__nfet_01v8",
        "L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MPS": (['sbl', 'selb', 'rbl', 'vdd'], "sky130_fd_pr__pfet_01v8",
        "L=0.15 W=2 nf=1 ad=0.58 as=0.58 pd=4.58 ps=4.58 nrd=0.145 nrs=0.145 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MNSR": (['sref', 'sel', 'ref', 'GND'], "sky130_fd_pr__nfet_01v8",
        "L=0.15 W=1 nf=1 ad=0.29 as=0.29 pd=2.58 ps=2.58 nrd=0.29 nrs=0.29 sa=0 sb=0 sd=0 mult=1 m=1"),
    "MPSR": (['sref', 'selb', 'ref', 'vdd'], "sky130_fd_pr__pfet_01v8",
        "L=0.15 W=2 nf=1 ad=0.58 as=0.58 pd=4.58 ps=4.58 nrd=0.145 nrs=0.145 sa=0 sb=0 sd=0 mult=1 m=1"),
}

EXTRACT_JSON = REPO / "layout" / "gain_cell_2t.extract.parasitics.json"

# ---- scope: restricted range of the PROPOSED record (nothing outside it) ----
PROCESS_CORNERS = ["tt", "ss", "ff", "sf", "fs"]
TEMPS_C = [27, 125]

# ---- bias / timing (contract inputs, SENSE_INPUT_CONTRACT.md) ----
VRBL_V = 0.9                   # precharge level (contract)
DREF_V = 0.1                   # reference = VRBL - 0.1 V (sense-stage ASSUMPTION)
C_RBL_F = 10e-15               # ASSUMPTION (contract; not extracted, #88 pending)
C_WBL_F = 10e-15               # ASSUMPTION: write-bitline load, same value as C_RBL; not extracted
N_ROWS = 4
SN_HOLD1_V = 1.0               # rows 1..3 hold this when the data is '1' (STUDY-ASSUMPTION, as sense-stage)
T_EDGE_S = 100e-12
T_PRE_ON_S = 1e-9              # precharge asserts here (rbl starts at 0 V = fully discharged)
T_PRE_BUDGET_S = 2e-9          # precharge phase of t_row_refresh_op `anchored` (sim/refresh-overhead)
SETTLE_V = 0.01                # settled = within 10 mV of VRBL (ASSUMPTION)
T_WBL_ON_S = 10e-9
T_WL_ON_S = 12e-9              # WL rises 2 ns after the bitline moves (loaded-column TBL_LAG)
T_WL_OFF_S = 32e-9             # 20 ns pulse (existing write pulse)
T_WBL_OFF_S = 34e-9
T_WRCHK_S = 45e-9              # stored level sampled here (wbl idle again, ~13 ns after WL fell)
T_READ_S = 60e-9               # select edge
T_PRE_GAP_S = 2e-9             # precharge released 2 ns before select (contract)
T_EN_S = T_READ_S + 10e-9      # sense instant 10 ns after select edge (contract)
T_ISO_LEAD_S = 0.5e-9          # isolation gates open this long before the latch enable (ASSUMPTION)
T_STOP_S = T_EN_S + 20e-9

# ---- precharge-width sweep (um) for the sizing evidence ----
PRE_W_SWEEP_UM = [1.0, 2.0, 4.0, 8.0]
DIFF_UM = 0.29


def set_width(params: str, w_um: float, sig_digits: int = 6) -> str:
    """Rewrite W and ALL width-dependent geometry for a sweep width.

    Single-finger xschem/bitcell convention (as in design/*.spice):
    ad = as = W * 0.29, pd = ps = 2 * (W + 0.29), nrd = nrs = 0.29 / W.
    Every one of the six must follow W (nrd/nrs were missed in the first
    sweep, run 20261009T204412Z; design/test_column_periphery.py now checks
    the full geometry). ``sig_digits`` is the significant-digit count of every
    written number: 6 (``fmt_g6``) here; the isolation study passes 14, the
    precision xschem writes.
    """
    ad = w_um * DIFF_UM
    pd = 2 * (w_um + DIFF_UM)
    nr = DIFF_UM / w_um

    def num(v: float) -> str:
        return f"{v:.{sig_digits}g}"

    p = re.sub(r"\bW=\S+", f"W={num(w_um)}", params)
    for k, v in (("ad", ad), ("as", ad), ("pd", pd), ("ps", pd), ("nrd", nr), ("nrs", nr)):
        p, n = re.subn(rf"\b{k}=\S+", f"{k}={num(v)}", p)
        if n != 1:
            raise ValueError(f"set_width: expected exactly one {k}= in {params!r}")
    return p


def card_width(params: str) -> float:
    """The baseline W (um) a device card's parameter string carries."""
    return float(re.search(r"\bW=(\S+)", params).group(1))


def resize_card_params(params: str, w_um: float, *, sig_digits: int = 6) -> str | None:
    """A device card's parameters resized to ``w_um``: None when ``w_um <= 0`` (the device is
    omitted), the card untouched when ``w_um`` is its own baseline W (so an unresized card equals
    the schematic-derived netlist byte for byte), else ``set_width`` at ``sig_digits``."""
    if w_um <= 0:
        return None
    if abs(w_um - card_width(params)) > 1e-12:
        return set_width(params, w_um, sig_digits=sig_digits)
    return params


def param_lines(c_sn_f: float) -> list[str]:
    """The deck's ``.param`` cards; ``c_sn_f`` is the extracted storage-node capacitance (F)."""
    return [
        f".param VDD     = {fmt_g6(VDD_V)}",
        f".param VRBL    = {fmt_g6(VRBL_V)}   $ ASSUMPTION (contract)",
        f".param VREF    = {fmt_g6(VRBL_V - DREF_V)}   $ ASSUMPTION: VRBL - 0.1 V (as sense-stage)",
        f".param TEDGE   = {fmt_g6(T_EDGE_S)}",
        f".param C_RBL   = {fmt_g6(C_RBL_F)}   $ ASSUMPTION (contract; not extracted)",
        f".param C_WBL   = {fmt_g6(C_WBL_F)}   $ ASSUMPTION (not extracted)",
        f".param C_SN    = {fmt_g6(c_sn_f)}   $ extracted-from-netlist (layout/gain_cell_2t.extract.parasitics.json)",
    ]


def emit_ideal_periphery(a, n: str, rb: str, wb: str, d: int) -> None:
    """The ideal-source periphery of instance ``n`` (the existing testbench setup): the ideal precharge
    switch on ``rb`` (pca) and the ideal write-bitline source on ``wb`` -- same edges as the WEN
    window, at the data level ``d``."""
    a(f"spa_{n} prea {rb} pca 0 swpre   $ existing ideal precharge switch")
    lvl = "{VDD}" if d == 1 else "0"
    a(f"vwbl_{n} {wb} 0 pwl(0 0 {fmt_g6(T_WBL_ON_S)} 0 {fmt_g6(T_WBL_ON_S + T_EDGE_S)} {lvl} "
      f"{fmt_g6(T_WBL_OFF_S)} {lvl} {fmt_g6(T_WBL_OFF_S + T_EDGE_S)} 0)   $ ideal write source")


def emit_precharge_pair(a, suffix: str, tr_s: float, *, comments: bool = False) -> None:
    """The precharge-control pair ``vpca<suffix>`` (active high) / ``vpcb<suffix>`` (active low):
    asserted at ``T_PRE_ON_S``, released ``T_PRE_GAP_S`` before the read select with an edge of
    ``tr_s``. Both decks share the 100 ps default; the #117 study also emits one pair per
    release-edge variant. Source names sit in the control block's 5-column layout, which a
    suffixed name overflows; only the #114 deck carries the inline comments."""
    t_pre_rel = T_READ_S - T_PRE_GAP_S
    e, te = fmt_g6(T_PRE_ON_S), fmt_g6(T_PRE_ON_S + T_EDGE_S)
    c = "   $ active-high precharge" if comments else ""
    cb = "   $ active-low precharge" if comments else ""
    a(f"{('vpca' + suffix).ljust(5)} pca{suffix} 0 pwl(0 0 {e} 0 {te} {{VDD}} {fmt_g6(t_pre_rel)} {{VDD}} {fmt_g6(t_pre_rel + tr_s)} 0){c}")
    a(f"{('vpcb' + suffix).ljust(5)} pcb{suffix} 0 pwl(0 {{VDD}} {e} {{VDD}} {te} 0 {fmt_g6(t_pre_rel)} 0 {fmt_g6(t_pre_rel + tr_s)} {{VDD}}){cb}")


def emit_select_pair(a, suffix: str, t_iso_s: float) -> None:
    """The isolation-select pair ``vsel<suffix>`` (active high) / ``vselb<suffix>`` (active low):
    the gates close at ``t_iso_s``, the lead before the latch enable."""
    a(f"vsel{suffix}  sel{suffix}  0 pwl(0 {{VDD}} {fmt_g6(t_iso_s)} {{VDD}} {fmt_g6(t_iso_s + T_EDGE_S)} 0)")
    a(f"vselb{suffix} selb{suffix} 0 pwl(0 0 {fmt_g6(t_iso_s)} 0 {fmt_g6(t_iso_s + T_EDGE_S)} {{VDD}})")


def emit_shared_controls(a, *, include_sel: bool = True, pre_comments: bool = True) -> None:
    """The control and bias sources every column-periphery deck shares: ``vdd``, the precharge,
    write-enable, wordline and read-select PWLs, the data and precharge-rail biases and the ideal
    precharge switch model. ``include_sel`` adds the single ``sel``/``selb`` pair of a deck whose
    instances all share one isolation lead (the #117 study emits a pair per lead value instead);
    ``pre_comments`` is the precharge pair's inline comment."""
    a("* ---- shared control (ideal digital edges) ----")
    a("vdd   vdd 0 dc {VDD}")
    emit_precharge_pair(a, "", T_EDGE_S, comments=pre_comments)
    a(f"vwen  wen 0 pwl(0 0 {fmt_g6(T_WBL_ON_S)} 0 {fmt_g6(T_WBL_ON_S + T_EDGE_S)} {{VDD}} {fmt_g6(T_WBL_OFF_S)} {{VDD}} {fmt_g6(T_WBL_OFF_S + T_EDGE_S)} 0)")
    a(f"vwenb wenb 0 pwl(0 {{VDD}} {fmt_g6(T_WBL_ON_S)} {{VDD}} {fmt_g6(T_WBL_ON_S + T_EDGE_S)} 0 {fmt_g6(T_WBL_OFF_S)} 0 {fmt_g6(T_WBL_OFF_S + T_EDGE_S)} {{VDD}})")
    a("vdinb1 dinb1 0 dc 0          $ data '1': wbl = NOT dinb = VDD")
    a("vdinb0 dinb0 0 dc {VDD}      $ data '0'")
    a(f"vwl   wl 0 pwl(0 0 {fmt_g6(T_WL_ON_S)} 0 {fmt_g6(T_WL_ON_S + T_EDGE_S)} {{VDD}} {fmt_g6(T_WL_OFF_S)} {{VDD}} {fmt_g6(T_WL_OFF_S + T_EDGE_S)} 0)")
    a(f"vrwls rwl_sel 0 pwl(0 {{VDD}} {fmt_g6(T_READ_S)} {{VDD}} {fmt_g6(T_READ_S + T_EDGE_S)} 0)")
    a("vrwld rwl_des 0 dc {VDD}")
    if include_sel:
        emit_select_pair(a, "", T_EN_S - T_ISO_LEAD_S)
    a(f"ven   en  0 pwl(0 0 {fmt_g6(T_EN_S)} 0 {fmt_g6(T_EN_S + T_EDGE_S)} {{VDD}})")
    a(f"venb  enb 0 pwl(0 {{VDD}} {fmt_g6(T_EN_S)} {{VDD}} {fmt_g6(T_EN_S + T_EDGE_S)} 0)")
    a("vprea prea 0 dc {VRBL}       $ ASSUMPTION: ideal 0.9 V precharge rail")
    a("vpref pref 0 dc {VREF}")
    a(".model swpre sw(vt=0.9 vh=0.1 ron=100 roff=1e12)")


def emit_column_block(a, ics: list[str], n: str, d: int, wr_card: tuple, rd_card: tuple, *,
                      crbl_expr: str = "{C_RBL}", refpre_ideal: bool = True,
                      refpre_comment: str = "reference-side precharge stays an ideal switch") -> None:
    """The 4-row column under instance ``n`` and its bitline / reference loads: the bitcells
    (row 0 written then read, rows 1..3 holding), the ``crbl``/``cwbl``/``cref`` cards and the
    three ICs. ``wr_card``/``rd_card`` are the write- and read-device (model, params) of the
    gain cell. ``crbl_expr`` is the rbl-load card's value (the #117 study overrides it per
    instance); ``refpre_ideal`` adds the ideal reference-side precharge switch of the #114
    testbench convention, commented with ``refpre_comment``."""
    rb, rf, wb = f"rbl_{n}", f"ref_{n}", f"wbl_{n}"

    def sn_ic(r: int) -> float:
        # row 0 starts at the OPPOSITE of the data (genuine overwrite); rows 1..3 at the data level
        return (0.0 if d == 1 else SN_HOLD1_V) if r == 0 else (SN_HOLD1_V if d == 1 else 0.0)

    # column: write access M_WR source on wbl, read M_RD drain on rbl
    S.emit_column_cells(a, ics, n, rb, wb, wr_card, rd_card,
                        rwl=("rwl_sel", "rwl_des"), wwl=("wl", "0"), sn_ic=sn_ic, n_rows=N_ROWS)
    a(f"crbl_{n} {rb} 0 {crbl_expr}")
    a(f"cwbl_{n} {wb} 0 {{C_WBL}}")
    a(f"cref_{n} {rf} 0 {{C_RBL}}   $ ASSUMPTION: ideal matched dummy load")
    if refpre_ideal:
        a(f"spr_{n} pref {rf} pca 0 swpre   $ {refpre_comment}")
    ics += [f"v({rb})=0", f"v({rf})={fmt_g6(VRBL_V - DREF_V)}", f"v({wb})=0"]


def emit_slice_devices(a, n: str, cards: dict, netmap: dict, *, widths: dict | None = None,
                       devices=None, sig_digits: int = 6) -> None:
    """The ``X<dev>_<n>`` cards of a slice. ``cards`` is ``{device: (nets, model, params)}``
    (``SLICE_114_CARDS`` or a copy); every net is mapped through ``netmap`` and an unmapped net
    becomes ``<net>_<n>``. ``widths`` holds per-device W overrides in um -- 0 omits the device,
    the baseline W leaves its card untouched, anything else resizes it
    (``resize_card_params`` at ``sig_digits``). ``devices`` restricts emission to those devices,
    in that order."""
    widths = widths or {}
    for dev in (devices or cards):
        nets, model, params = cards[dev]
        if dev in widths:
            params = resize_card_params(params, widths[dev], sig_digits=sig_digits)
            if params is None:
                continue  # device omitted
        nn = [netmap.get(x, f"{x}_{n}") for x in nets]
        a(f"X{dev}_{n} {' '.join(nn)} {model} {params}")


def instances() -> list[dict]:
    pts = []
    for kind in ("ideal", "real"):
        for d in (1, 0):
            pts.append(dict(kind=kind, data=d, name=f"{kind}_w{d}"))
    for w in PRE_W_SWEEP_UM:
        pts.append(dict(kind="sweep", data=1, w=w, name=f"sw_{round(w * 100):04d}"))
    for i, p in enumerate(pts):
        p["idx"] = i
    return pts


def build_netlist(c_sn_f: float) -> str:
    cell = parse_cards(DESIGN / "gain_cell_2t.spice")
    latch = parse_cards(DESIGN / "sense_latch.spice")
    per = SLICE_114_CARDS
    wr_m, wr_p = cell["M_WR"][1], cell["M_WR"][2]
    rd_m, rd_p = cell["M_RD"][1], cell["M_RD"][2]
    pts = instances()
    L: list[str] = []
    a = L.append
    a("* column_periphery.spice -- ideal-source vs designed column periphery on the 2T gain-cell")
    a("* column (issue #114). GENERATED by gen_column_periphery.py; do not edit by hand.")
    a("*")
    a("* PROPOSED/UNRATIFIED SCOPE: corners/temperatures come from")
    a("* spec/operating-range-decision-PROPOSED.md (27 C and 125 C only). Inputs follow")
    a("* sim/loaded-column/cold-corner/SENSE_INPUT_CONTRACT.md (baseline column).")
    a("* CIRCUIT BODY for `klt sim`: no .control/.end; PDK .lib/.temp cards are appended per corner.")
    a("*")
    a("* Instance kinds: ideal_w<d> = existing ideal sources (100 ohm switch, ideal write source, latch")
    a("* on rbl); real_w<d> = designed slice (design/column_periphery.spice); sw_<W*100> = precharge")
    a("* width sweep (W in um x100). d = data written to row 0 ('1' or '0').")
    a("*")
    a("* ASSUMPTIONS (labelled; none is a spec value): C_RBL, C_WBL, VRBL, vpre rail an ideal 0.9 V")
    a("* source, 4-row column, all four SN at one level before the write except the written row,")
    a("* sense instant, reference level, ideal reference-side precharge and matched dummy load, ideal")
    a("* digital control edges (100 ps), global corners only.")
    a("")
    L += param_lines(c_sn_f)
    a("")
    emit_shared_controls(a)
    a("")
    ics: list[str] = []
    for p in pts:
        n, d, kind = p["name"], p["data"], p["kind"]
        rb, rf, wb = f"rbl_{n}", f"ref_{n}", f"wbl_{n}"
        a(f"* ---- instance {p['idx']}: {n} ----")
        emit_column_block(a, ics, n, d, (wr_m, wr_p), (rd_m, rd_p))
        if kind == "ideal":
            sbl, sref = rb, rf
            emit_ideal_periphery(a, n, rb, wb, d)
        else:
            sbl, sref = f"sbl_{n}", f"sref_{n}"
            netmap = {"rbl": rb, "sbl": sbl, "ref": rf, "sref": sref, "wbl": wb,
                      "pre_b": "pcb", "vpre": "prea", "dinb": f"dinb{d}",
                      "wen": "wen", "wenb": "wenb", "sel": "sel", "selb": "selb",
                      "vdd": "vdd", "GND": "0", "0": "0"}
            emit_slice_devices(a, n, per, netmap, widths={"MPPRE": p["w"]} if kind == "sweep" else None)
            ics += [f"v({sbl})=0", f"v({sref})={fmt_g6(VRBL_V - DREF_V)}"]
        S.emit_sense_latch(a, ics, n, sbl, sref, latch)
        a("")
    a("* initial conditions (tran uic): rbl fully discharged, stored levels, tail nodes")
    L += S.ic_lines(ics)
    a("")
    return "\n".join(L)


def precharge_meas(n: str) -> list[dict]:
    """The precharge-phase measurements of instance ``n``: the settle time to ``VRBL - SETTLE_V``
    and the rbl level when the precharge is released (both request builders emit them)."""
    f = lambda t: fmt_g6(t * 1e9)
    return [
        {"name": f"tpre_{n}", "unit": "s",
         "spice": f".meas tran tpre_{n} WHEN v(rbl_{n})={fmt_g6(VRBL_V - SETTLE_V)} RISE=1"},
        {"name": f"vrel_{n}", "unit": "V",
         "spice": f".meas tran vrel_{n} FIND v(rbl_{n}) AT={f(T_READ_S - T_PRE_GAP_S)}n"},
    ]


def sense_meas(n: str, *, include_snmin: bool = False) -> list[dict]:
    """The core sense-phase measurements of instance ``n``: the stored level at ``T_WRCHK_S``, the
    latch input at the enable, its output at ``T_STOP_S`` and the decision time.
    ``include_snmin`` adds the #117 study's minimum stored level between the wordline fall and
    ``T_WRCHK_S``, after ``sn``."""
    f = lambda t: fmt_g6(t * 1e9)
    meas = [{"name": f"sn_{n}", "unit": "V",
             "spice": f".meas tran sn_{n} FIND v(sn_{n}_0) AT={f(T_WRCHK_S)}n"}]
    if include_snmin:
        meas.append({"name": f"snmin_{n}", "unit": "V",
                     "spice": f".meas tran snmin_{n} MIN v(sn_{n}_0) FROM={f(T_WL_OFF_S)}n TO={f(T_WRCHK_S)}n"})
    meas += [
        {"name": f"din_{n}", "unit": "V",
         "spice": f".meas tran din_{n} FIND v(d_{n}) AT={f(T_EN_S)}n"},
        {"name": f"dend_{n}", "unit": "V",
         "spice": f".meas tran dend_{n} FIND v(d_{n}) AT={f(T_STOP_S)}n"},
        {"name": f"tdec_{n}", "unit": "s",
         "spice": f".meas tran tdec_{n} WHEN v(dabs_{n})=0.9 RISE=1 TD={f(T_EN_S)}n"},
    ]
    return meas


def build_request() -> dict:
    meas = []
    f = lambda t: fmt_g6(t * 1e9)
    for p in instances():
        n = p["name"]
        # lower-case names only (klayout-tools#2914)
        meas += precharge_meas(n)
        if p["kind"] == "sweep":
            continue
        meas += sense_meas(n)
    return klt_request("column_periphery.spice", {"process": PROCESS_CORNERS, "temperature_c": TEMPS_C},
                       f"10p {f(T_STOP_S)}n 0 50p uic", meas, 900)


def render() -> tuple[str, str]:
    c_sn_ff, _prov = load_extracted_c_sn(EXTRACT_JSON, "sn")
    return build_netlist(c_sn_ff * 1e-15), json.dumps(build_request(), indent=1) + "\n"


def main() -> int:
    net, req = render()
    NETLIST_PATH.write_text(net)
    REQUEST_PATH.write_text(req)
    print(f"wrote {NETLIST_PATH.name} ({len(instances())} instances) and {REQUEST_PATH.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
