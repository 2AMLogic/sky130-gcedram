# Row 2e design variant: read-device sizing `rd_w_0p84` (issue #507)

Row 2e fails its per-decision form at the committed reference (0.825097 V) at
all 30 Q6 points: the per-state margin is 73.6 .. 74.0 mV against a 161.568 mV
requirement (6 x 26.928 mV), and fs/-40 C is wrong-sign
([baseline grade](../results/row2e_grade_20261203T195415Z.json), issue #485).
This directory is the design work that issue scopes, measured the way the row
is graded. **It ratifies nothing and adopts nothing.** The threshold, the
grid and the reference are unchanged; `spec/` records the measured verdict,
including a failure.

## 1. Design rationale (written before the measurement)

Pre-registered 2026-12-05 on `main` at `ba93590d`, before any simulation of
this campaign was run. Section 4 records what was measured against section 3.

### The variant

One read-device sizing variant, `rd_w_0p84`: the bitcell read transistor
`M_RD` is widened from the minimum size to twice its width. Everything else
in the cell, the column, the latch, the load, the timing and the sense
instant is the baseline.

| | Baseline (design of record) | `rd_w_0p84` (variant, NOT adopted) |
|---|---|---|
| Device | `M_RD`, `sky130_fd_pr__nfet_01v8` | same model, same flavour |
| W / L (um) | 0.42 / 0.15 | **0.84** / 0.15 |
| `nf` / `mult` | 1 / 1 | 1 / 1 |
| `ad` = `as` (um^2) | 0.1218 | 0.2436 |
| `pd` = `ps` (um) | 1.42 | 2.26 |
| `nrd` = `nrs` | 0.69047619047619 | 0.345238095238 |
| `M_WR` | 0.42 / 0.15 | unchanged |

The diffusion parameters follow the design netlist's own convention
(`ad` = `as` = 0.29 um x W, `pd` = `ps` = 2 (W + 0.29 um), `nrd` = `nrs` =
0.29 um / W), applied by the cold-corner study's re-sizing rule
(`sim/loaded-column/cold-corner/run_variants.py`, `device_card`), which
reproduces the committed `design/gain_cell_2t.spice` card exactly at
W = 0.42 um. Both generated inputs of this campaign (the row 2a column deck
and the centred mismatch deck) take the card from that one function.

`design/gain_cell_2t.sch` and `design/gain_cell_2t.spice` are **not
modified**: the design of record stays the minimum-size cell. The variant is
a declared candidate measured beside the baseline, the way
[`sim/loaded-column/cold-read/`](../../loaded-column/cold-read/README.md)
measured it at the cold corners (issue #534), which named `rd_w_0p84` the
shared sizing experiment of this issue. A candidate that is not adopted does
not replace the design source, the layout, the LVS record or the extracted
`C_SN`.

### Why this lever

* `M_RD` has been at the minimum drawn size since the schematic was captured,
  as "a placeholder/first-pass choice, NOT yet driven by a read-current or
  sense-margin analysis" (`design/gain_cell_2t.sch`, `design/README.md`).
  The issue's implementation guidance makes that choice the first thing to
  test.
* Issue #507 names the ss/-40 C stored-'1' read level as one of the two edges
  that bind the common window ("read strength / `C_RBL` / sense timing"). A
  wider read device is the direct read-strength knob.
* The stored-'1' decision at the cold weak-read corners is limited by the
  read device's own Vth spread, which the committed grade leaves out of
  sigma. Widening the device reduces that spread by the model's own formula.

### Held fixed for the comparison (none of these is re-tuned)

| Quantity | Value | Source |
|---|---|---|
| Reference `VREF_C` | 0.825097 V (ASSUMPTION, not validated) | `gen_sense_mismatch.centred_reference()` of the baseline 2a summary |
| Bitline load `C_RBL` | 10 fF (ASSUMPTION) | `gen_sense_stage.C_RBL_F` |
| Precharge `VRBL`, select edge, sense instant, latch enable | 0.9 V, 10 ns, +10 ns | `gen_sense_stage` |
| Storage-node capacitance `C_SN` | 0.672741 fF | baseline layout extraction, `layout/gain_cell_2t.extract.parasitics.json` |
| Sense latch | `design/sense_latch.spice`, first-pass sizes | unchanged |
| Write drive, write pulse, read wordline | 1.8 V, 20 ns, 0 V | `cold-corner/variants.BASELINE` |
| Grid | tt/ss/ff/sf/fs x -40/27/125 C x fresh/refresh-bound | Q6 15-point grid |
| Threshold | 6 sigma per decision at the worst-corner sigma | `spec/row-2e-per-decision-threshold-decision-PROPOSED.md` |
| Monte Carlo scheme | n = 128 per corner, seed 20261202484, 12 probe offsets, 6 / 12 replicas | `gen_sense_mismatch.CENTRED_*` (the baseline's own sampling) |

`C_SN` is a declared limitation: no layout exists for the variant, so the
variant's storage node is simulated with the baseline cell's extraction. A
wider `M_RD` adds gate capacitance to the storage node; that is not modelled.

### Expected change in the stored-'1' discharge, stated before measuring

1. **Stronger read, lower stored-'1' level.** Twice the width at the same
   overdrive roughly doubles the read current, so `V(rbl|1)` at the sense
   instant should fall further at every corner, and the stored-'1' margin
   `V_REF - V(rbl|1)_max` should rise.
2. **The gain is small where it is needed.** A wider gate also couples the
   storage node down harder when the read wordline falls. The cold-corner
   study measured `sn` at the sense instant at fs/-40 C falling to 0.647 V at
   W = 0.84 um against 0.714 V at the baseline
   ([`cold-corner/README.md`](../../loaded-column/cold-corner/README.md) 2b),
   and found the wider device did not recover fs/-40 C. Under the current PDK
   pin the cold-read campaign measured, at the committed reference
   (run `20261203T100124Z`, fs and ss at -40 C, all 4 rows x 16 patterns):

   | -40 C | Baseline: V(rbl\|1)_max / margin | `rd_w_0p84`: V(rbl\|1)_max / margin |
   |---|---|---|
   | fs fresh | 0.8722151 V / -47.1181 mV | 0.8562718 V / **-31.2 mV** |
   | fs refresh-bound | 0.8744372 V / -49.3402 mV | 0.8588384 V / **-33.7 mV** |
   | ss refresh-bound | 0.7514844 V / +73.6 mV (stored '0' binds) | 0.7407576 V / **+71.9 mV** |

3. **The stored-'0' level is expected to move down, and it binds.** With a
   stored '0' the read device is off, and the bitline stays near its
   precharge level. The wider device couples the bitline down through its
   larger gate-to-drain capacitance at the read-wordline fall and leaks more
   subthreshold current: the cold-read run measured `V(rbl|0)_min` at
   0.8968938 .. 0.8970029 V against 0.8989171 .. 0.8989614 V, about 2.0 mV
   lower. At the committed reference the stored-'0' margin
   `V(rbl|0)_min - V_REF` is the smaller of the two at 27 of the baseline's 28
   inside-window points (at ss/-40 C refresh-bound the stored-'1' margin is
   smaller, by 0.25 mV). **The graded per-state margin is therefore expected
   to fall by about 2 mV, not to rise.**
4. **The read device's mismatch should narrow.** The pinned model draws each
   NFET's threshold with `sw_mm_vth0 / sqrt(L W mult)` times three geometry
   factors (`continuous/models_fet/sky130_fd_pr__nfet_01v8.spice`,
   `sw_mm_vth0_sky130_fd_pr__nfet_01v8 = 3.356e-03` V um,
   `continuous/models_global.spice`). That gives a per-instance Vth sigma of
   **55.45 mV** at 0.42/0.15 um (the "about 55 mV" of
   [`../README.md`](../README.md)) and **24.33 mV** at 0.84/0.15 um, a factor
   of 0.439: 1/sqrt(2) from the area and the rest from the narrow-width
   factor. The stored-'1' differential's spread at the weak-read corners
   should narrow with it. This is a figure from the model text, not a
   simulation.

### Pre-registered expectations for the full grid

| Quantity | Baseline (committed) | Expected for `rd_w_0p84` |
|---|---|---|
| fs/-40 C signed margin, fresh / refresh-bound | -47.1181 / -49.3402 mV | about -31 / -34 mV: **still negative** |
| Per-state margin at the 28 inside-window points | 73.6117 .. 74.0345 mV | about 72 mV, stored '0' binding at every point |
| Worst-corner latch sigma (stored-'0' sweep, sf/-40 C) | 26.928 mV [25.9328, 27.9763] | within about 0.5 mV of the baseline at each corner (the latch is unchanged; the same seed is reused) |
| Per-decision grade | FAIL, 0 of 30 | **FAIL, 0 of 30** |
| Separation form (`S >= 12 sigma`) | 26 of 30 | 26 of 30 |
| Stored-'1' end-to-end spread at ss/-40 C | din -743 .. +74 mV, 1017/1536 correct | narrower spread; the correct count is reported, not predicted |

The expected outcome is a **measured shortfall**: sizing alone does not make
row 2e pass. The issue accepts that outcome; a pass would have contradicted
items 2 and 3 above and would need its own explanation before it were
believed. What the campaign adds to the committed evidence is the full-grid
measurement of this lever in the row 2e form, with mismatch on, at the fixed
reference, and the separation of the latch offset (expected unchanged) from
the stored-'1' read spread (expected narrower).
