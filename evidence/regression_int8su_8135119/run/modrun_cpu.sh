#!/bin/bash
# 고정 tree 사본에서 cocotb 실행 하나를 돌리는 작업 스크립트: 프로세스마다 CPU 21600 s 한도(ulimit -t, 얼린 시간은 세지 않음)와 벽시계 12 h 안전 한도
R=$1; W=$2; name=$3; margs=$4; t0=$(date +%s)
D=$R/mods/$name; mkdir -p "$D" $R/logs $R/results
for x in $W/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$D/$b"; done
rm -rf "$D/test"; cp -r $W/test "$D/test"; rm -rf "$D/test/sim_build" "$D/test/results.xml"
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
( cd "$D/test" && ulimit -t 21600 && timeout 43200 make -B NODUMP=1 $margs > $R/logs/$name.log 2>&1 ); rc=$?
cp "$D/test/results.xml" $R/results/$name.xml 2>/dev/null
n=0; f=0; s=0
if [ -f $R/results/$name.xml ]; then n=$(grep -c "<testcase" $R/results/$name.xml); f=$(grep -c "<failure\|<error" $R/results/$name.xml); s=$(grep -c "<skipped" $R/results/$name.xml); fi
echo "END $name tests=$n fail=$f skip=$s rc=$rc wall=$(( $(date +%s)-t0 ))s $(date '+%T')" >> $R/progress.log
rm -rf "$D/test/sim_build" "$D/test/results.xml"
