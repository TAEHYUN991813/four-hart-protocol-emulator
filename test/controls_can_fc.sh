#!/bin/bash
# can_gen.pe(fault confinement)와 can_dist.pe(교란기)를 sed 로 망가뜨린 사본으로 test_can_fc·test_can_dist 가 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_can_fc.sh [name-regex]   (one simulation at a time; logs in $CTRL_LOG or a temp folder)
# Line format: name @ firmware file @ sed script @ variable that selects the firmware @
# test module @ test name. A control is "caught" when the sed changed the firmware and the
# selected test fails; it "SURVIVED" when the broken copy still passes.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
PICK=${1:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t can_controls.XXXX)}; mkdir -p "$LOG"
: > "$LOG/summary.txt"
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | while IFS='@' read -r name file script var mod filter; do
# can_gen.pe fault confinement (test/test_can_fc.py)
fc_no_exception1@can_gen.pe@s/^        jz ef4                  ; exception 1.*/        jz ef3/@CAN_FC_FW@test_can_fc@test_can_fc_ack_errors
fc_tec_plus1@can_gen.pe@s/^        ldi r6, 8               ; transmitter: transmit count + 8 (rule 3)/        ldi r6, 1/@CAN_FC_FW@test_can_fc@test_can_fc_ack_errors
fc_no_suspend@can_gen.pe@s/^        addi r4, 8$/        addi r4, 0/@CAN_FC_FW@test_can_fc@test_can_fc_ack_errors
fc_passive_sends_active@can_gen.pe@s/^        jnz pfl                 ; error passive: passive error flag/        nop/@CAN_FC_FW@test_can_fc@test_can_fc_bus_off
fc_bus_off_64@can_gen.pe@s/^        ldi r0, 128$/        ldi r0, 64/@CAN_FC_FW@test_can_fc@test_can_fc_bus_off
fc_no_rule2@can_gen.pe@s/^        call cinc               ; receiver, first bit after its flag dominant.*/        nop/@CAN_FC_FW@test_can_fc@test_can_fc_receive_errors
# can_dist.pe disturber (test/test_can_dist.py)
dist_no_step@can_dist.pe@s/^        add r6, r0$/        nop/@CAN_DIST_FW@test_can_dist@test_can_dist_sample_point
dist_thr_plus1@can_dist.pe@s/^thf:    st r1, THRI/thf:    addi r1, 1\n        st r1, THRI/@CAN_DIST_FW@test_can_dist@test_can_dist_sample_point
dist_odd_long@can_dist.pe@s/^p3:     addi r6, -6 /p3:     addi r6, -5 /@CAN_DIST_FW@test_can_dist@test_can_dist_sample_point
LIST
  fw="$LOG/$name.pe"
  sed -e "$script" "$ROOT/firmware/$file" > "$fw"
  if cmp -s "$ROOT/firmware/$file" "$fw"; then echo "CONTROL $name NOT_APPLIED" | tee -a "$LOG/summary.txt"; continue; fi
  res="$LOG/$name.xml"
  ( cd "$HERE" && env "$var=$fw" timeout 7200 make -B SIM_BUILD="sim_build/ctrl_$name" \
      COCOTB_RESULTS_FILE="$res" NODUMP=1 COCOTB_TEST_MODULES="$mod" COCOTB_TEST_FILTER="$filter" \
      > "$LOG/$name.log" 2>&1 )
  rc=$?
  n=0; f=0
  [ -f "$res" ] && { n=$(( $(grep -c "<testcase" "$res") - $(grep -c "<skipped" "$res") )); f=$(grep -c "<failure" "$res"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $mod $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $mod $filter)"; fi | tee -a "$LOG/summary.txt"
done
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
