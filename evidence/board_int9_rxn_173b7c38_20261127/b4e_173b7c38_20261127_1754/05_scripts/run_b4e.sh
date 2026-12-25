#!/bin/bash
# [45aba6af(RXN) 판 사본, usb_fs.pe 와 pe_usb_fs 는 10a3853f 와 같아 예측 파일을 그대로 씀, 11-27 지휘 결정 (가): 535cab7e 판은 BOARD_STAGE_B4E_535cab7e 그대로] 묶음 4e(usb_fs.pe 원본, 535cab7e) 실행 스크립트: 11-27 아침 USB full speed 배선(D+ 1.5 kOhm 고정, 33 ohm 직렬, 220 pF 없음, PC 본체 포트)에서 preset 1 로 usb_detach 순서(떼고 올리고 붙임)를 지키며 PC 가 full speed 12 Mbps 로 열거하는지 journalctl/sysfs/lsusb 와 칩 기록, ILA(J/K/SE0, SYNC, EOP)로 판정
# usage: [USBFS_WIRING_CONFIRMED='<who, time, seen>'] [B4E_REP=5] [B4E_SECS=20] run_b4e.sh <45aba6af bit build dir>   (director runs it after the user's rewiring; the bit needs BIT_ACCEPTED_<md5>)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
B=$R/BOARD_STAGE_B4E_45aba6af
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
BIT=$(cd "${1:?bit build dir}" && pwd)
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
grep -q "at 45aba6af" $BIT/built_from.txt || { echo "STOP: the bit is not built from 45aba6af"; exit 2; }
Z=${ZCU_HOST:-xilinx@<private address>}
REP=${B4E_REP:-5}; SECS=${B4E_SECS:-20}
# new wiring = new pin gate key; J55-4/6 carry the PC host (D+ pull-up, host resets on an attached line) and J87-1/3 the KD240: logged, not judged
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_usbfs}
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}
O=$R/40_BOARD_EVIDENCE_20261119/b4e_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $B/*.py $B/*.json $B/usbfs_prediction_10a3853f.txt $O/05_scripts/ 2>/dev/null
python3 - $B/images_b4e.json $R/07_WT/board_45aba6af <<'PYEOF' || { echo "STOP: images_b4e.json is not the 45aba6af usb_fs.pe"; exit 2; }
import hashlib, json, os, sys
im = json.load(open(sys.argv[1]))["usb_fs"]
assert hashlib.sha256(open(os.path.join(sys.argv[2], im["src"]), encoding="utf8").read().encode()).hexdigest() == im["src_sha256"]
print("IMAGE_SRC_OK")
PYEOF
md5sum $BIT/zcu104_demo.bit $B/images_b4e.json $B/usbfs_prediction_10a3853f.txt | tee $O/03_logs/md5.txt
# 11-27 17:4x (director): the MMIO detach only while the chip bit is in the PL (CHIP_ON); after a gate the PL holds health_pd,
#   which has no AXI slave there, and an MMIO then hangs the PS (17:31 and 14:28 stops). Otherwise only idle_board.
CHIP_ON=0
restore() { [ $CHIP_ON = 1 ] || echo "RESTORE_NO_MMIO (the PL does not hold the chip bit)" >> $O/03_logs/restore.txt
            [ $CHIP_ON = 1 ] && timeout 60 ssh $Z "cd ~/pe_b4e && sudo env PE_PRESET=1 python3 -B -c \"from pe_demo import open_chip; c = open_chip(); c.p.usb_detach(True); c.stop(); print('DETACHED')\"" >> $O/03_logs/restore.txt 2>&1
            bash $PH/idle_board.sh >> $O/03_logs/restore.txt 2>&1; tail -2 $O/03_logs/restore.txt; }
trap restore EXIT
# (1) static contention with the new wiring (33 ohm): the USB host pairs are TURNAROUND, any other pair is judged as before
python3 $B/contention_usbfs.py --fw g5b,idle --presets 1 > $O/03_logs/contention_usbfs.txt 2>&1 || { tail -3 $O/03_logs/contention_usbfs.txt; echo "STOP: CONTENTION_CHECK_USBFS FAIL"; exit 10; }
tail -1 $O/03_logs/contention_usbfs.txt
# (2) the PC side before: no 1209:0001, the port tree
{ echo "== lsusb before"; lsusb; echo "== lsusb -t before"; lsusb -t; } > $O/03_logs/pc_before.txt 2>&1
grep -q "1209:0001" $O/03_logs/pc_before.txt && { echo "STOP: a 1209:0001 device is already on the PC"; exit 6; }
# (3) pin gate key board1_usbfs. Director 11-27: the first baseline only after the director has checked the user's
#     rewiring; that check is given as USBFS_WIRING_CONFIRMED="<who, time, what was seen>" and goes into base.log
bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }
BASEF=$R/40_BOARD_EVIDENCE_20261119/pin_gate_base/baseline_$PIN_GATE_KEY.txt
if [ ! -f $BASEF ]; then
  [ -n "${USBFS_WIRING_CONFIRMED:-}" ] || { echo "STOP: no baseline for $PIN_GATE_KEY and no USBFS_WIRING_CONFIRMED (the director checks the rewiring first)"; exit 9; }
  bash $PH/pin_gate.sh base $PIN_GATE_KEY "first baseline after the usbfs rewiring 11-27 (D+ 1.5k, 33 ohm, no 220 pF; G474 HOLD); wiring confirmed: $USBFS_WIRING_CONFIRMED" || { echo "STOP: pin gate base"; exit 9; }
fi
timeout 120 ssh $Z "mkdir -p ~/pe_b4e/pehost && cp ~/pe_map1c/pe_demo.py ~/pe_b4e/ && cp ~/pe_map1c/pehost/*.py ~/pe_b4e/pehost/" || exit 4
scp -q $BIT/zcu104_demo.bit $B/usbfs_board.py $B/images_b4e.json $Z:pe_b4e/ || exit 4
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
# gate <when> <k>: a change stops at once (pin_gate.sh itself loads the idle bit on PIN_CHANGED; the trap detaches too)
gate() { CHIP_ON=0; bash $PH/pin_gate.sh gate $PIN_GATE_KEY "$1 run_b4e $BITMD5 run $2 (usbfs wiring, G474 HOLD)" || { echo "STOP: PIN_CHANGED or gate error $1 run $2"; exit 9; }; }
# load: the gate replaced the bit with the health bits, so every run loads the bit again and sets the detach (SE0) before anything else
load() {
  timeout 120 ssh $Z "cd ~/pe_b4e && md5sum zcu104_demo.bit && sudo python3 -B -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1 | grep BIT_LOADED && sudo env PE_PRESET=1 python3 -B -c \"from pe_demo import open_chip; c = open_chip(); c.p.usb_detach(True); print('DETACH_ON')\"" > $O/03_logs/load_$1.txt 2>&1
  grep -q $BITMD5 $O/03_logs/load_$1.txt && grep -q BIT_LOADED $O/03_logs/load_$1.txt && grep -q DETACH_ON $O/03_logs/load_$1.txt || { echo "STOP: bit not loaded or detach not set (run $1)"; exit 4; }
  CHIP_ON=1
}
# (4) the runs. Run 1 goes alone with the ILA (pad_oe[5] rises: the chip's first answer); director 11-27: an ILA overlap of the
#     chip and the host, a turnaround below 2 bit times, no capture or any ILA DIFFERS stops before run 2
csv=$O/04_capture_data/usbfs_first_answer.csv
for k in $(seq 1 $REP); do
  gate before $k
  load $k
  t=$(date '+%Y-%m-%d %H:%M:%S')
  if [ $k = 1 ]; then
    ( cd $M && ILA_POS=64 timeout 400 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $BIT/zcu104_demo.ltx $csv trig pad_oe "eq8'bXXRXXXXX" > $csv.vivado.log 2>&1 ) & AP=$!
    for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
    grep -q ARMED $csv.vivado.log || { echo "STOP: ILA not armed before run 1"; kill $AP 2>/dev/null; exit 11; }
  fi
  ( timeout $((SECS + 60)) ssh $Z "cd ~/pe_b4e && sudo env PE_PRESET=1 PYTHONDONTWRITEBYTECODE=1 python3 -B usbfs_board.py images_b4e.json $SECS" > $O/03_logs/run_$k.board.txt 2>&1 ) & BP=$!
  # 11-27 13:1x (director): the PC side opens the device's hidraw so usbhid polls the interrupt IN endpoint like the sim host does
  #   (runs 1..5 of 12:59 saw seq 0 with no reader; the judge is unchanged, this is a harness change made before the next run)
  ( python3 -I $B/hidraw_reader.py 1209 0001 $((SECS - 4)) > $O/03_logs/run_$k.hidraw.txt 2>&1 ) & HP=$!
  timeout $((SECS / 2)) tail -f /dev/null       # the device is attached and configured by now (the host takes about 1 s)
  { lsusb -t; for dv in /sys/bus/usb/devices/*; do [ "$(cat $dv/idVendor 2>/dev/null)" = 1209 ] || continue
      echo "DEV $dv SPEED $(cat $dv/speed) PRODUCT $(cat $dv/idProduct) BCD $(cat $dv/bcdUSB 2>/dev/null)"
      for itf in $dv/*:1.0; do echo "DRIVER $(basename $(readlink -f $itf/driver) 2>/dev/null)"; done; done
    lsusb -v -d 1209:0001 2>/dev/null | grep -E "bcdUSB|idVendor|idProduct|bMaxPacketSize0|bInterfaceClass|bEndpointAddress|bInterval"; } > $O/03_logs/run_$k.sysfs.txt 2>&1
  wait $BP; wait $HP
  journalctl -k --since "$t" --no-pager 2>/dev/null | grep -iE "usb|hid|1209" > $O/03_logs/run_$k.kernel.txt
  echo "run $k: $(grep FINAL $O/03_logs/run_$k.board.txt) | $(tail -1 $O/03_logs/run_$k.hidraw.txt) | $(grep -E 'SPEED|DRIVER' $O/03_logs/run_$k.sysfs.txt | tr '\n' ' ')" | tee -a $O/03_logs/runs.txt
  if [ $k = 1 ]; then
    wait $AP; grep -E "ILA_DONE|ILA_NO_TRIGGER" $csv.vivado.log | tail -1
    [ -f $csv ] || { echo "STOP: run 1 ILA no capture (the overlap and turnaround checks need it)" | tee -a $O/03_logs/judge.txt; exit 11; }
    python3 $B/ila_usbfs.py $csv $M > $O/03_logs/ila_run1.txt 2>&1; ir=$?
    cat $O/03_logs/ila_run1.txt
    [ $ir = 0 ] || { echo "STOP: run 1 ILA DIFFERS ($(grep -oE 'ILA_USBFS_STOP [a-z ]+[0-9a-z ]*' $O/03_logs/ila_run1.txt | head -1)); runs 2..$REP not started (director 11-27)" | tee -a $O/03_logs/judge.txt; exit 11; }
  fi
  gate after $k
  timeout 3 tail -f /dev/null
done
# (6) judge
python3 $B/judge_b4e.py $O/03_logs | tee $O/03_logs/judge.txt
cat $O/03_logs/ila_run1.txt >> $O/03_logs/judge.txt
{ echo "== lsusb after"; lsusb; } > $O/03_logs/pc_after.txt 2>&1
grep -q "1209:0001" $O/03_logs/pc_after.txt && echo "NOTE: 1209:0001 still listed after the detach" | tee -a $O/03_logs/judge.txt
# (7) the pin gate ran after every run (gate after <k>)
echo RUN_B4E_END $O
