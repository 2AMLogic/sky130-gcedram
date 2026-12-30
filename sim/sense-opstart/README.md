# Operating-point-start re-run of the end-to-end sense decks (issue #501)

Issue #501 found that every end-to-end deck in [`sim/sense-stage/`](../sense-stage/README.md)
(#60) and [`sim/sense-mismatch/`](../sense-mismatch/README.md) (#81) starts its transient with
`uic` and sets the storage nodes with `.ic v(sn_...)=<level>`. Under `uic` there is no operating
point: every node starts at its `.ic` value (or 0) and the read-wordline source's start-up
(0 -> `VDD` at t = 0) kicks every floating storage node **up** by the same gate coupling that
the select edge (`VDD` -> 0) later knocks it **down** by. The two cancel, so the latch reads the
labelled level, and the decks' "stored-'1' level" axis is the level **during** the read, not
the pre-read (written) level a physical cell has. The #60 and #81 stored-level findings were
stated on that axis and were optimistic by the disturbance.

This directory re-runs those decks **without `uic`** -- the `.ic` levels are held during the
operating point and then released, as the loaded-column (2a) deck
[`sim/loaded-column/`](../loaded-column/README.md) does -- as new dated evidence, measures the
selected row's storage node directly (`vsn_*`), and restates both findings against the
**pre-read** level. Every existing result stays untouched: the `uic` decks, requests and
`results/` are not edited, and nothing here supersedes a file. No `spec/` file is edited.

**Everything here sits under the PROPOSED, UNRATIFIED operating range** of
[`spec/operating-range-decision-PROPOSED.md`](../../spec/operating-range-decision-PROPOSED.md)
(27 C and 125 C, `VDD` = 1.8 V): each deck's scope is exactly its `uic` deck's. No -40 C point.
`offset_yield_validated` stays **false**. This is a finding about how two committed studies
were measured, **not** a proposed spec number.

## What was built

| File | Role |
|---|---|
| [`gen_sense_opstart.py`](gen_sense_opstart.py) | re-emits the five committed `uic` decks with the operating-point start (all constants come from the committed generators by import) |
| [`sense_stage_opstart.spice`](sense_stage_opstart.spice) + [`request_opstart.json`](request_opstart.json) | the #60 deck (`sim/sense-stage/sense_stage.spice`, 10 fF `C_RBL`, 98 instances) |
| [`sense_stage_crbl_ext4row_p244_l293_opstart.spice`](sense_stage_crbl_ext4row_p244_l293_opstart.spice) + [`request_crbl_ext4row_p244_l293_opstart.json`](request_crbl_ext4row_p244_l293_opstart.json) | the extracted-`C_RBL` (0.955559 fF, design card) variant on the corrected latch (#357) |
| [`sense_stage_crbl_2f_p244_l293_opstart.spice`](sense_stage_crbl_2f_p244_l293_opstart.spice) + [`request_crbl_2f_p244_l293_opstart.json`](request_crbl_2f_p244_l293_opstart.json) | the 2 fF `C_RBL` variant |
| [`sense_stage_crbl_ext4row_layoutcard_p244_l293_opstart.spice`](sense_stage_crbl_ext4row_layoutcard_p244_l293_opstart.spice) + [`request_crbl_ext4row_layoutcard_p244_l293_opstart.json`](request_crbl_ext4row_layoutcard_p244_l293_opstart.json) | the extracted `C_RBL` + layout bitcell card variant |
| [`sense_mismatch_cell_opstart.spice`](sense_mismatch_cell_opstart.spice) + [`request_cell_opstart.json`](request_cell_opstart.json) | the #81 end-to-end Monte Carlo cell deck (`sim/sense-mismatch/sense_mismatch_cell.spice`, `fs_mm`/27 C, stored '1' at 0.60 .. 1.00 V, references 50 / 100 mV, `n` = 40, seed 2026100981) |
| [`analyze_sense_opstart.py`](analyze_sense_opstart.py) | reduces a committed report to a per-instance CSV + a summary that quotes every `uic` value next to the pre-read-axis value (writes new files only) |
| [`test_sense_opstart.py`](test_sense_opstart.py) | stdlib checks (decks are the `uic` decks modulo comment lines, requests differ only by the start-up and `vsn_*`, committed summaries reproduce from the committed reports, the operating point holds the labelled level and the select edge disturbs it); wired into CI |
| `results/` | append-only evidence (below) |

**The circuit is unchanged; only the start-up is.** Each deck is its committed `uic` deck
byte for byte except comment lines (the header says why; the `.ic` comment no longer says
`tran uic`). `test_sense_opstart.py` strips comment lines from both and compares. Each request
is the committed `uic` request with `uic` removed from the `.tran` line, the deck renamed and
one `vsn` block added per cell instance; corners, the Monte Carlo block (`n`, seed, `vary`) and
every option are the committed ones, so old and new differ in the start-up alone and the
Monte Carlo decks are sample-for-sample comparable.

**`vsn` measurements.** Per cell instance, `FIND` of the selected row's storage node (`row 0`,
on `rwl_sel`) at four instants: `vsn_*_t0` (the operating point), `vsn_*_preread` (0.5 ns
before the select edge, after the precharge release), `vsn_*_sense` (the latch enable instant,
the contract's sense instant 10 ns after the select edge) and `vsn_*_end`. The *disturbance* is
`vsn_preread - vsn_sense`. The stage-only `st_*` instances have no storage nodes and get none.

## How it was run (host rules)

* Every deck went to the **batch fleet** as one `klt sim` request with
  `--wait-for-capacity 600`; nothing was looped locally. Client: throwaway
  `uvx --from klayout-tools==0.9.2 klt` (the signoff pin; no host tool changed), `PDK_ROOT`
  set to the pinned `~/.ciel` install; runner klt 0.9.0, `runner_compatibility: match`; fleet
  worker ngspice-47; `pdk_stamp_comparison: match` on every job (`open_pdks f6eeac7...`,
  `stamp_scope: executed`). The analyzer refuses a report whose worker stamp is not `match`.
* Two **local** single-corner debug probes (`klt sim --backend local`, tt/27 C of the default
  deck and `fs_mm`/27 C of the cell deck without `monte_carlo`, one `ngspice` run each, 14-16 s)
  were run before submitting to check the deck and the `AT=0` card; they are not recorded as
  evidence. The client saw two PDK installs (`~/.ciel` and a stray `~/.volare`); the reports
  record the `PDK_ROOT` resolution.
* klayout-tools friction: two `klt sim` submits whose requests live in this directory were
  refused locally with `outdir_locked` when run concurrently (they share the `.klt/sim` scratch
  directory next to the request even with `keep_artifacts: false`); nothing was launched for
  them. Re-submitted with a distinct `-o` per run.

## Evidence (append-only)

Files in [`results/`](results/) are protected by `sim/check_append_only.py`. Rerun with a
**new** run id; never edit these. Reports are `gzip -9 -n` of the klt `--format json` output
(no bucket name appears in them). Run ids are the report ingest (`client_collected_at`) times.

| Deck | Run id | Fleet job | Instance / elapsed | Units |
|---|---|---|---|---|
| `default` (10 fF) | `20261202T045915Z` | `klt-sim-a790fc653325` | c7i.4xlarge / 62 s | 10/10 corners `pass` |
| `crbl_ext4row_p244_l293` | `20261202T050123Z` | `klt-sim-679f3b23df77` | c7i.4xlarge / 48 s | 10/10 `pass` |
| `crbl_2f_p244_l293` | `20261202T050324Z` | `klt-sim-3cacc29af55e` | c7i.4xlarge / 43 s | 10/10 `pass` |
| `crbl_ext4row_layoutcard_p244_l293` | `20261202T050328Z` | `klt-sim-5f3341b48937` | c7i.4xlarge / 44 s | 10/10 `pass` |
| `cell` (Monte Carlo) | `20261202T050617Z` | `klt-sim-51f236d9ecff` | c7i.4xlarge / 93 s | 40/40 samples `pass` |

Per deck: `klt_report_opstart_<deck>_<RUN>.json.gz` (raw report),
`opstart_<deck>_points_<RUN>.csv` (one row per corner x instance; per sample x instance for
the cell deck), `opstart_<deck>_summary_<RUN>.json` (findings, each quoted next to the `uic`
value). The `uic` runs quoted are the latest runs of the committed decks on the corrected
latch (ngspice-47, `f6eeac7`), so old and new differ in the start-up alone:
`sense_summary_20261115T115315Z` (default), `sense_summary_20261118T194931Z` /
`20261118T194857Z` / `20261118T194901Z` (the three variants, #357) and
`mismatch_cell_summary_20261115T115950Z` (cell). Each summary's `netlist_sha256` equals the
committed `_opstart` deck (tested), and each records the `uic` deck's hash too.

## The disturbance itself (`vsn`, default deck)

The footing of the re-run, read from every stored-'1' and stored-'0' instance of every deck
(`test_operating_point_holds_the_labelled_level_and_the_select_edge_disturbs_it_down`):
the operating point starts each storage node **at** its labelled `.ic` level (`vsn_t0` equals
the label exactly), it is still there before the select edge (within 0.1-2.4 mV after 9.5 ns
floating), and by the enable instant the select edge has pulled it **down**. Disturbance
`vsn_preread - vsn_sense`, range over the four references (they agree to 0.1-0.2 mV):

| Corner | T (C) | written '1' min (V) | at 1.0 V (V) | at 0.9 V (V) | at the written level (V) | over all stored-'1' levels (V) | stored '0' rows (V) | level drift enable -> end at 1.0 V (V) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tt | 27 | 1.028 | 0.223 | 0.206 | 0.228 (label 1.05) | 0.133-0.246 | 0.124-0.127 | -0.016 |
| tt | 125 | 1.123 | 0.231 | 0.220 | 0.242 (label 1.10) | 0.134-0.254 | 0.112-0.125 | -0.018 |
| ss | 27 | 0.961 | 0.206 | 0.171 | 0.190 (label 0.95) | 0.126-0.231 | 0.117-0.120 | -0.016 |
| ss | 125 | 1.048 | 0.215 | 0.199 | 0.220 (label 1.05) | 0.125-0.238 | 0.109-0.118 | -0.017 |
| ff | 27 | 1.088 | 0.235 | 0.225 | 0.246 (label 1.10) | 0.142-0.257 | 0.131-0.135 | -0.017 |
| ff | 125 | 1.187 | 0.244 | 0.233 | 0.265 (label 1.20) | 0.141-0.265 | 0.106-0.131 | -0.019 |
| sf | 27 | 1.123 | 0.242 | 0.230 | 0.254 (label 1.10) | 0.141-0.266 | 0.128-0.134 | -0.017 |
| sf | 125 | 1.217 | 0.251 | 0.239 | 0.273 (label 1.20) | 0.142-0.273 | 0.091-0.128 | -0.019 |
| fs | 27 | 0.932 | 0.197 | 0.160 | 0.176 (label 0.95) | 0.127-0.227 | 0.118-0.121 | -0.025 |
| fs | 125 | 1.027 | 0.213 | 0.185 | 0.219 (label 1.05) | 0.127-0.235 | 0.110-0.119 | -0.018 |

* At the enable instant a cell at its written level sits **0.176-0.273 V** below its pre-read
  level at these ten corners (smallest at fs/27 C, largest at sf/125 C; it grows with
  temperature and with the stored level). The issue estimated the optimism at about 0.14 V
  from its cold-corner probes; at the restricted-range corners measured here it is larger.
* This is the level **during** the read, not the net post-read disturb the loaded-column
  summary records (`read_disturb_sel_dv_sn_v`, -0.04 .. -0.06 V in the committed 2a summary):
  that quantity is taken at `t_end`, after the 2a deck's read wordline has returned to `VDD`
  (consistent with the capacitive kick being given back when the wordline rises). These decks
  hold the wordline low after the select edge, and the node keeps drifting down slowly
  (-0.016 .. -0.025 V over the 20 ns after enable at 1.0 V). The two numbers measure
  different things; neither is a substitute for the other.
* The stored-'0' rows are kicked down by 0.09-0.135 V (toward the write-device undershoot
  region) and still resolve correctly at every corner and reference (negative control).

**The `uic` axis is the level during the read.** At the new minimum resolvable pre-read level
the level actually read is within -0.052 .. +0.007 V of the `uic` run's minimum resolvable
level on the default deck (-0.059 .. +0.011, -0.062 .. +0.011 and -0.050 .. +0.019 V on the
three variants): one 0.05 V grid step. So the `uic` decks measured the right physics on the
wrong axis, and the shift is the disturbance.

## Restated finding 1: the #60 `VDD`/2 reading (default deck)

Minimum resolvable stored-'1' **pre-read** level per corner and reference (`uic` value ->
this run), the level actually read at the new limit, and the usable `dV_SN` at the 100 mV
reference against the Phase 2 written level. Full tables are in
`results/opstart_default_summary_20261202T045915Z.json` (`corners[].end_to_end`).

| Corner | T (C) | min resolvable, ref 20 / 50 / 100 / 200 mV (V) | level read at the new limit (V) | usable `dV_SN` @100 mV (V) | droop vs `VDD`/2 at the best reference | as a fraction of `VDD`/2 (upper end) |
|---|---:|---|---|---|---|---|
| tt | 27 | 0.55 / 0.60 / 0.65 / 0.70 -> **0.70 / 0.75 / 0.80 / 0.85** | 0.551 / 0.594 / 0.632 / 0.665 | 0.38-0.43 -> 0.23-0.28 | violated -> violated (20 mV) | 0.59 -> 0.42 |
| tt | 125 | 0.45 / 0.50 / 0.55 / 0.60 -> **0.60 / 0.65 / 0.70 / 0.75** | 0.451 / 0.495 / 0.536 / 0.573 | 0.57-0.62 -> 0.42-0.47 | violated -> violated (20 mV) | 0.80 -> 0.64 |
| ss | 27 | 0.65 / 0.70 / 0.70 / 0.75 -> **0.80 / 0.80 / 0.85 / 0.90** | 0.654 / 0.654 / 0.694 / 0.729 | 0.26-0.31 -> 0.11-0.16 | violated -> violated (50 mV) | 0.40 -> 0.23 |
| ss | 125 | 0.55 / 0.60 / 0.65 / 0.65 -> **0.70 / 0.75 / 0.75 / 0.80** | 0.556 / 0.598 / 0.598 / 0.637 | 0.40-0.45 -> 0.30-0.35 | violated -> violated (20 mV) | 0.61 -> 0.44 |
| ff | 27 | 0.50 / 0.55 / 0.60 / 0.60 -> **0.65 / 0.70 / 0.75 / 0.75** | 0.494 / 0.536 / 0.574 / 0.574 | 0.49-0.54 -> 0.34-0.39 | violated -> violated (20 mV) | 0.71 -> 0.54 |
| ff | 125 | 0.40 / 0.45 / 0.50 / 0.55 -> **0.55 / 0.60 / 0.65 / 0.70** | 0.394 / 0.438 / 0.478 / 0.514 | 0.69-0.74 -> 0.54-0.59 | violated -> violated (20 mV) | 0.93 -> 0.76 |
| sf | 27 | 0.45 / 0.50 / 0.55 / 0.55 -> **0.60 / 0.65 / 0.70 / 0.70** | 0.445 / 0.487 / 0.524 / 0.524 | 0.57-0.62 -> 0.42-0.47 | violated -> violated (20 mV) | 0.80 -> 0.64 |
| sf | 125 | 0.35 / 0.40 / 0.45 / 0.50 -> **0.50 / 0.55 / 0.60 / 0.65** | 0.345 / 0.388 / 0.428 / 0.464 | 0.77-0.82 -> 0.62-0.67 | indeterminate -> **violated** (20 mV) | 1.02 -> 0.85 |
| fs | 27 | 0.70 / 0.70 / 0.75 / 0.80 -> **0.80 / 0.85 / 0.90 / 0.95** | 0.657 / 0.701 / 0.740 / 0.774 | 0.18-0.23 -> 0.03-0.08 | violated -> violated (20 mV) | 0.31 -> 0.20 |
| fs | 125 | 0.55 / 0.60 / 0.65 / 0.70 -> **0.70 / 0.75 / 0.80 / 0.85** | 0.557 / 0.602 / 0.644 / 0.682 | 0.38-0.43 -> 0.23-0.28 | violated -> violated (20 mV) | 0.59 -> 0.42 |

The [`sim/sense-stage/README.md`](../sense-stage/README.md) FINDING ("the `VDD`/2 assumption in
the retention study") has two readings. Both, on the pre-read axis:

1. **Stored-level reading** ("the stored '1' must stay >= 0.9 V"; the README says "Met ... at
   every corner and every reference"). A stored '1' at 0.9 V pre-read still resolves at 39 of
   the 40 corner x reference points, but **not at fs/27 C with the 200 mV reference**, where
   the minimum resolvable pre-read level is 0.95 V (it reads at 0.774 V). At the 100 mV
   reference fs/27 C sits exactly on the limit (0.90 -> reads at 0.740 V). **No longer met
   everywhere.** (On the three `C_RBL` variants 0.9 V still resolves at every corner and
   reference, at the limit at fs/27 C / 200 mV.)
2. **Droop reading** (what the retention formula consumes). The minimum resolvable level moves
   up by **0.10-0.15 V** at every one of the 40 corner x reference points (two or three grid
   steps), so the usable droop against the written level shrinks by the same amount. **At 10
   of 10 corners it is below 0.9 V for every swept reference** (the `uic` run: 9 of 10). The
   one corner that was not `violated` there, sf/125 C, was `indeterminate_on_this_grid` at the
   20 mV reference (0.87-0.92 V); it is now **violated** (0.72-0.77 V). As a fraction of
   `VDD`/2 (best reference per corner, upper end of the grid bracket) the usable droop is
   0.20 fs/27, 0.23 ss/27, 0.42 tt/27 and fs/125, 0.44 ss/125, 0.54 ff/27, 0.64 tt/125 and
   sf/27, 0.76 ff/125, 0.85 sf/125 -- each 0.11-0.17 below the `uic` figure (fs/27 C 0.11: its
   best-reference shift is 0.10 V, the other nine 0.15 V). At fs/27 C with the
   200 mV reference the usable droop bracket is negative (-0.02 .. 0.03 V): a cell at the
   worst-case written level (0.932 V) need not resolve.

So the #60 conclusion ("`VDD`/2 is not supported by this stage as built") is **strengthened**
on both readings, and its one soft spot (sf/125 C, indeterminate) closes. Nothing here changes
`delta_V` or any spec value; that needs a decision record.

**The three `C_RBL` variants** (#88 / #261 / #357 decks, 10 corners each; per-corner tables in
each variant's summary): the minimum resolvable level moves up by 0.10-0.15 V at every corner
x reference of all three, as on the default deck. At the 100 mV reference (`uic` -> pre-read,
tt/27, tt/125, ss/27, ss/125, ff/27, ff/125, sf/27, sf/125, fs/27, fs/125):

| Variant | min resolvable @100 mV (V), `uic` -> pre-read | sf/125 C best-reference verdict |
|---|---|---|
| `crbl_ext4row_p244_l293` (0.955559 fF, design card) | 0.60->0.75, 0.50->0.65, 0.70->0.80, 0.60->0.75, 0.55->0.70, 0.45->0.60, 0.50->0.65, 0.40->0.55, 0.70->0.85, 0.60->0.75 | **met -> violated** (usable droop >= 0.917 V -> 0.77-0.82 V, 20 mV) |
| `crbl_2f_p244_l293` (2 fF) | 0.60->0.75, 0.50->0.65, 0.70->0.80, 0.60->0.75, 0.55->0.70, 0.45->0.60, 0.50->0.65, 0.40->0.55, 0.70->0.85, 0.65->0.75 | indeterminate -> **violated** (0.72-0.77 V, 50 mV) |
| `crbl_ext4row_layoutcard_p244_l293` (0.955559 fF, layout card) | 0.60->0.75, 0.50->0.65, 0.70->0.80, 0.60->0.70, 0.55->0.70, 0.45->0.60, 0.50->0.65, 0.40->0.55, 0.70->0.85, 0.60->0.75 | indeterminate -> **violated** (0.77-0.82 V, 20 mV) |

The sf/125 C verdicts that the #261 and #357 sections of the `uic` README report as the
extracted-load results (`met` for the design card at the 20 mV reference, with its sweep-floor
caveat; `indeterminate` for 2 fF and the layout card) do not survive the start-up correction:
on the pre-read axis every variant is `violated` at every corner, like the default deck. The
disturbance is a property of the cell (0.18-0.27 V at the written level on all three
variants), not of the bitline load.

**Stage-only instances.** The `st_*` instances have no storage nodes; only their floating
latch tail nodes see the start-up change. Every stage-only point (+/-1 .. 100 mV) still
resolves at both polarities at every corner of every deck; the sweep-bound floor (the 1 mV
point's `|din|` at enable) moved by at most 0.06 mV on the default deck (e.g. sf/27 C 1.124 ->
1.060 mV) and at most 0.17 mV on the lightest-load variants (e.g. `crbl_ext4row_p244_l293`
ss/27 C 1.324 -> 1.168 mV). This is the "start-up" share of the latch-offset difference the
issue notes between the stage-only deck and the #484 campaign; it is **not** isolated here
(that needs the Monte Carlo stage deck re-run without `uic`, which this issue does not cover).

## Restated finding 2: the #81 Monte Carlo cell deck (fs_mm/27 C)

Same 40 seeds (`n` = 40, seed 2026100981), 4 replicas each: 160 trials per (reference,
level), mismatch on every FET. `uic` -> pre-read counts of trials that resolve correctly within
the window, and the storage level actually read (`vsn_sense`, mean and range over the trials):

| Pre-read level (V) | ref 50 mV: `uic` -> pre-read (of 160) | level read, 50 mV (V) | ref 100 mV: `uic` -> pre-read (of 160) | level read, 100 mV (V) | disturbance (V) |
|---:|---|---|---|---|---:|
| 1.00 | 160 -> **159** | 0.805 (0.772-0.851) | 160 -> **159** | 0.808 (0.773-0.849) | 0.19-0.20 |
| 0.95 | 160 -> **157** | 0.772 (0.727-0.804) | 160 -> **146** | 0.771 (0.727-0.807) | 0.18 |
| 0.90 | 160 -> **140** | 0.735 (0.690-0.759) | 159 -> **114** | 0.737 (0.681-0.761) | 0.16 |
| 0.85 | 160 -> **105** | 0.697 (0.642-0.711) | 156 -> **53** | 0.698 (0.636-0.712) | 0.15 |
| 0.80 | 154 -> 49 | 0.655 (0.630-0.663) | 147 -> 12 | 0.656 (0.632-0.664) | 0.14-0.15 |
| 0.75 | 130 -> 11 | 0.610 (0.596-0.615) | 106 -> 2 | 0.610 (0.594-0.615) | 0.14 |
| 0.70 | 86 -> 5 | 0.562 (0.547-0.566) | 48 -> 0 | 0.563 (0.552-0.566) | 0.14 |
| 0.65 | 45 -> 3 | 0.514 (0.508-0.517) | 16 -> 0 | 0.515 (0.508-0.517) | 0.14 |
| 0.60 | 14 -> 0 | 0.466 (0.463-0.468) | 1 -> 0 | 0.466 (0.464-0.468) | 0.13 |
| 0.00 (stored '0') | 160 -> 160 | -0.121 (-0.122 .. -0.119) | 160 -> 160 | -0.120 | 0.12 |

| Reference | lowest pre-read level with 0 errors at it and above: `uic` -> pre-read | usable droop vs the written level 0.932 V (V): `uic` -> pre-read | resolves at the written level (bracketing grid points 0.90 / 0.95 V) | nominal global corner (no mismatch), fs/27 C: `uic` -> pre-read |
|---|---|---|---|---|
| 50 mV | 0.85 -> **none on this grid** (1.00 V: 159/160) | [0.08, 0.13] -> **none**: the written level lies below the highest level with errors | 0.875 [0.815, 0.918] / 0.981 [0.946, 0.994] | 0.70 -> 0.85 V |
| 100 mV | 0.95 -> **none on this grid** (1.00 V: 159/160) | [-0.02, 0.03] -> **none** | 0.713 [0.638, 0.777] / 0.913 [0.858, 0.947] | 0.75 -> 0.90 V |

The #81 FINDING ("mismatch raises the lowest stored-'1' level that resolves without error in
160 trials from 0.70 V to 0.85 V (50 mV) and from 0.75 V to 0.95 V (100 mV); the usable droop
that leaves against the 0.932 V written level is at most 0.08-0.13 V at the 50 mV reference
and about zero at 100 mV; a stored '1' at exactly `VDD`/2 = 0.9 V already failed once in 160")
becomes, on the pre-read axis:

* **No swept pre-read level resolves without error at either reference.** The highest level
  swept, 1.00 V, fails once in 160 at both; the 0-error level is above the sweep's top and was
  not reached. At the `uic` deck's own limits the latch now reads 0.697 V at label 0.85 V
  (105/160 at 50 mV) and 0.771 V at label 0.95 V (146/160 at 100 mV).
* **The usable droop against the written level is not 0.08-0.13 V; it is none.** A cell at the
  worst-case written level (0.932 V, bracketed by the 0.90 and 0.95 V grid points) resolves in
  87.5-98.1 % of decisions at the 50 mV reference and 71.3-91.3 % at 100 mV -- a per-decision
  error rate of a few percent, far from any memory-grade figure.
* "A stored '1' at exactly 0.9 V already failed once in 160" becomes 20 failures in 160 at
  50 mV and 46 in 160 at 100 mV.

The cause is unchanged (the read path, not the latch: the stored-'0' negative control is
160/160 at both references and the `din` spread is as before), and the conclusion ("the
`VDD`/2 droop assumption is not supported ... **strengthened** at this corner") is strengthened
again. "Without mismatch, #60 measured 0.18-0.28 V at this corner" becomes 0.13-0.18 V at the
best reference (default deck, fs/27 C, 20 mV: `uic` 0.23-0.28 V there; minimum resolvable
0.70 -> 0.80 V on the pre-read axis).
Caveats that bound it: 160 trials per level (about 2 % resolution, not a memory-grade tail);
written level from the Phase 2 nominal run; all four rows at one level; ideal drivers and
precharge; `C_RBL` ASSUMPTION; first-pass latch; 0.05 V level grid that stops at 1.00 V; one
corner.

## Consequences for dependent claims

Nothing below is edited by this re-run; every `uic` number stays in place as recorded history
on its own (during-read) axis. Which documents quote them and what to do is a review decision.

| Dependent claim / document | Affected? | Action |
|---|---|---|
| `sim/sense-stage/README.md` FINDING (the `VDD`/2 assumption), both readings, and the #88/#261/#357 droop verdicts | yes | none applied; dated pointer added next to the finding; reconsidering `delta_V` needs a decision record |
| `sim/sense-mismatch/README.md` FINDING (fs/27 C, 0.85 / 0.95 V, usable droop 0.08-0.13 V) | yes | none applied; dated pointer added next to the finding |
| `spec/macro-pass-conditions-PROPOSED.md` row 2c (decision criterion cited to `sim/sense-stage/`) | criterion unchanged; the stored level it is evaluated at is now the pre-read level | none; a re-grade is a spec decision |
| `spec/operating-range-decision-PROPOSED.md` section 4 table (Phase 3 pass/fail) | no | none: the loaded-column study starts from the operating point already |
| Retention budget `delta_V` = `VDD`/2 (`spec/retention-refresh-budget.md`) | the usable-droop evidence against it is stronger | none; a change needs a two-key decision record |
| Spec row 2e / `klt yield` evidence (#384, stage-only `request_row2e.json`) | no | none: that deck has no storage nodes; its latch tail nodes see only the floor shift noted above |
| #484 centred-reference deck (PR #502) | no | none: it already starts from the operating point |

## Not shown

No -40 C point, no supply other than 1.8 V, no other cell corner for the Monte Carlo deck, no
written-and-aged cell (the storage level is set, not written: the write device is off), no
stage-only Monte Carlo deck without `uic`, no post-read recovery (the wordline stays low after
the select edge in these decks), no extracted `C_RBL` on the default deck beyond the three
variants. Nothing here ratifies the proposed range or any sense-amplifier specification.

## Reproduce

```bash
python3 -I sim/sense-opstart/gen_sense_opstart.py --check      # decks and requests up to date
PDK_ROOT=~/.ciel uvx --from klayout-tools==0.9.2 klt sim sim/sense-opstart/request_opstart.json \
    --backend batch --wait-for-capacity 600 --format json \
    --report-out sim/sense-opstart/results/klt_report_opstart_default_<NEW_RUN_ID>.json.gz
python3 -I sim/sense-opstart/analyze_sense_opstart.py \
    sim/sense-opstart/results/klt_report_opstart_default_<NEW_RUN_ID>.json.gz
python3 -I sim/sense-opstart/test_sense_opstart.py
```

Then the same for `request_crbl_ext4row_p244_l293_opstart.json`,
`request_crbl_2f_p244_l293_opstart.json`,
`request_crbl_ext4row_layoutcard_p244_l293_opstart.json` and `request_cell_opstart.json`
(deck ids `crbl_ext4row_p244_l293`, `crbl_2f_p244_l293`,
`crbl_ext4row_layoutcard_p244_l293`, `cell` in the report name). Run concurrent submits with a
distinct `-o` directory each. Analyze the default deck before the cell deck: the cell summary
quotes the default deck's fs/27 C minimum resolvable level.
