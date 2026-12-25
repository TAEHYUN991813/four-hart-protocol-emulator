#!/bin/bash
# can_gen.pe 의 fault confinement·bit monitoring 을 sed 로 망가뜨린 사본을 칩 A 에 올려 두 칩 시험 test_can_j7 이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_can_j7.sh [name-regex]   (one simulation at a time; logs in $CTRL_LOG or a temp folder)
# Line format: name @ sed script on firmware/can_gen.pe @ test name. The copy is chip A's
# firmware (CAN_J7_FW) on the two-chip bench (TB_TOP=tb2); chip B runs can_dist.pe as it is.
# A control is "caught" when the sed changed the firmware and the selected test fails; it
# "SURVIVED" when the broken copy still passes.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
PICK=${1:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t can_j7_controls.XXXX)}; mkdir -p "$LOG"
: > "$LOG/summary.txt"
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | while IFS='@' read -r name script filter; do
# rule 3: a transmit error adds 1 instead of 8
j7_tec_plus1@s/^        ldi r6, 8               ; transmitter: transmit count + 8 (rule 3)/        ldi r6, 1/@test_can_j7_tec
# rule 7: a frame sent and acknowledged leaves the transmit count as it is
j7_no_rule7@/(rule 7)$/,/st r5, TECL/s/^        addi r5, -1$/        addi r5, 0/@test_can_j7_tec
# rule 12: bus off ends after 64 sequences of 11 recessive bits instead of 128
j7_bus_off_64@s/^        ldi r0, 128$/        ldi r0, 64/@test_can_j7_tec
# bit monitoring: a difference read back after the arbitration field is taken as good (the
# jc tbe of the readback tails trD and trSD made nop)
j7_no_bit_error@s/^        jc tbe$/        nop/@test_can_j7_sample_point
LIST
  fw="$LOG/$name.pe"
  sed -e "$script" "$ROOT/firmware/can_gen.pe" > "$fw"
  if cmp -s "$ROOT/firmware/can_gen.pe" "$fw"; then echo "CONTROL $name NOT_APPLIED" | tee -a "$LOG/summary.txt"; continue; fi
  res="$LOG/$name.xml"
  ( cd "$HERE" && env "CAN_J7_FW=$fw" timeout 7200 make -B SIM_BUILD="sim_build/ctrl_$name" \
      COCOTB_RESULTS_FILE="$res" NODUMP=1 TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7 \
      COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  rc=$?
  n=0; f=0
  [ -f "$res" ] && { n=$(( $(grep -c "<testcase" "$res") - $(grep -c "<skipped" "$res") )); f=$(grep -c "<failure" "$res"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi | tee -a "$LOG/summary.txt"
done
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
