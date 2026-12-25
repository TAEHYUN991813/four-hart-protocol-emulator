#!/bin/bash
# 분수 tick 생성기(pe_tickgen.v)를 규칙 하나씩 약하게 만든 사본으로 test_tickgen 의 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_tickgen.sh [jobs] [name-regex]   (default 3 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list: name @ sed script on src/pe_tickgen.v @ test name in test_tickgen.py.
# A control is "caught" when the sed changed the file and the selected test fails; it
# "SURVIVED" when the weakened RTL still passes, and is NOT_APPLIED when the sed did nothing.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-3}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t tickgen_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name script filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  mkdir "$T/src" "$T/test"
  ln -s "$ROOT/tools" "$T/tools"
  sed -e "$script" "$ROOT/src/pe_tickgen.v" > "$T/src/pe_tickgen.v"
  if cmp -s "$ROOT/src/pe_tickgen.v" "$T/src/pe_tickgen.v"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  cp "$ROOT"/test/test_tickgen.py "$ROOT"/test/tb_tickgen.v "$ROOT"/test/Makefile.tickgen "$T/test/"
  ( cd "$T/test" && timeout 3600 make -f Makefile.tickgen -B NODUMP=1 COCOTB_TEST_FILTER="$filter" \
      > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# the fraction's carry never extends a period: the mean is N
no_carry@s/xc   <= f_c;/xc   <= 1'b0;/@test_rates
# the accumulator starts at 0: every carry one period late
acc_start_zero@s/acc  <= fon ? k : 12'd0;/acc  <= 12'd0;/@test_rates
# a period reloads one clock short
reload_short@s/cnt  <= n;/cnt  <= n - 16'd1;/@test_rates
# k = M counted as a fraction (one carry in every period)
k_equal_m@s/wire        fon   = (k != 12'd0) \&\& (k < m);/wire        fon   = (k != 12'd0) \&\& (k <= m);/@test_exhaustive_small
# the generator also counts while the hart is stopped
counts_stopped@s/if (run \&\& on) begin/if (on) begin/@test_run_restart_stop
# a stopped generator is not ready: twait.f would hang
stop_not_ready@s/assign ready = pend || !on;/assign ready = pend;/@test_run_restart_stop
# a take in the clock of a new tick drops that tick
take_drops_tick@s/pend <= tick;/pend <= 1'b0;/@test_lockstep_model
# a start keeps a pending tick
start_keeps_pend@s/^        pend <= 1'b0;$/        pend <= pend;/@test_lockstep_model
# late never set
late_never@s/if (pend) late <= 1'b1;/if (1'b0) late <= 1'b1;/@test_late_keeps_grid
LIST
