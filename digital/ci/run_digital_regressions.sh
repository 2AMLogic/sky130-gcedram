#!/usr/bin/env bash
# Behavioral regression driver used by CI (and runnable locally).
# Runs every suite even after a failure so all logs exist; exits non-zero if
# any suite failed. Suites use isolated mktemp build directories, so up to
# min(nproc, 4) suites run concurrently (override with DIGITAL_JOBS=N).
# usage: run_digital_regressions.sh LOGDIR
set -uo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
logs="${1:?usage: run_digital_regressions.sh LOGDIR}"
mkdir -p "$logs"
: > "$logs/summary.txt"
{ iverilog -V | head -1; vvp -V | head -1; python3 --version; } 2>&1 | tee "$logs/versions.txt"

detect_cpus() {
  if command -v nproc >/dev/null 2>&1; then
    nproc
  elif command -v sysctl >/dev/null 2>&1; then
    sysctl -n hw.ncpu
  else
    echo 1
  fi
}

jobs="${DIGITAL_JOBS:-$(detect_cpus)}"
if ! [[ "$jobs" =~ ^[1-9][0-9]*$ ]]; then
  jobs=1
fi
if [ -z "${DIGITAL_JOBS:-}" ] && [ "$jobs" -gt 4 ]; then
  jobs=4
fi
echo "parallel jobs: $jobs"

meta="$(mktemp -d)"
trap 'rm -rf "$meta"' EXIT

# Canonical reporting order (preserved in stdout groups and summary.txt).
order=(
  refresh-scheduler-tests
  refresh-scheduler-mutation
  spi-control-tests
  spi-control-mutation
  phase-control-tests
  phase-control-mutation
  control-integration
  sched-phase-integration-tests
  sched-phase-integration-mutation
  sched-phase-coupled-tests
  sched-phase-coupled-mutation
  spi-sched-phase-tests
  spi-sched-phase-mutation
  spi-crossing-tests
)

# Longest-first schedule so slow suites start immediately on dedicated cores.
# Every suite creates its own mktemp -d build/tmp tree (verified per script),
# so all 14 suites are independent.
schedule=(
  "control-integration|$root/digital/control-integration/run_tests.sh"
  "spi-sched-phase-tests|$root/digital/spi-sched-phase-integration/run_tests.sh"
  "spi-sched-phase-mutation|$root/digital/spi-sched-phase-integration/run_mutation.sh"
  "refresh-scheduler-mutation|$root/digital/refresh-scheduler/run_mutation.sh"
  "sched-phase-coupled-tests|$root/digital/sched-phase-integration/run_coupled.sh"
  "sched-phase-coupled-mutation|$root/digital/sched-phase-integration/run_coupled_mutation.sh"
  "refresh-scheduler-tests|$root/digital/refresh-scheduler/run_tests.sh"
  "spi-control-mutation|$root/digital/spi-control/run_mutation.sh"
  "sched-phase-integration-tests|$root/digital/sched-phase-integration/run_tests.sh"
  "phase-control-mutation|$root/digital/phase-control/run_mutation.sh"
  "sched-phase-integration-mutation|$root/digital/sched-phase-integration/run_mutation.sh"
  "spi-crossing-tests|$root/digital/spi-crossing/run_tests.sh"
  "spi-control-tests|$root/digital/spi-control/run_tests.sh"
  "phase-control-tests|$root/digital/phase-control/run_tests.sh"
)

run_suite() {  # name, script
  local name="$1" script="$2"
  local t0=$SECONDS rc=0
  "$script" > "$logs/$name.log" 2>&1 || rc=$?
  printf '%s\n' "$rc" > "$meta/$name.rc"
  printf '%s\n' "$((SECONDS - t0))" > "$meta/$name.dur"
}

use_wait_n=0
if [ "${BASH_VERSINFO[0]:-0}" -gt 4 ] || { [ "${BASH_VERSINFO[0]:-0}" -eq 4 ] && [ "${BASH_VERSINFO[1]:-0}" -ge 3 ]; }; then
  use_wait_n=1
fi

active=0
pids=()
for entry in "${schedule[@]}"; do
  IFS='|' read -r name script <<< "$entry"
  if [ "$jobs" -le 1 ]; then
    run_suite "$name" "$script"
  else
    while [ "$active" -ge "$jobs" ]; do
      if [ "$use_wait_n" -eq 1 ]; then
        wait -n || true
        active=$((active - 1))
      else
        wait "${pids[0]}" || true
        pids=("${pids[@]:1}")
        active=$((active - 1))
      fi
    done
    run_suite "$name" "$script" &
    pids+=("$!")
    active=$((active + 1))
  fi
done
wait || true

fail=0
for name in "${order[@]}"; do
  rc="$(cat "$meta/$name.rc" 2>/dev/null || echo 1)"
  dur="$(cat "$meta/$name.dur" 2>/dev/null || echo 0)"
  echo "::group::$name"
  cat "$logs/$name.log"
  echo "$name: exit=$rc duration=${dur}s" | tee -a "$logs/summary.txt"
  echo "::endgroup::"
  [ "$rc" -eq 0 ] || fail=1
done
echo "overall: $([ $fail -eq 0 ] && echo PASS || echo FAIL)" | tee -a "$logs/summary.txt"
exit $fail
