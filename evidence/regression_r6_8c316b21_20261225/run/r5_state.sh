#!/bin/bash
# r5_full 분배기가 한 PC 의 끝 표지, 살아 있는 run(과 로그가 자라지 않은 초), Jane run 의 RSS 합(MiB, 세션 단위), 부하 평균을 한 번에 읽는 도우미 (r5_dispatch.sh check 가 씀)
RR=$1; cd $RR || exit 1
for f in done/*; do [ -e "$f" ] && echo "DONE ${f#done/} $(cat "$f")"; done
P=$(ps -eo sid=,rss=); rss=0; now=$(date +%s)
for f in pid/*; do
  [ -e "$f" ] || continue; n=${f#pid/}; [ -e "done/$n" ] && continue
  case "$n" in *.stopped.*) continue ;; esac
  s=$(echo "$P" | awk -v g="$(cat "$f")" '$1==g{s+=$2; k++} END{print k ? s : -1}')
  if [ "$s" -ge 0 ]; then age=$(( now - $(stat -c %Y logs/$n.log 2>/dev/null || echo $now) )); echo "ALIVE $n $age"; rss=$((rss + s)); fi
done
echo "RSS $((rss / 1024))"; echo "LOAD $(cut -d' ' -f1 /proc/loadavg)"
