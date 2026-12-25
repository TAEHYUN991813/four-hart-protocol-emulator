#!/bin/bash
# spwloop 비트로 그림용 ILA 세 장(링크 시작, C1 data, E1b 주입과 재연결)을 .ila 와 CSV 로 남기는 실행기; 판정은 앞 실행(spwloop_2d74296b_20261128_0157)으로 끝났고 이 실행은 그림용
# usage: run_spwloop_ila.sh <spwloop bit build dir> <image .mem>
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
S=$R/SPWLOOP_TB_20261127/board
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
GU=$R/ZCU_GUARD_20261127
BIT=$(cd "${1:?bit build dir}" && pwd)
MEM=$(readlink -f "${2:?image .mem}")
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
grep -q "map1c_f446_b1pb_s1m9u_spwloop" $BIT/built_from.txt || { echo "STOP: not a spwloop bit"; exit 2; }
Z=${ZCU_HOST:-xilinx@<private address>}
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_usbfs_s1m9u}
export PIN_GATE_MASK=${PIN_GATE_MASK-"J87-6 J55-6 J87-1 J87-3 J55-4"}
O=$R/40_BOARD_EVIDENCE_20261119/spwloop_ila_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $S/spwloop_board.py $MEM $M/ila_cap3.tcl $O/05_scripts/
{ echo "FIGURE RUN (director 11-28): the judgement is the run spwloop_2d74296b_20261128_0157; any result line here is recorded as it comes"
  echo "bit $BITMD5 $(head -1 $BIT/built_from.txt)"; echo "image $(basename $MEM) sha256 $(sha256sum < $MEM | cut -c1-64)"; date '+start %F %T'; } | tee $O/03_logs/run_info.txt
GL0=$(wc -l < $GU/guard.log)
check() {
  local t g; t=$(tail -1 $GU/telemetry.csv | cut -d, -f5)
  g=$(tail -n +$((GL0 + 1)) $GU/guard.log | grep -E "DOWN|TYPE_B" | tail -1)
  echo "$(date '+%T') CHECK $1: pl_temp $t C${g:+, guard: $g}" | tee -a $O/03_logs/checks.txt
  awk -v t="$t" 'BEGIN{exit !(t+0 > 80)}' && { echo "STOP pl_temp $t above 80 C"; exit 7; }
  [ -n "$g" ] && { echo "STOP guard: $g"; exit 7; }
  return 0
}
CHIP_ON=0
restore() { if [ $CHIP_ON = 1 ]; then timeout 60 ssh $Z "cd ~/pe_spwloop && sudo env PE_PRESET=0 python3 -B -c \"from pe_demo import open_chip; c = open_chip(); c.p.io.wr(0x20, 8); c.stop(); print('PEER_RESET_CHIP_STOPPED')\"" >> $O/03_logs/restore.txt 2>&1
            else echo "RESTORE_NO_MMIO (the PL does not hold the chip bit)" >> $O/03_logs/restore.txt; fi
            bash $PH/idle_board.sh >> $O/03_logs/restore.txt 2>&1; tail -2 $O/03_logs/restore.txt; }
trap restore EXIT
check start
bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }
gate() { CHIP_ON=0; bash $PH/pin_gate.sh gate $PIN_GATE_KEY "$1 run_spwloop_ila $BITMD5 (preset 7, G474 HOLD)" || { echo "STOP: PIN_CHANGED or gate error ($1)"; exit 9; }; }
scp -q $BIT/zcu104_demo.bit $S/spwloop_board.py $MEM $Z:pe_spwloop/ || exit 4
gate before
timeout 120 ssh $Z "cd ~/pe_spwloop && md5sum zcu104_demo.bit && sudo python3 -B -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1" > $O/03_logs/load.txt 2>&1
grep -q $BITMD5 $O/03_logs/load.txt && grep -q BIT_LOADED $O/03_logs/load.txt || { echo "STOP: bit not loaded"; exit 4; }
CHIP_ON=1
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
board() { timeout 120 ssh $Z "cd ~/pe_spwloop && sudo env PE_PRESET=7 python3 -B spwloop_board.py $(basename $MEM) 644 512 $1" 2>&1 | tee -a $O/03_logs/results.txt; }
arm() {   # arm <csv name> <pos> <probe> <value>: background ILA, wait for ARMED
  local csv=$O/04_capture_data/$1
  ( cd $M && ILA_POS=$2 timeout 400 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig $3 "$4" > $csv.vivado.log 2>&1 ) & AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && return 0; timeout 1 tail -f /dev/null; done
  echo "STOP: ILA not armed ($1)"; kill $AP 2>/dev/null; exit 11
}
# 1. link start: trigger on the peer's 'started' rising (spw_peer_probe bit 1)
check "before capture 1"
echo "== CAPTURE 1 link start (TEST 0) $(date '+%T')" | tee -a $O/03_logs/results.txt
arm link_start.csv 2000 spw_peer_probe "eq8'bXXXXXXRX"
board 0
wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $O/04_capture_data/link_start.csv.vivado.log | tail -1 | tee -a $O/03_logs/results.txt
# 2. C1 data: the board streams packets for 40 s (TEST 4), the ILA triggers at once after 15 s
check "before capture 2"
echo "== CAPTURE 2 C1 data (TEST 4, immediate trigger) $(date '+%T')" | tee -a $O/03_logs/results.txt
( board 4 ) & BP=$!
timeout 15 tail -f /dev/null
( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $O/04_capture_data/c1_data.csv now > $O/04_capture_data/c1_data.csv.vivado.log 2>&1 )
grep -E "ILA_DONE|ILA_NO_TRIGGER" $O/04_capture_data/c1_data.csv.vivado.log | tail -1 | tee -a $O/03_logs/results.txt
wait $BP
# 3. E1b: trigger on the inject flag rising (bit 0)
check "before capture 3"
echo "== CAPTURE 3 E1b inject and relink (TEST 3) $(date '+%T')" | tee -a $O/03_logs/results.txt
arm e1b_inject.csv 1000 spw_peer_probe "eq8'bXXXXXXXR"
board 3
wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $O/04_capture_data/e1b_inject.csv.vivado.log | tail -1 | tee -a $O/03_logs/results.txt
check "after captures"
gate after
ls -la $O/04_capture_data | tee $O/03_logs/files.txt
echo "RUN_SPWLOOP_ILA_END $O"
