#!/bin/bash
# sdf_official_v4_sub2 의 run 이 모두 끝나면 0, 하나라도 죽으면(원격 PID 없음 + REMOTE_DONE 없음 + run.log 정지) 2, 대기열이 끝 표시 없이 사라지면 4 로 끝나는 감시 스크립트(sub2, 2026-12-25)
D=$(cd "$(dirname "$0")" && pwd); H=<account>@<address>; P=${1:-60}
declare -A last
while :; do
  sleep $P
  qend=0; grep -qE "QUEUE_OFF (END|STOP)" $D/done.txt 2>/dev/null && qend=1
  if [ $qend = 0 ] && ! kill -0 "$(cat $D/queue_off.pid 2>/dev/null)" 2>/dev/null; then echo "$(date +%T) WAIT_OFF QUEUE_GONE (no END/STOP line)"; exit 4; fi
  pend=0
  for f in $D/running/*; do
    [ -f "$f" ] || continue; key=$(basename $f)
    grep -q " ${key}_lm REMOTE_GL" $D/done.txt 2>/dev/null && continue
    pend=$((pend+1)); log=$D/logs/${key}_lm.log
    l=$(grep -m1 "REMOTE_GL started" $log 2>/dev/null)
    if [ -z "$l" ]; then read rc rp < $f; kill -0 $rp 2>/dev/null || { echo "$(date +%T) WAIT_OFF DEAD $key: runner exited before remote start: $(tail -1 $log)"; exit 2; }; continue; fi
    pid=$(echo "$l" | grep -oE 'pid=[0-9]+' | cut -d= -f2); rd=$(echo "$l" | grep -oE 'dir=~/[^ ]+' | sed 's#dir=~/##')
    st=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "if [ -f $rd/REMOTE_DONE ]; then echo DONE; elif kill -0 $pid 2>/dev/null; then echo RUN \$(stat -c %s $rd/run.log); else echo GONE \$(stat -c %s $rd/run.log 2>/dev/null); fi" 2>/dev/null) || continue
    case $st in
      DONE) ;;
      RUN*) last[$key]=${st#RUN } ;;
      GONE*) sz=${st#GONE }; if [ "${last[$key]:-x}" = "$sz" ]; then echo "$(date +%T) WAIT_OFF DEAD $key: remote pid $pid gone, no REMOTE_DONE, run.log stopped at $sz"; exit 2; fi; last[$key]=$sz ;;
    esac
  done
  if [ $qend = 1 ] && [ $pend = 0 ]; then echo "$(date +%T) WAIT_OFF ALL_DONE"; tail -n 20 $D/done.txt; exit 0; fi
done
