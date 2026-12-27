#!/bin/bash
# 칩(FPGA)이 낮은 펄스의 길이를 바꾸어 보드에 달린 USB 직렬 변환기(FT4232H 채널 D)의 수신기가 비트를 읽는 때를 재는 시험의 보드 실행기: 핀 관문, 비트 적재, 줄마다 PC 의 되보내기 프로그램과 칩 실행, 판정, 쉼 비트로 복귀
# usage: PRECHECK_ONLY=1 bash run_um_conv.sh   every check that needs no board (board and serial port untouched)
#        UM_DEV=1 bash run_um_conv.sh          development run: 3 rows, judged, no claim
#        UM_GO=1 bash run_um_conv.sh           the registered run: 40 rows; starts only with a stamped PREREG_uart_moment.md (or _conv.md) that names this part and every file as it is
#        TABLE=1 bash run_um_conv.sh          the table of files for the registration (make_prereg.py)
set -u
K=$(cd "$(dirname "$0")" && pwd); DEV=${UM_DEV:-}; PREREG=$K/PREREG_uart_moment_conv.md; [ -f $PREREG ] || PREREG=$K/PREREG_uart_moment.md; MD5=ec9efff6; W=pe_um
# ---- outside: everything beyond this folder that a run uses (the dry run replaces this block and nothing else)
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; PLAN_ARG=${DEV:+short}
B=$R/02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227/uart; BIT=$B/zcu104_demo_p1_strip.bit
Y03=$R/GATE/v2_20261220/zcu104_g_y03; ZE=$Y03/zcu_exec_y03.sh; GUARD=$R/BOARD_STAGE_PIPELINE/chip_guard.sh; BENCH=$R/BOARD_STAGE_PIPELINE/bench_state.env
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
BYID=/dev/serial/by-id; LOCK=/tmp/jane_zcu104; EV=$R/40_BOARD_EVIDENCE_20261119; ECHO_ARG=
# ---- end of outside
stop() { echo "UM_STOP $1"; exit ${2:-2}; }
sha() { sha256sum < "$1" 2>/dev/null | cut -c1-64; }
FILES=$(bash $K/pc/files_um.sh conv)
OUTSIDE="$BIT $HP/pe_demo.py $(ls $V/host/pehost/*.py | tr '\n' ' ')"          # used on the board, too: the bit and the host library
if [ -n "${TABLE:-}" ]; then bash $K/pc/files_um.sh conv table; for f in $OUTSIDE; do echo "| outside/$(basename $f) | \`$(sha $f)\` |"; done; exit 0; fi

# ---- 1. checks without the board
[ -f $BIT ] && [ "$(md5sum < $BIT | cut -c1-8)" = $MD5 ] || stop "the bit is not $MD5"
command grep -q '^OK: design stays out of the damaged area' $B/strip_p1.out || stop "strip not OK"
command grep -q '^OE_CHECK PASS' $B/oe_check_p1.txt || stop "OE check not PASS"
command grep -q '^PORT_ROWS PASS' $B/check_p1.out && command grep -q '^CHECK_PINS PASS' $B/check_pins_p1.txt || stop "pin rows or pins not PASS"
[ "$(wc -w <<< "$FILES")" -ge 25 ] || stop "no list of files"
for f in $FILES; do [ -s $K/$f ] || stop "missing: $f"; done; [ -s $HP/pe_demo.py ] || stop "missing: pe_demo.py"
python3 -I -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), feature_version=(3, 6))" $K/board/um_board.py || stop "um_board.py is not Python 3.6"
python3 -B $K/chip/make_image.py --check | command grep -q '^IMAGE_PASS' || stop "chip/image.json is not what uart_moment.pe gives"
bash $K/sim/check_results.sh conv || stop "simulation or dry run missing, failed, or older than a file: see the line above"
python3 -B $K/judge/judge_um.py selftest | tail -1 | command grep -q '^UM_SELFTEST PASS' || stop "the judge fails its own test"
T=$(mktemp -d /dev/shm/um_run.XXXXXX) || stop "no temporary folder"; trap 'rm -rf $T' EXIT
python3 -B $K/pc/um_plan.py conv $PLAN_ARG > $T/plan.tsv || stop "no plan"; mapfile -t ROWS < <(command grep -v '^#' $T/plan.tsv)
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then command grep -q '^Parts registered here:.*conv' $PREREG || stop "$(basename $PREREG) does not register this part"; fi
  if [ -f $PREREG.ots ]; then for f in $FILES; do command grep -q "$(sha $K/$f)" $PREREG || stop "$f differs from $(basename $PREREG)"; done; fi
  if [ -f $PREREG.ots ]; then for f in $OUTSIDE; do command grep -q "$(sha $f)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  ( source $Y03/allow.sh && allow_local $BIT ) > /dev/null || echo "NOTE: the bit $MD5 is not in allow_md5.txt yet: the director registers it"
  echo "PRECHECK_PASS run_um_conv ${#ROWS[@]} rows, bit $MD5 $(tail -1 $T/plan.tsv) (board and serial port untouched)"; exit 0; fi
[ -n "${UM_GO:-}$DEV" ] || stop "UM_GO not set: the director starts the board run"
source $Y03/allow.sh; allow_local $BIT || stop "the bit is not in allow_md5.txt (the director registers it)" 11
[ ! -e $LOCK.owner ] && flock -n ${LOCK}_soak.lock true || stop "the board has an owner or the soak lock is held"
PORT=$(ls $BYID/usb-Xilinx_JTAG+3Serial_*-if03-port0 2>/dev/null); [ "$(wc -w <<< "$PORT")" = 1 ] || stop "not exactly one converter with a channel D"
[ -z "$(fuser $(readlink -f $PORT) 2>/dev/null)" ] || stop "the serial port is in use"
Z=${ZCU_HOST:-$(sed -n 's/^Z=${ZCU_HOST:-\(.*\)}$/\1/p' $ZE)}; [ -n "$Z" ] || stop "no address of the board"

# ---- 2. board
umask 077; O=$EV/um_conv${DEV:+_dev}_${MD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/05_scripts $O/run_main || stop "no evidence folder"
( cd $K && for f in $FILES; do cp --parents $f $O/05_scripts/; done ); mkdir $O/05_scripts/outside; for f in $OUTSIDE; do case $f in *.bit) ;; *) cp $f $O/05_scripts/outside/ ;; esac; done; cp $T/plan.tsv $O/; [ -f $PREREG.ots ] && [ -z "$DEV" ] && cp -p $PREREG $PREREG.ots $O/
RES=$O/RESULT_lines.txt; echo "START $(date '+%F %T') um_conv${DEV:+ development run}" > $RES
source $GUARD; source $BENCH; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=; EPID=; CUR=$O/03_logs/current.tsv; : > $CUR
echo "JANE $(date '+%F %T') um_conv pid $$" > $LOCK.owner
mmio() { ZCU_HOST=$Z ZE_TIMEOUT=$1 bash $ZE mmio $W "${@:2}"; }
cur1() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; }
cur_log() { while :; do cur1; sleep 10; done; }
# mA, too high twice in a row: VCCINT (the earlier bit c16c4d8b gave 4,375 to 4,875; the supply cuts off at 25,000 and stays off) or the 3.3 V supply
cur_ok() { [ "$(tail -2 $CUR | awk '$2 > 6000 || $3 > 1100' | wc -l)" -lt 2 ]; }
restore() {
  [ -n "$EPID" ] && kill -TERM $EPID 2>/dev/null; EPID=; [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  [ $CHIP_ON = 1 ] && mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.hard_reset(50); c.p.preset(0); c.stop(); print('STOPPED')" 2>&1 | tail -1
  CHIP_ON=0; bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; rm -f $LOCK.owner; rm -rf $T; }
trap restore EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before um_conv $MD5" || stop "pin gate before" 9
ssh -o BatchMode=yes $Z "mkdir -p ~/$W/pehost && chmod 700 ~/$W" && scp -q $HP/pe_demo.py $K/board/um_board.py $K/chip/image.json $Z:$W/ && scp -q $V/host/pehost/*.py $Z:$W/pehost/ || stop "copy to the board" 4
{ scp -q $BIT $Z:$W/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/${Z%@*}/$W/zcu104_demo.bit chip v4parts_uart_8c316b21_y03 && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
command grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
cur1; sleep 2; cur1; echo "CURRENT after the load, mA: $(awk '{printf "%sVCCINT %s 3V3 %s", (NR > 1 ? ", " : ""), $2, $3}' $CUR)" | tee -a $RES
[ "$(awk 'NF == 3' $CUR | wc -l)" = 2 ] && cur_ok || stop "current after the load too high or not read"
chip_guard $Z $W $MD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; command grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES
command grep -q "^RTL_REV 0x10" $O/03_logs/rtl_rev.txt || stop "RTL_REV is not 0x10"

# ---- 3. measurement: the echo first, then the chip; the echo ends when the chip has ended
cur_log & LOGPID=$!
echo_up() {   # echo_up <partner file> <baud>
  python3 -B $K/pc/um_echo.py $PORT $2 $ECHO_ARG > $1 2>&1 & EPID=$!
  for i in $(seq 50); do command grep -q '^ECHO_READY' $1 && return 0; kill -0 $EPID 2>/dev/null || break; sleep 0.1; done
  kill -TERM $EPID 2>/dev/null; wait $EPID; EPID=; return 1; }
for r in "${ROWS[@]}"; do IFS=$'\t' read -r name kind limit set baud _ <<< "$r"; f=$O/run_main/$name
  cur_ok || stop "VCCINT above 6000 mA or 3.3 V above 1100 mA twice"
  echo_up $f.partner.txt $baud || { sleep 2; echo_up $f.partner.txt $baud; } || stop "the echo program does not start ($name): $(tail -1 $f.partner.txt)"
  mmio $(( limit + 60 )) python3 -B um_board.py image.json 11 $limit $set > $f.board.txt 2>&1; rc=$?
  sleep 0.2; kill -TERM $EPID; wait $EPID; EPID=
  echo "ROW $(date +%T) rc $rc $(python3 -B $K/judge/judge_um.py one conv $O $name 2>&1 | tail -1 | cut -c1-300)" | tee -a $RES
done
python3 -B $K/judge/judge_um.py conv $O | tee $O/judge.txt | tee -a $RES

# ---- 4. idle
DONE="UM_DONE $O ${DEV:+development run, no claim: }$(tail -1 $O/judge.txt)"
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after um_conv $MD5" || echo "PIN_GATE_AFTER changed: see gate.log" | tee -a $RES
echo "END $(date '+%F %T')" >> $RES; echo "$DONE" | tee -a $RES
