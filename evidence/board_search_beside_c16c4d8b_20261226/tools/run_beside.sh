#!/bin/bash
# 찾기 옆 세 하트 시험의 보드 실행기: 봉인 시험(run_ka.sh)의 안전 장치를 그대로 두고, 혼자 64 개, capture 네 번, 네 하트 함께 봉인 시험 순서로 돌린 뒤 두 판정기를 부름
# usage: PRECHECK_ONLY=1 bash run_beside.sh   (board untouched)   |   KA_GO=1 bash run_beside.sh   (the registered run; stop early: touch <O>/run_main/STOP)
# Changed from run_ka.sh: the sealed tools come from KA (unchanged), the board script is beside_board.py, PREREG and hash list, section 4.6.
set -u
R=<work>
# KR: this folder. KA: the sealed test (ka_common.py, ka_loop.py, judge_ka.py, g474_ka/), used unchanged
KR=$(cd "$(dirname "$0")" && pwd)
KA=$R/GATE/v3v4_20261222/board_known_answer_20261225
NTRIAL=${NTRIAL:-10000}; DEV=${KA_DEV:-}; export KA_DEV=$DEV   # hidden trials of the registered run; the development run has none
W=$R/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03   # v4: the new bit, not built yet (README_PREP.md 1)
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
# the programmer path, the ST-LINK serial and the board address are taken from the sealed run_ka.sh (not written here)
CLI=$(sed -n 's/^CLI=//p' $KA/run_ka.sh)
SN=$(sed -n 's/^SN=\([0-9A-F]*\);.*/\1/p' $KA/run_ka.sh); VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Z=${ZCU_HOST:-$(sed -n 's/^Z=${ZCU_HOST:-\(.*\)}$/\1/p' $KA/run_ka.sh)}
IMG_MAIN=$W/pel_auto/images_pel_auto2.json                 # the chip firmware of K3b, byte for byte
HOSTBIN=$KA/g474_ka/g474_ka.bin; PREREG=$KR/PREREG_search_beside_board.md
IMGB=$KR/images_beside.json
stop() { echo "KA_STOP $*"; exit ${2:-2}; }

# ---- 1. checks without the board
want() { [ "$(sha256sum < "$1" | cut -c1-16)" = "$2" ] || stop "$1 is not $2"; }
want $IMG_MAIN fd7b79cc6a92e1cb
want $IMGB f67d0b936309bc13
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
grep -q "^j87_8 .* LIVE .*g_pad\[3\]" $B/oe_check_e3.txt || stop "j87_8 is not a LIVE output in the OE check (the chip could not drive MISO)"
python3 $B/contention_check_k3b.py --fw spi_master --presets 0 --bits map1c,k3b > /dev/null || stop "contention (spi_master)" 10
python3 $B/contention_check_k3b.py --bits map1c,k3b,health_input,idle > /dev/null || stop "contention (all presets)" 10
for pn in pad_in; do grep -q "\"name\": \"$pn\"" $B/$LTXF || stop "probe $pn not in $LTXF"; done
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for a in $KR/PREREG_search_beside_board_ADD*.md; do [ ! -e "$a" ] || [ -f "$a.ots" ] || stop "$a not stamped"; done
  for f in $IMG_MAIN $IMGB $HOSTBIN $KR/run_beside.sh $KR/beside_board.py $KR/beside_seq.py $KR/judge_search_beside.py $KR/count2_beside.py $KR/prediction_beside_board.json $KA/ka_common.py $KA/ka_loop.py $KA/judge_ka.py $KA/g474_ka/main_ka.c $KA/g474_ka/ka_core.h $B/$BITF; do
    [ -f $PREREG.ots ] || break
    cat $PREREG $KR/PREREG_search_beside_board_ADD*.md 2>/dev/null | grep -q "$(sha256sum < $f | cut -c1-64)" || stop "$(basename $f) differs from $(basename $PREREG)"
  done
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PRECHECK_PASS run_ka bit $(md5sum < $B/$BITF | cut -c1-32) host $(sha256sum < $HOSTBIN | cut -c1-16) (board, G474 and VCP untouched)"; exit 0
fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
[ -n "${KA_GO:-}$DEV" ] || stop "KA_GO not set: the director starts the board run"

# ---- 2. board
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/search_beside${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main $O/run_solo
cp $0 $KA/ka_common.py $KA/ka_loop.py $KA/judge_ka.py $PREREG* $KR/PREREG_search_beside_board_ADD*.md* $KA/g474_ka/main_ka.c $KA/g474_ka/ka_core.h $HOSTBIN $KR/beside_board.py $KR/beside_seq.py $KR/judge_search_beside.py $KR/count2_beside.py $KR/prediction_beside_board.json $IMGB $IMG_MAIN $O/05_scripts/ 2>/dev/null
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') search_beside pid $$ (stop: touch $O/run_main/STOP)" > /tmp/jane_zcu104.owner
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t$(date '+%F %T')\t/" >> $CUR; sleep 60; done; }   # epoch, time, VCCINT mA, 3.3 V mA, PL temperature raw, regulator temperature mC
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # ADD2: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL in RESULT_lines.txt
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src 2>/dev/null | cut -c1-64)" = $G474_ORIG_SHA ] || src=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src | cut -c1-64)" = $G474_ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  timeout 2 tail -f /dev/null
  bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  echo "G474_RESTORE OK $(basename $(dirname $(dirname $src)))/03_logs/g474_flash_before.bin verified, HOLD" | tee -a $RES; }
restore() { [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=; if [ $CHIP_ON = 1 ]; then ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END" 2>/dev/null; sleep 2
              ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f /tmp/jane_zcu104.owner; }
trap restore EXIT
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before search_beside $BITMD5" || stop "pin gate before" 9
# 4.2 G474 flash backup, 4.3 flash the host firmware and verify, 4.4 pins as main_ka.c sets them (SWD register reads)
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
$CLI -c port=SWD sn=$SN -w $HOSTBIN 0x08000000 -v -rst > $O/03_logs/g474_flash.log 2>&1 || stop "G474 flash or verify"
sleep 1
$CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 4 -r32 0x48000020 4 > $O/03_logs/g474_regs.log 2>&1 || stop "G474 register read"
python3 - $O/03_logs/g474_regs.log > $O/03_logs/g474_pins.txt <<'EOF'; PRC=$?
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
moder, afrl = v[:2]
m = lambda k: (moder >> 2 * k) & 3
ok = m(4) == 1 and m(5) == 2 and m(6) == 0 and m(7) == 1 and (afrl >> 20) & 0xF == 1
print("G474_PINS MODER %08x (PA4 %d PA5 %d PA6 %d PA7 %d) AFRL %08x (PA5 AF%d) -> %s" % (moder, m(4), m(5), m(6), m(7), afrl, (afrl >> 20) & 0xF, "OK" if ok else "NOT OK"))
sys.exit(0 if ok else 1)
EOF
tee -a $RES < $O/03_logs/g474_pins.txt; [ $PRC = 0 ] || stop "G474 pins are not as main_ka.c sets them (PA6 must be an input)"
# 4.5 bit with PADS bit 18 off; J87-8 level through the ILA (pad_in[3])
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $KR/beside_board.py $KR/beside_seq.py $IMG_MAIN $IMGB $Z:pe_k3b/ && ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/beside_*.jsonl" && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon "/home/${Z%@*}/pe_k3b/zcu104_demo.bit" chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now > $O/03_logs/ila_s1.txt 2>&1 )
python3 - $O/04_capture_data/s1_idle.csv <<'EOF' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 else 1)
EOF
board_up() {   # board_up <key> <seconds> <images json> <mode: solo | together>
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1   # r4: an old READY file is not this image
  ( ZCU_HOST=$Z ZE_TIMEOUT=$(( $2 + 120 )) bash $ZE mmio pe_k3b python3 -B beside_board.py $(basename $3) $4 $1 $2 beside_$4.jsonl >> $O/03_logs/board_$4.txt 2>&1 & )
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $1 ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; sleep 3; }
board_end() {   # board_end <mode>: END file, then wait for the board script's last line (the end capture and STATUS come after END)
  board_down
  for i in $(seq 60); do grep -q "K3B_BOARD_END" $O/03_logs/board_$1.txt 2>/dev/null && return 0; sleep 1; done; return 1
}
# 4.6 measurement (PREREG_search_beside_board.md 3.2)
# (a) hart 0 alone with the sealed image: the 64 open settings of rule R2, no hidden trial
board_up pel_auto2 300 $IMG_MAIN solo || { sleep 20; board_up pel_auto2 300 $IMG_MAIN solo; } || stop "board not ready twice (solo)"
timeout 280 python3 -B $KA/ka_loop.py $VCP $O/run_solo 0 $CUR > $O/run_solo/loop.out 2>&1; echo "LOOP_RC $?" >> $O/run_solo/loop.out
tail -3 $O/run_solo/loop.out | tee -a $RES
board_end solo || stop "solo board script did not end"
# (b) four capture runs, the G474 idle and PADS bit 18 off
for r in joint solo_uart solo_i2c ctl_nop; do
  ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE mmio pe_k3b python3 -B beside_board.py images_beside.json cap $r beside_cap_$r.jsonl >> $O/03_logs/board_cap.txt 2>&1 || stop "capture run $r"
done
grep "BESIDE_CAP" $O/03_logs/board_cap.txt | tee -a $RES
# (c) all four harts: capture, PADS bit 18, READY, the sealed test with the refill rounds, END, capture, STATUS
board_up beside 1700 $IMGB together || { sleep 20; board_up beside 1700 $IMGB together; } || stop "board not ready twice (together)"
timeout 1650 python3 -B $KA/ka_loop.py $VCP $O/run_main $NTRIAL $CUR > $O/run_main/loop.out 2>&1; echo "LOOP_RC $?" >> $O/run_main/loop.out
tail -25 $O/run_main/loop.out | tee -a $RES
board_end together || echo "NOTE: together board script did not print its end line within 60 s" | tee -a $RES
scp -q "$Z:pe_k3b/beside_*.jsonl" $O/04_capture_data/ || stop "copy of the board logs"
python3 -B $KA/judge_ka.py --tsv $O/run_main/trials.tsv $O/run_main/vcp.txt.gz > $O/run_main/judge.txt 2>&1
if [ -n "$DEV" ]; then grep -v "^KA_JUDGE" $O/run_main/judge.txt | tee -a $RES; else tee -a $RES < $O/run_main/judge.txt; fi
C4=$O/04_capture_data
python3 -B $KR/judge_search_beside.py --pred $KR/prediction_beside_board.json --images $IMGB --together $C4/beside_together.jsonl \
  --cap $C4/beside_cap_joint.jsonl --cap $C4/beside_cap_solo_uart.jsonl --cap $C4/beside_cap_solo_i2c.jsonl --cap $C4/beside_cap_ctl_nop.jsonl \
  --ka-solo $O/run_solo/vcp.txt.gz --ka-joint $O/run_main/vcp.txt.gz --ka-judge $O/run_main/judge.txt > $O/judge_beside.txt 2>&1
python3 -B $KR/count2_beside.py $KR/prediction_beside_board.json $C4/beside_together.jsonl $O/run_solo/vcp.txt.gz $O/run_main/vcp.txt.gz $O/run_main/judge.txt \
  $C4/beside_cap_joint.jsonl $C4/beside_cap_solo_uart.jsonl $C4/beside_cap_solo_i2c.jsonl $C4/beside_cap_ctl_nop.jsonl > $O/count2_beside.txt 2>&1
tee -a $RES < $O/judge_beside.txt; tail -1 $O/count2_beside.txt | tee -a $RES
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# 4.8 idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after search_beside $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "BESIDE_BOARD_DONE $O $(grep -o 'KA_JUDGE [A-Z_]*' $RES | tail -1) $(grep -o 'BESIDE_JUDGE [A-Z]*' $RES | tail -1) $(grep -o 'COUNT2 [A-Z]*' $RES | tail -1)" | tee -a $RES
