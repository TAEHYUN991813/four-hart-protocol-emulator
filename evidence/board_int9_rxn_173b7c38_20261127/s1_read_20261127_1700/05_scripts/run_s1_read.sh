#!/bin/bash
# [ila_1127 사본: 원본 f446/run_s1_read.sh 과 같고 ILA 캡처만 ila_cap3.tcl(CSV + .ila 원본), 11-27 게시 그림용] S1(J55-7, 손상 핀, F446 TDO 줄) 읽기 판별(지휘 11-27 03시): G474 c85db0ed 의 'Y0/Y1/Yz'(PA6 이 S1 을 몲)와 'V'(ADC5 S1 전압)로 아는 0/1 을 걸고, 비트마다(d03e8749, 535cab7e) ILA pad_in[3] 이 따라오는지 봄. F446 은 nTRST low(G474 리셋 뒤 PB5 analog, R32)로 TAP reset, TDO 놓음
# usage: run_s1_read.sh <bit dir> [<bit dir> ...]   (no burn; the G474 must run c85db0ed)
# Verdict per bit: S1_READS_OK when Y0 fires the pad_in[3] falling trigger and the samples after it are 0, and Yz/Y1 now are all 1;
# S1_STUCK_1 when Y0 gives no trigger while V shows S1 < 400 mV.
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125; G=$R/REGRESS_b1pb_20261126
CLI=/home/th/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=003A00503233511739363634
Z=${ZCU_HOST:-xilinx@<private address>}
VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_f446}
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}
O=$R/40_BOARD_EVIDENCE_20261119/s1_read_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts; cp $0 $O/05_scripts/
BITS=(); for b in "$@"; do BITS+=("$(cd "$b" && pwd)"); done
for b in "${BITS[@]}"; do source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $b; done
seqv() {
  python3 - "$VCP" "$@" <<'PY'
import serial, sys, time
tags = {"Y0": "PA6 0", "Y1": "PA6 1", "Yz": "PA6 z", "V": "cal ", "H": "HOLD", "Jz": "PB5 z"}
s = serial.Serial(sys.argv[1], 115200, timeout=0.05); s.reset_input_buffer()
for cmd in sys.argv[2:]:
    s.write(cmd.encode()); buf, t0 = b"", time.time()
    while time.time() - t0 < 4 and (tags[cmd].encode() not in buf or not buf.endswith(b"\n")):
        buf += s.read(64)
    print(f"{cmd}: " + buf.decode(errors="replace").strip().replace("\r\n", " | "))
PY
}
cap() {   # cap <bitdir> <csv> <mode> [probe value]; env CAP_TMO
  local b=$1 f=$2; shift 2
  ( cd $M && ILA_POS=512 timeout ${CAP_TMO:-180} bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $b/zcu104_demo.ltx $f "$@" > $f.vivado.log 2>&1 )
}
armed() { for i in $(seq 1 90); do grep -q ARMED $1.vivado.log 2>/dev/null && return 0; timeout 1 tail -f /dev/null; done; return 1; }
trap 'seqv Yz H Jz >> $O/03_logs/vcp.txt 2>&1; bash $PH/idle_board.sh > $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt' EXIT
[ -z "$(fuser $VCP 2>/dev/null)" ] || { echo "STOP: VCP_IN_USE"; exit 5; }
bash $G/fwid_check.sh $O/03_logs/fwid.txt || { echo "STOP: the G474 does not run c85db0ed (FWID)"; exit 6; }
python3 $PH/contention_check.py --fw g5b_y,f446_hold > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }
tail -1 $O/03_logs/contention.txt
# (1) pin gate in HOLD (as every run), then the G474 reset: leaves HOLD, PB5 analog -> nTRST low (F446 TAPs in reset, TDO released)
seqv H Jz | tee -a $O/03_logs/vcp.txt
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "before run_s1_read (G474 HOLD, PB5 z)" || { echo "STOP: pin gate before"; exit 9; }
$CLI -c port=SWD sn=$SN -rst > $O/03_logs/g474_reset.txt 2>&1; tail -1 $O/03_logs/g474_reset.txt
timeout 2 tail -f /dev/null
seqv Yz V | tee -a $O/03_logs/vcp.txt
grep -q "PA6 z" $O/03_logs/vcp.txt || { echo "STOP: G474 did not take 'Yz' after the reset"; exit 6; }
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
timeout 120 ssh $Z "mkdir -p ~/pe_s1r" || exit 4
for b in "${BITS[@]}"; do
  m=$(md5sum < $b/zcu104_demo.bit | cut -c1-8); D=$O/04_capture_data/$m; mkdir -p $D
  # (2) the bit by the PS: the chip drives no pin after a plain load (accept_bit)
  scp -q $b/zcu104_demo.bit $Z:pe_s1r/ || exit 4
  timeout 120 ssh $Z "cd ~/pe_s1r && md5sum zcu104_demo.bit && sudo python3 -B -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1" | tee $O/03_logs/load_$m.txt
  grep -q $m $O/03_logs/load_$m.txt && grep -q BIT_LOADED $O/03_logs/load_$m.txt || { echo "STOP: $m not loaded"; exit 4; }
  # (3) Yz now, Y0 with a falling pad_in[3] trigger (+ V while low), Y1 now
  echo "== $m" | tee -a $O/03_logs/vcp.txt
  seqv Yz V | tee -a $O/03_logs/vcp.txt; cap $b $D/yz_now.csv now
  ( CAP_TMO=60 cap $b $D/y0_trig.csv trig pad_in "eq8'bXXXXFXXX" ) & AP=$!
  armed $D/y0_trig.csv || echo "ILA not armed ($m)"
  seqv Y0 V | tee -a $O/03_logs/vcp.txt; wait $AP; seqv Yz | tee -a $O/03_logs/vcp.txt
  seqv Y1 V | tee -a $O/03_logs/vcp.txt; cap $b $D/y1_now.csv now; seqv Yz | tee -a $O/03_logs/vcp.txt
done
python3 - $O/04_capture_data $M $O/03_logs/vcp.txt <<'PY' | tee $O/03_logs/judge.txt
import glob, os, re, sys
sys.path.insert(0, sys.argv[2])
from ila_csv import load, column
def bit(p, k=3):
    if not os.path.exists(p): return None
    h, rows = load(p); c = column(h, "pad_in", 8)
    return [(int(r[c], 16) >> k) & 1 for r in rows]
volt = open(sys.argv[3]).read()
for d in sorted(glob.glob(os.path.join(sys.argv[1], "*/"))):
    m = os.path.basename(d.rstrip("/"))
    yz, y0, y1 = bit(d + "yz_now.csv"), bit(d + "y0_trig.csv"), bit(d + "y1_now.csv")
    for n, b in (("Yz now", yz), ("Y0 falling trigger", y0), ("Y1 now", y1)):
        print(f"{m} {n}: " + ("missing (no trigger)" if b is None else f"{len(b)} samples, pad_in[3] ones {sum(b)}"))
    sec = volt.split("== " + m)[1].split("== ")[0] if "== " + m in volt else ""
    s1 = [int(x) for x in re.findall(r"VOLT S1 (\d+)", sec)]
    print(f"{m} S1 mV (Yz, Y0, Y1): {s1}")
    ok = yz and all(yz) and y1 and all(y1) and y0 is not None and len(y0) > 520 and not any(y0[520:])
    print(f"VERDICT {m}: " + ("S1_READS_OK" if ok else "S1_STUCK_1" if y0 is None and len(s1) > 1 and s1[1] < 400 else "NOT_AS_EXPECTED"))
PY
seqv Yz H Jz | tee -a $O/03_logs/vcp.txt
bash $PH/pin_gate.sh gate $PIN_GATE_KEY "after run_s1_read (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log"
echo RUN_S1_READ_END $O
