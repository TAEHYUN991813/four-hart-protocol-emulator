#!/bin/bash
# MBIST(pe_mbist.v 제어기, pe_mbist_col.v collar)에서 알고리즘 단계나 규칙 하나를 뺀 사본으로 test_mbist 의 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_mbist.sh [jobs] [name-regex]   (default 3 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list: name @ files @ sed script @ test name in test_mbist.py @ model (pdk or fault).
# files: m = src/pe_mbist.v (controller), c = src/pe_mbist_col.v (collar), b = both, for a
# step of the sequencer that the controller and the collars both step.
# A control is "caught" when the sed changed every file named and the selected test fails;
# it "SURVIVED" when the weakened RTL still passes, and is NOT_APPLIED when the sed left a
# named file unchanged.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-3}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t mbist_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name files script filter model <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  mkdir "$T/src" "$T/test"
  ln -s "$ROOT/tools" "$T/tools"; ln -s "$ROOT/macro" "$T/macro"
  cp "$ROOT/src/pe_mbist.v" "$ROOT/src/pe_mbist_col.v" "$T/src/"
  local f
  for f in $(case $files in m) echo pe_mbist.v ;; c) echo pe_mbist_col.v ;; *) echo pe_mbist.v pe_mbist_col.v ;; esac); do
    sed -e "$script" "$ROOT/src/$f" > "$T/src/$f"
    if cmp -s "$ROOT/src/$f" "$T/src/$f"; then echo "CONTROL $name NOT_APPLIED ($f)"; return; fi
  done
  cp "$ROOT"/test/test_mbist.py "$ROOT"/test/tb_mbist.v "$ROOT"/test/Makefile.mbist "$ROOT"/test/sram_fault_bm_bist.v "$T/test/"
  ( cd "$T/test" && timeout 3600 make -f Makefile.mbist -B NODUMP=1 MODEL="$model" COCOTB_TEST_FILTER="$filter" \
      > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter, $model)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter, $model)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# March C- without its down order: elements 3 and 4 run up like the others
no_down@b@s/wire       down   = (el == 3'd3) || (el == 3'd4);/wire       down   = 1'b0;/;s/wire       ndown  = (el == 3'd2) || (el == 3'd3);/wire       ndown  = 1'b0;/@test_step_down_order@fault
# the last element up(r0) left out: the run ends after element 4
no_final_read@b@s/wire       laste  = (el == 3'd5);/wire       laste  = (el == 3'd4);/@test_step_final_read@fault
# March SS with one read before the write: r y, w y, r y, w ~y
ss_single_read@b@s/(alg ? (op == 3'd2 || op == 3'd4) : (op == 3'd1))/(alg ? (op == 3'd1 || op == 3'd3) : (op == 3'd1))/;s/(y ^ (alg ? (op == 3'd4) : (op == 3'd1)))/(y ^ (alg ? (op == 3'd3) : (op == 3'd1)))/;s/wire       lastop = !mid || (alg ? (op == 3'd4) : (op == 3'd1));/wire       lastop = !mid || (alg ? (op == 3'd3) : (op == 3'd1));/@test_step_double_read@fault
# five runs of the solid background instead of five backgrounds
one_background@c@s/assign bist_din  = pattern(o_bg)/assign bist_din  = pattern(3'd0)/;s/(dout ^ pattern(c_bg)/(dout ^ pattern(3'd0)/@test_step_backgrounds@fault
# every macro tested as 512 words (the controller's run and the collar's address range)
big_ignored@b@s/big <= BIG\[cfg\[2:0\]\];/big <= 1'b0;/;s/wire \[9:0\] amax   = BIG ? 10'd1023 : 10'd511;/wire [9:0] amax   = 10'd511;/@test_step_upper_half@fault
# no comparison: every read passes
no_compare@m@s/wire        bad   = c_rd \&\& (syn != 16'd0);/wire        bad   = 1'b0;/@test_fault_table@fault
# the functional port is not held around A_BIST_EN changes
no_func_hold@m@s/func_hold\[cfg\[2:0\]\] <= 1'b1;/func_hold[cfg[2:0]] <= 1'b0;/@test_pdk_pass_all@pdk
# no idle clock after A_BIST_EN rises: the first operation at the next edge
no_enter_clock@m@s/st <= S_ENTER;/st <= S_RUN;/@test_pdk_pass_all@pdk
# the read compared with the operation of the current clock instead of the previous one
compare_stage@c@s/(dout ^ pattern(c_bg) ^ {16{y}})/(dout ^ pattern(c_bg) ^ {16{x_now}})/@test_pdk_pass_all@pdk
LIST
