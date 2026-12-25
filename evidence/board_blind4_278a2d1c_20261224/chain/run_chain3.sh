#!/bin/bash
# 남은 등록 보드 재생 둘(블라인드 다섯 과제, mbus)을 이어서 돌리는 실행기 3판: 2판은 시험 안의 ssh 가 while 의 표준 입력(남은 목록)을 읽어 첫 시험 뒤에 끝났으므로, 목록을 배열로 두고 시험의 표준 입력을 /dev/null 로 둠
# 종료 코드 0 과 1 은 다음으로 감. 2, 6, 9 는 멈춤. 잠금이 180 초 안에 풀리지 않으면 멈춤. DRY=1 은 대조: 시험 대신 표준 입력을 모두 읽는 cat 을 부름
J=<work>; C=$(dirname "$(readlink -f "$0")"); L=${LOG:-$C/chain3.log}
say() { echo "$(date '+%F %T') $*" | tee -a $L; }
free() { local t0=$SECONDS; while :; do
    [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104.lock true && flock -n /tmp/jane_zcu104_soak.lock true && { say "locks free after $((SECONDS - t0)) s"; return 0; }
    [ $((SECONDS - t0)) -ge 180 ] && return 1; sleep 3; done; }
LIST=("blind4_five GATE/blind4_20261222/board run_board_b4.sh" "blind4_mbus GATE/blind4_20261222/board/mbus run_board_b4_mbus.sh")
n=0
for x in "${LIST[@]}"; do read -r name dir script <<< "$x"
  [ -n "${DRY:-}" ] || free || { say "CHAIN_STOP before $name: a lock or the owner file is still there after 180 s"; exit 2; }
  say "$name START"
  if [ -n "${DRY:-}" ]; then cat < /dev/null > /dev/null; rc=0; else (cd $J/$dir && bash $script) < /dev/null > $C/$name.out 2>&1; rc=$?; say "$name END rc $rc | $(tail -1 $C/$name.out | cut -c1-240)"; fi
  case $rc in 0|1) n=$((n + 1));; *) say "CHAIN_STOP at $name rc $rc"; exit $rc;; esac
done
say "CHAIN_DONE $n of ${#LIST[@]}"; [ $n = ${#LIST[@]} ]
