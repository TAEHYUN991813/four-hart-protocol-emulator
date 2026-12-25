#!/bin/bash
# host_preset 판(12-08 05:3x): pe_demo.py 를 host_preset/(PE_PRESET 처리 복원, md5 8750af1b)에서 가져감
# 6.1 사본(57bd080c 칩, ZCU104 60158602; 이미지는 이 폴더 eth_image.json(board_57bd080c 로 다시 만듦, 원문 sha 만 다름), 보드 호스트는 board_57bd080c 의 pe_demo.py/pehost): PB 10BASE-T 송신 내부 ILA 대조 실행기(핀 구동 없음, preset 5): 수용된 b8d62230 비트를 PYNQ 로 올리고 eth_pb.pe 를 설정해 프레임 둘(순서 바꿔 두 번)과 링크 펄스를 보내며, 칩 안 uio_out[4]/[5] 를 ILA 로 잡아 ila_eth.py 로 판정하는 스크립트
# usage: PIN_GATE_KEY=board1_usbfs_s1m9u PIN_GATE_MASK='J87-6 J55-6 J87-1 J87-3 J55-4' run_eth_ila.sh <b8d62230 bit build dir>
set -u
source /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/chip_guard.sh   # 11-30: MMIO in the trap only when the PL really holds the chip bit
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh   # 11-30 single exec path: the PL load and the chip MMIO (also the write-only trap cleanup) go through it (board lock + load record)
E=$R/BOARD_STAGE_b8d62230/eth; E6=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261210/eth
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
BIT=$(cd "${1:?bit build dir}" && pwd)
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
MAP=$(basename $BIT | sed 's/^zcu104_demo_//')   # zcu_exec map name = the bit folder name
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
grep -q "board_planA_c19a351a" $BIT/built_from.txt || { echo "STOP: the bit is not built from the plan A tree"; exit 2; }
Z=${ZCU_HOST:-xilinx@<private address>}
export PIN_GATE_KEY=${PIN_GATE_KEY:?key} PIN_GATE_MASK=${PIN_GATE_MASK-}
O=$R/40_BOARD_EVIDENCE_20261119/ethtx_pb_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $E/*.py $E6/eth_image.json $O/05_scripts/
md5sum $BIT/zcu104_demo.bit $BIT/zcu104_demo.ltx $E6/eth_image.json | tee $O/03_logs/md5.txt
CHIP_ON=0
restore() { [ $CHIP_ON = 1 ] && chip_guard $Z pe_eth $BITMD5 >> $O/chip_guard.log 2>&1 && ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_eth env PE_PRESET=5 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.stop(); print('STOPPED')" >> $O/03_logs/restore.txt 2>&1
            bash $PH/idle_board.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; }
trap restore EXIT
# preset 5: the wrapper drives no J55 pad; P4/P5 (uio_out[4]/[5]) reach no pad in any preset (zcu104_demo_top.v case)
python3 $PH/contention_check.py --fw g5b_y,f446_hold --presets 5 > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
tail -1 $O/03_logs/contention.txt
bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }
timeout 120 ssh $Z "mkdir -p ~/pe_eth/pehost" && scp -q $R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $Z:pe_eth/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_eth/pehost/ || exit 4
scp -q $BIT/zcu104_demo.bit $E/eth_pb_board.py $E6/eth_image.json $Z:pe_eth/ || exit 4
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
gate() { CHIP_ON=0; bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "$1 run_eth_ila $BITMD5 $2 (G474 HOLD, preset 5)" || { echo "STOP: PIN_CHANGED or gate error $1 $2"; exit 9; }; }
load() {
  # 11-30: md5, then zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success)
  { timeout 60 ssh $Z "md5sum ~/pe_eth/zcu104_demo.bit" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_eth/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load_$1.txt 2>&1
  grep -q $BITMD5 $O/03_logs/load_$1.txt && grep -q BIT_LOADED $O/03_logs/load_$1.txt || { echo "STOP: bit not loaded ($1)"; exit 4; }
  CHIP_ON=1
}
# runs: id, cfg, mode, frame judged
for spec in "E1 0 frames arp" "E2 0 frames_rev count" "E3 1 pulses -"; do
  set -- $spec; id=$1; cfg=$2; mode=$3; fr=$4
  gate before $id
  load $id
  csv=$O/04_capture_data/${id}.csv
  ( cd $M && ILA_POS=64 timeout 400 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig uio_out "eq8'bXXXRXXXX" > $csv.vivado.log 2>&1 ) & AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
  grep -q ARMED $csv.vivado.log || { echo "STOP: ILA not armed ($id)"; kill $AP 2>/dev/null; exit 11; }
  ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_eth env PE_PRESET=5 PYTHONDONTWRITEBYTECODE=1 python3 -B eth_pb_board.py eth_image.json $cfg $mode > $O/03_logs/${id}.board.txt 2>&1
  wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $csv.vivado.log | tail -1
  CHIP_ON=0
  if [ -f $csv ]; then
    if [ $mode = pulses ]; then python3 $E/ila_eth.py $csv $M $E6/eth_image.json pulses > $O/03_logs/${id}.judge.txt 2>&1
    else python3 $E/ila_eth.py $csv $M $E6/eth_image.json frames $fr > $O/03_logs/${id}.judge.txt 2>&1; fi
  else echo "ILA_ETH NO_CAPTURE" > $O/03_logs/${id}.judge.txt; fi
  echo "== $id ($mode, cfg $cfg)"; cat $O/03_logs/${id}.board.txt | tail -4; cat $O/03_logs/${id}.judge.txt
  gate after $id
done
grep -h "ILA_ETH" $O/03_logs/E*.judge.txt | tee $O/03_logs/judge.txt
echo RUN_ETH_ILA_END $O
