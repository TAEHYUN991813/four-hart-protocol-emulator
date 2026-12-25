#!/bin/bash
# r3_full 의 같은 대기열(q/claim)에서 run 을 가져와 window-mini WSL(코어 16-23, nice 19)에서 돌리는 네 번째 실행기 (sub2, ADD6). r3_dispatch2.sh 는 그대로 둠
# 자리: 블라인드 73(blind/run.log 의 BLIND_DONE) 전에는 2 줄, 뒤에는 7 줄. window-mini 의 vvp 합 8 미만, MemAvailable 8 GB 이상일 때만 시작.
# 끝 시각: 회귀 시간(jobs.tsv 셋째 칸) x 1.5 가 08:30 전에 끝나는 run 만 시작. 처음에는 FIRST 여섯을 먼저.
R=$(cd "$(dirname "$0")" && pwd); Q=$R/q; L=$R/runs_wm; mkdir -p $L/logs $L/results $Q/run/window-mini
FIRST="test_spec test_can_b500 test_i2s test_ir2 test_hdlc test_cec"
log() { echo "$(date '+%F %T') $*" >> $Q/dispatch_wm.log; }
wsl() { timeout ${2:-120} ssh -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=6 window-mini 'wsl -d Ubuntu-22.04 -- bash -s' 2>/dev/null <<< "$1" | tr -d '\0\r'; }
left_s() { local t; if [ $(date +%H) -lt 12 ]; then t=$(date -d 'today 08:30' +%s); else t=$(date -d 'tomorrow 08:30' +%s); fi; echo $(( t - $(date +%s) )); }
pick() {  # one unclaimed job that fits before 08:30, the FIRST six first, then the longest
  local left=$(left_s) n t
  for n in $FIRST $(cut -f1 $R/jobs.tsv); do
    t=$(awk -F'\t' -v n=$n '$1==n{print $3}' $R/jobs.tsv); [ -n "$t" ] || continue
    [ -e $Q/claim/$n ] && continue
    [ $(( t * 3 / 2 )) -lt $left ] || continue
    mkdir $Q/claim/$n 2>/dev/null && { echo window-mini > $Q/claim/$n/host; echo $n; return; }
  done
}
one() {  # run job $1 on window-mini, holding the ssh session as the blind runner does
  local n=$1 a; a=$(awk -F'\t' -v n=$n '$1==n{print $2}' $R/jobs.tsv)
  date +%s > $Q/run/window-mini/$n; log "START window-mini $n"
  wsl "taskset -c 16-23 nice -n 19 bash ~/jane_sim/runner/run_mod_remote_v4wm.sh ~/jane_sim/runs/r3_sub2_wm ~/jane_sim/trees/r3_sub2 '$n' '$a'; echo WM_RC \$?" 100000 > $L/logs/$n.ssh
  wsl "cat ~/jane_sim/runs/r3_sub2_wm/logs/$n.log" 600 > $L/logs/$n.log
  wsl "cat ~/jane_sim/runs/r3_sub2_wm/results/$n.xml" > $L/results/$n.xml
  sl=$(wsl "awk -F'\t' -v n='$n' '\$1==n' ~/jane_sim/runs/r3_sub2_wm/summary.tsv | tail -1")
  rc=$(awk '/^WM_RC/{print $2}' $L/logs/$n.ssh)
  if [ -z "$rc" ] || [ -z "$sl" ]; then
    log "DIED window-mini $n (ssh ended without a result); requeued"; echo "$(date '+%F %T') window-mini $n" >> $Q/died.txt
    rm -f $Q/run/window-mini/$n; rm -rf $Q/claim/$n; return
  fi
  echo -e "window-mini\t$sl" >> $Q/summary_all.tsv
  echo -e "window-mini\t$n\t$rc\t$(( $(date +%s) - $(cat $Q/run/window-mini/$n) ))" >> $Q/finished.tsv; rm -f $Q/run/window-mini/$n
  bad=$(echo "$sl" | awk -F'\t' '{print ($6!=0 || $4!=0 || $3==0) ? 1 : 0}')
  log "END window-mini $n rc $rc"
  [ "$rc" = 0 ] && [ "$bad" = 0 ] || echo "$(date '+%F %T') window-mini $n rc $rc summary: $sl" >> $Q/FAIL.txt
}
log "R3_WM begin pid $$"
while :; do
  [ -e $R/PAUSE_window-mini ] && { sleep 60; continue; }
  slots=2; grep -q BLIND_DONE $R/blind/run.log 2>/dev/null && slots=7
  running=$(ls $Q/run/window-mini | wc -l)
  if [ $running -lt $slots ]; then
    s=$(wsl 'echo $(ps -eo comm= | grep -cx vvp) $(awk "/MemAvailable/{print int(\$2/1048576)}" /proc/meminfo)')
    v=${s%% *}; m=${s##* }
    if [ -n "$s" ] && [ "$v" -lt 8 ] && [ "$m" -ge 8 ]; then
      n=$(pick)
      if [ -n "$n" ]; then one $n & sleep 20; continue; fi
      [ $running = 0 ] && { log "R3_WM nothing left that fits before 08:30"; break; }
    fi
  fi
  sleep 60
done
wait; log "R3_WM_DONE"
