#!/bin/bash
# 보드 시험 목록(plan)의 줄마다 G474 명령을 시뮬레이션 칩에 그대로 돌려 보드와 같은 형식의 로그를 만드는 예행 스크립트 (코어 1, nice 19)
# usage: [ST_BIN=st_g474] [ST_ARGS="mf=32 mr=92 early=12"] rehearse.sh <plan.tsv> <output folder>
# ST_BIN: st_sim (the bench plays the host; the default) or st_g474 (the source of the real host program); ST_ARGS: the delays of the wires in ns
set -eu
P=$(realpath "$1"); mkdir -p "$2"; O=$(realpath "$2"); cd /dev/shm/jane_tmp/spi_phase
declare -A HEX=([tuned]=spi_device_selftune [fixed]=spi_device_fixed [forced12]=spi_device_selftune_ctl12)
date "+REHEARSAL_START %F %T ${ST_BIN:-st_sim} ${ST_ARGS:-mf=32 mr=92 early=12} $(basename $P)"
while IFS=$'\t' read -r row key role sec cmds win; do
  case $row in \#*|"") continue ;; esac
  taskset -c 1 nice -n 19 ./${ST_BIN:-st_sim} ${ST_ARGS:-mf=32 mr=92 early=12} "fw=hex/${HEX[$key]}.hex" "cmds=$cmds" "log=$O/$row.txt" "tag=$row"
done < "$P"
date "+REHEARSAL_END %F %T"
