#!/bin/bash
# 정답을 아는 시험(SCK 상승 근처 자리 판)의 보드 실행기: G474 가 SCK 상승 근처에서 숨긴 설정을 칩이 스스로 찾은 창으로 맞히는지 잼 (첫 시험 run_ka.sh 에서 이름, 횟수, 등록문만 바꿈)
# usage: PRECHECK_ONLY=1 bash run_ka.sh   (board untouched)   |   KA_DEV=<n> bash run_ka.sh   (open settings only, before the registration)   |   KA_GO=1 bash run_ka.sh   (the registered run; stop early: touch <O>/run_main/STOP)
set -u
R=<work>
K=$R/GATE/v3v4_20261222/board_k3b_v4_20261224; KR=$(cd "$(dirname "$0")" && pwd)   # K: k3b_board.py (board side, unchanged), KR: this folder
NTRIAL=${NTRIAL:-5000}; DEV=${KA_DEV:-}; export KA_DEV=$DEV   # hidden trials of the registered run; the development run has none
W=$R/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03   # v4: the new bit, not built yet (README_PREP.md 1)
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=<home>/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Z=${ZCU_HOST:-<account>@<address>}
IMG_MAIN=$W/pel_auto/images_pel_auto2.json                 # the chip firmware of K3b, byte for byte
HOSTBIN=$KR/g474_ka/g474_ka.bin; PREREG=$KR/PREREG_known_answer_zone.md
stop() { echo "KA_STOP $*"; exit ${2:-2}; }

# ---- 1. checks without the board
want() { [ "$(sha256sum < "$1" | cut -c1-16)" = "$2" ] || stop "$1 is not $2"; }
want $IMG_MAIN fd7b79cc6a92e1cb
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
grep -q "^j87_8 .* LIVE .*g_pad\[3\]" $B/oe_check_e3.txt || stop "j87_8 is not a LIVE output in the OE check (the chip could not drive MISO)"
python3 $B/contention_check_k3b.py --fw spi_master --presets 0 --bits map1c,k3b > /dev/null || stop "contention (spi_master)" 10
python3 $B/contention_check_k3b.py --bits map1c,k3b,health_input,idle > /dev/null || stop "contention (all presets)" 10
for pn in pad_in; do grep -q "\"name\": \"$pn\"" $B/$LTXF || stop "probe $pn not in $LTXF"; done
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for a in $KR/PREREG_known_answer_zone_ADD*.md; do [ ! -e "$a" ] || [ -f "$a.ots" ] || stop "$a not stamped"; done
  for f in $IMG_MAIN $HOSTBIN $KR/run_ka.sh $KR/ka_common.py $KR/ka_loop.py $KR/judge_ka.py $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $K/k3b_board.py $B/$BITF; do
    [ -f $PREREG.ots ] || break
    cat $PREREG $KR/PREREG_known_answer_zone_ADD*.md 2>/dev/null | grep -q "$(sha256sum < $f | cut -c1-64)" || stop "$(basename $f) differs from $(basename $PREREG)"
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
O=$R/40_BOARD_EVIDENCE_20261119/known_answer_zone${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
cp $0 $KR/ka_common.py $KR/ka_loop.py $KR/judge_ka.py $PREREG* $KR/PREREG_known_answer_zone_ADD*.md* $KR/g474_ka/main_ka.c $KR/g474_ka/ka_core.h $HOSTBIN $K/k3b_board.py $IMG_MAIN $O/05_scripts/ 2>/dev/null
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') known_answer_zone pid $$ (stop: touch $O/run_main/STOP)" > /tmp/jane_zcu104.owner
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
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before known_answer_zone $BITMD5" || stop "pin gate before" 9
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
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $K/k3b_board.py $IMG_MAIN $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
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
board_up() {   # board_up <key> <seconds> [off]
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1   # r4: an old READY file is not this image
  ( ZCU_HOST=$Z ZE_TIMEOUT=$(( $2 + 120 )) bash $ZE mmio pe_k3b python3 -B k3b_board.py $(basename $3) $1 $2 ${4:-} >> $O/03_logs/board_$1.txt 2>&1 & )
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $1 ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; sleep 3; }
# 4.6 measurement: one load of the chip firmware; 64 open settings, then the hidden trials (development: open settings only)
board_up pel_auto2 1700 $IMG_MAIN || { sleep 20; board_up pel_auto2 1700 $IMG_MAIN; } || stop "board not ready twice"
timeout 1650 python3 -B $KR/ka_loop.py $VCP $O/run_main $NTRIAL $CUR > $O/run_main/loop.out 2>&1; echo "LOOP_RC $?" >> $O/run_main/loop.out
tail -25 $O/run_main/loop.out | tee -a $RES
board_down
python3 -B $KR/judge_ka.py --tsv $O/run_main/trials.tsv $O/run_main/vcp.txt.gz > $O/run_main/judge.txt 2>&1
if [ -n "$DEV" ]; then grep -v "^KA_JUDGE" $O/run_main/judge.txt | tee -a $RES; else tee -a $RES < $O/run_main/judge.txt; fi
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# 4.8 idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after known_answer_zone $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "KA_BOARD_DONE $O $([ -n "$DEV" ] && echo development || grep -o 'KA_JUDGE [A-Z_]*' $RES | tail -1)" | tee -a $RES
