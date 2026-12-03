# Cold-read finding for the operator (issue #534): the physical limit, the 2.0 V write-gate stress, and the cost of the boosted wordline

**Written finding under the 2026-12-03 operator ruling (r24-gcedram-cold,
option 1): keep -40 C as the target and treat the cold read failures as design
work; the spec states -40 C as not met, neither waived nor relaxed.** This
record changes no spec value and adopts nothing. It does three things the
issue's test plan asks for separately: names the physical limit and quantifies
the shortfall (section 1), assesses the 2.0 V stress on the 1.8 V write-device
gate on its own (section 2), and estimates the area and power cost of meeting
the target with the boosted wordline (section 3). Every number is from a
committed, timestamped run and is reproducible with the commands named.

Evidence base (all ngspice-47, open_pdks `f6eeac7`, worker PDK stamp `match`):

| Run | What | Where |
|---|---|---|
| `20261114T091445Z` | baseline loaded column, 15-point grid x 2 ages (the failing record) | [`../results/summary_20261114T091445Z.json`](../results/summary_20261114T091445Z.json) |
| `20261203T100124Z` | cold screen: baseline reproduced, `rd_w_0p84`, `rwl_m0p2`, `vwl_2p0` | [`results/grades_20261203T100124Z.json`](results/grades_20261203T100124Z.json) |
| `20261203T100915Z` | `vwl_2p0` on the full grid (rows 2a, 2b, 2d) | [`results/grades_20261203T100915Z.json`](results/grades_20261203T100915Z.json) |
| `20261203T122309Z` | row 2c latch decision at the achieved levels | [`../../sense-stage/cold-latch/`](../../sense-stage/cold-latch/README.md) |
| `20261203T124544Z` | device figures for the rail cost | [`rail-cost/results/`](rail-cost/results/) |

## 1. The physical limit and the measured shortfall

**Mechanism at the cold slow-NMOS corners** (baseline, 1.8 V wordlines). The
write device is a source follower: its gate is the write wordline, its source
the storage node. It cuts off when `VWL - V(sn)` reaches its body-effected
threshold, 1.001 V at fs/-40 C
([`../cold-corner/results/vth_results.csv`](../cold-corner/results/vth_results.csv)),
so the write stalls near 0.8 V and the storage node reaches only 0.870 V after
the write. The read-wordline fall then couples it down: on the current deck the
selected cell's storage node measures 0.726 V at the sense instant (run
`20261203T100124Z`, `v_sn_sel_sense_v`), against a read-device threshold of
0.862 V (fs/-40 C) / 0.823 V (ss/-40 C). The read device is therefore **below
threshold at the sense instant**, `Vgs - Vth` about -136 mV on the current deck
(the attribution study measured -0.148 V fs and -0.087 V ss on its own deck),
and discharges the bitline only 27 mV in 10 ns. This is the stored-level chain
the operating-range record already names; the cold-read campaign re-checked it
on the current deck (sizing the read device 2x wider lifts fs/-40 C separation
only 26.7 -> 40.6 mV, still failing: it is not a read-strength limit).

**The limit is the cold threshold of the sky130 1.8 V NMOS**, on both the write
device (which caps the writable '1') and the read device (which must be above
threshold to discharge the bitline). Bitline load, sense time, write-pulse
length and read-device width do not move it.

**Shortfall, baseline at -40 C** (run `20261114T091445Z`, reproduced in
`20261203T100124Z`):

| Case | stored '1' pre-read | vs the 0.9 V row-2d floor | read `Vgs - Vth` at sense (attribution study) | separation (row 2a: >= 100 mV) | signed margin at 0.825097 V |
|---|---:|---:|---:|---:|---:|
| fs, fresh | 0.8697 V | -30 mV | -148 mV (below) | 26.7 mV (**-73 mV short**) | -47.1 mV |
| fs, refresh bound | 0.8665 V | -34 mV | -148 mV (below) | 24.5 mV (**-76 mV short**) | -49.3 mV |
| ss, fresh | 0.9023 V | +2 mV | -87 mV (below) | 156.5 mV | +73.9 mV |
| ss, refresh bound | 0.8989 V | -1 mV | -87 mV (below) | 147.5 mV | +73.6 mV |

(`Vgs - Vth` values are the cold-corner attribution study's, measured on its
own deck; the current deck's selected storage node at the sense instant is
0.726 V at fs/-40 C, about -136 mV.)

**What recovers it.** Raising the write wordline to 2.0 V adds 0.2 V of gate
overdrive to the write device. The stored '1' reaches >= 1.0269 V pre-read at
-40 C (1.031 V after write at fs/-40 C), and 0.840 V at the sense instant
after the same select-edge coupling (baseline 0.726 V). The read device is
still nominally below its constant-current threshold there (`Vgs - Vth` about
-22 mV at fs/-40 C), but the subthreshold current rises exponentially in
`Vgs`: the bitline discharge in the 10 ns to the sense instant grows from 27 mV
to 510 mV at fs/-40 C fresh. On the full grid (run `20261203T100915Z`, 30
groups): minimum separation 432.3 mV (sf/125 C fresh), minimum pre-read stored
'1' 1.0269 V (fs/-40 C at the refresh bound), maximum read disturb 59.0 mV,
maximum stored-'1' latency 1.24 ns. **Rows 2a, 2b and 2d pass 30/30.** Row 2c,
graded at those achieved levels with the real latch loaded (run
`20261203T122309Z`): **30/30 groups, 1920/1920 cases**, stored '0' from
|d_in| >= 74.2 mV in <= 0.315 ns, stored '1' from |d_in| >= 341 mV in
<= 0.117 ns; latch-loaded separation at the enable instant >= 419.2 mV.

**What the boost does not fix.** The stored-'0' side. Its bitline level stays
at the precharge (0.8986-0.8991 V) and the per-state margin at the committed
0.825097 V reference stays capped at 73.6-74.0 mV, set by the reference and
not by the write. Row 2e (6 sigma per decision, 161.6 mV needed at the
committed reference) therefore stays unmet at every grid point whatever the
read strength; that grade is #507's (blocked on #485) and is cited
independently. The boost also costs hot margin: the worst hot group's
separation moves 0.514 -> 0.432 V (sf/125 C fresh, baseline -> `vwl_2p0`),
because the hotter stored '1' (up to 1.383 V) raises the deselected rows'
leakage into the bitline. It stays above the 100 mV placeholder.

## 2. The 2.0 V stress on the 1.8 V write-device gate, assessed separately

This section builds on
[`../cold-corner/STRESS_LIMIT_INVENTORY.md`](../cold-corner/STRESS_LIMIT_INVENTORY.md)
(issue #49) and its #51 search
([`../cold-corner/sources/reliability-search-log-issue51.md`](../cold-corner/sources/reliability-search-log-issue51.md));
it re-derives the terminal stresses for the `vwl_2p0` campaign from the
campaign's own committed deck levels and measured storage-node levels, and
records one correction.

**Source classes** (the inventory's): DOC = a statement in primary SkyWater /
PDK documentation; MODEL = behaviour of the shipped ngspice models; both stay
separate below. **The shipped transient models supply no oxide-reliability
limit**: the only documented voltage statement for `sky130_fd_pr__nfet_01v8`
is a model-validity range, `V_DS` 0..1.95 V, `V_GS` 0..1.95 V, `V_BS` +0.3 to
-1.95 V (DOC). It is not an absolute-maximum rating, a reliability limit or a
recommended operating condition.

**Applied stresses in the `vwl_2p0` campaign** (run `20261203T100915Z`).
`M_WR` = `sky130_fd_pr__nfet_01v8`, W/L 0.42/0.15 um, p-well at ground; the
selected row's write wordline pulses to 2.0 V for 20 ns; `bl` is 0 V (write
'0') or 1.8 V (write '1'). Measured storage-node levels over the 30 groups
(3840 stored cells each): stored '0' after write -0.1352..-0.0597 V; stored
'1' after write 1.031..1.389 V (MODEL). Terminal voltages derived from those:

| Condition during the 20 ns pulse | `V_GS` | `V_DS` | `V_GD` | `V_BS` | Against the DOC range |
|---|---:|---:|---:|---:|---|
| start of a '1' write over a '0' (`bl` 1.8 V, `sn` at the stored-'0' level) | **2.135 V** | 1.935 V | 0.20 V | +0.135 V | `V_GS` **0.185 V above** the 1.95 V bound; the peak simultaneous `V_GS` and `V_DS` (hot-carrier condition) |
| end of a '1' write (`sn` 1.031..1.389 V) | 0.611..0.969 V | 0.411..0.769 V | 0.20 V | -1.389..-1.031 V | within |
| start of a '0' write over a '1' (`bl` 0 V, `sn` 1.031..1.389 V) | 2.000 V | 1.031..1.389 V | 0.611..0.969 V | -1.389..-1.031 V | `V_GS` 0.05 V above |
| '0' over a '0' (`bl` 0 V, `sn` -0.135 V) | **2.135 V** | 0.135 V | **2.000 V** | +0.135 V | `V_GS` 0.185 V above: the peak gate-oxide field (`V_GS` = `V_GD` = 2.1 V), no drain current |
| write wordline falls, a '1' held (`bl` back to 0 V) | -1.389..-1.031 V | -- | -1.389..-1.031 V | -1.389..-1.031 V | within |
| deselected rows (write wordline 0 V, storage node -0.135..1.389 V) | -1.389..+0.135 V | <= 1.8 V | <= 1.389 V | -1.389..+0.135 V | within | none new (the same as the 1.8 V baseline's) |

**Correction to the #49 inventory** (its section 2, candidate A): it states a
peak `M_WR` `V_GS` of 2.0 V, 0.05 V above the validity bound, "when `bl`/`sn`
is 0 V". The stored '0' does not sit at 0 V: the campaign measures it at
-0.135 V after the write (the same undershoot the baseline has), so at the
start of every write into a stored '0' the source is negative and the model
evaluates **`V_GS` = 2.135 V, 0.185 V above the bound**. The inventory's other
rows stand. The original text is left as written (append-only record); this
correction supersedes that one figure.

**Duty** (STUDY-ASSUMPTION): 20 ns per write or refresh-writeback. Refresh-only
traffic asserts the wordline at most once per ratified 5.029945 us interval
per row: **<= 0.40 %** of time at the peak. A sustained stream of writes to
one row is bounded only by the write-cycle time, which no document specifies;
at the campaign's own 25 ns row step it would be 80 %. No lifetime model
exists in the public sources to turn either duty into a limit.

**Evidence needed to adopt the boost, and what is unresolved.**

| Needed (device / operating evidence) | For | Status |
|---|---|---|
| Gate-oxide TDDB or maximum-use voltage for `sky130_fd_pr__nfet_01v8` at `V_GS` >= 2.14 V, 125 C junction, pulsed at the stated duty | the '0'-over-'0' and write-start conditions; every cell on a written row | **UNAVAILABLE** in the pinned PDK, its documentation and the public literature (#51: 12 searches; published limits exist only for the 5.5 V and 7.3 V devices, not transferable) |
| Hot-carrier lifetime at `V_GS` 2.1 V with `V_DS` 1.9 V (the start of a '1' write over a '0') | the write device | **UNAVAILABLE** |
| Foundry recommended operating conditions or an overdrive allowance; SkyWater classifies any use outside GND..Vcc as "high voltage" with conditions in a non-public ETD | the write device and the driver, shifter and pump devices, which see the same 2.0-2.14 V | **UNAVAILABLE** publicly; an ETD/EDR excerpt under the project's own terms, or measured data, would supply it |
| The 2.0 V rail's tolerance band (pump ripple, IR drop, process): every 50 mV above 2.0 V adds directly to the 2.135 V peak | the stress statement above, which is at the nominal 2.0 V | **NOT CHARACTERIZED** |
| Model validity above 1.95 V: the campaign's own boosted-write results are model extrapolations | every `vwl_2p0` number, including the 30/30 grades | **OUTSIDE THE DOCUMENTED RANGE** by 0.05-0.185 V |

**Unresolved limit, stated plainly:** no public source gives a voltage or
lifetime limit for this device above 1.8 V, so the boosted wordline cannot be
shown reliable or unreliable from the committed evidence. Option A (write-WL
boost) stays **blocked, not rejected**, exactly as
[`spec/supply-reliability-decision-PROPOSED.md`](../../../spec/supply-reliability-decision-PROPOSED.md)
sections 8-9 left it; a passing SPICE run is evidence of model behaviour only.

## 3. Area and power cost of the boosted wordline relative to the 1.8 V baseline

Source: [`rail-cost/`](rail-cost/rail_cost.py), run `20261203T124544Z` (fleet
job `klt-sim-78886c395b3d`). **An estimate, assumption-driven; no driver,
shifter or pump circuit was simulated.** The device figures are measured from
the pinned models; every other input is a stated assumption; the arithmetic is
[`rail_cost.estimate()`](rail-cost/rail_cost.py) and `test_rail_cost.py`
reproduces the committed JSON from the committed figures.

**Measured device figures** ([`rail-cost/results/rail_cost_figures_20261203T124544Z.csv`](rail-cost/results/rail_cost_figures_20261203T124544Z.csv)):

| Figure (per um unless stated) | ss/-40 C | tt/27 C | ss/125 C |
|---|---:|---:|---:|
| gate charge of the bitcell `M_WR` (0.42/0.15 um), 0 -> 1.8 V, '0'-over-'0' bias | 0.865 fC | 0.899 fC | 0.885 fC |
| same, 0 -> 2.0 V | 0.991 fC | 1.027 fC | 1.010 fC |
| NMOS 1 um drain current at `V_GS` = `V_DS` = 1.8 V / 2.0 V | 0.432 / 0.540 mA | 0.451 / 0.556 mA | 0.342 / 0.422 mA |
| PMOS 1 um drain current at 1.8 V / 2.0 V | 0.134 / 0.179 mA | 0.168 / 0.214 mA | 0.161 / 0.201 mA |
| off-state leakage with 2.0 V across drain-source, NMOS / PMOS | 4e-17 / 5e-12 A | 3e-13 / 5e-10 A | 1.0e-11 / 8.2e-9 A |
| gate capacitance density from the 1 um gate charge | 8.16 fF/um^2 | | (model `toxe` 4.148 nm gives 8.33: cross-check) |

The 2.0 V biased figures are outside the documented model-validity range
(section 2) and are used for sizing only.

**Assumptions** (each one input to the estimate; none is a spec value):

| Input | Value | Source |
|---|---|---|
| load | wordline of 1024 columns: 1024 x (measured `M_WR` gate charge) + wire | `N_COLS` NOT ratified (the committed decks are 4-row columns); every per-row figure scales linearly |
| wordline wire | 0.568 fF per cell (2.273 fF over the 4 cells of the extracted `wl_0`: poly + li1 + met1, device gates excluded) | [`layout/gain_cell_2t_array.parasitics.summary.json`](../../../layout/gain_cell_2t_array.parasitics.summary.json) `per_row.wl.wl_0` |
| rise time | 1 ns (5 % of the 20 ns write pulse) | ASSUMPTION |
| sizing rule | `W = Q / t_rise / I_d(per um)` at ss/-40 C, the weakest measured pull | -- |
| level shifter | one per row, four devices, 2 um each (a cross-coupled shifter's functionality floor; speed alone would give < 1 um), no static current modelled | ASSUMPTION |
| sharing | one 2.0 V rail, reservoir and pump per macro; one shifter + driver per row; one row written at a time | ASSUMPTION |
| rail ripple | 0.05 / 0.10 / 0.20 V allowed droop during one write pulse | ASSUMPTION (not characterized) |
| pump | 50 MHz clock, 0.2 V flying-capacitor swing, efficiency 0.5-0.8 | ASSUMPTION (no operating clock is declared) |
| activity | per row: refresh-only (one write-back per 5.029945 us, 198.8 kHz), and 10x / 100x that | refresh interval RATIFIED-CITED ([`retention-refresh-budget.md`](../../../spec/retention-refresh-budget.md) section 7); the multipliers are illustrative |
| area per um of device width | 1.67 um^2 (this repo's compact 2T cell: 1.399 um^2 / 0.84 um) to 12.2 um^2 (the sense latch generator's layout: 146.0 um^2 / 12 um) | this repo's own layouts ([`spec/density-vs-sram.md`](../../../spec/density-vs-sram.md)) |

**Result** ([`rail-cost/results/rail_cost_20261203T124544Z.json`](rail-cost/results/rail_cost_20261203T124544Z.json)):

| Part | Incremental area | Incremental power |
|---|---|---|
| **Wordline drive** (per row) | none: the 1.8 V driver's geometry (NMOS 4.5 um + PMOS 14.4 um for a 1024-column row) delivers the 2.0 V swing in 0.845 ns instead of 1.0 ns, because the measured 2.0 V currents are larger | +0.90 pJ per write (+25 %: 3.55 -> 4.45 pJ, the rail supplies `Q x V`), i.e. **0.40-1.06 uW per row** at refresh-only activity (pump efficiency 0.8-0.5), 4.0-10.6 uW at 10x, 40-106 uW at 100x |
| **Level shifter** (per row) | 7.2 um of device width net of the removed 1.8 V pre-stage pulls: **11.9-87.1 um^2 per row** | +0.083 uW per row of off-state leakage at 125 C |
| **Boosted supply** (per macro, shared) | peak 2.58 mA for one row's pulse; a reservoir of 21.8 pF for 0.1 V ripple (**2670 um^2**; 5340 at 0.05 V, 1335 at 0.2 V) and a pump flying capacitor of 43 fF (**5.3 um^2**) at refresh-only activity, up to 531 um^2 at 100x | the pump's loss is the `1/eta` factor already in the drive row |

Per bit for the whole macro (per-row parts x rows + the shared reservoir at
0.1 V ripple and pump at refresh-only activity, compact-cell area
calibration): **0.665 um^2/bit for a 4-row x 1024-column macro (4096 bits)** --
the shared reservoir alone is 0.65 um^2/bit, about 47 % of the compact 2T
cell's 1.399 um^2 -- and **0.0142 um^2/bit for 1024 x 1024 (1 Mbit)**, where it
is negligible. The estimate is first order: it does not model the pump, its
own device stress, the 2.0 V rail's IR drop and routing, driver layout
parasitics, mismatch, or a per-row bootstrap alternative (which would move the
boosted supply from one shared reservoir to one small capacitor per row and is
not sized here).

## 4. Disposition

* **At -40 C the reads now pass rows 2a, 2b, 2c and 2d on the schematic 10 fF
  deck with the 2.0 V write wordline**, 30/30 groups each, with the evidence
  committed and timestamped above.
* **The -40 C target stays NOT MET in the spec.** Three things stand between
  the committed result and a met status, none of them relaxed here: row 2e is
  ungraded (#507, blocked on #485) and the boost cannot widen the stored-'0'
  side that binds it; the 2.0 V write-gate stress has no public reliability
  basis (section 2); and there is no extracted-load evidence for the boosted
  variant (row 6a; #397 keeps schematic and extracted loads apart).
* **For the operator:** the lever that recovers cold read margin exists and is
  characterized; adopting it costs roughly the section-3 figures and needs the
  section-2 evidence, which is a foundry-document or measurement task, not a
  simulation. Whether to pursue that evidence, to keep the 27 C floor (outcome
  C of `supply-reliability-decision-PROPOSED.md`), or to direct the sense-path
  work at the stored-'0' / reference side for row 2e is a decision this record
  does not take.

Not changed by this record: every threshold, corner set, ratified value and
status line in `spec/`; the proposed rows cite this finding as evidence beside
their conditions.
