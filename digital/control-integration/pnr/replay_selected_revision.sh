#!/usr/bin/env bash
# Run every check that reads the selected gc_ctrl_top layout, on a worker with
# the artifact broker (issue #642). GitHub-hosted signoff cannot read a stored
# layout; for a stored revision this is where those checks run.
#
# Order: custody of the stored inputs, then one `layout_revision.py exec` that
# restores them into a temporary clone of HEAD and runs the --in-tree part
# there. The first failure stops the script with a nonzero exit. Commit the
# revision index, manifest and records first. With every input tracked it runs
# in the checkout and needs no broker.
#
# Needs: uv, jq, git, the sky130A PDK (PDK_ROOT, default ~/.ciel) and, for a
# stored revision, KLT_ARTIFACT_BROKER. Tool pins are those of
# .github/workflows/signoff.yml.
#
# Usage: bash digital/control-integration/pnr/replay_selected_revision.sh
set -euo pipefail
pnr=digital/control-integration/pnr

if [ "${1:-}" != --in-tree ]; then
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  scratch="$(mktemp -d)"
  trap 'rm -rf "$scratch"' EXIT
  uv venv -q "$scratch/env"
  uv pip install -q --python "$scratch/env/bin/python" klayout-tools==0.9.2
  # `klt signoff --attest` drops its own environment's bin from PATH before it
  # runs inventoried commands, so the pinned klt is linked from elsewhere.
  mkdir "$scratch/bin"
  ln -s "$scratch/env/bin/klt" "$scratch/bin/klt"
  export PATH="$scratch/bin:$PATH" PDK_ROOT="${PDK_ROOT:-$HOME/.ciel}"
  test "$(klt --version)" = "klt 0.9.2"
  python3 -I "$here/layout_revision.py" custody
  python3 -I "$here/layout_revision.py" exec -- bash "$pnr/replay_selected_revision.sh" --in-tree
  echo "Replay passed: every check ran on the selected revision."
  exit 0
fi

# From here the working directory is the root of the hash-verified tree.
step() { printf '\n== %s\n' "$*"; "$@"; }

# Require the report bindings in the tree being read. klt lvs --check
# re-hashes recorded pin-order sources but accepts reports that omit them.
step python3 -I "$pnr/layout_revision.py" check
step python3 -I "$pnr/check_pnr_report.py"
(cd "$pnr" && step klt drc --check gc_ctrl_top.drc.result.json)
step uvx --from klayout-tools==0.10.0 --with klayout==0.30.13 \
  klt lvs --check "$pnr/gc_ctrl_top.lvs.result.json"
step klt erc --check "$pnr/gc_ctrl_top.erc.result.json"
(cd "$pnr" && step uv run --no-project --isolated --with klayout==0.30.13 \
  python -I check_pdn_reachability.py)
gds_sha256="$(jq -er '.selected as $id | .revisions[] | select(.id == $id) | .inputs.gds.sha256' \
  "$pnr/gc_ctrl_top.layout-revisions.json")"
step klt signoff --attest 2 --input "$pnr/run/gc_ctrl_top.gds" \
  --inventory attest/item2.digital.json \
  --generator "python3 -I $pnr/regenerate_pnr.py --threads 2" \
  --regenerated-hash "sha256:$gds_sha256" --check attest/item2.digital.envelope.json
step klt signoff --attest 10 --inventory attest/item10.json --check attest/item10.envelope.json
# Exit 3 is a completed grade with unmet items, this block's current state.
grade="$(mktemp)"
rc=0
klt signoff --manifest block-manifest.json --format json > "$grade" || rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 3 ]; then
  echo "klt signoff failed to grade the manifest (exit $rc)" >&2
  exit 1
fi
step python3 -I "$pnr/layout_revision.py" grade "$grade"
rm -f "$grade"
