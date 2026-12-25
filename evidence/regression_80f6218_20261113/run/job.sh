#!/bin/bash
# int5d 80f6218 전 모듈 회귀에서 cocotb 모듈 하나를 자기 사본 폴더에서 실행하고 결과 한 줄을 남기는 작업 스크립트
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/16_INT5D_REG_20261113
name=$1; t0=$(date +%s); echo "START $name $(date '+%F %T')" >> $R/progress.log
D=$R/mods/$name; mkdir -p "$D"
for x in $R/base/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$D/$b"; done
cp -r $R/base/test "$D/test"
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
( cd "$D/test" && timeout 21600 make -B NODUMP=1 COCOTB_TEST_MODULES="$name" > $R/logs/$name.log 2>&1 ); rc=$?
cp "$D/test/results.xml" $R/results/$name.xml 2>/dev/null
n=0; f=0; s=0
if [ -f $R/results/$name.xml ]; then n=$(grep -c "<testcase" $R/results/$name.xml); f=$(grep -c "<failure\|<error" $R/results/$name.xml); s=$(grep -c "<skipped" $R/results/$name.xml); fi
t1=$(date +%s)
printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$name" "$n" "$f" "$s" "$rc" "$((t1-t0))" >> $R/mods.tsv
echo "END $name tests=$n fail=$f skip=$s rc=$rc wall=$((t1-t0))s $(date '+%F %T')" >> $R/progress.log
