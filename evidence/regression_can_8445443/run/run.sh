#!/bin/bash
# 제출 tree 8445443(src 3bd13cb7 + can_gen 1ce65447) 사본에서 can_gen 을 읽는 CAN 모듈 5개와 대조군 3개를 병렬 4줄로 다시 돌리는 스크립트
S=/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cand66
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
mod() { n=$1; shift; t=$SECONDS
  ( cd $S/tree/test && systemd-run --user --scope -q -p MemoryMax=2G timeout 14400 make -B NODUMP=1 SIM_BUILD=sim_build/$n \
      COCOTB_RESULTS_FILE=$S/out/$n.xml "$@" > $S/out/$n.log 2>&1 )
  echo "$(date +%T) $n rc=$? $((SECONDS-t)) s $(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*' $S/out/$n.log | tail -1)"; }
ctl() { n=$1; t=$SECONDS
  ( cd $S/tree/test && CTRL_LOG=$S/out/$n systemd-run --user --scope -q -p MemoryMax=2G timeout 14400 bash $n.sh > $S/out/$n.log 2>&1 )
  echo "$(date +%T) $n rc=$? $((SECONDS-t)) s $(tail -1 $S/out/$n.log)"; }
( mod test_can_b500 COCOTB_TEST_MODULES=test_can_b500 ) &
( mod test_can_gen COCOTB_TEST_MODULES=test_can_gen ) &
( mod test_can_j7 -f Makefile TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7; mod test_can_fc COCOTB_TEST_MODULES=test_can_fc; mod test_can_dist COCOTB_TEST_MODULES=test_can_dist ) &
( ctl controls_can_tx; ctl controls_can_j7; ctl controls_can_fc ) &
wait
