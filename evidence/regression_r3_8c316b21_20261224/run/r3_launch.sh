#!/bin/bash
# r3_full 의 run 하나를 그 PC 에서 띄워 끝나면 done/<run> 에 종료 코드를 남기는 실행기 (sub2, PREREG_r3_full.md)
RR=$1; T=$2; n=$3; runner=$4; cores=$5
a=$(awk -F'\t' -v n="$n" '$1==n{print $2}' $RR/jobs.tsv)
[ -n "$a" ] || { echo 99 > $RR/done/$n; exit 1; }
if [ -n "$cores" ]; then taskset -c $cores nice -n 19 bash $runner $RR $T "$n" "$a"; else nice -n 19 bash $runner $RR $T "$n" "$a"; fi
echo $? > $RR/done/$n
