#!/bin/bash
# r5_full 의 run 하나를 돌리고 done/<run> 에 종료 코드를 남기는 실행기 (r5_dispatch.sh check 가 씀). 분배기가 setsid taskset nice 로 이 껍데기째 띄우므로 cp 와 집계도 그 코어에서 돎
RR=$1; T=$2; n=$3; cores=$4; nicev=$5; to=$6; t0a=$7; shift 7         # t0a: 이 시도의 표지(X1)
ps -o sid= -p $$ | tr -d ' ' > $RR/pid/$n                      # B3: 세션 ID(timeout 이 새 프로세스 그룹을 만들어도 세션은 같음)
rm -f $RR/done/$n $RR/results/$n.xml                            # M5: 옛 끝 표지와 결과를 지움
[ -e $RR/logs/$n.log ] && mv $RR/logs/$n.log $RR/logs/$n.log.$(date +%s)
. $RR/env.sh
t0=$(date +%s); D=$RR/mods/$n; mkdir -p "$D"
for x in $T/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$D/$b"; done
rm -rf "$D/test"; cp -r $T/test "$D/test"; rm -rf "$D/test/sim_build" "$D/test/results.xml"
( cd "$D/test" && exec taskset -c "$cores" nice -n "$nicev" timeout "$to" make -B NODUMP=1 "$@" ) > $RR/logs/$n.log 2>&1; rc=$?
cp "$D/test/results.xml" $RR/results/$n.xml 2>/dev/null
N=0; F=0; S=0
if [ -s $RR/results/$n.xml ]; then N=$(grep -o "<testcase" $RR/results/$n.xml | wc -l); F=$(grep -o "<failure\|<error" $RR/results/$n.xml | wc -l); S=$(grep -o "<skipped" $RR/results/$n.xml | wc -l); fi
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$n" $N $((N-F-S)) $F $S $rc $(( $(date +%s)-t0 )) "$(hostname)" "$cores" >> $RR/summary.tsv
rm -rf "$D"
echo "$rc $t0a" > $RR/done/$n
