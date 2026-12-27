#!/bin/bash
# 지어낸 프로토콜(5 차) 시험 하나를 칩 전체 시험대(트리 e2efae78 = inv5_base 의 src·tb.v)와 kit 의 node·wires 로, 비트와 같은 -DSYNTHESIS 를 더해 Icarus 로 돌려 tb 최상위 신호만 담은 VCD 를 만드는 스크립트 (sim_inv.sh 사본) (sub2, 12-26)
# usage: [CORES=10] sim_inv5.sh <stage/<id> dir> <id> <test function> <job> [kit dir]
#   -> sim/<job>/test/tb.vcd, sim/<job>/sim.log, sim/<job>/done; exit 0 only if exactly that one test ran and passed
# Differs from sim_inv.sh: kit default $B/inv5_kit, every .pe of the stage dir (it holds only that protocol's), the test
# filter anchored on '.<test>$', and a check that the log ran that test by name.
set -u
B=$(cd "$(dirname "$0")/.." && pwd); T=$B/tree_e2efae78; P=$(realpath "$1"); id=$2; tf=$3; job=$4; K=${5:-$B/inv5_kit}
D=$B/sim/$job; rm -rf "${D:?}"; mkdir -p $D/firmware
for e in $(ls $T); do case $e in test|firmware) ;; *) ln -s $T/$e $D/$e;; esac; done
cp -r $T/test $D/test; rm -rf $D/test/sim_build $D/test/results.xml; cp $K/node.py $K/wires.py $D/test/; cp $P/*.py $D/test/
cp $P/*.pe $D/firmware/
[ -e $D/firmware/$id.pe ] || { echo "SIM_STOP no firmware $id.pe" | tee $D/done; exit 2; }
[ "$(grep -c '$dumpvars(0, tb);' $D/test/tb.v)" = 1 ] || { echo "SIM_STOP tb.v dumpvars" | tee $D/done; exit 2; }
sed -i 's/$dumpvars(0, tb);/$dumpvars(1, tb);/' $D/test/tb.v
cd $D/test && env COMPILE_ARGS=-DSYNTHESIS PYTHONDONTWRITEBYTECODE=1 nice -n 19 taskset -c ${CORES:-10} timeout ${SIM_TL:-3600} make -B FST=-vcd COCOTB_TEST_MODULES=test_$id COCOTB_TEST_FILTER="\\.$tf\$" > $D/sim.log 2>&1; rc=$?
[ -f tb.fst ] && mv tb.fst tb.vcd
rm -rf sim_build
r=$(grep -oE "TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+" $D/sim.log | tail -1)
n=$(grep -cE "running test_$id\.$tf \(1/1\)" $D/sim.log)
echo "SIM_DONE $job rc $rc $r ran_by_name $n vcd $(stat -c %s tb.vcd 2>/dev/null) $(date +%T)" | tee $D/done
case "$r" in "TESTS=1 PASS=1 FAIL=0"*) [ "$n" = 1 ] && exit 0;; esac; exit 1
