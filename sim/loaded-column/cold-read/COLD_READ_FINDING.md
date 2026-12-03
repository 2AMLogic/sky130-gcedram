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

The runs in the table use ngspice-47 and open_pdks `f6eeac7`. The fleet reports record a matching worker PDK stamp. The local replays verify the installed PDK revision.

| Run | What | Where |
|---|---|---|
| `20261114T091445Z` | baseline loaded column, 15-point grid x 2 ages (the failing record) | [`../results/summary_20261114T091445Z.json`](../results/summary_20261114T091445Z.json) |
| `20261203T100124Z` | cold screen: baseline reproduced, `rd_w_0p84`, `rwl_m0p2`, `vwl_2p0` | [`results/grades_20261203T100124Z.json`](results/grades_20261203T100124Z.json) |
| `20261203T100915Z` | `vwl_2p0` on the full grid (rows 2a, 2b, 2d) | [`results/grades_20261203T100915Z.json`](results/grades_20261203T100915Z.json) |
| `20261203T122309Z` | row 2c latch decision at the achieved levels | [`../../sense-stage/cold-latch/`](../../sense-stage/cold-latch/README.md) |
| `20261203T143509Z` | full-swing rail-cost probe with high-rail current, three corners (local klt report) | [device figures](rail-cost/results/rail_cost_figures_20261203T143509Z.csv) |
| `20261203T135052Z` | write-device terminal samples, first and repeated writes (local transient) | [waveform samples](results/write_stress_20261203T135052Z.csv) |

## 1. The physical limit and the measured shortfall

At fs/−40 °C the write NMOS charges the storage node as a source follower.
As the node rises, gate overdrive falls and body effect increases the
threshold. Wordline feedthrough at the end of the write leaves a stored '1'
near 0.870 V. The read-select transition couples the node down again. In the
fresh baseline run, row 0, pattern 0001, its voltage is 0.72587 V at sense.

A stored '1' must discharge the bitline by 0.1 V within 10 ns for row 2b.
That droop removes 1.0 fC from the explicit 10 fF capacitor. The integral
of net bitline discharge current up to sense enable sets the voltage change,
including weak-inversion current, the other rows and parasitic capacitances.
In the baseline case above the bitline falls from 0.90000 to 0.87222 V,
removing only 0.278 fC from the explicit capacitor. All 32 stored-one cases
miss the deadline at fs/−40 °C at each age.
[Baseline transient](results/klt_report_baseline_fresh_sel0_20261203T100124Z.json.gz)

The separate threshold sweep used ngspice-46 and open_pdks `c6d73a3`.
At fs/−40 °C it measured
0.86248 V at zero source-to-bulk bias and 1.00146 V at 0.9 V source-to-bulk
bias, at 0.28 µA and 0.1 V drain bias. These constant-current reference
points help explain the sensitivity to stored level. The read path
conducts below the quoted threshold. [Threshold measurements](../cold-corner/results/vth_results.csv)

Doubling the read-device width raised fresh baseline separation from 26.7 to 40.6 mV, still below the 100 mV criterion.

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

Raising the write wordline to 2.0 V increases the write-device gate drive.
At fs/−40 °C, fresh row 0, pattern 0001 reaches 1.03072 V after write.
The read-select transition pulls the node down to 0.83994 V at enable,
about 22.5 mV below the separate zero-body-bias threshold. The bitline
reaches 0.38852 V by enable. Its 511.48 mV drop removes 5.115 fC from
the 10 fF capacitor. The higher gate bias increases read current,
including in weak inversion.
[Boosted transient](results/klt_report_vwl_2p0_grid_fresh_sel0_20261203T100915Z.json.gz)

Across the 30 groups in run `20261203T100915Z`, minimum separation is 432.3 mV
(sf/125 C fresh) and the minimum pre-read stored '1' is 1.0269 V (fs/-40 C
at the refresh bound). Maximum read disturb is 59.0 mV and maximum
stored-'1' latency is 1.24 ns. **Rows 2a, 2b and 2d pass 30/30.** Row 2c,
graded at those achieved levels with the real latch loaded (run
`20261203T122309Z`): **30/30 groups, 1920/1920 cases**, stored '0' from
|d_in| >= 74.2 mV in <= 0.315 ns, stored '1' from |d_in| >= 341 mV in
<= 0.117 ns; latch-loaded separation at the enable instant >= 419.2 mV.

**Stored level and retention (row 2d).** The pass tests the proposed
absolute 0.9 V floor after write and before read at both sampled ages.
At sf/125 °C the minimum after-write levels are 1.2232 V baseline and
1.3835 V boosted, giving 0.3232 and 0.4835 V of headroom to that floor.
The retention derivation assumes 0.9 V of allowable decay from an ideal
1.8 V write. Passing the voltage screen cannot establish that swing or
validate the 5.029945 µs refresh interval from the achieved levels.
[Retention derivation](../../retention/README.md)

**Offset margin (row 2e).** The proposed row names the smallest passing
bitline separation (2a) versus six offset sigmas. The boosted latch-free
minimum separation is 432.3 mV. Separately, #507 compares each stored
state with the committed 0.825097 V reference. Across the 30 boosted
groups, the latch-free stored-zero minima (`V0_min − 0.825097 V`) span
73.61–74.02 mV. With the latch attached, the group minima of stored-zero
`din_v = V(rbl) − V(ref)` at enable span 74.19–94.02 mV.
The comparison value of 161.6 mV is six times the **baseline** worst-corner
offset sigma of 26.93 mV (sf/−40 °C). Boosted mismatch remains ungraded.
[Baseline offset study](../../sense-mismatch/README.md)

Holding the reference fixed lets #507 compare both paths under its original
conditions. Across all boosted groups the latch-free extremes are
`V0_min = 0.898708 V` and `V1_max = 0.466765 V`. An ideal midpoint of
0.682737 V would give 215.97 mV per side on those data. That reference
requires a loaded replay and offset characterization at the new bias.

**Other periphery options.** Selecting the read wordline at −0.2 V clears
2a and 2b in 30/30 groups (minimum separation 601.6 mV), but leaves the
after-write level unchanged and fails 2d in three cold groups. It also
requires a negative rail and evaluation of forward bias between the selected
NMOS diffusion and its grounded bulk. Section 3 costs the write boost because
it is the tested variant that also clears the stored-level screen.
[Full-grid comparison](README.md)

The boost also costs hot margin: the worst hot group's
separation moves 0.514 -> 0.432 V (sf/125 C fresh, baseline -> `vwl_2p0`),
because the hotter stored '1' (up to 1.383 V) raises the deselected rows'
leakage into the bitline. It stays above the 100 mV placeholder.

## 2. The 2.0 V stress on the 1.8 V write-device gate, assessed separately

This section builds on
[`../cold-corner/STRESS_LIMIT_INVENTORY.md`](../cold-corner/STRESS_LIMIT_INVENTORY.md)
(issue #49) and its #51 search
([`../cold-corner/sources/reliability-search-log-issue51.md`](../cold-corner/sources/reliability-search-log-issue51.md));
the replay below measures the voltages on both sides of the write device at the same transient sample.

**Source classes** (the inventory's): DOC = a statement in primary SkyWater /
PDK documentation; MODEL = behaviour of the shipped ngspice models; both stay
separate below. **The shipped transient models supply no oxide-reliability
limit**: the only documented voltage statement for `sky130_fd_pr__nfet_01v8`
is a model-validity range, `V_DS` 0..1.95 V, `V_GS` 0..1.95 V, `V_BS` +0.3 to
-1.95 V (DOC). It is not an absolute-maximum rating, a reliability limit or a
recommended operating condition.

**Pulse measurements.** The replay uses the boosted fresh row-0 deck at the
15 process/temperature points. The first run takes the maximum of `WL − SN`
over the full 1–21.1 ns write pulse for pattern 0000, then samples the same
cell at the original 99.5 ns reporting instant. A second run applies the
second 25 ns write slot to row 0 again, with row 1 deselected. The two
original BL data bits in patterns 0000 through 0011 exercise 0→0, 1→0, 0→1
and 1→1 on the same physical cell. All other devices, biases and initial
conditions come from the committed deck.

The table uses **S = SN, D = BL, G = WL, B = 0** throughout for comparison
with the inventory. The netlist lists the two diffusion pins in the opposite
order. Each pulse row reports all terminal differences at the sample of
maximum `WL − SN` within that pulse. This signed convention also makes the
off-state comparison reproducible.

| ss/27 °C, row 0 | Time (ns) | WL (V) | BL (V) | SN (V) | V_GS (V) | V_DS (V) | V_GD (V) | V_BS (V) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| First write of 0 (pattern 0000) | 1.1168 | 2.0 | 0 | −0.00314 | **2.00314** | +0.00314 | 2.0 | +0.00314 |
| Original after-write sample | 99.5 | 0 | 0 | −0.13519 | 0.13519 | +0.13519 | 0 | +0.13519 |
| 0→0 | 26.1168 | 2.0 | 0 | −0.00078 | 2.00078 | +0.00078 | 2.0 | +0.00078 |
| 1→0 | 26.1168 | 2.0 | 0 | −0.00278 | 2.00278 | +0.00278 | 2.0 | +0.00278 |
| 0→1 | 26.1000 | 2.0 | 1.8 | 0.78227 | **1.21773** | **+1.01773** | 0.2 | −0.78227 |
| 1→1 | 26.1000 | 2.0 | 1.8 | 1.28194 | 0.71806 | +0.51806 | 0.2 | −1.28194 |

The negative storage-node sample occurs after the gate falls. Adding its
magnitude to the 2 V asserted wordline would combine two different times.
The 0→1 row gives a simultaneous gate/drain bias relevant to the hot-carrier
assessment. A lifetime estimate would also require the channel current and
the duration of the relevant biases. The grid covers these row-0 stimuli at
nominal rail voltage. Other histories, supply tolerances and extracted
drivers require separate characterization.

At the campaign's 500 ps maximum step, the largest sampled `WL − SN` in
these five pulse cases was 2.01426 V at fs/−40 °C on the first write of zero.
The simultaneous `BL − SN` was only 0.01426 V. On the repeated 0→1
transition the largest sampled `WL − SN` was 1.25601 V with `BL − SN`
1.05601 V, also at fs/−40 °C. Reducing the maximum step to 10 ps brought
the first-write maxima at fs/−40 °C and ss/27 °C to 2.00004 V and
2.00000 V respectively. The millivolts of overshoot are sensitive to
timestep. The nominal 2 V pulse itself still exceeds the 1.95 V model range.

Reproduce the [full grid of paired samples](results/write_stress_20261203T135052Z.csv)
with `python3 -I write_stress.py` from this directory. Add `--refine` for
the [10 ps spot checks](results/write_stress_10ps_20261203T135428Z.csv).
The runner checks the
ngspice major version and the installed PDK revision before either transient.

**Duty assumption.** At one write-back per row per 5.029945 µs refresh
interval, a 20 ns pulse asserts the wordline for 0.398% of the interval.
Consecutive writes to one row at the example's 25 ns spacing give 80% pulse
duty. Time at an extremum must be determined from the waveform. The public
sources give no lifetime model for either traffic pattern.

**Evidence needed to adopt the boost, and what is unresolved.**

| Needed (device / operating evidence) | For | Status |
|---|---|---|
| Gate-oxide TDDB data or maximum-use voltage for this 1.8 V NMOS across the measured gate biases, temperature and pulse duty | every written cell | **Unavailable** in the #51 public search. The 5.5 and 7.3 V device limits apply to other oxides. |
| Hot-carrier lifetime versus time-coincident gate bias, drain bias and current at temperature | repeated writes including 0→1 | **Unavailable** for this device and waveform |
| Foundry operating conditions and permitted overdrive for the bitcell and proposed driver, shifter and pump devices | maximum stress and duty for each device in an implemented circuit | **Unavailable** publicly. The #51 search identifies a non-public ETD. |
| Rail tolerance, ripple and overshoot, including the storage-node response | actual terminal waveforms at the operating limits | **Uncharacterized** |
| Model qualification beyond the 1.95 V documented gate-bias range | interpretation of the boosted transient results | **Outside the documented range** during the measured pulses |

**Unresolved limit, stated plainly:** no public source gives a voltage or
lifetime limit for this device above 1.8 V, so the boosted wordline cannot be
shown reliable or unreliable from the committed evidence. Option A (write-WL
boost) stays **blocked, not rejected**, exactly as
[`spec/supply-reliability-decision-PROPOSED.md`](../../../spec/supply-reliability-decision-PROPOSED.md)
sections 8-9 left it; a passing SPICE run is evidence of model behaviour only.

## 3. Area and power cost of the boosted wordline relative to the 1.8 V baseline

The [full-swing probe report](rail-cost/results/klt_report_rail_cost_20261203T143509Z.json.gz)
contains the 1.8 and 2.0 V crossing times for all three gate probes, measured
from the 0 V initial condition under constant current. At ss/-40 C
the 120 nA write-device probe reaches the rails at 7.62569 and 8.67846 ns.
The earlier `20261203T124544Z` estimate integrated only from 0.05 to 1.75 or
1.95 V. Run `20261203T134650Z` measured the full swing but sampled the
NMOS source return, omitting bulk leakage. The current estimate samples
the high-rail supply on all six biased devices. The device characterization is simulated. Driver,
shifter and pump sizes and power below are first-order estimates.

| Figure from the [device CSV](rail-cost/results/rail_cost_figures_20261203T143509Z.csv) | ss/-40 C | tt/27 C | ss/125 C |
|---|---:|---:|---:|
| gate charge of the bitcell `M_WR` (0.42/0.15 um), 0 to 1.8 V, '0'-over-'0' bias | 0.915 fC | 0.949 fC | 0.934 fC |
| same, 0 to 2.0 V | 1.041 fC | 1.077 fC | 1.059 fC |
| NMOS 1 um drain current at `V_GS` = `V_DS` = 1.8 V / 2.0 V | 0.432 / 0.540 mA | 0.451 / 0.556 mA | 0.342 / 0.422 mA |
| PMOS 1 um source/well supply current at 1.8 V / 2.0 V | 0.134 / 0.179 mA | 0.168 / 0.214 mA | 0.161 / 0.201 mA |
| off-state current drawn from 2.0 V, NMOS drain / PMOS source and well | 2.00 / 5.16 pA | 2.28 / 490 pA | 25.37 / 8225 pA |
| gate capacitance density from the 1 um gate charge | 8.15 fF/um^2 | | (model `toxe` 4.148 nm gives 8.33: cross-check) |

The 2.0 V biased figures are outside the documented model-validity range
(section 2) and are used for sizing only.

**Assumptions** (each one input to the estimate; none is a spec value):

| Input | Value | Source |
|---|---|---|
| load | wordline of 1024 columns: 1024 x (measured `M_WR` gate charge) + wire | `N_COLS` NOT ratified (the committed decks are 4-row columns); both gate count and estimated wire length scale with column count |
| wordline wire | 0.568 fF per cell (2.273 fF over the 4 cells of the extracted `wl_0`: poly + li1 + met1, device gates excluded) | [`layout/gain_cell_2t_array.parasitics.summary.json`](../../../layout/gain_cell_2t_array.parasitics.summary.json) `per_row.wl.wl_0` |
| wordline output edge target | 1 ns from 10% to 90% on rise and 90% to 10% on fall (5% of the 20 ns write pulse) | ASSUMPTION |
| sizing rule | for each polarity, largest `Q / (1 ns × I_d per um)` using load and current from the same measured corner | constant-current approximation to an edge |
| level shifter | one per row, four devices, 2 um each (a cross-coupled shifter's functionality floor; speed alone would give < 1 um), NMOS gate charge per um approximates both final-stage input gates; off-state leakage included | ASSUMPTION |
| sharing | one 2.0 V rail, reservoir and pump per macro; one shifter + driver per row; one row written at a time | ASSUMPTION |
| rail ripple | 0.05 / 0.10 / 0.20 V allowed droop during one write pulse | ASSUMPTION (not characterized) |
| pump | 50 MHz clock, 0.2 V flying-capacitor swing, efficiency 0.5-0.8 | ASSUMPTION (no operating clock is declared) |
| activity | per row: refresh-only (one write-back per 5.029945 us, 198.8 kHz), and 10x / 100x that | refresh interval RATIFIED-CITED ([`retention-refresh-budget.md`](../../../spec/retention-refresh-budget.md) section 7); the multipliers are illustrative |
| area per um of device width | 1.67 um^2 (this repo's compact 2T cell: 1.399 um^2 / 0.84 um) to 12.2 um^2 (the sense latch generator's layout: 146.0 um^2 / 12 um) | this repo's own layouts ([`spec/density-vs-sram.md`](../../../spec/density-vs-sram.md)) |

**Driver and shifter.** The constant-current rule gives baseline widths of
5.859 µm for the pull-down (ss/125 °C) and 14.788 µm for the pull-up
(ss/−40 °C). Holding both widths fixed gives boosted full-swing `Q/I_on`
estimates of 0.909 ns for fall and 0.843 ns for rise. As the output approaches
its rail, the driver’s drain bias and available current fall. The calculation supplies
an optimistic sizing approximation. Measuring edge time requires a transient.
At ss/−40 °C the reviewer's lumped ngspice-47 check with a 10 ps input
edge, 1024 grounded write gates and 0.5681785 fF of wire per cell gave
10–90% rises of 1.101 ns at 1.8 V and 0.943 ns at 2.0 V. The baseline
missed the assumed 1 ns target even with that input. All area, energy,
leakage and pump figures below assume reuse of this geometry, hence zero
added final-driver width. Sizing both rails to a common verified edge
would require loaded rise and fall transients across corners.
[Reviewer’s driver check](https://github.com/2AMLogic/sky130-gcedram/pull/549#issuecomment-7381578543)

The shifter adds 7.16 um of device width after crediting the
two 0.42 um baseline pre-stage devices, or **11.9–87.1 um² per row**.

**Energy and power.** The largest measured switched load is at tt/27 C.
Charging the 1024-cell wordline takes 3.635 pJ at 1.8 V and 4.533 pJ at
2.0 V. Driving the final-stage gates takes an additional 0.084 and 0.106 pJ
respectively. The total increase is **0.919 pJ per write** before conversion
loss. At refresh-only activity and pump efficiency 0.8 to 0.5, the incremental
switching power from the 1.8 V supply is **0.413–1.105 µW per row**. The
hot-leakage allowance adds **0.162–0.394 µW per row** at those efficiencies.
It sums the measured ss/125 C off currents for the full driver and shifter
widths, crediting the baseline with the same per-um leakage at 1.8 V. Internal
shifter switching, pump quiescent power and short-circuit current are unmeasured.

**Shared supply at refresh-only activity.** Each write draws 2.319 pC from
the boosted rail (2.266 pC wordline, 0.053 pC shifter output). For `R` rows
and refresh interval `T`, the pump supplies `R × (2.319 pC / T + 0.155 µA)`,
including the hot static allowance per row. Flying capacitance is output
current divided by (50 MHz × 0.2 V). The reservoir supplies one write plus
one pump clock of macro leakage within the stated ripple. The capacitance
area uses the smallest measured full-swing gate density, 8.15 fF/um².

| Rows × columns | Row slot | Switching + static current | Flying cap and area | Reservoir at 0.1 V ripple | Incremental area per bit, compact calibration |
|---|---:|---:|---:|---:|---|
| 4 × 1024 | 1.257 µs | 1.844 + 0.619 µA | 0.246 pF, 30.2 µm² | 23.32 pF, 2863 µm² | **0.718 µm²/bit**, including four shifters |
| 1024 × 1024 | 4.912 ns | 472.2 + 158.5 µA required | 63.07 pF, 7743 µm² required | single-write model inapplicable to overlapping pulses | **Infeasible** with serialized 20 ns writes |

At most 251 serialized 20 ns write pulses fit in 5.029945 µs, even before
read, precharge and control overhead. A larger flying capacitor cannot make
the 1024-row schedule fit. Banking would change the load sharing and needs
its own sizing. For four rows, the 10× activity example still fits the write
pulse; 100× does not. The calculation excludes pump switches, routing, IR
drop, layout parasitics and the boost circuit's own stress.

To reproduce the [estimate](rail-cost/results/rail_cost_20261203T143509Z.json)
from the archived measurements, run the following from `rail-cost/`:

```bash
out=$(mktemp -d)
python3 -I rail_cost.py reduce --results-dir "$out" --run-id 20261203T143509Z \
    results/klt_report_rail_cost_20261203T143509Z.json.gz
diff results/rail_cost_20261203T143509Z.json "$out/rail_cost_20261203T143509Z.json"
diff results/rail_cost_figures_20261203T143509Z.csv "$out/rail_cost_figures_20261203T143509Z.csv"
```

## 4. Disposition

* **At -40 C the reads now pass rows 2a, 2b, 2c and 2d on the schematic 10 fF
  deck with the 2.0 V write wordline**, 30/30 groups each, with the evidence
  committed and timestamped above.
* **The −40 °C target remains unmet.** The 2.0 V gate stress lacks a
  public reliability basis and the boosted variant lacks extracted-load
  evidence (row 6a). Its row 2e mismatch grade is open (#507/#485). Against
  #507’s baseline diagnostic of 161.6 mV (6 × 26.93 mV), boosted group
  minima for stored zero are 73.61–74.02 mV latch-free at the fixed
  0.825097 V reference and 74.19–94.02 mV at enable with the latch attached.
  The original 2e row calls for bitline separation versus offset sigma.
* **For the operator:** the lever that recovers cold read margin exists and is
  characterized; section 3 estimates its cost assuming driver reuse. Adoption needs the
  section-2 evidence, which is a foundry-document or measurement task, not a
  simulation. Whether to pursue that evidence, to keep the 27 C floor (outcome
  C of `supply-reliability-decision-PROPOSED.md`), or to direct the sense-path
  work at the stored-'0' / reference side for row 2e is a decision this record
  does not take.

Not changed by this record: every threshold, corner set, ratified value and
status line in `spec/`; the proposed rows cite this finding as evidence beside
their conditions.
