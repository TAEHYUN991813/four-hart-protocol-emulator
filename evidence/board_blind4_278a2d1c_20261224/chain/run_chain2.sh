#!/bin/bash
# 등록된 보드 재생 셋을 이어서 돌리는 실행기 2판: 앞 단계의 xsdb 가 잠금 파일을 쥔 채 20 초쯤 더 살아 있으므로, 단계마다 두 잠금이 풀리기를 기다린 뒤 시작 (run_chain.sh 의 사본, 등록된 실행기는 고치지 않음)
# 종료 코드 0 과 1 은 다음으로 감. 2, 6, 9 는 멈춤. 잠금이 180 초 안에 풀리지 않으면 프로세스를 건드리지 않고 멈춤
J=<work>; C=$(dirname "$(readlink -f "$0")"); L=$C/chain2.log
say() { echo "$(date '+%F %T') $*" | tee -a $L; }
free() { local t0=$SECONDS; while :; do
    [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104.lock true && flock -n /tmp/jane_zcu104_soak.lock true && { say "locks free after $((SECONDS - t0)) s"; return 0; }
    [ $((SECONDS - t0)) -ge 180 ] && return 1; sleep 3; done; }
while read -r name dir script; do
  free || { say "CHAIN_STOP before $name: a lock or the owner file is still there after 180 s"; exit 2; }
  say "$name START"; (cd $J/$dir && bash $script) > $C/$name.out 2>&1; rc=$?
  say "$name END rc $rc | $(tail -1 $C/$name.out | cut -c1-240)"
  case $rc in 0|1) ;; *) say "CHAIN_STOP at $name rc $rc"; exit $rc;; esac
done <<'LIST'
newfw_v4 GATE/v3v4_20261222/board_newfw_v4 run_board_newfw_v4.sh
blind4_five GATE/blind4_20261222/board run_board_b4.sh
blind4_mbus GATE/blind4_20261222/board/mbus run_board_b4_mbus.sh
LIST
say "CHAIN_DONE"
