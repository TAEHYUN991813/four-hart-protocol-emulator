#!/bin/bash
# 칩이 직렬선 하나로 웹 페이지를 내주는 시험의 보드 실행기(run_parts.sh 의 UART 쪽 관문과 복구를 그대로 씀): 행 목록(TSV)의 줄마다 칩에 프로그램을 올리고, 이름 공간 안의 진짜 리눅스에서 ping, curl, 크롬을 돌리고, 기록을 판정기에 넘김
# usage: PLAN=<tsv> PRECHECK_ONLY=1 bash run_web.sh       every check that needs no board (board and serial port are not touched)
#        PLAN=plan_dev.tsv WEB_DEV=1 bash run_web.sh      development run, judged, no claim
#        PLAN=plan_main.tsv WEB_GO=1 bash run_web.sh      the registered run, once
#        PLAN=<tsv> WEB_DEV=1 DRY=1 bash run_web.sh       the whole way, but commands for the board and the serial port are printed, not run
#        PLAN=<tsv> LIST_FILES=1 bash run_web.sh          the files that belong to a run, for make_prereg.py
set -u
R=<work>
K=$(cd "$(dirname "$0")" && pwd); DEV=${WEB_DEV:-}; DRY=${DRY:-}; PREREG=$K/PREREG_web.md; PLAN=$(realpath "${PLAN:?PLAN=<tsv>}")
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222; REPO=$R/07_WT/c_director_20261227
OB=$R/02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227/uart; BIT=$OB/zcu104_demo_p1_strip.bit; MD5=ec9efff6
Z=${ZCU_HOST:-<board>}; PORT=${WEB_PORT:-$(ls /dev/serial/by-id/usb-Xilinx_JTAG+3Serial_*-if03-port0 2>/dev/null)}
exec 3>&1
stop() { echo "WEB_STOP $1"; exit ${2:-2}; }
hw() { if [ -n "$DRY" ]; then { printf 'DRY'; printf ' %q' "$@"; echo; } >&3; else "$@"; fi; }       # a command for the board or the serial port
sha() { sha256sum "$1" 2>/dev/null | cut -c1-64; }

# ---- 1. checks without the board
FILES="$PLAN $(ls $K/run_web.sh $K/make_plans.py $K/judge_web.py $K/judge_selftest.py $K/web_model.py $K/chip/web.pe $K/chip/page.html $K/chip/make_images.py $K/chip/images_web.json $K/chip/images_web.txt $K/board/web_board.py $K/pc/*.py $K/pc/*.sh | tr '\n' ' ')$BIT"
for f in $FILES; do [ -s $f ] || stop "missing: ${f#$K/}"; done
if [ -n "${LIST_FILES:-}" ]; then printf '%s\n' $FILES; exit 0; fi
[ "$(md5sum < $BIT | cut -c1-8)" = $MD5 ] || stop "the bit is not $MD5"
grep -q '^OK: design stays out of the damaged area' $OB/strip_p1.out || stop "strip not OK"
grep -q '^OE_CHECK PASS' $OB/oe_check_p1.txt || stop "OE check not PASS"
grep -q '^PORT_ROWS PASS' $OB/check_p1.out && grep -q '^CHECK_PINS PASS' $OB/check_pins_p1.txt || stop "pin rows or pins not PASS"
python3 -I -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), feature_version=(3, 6))" $K/board/web_board.py || stop "web_board.py is not Python 3.6"
W=$(mktemp -d <tmp>/web_run.XXXXXX) || stop "no temporary folder"; trap 'rm -rf $W' EXIT
python3 -B $K/judge_web.py selftest > $W/selftest.txt; tail -1 $W/selftest.txt | grep -q '^JUDGE_SELFTEST PASS' || stop "the judge fails its own test"
python3 -B $K/chip/make_images.py $REPO $W/images > $W/images.txt && cmp -s $W/images/images_web.json $K/chip/images_web.json || stop "chip/images_web.json is not what web.pe and page.html give: $(tail -1 $W/images.txt)"
mkdir $W/plans; cp $K/make_plans.py $W/plans/; python3 -B $W/plans/make_plans.py > /dev/null; cmp -s $W/plans/$(basename $PLAN) $PLAN || stop "$(basename $PLAN) is not what make_plans.py gives"
mapfile -t ROWS < <(tail -n +2 "$PLAN"); [ ${#ROWS[@]} -gt 0 ] || stop "no row in $PLAN"
# what was simulated with the real Linux: the same program, board script, bridge, client and judge
S=$K/sim/results/scripts.sha256
[ -f $S ] && ( cd $K && sha256sum --quiet -c $S ) || stop "a script or the program changed after the simulation (sim/results/scripts.sha256)"
tail -1 $K/sim/results/judge_sim.txt | grep -q '^WEB_JUDGE PASS' || stop "the simulation did not pass"
for c in curl ping google-chrome Xvfb xdotool import convert ip unshare fuser; do command -v $c > /dev/null || stop "no $c on this computer"; done
unshare -Urn python3 -I -c "import fcntl, os, struct; fcntl.ioctl(os.open('/dev/net/tun', os.O_RDWR), 0x400454CA, struct.pack('16sH', b'slip0', 0x1001))" || stop "no tun device inside a network namespace"
if [ -z "$DRY" ]; then
  [ -e "$PORT" ] || stop "no serial port of the board"
  [ -r $PORT ] && [ -w $PORT ] || stop "no right to use the serial port"
  fuser -s $(readlink -f $PORT) 2>/dev/null && stop "the serial port is in use"
fi
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}$DRY" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then for f in $FILES; do grep -q "$(sha $f)" $PREREG || stop "${f#$K/} differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_web, ${#ROWS[@]} rows of $(basename $PLAN), bit $MD5 (board and serial port untouched)"; exit 0; fi
allow_local $BIT || stop "bit not in allow_md5.txt (the director registers it)" 11
if [ -z "$DRY" ]; then
  [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
  [ -n "${WEB_GO:-}$DEV" ] || stop "WEB_GO not set: the director starts the board run"
fi

# ---- 2. board
MAP=v4parts_uart_8c316b21_y03; B=pe_web; umask 077
O=$R/40_BOARD_EVIDENCE_20261119/web${DEV:+_dev}_${MD5}_$(date +%Y%m%d_%H%M); [ -z "$DRY" ] || O=$W/dry
mkdir -p $O/03_logs $O/05_scripts $O/run_main || stop "no evidence folder"
for f in $FILES; do case $f in $K/*) ( cd $K && cp --parents ${f#$K/} $O/05_scripts/ );; esac; done
[ -f $PREREG.ots ] && cp $PREREG $PREREG.ots $O/
cp $PLAN $O/plan.tsv; cp $K/chip/images_web.json $O/; cp $W/selftest.txt $O/03_logs/judge_selftest.txt
{ uname -sr; curl --version | head -1; ping -V; google-chrome --version; python3 --version; } > $O/03_logs/versions.txt 2>&1
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
SSH="ssh -o BatchMode=yes"; CHIP_ON=0; LOGPID=; CUR=$O/03_logs/current.tsv; : > $CUR
[ -n "$DRY" ] || echo "JANE $(date '+%F %T') web pid $$" > /tmp/jane_zcu104.owner
mmio() { hw env ZCU_HOST=$Z ZE_TIMEOUT=$1 bash $ZE mmio $B "${@:2}"; }
cur1() { [ -n "$DRY" ] || $SSH -o ConnectTimeout=10 $Z 'echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; }
cur_log() { while :; do cur1; sleep 10; done; }
# mA, too high twice in a row: VCCINT (this bit takes about 4,500; the supply cuts off at 25,000 and stays off) or the 3.3 V supply
cur_ok() { [ "$(tail -2 $CUR | awk '$2 > 6000 || $3 > 1100' | wc -l)" -lt 2 ]; }
restore() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ $CHIP_ON = 1 ]; then
    hw $SSH $Z "touch ~/$B/K3B_END" 2>/dev/null; hw sleep 2
    mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.hard_reset(50); c.p.preset(0); c.stop(); print('STOPPED')" 2>&1 | tail -1
  fi
  CHIP_ON=0; hw bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; [ -n "$DRY" ] || rm -f /tmp/jane_zcu104.owner; rm -rf $W; }
trap restore EXIT
hw bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before web $MD5" || stop "pin gate before" 9
hw $SSH $Z "mkdir -p ~/$B/pehost && chmod 700 ~/$B" && hw scp -q $HP/pe_demo.py $K/board/web_board.py $K/chip/images_web.json $Z:$B/ && hw scp -q $V/host/pehost/*.py $Z:$B/pehost/ || stop "copy to the board" 4
{ hw scp -q $BIT $Z:$B/zcu104_demo.bit && hw env ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$B/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
cur1; hw sleep 2; cur1; echo "CURRENT after the load, mA: $(awk '{printf "%sVCCINT %s 3V3 %s", (NR > 1 ? ", " : ""), $2, $3}' $CUR)" | tee -a $RES
[ -n "$DRY" ] || { [ "$(awk 'NF == 3' $CUR | wc -l)" = 2 ] && cur_ok; } || stop "current after the load too high or not read"
hw chip_guard $Z $B $MD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES
[ -n "$DRY" ] || grep -q "^RTL_REV 0x10" $O/03_logs/rtl_rev.txt || stop "RTL_REV is not 0x10"

# ---- 3. measurement
[ -n "$DRY" ] || { cur_log & LOGPID=$!; }
BPID=
board_up() {   # board_up <row> <key> <limit s> <setting>: the board script in the background until K3B_READY names key and setting
  hw $SSH $Z "rm -f ~/$B/K3B_READY ~/$B/K3B_END; test ! -e ~/$B/K3B_READY" || return 1
  mmio $(( $3 + 120 )) python3 -B web_board.py images_web.json $2 $(( $3 + 60 )) $4 > $O/run_main/$1/board.txt 2>&1 & BPID=$!
  [ -z "$DRY" ] || { wait $BPID; return 0; }
  for i in $(seq 60); do $SSH $Z "grep -q ' $2 $4' ~/$B/K3B_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1; }
board_down() { hw $SSH $Z "touch ~/$B/K3B_END"; for i in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done; }
for r in "${ROWS[@]}"; do IFS=$'\t' read -r plan name key rate set flip rto limit seed kind what <<< "$r"
  D=$O/run_main/$name; mkdir -p $D; T0=$(date +%s)
  cur_ok || stop "VCCINT above 6000 mA or 3.3 V above 1100 mA twice"
  board_up $name $key $limit $set || { board_down; sleep 5; board_up $name $key $limit $set; } || stop "board not ready twice ($name)"
  [ "$flip" = - ] && F=- || F=flip=$flip:$seed
  hw timeout $limit unshare -Urn bash $K/pc/ns.sh "$PORT" $rate $D $F $rto python3 -B $K/pc/client.py $D $seed $kind > $D/ns.txt 2>&1; RC=$?
  board_down; echo "ROW $name rc $RC $(( $(date +%s) - T0 )) s $(grep -hE ' (COUNTS|LATE) ' $D/board.txt | cut -d' ' -f2- | tr '\n' ' ')" | tee -a $RES
done
[ -n "$DRY" ] || python3 -B $K/judge_web.py $O | tee $O/judge.txt | tee -a $RES

# ---- 4. idle
restore; trap - EXIT
hw bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after web $MD5" || echo "PIN_GATE_AFTER changed: see gate.log"
if [ -n "$DRY" ]; then echo "DRY_DONE ${#ROWS[@]} rows, nothing was run"; else echo "WEB_DONE $O $([ -n "$DEV" ] && echo development) $(grep -o '^WEB_JUDGE [A-Z]*' $RES | tail -1)" | tee -a $RES; fi
