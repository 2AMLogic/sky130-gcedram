# SPI control + refresh scheduler integration (issue #93, epic #24 items 3-4)

This directory joins the #83 SPI slave to the #74 refresh scheduler through a
proposed configuration-transfer contract
([`CONTRACT.md`](CONTRACT.md)). It contains a combined **behavioral** adapter
and a self-checking integration bench. The synthesised `gc_ctrl_top` has a
gate-level replay and a pre-layout setup timing estimate for the scheduler
clock. See [Synthesis and gate-level replay](#synthesis-and-gate-level-replay)
and [Scheduler clock timing](#scheduler-clock-timing).

**Plain statement.** A gain cell is dynamic. This control path sets how often
rows are refreshed, and it reports when the retention guarantee does **not**
hold: refresh disabled, or (re)initialisation not yet complete. Nothing here
makes the macro an SRAM replacement.

## Why an adapter, not a wire

`refresh_sched.v` fixes `INTERVAL` at elaboration and has no enable or
forced-sweep input. Wiring the SPI register outputs straight to it cannot
change the interval. It would also give no safe command crossing, and it
would accept intervals the scheduler cannot meet: the #83 floor is a
1-cycle placeholder, while the scheduler needs at least
`N_ROWS*T_ROW + T_ACC + GUARD`.

## Files

| File | Purpose |
|---|---|
| `CONTRACT.md` | proposed contract: transfer, frame spacing, interval range and transition, enable/validity, START_SWEEP busy/completion, status bits, limits |
| `refresh_sched_rt.v` | runtime-configurable scheduler derived from #74: applied interval register, enable, forced/re-init sweeps, `refresh_ok`, `data_lost` |
| `cfg_xfer.v` | behavioral SPI-to-`clk` snapshot transfer (2-flop `cs_n` synchroniser, whole-bundle capture, toggle-based START_SWEEP, `pending`) |
| `gc_ctrl_top.v` | `spi_slave` + `cfg_xfer` + `refresh_sched_rt`; BUSY and XSTATUS wiring; SPI floor = scheduler feasibility floor |
| `tb_ctrl_integ.v` | integration bench: real SPI frames, foreground traffic, independent per-row monitors (header lists M1-M5) |
| `tb_equiv.v` | lockstep bench: `refresh_sched_rt` with the config port idle vs the unchanged #74 `refresh_sched` |
| `params.py` | `INTERVAL` via `../refresh-scheduler/params.py` (retention CSV). `N_ROWS`/`T_ROW`/`T_ACC`/`GUARD` read from `refresh_sched.v` defaults. `MIN_INTERVAL` computed in Python. Nothing retyped |
| `sim_one.sh` | one bench run (basis, SPI half period, phase, traffic, negative-control flag; `SRC_DIR` for mutants) |
| `run_tests.sh` | everything below, serially; non-zero exit on any failure (`--no-mutation` skips step 4) |
| `run_mutation.sh` | fault injection: 12 broken RTL copies, each must fail the bench |
| `run_gate_level.sh` | gate-level replay of `tb_ctrl_integ.v` on the committed netlist, a negative control, and two re-synthesized mutants that must fail (`--no-mutation` skips the mutants); `--netlist FILE` replays another netlist, see below |
| `test_routed_replay.py` | checks that a passing result records the SHA-256 of the committed routed netlist |
| `synth/` | `klt synthesize` request, report, generated Yosys script and the committed gate-level netlist `synth/run/gc_ctrl_top_synth.v` |
| `results/` | dated run output (append-only; add new files, never edit old ones) |

Changes outside this directory are additive and default-off. `spi_slave.v`
gained `MIN_INTERVAL` (default 1) and `XSTAT_EN` (default 0). With both
defaults the standalone #83 suite gives the same results as before (59/59
checks at both bounds, 8/8 mutants killed): see
`../spi-control/results/*_issue93.txt`. The #74 scheduler is unchanged and its
suite was re-run (`../refresh-scheduler/results/run_tests_2026-10-09_issue93.txt`).

## Inputs, by kind

| Input | Kind | Source |
|---|---|---|
| `INTERVAL` = 5029 cycles | ratified value (the 2x margin is an ASSUMPTION stated by the spec) | `params.py ratified` via [`../refresh-scheduler/params.py`](../refresh-scheduler/params.py), [`spec/retention-refresh-budget.md`](../../spec/retention-refresh-budget.md) Sec. 7 |
| `INTERVAL` = 3058 cycles | qualified layout-extracted `C_SN` stress interval, unratified | `params.py extracted` |
| `N_ROWS`=32, `T_ROW`=34, `T_ACC`=34, `GUARD`=2 | **ASSUMPTION** (#74) | `refresh_sched.v` parameter defaults |
| `MIN_INTERVAL` = 1124 cycles | derived: #74 feasibility constraint | `params.py` (Python) and `gc_ctrl_top.v` (Verilog), cross-checked by the bench |
| 1 scheduler `clk` cycle = 1 ns, one `rst_n` | **ASSUMPTION** (bench time base only) | CONTRACT.md Sec. 1 |
| frame spacing: `cs_n` high and low >= 4 `clk` periods | **ASSUMPTION** (master obligation) | CONTRACT.md Sec. 2 |
| START_SWEEP refused while BUSY; DATA_LOST sticky to reset; shortening without BUSY | **ASSUMPTION** (protocol choices) | CONTRACT.md Sec. 3-5 |

## What the bench does

Every run drives real 16-bit mode-0 SPI frames. The master's timeline is set
by its own `#` delays, with the SPI half period and phase offset as
parameters, so frame edges fall at many positions relative to `clk`. Five
configurations are run at each sourced interval:

| `sclk` half period | phase | relationship | traffic |
|---|---|---|---|
| 3.7 ns | 0.13 ns | `sclk` slower than `clk`, arbitrary phase | saturating reads |
| 0.37 ns | 0.61 ns | `sclk` faster than `clk` | saturating reads |
| 0.5 ns | 0 | same rate, SPI edges coincide with `clk` edges | saturating reads |
| 10 ns | 0.5 ns | slow SPI (~340-cycle frames) | saturating reads |
| 1.3 ns | 0.87 ns | arbitrary | seeded random reads/writes (#74 generator) |

Each run covers the following:

1. Reset defaults, the init sweep, and XSTATUS.
2. Infeasible values are rejected with ERR_RANGE and never applied:
   `MIN_INTERVAL-1`, `INTERVAL+1`, 0.
3. The floor value is accepted, and the bench then runs at it under traffic.
4. No partial commits. A low byte alone changes nothing. A rejected pair
   changes nothing. The shadow is not poisoned.
5. Interval changes under traffic, both up and down, to the floor and to
   `INTERVAL-1`.
6. Interval shortening near a deadline, 14 times. The SPI commit edge is held
   until the oldest row is between 40 cycles before and 30 cycles after the
   scheduler's urgent threshold, then commits to `MIN_INTERVAL` or to the
   midpoint.
7. Forced sweep: BUSY is visible after acceptance and clears only after
   completion. START_SWEEP while busy is refused with ERR_BUSY. Back-to-back
   sweeps.
8. Back-to-back configuration and command frames at the minimum spacing.
9. Disable. The bench waits past the deadline, then issues a sweep while
   disabled, changes the interval while disabled, and re-enables. It checks
   the re-init BUSY, REFRESH_OK, and the sticky DATA_LOST. A quick
   disable/enable pair follows.
10. Reset during transfer: reset mid-frame; a reset pulse inside a frame;
    reset after a commit but before the snapshot is applied; reset during a
    forced sweep, after which no phantom sweep may occur.

The monitors (M1-M5 in the `tb_ctrl_integ.v` header) run every cycle and do
not use the DUT's internal ages or effective deadline.

* M1: per-row deadline against the SPI-committed interval, with the old value
  allowed for `T_SETTLE` after a shortening, plus the ratified bound.
* M2: every row re-armed and REFRESH_OK set by `T_REARM` after a reset or
  re-enable.
* M3: one completion per accepted START_SWEEP within `T_SWEEP`, with every row
  refreshed in between.
* M4: REFRESH_OK only after full (re)initialisation coverage; no
  REFRESH_OK && !DATA_LOST while any row is past its deadline; DATA_LOST set
  by a disable and only by one.
* M5: the applied configuration equals the committed one within `T_XFER`, and
  each applied pair is one the SPI slave actually held.

## Results (`results/run_tests_2026-10-09.txt`, iverilog 13.0)

All six lockstep-equivalence runs show 0 mismatches. Their refresh and
external-op counts are identical to the #74 recorded results (for example,
ratified saturating: 392 / 1332). All 10 integration runs PASS (95 sequence
checks each, plus the per-cycle monitors). Both negative controls FAIL as
required, each with 2 LOST START_SWEEP. All 12 mutants are killed.

Selected measured values (cycles; `N_ROWS`=32, `T_ROW`=`T_ACC`=34):

| Interval basis | worst observed shortening transition | stated bound `T_SETTLE` | min slack vs committed deadline | min slack vs `INTERVAL` (saturating / random) |
|---|---|---|---|---|
| 5029 (ratified) | 1157 | 1163 | 5 | 25 / 5 |
| 2751 (historical extracted) | 1155 | 1163 | 5 | 22 / 6 |

The shortening transition sits close to its bound, as expected: after a
shortening to the floor, the scheduler must finish one in-flight external op
and then refresh all 32 rows back to back, at `T_ROW+1` cycles each. The
1157-cycle transition therefore spans ~1.16 us on the bench's time base.
During that window only the previous, longer interval is guaranteed. A
minimum slack of 5 cycles against the committed deadline shows the guard is
tight, which matches the #74 finding.

## Fault injection (`run_mutation.sh`)

Each mutant must make the bench fail. The comments give the expected reason.

| Mutant | Class | Killed by |
|---|---|---|
| `sweep_toggle_dropped` | lost command | BUSY not seen, LOST START_SWEEP |
| `capture_on_cs_fall` | lost/late config | NOT APPLIED |
| `busy_ignores_sweep` | lost command (second START accepted mid-sweep) | ERR_BUSY missing, LOST START_SWEEP |
| `floor_not_passed_to_spi` | infeasible interval accepted | below-floor rejection check |
| `urgent_ignores_runtime_interval` | unsafe interval transition | deadline VIOLATION after a shortening |
| `shortening_ignored` | unsafe transition / lost config | NOT APPLIED |
| `ptr_restart_on_cfg` | unsafe transition (round-robin order broken on reconfiguration) | deadline VIOLATION |
| `disable_not_applied` | lost command | NOT APPLIED |
| `reinit_skipped` | invalid data reported valid | REFRESH_OK before re-init coverage |
| `ok_ignores_init` | invalid data reported valid after reset | REFRESH_OK low-after-reset check |
| `disable_not_flagged` | unnoticed invalid data | DATA_LOST flag check |
| `sweep_done_early` | incomplete sweep | coverage check |

Not listed as mutants, because they are equivalent under the contract:

* Dropping `pending` from BUSY. The frame spacing already keeps the next
  commit later than the snapshot application. `pending` is belt-and-braces.
* Removing the scheduler-side floor check (`cfg_reject`). It cannot be reached
  behind the SPI floor.
* Capturing the bundle without the synchroniser. Simulation has no
  metastability, which is exactly why this bench does not establish physical
  CDC safety.

## Reproduce

```
digital/control-integration/run_tests.sh                 # ~11 min, serial
digital/control-integration/run_tests.sh --no-mutation   # ~5 min
digital/control-integration/run_mutation.sh              # ~6 min
```

This needs only `iverilog` (`-g2012`), `vvp` and `python3`.

CI: `.github/workflows/digital-regressions.yml` runs this script (with its
mutation suite) after the refresh-scheduler and spi-control suites, under an
Icarus Verilog 13.0 built from a pinned commit. Toolchain pin, cache policy,
timeout and runtime are in [`digital/ci/README.md`](../ci/README.md). This is
behavioral regression coverage only, not physical CDC, synthesis, timing or
macro sign-off.

## Synthesis and gate-level replay

Issue #230 (T1 item 1, digital). Top `gc_ctrl_top` with `spi_slave`, `cfg_xfer`
and `refresh_sched_rt`; `phase_seq` is not instantiated by `gc_ctrl_top` and is
outside this partition, and `coupled_top` is not synthesised. Parameters are
the module defaults (ratified `INTERVAL` 5029), so the netlist covers the
ratified basis only. Port list unchanged.

- Request: `synth/gc_ctrl_top.synth.json` (sky130_fd_sc_hd, `ss_100C_1v60`
  liberty, `sv_frontend: "sv2v"`, no RTL edits). Reproduce on a host with
  Yosys, `sv2v` and the sky130A PDK, using the klt 0.9.2 signoff pin.
  From the repository root, check the RTL, liberty and netlist hashes with
  `klt synthesize digital/control-integration/synth/gc_ctrl_top.synth.json --pdk sky130A --check digital/control-integration/synth/gc_ctrl_top.synth.report.json`.
  To regenerate, first move `digital/control-integration/synth/run/` aside. Replace
  `--check` and its argument with `--format json` and save stdout to
  `gc_ctrl_top.synth.report.json` beside the request. Commit the report,
  `run/gc_ctrl_top_synth.v` and `run/synth_gc_ctrl_top.ys` from that directory.
- `--verify-equivalence` is **not** used: with `--equiv-engine yosys-sequential`
  klt stops with `Gold module contains memories or processes` (the RTL has a
  small array, `last_ref`). The equivalence evidence here is the gate-level
  replay below, which is a simulation check on the bench's scenarios, not a
  formal proof.
- `run_gate_level.sh`: the bench replays on the netlist with the sky130_fd_sc_hd
  functional models (`-DFUNCTIONAL`, zero delay) at three SPI/clk phase
  relationships; `tb_ctrl_integ.v` gained a `GATE_LEVEL` define that only drops
  the parameter override. Mutants `sweep_toggle_dropped` and
  `disable_not_applied` are applied to the RTL, re-synthesised and replayed:
  both are killed. Output: `results/run_gate_level_2026-11-12_issue230.txt`.
  About 5 min serial.

## Routed-netlist replay

Issue #619. LVS compares the layout with the routed netlist
(`pnr/run/gc_ctrl_top.v`, with clock tree, buffers and resized cells), so the
bench also replays on that file, unedited:

```sh
digital/control-integration/run_gate_level.sh \
  --netlist digital/control-integration/pnr/run/gc_ctrl_top.v \
  > digital/control-integration/results/run_gate_level_routed_<date>_issue<N>.txt
```

It runs the same three SPI/clk settings and the frame-spacing negative control,
then swaps the D nets of the `en_eff` and `data_lost` flops in a scratch copy
and requires `TB_RESULT: FAIL`. The output records the netlist SHA-256 and the
tool, PDK, model and bench versions. Output:
`results/run_gate_level_routed_2026-12-25_issue619.txt`.
`test_routed_replay.py` (part of `npm run check:ci`, no PDK or simulator) fails
when no passing result records the SHA-256 of the selected routed netlist
(`pnr/gc_ctrl_top.layout-revisions.json`).

This is **zero-delay** simulation on the bench's scenarios only. It is not
post-layout timing evidence, not a formal equivalence proof, and does **not**
meet T1 item 7.

## Scheduler clock timing

At the slow `ss_100C_1v60` corner, the committed netlist needs an estimated
**15.987 ns per scheduler `clk` cycle (62.55 MHz)** for register-to-register
setup. At the bench's 1 ns period, OpenSTA reports −14.98717 ns of setup
slack from `u_sched/_7272_/Q` (row pointer `ptr[2]`) to `u_sched/_6654_/D`
(the register driving `op_row[0]`). Both registers use the rising edge of
`clk`, so the estimated minimum period is `1.0 − (−14.98717)` ns, about 16
bench cycles. The synthesis report's 14.451 ns is ABC's per-module mapping
estimate for `refresh_sched_rt`. [Recorded STA result](results/sta_gc_ctrl_top_2026-12-11_issue587.json)
and [synthesis report](synth/gc_ctrl_top.synth.report.json).

The behavioral and zero-delay gate-level benches use 1 ns only as a time
base. The synthesis request leaves the clock unconstrained because the
design has no ratified operating period. The separate STA request applies
an ideal clock at `clk` and the `sky130_fd_sc_hd` library's `Small` wire-load
model in `top` mode.
Reproduce from the repository root with klt 0.9.2, OpenROAD on `PATH`, and
the sky130A PDK. The result records the engine version and the hashes of the
netlist and corner Liberty file.

```sh
klt sta digital/control-integration/synth/gc_ctrl_top.sta.json --pdk sky130A --format json
```

Only `clk` is constrained. The SPI clocks (`sclk`, `cs_n`) and external I/O
delays are unspecified. OpenSTA reports 60 unclocked registers and 95
unconstrained endpoints. The estimate uses no routed parasitics or clock
uncertainty.

## Not covered

Physical CDC safety, metastability, the maximum `sclk` rate, place-and-route
and silicon timing sign-off. Gate-level replay with delays, X-pessimism during
reset, and gate-level replay at the extracted interval. The real
`N_ROWS`/`T_ROW`/`T_ACC`. A memory datapath, and with it
any validity recovery finer than "reset clears DATA_LOST". Multi-bank
refresh. Production or ratified specification. The worst-case
external-access stall is unchanged from #74 and is not re-measured here.
