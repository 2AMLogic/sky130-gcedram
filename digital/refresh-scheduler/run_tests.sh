#!/usr/bin/env bash
# Runs scenarios (a) idle (b) saturating (c) seeded random with iverilog.
# usage: run_tests.sh [src.v]   (src override is used by run_mutation.sh)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="${1:-$here/refresh_sched.v}"
build="$(mktemp -d)"; trap 'rm -rf "$build"' EXIT
fail=0
for basis in ratified extracted; do
  interval="$(python3 -I "$here/params.py" "$basis")"
  for sc in 0 1 2; do
    iverilog -g2012 -o "$build/t.vvp" -P tb_refresh_sched.INTERVAL="$interval" \
      -P tb_refresh_sched.SCENARIO="$sc" "$src" "$here/tb_refresh_sched.v"
    out="$(vvp "$build/t.vvp")"
    echo "[$basis] $(echo "$out" | grep -E 'RESULT|VIOLATION|LIVENESS|INCOMPLETE' | head -3)"
    echo "$out" | grep -q 'TB_RESULT: PASS' || fail=1
    # Row 3b quotes the saturating example at both intervals. Any change,
    # including a shorter wait, calls for refreshing that measurement.
    if [[ -z "${1:-}" && "$sc" = 1 ]] && ! grep -Eq '^RESULT .* max_stall=1153 ' <<<"$out"; then
      echo "[$basis] row 3b example changed: expected max_stall=1153 cycles in scenario 1"
      fail=1
    fi
  done
done
# Drain-boundary regression (saturating traffic, ratified basis): the one
# outstanding request is accepted exactly DRAIN_B cycles into the drain.
# Acceptance on the final permitted edge (DRAIN_B) must PASS; one cycle short
# (DRAIN_B-1) must still report INCOMPLETE and FAIL. Only meaningful on the real
# scheduler: a mutant run is already killed by the cases above. The boundary is
# stated at one ratified INTERVAL only; at any other interval it FAILS rather
# than skipping, because the accept edge moves with the interval (#551).
if [ -z "${1:-}" ]; then
  interval="$(python3 -I "$here/params.py" ratified)"
  # If the CSV-derived ratified interval moves, check the RTL and bench
  # INTERVAL defaults and remeasure the drain boundary before updating this pair.
  expected_interval=5029
  drain_b=833
  if [ "$interval" = "$expected_interval" ]; then
    for dc in $drain_b $((drain_b - 1)); do
      iverilog -g2012 -o "$build/t.vvp" -P tb_refresh_sched.INTERVAL="$interval" \
        -P tb_refresh_sched.SCENARIO=1 -P tb_refresh_sched.DRAIN_CYCLES="$dc" \
        "$src" "$here/tb_refresh_sched.v"
      out="$(vvp "$build/t.vvp")"
      echo "[drain-boundary DC=$dc] $(echo "$out" | grep -E 'RESULT|INCOMPLETE' | head -2)"
      if [ "$dc" = "$drain_b" ]; then
        echo "$out" | grep -q 'TB_RESULT: PASS' || { echo "boundary: accept on last edge must PASS"; fail=1; }
      else
        echo "$out" | grep -q 'INCOMPLETE' && echo "$out" | grep -q 'TB_RESULT: FAIL' || { echo "boundary: late accept must be INCOMPLETE"; fail=1; }
      fi
    done
  else
    echo "boundary regression FAILED: ratified INTERVAL=$interval cycles, expected $expected_interval cycles"
    echo "  the drain boundary (DRAIN_CYCLES=$drain_b) is stated only at $expected_interval cycles; the accept edge"
    echo "  moves with the interval. To re-establish it: run SCENARIO=1 at the new interval with the default"
    echo "  drain, take drain= from its RESULT line as the new drain_b, and confirm drain_b PASSes while"
    echo "  drain_b-1 reports INCOMPLETE. Until then the row-3b drain boundary is unverified."
    fail=1
  fi
fi
[ "$fail" = 0 ] && echo "ALL PASS" || echo "SOME FAIL"
exit "$fail"
