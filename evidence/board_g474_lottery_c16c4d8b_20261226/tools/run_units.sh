#!/bin/bash
# 추첨으로 뽑힌 프로토콜 다섯과 PS/2 를 칩이 G474 의 하드웨어 장치·공개 드라이버와 실제 선으로 주고받는 시험의 보드 실행기(등록 시험의 run_units.sh 사본): 시험 목록(TSV)의 줄마다 G474 프로그램을 쓰고, 칩에 프로그램을 올리고, PC 스크립트로 잼
# usage: PLAN=<tsv> PRECHECK_ONLY=1 bash run_units.sh   (board untouched)   |   PLAN=<tsv> UNITS_DEV=1 bash run_units.sh   (development, no verdict)
#        PLAN=<registered tsv> UNITS_GO=1 bash run_units.sh   (the registered run)
# plan columns (tab): part, G474 program (ps2 | mbus | stk | ds1302 | hdq | psx), board script, images file, key, seconds, board arguments or -, PC script, PC arguments or -
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
KR=$(cd "$(dirname "$0")" && pwd); DEV=${UNITS_DEV:-}; PLAN=$(realpath "${PLAN:?PLAN=<tsv>}")
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=/home/th/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
Z=${ZCU_HOST:-<board>}; PREREG=$KR/PREREG_lottery_g474.md
stop() { echo "UNITS_STOP $*"; exit ${2:-2}; }

# ---- 1. checks without the board
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
[ "$(md5sum < $B/$BITF | cut -c1-8)" = c16c4d8b ] || stop "the bit is not c16c4d8b"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
mapfile -t ROWS < <(grep -v '^#' "$PLAN" | grep -v '^$'); [ ${#ROWS[@]} -gt 0 ] || stop "no row in $PLAN"
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p g bs js key sec ba ps pa <<< "$r"
  [ -n "${pa:-}" ] || stop "row $p has not nine columns"
  [ -s $KR/g474/build/g474_uart_scope3_unit_flash.bin ] || stop "no uart_scope3 image (the sleep of the second board)"
  [ -s $KR/g474/build/g474_${g}_unit_flash.bin ] && [ -s $KR/board/$bs ] && [ -s $KR/$js ] && [ -s $KR/pc/$ps ] || stop "row $p: a file is missing"
  python3 -I -c "import json, sys; sys.exit(0 if sys.argv[2] in json.load(open(sys.argv[1])) else 1)" $KR/$js $key || stop "row $p: no key $key in $js"
done
FILES="$PLAN $KR/run_units.sh $B/$BITF $(ls $KR/g474/build/*_flash.bin $KR/g474/*.c $KR/g474/*.cpp $KR/g474/*.h $KR/s3_lock.cfg $KR/board/*.py $KR/pc/*.py $KR/pc/*.c $KR/pc/build/mbus_tool $KR/third_party/hdq_python/hdq.py $KR/chip/*.pe $KR/images_*.json $KR/judge_units.py $KR/judge_lottery5.py 2>/dev/null | tr '\n' ' ')"
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then for f in $FILES; do grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_units ${#ROWS[@]} rows of $(basename $PLAN), bit c16c4d8b (board, G474 and VCP untouched)"; exit 0; fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
[ -n "${UNITS_GO:-}$DEV" ] || stop "UNITS_GO not set: the director starts the board run"

# ---- 2. board
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/g474_lottery${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
for f in $FILES; do case $f in *.bit) ;; *) cp $f $O/05_scripts/ ;; esac; done
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') g474_units pid $$" > /tmp/jane_zcu104.owner
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; sleep 10; done; }
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # as run_ka.sh ADD2: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL in RESULT_lines.txt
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
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before g474_units $BITMD5" || stop "pin gate before" 9
# G474: flash backup (must be the original f9c168c2), the host program written and verified, then every pin of the shared lines analog
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
G474_NOW=
flash_unit() {   # flash_unit <program>: the program written and verified, every pin of the shared lines analog, one answer on the VCP
  [ "$G474_NOW" = "$1" ] && return 0
  local bin=$KR/g474/build/g474_$1_unit_flash.bin
  $CLI -c port=SWD sn=$SN -w $bin 0x08000000 -v -rst > $O/03_logs/g474_flash_$1.log 2>&1 && grep -q "Download verified successfully" $O/03_logs/g474_flash_$1.log || { echo "G474 $1: write or verify failed"; return 1; }
  sleep 1
  $CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 1 -r32 0x48000400 1 > $O/03_logs/g474_regs_$1.log 2>&1 || { echo "G474 $1: register read failed"; return 1; }
  python3 - $O/03_logs/g474_regs_$1.log $1 <<'EOF' | tee -a $RES
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
ma, mb = v[:2]; m = lambda r, k: (r >> 2 * k) & 3
pa = {k: m(ma, k) for k in (4, 5, 6, 7, 8, 9, 10, 15)}; pb = {k: m(mb, k) for k in (3, 5, 13)}
ok = all(x == 3 for x in pa.values()) and all(x == 3 for x in pb.values()) and m(ma, 13) == 2 and m(ma, 14) == 2
print("G474_PINS %s MODER_A %08x MODER_B %08x: shared-line pins analog %s, PA13/PA14 SWD %d %d -> %s" % (sys.argv[2], ma, mb, pa | {"B%d" % k: x for k, x in pb.items()}, m(ma, 13), m(ma, 14), "OK" if ok else "NOT OK"))
EOF
  tail -1 $RES | grep -q -- '-> OK$' || { echo "G474 $1: pins not all analog"; return 1; }
  python3 - $VCP $1 <<'EOF' | tee -a $RES
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=3); time.sleep(0.2); s.reset_input_buffer()
c, tag = {"uart_scope3": (b"ustat\n", "U_"), "uart": (b"ustat\n", "U_"), "can": (b"cstat\n", "C_"), "i2c": (b"istat\n", "I_"), "spi": (b"sstat\n", "S_"), "lin": (b"lstat\n", "L_"), "card": (b"kstat\n", "K_"), "smbt": (b"bstat\n", "B_"), "dmx": (b"dstat\n", "D_"), "modbus": (b"mstat\n", "M_"), "spic": (b"ystat\n", "Y_"), "ps2": (b"hello\n", "P_ERR"), "mbus": (b"hello\n", "MB_ERR"), "stk": (b"hello\n", "S_ERR"), "ds1302": (b"hello\n", "D_ERR"), "hdq": (b"hello\n", "H_ERR"), "psx": (b"hello\n", "X_ERR")}[sys.argv[2]]; s.write(c)
for _ in range(4):
    r = s.readline().decode(errors="replace").strip()
    if r.startswith(tag): print("G474_HELLO", sys.argv[2], r); sys.exit(0)
print("G474_HELLO", sys.argv[2], "NONE")
EOF
  tail -1 $RES | grep -q 'NONE$' && { echo "G474 $1: no answer on the VCP"; return 1; }
  G474_NOW=$1; return 0; }
IFS=$'\t' read -r _ g _ <<< "${ROWS[0]}"; flash_unit $g || stop "G474 program $g (first)"     # before the bit is loaded: from here on the G474 drives no shared line by itself
# chip: bit with PADS bit 18 off, J87-8 (S1) not driven by the chip (ILA pad_in[3] constant)
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $KR/board/*.py $KR/images_*.json $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
for t in 1 2 3; do       # Vivado's cs_server does not start every time: then there is no file and nothing was measured, and the capture is tried again
  ( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now >> $O/03_logs/ila_s1.txt 2>&1 )
  [ -s $O/04_capture_data/s1_idle.csv ] && break; echo "ILA_NO_FILE try $t of 3" | tee -a $RES; timeout 30 tail -f /dev/null
done
[ -s $O/04_capture_data/s1_idle.csv ] || stop "no capture of J87-8 in three tries (tool error)" 5
python3 - $O/04_capture_data/s1_idle.csv <<'EOF' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 and vals.count(1) == len(vals) else 1)
EOF
# ---- the bench: a second board (STM32F446) is on the same four lines. Its debug port is put back in JTAG before the first row and after the rows that clock S3;
# for the programs that do not use S3 the debugger sets PA4 (on S3) to low and locks it, checked at the start and the end of each program (the functions of the 8-hour run, soak3)
# programs that drive S3 themselves: ds1302 (PA4, SCLK), psx (PB3, CLK), uart_scope3 (SWCLK)
S3_FREE=" ds1302 psx uart_scope3 "
PREV_G=
S3_ON=
s3_regs() {   # s3_regs <log> <CLI commands...>: one HOTPLUG call of the CLI, its output appended to <log>
  local log=$1; shift; $CLI -c port=SWD sn=$SN mode=HOTPLUG "$@" >> $log 2>&1; }
s3_check() {   # s3_check <log> <program> <START|END>: the last MODER_A, ODR_A and LCKR_A of the log must show PA4 output (01), low and locked; one line S3_LOW
  python3 - $1 $2 $3 <<'PYEOF' | tee -a $RES
import re, sys
v = {}
for a, x in re.findall(r"0x(48000000|48000014|4800001C)\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read()): v[a] = int(x, 16)
mo, od, lk = (v.get(a) for a in ("48000000", "48000014", "4800001C"))
ok = None not in (mo, od, lk) and (mo >> 8 & 3) == 1 and not od >> 4 & 1 and lk & 0x10010 == 0x10010
h = lambda x: "-" if x is None else "%08x" % x
print("S3_LOW %s %s %s MODER_A %s ODR_A %s LCKR_A %s: %s" % (sys.argv[2], sys.argv[3], "OK" if ok else "FAIL", h(mo), h(od), h(lk),
      "PA4 output, low and locked" if ok else "PA4 not a locked output at low"))
sys.exit(0 if ok else 1)
PYEOF
  [ ${PIPESTATUS[0]} = 0 ]; }
P_IDE=/home/th/85_st/stm32cubeide_2.2.0/plugins
OCD=$P_IDE/com.st.stm32cube.ide.mcu.externaltools.openocd.linux64_2.4.500.202604080855/tools/bin/openocd
OCS=$P_IDE/com.st.stm32cube.ide.mcu.debug.openocd_2.3.400.202606220929/resources/openocd/st_scripts
s3_low() {   # s3_low <program>: PA4 push-pull output at low, its settings locked until the next reset (s3_lock.cfg; RM0440 9.4.8), checked; S3_ON = program
  case "$S3_FREE" in *" $1 "*) echo "S3_LOW $1 skipped (the program drives S3 itself)" | tee -a $RES; return 0;; esac
  local log=$O/03_logs/g474_s3_$1.log
  S3_LOCK_SN=$SN timeout 30 $OCD -s $OCS -f $KR/s3_lock.cfg > $log 2>&1 || { echo "S3_LOW $1 START FAIL (OpenOCD, $(basename $log))" | tee -a $RES; return 1; }
  s3_regs $log -r32 0x48000000 1 -r32 0x48000014 1 -r32 0x4800001C 1 || { echo "S3_LOW $1 START FAIL (register read)" | tee -a $RES; return 1; }
  s3_check $log $1 START && S3_ON=$1; }
s3_end() {   # s3_end <where>: after the last row of a unit, before the next image is written: PA4 must still be a locked output at low
  [ -n "$S3_ON" ] || return 0
  local log=$O/03_logs/g474_s3_$S3_ON.log p=$S3_ON; S3_ON=
  s3_regs $log -r32 0x48000000 1 -r32 0x48000014 1 -r32 0x4800001C 1 || { echo "S3_LOW $p END FAIL (register read, $1)" | tee -a $RES; return 1; }
  s3_check $log $p END; }
f446_sleep() {   # f446_sleep <where>: the uart_scope3 program sends SWD to JTAG to the F446 ("f446 jtag 10 7") and DPIDR must stay unanswered 10 of 10
  s3_end "before the F446 sleep" || return 1
  flash_unit uart_scope3 || return 1
  python3 - $VCP "$1" <<'PYEOF' | tee -a $RES
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=0.5); time.sleep(0.2); s.reset_input_buffer(); s.write(b"f446 jtag 10 7\n"); end, r = time.time() + 15, ""
while time.time() < end and not r.startswith("U_F446"):
    r = s.readline().decode(errors="replace").strip()
d = dict(x.split("=", 1) for x in r.split() if "=" in x)
ok = r.startswith("U_F446 mode=jtag") and d.get("ok") == "0" and d.get("ack_bad") == "10"
print("F446_SLEEP %s %s %s" % (sys.argv[2], "OK" if ok else "FAIL", r or "no answer"))
sys.exit(0 if ok else 1)
PYEOF
  [ ${PIPESTATUS[0]} = 0 ]; }
BPID=
board_up() {   # board_up <part> <script> <images> <key> <seconds> <args...>: the board script in the background until K3B_READY names the key
  local name=$1 bs=$2 js=$3 key=$4 sec=$5; shift 5
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1
  ZCU_HOST=$Z ZE_TIMEOUT=$(( sec + 120 )) bash $ZE mmio pe_k3b python3 -B $bs $js $key $sec "$@" >> $O/03_logs/board_$name.txt 2>&1 & BPID=$!
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $key ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; for i in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done; }
part() {   # part <the nine columns of a row>
  local name=$1 g=$2 bs=$3 js=$4 key=$5 sec=$6 ba=$7 ps=$8 pa=$9; [ "$ba" = - ] && ba=; [ "$pa" = - ] && pa=
  if [ -z "$PREV_G" ] || { [ "$PREV_G" != "$g" ] && case " ds1302 psx " in *" $PREV_G "*) true ;; *) false ;; esac; }; then f446_sleep "before $name" || stop "F446 not put back in JTAG (before $name)"; fi
  local was=$G474_NOW; if [ "$was" != "$g" ]; then s3_end "before $name" || stop "S3 was not low at the end of the program (before $name)"; fi
  flash_unit $g || stop "G474 program $g ($name)"
  if [ "$was" != "$g" ]; then s3_low $g || stop "S3 not held low ($name)"; fi
  PREV_G=$g
  board_up $name $bs $(basename $js) $key $sec $ba || { sleep 20; board_up $name $bs $(basename $js) $key $sec $ba; } || stop "board not ready twice ($name)"
  timeout $sec python3 -B $KR/pc/$ps $VCP $O/run_main/$name.txt $pa > $O/run_main/$name.out 2>&1; echo "PART $name rc $? $(tail -1 $O/run_main/$name.txt 2>/dev/null | cut -c1-200)" | tee -a $RES
  board_down; sed "s/^/BOARD $name /" $O/03_logs/board_$name.txt | tail -n 12 | cut -c1-260 | tee -a $RES
}
# ---- 3. measurement
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p g bs js key sec ba ps pa <<< "$r"; part "$p" "$g" "$bs" "$js" "$key" "$sec" "$ba" "$ps" "$pa"; done
s3_end "end of the list" || stop "S3 was not low at the end of the last program"
[ -n "$DEV" ] || python3 -B $KR/judge_units.py $PLAN $O | tee $O/judge.txt | tee -a $RES
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# ---- 4. idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after g474_units $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "UNITS_DONE $O $([ -n "$DEV" ] && echo development || grep -o 'UNITS_JUDGE [A-Z]*' $RES | tail -1)" | tee -a $RES
