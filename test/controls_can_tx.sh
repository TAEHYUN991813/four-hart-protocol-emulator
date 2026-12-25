#!/bin/bash
# can_gen.pe 송신 readback·수신 ACK·bus idle 의 SOF 처리를 망가뜨린 사본·설정으로 test_can_gen·test_can_j7·test_can_b500 이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_can_tx.sh [name-regex]   (one simulation at a time; logs in $CTRL_LOG or a temp folder)
# Line format: name @ sed script on firmware/can_gen.pe (empty: the firmware as it is) @
# environment for the run (VAR=value ..., or empty) @ TB_TOP @ test module @ variable that
# selects the firmware @ test name. A control is "caught" when it changed something (the
# sed changed the copy, or an environment is given) and the selected test fails; it
# "SURVIVED" when the run still passes.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
PICK=${1:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t can_tx_controls.XXXX)}; mkdir -p "$LOG"
: > "$LOG/summary.txt"
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | while IFS='@' read -r name script envs tb mod var filter; do
# lost arbitration: the correction of the bookkeeping (bus bits, byte, CRC, stored byte, header length) skipped
tx_no_lost_undo@s/^tlf:    addi r2, -128 .*/tlf:    jmp tl2/@@tb@test_can_gen@CAN_GEN_FW@test_can_gen_arbitration
# bit error: the bit counted before its readback stays in the record (bun returns at once)
tx_no_biterr_undo@s/^bun:    cmpi r7, 5$/bun:    ret/@@tb2@test_can_j7@CAN_J7_FW@test_can_j7_sample_point
# the readback back where it was before 2026-11-18: SJW + 1 = 17 ticks before the sample point (old sweep start)
tx_old_readback@@CAN_TX_RB_EARLY=17 CAN_J7_D0=86@tb2@test_can_j7@CAN_J7_FW@test_can_j7_sample_point
# receive: the ACK at the slot start (rcd) not driven
rx_no_fast_ack@s/^        low TXD                 ; ACK until the end of the slot (ev5a)/        nop/@@tb@test_can_b500@CAN_GEN_FW@test_b500_ack_grid
# send: a node SOF in the bit before the chip's own SOF ignored (txw's jnz sof made twait: the SOF goes at the bit end anyway)
tx_blind_sof@/^txw:/,/shout/s/^        jnz sof$/        twait/@B500_PHASES=0 B500_RATES=0.0079365@tb@test_can_b500@CAN_GEN_FW@test_b500_sof_race
# bus idle: about 15 instructions between two RXD waits of idl (the request test made a call of state), as before 2026-11-18
rx_idle_gap@s/^idl:    ld r4, TXREQ$/idl:    call state/@B500_DELTAS= B500_RATES=0.0079365@tb@test_can_b500@CAN_GEN_FW@test_b500_sof_race
LIST
  fw="$LOG/$name.pe"
  sed -e "${script:-}" "$ROOT/firmware/can_gen.pe" > "$fw"
  if cmp -s "$ROOT/firmware/can_gen.pe" "$fw" && [ -z "$envs" ]; then
    echo "CONTROL $name NOT_APPLIED" | tee -a "$LOG/summary.txt"; continue
  fi
  res="$LOG/$name.xml"
  # shellcheck disable=SC2086
  ( cd "$HERE" && env "$var=$fw" $envs timeout 7200 make -B SIM_BUILD="sim_build/ctrl_$name" \
      COCOTB_RESULTS_FILE="$res" NODUMP=1 TB_TOP="$tb" COCOTB_TEST_MODULES="$mod" \
      COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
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
