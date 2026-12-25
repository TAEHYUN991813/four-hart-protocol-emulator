#!/bin/bash
# 6.1 비트 수용 관문(57bd080c 칩 트리의 pe_demo.py, pehost 를 올리는 사본): 새로 빌드한 보드 비트를 PS 로 적재해 accept_probe.py(AXI ID, STATUS, 데이터·프로그램 메모리 되읽기, nop nop halt 정지)와 ILA 허브 보임을 확인하고, 통과하면 빌드 폴더에 BIT_ACCEPTED_<md5> 를 남기는 스크립트(칩은 아무 핀도 몰지 않음)
# usage: accept_bit.sh <build dir>     (director runs it after build_stage.sh; board tests check BIT_ACCEPTED_<md5> first)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
P=$R/BOARD_STAGE_PIPELINE
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh   # 11-30 single exec path: the PL load and the chip MMIO go through it (board lock + load record)
PH=$R/PMOD_HEALTH_20261125
M=$R/MORNING_RETEST_20261126
Z=${ZCU_HOST:-xilinx@<private address>}
D=$(realpath -e "${1:?build dir}") || { echo "STOP: no build dir $1"; exit 2; }   # absolute: line 27 cd $M then reads $D/zcu104_demo.ltx (11-27 relative path broke ILA twice)
m=$(md5sum < $D/zcu104_demo.bit | cut -c1-8)
MAP=$(basename $D | sed 's/^zcu104_demo_//')   # zcu_exec map name = the bit folder name
_BENCH_K=${PIN_GATE_KEY:-}; _BENCH_M=${PIN_GATE_MASK-__unset__}   # 11-30 director: the bench key and mask by default, a caller's value wins
source /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/bench_state.env
export PIN_GATE_KEY=${_BENCH_K:-$PIN_GATE_KEY}
[ "$_BENCH_M" = __unset__ ] || PIN_GATE_MASK=$_BENCH_M; export PIN_GATE_MASK
O=$R/40_BOARD_EVIDENCE_20261119/accept_${m}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/05_scripts
cp $0 $P/accept_probe.py $O/05_scripts/; md5sum $R/07_WT/board_57bd080c/fpga/zcu104_demo/host/pe_demo.py > $O/05_scripts/host_md5.txt
rm -f $D/BIT_ACCEPTED_* $D/BIT_REJECTED_*
trap 'bash $PH/idle_board.sh > $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt' EXIT
python3 $PH/contention_check.py --fw f446_hold --presets 0 > $O/03_logs/contention.txt 2>&1 || { echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "before accept_bit $m (G474 HOLD, PB5 z)" || { echo "STOP: pin gate before"; exit 9; }
timeout 120 ssh $Z "mkdir -p ~/pe_accept/pehost" && scp -q $R/07_WT/board_57bd080c/fpga/zcu104_demo/host/pe_demo.py $Z:pe_accept/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_accept/pehost/ || exit 4
scp -q $D/zcu104_demo.bit $P/accept_probe.py $Z:pe_accept/ || exit 4
# 11-30: md5 (8 hex at the line start, as before), zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success), then the probe through zcu_exec mmio
{ timeout 60 ssh $Z "md5sum ~/pe_accept/zcu104_demo.bit | cut -c1-8" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_accept/zcu104_demo.bit chip $MAP && echo BIT_LOADED && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE mmio pe_accept env PYTHONDONTWRITEBYTECODE=1 python3 -B accept_probe.py; } > $O/03_logs/probe.txt 2>&1
cat $O/03_logs/probe.txt | tail -3
grep -q "^$m" $O/03_logs/probe.txt && grep -q BIT_LOADED $O/03_logs/probe.txt || { echo "STOP: bit $m not loaded"; exit 4; }
# ILA hub: the debug core must answer over JTAG (the bad placement 3f4ad474 showed no ILA)
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
( cd $M && timeout 300 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $D/zcu104_demo.ltx $O/03_logs/ila_unused.csv list > $O/03_logs/ila.txt 2>&1 )   # the debug hub must answer (ZCU_CABLE pattern as ila_cap2)
ila=$(grep -c "^PROBE " $O/03_logs/ila.txt); grep -q ILA_LIST_DONE $O/03_logs/ila.txt || ila=0; echo "ILA probes seen: $ila"
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "after accept_bit $m (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log"
if grep -q "ACCEPT_PROBE PASS" $O/03_logs/probe.txt && [ "${ila:-0}" -ge 1 ]; then
  echo "$O" > $D/BIT_ACCEPTED_$m; echo "BIT_ACCEPT PASS $m -> $D/BIT_ACCEPTED_$m"
else
  echo "$O" > $D/BIT_REJECTED_$m; echo "BIT_ACCEPT FAIL $m (probe: $(grep -o '"fails": \[[^]]*\]' $O/03_logs/probe.txt), ILA ${ila:-none})"; exit 1
fi
