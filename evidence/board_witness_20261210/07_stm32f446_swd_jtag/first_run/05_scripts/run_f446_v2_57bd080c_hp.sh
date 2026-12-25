#!/bin/bash
# host_preset 판(12-08 05:3x): pe_demo.py 를 host_preset/(PE_PRESET 처리 복원, md5 8750af1b)에서 가져감
# 6.1 사본(57bd080c 칩, ZCU104 60158602, 보드 호스트만 board_57bd080c 의 pe_demo.py/pehost 로 바꿈; 이미지는 57bd080c 어셈블러로 다시 만들어도 같음): 회귀 묶음 사본(1 호기 표준 비트 b1pb 용, 11-26 밤): 비트는 BIT_DIR(수용 표지 필요), G474 는 회귀 펌웨어 c85db0ed(FWID 'I' 로 확인)('H' 'J' 는 0beca184 와 같은 코드). 스크립트·이미지·기대값은 원본 BOARD_STAGE_F446_17af48b9 그대로
# (v2: SWD-to-JTAG 전환열을 JTAG 앞에 넣은 f446_board_v2.py, drive_f446_v2.py 사용) 1 호기에 붙인 NUCLEO-F446RE(NRST 묶음)를 칩 JTAG/SWD host 로 읽는 실행 스크립트: md5 → 맞붙음 검사 → G474 'H'(S0~S3 놓음) → pin_gate → map1c_f446 적재 → nTRST 1 JTAG(+ILA) / nTRST 0 대조군 / nTRST 1 SWD(+ILA) → 판정 → pin_gate → 쉼 비트
# usage: run_f446.sh          (director runs it; no burn here: the G474 must already run 0beca184, burned with g474_burn.sh)
# env: PIN_GATE_KEY (default board1_f446: the director takes its base after the F446 wiring with the G474 in 'H'),
#      PIN_GATE_MASK (default "J55-4 J55-6 J87-1 J87-3", the KD240 and USB hub far sides)
# After the run the G474 stays in HOLD (driving commands refused) until its next reset; PB5 is back to analog ('Jz').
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
O=$R/40_BOARD_EVIDENCE_20261119/regress_${BITMD5}_f446_jtag_swd_v2_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $F/*.py $F/f446_expect.json $O/05_scripts/; cp $ZD/drive_f446*.py $O/05_scripts/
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
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "before run_f446 (G474 HOLD, PB5 z)" || { echo "STOP: pin gate before"; exit 9; }
# (4) map1c_f446 by the PS; the folder takes pe_demo/pehost from ~/pe_map1c (same AXI side)
# copy the sources only: a __pycache__ written by an earlier sudo python is root-owned and stops cp -r (11-26 16:07)
timeout 120 ssh $Z "mkdir -p ~/pe_f446/pehost" && scp -q $R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $Z:pe_f446/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_f446/pehost/ || exit 4
scp -q $BIT/zcu104_demo.bit $F/f446_board_v2.py $F/jtag_seq.py $F/images_f446.json $Z:pe_f446/ || exit 4
# 11-30: md5, then zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success)
{ timeout 60 ssh $Z "md5sum ~/pe_f446/zcu104_demo.bit" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_f446/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } 2>&1 | tee $O/03_logs/load.txt
grep -q $BITMD5 $O/03_logs/load.txt && grep -q BIT_LOADED $O/03_logs/load.txt || { echo "STOP: map1c_f446 not loaded"; exit 4; }
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
ila_run() {   # <csv> <ntrst> <mode> <half...>: arm the ILA on a rising S3 (pad_in[4], TCK / SWCLK), then run
  local csv=$1; shift
  # JTAG: S3 rise (the first TCK); SWD: the chip's first SWDIO release (pad_oe[2] falling, the first Trn), as in
  # run_f446_swddiag.sh (the S3-rise trigger fired before the SWD firmware ran in 1553 and 1659)
  local tp=pad_in tv="eq8'bXXXRXXXX"; [ "$2" = swd ] && { tp=pad_oe; tv="eq8'bXXX1XFXX"; }
  ( cd $M && ILA_POS=$([ "$2" = swd ] && echo 256 || echo 64) timeout 300 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig $tp "$tv" > $csv.vivado.log 2>&1 ) & local AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
  grep -q ARMED $csv.vivado.log || echo "ILA not armed for $csv"
  python3 $ZD/drive_f446_v2.py $O/03_logs "$@"
  wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $csv.vivado.log | tail -1
}
# swd_retry <half>: director 11-27 (00:21 one swd HALF 100 run: DPIDR 0xE5F00C77, then ACK 7; the rechecks 00:42/00:44 clean):
# when the last swd run has an ACK other than 1 or a DPIDR other than the document value, run it once more into
# 03_logs/retry_<half> and judge that on its own; the first result stays in f446.jsonl and judge.txt as it was
swd_retry() {
  local bad
  bad=$(python3 - $O/03_logs/f446.jsonl <<'PYEOF'
import json, sys
r = [json.loads(l) for l in open(sys.argv[1]) if l.strip()][-1]["run"]
acks = [v.get("ack") for v in r.values() if isinstance(v, dict) and "ack" in v]
print("" if r.get("mode") == "swd" and acks and all(a == 1 for a in acks) and r["dpidr"]["value"] == 0x2BA01477
      else "half %s dpidr %#x acks %s" % (r.get("half"), r.get("dpidr", {}).get("value", 0), sorted(set(acks))))
PYEOF
)
  [ -z "$bad" ] && return 0
  echo "SWD_RETRY first run not clean ($bad): one retry into retry_$1" | tee -a $O/03_logs/retry.txt
  mkdir -p $O/03_logs/retry_$1
  python3 $ZD/drive_f446_v2.py $O/03_logs/retry_$1 1 swd $1
  python3 $F/judge_f446_v2.py $O/03_logs/retry_$1/f446.jsonl $F/f446_expect.json > $O/03_logs/retry_$1/judge.txt 2>&1
  echo "SWD_RETRY half $1: retry $(grep -c '^WRONG swd' $O/03_logs/retry_$1/judge.txt) swd WRONG lines, first run kept in judge.txt" | tee -a $O/03_logs/retry.txt
}
# (5) JTAG with nTRST 1 (TAPs out of reset): HALF 10 under the ILA, then HALF 100
echo "J1: $(vcp J1 'PB5 1')" | tee -a $O/03_logs/vcp.txt
ila_run $O/04_capture_data/jtag_h10.csv 1 jtag 10
python3 $ZD/drive_f446_v2.py $O/03_logs 1 jtag 100
# (6) control: nTRST 0 (G474 'J0'): TAPs held in reset, TDO released -> all 0xFF
echo "J0: $(vcp J0 'PB5 0')" | tee -a $O/03_logs/vcp.txt
python3 $ZD/drive_f446_v2.py $O/03_logs 0 jtag 10
# (7) SWD with nTRST 1: HALF 10 under the ILA, then HALF 100
echo "J1: $(vcp J1 'PB5 1')" | tee -a $O/03_logs/vcp.txt
ila_run $O/04_capture_data/swd_h10.csv 1 swd 10
swd_retry 10
python3 $ZD/drive_f446_v2.py $O/03_logs 1 swd 100
swd_retry 100
# (7b) JTAG again right after the SWD sessions: passes only if the SWD-to-JTAG sequence of f446_board_v2.py works
python3 $ZD/drive_f446_v2.py $O/03_logs 1 jtag 10
echo "Jz: $(vcp Jz 'PB5 z')" | tee -a $O/03_logs/vcp.txt
# (8) judge against the document values in f446_expect.json
python3 $F/judge_f446_v2.py $O/03_logs/f446.jsonl $F/f446_expect.json | tee $O/03_logs/judge.txt
[ -f $O/03_logs/retry.txt ] && cat $O/03_logs/retry.txt | tee -a $O/03_logs/judge.txt
# (9) pin gate after
bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "after run_f446 (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log"
echo RUN_F446_END $O
