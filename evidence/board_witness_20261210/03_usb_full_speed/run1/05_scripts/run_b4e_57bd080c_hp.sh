#!/bin/bash
# 6.1 사본(57bd080c 칩, ZCU104 60158602): run_b4e.sh 를 pb 모드만 남기고 이미지(이 폴더 images_b4e.json, board_57bd080c 의 usb_fs_pb.pe)와 보드 호스트(board_57bd080c 의 pe_demo.py, pehost)만 바꾼 실행기. 판정기·ILA·hidraw·접촉 검사는 원본 폴더 것을 그대로 씀
# usage: B4E_MODE=old|pb [B4E_REP=5] [B4E_SECS=20] PIN_GATE_KEY=board1_usbfs_s1m9u PIN_GATE_MASK='J87-6 J55-6 J87-1 J87-3 J55-4' run_b4e.sh <b8d62230 bit build dir>   (director runs it after the user's rewiring; the bit needs BIT_ACCEPTED_<md5>)
set -u
source /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/chip_guard.sh   # 11-30: MMIO in the trap only when the PL really holds the chip bit
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh   # 11-30 single exec path: the PL load and the chip MMIO (also the write-only trap cleanup) go through it (board lock + load record)
B=$R/BOARD_STAGE_b8d62230/b4e; F6=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261210/b4e
MODE=${B4E_MODE:?B4E_MODE old or pb}; case $MODE in pb) BSCRIPT=usbfs_board_pb.py; IMG=usb_fs_pb;; *) echo "B4E_MODE pb only (4e has no pe_usb_fs)"; exit 2;; esac
M=$R/MORNING_RETEST_20261126
PH=$R/PMOD_HEALTH_20261125
BIT=$(cd "${1:?bit build dir}" && pwd)
BITMD5=$(md5sum < $BIT/zcu104_demo.bit | cut -c1-8)
MAP=$(basename $BIT | sed 's/^zcu104_demo_//')   # zcu_exec map name = the bit folder name
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT
grep -q "board_planA_c19a351a" $BIT/built_from.txt || { echo "STOP: the bit is not built from the plan A tree"; exit 2; }
Z=${ZCU_HOST:-xilinx@<private address>}
REP=${B4E_REP:-5}; SECS=${B4E_SECS:-20}
# new wiring = new pin gate key; J55-4/6 carry the PC host (D+ pull-up, host resets on an attached line) and J87-1/3 the KD240: logged, not judged
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_usbfs}
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}
O=$R/40_BOARD_EVIDENCE_20261119/b4e_${MODE}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $B/*.py $B/*.txt $F6/*.py $F6/images_b4e.json $O/05_scripts/ 2>/dev/null
python3 - $F6/images_b4e.json $R/07_WT/board_57bd080c $IMG <<'PYEOF' || { echo "STOP: images_b4e.json is not the 57bd080c $IMG"; exit 2; }
import hashlib, json, os, sys
im = json.load(open(sys.argv[1]))[sys.argv[3]]
assert hashlib.sha256(open(os.path.join(sys.argv[2], im["src"]), encoding="utf8").read().encode()).hexdigest() == im["src_sha256"]
print("IMAGE_SRC_OK")
PYEOF
md5sum $BIT/zcu104_demo.bit $F6/images_b4e.json /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $B/usbfs_prediction_10a3853f.txt | tee $O/03_logs/md5.txt
# 11-27 17:4x (director): the MMIO detach only while the chip bit is in the PL (CHIP_ON); after a gate the PL holds health_pd,
#   which has no AXI slave there, and an MMIO then hangs the PS (17:31 and 14:28 stops). Otherwise only idle_board.
CHIP_ON=0
restore() { [ $CHIP_ON = 1 ] || echo "RESTORE_NO_MMIO (the PL does not hold the chip bit)" >> $O/03_logs/restore.txt
            [ $CHIP_ON = 1 ] && chip_guard $Z pe_b4e $BITMD5 >> $O/chip_guard.log 2>&1 && ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_b4e env PE_PRESET=1 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.usb_detach(True); c.stop(); print('DETACHED')" >> $O/03_logs/restore.txt 2>&1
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
  bash $PH/pin_gate_wait.sh base $PIN_GATE_KEY "first baseline after the usbfs rewiring 11-27 (D+ 1.5k, 33 ohm, no 220 pF; G474 HOLD); wiring confirmed: $USBFS_WIRING_CONFIRMED" || { echo "STOP: pin gate base"; exit 9; }
fi
timeout 120 ssh $Z "mkdir -p ~/pe_b4e/pehost" && scp -q /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $Z:pe_b4e/ && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_b4e/pehost/ || exit 4
scp -q $BIT/zcu104_demo.bit $B/usbfs_board_pb.py $F6/images_b4e.json $Z:pe_b4e/ || exit 4
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
# gate <when> <k>: a change stops at once (pin_gate.sh itself loads the idle bit on PIN_CHANGED; the trap detaches too)
gate() { CHIP_ON=0; bash $PH/pin_gate_wait.sh gate $PIN_GATE_KEY "$1 run_b4e $BITMD5 run $2 (usbfs wiring, G474 HOLD)" || { echo "STOP: PIN_CHANGED or gate error $1 run $2"; exit 9; }; }
# load: the gate replaced the bit with the health bits, so every run loads the bit again and sets the detach (SE0) before anything else
load() {
  # 11-30: md5, zcu_exec loadon (BS_LOADED, then BIT_LOADED only on success), then the detach through zcu_exec mmio
  { timeout 60 ssh $Z "md5sum ~/pe_b4e/zcu104_demo.bit" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/xilinx/pe_b4e/zcu104_demo.bit chip $MAP && echo BIT_LOADED && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE mmio pe_b4e env PE_PRESET=1 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.usb_detach(True); print('DETACH_ON')"; } > $O/03_logs/load_$1.txt 2>&1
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
  ( ZCU_HOST=$Z ZE_TIMEOUT=$((SECS + 60)) bash $ZE mmio pe_b4e env PE_PRESET=1 PYTHONDONTWRITEBYTECODE=1 python3 -B $BSCRIPT images_b4e.json $SECS > $O/03_logs/run_$k.board.txt 2>&1 ) & BP=$!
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
