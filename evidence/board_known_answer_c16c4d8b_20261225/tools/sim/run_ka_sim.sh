#!/bin/bash
# 정답을 아는 시험의 시뮬레이션 실행기: r6 커밋의 트리를 /dev/shm 에 링크한 개인 빌드 폴더에서 Verilator(기본) 또는 Icarus 로 돌리고 KA SIM 줄만 결과 파일에 남김
# usage: run_ka_sim.sh <build name> <core> "<T,S;T,S;...>" [icarus]
set -u
F=$(cd "$(dirname "$0")" && pwd); J=<work>; V=$J/07_WT/r6_clkfollow_sub2
N=$1; CORE=$2; export KA_SETS="$3"; SIMU=${4:-verilator}; M=/dev/shm/jane_ka/$N; OUT=$F/out; mkdir -p $M/test $OUT
[ "$(git -C $V rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "src is not 8c316b21"; exit 2; }
for d in src macro tools host docs firmware fpga; do ln -sfn $V/$d $M/$d; done
for f in $V/test/*; do b=$(basename $f); case $b in sim_build|__pycache__|results.xml) ;; *) ln -sfn $f $M/test/$b;; esac; done
cp $F/test_ka.py $M/test/test_ka.py
source $J/07_WT/static_k/.venv3p/bin/activate; export PYTHONDONTWRITEBYTECODE=1
OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; EX=()
[ $SIMU = verilator ] && { export VERILATOR_ROOT=$OSS/share/verilator PATH=$VIRTUAL_ENV/bin:$OSS/bin:$PATH; EX=(SIM=verilator FST= EXTRA_ARGS="--timing -Wno-fatal -Wno-lint -Wno-style"); }
cd $M/test; echo "SIM_START $(date '+%F %T') $N core $CORE $SIMU sets $KA_SETS" | tee $OUT/$N.log
taskset -c $CORE nice -n 10 make -f Makefile NODUMP=1 COCOTB_TEST_MODULES=test_ka "${EX[@]}" >> $OUT/$N.log 2>&1; rc=$?
echo "SIM_END $(date '+%F %T') $N rc $rc" | tee -a $OUT/$N.log; \grep -o "KA SIM.*" $OUT/$N.log > $OUT/$N.txt; cat $OUT/$N.txt; \grep -E "TESTS=" $OUT/$N.log | tail -1
