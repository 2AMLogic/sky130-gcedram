# Work Log

Chronological record of merged pull requests and closed issues. Maintained by the Loom Guide role.

## Entries

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

### 2026-12-30

- **PR #638**: Call the scheduler interval command directly from the SPI bench
- **PR #636**: Check recorded refresh pulse failures directly
- **PR #637**: refactor(sim): remove the test-only energy_from_trace integrator
- **PR #635**: refactor(sim): share loaded-column report checks across cold-read and row 2e
- **PR #390**: docs(spec): ratify the restricted operating range and flip the single-sourced evidence status
- **Issue #626** (closed): Call the scheduler interval command directly from the SPI bench
- **Issue #627** (closed): Remove the test-only refresh row-time classifier
- **Issue #623** (closed): Remove the test-only energy_from_trace integrator from sim/refresh-energy
- **Issue #634** (closed): Share loaded-column report checks across cold-read and row 2e
- **Issue #385** (closed): Open the ratification PR for spec/operating-range-decision-PROPOSED.md and request the ee-key and market-key reviews

### 2026-12-29

- **PR #633**: chore(loom): resync installed Loom to v0.20.203
- **PR #632**: chore(loom): resync installed Loom to v0.20.200

### 2026-12-28

- **PR #631**: chore(loom): resync installed Loom to v0.20.199
- **PR #630**: chore(loom): resync installed Loom to v0.20.196

### 2026-12-26

- **PR #628**: chore(loom): resync installed Loom to v0.20.187
- **PR #624**: feat(sim): verify the three G2b worker probes live on the batch fleet (part of #301)
- **PR #625**: chore(loom): resync installed Loom to v0.20.186

### 2026-12-25

- **PR #622**: chore(loom): resync installed Loom to v0.20.184
- **PR #620**: Replay the controller's gate-level bench on the routed netlist
- **PR #575**: fix(digital): use qualified retention rows for scheduler intervals
- **PR #621**: study(sim): ways to bring 128-row refresh overhead under 50%
- **Issue #619** (closed): Replay the controller's gate-level bench on the routed netlist, not only the synthesized one
- **Issue #445** (closed): Use the checked retention rows for the digital scheduler stress interval
- **Issue #618** (closed): Study banked refresh and shorter row time to bring refresh overhead under 50% at 128 rows

### 2026-12-24

- **PR #617**: chore(loom): resync installed Loom to v0.20.176
- **PR #223**: docs(spec): propose a four-row refresh test interval from compact-cell measurements

### 2026-12-22

- **PR #616**: chore(loom): resync installed Loom to v0.20.165
- **PR #615**: Bump Repo Skills 0.29.20 -> 0.29.29
- **PR #614**: chore(loom): resync installed Loom to v0.20.164

### 2026-12-21

- **PR #613**: docs: refresh the roadmap to 2026-12-21
- **PR #612**: docs(sim): name *.spice.tmpl in the item-9 checker's candidate rule and refresh the item-10 envelope
- **PR #611**: feat: prepare forward-pin cold-corner campaign and verify local probes
- **Issue #374** (closed): sim/check_item9_inventory.py module docstring omits *.spice.tmpl from its stated candidate rule
- **Issue #130** (closed): Auditor Capability Request: Python interpreter unavailable for evidence checks

### 2026-12-19

- **PR #610**: feat(sim): re-qualify bitcell-transient on stamp-matched f6eeac7 run
- **Issue #182** (closed): Re-qualify G1 bitcell-transient under open_pdks f6eeac7 (split from #168)
- **Issue #463** (closed): Ratification key reviews are posted already truncated, dropping their findings
- **Issue #452** (closed): [title redacted]

### 2026-12-17

- **PR #609**: Bump Repo Skills 0.27.8 -> 0.29.20

### 2026-12-16

- **PR #608**: refactor(ci): declare digital suites once for schedule and report
- **PR #606**: chore(loom): resync installed Loom to v0.20.144
- **PR #605**: chore(loom): resync installed Loom to v0.20.136
- **Issue #607** (closed): Declare digital regression suites once for scheduling and reporting

### 2026-12-13

- **PR #601**: chore(loom): resync installed Loom to v0.20.125
- **PR #604**: feat(docs): build item-8 retention evidence table and validator
- **Issue #603** (closed): T1 item 8 — distinguish cell retention from loaded-column and refresh evidence

### 2026-12-12

- **PR #602**: ci(signoff): add pinned digital LVS freshness check for 4.digital
- **PR #591**: test(signoff): verify DRC on the routed controller GDS
- **Issue #593** (closed): signoff CI does not freshness-check the digital 4.digital LVS report (reference netlist leg unpinned)
- **Issue #232** (closed): T1 item 3 (DRC clean, digital): klt drc on the routed controller GDS with coverage disclosed

### 2026-12-11

- **PR #600**: docs(digital): document supply ERC evidence
- **PR #598**: ci(signoff): check committed klt erc reports for freshness
- **PR #599**: feat(digital): check routed power straps against their supply labels
- **PR #594**: feat(digital): verify routed controller power delivery with ERC
- **PR #592**: feat(digital): verify routed controller signal and power connectivity
- **PR #590**: feat(digital): routed gc_ctrl_top GDS via klt place-and-route, cite 2.digital
- **PR #589**: docs(digital): cite the controller netlist and refresh signoff evidence
- **PR #588**: docs(digital): record scheduler clock setup timing on the mapped netlist
- **PR #276**: feat(digital): synthesize gc_ctrl_top, replay bench at gate level, attest item 1 digital
- **Issue #597** (closed): Document the digital supply-ERC evidence: pnr README inventory and the substrate-complement / undeclared-layer / negative-control rationale
- **Issue #595** (closed): signoff CI does not freshness-check either committed klt erc report, so a supply-spec edit goes undetected
- **Issue #596** (closed): Declare nets[].roles on the digital supply spec so item 11's severed-rail negative is measured, not unasked
- **Issue #236** (closed): T1 item 11 (power delivery, digital): klt erc supply spec for the routed controller plus PDN and power_connectivity evidence
- **Issue #233** (closed): T1 item 4 (LVS clean, digital): klt lvs of the routed controller against its gate-level netlist
- **Issue #231** (closed): T1 item 2 (layout, digital): placed-and-routed refresh/SPI controller GDS from a committed klt place-and-route flow
- **Issue #586** (closed): digital/control-integration: retire the stale "NOT synthesis" headers in gc_ctrl_top.v and refresh_sched_rt.v (with the item-1/item-9 re-attestation cascade)
- **Issue #587** (closed): digital/control-integration: record the achievable clock period for the gc_ctrl_top netlist (unconstrained synthesis, abc_stime critical path 14.45 ns vs the benches' 1 ns ASSUMPTION)
- **Issue #230** (closed): T1 item 1 (design sources, digital): synthesize gc_ctrl_top (SPI + config transfer + refresh scheduler) to a sky130_fd_sc_hd netlist and attest item 1

### 2026-12-08

- **PR #584**: fix(digital): read testbench transcripts via here-string to avoid pipefail EPIPE flake
- **PR #582**: chore(loom): resync installed Loom to v0.20.112
- **Issue #583** (closed): test flake: digital suites can report FAIL on a passing bench — pipefail + EPIPE in `echo "$out" | grep -q`

### 2026-12-07

- **PR #580**: chore(loom): resync installed Loom to v0.20.108
- **PR #579**: ci: parallelize digital-regressions suites across up to 4 workers
- **PR #406**: fix: compare and count PDK models from parsed device cards
- **PR #577**: chore(loom): resync installed Loom to v0.20.103
- **PR #576**: chore(loom): resync installed Loom to v0.20.101
- **Issue #402** (closed): Use parsed model references once so dotted names reach the PDK closure comparison

### 2026-12-05

- **PR #572**: feat(sim): grade read-device variant rd_w_0p84 for row 2e: still 0/30
- **PR #573**: chore(loom): resync installed Loom to v0.20.92
- **PR #571**: docs: repair pipe-split header of cold-latch results table
- **PR #549**: feat(sim): row 2c latch grade at the cold-read boosted-wordline levels, write-gate stress assessment and boosted-rail cost estimate
- **PR #509**: feat(sim): grade row 2e per decision at the committed reference on the Q6 grid
- **PR #567**: chore(loom): resync installed Loom to v0.20.87
- **Issue #507** (closed): Sense-path / bitcell margin design work after the row 2e per-decision failure at the committed reference (0 of 30 grid points pass 6 sigma)
- **Issue #550** (closed): Render the cold-latch results table and label its signed stored-one margin
- **Issue #534** (closed): Design: recover read margin at −40 °C (cold floor currently 27 °C)
- **Issue #485** (closed): Row 2e: re-grade on the Q6 15-point grid at the centred reference and update the spec row
- **Issue #565** (closed): Clean up synthetic leakage reports after reducer tests

### 2026-12-04

- **PR #570**: Install Repo Skills 0.27.8
- **PR #569**: test: format expected baseline CSV path with C.rel
- **PR #563**: test: compare the gzipped retention reduction as one whole document
- **PR #429**: docs: grade the row 2e sense-offset proxy at 10 fF
- **PR #553**: fix(refresh-sched): fail drain-boundary regression off 5029 cycles
- **PR #564**: test(sim): scope synthetic leakage reports to TemporaryDirectory
- **PR #557**: fix: read bitcell stimulus cards from the SPICE template
- **PR #558**: chore(loom): resync installed Loom to v0.20.84
- **PR #560**: refactor: share cold-read assist overrides between screen and grid
- **Issue #568** (closed): Remove the absolute-path assumption from the retention baseline loader test
- **Issue #561** (closed): Simplify the gzip retention test to compare one complete provenance record
- **Issue #391** (closed): Operator decision Q2 (macro pass conditions): offset yield target for sense row 2e
- **Issue #551** (closed): Fix forward the EE-key points on #420 (row 3b dependency table, corner, silent-skip regression)
- **Issue #562** (closed): Scope synthetic leakage reports to the reducer call in stamp tests
- **Issue #556** (closed): Read bitcell stimulus cards from the SPICE template in batch and PEX deck generation
- **Issue #559** (closed): Define the cold-read assist voltage once for each screen and grid pair

### 2026-12-03

- **PR #533**: chore(loom): resync installed Loom to v0.20.78
- **PR #554**: test: make the layout fixture's baseline GDS a cached property
- **PR #543**: refactor: define the loaded-column sampling instants once in sample_times()
- **PR #547**: test: reuse gds_records in the layout mutation fixture helper
- **PR #548**: fix: resolve GCEDRAM_KLT_BIN before the uv check in the PEX runner
- **PR #544**: refactor: define bitcell hold-slope fraction once in the runner
- **PR #539**: feat(sim): cold-read variant campaign recovering −40 °C read margin
- **PR #540**: test: inherit TestCase directly in XorEnumerationVerdict
- **PR #537**: refactor(sim): use shared PDK model defaults in klt requests
- **PR #536**: fix(refresh-sched): avoid posedge clk tie at end-of-window snapshot
- **PR #420**: docs(spec): grade row 3b as report-the-measured-bound and mark Q3 resolved
- **PR #421**: docs(spec): record operator ruling on Q5 partial-deck DRC/LVS coverage
- **PR #530**: refactor(sim): share verbatim bitcell card reader in _evidence_common
- **Issue #552** (closed): Load the layout test baseline only when a test consumes its bytes
- **Issue #541** (closed): Share the seven loaded-column sampling times across the waveform reader and both request generators
- **Issue #545** (closed): Reuse the validated GDS record reader in layout mutation tests
- **Issue #546** (closed): Skip uv bootstrap when the bitcell/array PEX runner already has klt
- **Issue #542** (closed): Define the bitcell hold-slope fraction once for local and batch measurements
- **Issue #538** (closed): Drop the array GDS fixture from the in-memory XOR enumeration tests
- **Issue #535** (closed): Use the shared PDK defaults in generated klt simulation requests
- **Issue #478** (closed): digital/refresh-scheduler: avoid active-region posedge tie at end-of-window #1 delay in tb_refresh_sched.v
- **Issue #392** (closed): Operator decision Q3 (macro pass conditions): foreground latency bound (row 3b) and 50% refresh-overhead ceiling (row 3c)
- **Issue #394** (closed): Operator decision Q5 (macro pass conditions): what counts as a full DRC/LVS pass for rows 5a/5b
- **Issue #529** (closed): Share the verbatim bitcell card reader across loaded-column and sense-stage

### 2026-12-02

- **PR #525**: refactor(sim): share the loaded-column row key, measured fields, find_at cards and evidence checks
- **PR #520**: refactor(sim): spell sense-opstart vsn_ cards through klt_request.find_at
- **PR #516**: refactor(sim): share the bitcell-transient CSV row builder, read-sample instants, ladder reduction and JSON I/O with pex_bitcell_array
- **PR #519**: refactor(sim): share the extracted-array and end-to-end column emitters across the deck generators
- **PR #517**: refactor(sim): share the bitline-precharge emitter and drop redundant reads and dead parameters
- **PR #515**: refactor(sim): share refresh replay generator I/O and verification
- **PR #506**: feat(sim): re-run the end-to-end sense decks without uic and restate the stored-level findings on the pre-read level
- **PR #505**: refactor(sim): adopt _evidence_common report I/O and append-only helpers in the remaining nine analyzers
- **PR #503**: refactor: extract shared Builder geometry helpers from V1/V2 builds
- **PR #502**: feat(sim): add the centred-reference sense deck and its Q6 15-corner Monte Carlo campaign
- **PR #499**: refactor(layout): consolidate 2T-array LVS and compose-routing emitters
- **PR #497**: refactor(layout): share GDSII decoders, git_source(), SHA-256 helpers
- **PR #498**: refactor(sim): emit the single-point FIND/AT measurements through klt_request.find_at
- **PR #496**: refactor(layout): import klayout.db lazily in compact/ and share the DRC CLI/report helpers
- **PR #494**: refactor(sim): share klt-report I/O, append-only guards and status gates across six analyzers
- **PR #486**: docs(spec): propose per-decision form for the row 2e sense-offset threshold
- **Issue #504** (closed): Consolidate duplicated analysis schema/parsers, evidence-index checks, and find_at cards across sim/loaded-column/
- **Issue #518** (closed): gen_sense_opstart still hand-writes its vsn_ FIND v(...) AT= cards (#493 find_at straggler, missed by #504/#510/#511)
- **Issue #510** (closed): Share CSV row builder, ladder reduction, read instants, find_at, and JSON I/O across sim/bitcell-transient/ and sim/pex_bitcell_array/
- **Issue #511** (closed): Share extracted-array and end-to-end column emitters across gen_sense_mismatch, gen_write_disturb, gen_refresh_energy, and gen_aged_read
- **Issue #513** (closed): Consolidate duplicated precharge/PWL emitters, CSV key lookup, redundant JSON reads, and dead parameters across sim/sense-stage/, sim/refresh-op/, sim/closed-loop-refresh/, and sim/refresh-overhead/
- **Issue #508** (closed): Share run-dir I/O, pins, and verifier helpers across the three sim/refresh-replay/ generators
- **Issue #501** (closed): uic start-up cancels the select-edge storage-node disturbance: end-to-end sense decks read a level ~0.14 V above the labelled pre-read level
- **Issue #500** (closed): Adopt _evidence_common report I/O and append-only helpers across the remaining sim/ analyzers
- **Issue #488** (closed): Consolidate duplicated geometry, LVS/GDSII, DRC-runner, and provenance helpers across layout/
- **Issue #492** (closed): Extract shared Builder geometry methods from V1.build/V2.build in gen_compact.py
- **Issue #484** (closed): Row 2e: centred-reference sense deck and 15-corner Monte Carlo campaign
- **Issue #490** (closed): Consolidate 2T-array LVS netlist/request and compose-routing emitters
- **Issue #482** (closed): Decide and delete 11 retired/undeclared forge labels (split from #481)
- **Issue #489** (closed): Consolidate GDSII UNITS/XY decoders, git_source() and SHA-256 helpers in layout/
- **Issue #493** (closed): Consolidate ~56 repeated .meas FIND/AT measurement dicts across sim generators into one helper
- **Issue #491** (closed): Make klayout.db lazy in layout/compact/ and share DRC CLI/report helpers
- **Issue #487** (closed): Consolidate duplicated klt_report analyzer I/O, append-only guards, and status gates across six sim/ analyzers
- **Issue #495** (closed): PDK-gated check of the #491 refactor: run layout/compact/generate.sh --check
- **Issue #466** (closed): Row 2e threshold form: is 6σ on the full separation the intended proxy, and must the sense reference be relocated from the committed 0.8 V?

### 2026-12-01

- **PR #461**: chore(loom): resync installed Loom to v0.20.59
- **PR #479**: refactor(sim): share the leakage geometry validator, deck/request emitters and reducer I/O
- **PR #477**: refactor(sim): share the retention comparison CLI, baseline loader and parsed-report reads
- **PR #476**: docs(pdk): date the Stamped files column as a 4de3e77 snapshot
- **PR #473**: docs(pdk): mark G2 loaded-column matched, cold-corner not re-run, and sense-mismatch declared-only in the re-qualification inventory
- **PR #472**: refactor(sim): share the column-periphery deck, meas and analyzer helpers
- **PR #469**: docs(chipalooza): correct the DRC row's klt pin and unmodeled count
- **Issue #481** (closed): Reconcile forge labels with .github/labels.yml (missing/stale creates + retired loom:operator-* still live)
- **Issue #467** (closed): Consolidate duplicated geometry-validation, deck/request, and reducer helpers across sim/leakage/
- **Issue #471** (closed): Consolidate duplicated comparison CLI, baseline loading, and redundant JSON reads across sim/retention/
- **Issue #474** (closed): docs(pdk): the inventory's "Stamped files" column is a 4de3e77 snapshot but reads as current — re-count it or date the header
- **Issue #470** (closed): docs(pdk): reconcile stale G2 loaded-column and G3 sense-mismatch rows in pdk-requalification-inventory.md
- **Issue #468** (closed): Consolidate duplicated deck, measurement, and analyzer helpers across sim/column-periphery/
- **Issue #475** (closed): run_metadata() writes null provenance hashes instead of refusing a report with no environment block
- **Issue #465** (closed): docs(chipalooza): challenge-4 proposal cites 54 unmodeled_rules and klt 0.9.1; the committed DRC records say 347 and 0.9.2

