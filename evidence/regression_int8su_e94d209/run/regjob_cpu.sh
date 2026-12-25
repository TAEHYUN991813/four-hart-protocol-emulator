#!/bin/bash
# jobs.txt 에서 이름으로 make 인자를 찾아 modrun_cpu.sh 를 부르는 회귀 작업 하나 (인자: 실행 폴더, tree, 이름)
R=$1; W=$2; n=$3
a=$(awk -F'\t' -v n="$n" '$1==n{print $2}' $R/jobs.txt)
exec bash /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/int8run/modrun_cpu.sh "$R" "$W" "$n" "$a"
