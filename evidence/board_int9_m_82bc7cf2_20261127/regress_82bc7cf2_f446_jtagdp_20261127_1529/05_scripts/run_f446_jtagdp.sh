#!/bin/bash
# [ila_1127 사본: 원본 f446/run_f446_jtagdp.sh 과 같고 ILA 캡처만 ila_cap3.tcl(CSV + .ila 원본), 11-27 게시 그림용] 회귀 묶음 사본(1 호기 표준 비트 b1pb 용, 11-26 밤): 비트는 BIT_DIR(수용 표지 필요), G474 는 회귀 펌웨어 c85db0ed(FWID 'I' 로 확인)('H' 'J' 는 0beca184 와 같은 코드). 스크립트·이미지·기대값은 원본 BOARD_STAGE_F446_17af48b9 그대로
# F446 JTAG-DP 실행 스크립트(손 안 댐): RM0390 33.7 의 DPACC/APACC 로 CTRL/STAT 전원 요청과 AHB-AP IDR 을 JTAG 로 읽고, JTAG 반복(HALF 100 BYPASS), C7 뒤 SWD 한 세션(ILA, 모형 대조), SWD 뒤 JTAG-DP 복귀를 보는 실행
# usage: run_f446_jtagdp.sh   (director runs it; G474 0beca184, bit 36c0c9e4, wiring with GND2, C7 removed 11-26 17:1x; no burn, no hand work)
# env: PIN_GATE_KEY (default board1_f446: the director takes its base after the F446 wiring with the G474 in 'H'),
#      PIN_GATE_MASK (default "J55-4 J55-6 J87-1 J87-3", the KD240 and USB hub far sides)
# After the run the G474 stays in HOLD (driving commands refused) until its next reset; PB5 is back to analog ('Jz').
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
F=$R/BOARD_STAGE_F446_17af48b9
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
BIT=${BIT_DIR:?accepted bit dir}
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
FW=$R/G474_REGRESS2_20261126/g474_clk.bin
Z=${ZCU_HOST:-xilinx@<private address>}
VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_f446}
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}
O=$R/40_BOARD_EVIDENCE_20261119/regress_${BITMD5}_f446_jtagdp_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $F/*.py $F/f446_expect.json $O/05_scripts/
[ "$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)" = $BITMD5 ] || { echo "BIT_MD5 mismatch (want $BITMD5)"; exit 2; }
[ "$(md5sum < $FW | cut -c1-8)" = c85db0ed ] || { echo "FW file is not c85db0ed (regression firmware with FWID)"; exit 2; }
bash $R/REGRESS_b1pb_20261126/fwid_check.sh $O/03_logs/fwid.txt || { echo "STOP: the G474 does not run the regression firmware (FWID)"; exit 6; }
vcp() {   # send, wait for the tag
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
# (1) static contention: preset 6 against the G474 hold state
python3 $PH/contention_check.py --fw f446_hold > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
grep -q "^FUNCTION" $O/03_logs/contention.txt && { grep "^FUNCTION" $O/03_logs/contention.txt; echo "STOP: G474 state drives S0..S3"; exit 10; }
tail -1 $O/03_logs/contention.txt
# (2) G474: release S0..S3 ('H'), nTRST stays low (PB5 analog, R32) until the JTAG step
h=$(vcp H "HOLD"); echo "H: $h" | tee -a $O/03_logs/vcp.txt
echo "$h" | grep -q "HOLD PA4-PA10 analog" || { echo "STOP: G474 did not answer HOLD (is c85db0ed burned?)"; exit 6; }
echo "Jz: $(vcp Jz 'PB5 z')" | tee -a $O/03_logs/vcp.txt
# (3) pin gate before (input-only health bits)
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "before run_f446_jtagdp (G474 HOLD, PB5 z)" || { echo "STOP: pin gate before"; exit 9; }
# (4) map1c_f446 by the PS; the folder takes pe_demo/pehost from ~/pe_map1c (same AXI side)
# copy the sources only: a __pycache__ written by an earlier sudo python is root-owned and stops cp -r (11-26 16:07)
timeout 120 ssh $Z "mkdir -p ~/pe_f446/pehost && cp ~/pe_map1c/pe_demo.py ~/pe_f446/ && cp ~/pe_map1c/pehost/*.py ~/pe_f446/pehost/" || exit 4
scp -q $BIT/zcu104_demo.bit $F/f446_board_v3.py $F/jtag_seq.py $F/images_f446.json $Z:pe_f446/ || exit 4
timeout 120 ssh $Z "cd ~/pe_f446 && md5sum zcu104_demo.bit && sudo python3 -B -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1" | tee $O/03_logs/load.txt
grep -q $BITMD5 $O/03_logs/load.txt && grep -q BIT_LOADED $O/03_logs/load.txt || { echo "STOP: map1c_f446 not loaded"; exit 4; }
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
ila_run() {   # <csv> <trigger probe> <value> <ntrst> <mode> <args...>: arm the ILA, then run one drive call
  local csv=$1 tp=$2 tv=$3; shift 3
  ( cd $M && ILA_POS=${ILA_POS_RUN:-64} timeout 300 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig $tp "$tv" > $csv.vivado.log 2>&1 ) & local AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
  grep -q ARMED $csv.vivado.log || echo "ILA not armed for $csv"
  python3 $F/drive_f446_v3.py $O/03_logs "$@"
  wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $csv.vivado.log | tail -1
}
D="python3 $F/drive_f446_v3.py $O/03_logs"
echo "J1: $(vcp J1 'PB5 1')" | tee -a $O/03_logs/vcp.txt
# (5) JTAG-DP (RM0390 33.7): DP ABORT, SELECT, CTRL/STAT power-up, RDBUFF, SELECT bank 0xF, APACC 0xFC, RDBUFF;
#     HALF 10 under the ILA (S3 rise = the first TCK), then HALF 100
ila_run $O/04_capture_data/jtagdp_h10.csv pad_in "eq8'bXXXRXXXX" 1 jtagdp 10
$D 1 jtagdp 100
# (6) the plain JTAG scans again: HALF 10 once, HALF 100 three times (1659 had one BYPASS bit wrong at HALF 100)
$D 1 jtag 10 100 100 100
# (7) one SWD session (board-tree firmware) under the ILA on the first Trn, for the model check (GND2, no C7)
ILA_POS_RUN=256 ila_run $O/04_capture_data/swd_gen_h10.csv pad_oe "eq8'bXXX1XFXX" 1 swddiag swd_host_gen 2 1 10
# (7b) JTAG-DP again right after SWD: the SWD-to-JTAG sequence must bring the JTAG-DP back
$D 1 jtagdp 10
echo "Jz: $(vcp Jz 'PB5 z')" | tee -a $O/03_logs/vcp.txt
# (8) judges
python3 $F/judge_jtagdp.py $O/03_logs/f446.jsonl $F/f446_expect.json | tee $O/03_logs/judge_jtagdp.txt
python3 $F/judge_f446_v2.py $O/03_logs/f446.jsonl $F/f446_expect.json > $O/03_logs/judge_jtag.txt; grep -v "^ok" $O/03_logs/judge_jtag.txt | grep -v swddiag
python3 $F/summ_swddiag.py $O/03_logs/f446.jsonl | tee $O/03_logs/summary_swd.txt
python3 $F/swd_ila_edges.py $O/04_capture_data/swd_gen_h10.csv > $O/03_logs/ila_edges.txt; python3 $F/swdsh_compare.py $O/03_logs/ila_edges.txt $F/swdsh_prediction.json | tee $O/03_logs/model_compare.txt
# (9) pin gate after
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "after run_f446_jtagdp (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log"
echo RUN_F446_JTAGDP_END $O
