#!/bin/bash
# ADD3 의 보드 이미지(새 펌웨어 또는 처음 펌웨어)를 칩 RTL 에서 돌리는 실행기: 개인 빌드 폴더(/dev/shm)에 저장소 트리를 링크
# usage: run_sim_add3.sh <cf_main | cf_old> <core>
set -u
S=$(cd "$(dirname "$0")" && pwd); CF=$(dirname "$S"); J=<work>; V=$J/07_WT/v4_r5_docs_fw_sub3_20261224
M=/dev/shm/jane_cfadd3/$1; OUT=$S/out; mkdir -p $M/test $OUT
[ "$(git -C $V rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "SIM_STOP src is not 8c316b21"; exit 2; }
for d in src macro tools firmware; do ln -sfn $V/$d $M/$d; done
for f in $V/test/*; do b=$(basename $f); case $b in sim_build|__pycache__|results.xml) ;; *) ln -sfn $f $M/test/$b;; esac; done
ln -sfn $CF/sim/test_board_clkfollow.py $M/test/; ln -sfn $S/test_board_add3.py $M/test/
source $J/07_WT/static_k/.venv3p/bin/activate; export PYTHONDONTWRITEBYTECODE=1 CF_DIR=$CF CF_KEY=$1 CF_SIM_VCP=$OUT/vcp_$1.txt
cd $M/test; echo "SIM_START $(date '+%F %T') $1 core $2" | tee $OUT/sim_$1.log
taskset -c $2 nice -n 10 make -f Makefile NODUMP=1 COCOTB_TEST_MODULES=test_board_add3 >> $OUT/sim_$1.log 2>&1; rc=$?
echo "SIM_END $(date '+%F %T') $1 rc $rc" | tee -a $OUT/sim_$1.log; grep -hE "TESTS=" $OUT/sim_$1.log | cut -c50-140; grep -h "^TRUE" $OUT/vcp_$1.txt
