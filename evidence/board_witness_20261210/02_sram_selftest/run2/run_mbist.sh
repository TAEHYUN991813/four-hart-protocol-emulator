#!/bin/bash
# 6.1: 57bd080c 칩 비트(ZCU104 60158602, src tree 81e338d8 = daf85266)에서 칩 SRAM 자가시험(pe_demo.py mbist: 매크로 5 개 x March C-/SS)과 bring-up(pe_demo.py bringup)을 돌리는 실행기(PYNQ 적재, chip_guard 뒤에만 MMIO)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; PH=$R/PMOD_HEALTH_20261125; G=$R/REGRESS_b1pb_20261126
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh   # 11-30 single exec path: the PL load and the chip MMIO go through it (board lock + load record)
BIT=$(cd "${1:?bit dir}" && pwd); BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
MAP=$(basename $BIT | sed 's/^zcu104_demo_//')   # zcu_exec map name = the bit folder name
H=$R/07_WT/board_57bd080c/fpga/zcu104_demo/host
Z=${ZCU_HOST:-xilinx@<private address>}
export PIN_GATE_KEY=${PIN_GATE_KEY:?key} PIN_GATE_MASK=${PIN_GATE_MASK-}
O=$R/40_BOARD_EVIDENCE_20261119/mbist_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O
cp $0 $O/; md5sum $BIT/zcu104_demo.bit $H/pe_demo.py | tee $O/md5.txt
trap 'bash $PH/idle_board.sh > $O/restore.txt 2>&1; tail -1 $O/restore.txt' EXIT
bash $G/g474_state.sh hold | tail -1
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "before run_mbist $BITMD5" || { echo "STOP: pin gate before"; exit 9; }
timeout 60 ssh $Z "mkdir -p ~/pe_mbist/pehost" && scp -q $BIT/zcu104_demo.bit $H/pe_demo.py $Z:pe_mbist/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_mbist/pehost/ || exit 4
# 11-30: md5, then zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success)
{ timeout 60 ssh $Z "md5sum ~/pe_mbist/zcu104_demo.bit | cut -c1-8" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_mbist/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/load.txt 2>&1
grep -q $BITMD5 $O/load.txt && grep -q BIT_LOADED $O/load.txt || { echo "STOP: bit not loaded"; exit 4; }
for cmd in mbist bringup; do
  chip_guard $Z pe_mbist $BITMD5 | tee -a $O/chip_guard.log | grep -q CHIP_GUARD_OK || { echo "STOP: chip_guard refused before $cmd"; exit 7; }
  ZCU_HOST=$Z ZE_TIMEOUT=300 bash $ZE mmio pe_mbist env PYTHONDONTWRITEBYTECODE=1 python3 -B pe_demo.py $cmd > $O/$cmd.txt 2>&1; echo "$cmd rc $?: $(grep -E '^RESULT|PASS|FAIL' $O/$cmd.txt | tail -1)"
done
bash $PH/idle_board.sh > $O/restore.txt 2>&1; tail -1 $O/restore.txt; trap - EXIT
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "after run_mbist $BITMD5" || echo "PIN_GATE_AFTER changed"
echo RUN_MBIST_END $O
