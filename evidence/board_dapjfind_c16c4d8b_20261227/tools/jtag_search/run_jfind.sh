#!/bin/bash
# (JTAG 찾기 시험: 칩이 OpenOCD 의 접속만 보고 TDO 를 바꾸는 때를 스스로 찾음, ../run_dap.sh 에서 만든 사본) 관문은 그대로이고, 시험 목록(TSV)의 모든 줄을 보드 스크립트 하나와 G474 이미지 하나로 이어서 돌리는 실행기
# usage: PLAN=<tsv> PRECHECK_ONLY=1 bash run_jfind.sh             checks only; board, debugger and serial line untouched
#        PLAN=<tsv> DAP_DEV=1 DRY=1 bash run_jfind.sh             the whole way, but every command for the board, the debugger and the serial line is printed, not run
#        PLAN=plan_jfind_dev.tsv DAP_DEV=1 bash run_jfind.sh      development run (judged, no claim)
#        PLAN=plan_jfind.tsv DAP_GO=1 bash run_jfind.sh           the registered run, once
#        PLAN=<tsv> LIST_FILES=1 bash run_jfind.sh                the files that belong to a run, for make_prereg_jfind.py
# plan columns (tab): row name, key in images_jfind.json, -, clocks in kHz as asked for (comma), OpenOCD connections (map*: tests of each place), scans of ARM's list, USER exchanges, seed (hex), limit in s
set -u
R=<work>
KR=$(cd "$(dirname "$0")/.." && pwd); DEV=${DAP_DEV:-}; DRY=${DRY:-}; PLAN=$(realpath "${PLAN:?PLAN=<tsv>}")
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
OCD=$R/05_REFERENCE/dap_20261227/openocd_xpack_0.12.0-7/xpack-openocd-0.12.0-7/bin/openocd
CLI=<home>/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
Z=${ZCU_HOST:-<board>}; PREREG=$KR/jtag_search/PREREG_dap_jfind.md; IMG=$KR/jtag_search/images_jfind.json
exec 3>&1
stop() { echo "JFIND_STOP $1"; exit ${2:-2}; }
hw() { if [ -n "$DRY" ]; then { printf 'DRY'; printf ' %q' "$@"; echo; } >&3; else "$@"; fi; }       # a command for the board, the debugger or the serial line
sha() { sha256sum "$1" 2>/dev/null | cut -c1-64; }
got() { if [ -n "$DRY" ]; then { printf 'DRY   check:'; printf ' %q' "$@"; echo; } >&3; else "$@"; fi; }  # a check of what such a command brought

# ---- 1. checks without the board
mapfile -t ROWS < <(command grep -v '^#' "$PLAN" | command grep -v '^$'); [ ${#ROWS[@]} -gt 0 ] || stop "no row in $PLAN"
FILES="$PLAN $KR/jtag_search/run_jfind.sh $B/$BITF $OCD $KR/judge_dap.py $(ls $IMG $KR/chip/images_dap.json $KR/jtag_search/*.py $KR/jtag_search/*.pe $KR/search/find_bench.py $KR/g474/arm/*.[ch] $KR/g474/arm/m-profile/*.h $KR/g474/arm/LICENSE_CMSIS-DAP.txt $KR/g474/arm/SHA256SUMS \
  $KR/g474/DAP_config.h $KR/g474/dap_main.c $KR/g474/startup.c $KR/g474/g474_flash.ld $KR/g474/build.sh $KR/g474/build/dap_flash.bin $KR/g474/build/g474_uart_scope3_unit_flash.bin $KR/pc/*.py $KR/pc/jtag*.cfg $KR/pc/jtag*.tcl | tr '\n' ' ')"
for f in $FILES; do [ -s $f ] || stop "missing: ${f#$KR/}"; done
if [ -n "${LIST_FILES:-}" ]; then printf '%s\n' $FILES; exit 0; fi
[ "$(md5sum < $B/$BITF | cut -c1-8)" = c16c4d8b ] || stop "the bit is not c16c4d8b"
command grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
command grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
[ "$(sha $OCD)" = "$(cat $KR/pc/openocd.sha256 | cut -c1-64)" ] || stop "openocd is not the program of the xPack release (pc/openocd.sha256)"
W=$(mktemp -d <tmp>/dap_lists.XXXXXX) || stop "no temporary folder"; trap 'rm -rf $W' EXIT
NAMES=" "
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p key wire clocks con n ex seed sec more <<< "$r"
  [ -n "${sec:-}" ] && [ -z "${more:-}" ] || stop "row $p has not nine columns"
  case $wire in -) ;; *) stop "row $p: unknown wire $wire";; esac
  case $p in ctl_${key}[0-9]|map[0-9]|long[0-9]) ;; $key[0-9]|$key[0-9][0-9]) ;; *) stop "row $p: the name does not fit the key";; esac
  case "$NAMES" in *" $p "*) stop "two rows $p";; esac; NAMES="$NAMES$p "
  [ $sec -le 600 ] || stop "row $p: more than 600 s"
  python3 -I -c "import json, sys; sys.exit(0 if sys.argv[2] in json.load(open(sys.argv[1])) else 1)" $IMG $key || stop "row $p: no key $key"
done
# the microcontroller's program must be the one that these sources give, with ARM's files unchanged (build.sh checks arm/SHA256SUMS)
DAP_BUILD=$W/build bash $KR/g474/build.sh > $W/build.txt 2>&1 || stop "the microcontroller's program does not build: $(tail -1 $W/build.txt)"
cmp -s $W/build/dap_flash.bin $KR/g474/build/dap_flash.bin || stop "g474/build/dap_flash.bin is not what the sources give: bash g474/build.sh"
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}$DRY" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then for f in $FILES; do command grep -q "$(sha $f)" $PREREG || stop "${f#$KR/} differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_jfind ${#ROWS[@]} rows of $(basename $PLAN):$NAMES bit c16c4d8b (board, G474 and serial line untouched)"; exit 0; fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
if [ -z "$DRY" ]; then
  [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
  [ -n "${DAP_GO:-}$DEV" ] || stop "DAP_GO not set: the director starts the board run"
fi

# ---- 2. board
BITMD5=c16c4d8b; MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/dapjfind${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); [ -z "$DRY" ] || O=$W/dry
mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main || stop "no evidence folder"
for f in $FILES; do case $f in $KR/*) ( cd $KR && cp --parents ${f#$KR/} $O/05_scripts/ );; *.bit|$OCD) ;; *) cp $f $O/05_scripts/;; esac; done
for r in "${ROWS[@]}"; do mkdir -p $O/run_main/$(cut -f1 <<< "$r"); done
$OCD --version > $O/03_logs/openocd_version.txt 2>&1; sha256sum $OCD | cut -c1-64 >> $O/03_logs/openocd_version.txt
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
SSH="ssh -o BatchMode=yes"
CHIP_ON=0; LOGPID=
[ -n "$DRY" ] || echo "JANE $(date '+%F %T') g474_dap pid $$" > /tmp/jane_zcu104.owner
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; sleep 10; done; }
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # as in run_units.sh: the original image back, verified, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin
  [ "$(sha $src)" = $G474_ORIG_SHA ] || src=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
  [ "$(sha $src)" = $G474_ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  hw $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  got command grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  hw sleep 2
  hw bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  [ -n "$DRY" ] || echo "G474_RESTORE OK $(basename $(dirname $(dirname $src)))/03_logs/g474_flash_before.bin verified, HOLD" | tee -a $RES; }
restore() { [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
            if [ $CHIP_ON = 1 ]; then hw $SSH $Z "touch ~/pe_k3b/DAP_END" 2>/dev/null; hw sleep 2
              hw env ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            hw bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; [ -n "$DRY" ] || rm -f /tmp/jane_zcu104.owner; rm -rf $W; }
trap restore EXIT
if [ -n "$DRY" ]; then echo "DRY (every 10 s: current and temperature of the board over ssh)"; else cur_log & LOGPID=$!; fi
hw bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before g474_dap $BITMD5" || stop "pin gate before" 9
# G474: flash backup, which must be the original f9c168c2
hw $CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
got test "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 || stop "G474 backup is not 524288 bytes"
got test "$(sha $O/03_logs/g474_flash_before.bin)" = $G474_ORIG_SHA || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
bench() { hw python3 -B $KR/pc/bench.py "$@" | tee -a $RES; [ ${PIPESTATUS[0]} = 0 ]; }        # one line into the result file, and the verdict of the check
G474_NOW=
regs() { hw $CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 1 -r32 0x48000004 1 -r32 0x4800000C 1 -r32 0x48000014 1 -r32 0x48000400 1 >> $1 2>&1 || { echo "G474: register read failed"; return 1; }; }
flash() {   # flash <uart_scope3 | dap> <where>: the program written, verified and started afresh, its pins as they must be, one answer on the serial line
  local bin=$KR/g474/build/dap_flash.bin log=$O/03_logs/g474_$2_$1.log; [ $1 = dap ] || bin=$KR/g474/build/g474_uart_scope3_unit_flash.bin
  G474_NOW=
  hw $CLI -c port=SWD sn=$SN -w $bin 0x08000000 -v -rst > $log 2>&1 && got command grep -q "Download verified successfully" $log || { echo "G474 $1: write or verify failed"; return 1; }
  hw sleep 1
  regs $log && bench pins $log $1 && bench hello $VCP $1 || return 1
  G474_NOW=$1; }
f446_sleep() {   # f446_sleep <where>: the uart_scope3 program sends SWD to JTAG to the second board on these wires, whose port must stay without an answer 10 of 10
  [ "$G474_NOW" = uart_scope3 ] || flash uart_scope3 sleep_$1 || return 1
  bench f446 $VCP $1; }
flash uart_scope3 first || stop "G474 program uart_scope3 (first)"          # before the bit is loaded: this program drives no shared line by itself
# chip: bit with PADS bit 18 off, J87-8 (S1) not driven by the chip (ILA pad_in[3] constant)
hw $SSH $Z "mkdir -p ~/pe_k3b/pehost" && hw scp -q $HP/pe_demo.py $KR/jtag_search/jfind_board.py $IMG $Z:pe_k3b/ && hw scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ hw scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && hw env ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
command grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
hw chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
for t in 1 2 3; do       # Vivado's cs_server does not start every time: then there is no file and nothing was measured, and the capture is tried again
  ( cd $M && hw timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now >> $O/03_logs/ila_s1.txt 2>&1 )
  got test -s $O/04_capture_data/s1_idle.csv && break; echo "ILA_NO_FILE try $t of 3" | tee -a $RES; timeout 30 tail -f /dev/null
done
bench idle $O/04_capture_data/s1_idle.csv || stop "J87-8 changes with PADS bit 18 off, or no capture in three tries"
BPID=; SESSION=1500       # s that the board script may run, for all rows together
board_up() {   # the board script in the background, with the first program, until DAP_READY is there
  hw $SSH $Z "cd ~/pe_k3b && rm -f DAP_READY DAP_CMD DAP_ACK DAP_END board.log && test ! -e DAP_READY" || return 1
  hw env ZCU_HOST=$Z ZE_TIMEOUT=$(( SESSION + 90 )) bash $ZE mmio pe_k3b python3 -B jfind_board.py images_jfind.json plain $SESSION board.log >> $O/board.txt 2>&1 & BPID=$!
  [ -z "$DRY" ] || { wait $BPID; return 0; }
  for t in $(seq 60); do $SSH $Z "grep -q ' plain ' ~/pe_k3b/DAP_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1; }
board_down() {   # all rows have ended: the board script may end, its log comes to the PC
  hw $SSH $Z "touch ~/pe_k3b/DAP_END"; for t in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done
  hw scp -q $Z:pe_k3b/board.log $O/board.log; }
# ---- 3. measurement
f446_sleep before_first_row || stop "the second board was not put to sleep (before the first row)"
flash dap session || stop "G474 program dap"
LOG=$O/03_logs/g474_session_state.log; regs $LOG && bench pins $LOG dap || stop "the microcontroller's pins are not as they must be (before the first row)"
board_up || { hw sleep 20; board_up; } || stop "board not ready twice"
for r in "${ROWS[@]}"; do
  p=${r%%$'\t'*}; d=$O/run_main/$p
  [ -n "$DRY" ] || kill -0 $BPID 2>/dev/null || { echo "BOARD_SCRIPT_ENDED before $p" | tee -a $RES; break; }
  hw timeout ${r##*$'\t'} python3 -B $KR/jtag_search/jfind_run.py $VCP "$r" $d $OCD pe_k3b $SSH $Z > $d/pc.txt 2>&1
  echo "${DRY:+DRY }RAN $p rc $? $(tail -1 $d/pc.txt | cut -c1-200)" | tee -a $RES
done
board_down; [ -n "$DRY" ] || command grep -hE " (LATE|ENDED|END)|BS_MMIO_REFUSE|Error" $O/board.txt $O/board.log | sed "s/^/BOARD /" | cut -c1-260 | tee -a $RES
regs $LOG && bench pins $LOG dap || stop "the microcontroller's pins are not as they must be at the end"
f446_sleep after_last_row || stop "the second board was not put to sleep (after the last row)"
got python3 -B $KR/jtag_search/judge_jfind.py $PLAN $O | tee $O/judge.txt | tee -a $RES
hw env ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; command grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# ---- 4. idle
DONE="JFIND_DONE $O $([ -n "$DEV" ] && echo "development run") $(command grep -o '^JFIND_JUDGE [A-Z]*' $RES | tail -1)"
restore; trap - EXIT; CHIP_ON=0
hw bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after g474_dap $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
if [ -n "$DRY" ]; then echo "DRY_DONE ${#ROWS[@]} rows, nothing was run"; else echo "$DONE" | tee -a $RES; fi
