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
  done
done
# Drain-boundary regression (saturating traffic, ratified basis): the one
# outstanding request is accepted exactly DRAIN_B cycles into the drain.
# Acceptance on the final permitted edge (DRAIN_B) must PASS; one cycle short
# (DRAIN_B-1) must still report INCOMPLETE and FAIL. Only meaningful on the real
# scheduler: a mutant run is already killed by the cases above.
if [ -z "${1:-}" ]; then
  interval="$(python3 -I "$here/params.py" ratified)"
  if [ "$interval" = 5029 ]; then
    drain_b=833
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
    echo "boundary regression skipped: ratified INTERVAL=$interval != 5029"
  fi
fi
[ "$fail" = 0 ] && echo "ALL PASS" || echo "SOME FAIL"
exit "$fail"
