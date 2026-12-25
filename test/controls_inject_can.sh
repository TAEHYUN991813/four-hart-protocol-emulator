#!/bin/bash
# CAN 결함 주입 펌웨어(inject_can.pe)를 sed 로 망가뜨린 사본을 임시 폴더에 만들고 test_inject_can 의 겨냥한 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_inject_can.sh [jobs] [name-regex]   (default 1 job, all controls; logs in $CTRL_LOG or a temp folder)
# One line per control: name @ firmware file @ sed script @ variable @ test name.
# A control is "caught" when the sed changed the file and the selected test fails; it
# "SURVIVED" when the broken firmware still passes, "NOT_APPLIED" when the sed did nothing.
# Each run uses its own build folder, so jobs > 1 may run side by side.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-1}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t injcan_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script var filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  sed -e "$script" "$ROOT/firmware/$file" > "$T/$file"
  if cmp -s "$ROOT/firmware/$file" "$T/$file"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  local B="sim_build/ctl_$name" X="$T/results.xml"
  ( cd "$ROOT/test" && env "$var=$T/$file" timeout 3600 make -B SIM_BUILD="$B" COCOTB_RESULTS_FILE="$X" \
      NODUMP=1 COCOTB_TEST_MODULES=test_inject_can COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local n=0 f=0
  [ -f "$X" ] && { n=$(( $(grep -c "<testcase" "$X") - $(grep -c "<skipped" "$X") )); f=$(grep -c "<failure" "$X"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# FLIP never inverts the bit: the receiver finds no CRC error
can_flip_ignored@inject_can.pe@s/^        xor r5, r4$/        nop/@INJ_CAN_FW@test_inject_can_matrix
# STUFF sends the right stuff bit: no six equal bits
can_stuff_right@inject_can.pe@s/^        xor r5, r7              ; STUFF: the sixth equal bit/        nop/@INJ_CAN_FW@test_inject_can_matrix
# FORM one tail bit late: VAL 1..8 lands on tail bit 3..10
can_form_late@inject_can.pe@s/^        addi r6, 1              ; VAL 1..8 -> tail bit 2..9/        addi r6, 2/@INJ_CAN_FW@test_inject_can_matrix
# The readback is ignored: the chip sends on over the receiver's error flag
can_no_abort@inject_can.pe@s/^        jnz ab                  ; sent recessive, read dominant/        jnz nx/@INJ_CAN_FW@test_inject_can_matrix
# EFLAG one dominant bit short
can_eflag_short@inject_can.pe@s/^efl:    ld r6, EFL              ; EFLAG: VAL dominant bits instead of bit POS/efl:    ld r6, EFL\n        addi r6, -1/@INJ_CAN_FW@test_inject_can_passive
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
