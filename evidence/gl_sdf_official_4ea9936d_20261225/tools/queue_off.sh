#!/bin/bash
# 공식 레이아웃 SDF(final/sdf)로 G1·T2·T1fix·G9·G5 를 linux-mini 의 지정 코어에 하나씩 띄우는 대기열(sub2, 2026-12-25): 코어는 slots.conf, 한 run 최대 메모리는 peak_kb.conf, 남는 메모리 6 GB 유지, 08:00 이후 새 시작 없음
D=$(cd "$(dirname "$0")" && pwd); H=<account>@<address>
R=<work>/07_WT/v4_harden_20261223
OS=<work>/GATE/v3v4_20261222/official_ci_v4_gdslogs_20261225/x/runs/wokwi/final/sdf
TAG=gl_sdf_offv4_4ea9936d; KEEP_KB=6291456; mkdir -p $D/logs $D/running
until [ -s $D/PREREG_sdf_official_v4.md.ots ] && (cd $D && sha256sum -c --quiet SHA256SUMS_sdf_official_v4.txt); do echo "$(date +%T) waiting for stamp/sha"; sleep 60; done
avail() { ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "awk '/MemAvailable/{print \$2}' /proc/meminfo" 2>/dev/null || echo 0; }
freecore() { for c in $(grep -oE '^[0-9]+' $D/slots.conf); do b=0; for f in $D/running/*; do [ -f "$f" ] || continue; read rc rp < "$f"; [ "$rc" = "$c" ] && kill -0 "$rp" 2>/dev/null && b=1; done; [ $b = 0 ] && { echo $c; return; }; done; }
while IFS='|' read key c mod filt; do
  [ -z "$key" ] && continue
  grep -q " start $key " $D/started.txt 2>/dev/null && continue
  while :; do
    [ "$(date +%H%M)" -ge 0800 ] && { echo "$(date +%T) QUEUE_OFF STOP: 08:00 passed, $key and later not started" >> $D/done.txt; exit 0; }
    core=$(freecore); peak=$(cat $D/peak_kb.conf 2>/dev/null || echo 99999999); a=$(avail)
    [ -n "$core" ] && [ $((a - peak)) -ge $KEEP_KB ] && break
    sleep 60
  done
  log=$D/logs/${key}_lm.log
  setsid bash -c "REPO=$R FLOW=$R/runs/wokwi SDF_DIR=$OS TAG=$TAG CPUS=$core NL_NAMES_FILE=$D/nl_names_4ea9936d.py bash $D/remote_gl_tc_pf_v4.sh $c $mod '$filt' < /dev/null > $log 2>&1; echo \"\$(date +%T) ${key}_lm \$(tail -1 $log) official_sdf host=linux-mini core=$core\" >> $D/done.txt" > /dev/null 2>&1 < /dev/null &
  lp=$!; echo "$core $lp" > $D/running/$key
  for i in $(seq 1 60); do grep -q "REMOTE_GL started" $log 2>/dev/null && break; kill -0 $lp 2>/dev/null || break; sleep 10; done
  echo "$(date +%T) start $key core=$core localpid=$lp avail_kb=$a $(grep -o 'pid=[0-9]*' $log)" >> $D/started.txt
  sleep 300
done < $D/queue_off_list.txt
echo "$(date +%T) QUEUE_OFF END all started" >> $D/done.txt
