#!/bin/bash
# [12-10 사본: 대기 파일 폴더를 kd240_serial_20261210/can500s 로, 핀 관문을 pin_gate_wait.sh(케이블 재열거 대기, 판정 불변)로]
# [시리얼판 2026-12-08: KD240 이더넷 제거로 ssh 대신 micro USB 콘솔(kd240_serial/kd_serial.py), kd_can.py 는 적재 전에 /tmp 로 put 하고 수신기 시작은 run 으로, can0 재설정 대기 파일은 이 폴더(HS)]
# [500k 대기 사본: 덧붙임 2, 적재 뒤 can0 재설정 대기 + 수신기 뒤 4 s][500k 사본: PREREG_6_1_can 덧붙임 500k] 6.1 CAN 송수신 실행기: 57bd080c 칩(ZCU104 60158602, preset 0 route_can, J87-5 TXD/J87-7 RXD)의 can_gen 이 4 프레임을 보내고 KD240 can0(500k, 설정 변경 없음)이 3 프레임을 보내 11-30 j87 CAN 판정과 대조함
# usage: PIN_GATE_KEY=board1_usbfs_s1m9u PIN_GATE_MASK='...' run_can_57bd080c.sh <bit build dir>
set -u
source /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/chip_guard.sh
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh; PH=$R/PMOD_HEALTH_20261125
C6=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208/can; HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset
WH=$R/07_WT/board_57bd080c/fpga/zcu104_demo/host
BIT=$(cd "${1:?bit build dir}" && pwd); BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8); MAP=$(basename $BIT | sed 's/^zcu104_demo_//')
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
Z=${ZCU_HOST:-xilinx@<private address>}
KS="python3 $R/BOARD_STAGE_PIPELINE/kd240_serial/kd_serial.py"; K="timeout 60 $KS run"; HS=$R/BOARD_STAGE_PIPELINE/kd240_serial_20261210/can500s
export PIN_GATE_KEY=${PIN_GATE_KEY:?key} PIN_GATE_MASK=${PIN_GATE_MASK-}
O=$R/40_BOARD_EVIDENCE_20261119/can_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/05_scripts
cp $0 $C6/*.py $C6/images_can_gen.json $WH/can_sp.py $WH/kd_can.py $HP/pe_demo.py $O/05_scripts/
md5sum $BIT/zcu104_demo.bit $C6/images_can_gen.json $WH/can_sp.py $WH/kd_can.py $HP/pe_demo.py | tee $O/03_logs/md5.txt
CHIP_ON=0
restore() { [ $CHIP_ON = 1 ] && chip_guard $Z pe_can $BITMD5 >> $O/chip_guard.log 2>&1 && ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_can python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.route_can(False); c.stop(); print('STOPPED')" >> $O/03_logs/restore.txt 2>&1
            bash $PH/idle_board.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; }
trap restore EXIT
python3 $PH/contention_check.py --fw g5b_y,f446_hold --presets 0 > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
tail -1 $O/03_logs/contention.txt
bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }
# KD240 before: 500k (11-30 j87: 496031, sample-point 0.714), ERROR-ACTIVE, counters 0 (read only; no ip link set)
timeout 60 $KS put $WH/kd_can.py /tmp/kds_kd_can.py > $O/03_logs/kd240_put.txt 2>&1 || { echo "STOP: kd_can.py put over serial"; exit 7; }; grep -q "$(md5sum < $WH/kd_can.py | cut -c1-32)" $O/03_logs/kd240_put.txt || { echo "STOP: kd_can.py md5 on KD240"; exit 7; }
$K 'ip -details -statistics link show can0' > $O/03_logs/kd240_can0_preload.txt 2>&1; grep -o "can state.*" $O/03_logs/kd240_can0_preload.txt   # record only (addendum 2)
timeout 120 ssh $Z "mkdir -p ~/pe_can/pehost" && scp -q $HP/pe_demo.py $WH/can_sp.py $C6/images_can_gen.json $Z:pe_can/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_can/pehost/ || exit 4
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "before run_can $BITMD5 (G474 HOLD, preset 0 route_can)" || { echo "STOP: pin gate before"; exit 9; }
{ timeout 60 ssh $Z "md5sum ~/pe_can/images_can_gen.json" && scp -q $BIT/zcu104_demo.bit $Z:pe_can/ && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_can/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || { echo "STOP: bit not loaded"; tail -2 $O/03_logs/load.txt; exit 4; }
CHIP_ON=1
# addendum 2: as 11-30, can0 is set again after the bit load (director: restart, REC 0), then the check
rm -f $HS/CAN0_OK; date '+%F %T' > $HS/READY_FOR_CAN0; echo "READY_FOR_CAN0 $(date +%T): waiting for $HS/CAN0_OK (director restarts can0 500k)"
for i in $(seq 1 600); do [ -f $HS/CAN0_OK ] && break; timeout 1 tail -f /dev/null; done
rm -f $HS/READY_FOR_CAN0; [ -f $HS/CAN0_OK ] || { echo "STOP: no CAN0_OK in 10 min"; exit 7; }; echo "CAN0_OK $(date +%T): $(cat $HS/CAN0_OK)"
$K 'ip -details -statistics link show can0' > $O/03_logs/kd240_can0_before.txt 2>&1 || { echo "STOP: KD240 read failed"; exit 7; }
grep -qE "bitrate (500000|496031) " $O/03_logs/kd240_can0_before.txt && grep -q "ERROR-ACTIVE" $O/03_logs/kd240_can0_before.txt || { echo "STOP: KD240 can0 not 500k ERROR-ACTIVE: $(grep -o 'can state.*' $O/03_logs/kd240_can0_before.txt)"; exit 7; }
grep -o "can state.*" $O/03_logs/kd240_can0_before.txt
# KD240: 24 s listener, sends 0x123, 0x18FF1234, 0x7FF at 10, 11, 12 s (11-30 j87 CAN plan); script through stdin, no file left
( $KS run 'python3 /tmp/kds_kd_can.py 24 10:123:1122334455667788 11:18FF1234:A1A2A3A4 12:7FF:55' --timeout 50 > $O/03_logs/kd240_kd_can_500.log 2>&1 ) & KP=$!
timeout 4 tail -f /dev/null   # addendum 2: 11-30 board1_j87_usb.sh 65 (listener up before the chip sends)
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_can env PE_PRESET=0 PYTHONDONTWRITEBYTECODE=1 python3 -B can_sp.py images_can_gen.json 20 500 100:0123456789ABCDEF 10000001:0123456789ABCDEE 102:0123456789ABCDED 10000003:0123456789ABCDEC > $O/03_logs/board_can.txt 2>&1
wait $KP
$K 'ip -details -statistics link show can0' > $O/03_logs/kd240_can0_after.txt 2>&1
CHIP_ON=1; restore; trap - EXIT; CHIP_ON=0
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "after run_can $BITMD5 (G474 HOLD, preset 0 route_can)" || echo "PIN_GATE_AFTER changed: see gate.log"
python3 $C6/judge_can.py $O/03_logs | tee $O/03_logs/judge.txt
echo RUN_CAN_END $O
