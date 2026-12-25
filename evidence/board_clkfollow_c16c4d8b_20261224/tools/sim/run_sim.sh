#!/bin/bash
# clkfollow 보드 시험의 RTL 시뮬레이션(코어 9 고정, nice 19)을 r5 tree 를 가리키는 개인 빌드 폴더에서 돌리고, 나온 VCP 원문을 판정기로 읽어 예측표를 만드는 스크립트
# usage: bash sim/run_sim.sh      (writes sim/out/: sim.log, vcp_sim.txt, prediction_table.txt)
set -u
S=$(cd "$(dirname "$0")" && pwd); CF=$(dirname "$S")
T=<work>/GATE/v3v4_20261222/r5_clkfollow_sub2/tree
VENV=<work>/07_WT/static_k/.venv3p
M=$S/mod; OUT=$S/out; mkdir -p $M/test $OUT
for d in src macro tools firmware; do ln -sfn $T/$d $M/$d; done
for f in $T/test/*; do b=$(basename $f); [ "$b" = sim_build ] || [ "$b" = __pycache__ ] || ln -sfn $f $M/test/$b; done
ln -sfn $S/test_board_clkfollow.py $M/test/test_board_clkfollow.py
[ "$(git -C <work>/07_WT/r5_pelwin_sub2 rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "SIM_STOP worktree src is not 8c316b21"; exit 2; }
diff -rq $T/src <work>/07_WT/r5_pelwin_sub2/src > /dev/null || { echo "SIM_STOP tree/src differs from the worktree src"; exit 2; }
source $VENV/bin/activate
export PYTHONDONTWRITEBYTECODE=1 CF_DIR=$CF CF_SIM_VCP=$OUT/vcp_sim.txt
cd $M/test
echo "SIM_START $(date '+%F %T') core 9 nice 19" | tee $OUT/sim.log
taskset -c 9 nice -n 19 make -f Makefile NODUMP=1 COCOTB_TEST_MODULES=test_board_clkfollow >> $OUT/sim.log 2>&1
rc=$?
echo "SIM_END $(date '+%F %T') rc $rc" | tee -a $OUT/sim.log
grep -E "FAIL|PASS=|TESTS=" $OUT/sim.log | tail -3
python3 -B $CF/judge_board_clkfollow.py --sim $OUT/vcp_sim.txt > $OUT/prediction_table.txt 2>&1; echo "JUDGE_ON_SIM rc $?"
tail -40 $OUT/prediction_table.txt
