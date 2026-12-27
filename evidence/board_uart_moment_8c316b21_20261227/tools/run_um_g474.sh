#!/bin/bash
# 칩(FPGA)이 낮은 펄스의 길이를 바꾸어 STM32G474 의 UART 수신기가 비트를 읽는 때를 재는 시험의 보드 실행기: 핀 관문, G474 플래시 백업, 비트 적재, 줄마다 수신기 설정·칩 실행·개수 읽기, 판정, 쉼 비트와 원래 플래시로 복귀
# usage: PRECHECK_ONLY=1 bash run_um_g474.sh   every check that needs no board (board, debugger and serial line untouched)
#        UM_DEV=1 bash run_um_g474.sh          development run: 10 rows, judged, no claim
#        UM_GO=1 bash run_um_g474.sh           the registered run: 51 rows; starts only with a stamped PREREG_uart_moment.md (or _g474.md) that names this part and every file as it is
#        TABLE=1 bash run_um_g474.sh          the table of files for the registration (make_prereg.py)
set -u
K=$(cd "$(dirname "$0")" && pwd); DEV=${UM_DEV:-}; PREREG=$K/PREREG_uart_moment_g474.md; [ -f $PREREG ] || PREREG=$K/PREREG_uart_moment.md; MD5=c16c4d8b; W=pe_um
# ---- outside: everything beyond this folder that a run uses (the dry run replaces this block and nothing else)
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; PLAN_ARG=${DEV:+short}
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BIT=$B/zcu104_demo_e3_strip.bit; LTX=$B/zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; ZE=$Y03/zcu_exec_y03.sh; GUARD=$R/BOARD_STAGE_PIPELINE/chip_guard.sh; BENCH=$R/BOARD_STAGE_PIPELINE/bench_state.env
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=$HOME/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI; HOLD=$R/REGRESS_b1pb_20261126/g474_state.sh
ORIG=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
ILA_DIR=$R/MORNING_RETEST_20261126; ILA="bash $R/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $ILA_DIR/ila_cap2.tcl -tclargs"
BYID=/dev/serial/by-id; LOCK=/tmp/jane_zcu104; EV=$R/40_BOARD_EVIDENCE_20261119
# ---- end of outside
stop() { echo "UM_STOP $1"; exit ${2:-2}; }
sha() { sha256sum < "$1" 2>/dev/null | cut -c1-64; }
FILES=$(bash $K/pc/files_um.sh g474)
OUTSIDE="$BIT $HP/pe_demo.py $(ls $V/host/pehost/*.py | tr '\n' ' ')"          # used on the board, too: the bit and the host library
if [ -n "${TABLE:-}" ]; then bash $K/pc/files_um.sh g474 table; for f in $OUTSIDE; do echo "| outside/$(basename $f) | \`$(sha $f)\` |"; done; exit 0; fi

# ---- 1. checks without the board
[ -f $BIT ] && [ "$(md5sum < $BIT | cut -c1-8)" = $MD5 ] || stop "the bit is not $MD5"
command grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out || stop "strip not OK"
command grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
[ "$(wc -w <<< "$FILES")" -ge 25 ] || stop "no list of files"
for f in $FILES; do [ -s $K/$f ] || stop "missing: $f"; done; for f in $LTX $ORIG $HP/pe_demo.py; do [ -s $f ] || stop "missing: $f"; done
python3 -I -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), feature_version=(3, 6))" $K/board/um_board.py || stop "um_board.py is not Python 3.6"
python3 -B $K/chip/make_image.py --check | command grep -q '^IMAGE_PASS' || stop "chip/image.json is not what uart_moment.pe gives"
bash $K/sim/check_results.sh g474 || stop "simulation or dry run missing, failed, or older than a file: see the line above"
python3 -B $K/judge/judge_um.py selftest | tail -1 | command grep -q '^UM_SELFTEST PASS' || stop "the judge fails its own test"
T=$(mktemp -d /dev/shm/um_run.XXXXXX) || stop "no temporary folder"; trap 'rm -rf $T' EXIT
UM_BUILD=$T bash $K/g474/build.sh > $T/build.txt 2>&1 && cmp -s $T/uart_echo_moment_flash.bin $K/g474/build/uart_echo_moment_flash.bin || stop "the microcontroller's image is not what its sources give: $(tail -1 $T/build.txt)"
python3 -B $K/pc/um_plan.py g474 $PLAN_ARG > $T/plan.tsv || stop "no plan"; mapfile -t ROWS < <(command grep -v '^#' $T/plan.tsv)
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then command grep -q '^Parts registered here:.*g474' $PREREG || stop "$(basename $PREREG) does not register this part"; fi
  if [ -f $PREREG.ots ]; then for f in $FILES; do command grep -q "$(sha $K/$f)" $PREREG || stop "$f differs from $(basename $PREREG)"; done; fi
  if [ -f $PREREG.ots ]; then for f in $OUTSIDE; do command grep -q "$(sha $f)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_um_g474 ${#ROWS[@]} rows, bit $MD5 $(tail -1 $T/plan.tsv) (board, debugger and serial line untouched)"; exit 0; fi
[ -n "${UM_GO:-}$DEV" ] || stop "UM_GO not set: the director starts the board run"
source $Y03/allow.sh; allow_local $BIT || stop "the bit is not in allow_md5.txt" 11
[ ! -e $LOCK.owner ] && flock -n ${LOCK}_soak.lock true || stop "the board has an owner or the soak lock is held"
VCP=$(ls $BYID/usb-STMicroelectronics_STLINK-V3_*-if02 2>/dev/null); [ "$(wc -w <<< "$VCP")" = 1 ] || stop "not exactly one STLINK-V3"
SN=${VCP##*STLINK-V3_}; SN=${SN%-if02}; [ -z "$(fuser $(readlink -f $VCP) 2>/dev/null)" ] || stop "the serial port of the ST-LINK is in use"
Z=${ZCU_HOST:-$(sed -n 's/^Z=${ZCU_HOST:-\(.*\)}$/\1/p' $ZE)}; [ -n "$Z" ] || stop "no address of the board"

# ---- 2. board
umask 077; O=$EV/um_g474${DEV:+_dev}_${MD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main || stop "no evidence folder"
( cd $K && for f in $FILES; do cp --parents $f $O/05_scripts/; done ); mkdir $O/05_scripts/outside; for f in $OUTSIDE; do case $f in *.bit) ;; *) cp $f $O/05_scripts/outside/ ;; esac; done; cp $T/plan.tsv $O/; [ -f $PREREG.ots ] && [ -z "$DEV" ] && cp -p $PREREG $PREREG.ots $O/
RES=$O/RESULT_lines.txt; echo "START $(date '+%F %T') um_g474${DEV:+ development run}" > $RES
source $GUARD; source $BENCH; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; G474_DONE=0; LOGPID=; CUR=$O/03_logs/current.tsv; : > $CUR
echo "JANE $(date '+%F %T') um_g474 pid $$" > $LOCK.owner
mmio() { ZCU_HOST=$Z ZE_TIMEOUT=$1 bash $ZE mmio $W "${@:2}"; }
cur1() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; }
cur_log() { while :; do cur1; sleep 10; done; }
# mA, too high twice in a row: VCCINT (this bit gave 4,375 to 4,875; the supply cuts off at 25,000 and stays off) or the 3.3 V supply
cur_ok() { [ "$(tail -2 $CUR | awk '$2 > 6000 || $3 > 1100' | wc -l)" -lt 2 ]; }
ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005
g474_restore() {   # the original image back and verified, then HOLD through g474_state.sh
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin; [ -s $src ] && [ "$(sha $src)" = $ORIG_SHA ] || src=$ORIG
  [ "$(sha $src)" = $ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  command grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  sleep 2; bash $HOLD hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  echo "G474_RESTORE OK the original image verified, HOLD" | tee -a $RES; }
restore() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  [ $CHIP_ON = 1 ] && mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')" 2>&1 | tail -1
  CHIP_ON=0; bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f $LOCK.owner; rm -rf $T; }
trap restore EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before um_g474 $MD5" || { G474_DONE=1; stop "pin gate before" 9; }
# G474: flash backup, which must be the original
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 && [ "$(stat -c %s $O/03_logs/g474_flash_before.bin)" = 524288 ] || { G474_DONE=1; stop "G474 backup read (nothing written)"; }
[ "$(sha $O/03_logs/g474_flash_before.bin)" = $ORIG_SHA ] || { G474_DONE=1; stop "the G474 does not hold the original image (nothing written)"; }
bench() { python3 -B $K/pc/bench.py "$@" | tee -a $RES; [ ${PIPESTATUS[0]} = 0 ]; }        # one line into the result file, and the verdict of the check
regs() { $CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 1 -r32 0x48000004 1 -r32 0x4800000C 1 -r32 0x48000014 1 -r32 0x48000400 1 >> $1 2>&1; }
flash() {   # flash <uart_scope3 | uart_echo> <file>: written, verified, started afresh, its pins as they must be, one answer on the serial line
  local log=$O/03_logs/g474_$1.log
  $CLI -c port=SWD sn=$SN -w $K/g474/build/$2 0x08000000 -v -rst > $log 2>&1 && command grep -q "Download verified successfully" $log || return 1
  sleep 1; regs $log && bench pins $log $1 && bench hello $VCP $1; }
flash uart_scope3 g474_uart_scope3_unit_flash.bin || stop "G474 program uart_scope3"         # before the bit is loaded: this program drives no shared line by itself
ssh -o BatchMode=yes $Z "mkdir -p ~/$W/pehost && chmod 700 ~/$W" && scp -q $HP/pe_demo.py $K/board/um_board.py $K/chip/image.json $Z:$W/ && scp -q $V/host/pehost/*.py $Z:$W/pehost/ || stop "copy to the board" 4
{ scp -q $BIT $Z:$W/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/${Z%@*}/$W/zcu104_demo.bit chip v4k3b_8c316b21_y03 && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
command grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
cur1; sleep 2; cur1; echo "CURRENT after the load, mA: $(awk '{printf "%sVCCINT %s 3V3 %s", (NR > 1 ? ", " : ""), $2, $3}' $CUR)" | tee -a $RES
[ "$(awk 'NF == 3' $CUR | wc -l)" = 2 ] && cur_ok || stop "current after the load too high or not read"
chip_guard $Z $W $MD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; command grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES
command grep -q "^RTL_REV 0x10" $O/03_logs/rtl_rev.txt || stop "RTL_REV is not 0x10"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
for t in 1 2 3; do       # S1 must rest at 1 while nobody drives it. Vivado's cs_server does not start every time: then there is no file, and the capture is tried again
  ( cd $ILA_DIR && timeout 300 $ILA $LTX $O/04_capture_data/s1_idle.csv now >> $O/03_logs/ila_s1.txt 2>&1 )
  [ -s $O/04_capture_data/s1_idle.csv ] && break; echo "ILA_NO_FILE try $t of 3" | tee -a $RES; sleep 30
done
bench idle $O/04_capture_data/s1_idle.csv || stop "S1 does not rest at 1, or no capture in three tries"
bench f446 $VCP before_first_row || stop "the second board on these wires was not put to sleep"
flash uart_echo uart_echo_moment_flash.bin && bench low $O/03_logs/g474_uart_echo.log uart_echo START || stop "G474 program uart_echo"

# ---- 3. measurement: set the receiver, run the chip, ask the receiver what it counted
g474() { python3 -B $K/pc/um_g474.py $VCP "$@"; }
cur_log & LOGPID=$!
for r in "${ROWS[@]}"; do IFS=$'\t' read -r name kind limit set a b c <<< "$r"; f=$O/run_main/$name
  cur_ok || stop "VCCINT above 6000 mA or 3.3 V above 1100 mA twice"
  if [ $kind = width ]; then cmd=width; else cmd="set $a $b $c"; fi
  g474 $cmd > $f.partner.txt || { sleep 1; g474 $cmd >> $f.partner.txt; } || stop "the G474 does not answer ($name)"
  mmio $(( limit + 60 )) python3 -B um_board.py image.json 0 $limit $set > $f.board.txt 2>&1; rc=$?
  g474 stat >> $f.partner.txt || { sleep 1; g474 stat >> $f.partner.txt; } || stop "the G474 gives no counts ($name)"
  echo "ROW $(date +%T) rc $rc $(python3 -B $K/judge/judge_um.py one g474 $O $name 2>&1 | tail -1 | cut -c1-300)" | tee -a $RES
done
g474 off >> $RES; regs $O/03_logs/g474_uart_echo.log && bench pins $O/03_logs/g474_uart_echo.log uart_echo && bench low $O/03_logs/g474_uart_echo.log uart_echo END || echo "G474_PINS at the end not as they must be" | tee -a $RES
python3 -B $K/judge/judge_um.py g474 $O | tee $O/judge.txt | tee -a $RES

# ---- 4. idle
DONE="UM_DONE $O ${DEV:+development run, no claim: }$(tail -1 $O/judge.txt)"
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after um_g474 $MD5" || echo "PIN_GATE_AFTER changed: see gate.log" | tee -a $RES
echo "END $(date '+%F %T')" >> $RES; echo "$DONE" | tee -a $RES
