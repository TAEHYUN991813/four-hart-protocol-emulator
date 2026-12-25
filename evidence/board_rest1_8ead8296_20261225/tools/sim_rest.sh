#!/bin/bash
# 남은 펌웨어 시험 하나를 e2efae78 트리의 RTL(-DSYNTHESIS, 비트와 같은 전선 지연)로 돌려 tb 최상위 신호만 담은 VCD 를 만드는 스크립트 (sub2, 12-25; board_v4 sim_row.sh·rsim_local.sh 사본)
# usage: [CORES=8] [MAKE_VARS="ETH_PB=1"] sim_rest.sh <job> <cocotb module> <testcase>      -> sim/<job>/test/tb.vcd (sim -> /dev/shm), sim/<job>/sim.log, sim/<job>/done
set -u
B=$(cd "$(dirname "$0")/.." && pwd); T=$B/tree_e2efae78; D=$B/sim/$1
rm -rf "${D:?}"; mkdir -p $D
for e in $(ls $T); do [ $e = test ] || ln -s $T/$e $D/$e; done
cp -r $T/test $D/test
[ "$(grep -c '$dumpvars(0, tb);' $D/test/tb.v)" = 1 ] || { echo "SIM_STOP tb.v dumpvars" | tee $D/done; exit 2; }
sed -i 's/$dumpvars(0, tb);/$dumpvars(1, tb);/' $D/test/tb.v
cd $D/test && env COMPILE_ARGS=-DSYNTHESIS nice -n 19 taskset -c ${CORES:-8} timeout ${SIM_TL:-5400} make -B FST=-vcd ${MAKE_VARS:-} COCOTB_TEST_MODULES=$2 COCOTB_TEST_FILTER="$3\$" > $D/sim.log 2>&1; rc=$?
[ -f tb.fst ] && mv tb.fst tb.vcd
rm -rf sim_build
r=$(grep -oE "TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+" $D/sim.log | tail -1); echo "SIM_DONE $1 rc $rc $r vcd $(stat -c %s tb.vcd 2>/dev/null) $(date +%T)" | tee $D/done
case "$r" in "TESTS=1 PASS=1 FAIL=0"*) exit 0;; *) exit 1;; esac
