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

### 2026-11-30

- **PR #464**: fix(sim): derive per-case c_sn_ff from the deck rule instead of a constant
- **PR #423**: docs(spec): record Q4 ruling keeping placeholder thresholds
- **PR #425**: docs(spec): record Q6 fallback ruling (grade on full 15-point grid)
- **PR #431**: docs: record published rules-4.html item definitions and dates
- **PR #322**: docs(spec,digital): retire stale row-4a "not yet committed" premise; narrow SPI SPEC §6 synthesis claim
- **PR #455**: chore: resync installed Loom surfaces
- **PR #460**: refactor(sim): share the refresh-replay verifier, reproduction and analyzer I/O helpers
- **Issue #462** (closed): sim/loaded-column/extracted-crbl: cases.csv.gz reports a hard-coded c_sn_ff for every variant, contradicting the decks
- **Issue #393** (closed): Operator decision Q4 (macro pass conditions): do the 0.1 V / 10 fF / 10 ns / 0.9 V / 5 ns placeholders stay as graded thresholds
- **Issue #395** (closed): Operator decision Q6 (macro pass conditions): fallback grading grid if the restricted operating range is not ratified
- **Issue #430** (closed): spec: rules-4.html is published — re-check which Challenge #4 harness inputs it does and does not define, and clear the 'unpublished' framing
- **Issue #317** (closed): spec: row 4a (SPI) evidence cell still says '#83 ... not yet committed' — it is committed (digital/spi-control/)
- **Issue #459** (closed): Consolidate duplicated verifier, prior-reproduction, and analyzer I/O helpers across sim/refresh-replay/

### 2026-11-28

- **PR #457**: refactor(sim): share deck emitters across the sense-path generators
- **Issue #456** (closed): Consolidate duplicated sense-latch, 4-row column, .ic, and periphery deck builders across sim/ generators

### 2026-11-26

- **PR #447**: docs(sim): correct the refresh-energy README's scaling intervals
- **PR #454**: fix: ignore Loom’s Codex account ranking file
- **PR #451**: docs(sim): restate refresh-overhead retention bases, date the 2.75 us table, pin the proposal's citation
- **PR #450**: refactor(sim): share loaded-column deck, stimulus and batch code
- **PR #444**: fix(sim): fail closed on refresh-energy retention row bases
- **PR #442**: refactor(sim): share window, stimulus and provenance helpers across bitcell-transient and pex_bitcell_array
- **PR #440**: fix(sim): gate klt report reducers on the worker stamp text, not just "match"
- **Issue #446** (closed): Correct the qualified refresh interval in the energy README’s Scaling paragraph
- **Issue #453** (closed): Untracked .loom/account-ranking.codex in the main checkout makes check-main-clean.sh exit 3
- **Issue #449** (closed): sim/refresh-overhead README still gives 2.75 us as the current extracted interval in its current-method prose
- **Issue #448** (closed): Consolidate duplicated deck-rendering, batch-runner, stimulus, and knob code across sim/loaded-column/
- **Issue #443** (closed): Reuse the checked retention-row pair in refresh-energy scaling
- **Issue #441** (closed): Consolidate duplicated window, stimulus, and provenance helpers across sim/bitcell-transient/ and sim/pex_bitcell_array/
- **Issue #439** (closed): Consolidate remaining inline worker PDK stamp checks into sim/_evidence_common.py:worker_pdk_stamp_problems

### 2026-11-24

- **PR #438**: docs(roadmap): cite array LVS report on T1 row 11
- **PR #436**: docs: drop stale item-10 evidence counts and cite sense-latch reports
- **PR #434**: feat(attest): integrate sense-latch evidence into the item-2 and signoff chain
- **PR #433**: fix(attest): inventory the PEX suite and regenerate the item-10 chain
- **PR #428**: spec: attribute Chipalooza rules-4 date and record observed publication
- **Issue #437** (closed): docs/ROADMAP.md T1 row 11 cites only the ERC report; item 11 analog is graded on ERC + LVS
- **Issue #435** (closed): Stale counts in the item-10 evidence listings after the sense-latch signoff integration
- **Issue #382** (closed): Lay out the sense latch (design/sense_latch.sch) with klt generators and commit clean DRC and matched LVS reports
- **Issue #432** (closed): main is red: item-10 inventory missing sim/pex_bitcell_array/test_pex_bitcell_array.py (blocks every PR approval)
- **Issue #427** (closed): spec: Chipalooza dependency row states rules-4.html 'publishes 2026-11-09' as settled, but that date has passed and the brief is reported unpublished

### 2026-11-23

- **PR #426**: fix: manage ngspice scratch directories with TemporaryDirectory
- **PR #403**: feat: add klt pex schematic-vs-extracted retention evidence for bitcell and array
- **PR #417**: fix(attest): sync item 10 with the evidence runner and gate completeness
- **PR #416**: test: add scratch-git-repo fixture suite for the evidence runner
- **PR #413**: ci: replace the hand-kept evidence-check test lists with one discovery runner
- **PR #389**: signoff: cite klt yield report for spec row 2e; declare item-6 analog row set (ratified: false)
- **Issue #422** (closed): Remove manual scratch-directory cleanup from four ngspice runners
- **Issue #383** (closed): T1 item 7 (post-layout, analog): klt pex schematic-vs-extracted delta for the drawn bitcell and 4x4 array on the ratified retention row
- **Issue #414** (closed): Keep T1 item 10 in sync with the evidence runner’s Python commands
- **Issue #415** (closed): scripts/run_evidence_checks.py has no fixture suite: the three path/argv defects found in review of #413 have no regression guard
- **Issue #277** (closed): Replace the two hand-kept evidence-check test lists with one discovery runner
- **Issue #384** (closed): T1 item 6 (Monte Carlo, analog): klt yield report for sense-offset row 2e, with the row set declared in the manifest

### 2026-11-22

- **PR #411**: test(design): share SPICE X-card parser across drift tests, drop netlist_devices name filter
- **PR #318**: docs(spec,digital): retire 11 stale sense-amp non-existence sites with a decision record and the item10 envelope re-attestation
- **PR #412**: refactor: consolidate sim/loaded-column helper copies into klt_request, gen_sense_stage, and _evidence_common
- **PR #408**: refactor(sim): reuse the write-disturb parser and fmt_g6 in compact_device_c_sn
- **PR #399**: feat(layout): generate the six-device sense-latch GDS with verified body ties
- **PR #405**: fix: derive the equivalence-check worst from per-field maxima so exact matches pass
- **Issue #410** (closed): Consolidate duplicated SPICE X-card parser in design/test_sense_latch.py and drop netlist_devices pre-filtering
- **Issue #298** (closed): Retire the remaining stale "no sense amplifier exists" claims: 1 design source, 3 sim READMEs, 3 spec records, 2 digital contracts
- **Issue #312** (closed): spec/ + digital/: retire 11 stale sense-amp non-existence sites in 7 files, with a decision record and the item10 envelope re-attestation
- **Issue #409** (closed): Consolidate remaining klt_request, extracted-C_RBL, and sha256/load_json copies in sim/loaded-column/
- **Issue #407** (closed): Consolidate duplicated extracted-subcircuit parser and .6g formatter in sim/retention/compact_device_c_sn.py
- **Issue #387** (closed): Generate the six-transistor sense-latch GDS and verify its physical body ties
- **Issue #400** (closed): Derive the loaded-column equivalence maximum once so exact matches pass

### 2026-11-21

- **PR #404**: test: bind the empty-pair count in the geometry-XOR citation guard
- **PR #398**: Adopt klt 0.9.2 for the check pin and refresh the committed check evidence
- **Issue #401** (closed): XOR guard: bind the empty-pair count in `verified` to the measurement, not just the total drawn count
- **Issue #388** (closed): Qualify the klt 0.9.2 check pin for multi-cell DRC signoff

### 2026-11-20

- **PR #381**: docs(pdk): mark G1 leakage matched and record the 2026-11-20 retention re-derivation
- **PR #379**: Re-qualify G4 refresh records on stamp-matched f6eeac7 fleet runs
- **PR #378**: fix: require stamp-matched worker PDK for leakage rows and retention inputs
- **Issue #380** (closed): docs(pdk): inventory G1 rows still read declared-only after the stamp-matched leakage re-run (#377)
- **Issue #171** (closed): Re-qualify G4 refresh records under open_pdks f6eeac7
- **Issue #377** (closed): Supply G4 with worst-case retention rows derived from stamp-matched leakage
- **Issue #261** (closed): Re-run #88 extracted-C_RBL evidence against the post-#244 layout (C_RBL 0.859179 -> 0.955559 fF)

### 2026-11-19

- **PR #375**: sim: isolate the neighbour-SN level behind the sf/125 C first-read failure (paired diagnostic)
- **PR #372**: feat(sim): inventory 62 missing item-9 benches and gate completeness in CI
- **PR #369**: sim(closed-loop-refresh): repeated closed-loop refresh over 10 cycles, sf/125 C fails at the ratified interval
- **Issue #373** (closed): Isolate the neighbour-conduction hypothesis behind the sf/125 C closed-loop first-read failure at the ratified 5.03 us interval
- **Issue #371** (closed): attest/item9.json inventories 70 of 132 committed sim/ benches, but claims "every" — the gap is invisible to the item-9 gate
- **Issue #147** (closed): Characterize data preservation across repeated closed-loop refresh cycles

### 2026-11-18

- **PR #370**: fix(sim): route aged-read and isolation-study tdec windows through tdec_in_window
- **PR #366**: fix(sim): reject non-positive tdec in shared sense resolve criterion
- **PR #367**: docs(sim): disclose degenerate selected-row axis in aged-read coverage
- **PR #363**: docs(sense-stage): disclose models_lib_sha256 and provenance.pdk limits as PDK evidence
- **PR #360**: sim(aged-read): physical write/hold/loaded-read characterization to the refresh deadline
- **PR #361**: docs(sim): disclose ngspice 46->47 step in sense-stage #293 re-run
- **PR #358**: sim(sense-stage): corrected-latch results for the extracted-C_RBL variants
- **PR #152**: sim: re-run sense stage and loaded column with the extracted 4-row C_RBL
- **PR #336**: test: enforce the bitcell-transient and array LVS-reference provenance gates in CI
- **PR #356**: ci: add merge_group trigger and adapt the append-only gate for merge-queue events
- **Issue #368** (closed): sim/aged-read: adopt the shared tdec_in_window helper (last unguarded resolve site)
- **Issue #365** (closed): Shared sense 'resolves' criterion accepts an unbounded-below tdec: a pre-enable |d| crossing would pass silently
- **Issue #364** (closed): sim/aged-read: the selected-row coverage axis is electrically degenerate (2400 of 3200 main points are bit-identical duplicates)
- **Issue #362** (closed): sim/sense-stage: models_lib_sha256 is used as proof the PDK matched, but it cannot distinguish open_pdks revisions
- **Issue #94** (closed): Characterize write-hold-sense trajectories and mixed neighbor patterns at the refresh deadline
- **Issue #359** (closed): sim/sense-stage: #293 latch re-run compares across an undisclosed ngspice 46 -> 47 step
- **Issue #357** (closed): sim: run the *_p244_l293 sense-stage variants on the corrected latch (follow-up to #152)
- **Issue #88** (closed): Re-run sense-stage and loaded-column with the extracted 4-row C_RBL (0.86 fF vs assumed 10 fF)
- **Issue #329** (closed): No freshness gate for design/gain_cell_2t.spice provenance pins in sim/bitcell-transient/ and layout/*lvs_reference*
- **Issue #355** (closed): Merge queue: add the merge_group trigger and adapt the PR-metadata gates

### 2026-11-17

- **PR #354**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #352**: test: assert zero block deltas in same-name redefinition guard
- **PR #351**: docs: narrow spi-control SPEC stale no-synthesis claim
- **PR #340**: sim: static PDK model-closure identity checker + grid-wide attribution evidence (issue #338)
- **PR #350**: fix(attest): inventory the append-only checker in T1 item 10 hygiene
- **PR #347**: docs(spi-control): retire stale not-synthesised header and attest wording
- **PR #295**: refactor(digital): source the shared mutation harness in sched-phase run_mutation.sh
- **PR #346**: fix(attest): inventory the two evidence-checks.yml stdlib checks item 10 missed
- **PR #339**: refactor: consolidate duplicated sha256_file and _fmt helpers into sim/_evidence_common
- **PR #328**: docs: re-key loaded-column t_sense basis from non-existence onto unvalidated offset
- **PR #337**: docs: add device-provenance pointers to pre-correction refresh-replay result sections
- **PR #334**: docs: retire stale no-synthesis claims in digital/spi-control/README.md
- **Issue #348** (closed): pdk-closure-identity: SameNameRedefinitionNoFalseDelta does not actually pin order-independent block comparison
- **Issue #349** (closed): digital/spi-control/SPEC.md:90 still claims "No synthesis ... evidence" after #342 retired the other two sites
- **Issue #338** (closed): Settle PDK-revision attribution grid-wide by model-library file identity, not per-corner probes
- **Issue #341** (closed): Operator: strict required-status-checks ruleset blocks every merge (405, '4 of 4 required status checks are expected')
- **Issue #345** (closed): attest: the append-only checker run via $checker in evidence-checks.yml is inventoried in no T1 item
- **Issue #342** (closed): digital/spi-control: two "not synthesised" sites remain after #327 — spi_slave.v:1 header (provenance-pinned) and attest/item9.digital.json description
- **Issue #286** (closed): Remove the duplicated mutation harness in digital/sched-phase-integration/run_mutation.sh
- **Issue #343** (closed): attest/item10.json omits 2 evidence-checks.yml stdlib checks it claims to inventory (item-10 grade cannot see them)
- **Issue #332** (closed): Consolidate duplicated sha256_file and _fmt helpers into sim/_evidence_common
- **Issue #320** (closed): sim/loaded-column/README.md:88: retire the stale "no sense circuit exists" t_sense basis (missed by #311's sense-amp-only regex)
- **Issue #331** (closed): sim/refresh-replay: cross-reference the #134 and #139 sections to the issue-293 latch-correction note
- **Issue #327** (closed): digital/spi-control/README.md lines 3 and 21 still claim "not synthesised" / "no synthesis claims" — the #273 artifacts are committed

### 2026-11-15

- **PR #335**: feat(sim): probe ss/-40 C pin attribution; record the ngspice-46 to ngspice-47 shift in spec
- **PR #319**: docs(design): retire the stale sense-amp non-existence claim in gain_cell_2t.sch and re-attest item 1
- **PR #330**: docs: refresh ROADMAP snapshot to main @ 58af135
- **PR #333**: fix(sim): record c_sn_provenance as a repo-relative JSON object, not a worktree-absolute repr string
- **PR #315**: feat: pin the simulator major version (ngspice-47) in the evidence env checks
- **PR #324**: Emit the sense latch from design/sense_latch.spice in every deck generator; re-run the four benches
- **PR #309**: docs: replace stale no-sense-amplifier clause in design/README.md
- **PR #325**: sim: repoint bitcell-transient DEFAULT_DELTA_V at the canonical DELTA_V_V
- **PR #321**: refactor(sim): source generator manifest status from PROPOSED_RANGE_STATUS
- **PR #302**: feat(sim): re-qualify the loaded-column grid under open_pdks f6eeac7 via klt sim batch requests
- **PR #316**: docs(sim): rekey stale sense-amplifier non-existence claims on the existing latch
- **PR #303**: refactor: hoist the PROPOSED VDD/delta_V supply pair into _evidence_common
- **PR #291**: docs: record per-group f6eeac7 state in the re-qualification inventory
- **PR #313**: fix: scope the XOR enumeration verdict to the enumeration's own findings
- **PR #304**: refactor: single-source PROPOSED operating-range literals and klt provenance envelope in _evidence_common
- **PR #290**: docs: re-base the challenge-4 proposal's existence claims on the current tree
- **PR #308**: docs(sim): index the cold-start, column-periphery and sense-mismatch studies
- **PR #307**: build: wire check:ci and check:all to the real test suite, drop no-op lint stub
- **Issue #326** (closed): spec/: record the ngspice-46 -> ngspice-47 loaded-column shift (deferred question 3 of #300; #302 has now merged)
- **Issue #310** (closed): design/gain_cell_2t.sch: retire the stale "no sense-amplifier design exists" header comment (and its item1 attestation cascade)
- **Issue #285** (closed): docs: refresh docs/ROADMAP.md for the landed klt 0.9.1 pin (#275 complete)
- **Issue #323** (closed): c_sn_provenance in refresh-replay manifests is a repr string with a host-specific absolute worktree path
- **Issue #300** (closed): Loaded-column characterization numbers move up to 8.8e-02 V and -26% latency between ngspice-46 and ngspice-47, with the PDK revision ruled out
- **Issue #293** (closed): Consolidate the hand-emitted sense-latch deck block onto parse_cards(design/sense_latch.spice)
- **Issue #289** (closed): design/README.md: correct the stale "no sense-amplifier design exists" clause
- **Issue #314** (closed): Consolidate the last hand-maintained delta_V copy: bitcell-transient DEFAULT_DELTA_V
- **Issue #169** (closed): Re-qualify G2 loaded-column and cold-corner records under open_pdks f6eeac7
- **Issue #305** (closed): Ratification flip still needs 3 generator edits: gen_*.py hard-code PROPOSED_OPERATING_RANGE_NOT_RATIFIED that replay summaries emit
- **Issue #311** (closed): sim/: retire 6 stale "no sense amplifier exists" sites in 4 READMEs and 2 generator scripts (prose only, no gates)
- **Issue #294** (closed): Hoist the numeric supply constants into _evidence_common: 1.8 V is a bare literal in 10 sim modules, VDD/2 = 0.9 V in 8 more
- **Issue #281** (closed): docs/pdk-requalification-inventory.md: record current per-group state after the #168 split
- **Issue #306** (closed): xor_layout_geometry.py: enumeration.match reports false on a dbu mismatch even when the enumeration matched
- **Issue #292** (closed): Single-source the PROPOSED operating-range scope/status strings and the klt provenance envelope duplicated across 7 sim analyzers
- **Issue #280** (closed): docs/chipalooza/challenge-4-proposal.md: correct the "does not exist" snapshot against main
- **Issue #279** (closed): sim/README.md: add sections for cold-start, column-periphery and sense-mismatch
- **Issue #296** (closed): Remove the three no-op package.json script stubs: check:ci, check:all and lint exit 0 without verifying anything

### 2026-11-14

- **PR #299**: test: re-derive the 0.8.0/0.9.1 generation-pin geometry claim as committed XOR evidence
- **PR #288**: refactor(column-periphery): single-source the contract gate in _periphery_contract
- **PR #297**: refactor: single-source the refresh-replay failure_reason classifier in replay_lib
- **PR #278**: docs: roadmap as of 2026-11-13
- **PR #282**: build: move the signoff klt pin to 0.9.1 and regenerate the layout and attest evidence
- **Issue #284** (closed): Re-derive in-repo the per-layer XOR geometry equivalence behind the 0.8.0/0.9.1 generation-pin divergence
- **Issue #283** (closed): Remove the duplicated #114 contract gate: compliance() is AST-identical in both column-periphery analyzers, and the untested copy gates #117
- **Issue #287** (closed): Single-source the refresh-replay failure_reason classifier into replay_lib
- **Issue #275** (closed): chore(signoff): bump klt pin 0.8.0 -> 0.9.1 and regenerate layout evidence

### 2026-11-12

- **PR #274**: fix(spi-control): single async clear per flop so Yosys proc accepts spi_slave
- **Issue #273** (closed): Make spi_slave synthesizable: one async control per flop (Yosys rejects the cs_n + rst_n pair)

### 2026-11-05

- **PR #272**: feat(signoff): attest analog T1 item 1 with worker-runnable netlist freshness checks
- **Issue #229** (closed): T1 item 1 (design sources, analog): give the bitcell, sense-latch and column-periphery netlists a freshness check that klt signoff --attest 1 can run

### 2026-11-04

- **PR #271**: feat(signoff): attest digital-partition testbenches for T1 item 9
- **PR #270**: feat(signoff): attest digital T1 item 10 and document digital regression reproduction
- **PR #269**: feat(signoff): attest analog T1 items 2, 9 and 10
- **Issue #234** (closed): T1 item 9 (testbenches shipped, digital): inventory the digital regressions and attest item 9 for the digital partition
- **Issue #235** (closed): T1 item 10 (repo hygiene, digital): extend the item-10 attestation to the digital partition
- **Issue #192** (closed): Cite the analog partition's T1 items 1, 2, 9 and 10 with artifact-anchored evidence
- **Issue #212** (closed): Re-baseline layout DRC/LVS/ERC evidence under a klt rev with signoff --attest

### 2026-11-03

- **PR #268**: refactor(sim): share one strict klt-report walk across analyzers
- **Issue #267** (closed): Consolidate triplicated strict klt-report walk in leakage/retention analyzers

### 2026-11-02

- **PR #76**: ci: run refresh-overhead and evidence_common tests (#73)
- **PR #266**: ci(digital): run spi-crossing protocol suite in regression driver
- **PR #264**: feat(sim): re-run bitcell-transient grid as klt batch requests (fleet PDK stamp mismatch recorded)
- **Issue #73** (closed): CI: run refresh-overhead and evidence_common tests; fix python -I import in test_refresh_overhead
- **Issue #265** (closed): Wire digital/spi-crossing into CI regressions (or remove it): only unguarded digital suite
- **Issue #168** (closed): Re-qualify G1 retention chain (leakage, bitcell-transient, retention) under open_pdks f6eeac7

