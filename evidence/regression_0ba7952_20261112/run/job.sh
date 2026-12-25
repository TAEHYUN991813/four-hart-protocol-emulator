#!/bin/bash
# gold_int3 병합 트리 회귀에서 cocotb 모듈 하나 또는 대조군 스크립트 하나를 실행하고 시간과 결과를 남기는 작업 스크립트
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/11_GOLD_INT3_REG_20261112
kind=$1; name=$2
t0=$(date +%s); echo "START $kind $name $(date '+%F %T')" >> $R/progress.log
if [ "$kind" = MOD ]; then
  D=$R/mods/$name
  mkdir -p "$D"
  for x in $R/base/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$D/$b"; done
  cp -r $R/base/test "$D/test"
  ( cd "$D/test" && timeout 21600 make -B NODUMP=1 COCOTB_TEST_MODULES="$name" > $R/logs/$name.log 2>&1 ); rc=$?
  cp "$D/test/results.xml" $R/results/$name.xml 2>/dev/null
  rm -rf "$D/test/sim_build"
  n=0; f=0; s=0
  if [ -f $R/results/$name.xml ]; then n=$(grep -c "<testcase" $R/results/$name.xml); f=$(grep -c "<failure\|<error" $R/results/$name.xml); s=$(grep -c "<skipped" $R/results/$name.xml); fi
  t1=$(date +%s)
  printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$name" "$n" "$f" "$s" "$rc" "$((t1-t0))" >> $R/mods.tsv
  echo "END $kind $name tests=$n fail=$f skip=$s rc=$rc wall=$((t1-t0))s $(date '+%F %T')" >> $R/progress.log
else
  L=$R/ctl_logs/$name; mkdir -p "$L"
  cd $R/ctl/test
  case $name in
    controls) CTRL_LOG=$L/run timeout 21600 ./controls.sh 1 > $L/out.txt 2>&1; rc=$? ;;
    controls_symmetry) CTRL_LOG=$L/run timeout 21600 ./controls_symmetry.sh 1 > $L/out.txt 2>&1; rc=$? ;;
    controls_margin) CTRL_LOG=$L/run timeout 21600 ./controls_margin.sh 1 > $L/out.txt 2>&1; rc=$? ;;
    controls_inject) CTRL_LOG=$L/run timeout 21600 ./controls_inject.sh 1 > $L/out.txt 2>&1; rc=$? ;;
    controls_can_fc) CTRL_LOG=$L/run timeout 21600 ./controls_can_fc.sh > $L/out.txt 2>&1; rc=$? ;;
    iss_mutants) timeout 21600 python3 iss_mutants.py --tmp $L/tmp --jobs 1 > $L/out.txt 2>&1; rc=$? ;;
  esac
  t1=$(date +%s)
  printf "%s\t%s\t%s\n" "$name" "$rc" "$((t1-t0))" >> $R/ctl.tsv
  echo "END $kind $name rc=$rc wall=$((t1-t0))s $(date '+%F %T')" >> $R/progress.log
fi
