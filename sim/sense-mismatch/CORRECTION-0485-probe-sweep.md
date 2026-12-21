# Correction 0485 — Operating point of the row 2e latch-offset fit

## Original artifact

The original grade is [row2e_grade_20261202T063939Z.json](results/row2e_grade_20261202T063939Z.json).
Commit `ec27f46755d72d807a7ba29ce343cd71d08e12a9` introduced it as blob
`e0385302a644c672c886979f8e65e5f1bcaa2027`. The version reviewed at
`297cd2f72b2ff5930120aa4489ea95d75a47aaa1` is preserved as blob
`fef74224c72eb4885fe7784d5ab8bd6e2f3f0269`.

## Incorrect finding

The original `criterion.form` describes the largest fitted latch sigma without
identifying the sweep. Section 4 of the proposed spec attributed that sigma
to the committed reference. The campaign README also counted 13 corners
inside the reference window and called +73.6 mV the smallest margin on the grid.

## Reason

The deck precharges the bitline to 0.9 V and sweeps the reference. At sf/-40 C,
439/768 stored-'0' decisions at +75 mV and 361/768 at +80 mV bracket the
transition near 0.90 V input common mode. This sweep gives the 26.928 mV sigma.
At the fixed 0.825097 V reference the nominal stored-'0' common mode is
0.8625 V, and 1,534/1,536 decisions returned '0'. The grade uses that fixed
reference for both signed margins. The positive minimum in the README
excluded the two fs/-40 C groups. [Centred campaign](results/centred_summary_20261202T030351Z.json)

## Corrected artifact

Commit `c2f46046568b3d5fb33c130cb0636eba0def0c50` adds blob
`f2e5f433739f8779cf811f4369d8b6e876a64b63`. The correction adds
`criterion.sigma_basis` and assigns a new run ID. [Corrected grade](results/row2e_grade_20261203T191734Z.json)

The grade cited in the proposed spec adds the storage-node capacitance and
the centred campaign's control status. Commit
`522419c0bf1014d5a01355690cc265dcc89b0b03` introduced that version.
[Grade cited in row 2e](results/row2e_grade_20261203T195415Z.json)

## Reproduce the grade cited in the spec

Run from the PR checkout root with Python 3.12.3. Both grades use the same
centred and loaded-column summaries for tt, ss, ff, sf and fs at -40, 27 and
125 C, 1.8 V, fresh and refresh-bound. Each grade records both input hashes.

```sh
out=$(mktemp -d)
bench=sim/sense-mismatch
python3 -I "$bench/analyze_sense_mismatch.py" grade-row2e \
  "$bench/results/centred_summary_20261202T030351Z.json" \
  --run-id 20261203T195415Z --out-dir "$out" &&
cmp "$out/row2e_grade_20261203T195415Z.json" \
  "$bench/results/row2e_grade_20261203T195415Z.json"
```

## Reproduce the historical probe-sweep correction

Run from the repository root. Extracting the recording revision gives the
reducer, its imports, its input summaries and the archived grade from the
same commit.

```sh
out=$(mktemp -d)
rev=c2f46046568b3d5fb33c130cb0636eba0def0c50
git archive "$rev" | tar -x -C "$out"
bench="$out/sim/sense-mismatch"
python3 -I "$bench/analyze_sense_mismatch.py" grade-row2e \
  "$bench/results/centred_summary_20261202T030351Z.json" \
  --run-id 20261203T191734Z --out-dir "$out" &&
cmp "$out/row2e_grade_20261203T191734Z.json" \
  "$bench/results/row2e_grade_20261203T191734Z.json"
```

## Consequences for dependent claims

| Claim or document | Affected? | Action |
| --- | --- | --- |
| Proposed spec row 2e, §4 and Q2 | Yes | Attribute sigma to the stored-'0' probe sweep and the signed margins to the fixed reference. |
| Sense-mismatch README | Yes | Count 28/30 points across 14/15 corners inside the window. The inside-window minimum is +73.6117 mV at ff/-40 C. The full-grid minimum is -49.3402 mV at fs/-40 C. Both occur at the refresh bound. |
| Row 2e verdict and cold-read target | No | All 30 points fail the proposed 161.568 mV requirement. The -40 C target and the design work in #507 and #534 still apply. |
