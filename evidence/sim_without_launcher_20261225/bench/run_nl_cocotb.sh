#!/bin/bash
# 정답을 숨긴 시험의 cocotb 시험대(run_ka_sim.sh 의 사본)를 펌웨어만 골라 돌리는 실행기: 빌드는 /dev/shm 에 두고 KA SIM 줄만 결과 파일에 남김
# usage: run_nl_cocotb.sh <build name> <core> "<T,S;T,S;...>" [firmware .pe] [told period in ticks, or 0]
set -u
F=$(cd "$(dirname "$0")" && pwd); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; V=$J/07_WT/v4_demo_readme_director_20261225
N=$1; CORE=$2; export KA_SETS="$3"; M=/dev/shm/jane_nolauncher/cocotb; OUT=$F/out; mkdir -p $M/test $OUT
export NL_FW=${4:-$V/fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe} NL_TOLD=${5:-0}
[ "$(git -C $V rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "src is not 8c316b21"; exit 2; }
for d in src macro tools host docs firmware fpga; do ln -sfn $V/$d $M/$d; done
for f in $V/test/*; do b=$(basename $f); case $b in sim_build|__pycache__|results.xml) ;; *) ln -sfn $f $M/test/$b;; esac; done
cp $F/test_nl.py $M/test/test_nl.py
source $J/07_WT/static_k/.venv3p/bin/activate; export PYTHONDONTWRITEBYTECODE=1
OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite
export VERILATOR_ROOT=$OSS/share/verilator PATH=$VIRTUAL_ENV/bin:$OSS/bin:$PATH
cd $M/test; echo "SIM_START $(date '+%F %T') $N core $CORE fw $(basename $NL_FW) $(sha256sum < $NL_FW | cut -c1-16) told $NL_TOLD sets $KA_SETS" | tee $OUT/$N.log
taskset -c $CORE nice -n 10 make -f Makefile NODUMP=1 COCOTB_TEST_MODULES=test_nl SIM=verilator FST= EXTRA_ARGS="--timing -Wno-fatal -Wno-lint -Wno-style" >> $OUT/$N.log 2>&1; rc=$?
echo "SIM_END $(date '+%F %T') $N rc $rc" | tee -a $OUT/$N.log; \grep -o "KA SIM.*" $OUT/$N.log > $OUT/$N.txt; cat $OUT/$N.txt; \grep -E "TESTS=" $OUT/$N.log | tail -1
