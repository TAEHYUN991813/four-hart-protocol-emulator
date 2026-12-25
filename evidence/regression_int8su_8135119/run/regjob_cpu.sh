#!/bin/bash
# jobs.txt 에서 이름으로 make 인자를 찾아 modrun_cpu.sh 를 부르는 회귀 작업 하나 (인자: 실행 폴더, tree, 이름)
R=$1; W=$2; n=$3
a=$(awk -F'\t' -v n="$n" '$1==n{print $2}' $R/jobs.txt)
exec bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/30_INT7_20261115/regress_int8su_8135119/modrun_cpu.sh "$R" "$W" "$n" "$a"
