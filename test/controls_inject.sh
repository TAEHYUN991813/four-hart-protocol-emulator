#!/bin/bash
# 오류 주입 펌웨어(inject_*.pe)를 sed 로 망가뜨린 사본을 임시 폴더에 만들고 test_inject 의 겨냥한 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_inject.sh [jobs] [name-regex]   (default 1 job, all controls; logs in $CTRL_LOG or a temp folder)
# One line per control: name @ firmware file @ sed script @ variable @ test name.
# A control is "caught" when the sed changed the file and the selected test fails; it
# "SURVIVED" when the broken firmware still passes, "NOT_APPLIED" when the sed did nothing.
# Each run uses its own build folder, so jobs > 1 may run side by side.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-1}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t inj_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script var filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  sed -e "$script" "$ROOT/firmware/$file" > "$T/$file"
  if cmp -s "$ROOT/firmware/$file" "$T/$file"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  local B="sim_build/ctl_$name" X="$T/results.xml"
  ( cd "$ROOT/test" && env "$var=$T/$file" timeout 3600 make -B SIM_BUILD="$B" COCOTB_RESULTS_FILE="$X" \
      NODUMP=1 COCOTB_TEST_MODULES=test_inject COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local n=0 f=0
  [ -f "$X" ] && { n=$(( $(grep -c "<testcase" "$X") - $(grep -c "<skipped" "$X") )); f=$(grep -c "<failure" "$X"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# The table is ignored: plan returns before it copies any entry
uart_table_ignored@inject_uart.pe@s/^plan:   ldi r1, PT/plan:   ret/@INJ_UART_FW@test_uart_table
# FLIP hits the next bit up: VAL shifted left once before the XOR
uart_flip_wrong_bit@inject_uart.pe@s/^        xor r3, r4              ; wrong byte on the line/        shl r4\n        xor r3, r4/@INJ_UART_FW@test_uart_table
# The count is never used up: CNT - 0 written back
i2c_count_kept@inject_i2c.pe@s/^        addi r3, -1/        addi r3, 0/@INJ_I2C_FW@test_i2c_positions
# The plan of byte K + 1 is taken for byte K: every error one byte early
spi_byte_early@inject_spi.pe@s/^take:   ld r1, K/take:   ld r1, K\n        addi r1, 1/@INJ_SPI_FW@test_spi_table
# The glitch one tick wider: 40 ns becomes 80 ns, above the target's 50 ns filter
i2c_glitch_wider@inject_i2c.pe@s/^ig1:    low SCL/ig1:    low SCL\n        nop/@INJ_I2C_FW@test_i2c_clock
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
