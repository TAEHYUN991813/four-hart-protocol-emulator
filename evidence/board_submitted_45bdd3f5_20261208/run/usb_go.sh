#!/bin/bash
# 사용자가 칩 USB-A 케이블을 1-3 허브 3 번 포트에 꽂은 뒤, 안 A 비트(45bdd3f5)로 USB_PB host_preset 판을 아침 사전 기록과 같은 설정(B4E_MODE=pb B4E_REP=3 B4E_SECS=20)으로 돌리는 실행기
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; F=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; cd $F
BIT=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
echo "$(date +%T) USB_PB_HP START" >> steps.log
B4E_MODE=pb B4E_REP=3 B4E_SECS=20 bash b4e/run_b4e_57bd080c_hp.sh $BIT > b4e/usb_pb_hp.out 2>&1; rc=$?
echo "$(date +%T) USB_PB_HP END rc $rc $(grep -E '^B4E_JUDGE|^STOP' b4e/usb_pb_hp.out | tail -1)" | tee -a steps.log; exit $rc
