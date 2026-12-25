#!/bin/bash
# coreiso v2 변이 2~6 을 bmc3 -T 14400 으로 다시 돌리는 실행기(sub3, 12-23), 동시 2 개, 코어 10,11, nice 19
D=$(cd "$(dirname "$0")/.." && pwd); O=$D/rerun_T14400; ABC=$HOME/jane_formal/oss-cad-suite/bin/yosys-abc
one() { i=$1; s=$(date +%s); nice -n 19 taskset -c 10,11 timeout 29400 $ABC -c "read_aiger $D/m$i.aig; fold; strash; bmc3 -F 60 -T 14400 -v;" > $O/m$i.bmc3.log 2>&1
  r=$(grep -oE "was asserted in frame [0-9]+|No output asserted in [0-9]+ frames" $O/m$i.bmc3.log | tail -1); echo "M$i $r elapsed_s=$(( $(date +%s) - s ))" >> $O/summary.txt; }
one 2 & one 3; wait; one 4 & one 5; wait; one 6; echo RERUN_DONE >> $O/summary.txt
