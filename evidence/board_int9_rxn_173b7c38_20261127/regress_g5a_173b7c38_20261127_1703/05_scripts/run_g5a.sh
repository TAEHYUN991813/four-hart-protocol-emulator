#!/bin/bash
# [ila_1127 사본: 원본 g5a/run_g5a.sh 과 같고 ILA 캡처만 ila_cap3.tcl(CSV + .ila 원본), 11-27 게시 그림용] 회귀 묶음 G5A(1 호기 표준 비트 b1pb 용 사본, 11-26 밤): 원본 BOARD_STAGE_G5A_17af48b9 와 같되 비트는 BIT_DIR(수용 표지 필요), G474 는 회귀 펌웨어(G474_REGRESS_20261126, PA5 고속 판)
# usage: BIT_DIR=<accepted bit dir> run_g5a.sh <repeats> [burn]   (director runs it)
set -u
REP=${1:-5}
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
B=$R/REGRESS_b1pb_20261126/g5a
M=$R/MORNING_RETEST_20261126
BIT=${BIT_DIR:?accepted bit dir}
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
FW=$R/G474_REGRESS2_20261126/g474_clk.bin   # G474_B3 source (PA5 OSPEEDR 11 in bursts, W/Q/R) + the G5-b packet table + 'I' (FWID)
[ "$(md5sum < $FW | cut -c1-8)" = c85db0ed ] || { echo "FW_MD5 is not c85db0ed (regression firmware with FWID)"; exit 2; }
G=$R/REGRESS_b1pb_20261126
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}   # as accept_bit and the f446 copies (director 11-26 20:4x)
O=$R/40_BOARD_EVIDENCE_20261119/regress_g5a_$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)_$(date +%Y%m%d_%H%M); mkdir -p $O/01_png $O/03_logs $O/04_capture_data $O/05_scripts
Z=${ZCU_HOST:-xilinx@<private address>}   # the board that is tested; with two boards each keeps its own IP (README)
VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02
cp $0 $B/*.py $B/images_g5a.json $B/g5a_prediction.json $O/05_scripts/
# pin gate (director 11-26 10:00): PMOD_HEALTH_20261125/pin_gate.sh before and after (input-only health, nothing driven);
#   a change stops the run with PIN_CHANGED and the idle bit. PIN_GATE_KEY = the far side's state (default board1_f446, G474 HOLD and PB5 z; mask J55-4 J55-6 J87-1 J87-3).
PG=$R/PMOD_HEALTH_20261125/pin_gate.sh
python3 $R/PMOD_HEALTH_20261125/contention_check.py --fw idle,g5b,f446_hold > /dev/null || { echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }   # static contention, 0 violations before any load (director 11-26)
bash $G/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }
bash $PG gate ${PIN_GATE_KEY:-board1_f446} "before run_g5a (G474 HOLD, PB5 z) (map1c)" || exit 9
restore() { bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/idle_board.sh | tee $O/03_logs/restore.txt; }   # idle bit, not 0eeefc8d (director 11-25 night)
trap restore EXIT
md5sum $BIT/zcu104_demo.bit $FW $B/images_g5a.json | tee $O/03_logs/md5.txt
if [ "${2:-}" = burn ]; then bash $M/g474_burn.sh $FW g5a_$(md5sum < $FW | cut -c1-8) | tee $O/03_logs/burn.txt | tail -1 | grep -q PASS || { echo BURN_FAIL; exit 2; }; fi
[ "${2:-}" = burn ] || bash $G/g474_state.sh reset $O/03_logs/vcp_state.txt || { echo "STOP: G474 reset failed"; exit 6; }
bash $G/fwid_check.sh $O/03_logs/fwid.txt || { echo "STOP: the G474 does not run the regression firmware (FWID)"; exit 6; }
ssh $Z 'mkdir -p ~/pe_g5a && cp -r ~/pe_wrapper2/pe_demo.py ~/pe_wrapper2/pehost ~/pe_g5a/'
scp -q $BIT/zcu104_demo.bit $B/g5a_board.py $B/images_g5a.json $Z:pe_g5a/
timeout 120 ssh $Z "cd ~/pe_g5a && md5sum zcu104_demo.bit && sudo python3 -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1; sudo env PE_PRESET=5 python3 pe_demo.py id | tail -1" | tee $O/03_logs/load.txt
grep -q BIT_LOADED $O/03_logs/load.txt || exit 3
[ -z "$(fuser $VCP 2>/dev/null)" ] || { echo VCP_IN_USE; exit 4; }
arm() { ( cd $M && source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1 && ILA_POS=512 timeout 400 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $1 trig pad_in "eq8'bXXXXXFXX" > $1.vivado.log 2>&1 ) & AP=$!
  for i in $(seq 1 90); do grep -q ARMED $1.vivado.log 2>/dev/null && return 0; timeout 1 tail -f /dev/null; done; return 1; }
arm $O/04_capture_data/sum8_first_0x55.csv || echo "ILA not armed (sum8)"
G5A_ONLY=sum8 timeout 300 python3 $B/drive_g5a.py $VCP $O/03_logs/run 1 > $O/03_logs/drive_ila_sum.out 2>&1; wait $AP
arm $O/04_capture_data/classify_manchester.csv || echo "ILA not armed (classify)"
G5A_ONLY=classify timeout 300 python3 $B/drive_g5a.py $VCP $O/03_logs/run 1 > $O/03_logs/drive_ila_cls.out 2>&1; wait $AP
timeout 1800 python3 $B/drive_g5a.py $VCP $O/03_logs/run $REP > $O/03_logs/drive.out 2>&1
python3 $B/judge_g5a.py $O/03_logs/run/g5a.jsonl $B/g5a_prediction.json | tee $O/03_logs/judge.txt | tail -8
trap - EXIT; restore
bash $G/g474_state.sh hold $O/03_logs/vcp_state.txt || echo "WARN: G474 did not take HOLD after the run"
bash $PG gate ${PIN_GATE_KEY:-board1_f446} "after run_g5a (G474 HOLD, PB5 z), G474 $(md5sum < $FW | cut -c1-8)" || exit 9
echo G5A_RUN_END
