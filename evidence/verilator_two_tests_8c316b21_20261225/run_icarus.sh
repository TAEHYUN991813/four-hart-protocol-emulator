#!/bin/bash
# 두 시험의 원인 실험을 Icarus 로 코어 12 에서 돌리는 도구
. /home/th/jane_sim/env.sh; cd /home/th/jane_sim/vl_cause_director; : > ic_results.txt
for o in 0 5 9 13; do cp -r ../clkscan_director/tree t$o; cp test_vl_cause.py t$o/test/
  ( cd t$o/test; OFF_NS=$o taskset -c 12 nice -n 10 make -B NODUMP=1 COCOTB_TEST_MODULES=test_vl_cause COCOTB_TEST_FILTER=$([ $o = 0 ] && echo test_ || echo test_1553) > ../../ic_$o.log 2>&1 )
  grep -hoE "INS u_core.*|response times .*|TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+" ic_$o.log | sort -u | cut -c1-260 | sed "s/^/icarus off $o ns: /" >> ic_results.txt
done; echo "IC_DONE $(date '+%F %T')" >> ic_results.txt
