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
this campaign was run (commit `c6739e35`). Sections 3 and 4 record what was
measured against the expectations below; this section is left as it was
written.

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

## 2. How it was measured

Two campaigns on the batch fleet, then the committed grader. Both decks are
generated by the committed generators with the variant's read-device card,
and both take that card from one call
(`cold-corner/run_variants.py`, `device_card`), so the geometry is the same in
the row 2a deck and in the centred deck. `test_row2e_variant.py` checks that
the row 2a decks differ from the baseline decks in the read cards alone, and
that the centred deck differs from the baseline deck only in the read cards,
the stored-'1' pre-read levels and its banner.

| Campaign | Run | Request(s) | Units | Fleet jobs |
|---|---|---|---|---|
| Row 2a levels, full grid, both ages | `20261205T073328Z` | `klt/rd_w_0p84/request_lc_{fresh,refresh_bound}_sel{0..3}.json` | 8 x 15 = 120, all `pass` | `klt-sim-85ec50ea5997`, `-46266a493aa1`, `-43fc53a5570b`, `-2468e8186707` (fresh, rows 0-3); `-5ac460d80200`, `-ad98aab66a10`, `-af498bb411eb`, `-d97dcd2bc3bf` (refresh-bound, rows 0-3), 15-27 s each |
| Centred mismatch, Q6 15 points | `20261205T073943Z` | `klt/rd_w_0p84/request_row2e_centred_rd_w_0p84.json` | 15 x 128 = 1920 samples, all `pass`, 0 errored | 12 shards of 160, 448-572 s each: `klt-sim-3cbe857bba48`, `-cdbf56768c9a`, `-fca0db338227`, `-204a34b31618`, `-fb3329d868c5`, `-77e313b0e38a`, `-f20d3aa530ea`, `-7ea5104ff9c3`, `-9e54db8df9e1`, `-e7e53591492c`, `-f79cfe0548c9`, `-ba4748b87a98` |

Tooling, the same on both campaigns: client `uvx --from
klayout-tools==0.9.2 klt sim` with `--backend batch --wait-for-capacity 600`,
fleet runner klt 0.9.0 (`runner_compatibility: match`), ngspice-47
(`engine_build_comparison: match`), worker PDK stamp `open_pdks f6eeac7...`
with `pdk_stamp_comparison: match` on every unit and every shard, model
library sha256 `48de7c67...133c84`. The centred deck's sha256 is
`4310a5b0...083f1`. The centred campaign used the baseline's sampling
unchanged: 128 samples per corner, seed 20261202484, 12 probe offsets, 6 and
12 replicas, the operating-point start. The four cold groups the #534 run
measured (`20261203T100124Z`) are reproduced by this row 2a campaign to
within 1e-9 V in separation, both sense levels and the pre-read level, which
`test_cold_groups_reproduce_the_534_cold_read_run` pins.

The centred deck's two stored-'1' pre-read levels are the variant's own:
0.9201808 V (ss/-40 C refresh-bound, the window-edge group) and 0.8884207 V
(fs/-40 C refresh-bound, the 2a-failing group), against the baseline deck's
0.8989448 V and 0.8665059 V. The reference is the committed 0.825097 V.

## 3. Result: row 2e FAIL, 0 of 30 points

[`results/row2e_grade_rd_w_0p84_20261205T080141Z.json`](results/row2e_grade_rd_w_0p84_20261205T080141Z.json)
is the committed grader's output on the variant's two summaries. **The
per-decision form fails at all 30 points**, on the point estimate and on both
95 % sigma bounds, as the baseline does.

* **Worst-corner latch sigma 27.0815 mV [26.0712, 28.147] at sf/-40 C**
  (baseline 26.928 mV [25.9328, 27.9763]). The requirement is 162.489 mV per
  state at every point (156.4272 and 168.882 mV at the interval endpoints).
  Every one of the 15 corners fits 0.14 .. 0.63 mV above its baseline fit;
  the latch is unchanged.
* **Inside the window the per-state margin is 71.2041 .. 72.7470 mV**, stored
  '0' limiting at all 28 points. The smallest is 71.2041 mV at ff/-40 C
  refresh-bound (91.2849 mV short), the largest 72.7470 mV at sf/125 C fresh
  (89.742 mV short). Every one is 1.2875 .. 2.4076 mV **below** the baseline's
  margin at the same point. `m / 6 sigma` runs 0.4382 .. 0.4477, against the
  baseline's 0.4556 .. 0.4582.
* **fs/-40 C stays wrong-sign:** -31.1748 mV fresh and -33.7414 mV at the
  refresh bound (baseline -47.1181 and -49.3402 mV).
* **Separation form:** 26 of 30 points reach `S >= 12 sigma`, as at baseline.
  The smallest separation among the row-2a-passing groups rises from 147.4769
  to 156.2452 mV at ss/-40 C refresh-bound, 78.1226 mV per state at its own
  midpoint against a 324.978 mV requirement. The variant's common window over
  the 28 passing groups is [0.7407576, 0.8963011] V, 155.5435 mV wide
  (baseline 147.22 mV): 77.7717 mV per state at its own midpoint of
  0.818529 V, still less than half of what 6 sigma needs.

All 30 points, baseline grade beside the variant grade
(`python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py table`):

| Corner | Age | Baseline margin (mV) | Variant margin (mV) | Delta (mV) | Limiting state | Baseline sigma [95 % CI] (mV) | Variant sigma [95 % CI] (mV) | Variant m / 6 sigma | Inside window |
|---|---|---:|---:|---:|---|---|---|---:|---|
| tt/-40 C | fresh | +73.7465 | +71.5784 | -2.1681 | stored0 | 25.104 [24.1637, 26.0934] | 25.605 [24.6477, 26.6147] | 0.4405 | yes |
| tt/-40 C | refresh_bound | +73.7464 | +71.5782 | -2.1682 | stored0 | 25.104 [24.1637, 26.0934] | 25.605 [24.6477, 26.6147] | 0.4405 | yes |
| tt/27 C | fresh | +73.7619 | +71.6377 | -2.1242 | stored0 | 22.979 [22.1096, 23.8938] | 23.286 [22.4072, 24.2112] | 0.4409 | yes |
| tt/27 C | refresh_bound | +73.7613 | +71.6362 | -2.1251 | stored0 | 22.979 [22.1096, 23.8938] | 23.286 [22.4072, 24.2112] | 0.4409 | yes |
| tt/125 C | fresh | +73.9122 | +72.2744 | -1.6378 | stored0 | 20.874 [20.0658, 21.7249] | 21.012 [20.2035, 21.8621] | 0.4448 | yes |
| tt/125 C | refresh_bound | +73.7595 | +71.7477 | -2.0118 | stored0 | 20.874 [20.0658, 21.7249] | 21.012 [20.2035, 21.8621] | 0.4416 | yes |
| ss/-40 C | fresh | +73.8644 | +71.9059 | -1.9585 | stored0 | 24.700 [23.7726, 25.6771] | 24.974 [24.0358, 25.9623] | 0.4425 | yes |
| ss/-40 C | refresh_bound | +73.6126 | +71.9058 | -1.7068 | stored0 | 24.700 [23.7726, 25.6771] | 24.974 [24.0358, 25.9623] | 0.4425 | yes |
| ss/27 C | fresh | +73.8751 | +71.9315 | -1.9436 | stored0 | 22.954 [22.0797, 23.8751] | 23.508 [22.6159, 24.4481] | 0.4427 | yes |
| ss/27 C | refresh_bound | +73.8749 | +71.9312 | -1.9437 | stored0 | 22.954 [22.0797, 23.8751] | 23.508 [22.6159, 24.4481] | 0.4427 | yes |
| ss/125 C | fresh | +73.9470 | +72.3359 | -1.6111 | stored0 | 20.047 [19.2687, 20.8693] | 20.460 [19.6704, 21.2923] | 0.4452 | yes |
| ss/125 C | refresh_bound | +73.8551 | +71.9897 | -1.8654 | stored0 | 20.047 [19.2687, 20.8693] | 20.460 [19.6704, 21.2923] | 0.4430 | yes |
| ff/-40 C | fresh | +73.6119 | +71.2045 | -2.4074 | stored0 | 26.091 [25.1246, 27.1086] | 26.285 [25.3097, 27.3123] | 0.4382 | yes |
| ff/-40 C | refresh_bound | +73.6117 | +71.2041 | -2.4076 | stored0 | 26.091 [25.1246, 27.1086] | 26.285 [25.3097, 27.3123] | 0.4382 | yes |
| ff/27 C | fresh | +73.6427 | +71.3893 | -2.2534 | stored0 | 23.789 [22.8943, 24.7308] | 24.102 [23.1982, 25.0525] | 0.4393 | yes |
| ff/27 C | refresh_bound | +73.6380 | +71.3750 | -2.2630 | stored0 | 23.789 [22.8943, 24.7308] | 24.102 [23.1982, 25.0525] | 0.4393 | yes |
| ff/125 C | fresh | +73.9055 | +72.3603 | -1.5452 | stored0 | 19.254 [18.4984, 20.0508] | 19.881 [19.1091, 20.6944] | 0.4453 | yes |
| ff/125 C | refresh_bound | +73.6492 | +71.5301 | -2.1191 | stored0 | 19.254 [18.4984, 20.0508] | 19.881 [19.1091, 20.6944] | 0.4402 | yes |
| sf/-40 C | fresh | +73.6612 | +71.3648 | -2.2964 | stored0 | 26.928 [25.9328, 27.9763] | 27.081 [26.0712, 28.1470] | 0.4392 | yes |
| sf/-40 C | refresh_bound | +73.6610 | +71.3639 | -2.2971 | stored0 | 26.928 [25.9328, 27.9763] | 27.081 [26.0712, 28.1470] | 0.4392 | yes |
| sf/27 C | fresh | +73.7097 | +71.6947 | -2.0150 | stored0 | 25.140 [24.1992, 26.1298] | 25.399 [24.4480, 26.4024] | 0.4412 | yes |
| sf/27 C | refresh_bound | +73.6960 | +71.6464 | -2.0496 | stored0 | 25.140 [24.1992, 26.1298] | 25.399 [24.4480, 26.4024] | 0.4409 | yes |
| sf/125 C | fresh | +74.0345 | +72.7470 | -1.2875 | stored0 | 21.450 [20.6243, 22.3204] | 21.777 [20.9414, 22.6588] | 0.4477 | yes |
| sf/125 C | refresh_bound | +73.7194 | +71.7799 | -1.9395 | stored0 | 21.450 [20.6243, 22.3204] | 21.777 [20.9414, 22.6588] | 0.4418 | yes |
| fs/-40 C | fresh | -47.1181 | -31.1748 | +15.9433 | stored1 | 21.348 [20.5284, 22.2126] | 21.676 [20.8484, 22.5479] | -0.1919 | NO |
| fs/-40 C | refresh_bound | -49.3402 | -33.7414 | +15.5988 | stored1 | 21.348 [20.5284, 22.2126] | 21.676 [20.8484, 22.5479] | -0.2077 | NO |
| fs/27 C | fresh | +73.8313 | +71.8234 | -2.0079 | stored0 | 20.268 [19.4804, 21.0976] | 20.444 [19.6593, 21.2696] | 0.4420 | yes |
| fs/27 C | refresh_bound | +73.8311 | +71.8232 | -2.0079 | stored0 | 20.268 [19.4804, 21.0976] | 20.444 [19.6593, 21.2696] | 0.4420 | yes |
| fs/125 C | fresh | +73.9064 | +72.2124 | -1.6940 | stored0 | 17.512 [16.8188, 18.2455] | 18.093 [17.3911, 18.8316] | 0.4444 | yes |
| fs/125 C | refresh_bound | +73.8155 | +71.8899 | -1.9256 | stored0 | 17.512 [16.8188, 18.2455] | 18.093 [17.3911, 18.8316] | 0.4424 | yes |

### Latch offset and stored-'1' spread, reported separately

The latch offset comes from the stored-'0' probe sweep, where the read device
is off. It is the latch's own dispersion and it barely moved: sigma is
0.14 .. 0.63 mV above the baseline fit at every corner, and the worst corner
is the same (sf/-40 C). The fitted mean moved by -2.56 .. +4.88 mV: lower at
8 corners and higher at 7. At sf/-40 C it is -6.8825 mV [95 % CI -7.7091,
-6.0626] against the baseline's -4.3228 mV. This campaign does not attribute
that movement. The stored-'0' bitline level at the reference did move as
section 1 expected: the mean `din` of the committed-reference stored-'0'
instances is +72.5 .. +73.4 mV at -40 C, against +74.2 .. +75.0 mV at
baseline. The stored-'0' decision is not worse for it: 2 errors in 1536 at
tt/-40 C, 1 at ff/-40 C and 1 at sf/-40 C, none at the other 12 corners
(baseline 2, 1, 2 and none). Pearson chi-square per dof exceeds 2 only at
fs/-40 C (23.6775 on 11, 2.15; baseline 2.66), as at baseline.

The stored-'1' differential at the enable instant carries the read device's
mismatch. Its spread narrowed at every corner and both levels. Correct
decisions in 1536 trials at the committed reference, baseline then variant
(`python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py stored1-table`):

| Corner | Stored '1' at the window-edge level | Stored '1' at the 2a-failing level | `din` range at the window-edge level, variant (mV) |
|---|---:|---:|---|
| tt/-40 C | 1455 -> 1522 | 1255 -> 1267 | -423 .. +31 |
| tt/27 C | 1529 -> 1536 | 1495 -> 1534 | -638 .. -63 |
| tt/125 C | 1536 -> 1536 | 1535 -> 1536 | -596 .. -249 |
| ss/-40 C | **1017 -> 1333** | 688 -> 712 | -281 .. +57 |
| ss/27 C | 1439 -> 1536 | 1263 -> 1514 | -611 .. -6 |
| ss/125 C | 1532 -> 1536 | 1525 -> 1536 | -622 .. -155 |
| ff/-40 C | 1528 -> 1535 | 1487 -> 1511 | -598 .. +21 |
| ff/27 C | 1536 -> 1536 | 1533 -> 1536 | -613 .. -135 |
| ff/125 C | 1536 -> 1536 | 1536 -> 1536 | -605 .. -356 |
| sf/-40 C | 1536 -> 1536 | 1530 -> 1533 | -590 .. -88 |
| sf/27 C | 1536 -> 1536 | 1536 -> 1536 | -636 .. -216 |
| sf/125 C | 1536 -> 1536 | 1536 -> 1536 | -601 .. -436 |
| fs/-40 C | 592 -> 746 | **253 -> 146** | -188 .. +67 |
| fs/27 C | **1161 -> 1513** | 894 -> 1319 | -418 .. +39 |
| fs/125 C | 1508 -> 1536 | 1457 -> 1536 | -596 .. -100 |

At ss/-40 C the window-edge range is -281 .. +57 mV against the baseline's
-743 .. +74 mV; at fs/27 C -418 .. +39 against -760 .. +78. This is the
direction section 1 predicted from the model's mismatch term (55.45 to
24.33 mV of threshold sigma). Two things keep it from being a clean
measurement of that term:

* the variant's instances sit at the variant's own pre-read levels, 21.2 and
  21.9 mV above the baseline's, so a higher stored level and a narrower
  mismatch both act, and this campaign does not separate them;
* at fs/-40 C, where the stored-'1' level is above the reference, the
  narrower spread makes the wrong-sign decision more consistent: 146 correct
  against the baseline's 253 at the fs/-40 C level. The baseline's extra
  correct decisions were draws far into the lower tail.

The select edge disturbs the selected storage node more than at baseline:
0.9202 V pre-read reads 0.673 V at the enable instant at ss/-40 C (baseline
0.899 V to 0.743 V), and 0.8884 V reads 0.657 V at fs/-40 C.

## 4. Measured against the pre-registration

| Pre-registered (section 1) | Measured | Held? |
|---|---|---|
| 1. Twice the width roughly doubles the read current; `V(rbl\|1)` falls further at every corner and the stored-'1' margin rises | `V(rbl\|1)_max` **rose** at 24 of 30 groups, by 20.3 .. 155.7 mV, and fell at 6: ss/-40 C (-9.2, -10.7 mV), fs/-40 C (-15.9, -15.6 mV) and fs/27 C (-14.2, -17.9 mV) | **No, in sign at the strong-read corners.** In the limiting stored-'1' case the selected cell's discharge current at the sense instant did not double at any of the 30 groups: it fell at the 17 tt (other than tt/-40 C refresh-bound, +0.001 uA), ff and sf groups, 3.13 to 2.11 uA at tt/27 C fresh and 0.63 to 0.61 uA at tt/-40 C fresh, and rose by at most 1.66x at the twelve ss and fs groups (0.36 to 0.51 uA at ss/-40 C refresh-bound, 0.25 to 0.42 uA at fs/-40 C refresh-bound, 0.53 to 0.69 uA at fs/27 C fresh) |
| 2. The gain is small where it is needed; fs/-40 C stays negative, about -31 / -34 mV | -31.1748 mV fresh, -33.7414 mV refresh-bound | Yes |
| 3. The stored-'0' level moves down by about 2 mV and it binds, so the graded margin falls | `V(rbl\|0)_min` is 1.29 .. 2.41 mV lower at every group; stored '0' limits all 28 inside-window points at 71.2041 .. 72.7470 mV | Yes |
| 4. The read device's mismatch narrows (55.45 to 24.33 mV by the model text) and the stored-'1' spread narrows with it | The `din` range is narrower at every corner and both levels; the counts are in section 3 | Yes in direction; the size is not a measurement of the model term (levels differ) |
| fs/-40 C signed margin: about -31 / -34 mV, still negative | -31.1748 / -33.7414 mV | Yes |
| Per-state margin at the 28 inside-window points: about 72 mV, stored '0' binding at every point | 71.2041 .. 72.7470 mV, stored '0' at every point | Yes |
| Worst-corner sigma within about 0.5 mV of baseline at each corner | +0.14 .. +0.63 mV; 27.0815 mV at sf/-40 C | Yes at the worst corner; four corners are 0.50 .. 0.63 mV above, just outside the stated band |
| Per-decision grade: FAIL, 0 of 30 | FAIL, 0 of 30, on all three bases | Yes |
| Separation form: 26 of 30 | 26 of 30 | Yes |

Item 1 was wrong where the read is strong, and the row 2a campaign shows why.
The limiting stored-'1' case is the `1111` pattern at 24 of 30 groups in both
designs: the selected cell discharges the bitline while the three deselected
'1' rows source current back into it. With the wider device the read-wordline
fall kicks the selected storage node down about twice as far
(`dv_sn_sel_read_disturb_v` -79.7 .. -8.7 mV at the limiting case, against
-53.7 .. -3.6 mV at baseline), so the selected device has less overdrive at
the sense instant exactly when it is measured. The cold-corner study saw this
at fs/-40 C (section 2c there); on the full grid it is what sets the
stored-'1' level at every corner where the read is strong.

Item 3 is the one that decides the grade. With a stored '0' the read device
is off, and the bitline still droops from its pre-read float level before the
sense instant: 0.87 .. 1.29 mV at baseline, 2.16 .. 3.70 mV with the variant,
in the limiting case of each group. A read-strength change can only add to
that droop, so it can only lower the binding edge at a fixed reference.

### Also measured by the row 2a campaign (not graded here)

* **Read disturb on the selected node roughly doubles.** The largest
  |`dv_sn_sel_read_disturb_v`| is **0.1118 V at sf/125 C fresh**, with 19 of
  that group's 64 cases above 0.1 V; the baseline's largest is 0.0606 V with
  none above 0.1 V. Row 2b's 0.1 V read-disturb bound (an ASSUMPTION) is
  therefore not met by this variant at that group. Unselected nodes: 0.0840 V
  at most, against 0.0566 V.
* Row 2a: fs/-40 C separation rises from 26.7 / 24.5 mV to 40.6 / 38.1 mV and
  still fails the 0.1 V bound; the same 28 of 30 groups pass.
* Row 2b latency: the largest stored-'1' latency falls from 6.310 to 5.543 ns
  (ss/-40 C refresh-bound); at fs/-40 C the same 32 of 32 cases never reach
  the droop at either age.
* Row 2d: the lowest stored-'1' pre-read level is 0.8884207 V (fs/-40 C
  refresh-bound) against 0.8665059 V, still below 0.9 V.

## 5. What this establishes, and what it does not

**Established, at the 10 fF schematic load and the committed reference:**

* Widening the read device does not make row 2e pass and does not move the
  graded quantity toward passing. It lowers the per-state margin by
  1.29 .. 2.41 mV at every inside-window point, because at the committed
  reference the stored-'0' bitline level is the binding edge and an off read
  device can only discharge it further. Even at the variant's own midpoint the
  common window gives 77.77 mV per state against 162.489 mV required.
* The latch offset is not a read-device property: sigma moved by at most
  0.63 mV with the read device doubled. Of the two levers issue #507 names,
  the latch-offset reduction (target 2 there, worst-corner sigma at most about
  12.2 mV) is untouched by this variant and remains the open path for the 28
  inside-window points.
* fs/-40 C is still wrong-sign with the wider device. A sizing change that
  keeps the plain 1.8 V write does not raise the stored level enough there;
  that remains the write-drive or read-drive matter of #534 and #47.
* Read-device sizing does narrow the stored-'1' spread and improves the
  end-to-end stored-'1' decision at the weak-read corners (section 3), and it
  costs read disturb on the selected node (section 4).

**Not established:** a pass, or any step toward one. Nothing is adopted: the
design of record, its netlist, its layout and the LVS record are unchanged.
`C_SN` is the baseline layout's extraction, so the variant's larger
storage-node capacitance is not modelled. The stored-'1' decisions are not at
level parity with the baseline. This campaign, like the baseline's, declares
no seeded-defect or mismatch-disabled control and no `klt yield` report. One
variant was measured; no other width, length or flavour was swept here.

## 6. Files and reproduction

| File | Content |
|---|---|
| [`row2e_variant.py`](row2e_variant.py) | campaign driver: `gen-column`, `gen-centred`, `reduce-column`, `reduce-centred`, `grade`, `table`, `stored1-table`; the variant declaration and the committed run ids and digests |
| [`test_row2e_variant.py`](test_row2e_variant.py) | stdlib checks: the decks, their binding to the reports, byte-for-byte reproduction of every committed artifact below from its inputs, and both per-corner tables of section 3 against the two grades |
| `klt/rd_w_0p84/lc_*.spice`, `request_lc_*.json` | the row 2a decks and requests (full grid, both ages) |
| `klt/rd_w_0p84/sense_mismatch_centred_rd_w_0p84.spice`, `request_row2e_centred_rd_w_0p84.json` | the centred deck and request |
| `results/klt_report_lc_*_20261205T073328Z.json.gz` | 8 raw row 2a reports |
| `results/loaded_column_rd_w_0p84_20261205T073328Z.csv.gz` | 1920 reduced row 2a rows (gzip of the reducer's CSV) |
| `results/column_summary_rd_w_0p84_20261205T073328Z.json` | row 2a levels of the variant, 150 groups (30 `column_all_rows`) |
| `results/klt_report_centred_rd_w_0p84_20261205T073943Z.json.gz` | raw centred report, all twelve shards |
| `results/centred_summary_rd_w_0p84_20261205T073943Z.json` | per corner: fits, decisions at the reference, the variant declaration |
| `results/row2e_grade_rd_w_0p84_20261205T080141Z.json` | the grade |

From the repository root, into an empty directory:

```bash
python3 -I sim/sense-mismatch/row2e-variant/test_row2e_variant.py
python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py table
python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py stored1-table
python3 -I sim/sense-mismatch/analyze_sense_mismatch.py grade-row2e \
  sim/sense-mismatch/row2e-variant/results/centred_summary_rd_w_0p84_20261205T073943Z.json \
  --loaded-column-summary sim/sense-mismatch/row2e-variant/results/column_summary_rd_w_0p84_20261205T073328Z.json \
  --input-sha256 b93676ffa65010cd7a33357f57afe53ba2aeb63912cf6749c0d525bbd84dca17,a0fc66f9cc14fe3473bcbf26e1687f5ccf0dc4dce6ca1831a63a90404793545e \
  --design-variant rd_w_0p84 --run-id 20261205T080141Z --out-dir <dir>
cmp <dir>/row2e_grade_rd_w_0p84_20261205T080141Z.json \
  sim/sense-mismatch/row2e-variant/results/row2e_grade_rd_w_0p84_20261205T080141Z.json
```

To replay the reductions and re-grade into a scratch directory:

```bash
out=$(mktemp -d); R=sim/sense-mismatch/row2e-variant/results; V=sim/sense-mismatch/row2e-variant/row2e_variant.py
python3 -I $V reduce-column --run-id 20261205T073328Z --results-dir "$out" $R/klt_report_lc_*_20261205T073328Z.json.gz
python3 -I $V reduce-centred --run-id 20261205T073943Z --results-dir "$out" \
  $R/klt_report_centred_rd_w_0p84_20261205T073943Z.json.gz
python3 -I $V grade --grade-run-id 20261205T080141Z --out-dir "$out"
```

Re-reducing the reports reproduces the committed rows in every column
except the two provenance stamps a reduction takes afresh, `timestamp_utc`
and `repo_git_sha` (the `HEAD` at reduction time: the committed rows carry
`c6739e35`, the pre-registration commit, which `test_row2e_variant.py`
pins). The column summary re-derived from those rows differs in the same two
stamps of its `provenance`. The centred summary and the grade are
byte-identical (the grade reads the committed summaries, which its pinned
digests require). To run new simulations:

```bash
export PDK_ROOT=~/.ciel    # required: `backend: batch` refuses --pdk-root
python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py gen-column
uvx --from klayout-tools==0.9.2 klt sim sim/sense-mismatch/row2e-variant/klt/rd_w_0p84/request_lc_fresh_sel0.json \
  --backend batch --wait-for-capacity 600 --format json -o <scratch> --report-out <RUN_A report>
python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py reduce-column --run-id <RUN_A> <reports>
python3 -I sim/sense-mismatch/row2e-variant/row2e_variant.py gen-centred --column-run-id <RUN_A>
```

Concurrent clients each need their own `-o` directory: they lock it.
