#!/bin/bash
# host_preset 판(12-08 05:3x): pe_demo.py 를 host_preset/(PE_PRESET 처리 복원, md5 8750af1b)에서 가져감
# 6.1 사본(57bd080c 칩, ZCU104 60158602, 보드 호스트만 board_57bd080c 의 pe_demo.py/pehost 로 바꿈; 이미지는 57bd080c 어셈블러로 다시 만들어도 같음): 회귀 묶음 사본(1 호기 표준 비트 b1pb 용, 11-26 밤): 비트는 BIT_DIR(수용 표지 필요), G474 는 회귀 펌웨어 c85db0ed(FWID 'I' 로 확인)('H' 'J' 는 0beca184 와 같은 코드). 스크립트·이미지·기대값은 원본 BOARD_STAGE_F446_17af48b9 그대로
# F446 SWD 결합 가설 판별(손 안 댐): SWCLK high 를 한 tick 만 두는 swd_host_gen 사본으로, F446 의 SWDIO 변경이 SWCLK low 동안 일어나게 해 같은 관문, 같은 쓸기(HALF 10/20/50/100 x 5)로 돌리고 1608 펌웨어 대조 두 세션을 붙이는 실행
# usage: run_f446_swdsh.sh     (director runs it; wiring, G474 0beca184 and bit 36c0c9e4 as 1608)
# Reading (prediction file swdsh_prediction.json): passes -> a firmware workaround exists; fails with the 'rise' stream
#   (extra edge on a 0->1 SWDIO change in SWCLK low) -> coupling at the F446 SWCLK input in both polarities, wiring fix needed
# Firmwares: swd_host_gen (board tree 17af48b9: samples SWDIO one tick after its SWCLK rise, commit 349139e)
#            swd_host_gen_presample (copy outside the repository: samples just before the rise, the order before 349139e)
# Reading: presample passes and gen fails -> the read sample point of swd_host_gen (chip firmware timing);
#          both fail alike with UNEXPLAINED target SWDIO changes in the ILA -> the F446 sees extra SWCLK edges (wiring: crosstalk
#          or ground between the CN7-13 SWDIO and CN7-15 SWCLK wires); idle 2 alone fixing the write after CTRL/STAT -> RM0390 33.8.4.
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
F=$R/BOARD_STAGE_F446_17af48b9
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh   # 11-30 single exec path: the PL load and the chip MMIO go through it (board lock + load record)
ZD=$R/BOARD_STAGE_b8d62230/zcu_exec_drivers   # 11-30 copies of the F446 drivers whose board command goes through board_side.sh mmio (originals in $F kept)
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
BIT=${BIT_DIR:?accepted bit dir}
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
MAP=$(basename $BIT | sed 's/^zcu104_demo_//')   # zcu_exec map name = the bit folder name
FW=$R/G474_REGRESS2_20261126/g474_clk.bin
Z=${ZCU_HOST:-xilinx@<private address>}
VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02
_BENCH_K=${PIN_GATE_KEY:-}; _BENCH_M=${PIN_GATE_MASK-__unset__}   # 11-30 director: the bench key and mask by default, a caller's value wins
source /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/bench_state.env
export PIN_GATE_KEY=${_BENCH_K:-$PIN_GATE_KEY}
[ "$_BENCH_M" = __unset__ ] || PIN_GATE_MASK=$_BENCH_M; export PIN_GATE_MASK
O=$R/40_BOARD_EVIDENCE_20261119/regress_${BITMD5}_f446_swdsh_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $F/*.py $F/*.pe $F/f446_expect.json $O/05_scripts/; cp $ZD/drive_f446*.py $O/05_scripts/
[ "$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)" = $BITMD5 ] || { echo "BIT_MD5 mismatch (want $BITMD5)"; exit 2; }
[ "$(md5sum < $FW | cut -c1-8)" = c85db0ed ] || { echo "FW file is not c85db0ed (regression firmware with FWID)"; exit 2; }
bash $R/REGRESS_b1pb_20261126/fwid_check.sh $O/03_logs/fwid.txt || { echo "STOP: the G474 does not run the regression firmware (FWID)"; exit 6; }
vcp() {
  python3 - "$VCP" "$1" "$2" <<'PYEOF'
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=0.05); s.reset_input_buffer(); s.write(sys.argv[2].encode())
buf, t0 = b"", time.time()
while time.time() - t0 < 3 and sys.argv[3].encode() not in buf:
    buf += s.read(64)
print(buf.decode(errors="replace").strip().replace("\r\n", " | "))
PYEOF
}
restore() { vcp Jz "PB5 z" >> $O/03_logs/vcp.txt 2>&1; bash $PH/idle_board.sh > $O/03_logs/restore.txt 2>&1; tail -2 $O/03_logs/restore.txt; }
trap restore EXIT
[ -z "$(fuser $VCP 2>/dev/null)" ] || { echo "STOP: VCP_IN_USE"; exit 5; }
python3 $PH/contention_check.py --fw f446_hold > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
grep -q "^FUNCTION" $O/03_logs/contention.txt && { echo "STOP: G474 state drives S0..S3"; exit 10; }
tail -1 $O/03_logs/contention.txt
h=$(vcp H "HOLD"); echo "H: $h" | tee -a $O/03_logs/vcp.txt
echo "$h" | grep -q "HOLD" || { echo "STOP: G474 did not answer HOLD"; exit 6; }
echo "Jz: $(vcp Jz 'PB5 z')" | tee -a $O/03_logs/vcp.txt
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "before run_f446_swdsh (G474 HOLD, PB5 z)" || { echo "STOP: pin gate before"; exit 9; }
# copy the sources only: a __pycache__ written by an earlier sudo python is root-owned and stops cp -r (11-26 16:07)
timeout 120 ssh $Z "mkdir -p ~/pe_f446/pehost" && scp -q $R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $Z:pe_f446/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_f446/pehost/ || exit 4
scp -q $BIT/zcu104_demo.bit $F/f446_board.py $F/jtag_seq.py $F/images_f446.json $Z:pe_f446/ || exit 4
# 11-30: md5, then zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success)
{ timeout 60 ssh $Z "md5sum ~/pe_f446/zcu104_demo.bit" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_f446/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } 2>&1 | tee $O/03_logs/load.txt
grep -q $BITMD5 $O/03_logs/load.txt && grep -q BIT_LOADED $O/03_logs/load.txt || { echo "STOP: map1c_f446 not loaded"; exit 4; }
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
echo "J1: $(vcp J1 'PB5 1')" | tee -a $O/03_logs/vcp.txt
ila_diag() {   # <csv> <image> <half>: ILA on the chip's first SWDIO release (pad_oe[2] falling = the first header's turnaround)
  local csv=$1
  ( cd $M && ILA_POS=256 timeout 300 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig pad_oe "eq8'bXXX1XFXX" > $csv.vivado.log 2>&1 ) & local AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
  grep -q ARMED $csv.vivado.log || echo "ILA not armed for $csv"
  python3 $ZD/drive_f446.py $O/03_logs 1 swddiag $2 2 1 $3
  wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $csv.vivado.log | tail -1
}
# (1) ILA, short-high firmware, HALF 10 (first Trn trigger as in 1608)
ila_diag $O/04_capture_data/sh_h10.csv swd_host_gen_shorthigh 10
# (2) sweep: short-high, idle 2 (RM0390 33.8.4), 5 sessions per HALF
python3 $ZD/drive_f446.py $O/03_logs 1 swddiag swd_host_gen_shorthigh 2 5 10 20 50 100
# (3) control in the same power and wiring: the board-tree firmware, 2 sessions at HALF 10 (1608: first DPIDR st 5)
python3 $ZD/drive_f446.py $O/03_logs 1 swddiag swd_host_gen 2 2 10
echo "Jz: $(vcp Jz 'PB5 z')" | tee -a $O/03_logs/vcp.txt
python3 $F/summ_swddiag.py $O/03_logs/f446.jsonl | tee $O/03_logs/summary.txt
python3 $F/swd_ila_edges.py $O/04_capture_data/*.csv | tee $O/03_logs/ila_edges.txt
python3 $F/swdsh_compare.py $O/03_logs/ila_edges.txt $F/swdsh_prediction.json | tee $O/03_logs/prediction_compare.txt
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "after run_f446_swdsh (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log"
echo RUN_F446_SWDSH_END $O
