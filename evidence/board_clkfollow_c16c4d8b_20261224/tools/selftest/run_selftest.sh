#!/bin/bash
# 가짜 G474(pty)를 상대로 실행기와 같은 순서(I, 메아리, CAL, MAIN 6 회, CAL, CTL 2 회, CAL)로 cf_loop.py 를 부르고 판정기가 정상은 AGREES, 결함 셋은 각각 잡는지 보는 자가 시험(보드 없음)
set -u
S=$(cd "$(dirname "$0")" && pwd); KR=$(dirname "$S"); T=$(mktemp -d)
eval "$(python3 -B $KR/cf_common.py --shell)"
pcmds() { for p in "$@"; do printf 'P%s; ' $p; done; }
one() {   # one <fault or ''> <want>
  local f=$1 want=$2 log=$T/vcp_$1.txt
  python3 -B $S/fake_g474.py $T/pty $f & local fp=$!; sleep 1; local dev=$(cat $T/pty)
  img() { printf '@%s\n' $1 > $dev; sleep 0.2; }
  L() { python3 -B $KR/cf_loop.py $dev $log "$@" > /dev/null; }
  L ID none 0 I
  img echo; L ECHO cf_echo 1 $(pcmds $ECHO_PERIODS)
  img cal;  L CAL cf_cal 1 $(for k in $(seq $CAL_REPEATS); do printf 'C '; done)
  img main; for r in $(seq $MAIN_ROUNDS); do L MAIN cf_main $r $(pcmds $ORDER); done
  img cal;  L CAL cf_cal 2 $(for k in $(seq $CAL_REPEATS); do printf 'C '; done)
  img ctl;  for r in $(seq $CTL_ROUNDS); do L CTL cf_ctl $r $(pcmds $ORDER); done
  img cal;  L CAL cf_cal 3 $(for k in $(seq $CAL_REPEATS); do printf 'C '; done)
  kill $fp 2>/dev/null; wait $fp 2>/dev/null
  local got=$(python3 -B $KR/judge_board_clkfollow.py $log | tail -1)
  echo "SELFTEST fault '${f:-none}': $got (want $want) $(echo "$got" | grep -q "CF_JUDGE $want" && echo ok || echo MISSED)"
}
one "" AGREES; one drift DIFFERS; one ctlok DIFFERS; one echo NOT_JUDGED
python3 -B $KR/judge_board_clkfollow.py $T/vcp_.txt > $S/judge_on_fake_clean.txt
rm -rf $T
