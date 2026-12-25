#!/bin/bash
# 6.1 안 A 재측정 뒤 단계: CAN 500k 송수신(지휘 can0 500k 재설정 대기)과 CAN 결함 주입(지휘 can0 250k 설정 대기)을 돌리고 아침 결과와 다르면 멈추는 순서 실행기
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; F=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; cd $F
E=$R/40_BOARD_EVIDENCE_20261119
BIT=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
rm -f link2.stop; bash linkwatch.sh link2.txt link2.stop & LW=$!
fin() { touch link2.stop; wait $LW; echo "$(date +%T) SEQ_B_END $1" | tee -a steps.log; exit $2; }
echo "$(date +%T) CAN500W START" >> steps.log
bash can/run_can_57bd080c_500w.sh $BIT > can/can500w.out 2>&1; rc=$?; echo "$(date +%T) CAN500W END rc $rc" >> steps.log
grep -q LOST link2.txt && fin "LINK_LOST in CAN500W" 2
grep -q "^CAN_JUDGE AGREES (A: 11-30 j87 CAN; RESULT 01:3 81:4; TEC 0 bus-off 0 REC 0 STATE 0 OVR 0; KD240 RX 4 TX 3)" can/can500w.out && grep -q "^B(reference, chip TX only): AGREES" can/can500w.out && [ $rc = 0 ] || fin "DIFFERS CAN500W rc $rc: $(grep -E 'CAN_JUDGE|STOP' can/can500w.out | tail -2 | tr '\n' ' ')" 5
echo "SAME CAN500W CAN_JUDGE AGREES" >> steps.log
rm -f caninj/CANINJ_OK; date '+%F %T' > caninj/READY_FOR_CANINJ; echo "$(date +%T) READY_FOR_CANINJ (waiting for caninj/CANINJ_OK, can0 250k sp 0.800 restart-ms 100 ERROR-ACTIVE rx 0)" | tee -a steps.log
for i in $(seq 1 900); do [ -f caninj/CANINJ_OK ] && break; timeout 1 tail -f /dev/null; done
rm -f caninj/READY_FOR_CANINJ; [ -f caninj/CANINJ_OK ] || fin "NO CANINJ_OK in 15 min" 7
echo "$(date +%T) CANINJ_OK: $(cat caninj/CANINJ_OK)" >> steps.log
O=$E/caninj_45bdd3f5_$(date +%Y%m%d_%H%M); echo "$(date +%T) CANINJ START $O" >> steps.log
bash caninj/run_can_inject_57bd080c.sh $O > caninj/caninj.out 2>&1; rc=$?; echo "$(date +%T) CANINJ END rc $rc" >> steps.log
grep -q LOST link2.txt && fin "LINK_LOST in CANINJ" 2
grep -q "^CANINJ AGREES (0 of 28 steps differ)" caninj/caninj.out && [ $rc = 0 ] || fin "DIFFERS CANINJ rc $rc: $(grep -E 'CANINJ|STOP' caninj/caninj.out | tail -2 | tr '\n' ' ')" 5
echo "SAME CANINJ AGREES 0/28" >> steps.log
fin ALL_SAME 0
