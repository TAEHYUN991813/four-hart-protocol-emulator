#!/bin/bash
# [r2 사본 12-23, PREREG_board_newfw_ADD1.md] run_board_newfw.sh 에서 등록 해시에 r2 목록과 ADD1 도장을 더하고 행 실행기를 run_replay_newfw_r2_y03.sh 로 바꾼 것만 다름
# 새 펌웨어 네 종류를 v2 재생기 비트(278a2d1c)로 재생하는 실행기: 사전 검사 -> 쉼 비트와 전류 기준 읽기 -> 행 표 두 번 -> 판정(전류·온도 감시 10 초마다). 사전 등록은 PREREG_board_newfw.md
# usage: [PRECHECK_ONLY=1] bash run_board_newfw.sh
# exit: 0 PASS, 1 not PASS, 2 precheck or stop before a load, 6 monitor stop, 9 lock
# The monitor line, its stop rules (mon_eval.py) and the re-read rule (soak_v2r4_lib.sh) are those of the 8 h soak, read, not changed.
set -u
J=<work>; V4=$J/GATE/v2_20261220/board_newfw; Y03=$J/GATE/v2_20261220/zcu104_g_y03; S=$J/GATE/v2_20261220/soak_v2
D=$J/02_FPGA_BUILD/zcu104_allproto_play256k_rep_noY72_v2c1c2_886ffd37_y03_20261222; E=$J/40_BOARD_EVIDENCE_20261119
export Y03_BITF=zcu104_demo_y03_strip.bit Y03_LTXF=zcu104_demo_y03.ltx; Z=${ZCU_HOST:-xilinx@<private address>}
stop() { echo "BOARD_NEWFW_STOP $*"; exit 2; }
cd $V4 || exit 2
# ---- checks that do not touch the board
LC_ALL=C sha256sum -c --quiet SHA256SUMS_board_newfw.txt SHA256SUMS_board_newfw_r2.txt || stop "a registered file changed"
[ -f PREREG_board_newfw_ADD1.md.ots ] || stop "ADD1 not stamped"
source $Y03/allow.sh; M=$(md5sum < $D/$Y03_BITF | cut -c1-32); m=${M:0:8}
[ "$M" = "$(cat BIT_MD5)" ] || stop "the bit $M is not the registered one"
ls $D/DO_NOT_LOAD* > /dev/null 2>&1 && stop "the build folder is marked DO_NOT_LOAD"
source $J/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
L='up 100 ps 45.0 pl 47.5 P12V_mW 14000 vccint_mA 4125 alarms curr2_crit_alarm=0,curr2_max_alarm=0, fpga operating hw0 hwx'
for c in "MON_OK|$L" "MON_STOP|${L/vccint_mA 4125/vccint_mA 8001}" "MON_STOP|${L/curr2_max_alarm=0/curr2_max_alarm=1}" "MON_STOP|${L/pl 47.5/pl 85.0}"; do
  [ "$(MON_HW0=hwx python3 -B $S/mon_eval.py "${c#*|}" | cut -d' ' -f1)" = "${c%%|*}" ] || stop "monitor self-test ${c%%|*}"; done; echo "MON_SELFTEST_PASS 4 cases"
allow_local $D/$Y03_BITF || stop "the bit is not on the allowlist"
[ -f $D/BIT_ACCEPTED_$m ] || stop "no BIT_ACCEPTED_$m"
for r in newfw_rows.tsv; do o=$(ROWS=$r PRECHECK_ONLY=1 REPLAY_OUT=$V4/log/precheck_$r bash run_replay_newfw_r2_y03.sh $D 2>&1 | tail -1); echo "$o" | cut -c1-160; case "$o" in PRECHECK_PASS*) ;; *) stop "precheck of $r";; esac; done
[ -e /tmp/jane_zcu104.owner ] && { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE board owner: $(cat /tmp/jane_zcu104.owner)" || stop "the board has an owner: $(cat /tmp/jane_zcu104.owner)"; }
echo "BOARD_NEWFW_PRECHECK_PASS bit $M"; [ -n "${PRECHECK_ONLY:-}" ] && exit 0
# ---- board
exec 7>/tmp/jane_zcu104_soak.lock; flock -n 7 || { echo "BOARD_NEWFW_STOP the soak holds the board lock"; exit 9; }
O=$E/board_newfw_${m}_$(date +%Y%m%d_%H%M); mkdir -p $O; cp $0 PREREG_board_newfw.md SHA256SUMS_board_newfw.txt PREREG_board_newfw_ADD1.md* SHA256SUMS_board_newfw_r2.txt $O/
echo "new firmware replay pid $$ start $(date '+%F %T') ($O)" > /tmp/jane_zcu104.owner
STOPF=$O/STOP; PIDF=$O/step.pid; MT=$O/mon.txt; MW=""
log() { echo "$(date +%T) $*" | tee -a $O/steps.log; }
TEMP=$(sed -n "5s/^TEMP='//; 5s/'\$//p" $J/ZCU_GUARD_20261127/fan_verify.sh)
MON="$TEMP; echo \" alarms \$(for f in /sys/class/hwmon/hwmon0/*alarm; do [ -e \$f ] && printf '%s=%s,' \$(basename \$f) \$(cat \$f); done) fpga \$(cat /sys/class/fpga_manager/fpga0/state) hw0 \$(cat /sys/class/hwmon/hwmon0/name)\""
rd() { timeout 20 ssh -o BatchMode=yes -o ConnectTimeout=8 $Z "$MON" 2>/dev/null | tr '\n' ' '; }
fin() { touch $O/END; [ -n "$MW" ] && wait $MW 2>/dev/null
  [ -e $STOPF ] || { bash $Y03/idle_board_y03.sh > $O/idle_end.txt 2>&1; log "idle bit at end rc $?"; }
  rm -f /tmp/jane_zcu104.owner
  log "BOARD_NEWFW_END $1 max_vccint_mA $(grep -oE 'vccint_mA [0-9]+' $MT | awk '{print $2}' | sort -n | tail -1) $O"; exit $2; }
step() { local n=$1 f=$2; shift 2; log "$n START"; setsid "$@" > $f 2>&1 7>&- & local p=$!; echo $p > $PIDF; wait $p; local rc=$?; rm -f $PIDF
  log "$n END rc $rc"; [ -e $STOPF ] && fin "STOP $(cat $STOPF) during $n" 6; return $rc; }
bash $Y03/idle_board_y03.sh > $O/idle_start.txt 2>&1 || fin "NOT_STARTED idle bit ($(tail -1 $O/idle_start.txt))" 2
b=$(rd); echo "$(date +%T) $b" >> $MT; HW0=$(grep -oE 'hw0 [^ ]+' <<< "$b" | cut -d' ' -f2); export MON_HW0=${HW0:-none}
r=$(python3 -B $S/mon_eval.py "$b" --baseline); log "BASELINE $r"; case "$r" in MON_OK*) ;; *) fin "NOT_STARTED $r" 2;; esac
SOAK_DIR=$S; source $S/soak_v2r4_lib.sh
( fails=0
  while [ ! -e $O/END ]; do
    l=$(rd); echo "$(date +%T) $l" >> $MT
    if [ -z "$l" ]; then fails=$((fails + 1)); [ $fails -ge 3 ] && r="MON_STOP LINK no answer 3 times" || r=""; else fails=0; RD_CMD=rd; mon_judge "$l"; fi
    if [ -n "$r" ]; then echo "$r" > $STOPF; log "MONITOR $r"; p=$(cat $PIDF 2>/dev/null); [ -n "$p" ] && kill -TERM -- -$p 2>/dev/null
      timeout 5 tail -f /dev/null; bash $Y03/idle_board_y03.sh > $O/idle_stop.txt 2>&1; log "MONITOR idle bit rc $?"; break; fi
    timeout 10 tail -f /dev/null
  done ) 7>&- & MW=$!
for n in 1 2; do
  step RUN$n $O/run$n.out env ROWS=newfw_rows.tsv REPLAY_OUT=$O/run$n bash run_replay_newfw_r2_y03.sh $D
  python3 -B tools/judge_board_newfw.py $O/run$n replay/newfw_rows.tsv | tee $O/run$n.verdict; grep -q "^NEWFW_RUN PASS" $O/run$n.verdict || fin "NOT_PASS run $n: $(tail -1 $O/run$n.verdict)" 1
done
fin "PASS 2 of 2 runs" 0
