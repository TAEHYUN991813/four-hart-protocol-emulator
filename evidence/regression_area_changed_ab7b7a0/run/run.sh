#!/bin/bash
# 통합 tree ab7b7a0(면적판 src 7ba97c50) 사본에서 1ace5f4 뒤에 바뀐 시험·펌웨어·host 를 읽는 모듈 8개와 CAN 대조군 3개를 병렬 5줄로 돌리는 스크립트
S=/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/canarea
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
R=$S/run
mod() { n=$1; shift; t=$SECONDS
  ( cd $S/tree/test && systemd-run --user --scope -q -p MemoryMax=2G timeout 14400 make -B NODUMP=1 SIM_BUILD=sim_build/$n \
      COCOTB_RESULTS_FILE=$R/results/$n.xml "$@" > $R/logs/$n.log 2>&1 ); rc=$?
  s=$(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*' $R/logs/$n.log | tail -1)
  tt=$(echo "$s" | sed -n 's/TESTS=\([0-9]*\).*/\1/p'); f=$(echo "$s" | sed -n 's/.*FAIL=\([0-9]*\).*/\1/p'); k=$(echo "$s" | sed -n 's/.*SKIP=\([0-9]*\).*/\1/p')
  echo "END $n tests=${tt:-0} fail=${f:-0} skip=${k:-0} rc=$rc wall=$((SECONDS-t))s $(date +%T)" >> $R/progress.log; }
ctl() { n=$1; t=$SECONDS
  ( cd $S/tree/test && CTRL_LOG=$S/ctl/$n systemd-run --user --scope -q -p MemoryMax=2G timeout 14400 bash $n.sh > $S/ctl/$n.txt 2>&1 )
  echo "$(date +%T) $n rc=$? $((SECONDS-t)) s $(tail -1 $S/ctl/$n.txt)" >> $S/ctl/progress.log; }
date +%T > $R/start.txt
( mod test_can_b500 COCOTB_TEST_MODULES=test_can_b500 ) &
( mod test_host_bringup COCOTB_TEST_MODULES=test_host_bringup; mod test_sdf COCOTB_TEST_MODULES=test_sdf ) &
( mod test_can_gen COCOTB_TEST_MODULES=test_can_gen; mod test_can_dist COCOTB_TEST_MODULES=test_can_dist ) &
( mod test_host_partial COCOTB_TEST_MODULES=test_host_partial; mod test_can_j7 -f Makefile TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7; mod test_can_fc COCOTB_TEST_MODULES=test_can_fc ) &
( ctl controls_can_tx; ctl controls_can_j7; ctl controls_can_fc ) &
wait
echo "RUN DONE $(grep -c '^END' $R/progress.log) jobs; failing: $(grep '^END' $R/progress.log | grep -v ' fail=0 skip=[0-9]* rc=0 ' | awk '{print $2}' | tr '\n' ' ')"
cat $S/ctl/progress.log
