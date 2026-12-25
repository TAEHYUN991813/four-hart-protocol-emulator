#!/bin/bash
# sigrok 목록의 시험 하나를 heldout/sigrok_list/run_row.sh 와 같은 꼴(그 작업 트리의 사본, ROW_FW 로 펌웨어)로, 비트와 같은 -DSYNTHESIS 로 돌려 tb 최상위 신호만 담은 VCD 를 만드는 스크립트 (sub2, 12-26)
# usage: [CORES=8] sim_sigrok.sh <work tree> <row> <test function> <job>   -> sim/<job>/test/tb.vcd, sim/<job>/sim.log, sim/<job>/done
set -u
B=$(cd "$(dirname "$0")/.." && pwd); WT=$(realpath "$1"); row=$2; tf=$3; job=$4; D=$B/sim/$job
rm -rf "${D:?}"; mkdir -p $D
( cd $WT && tar --exclude=.git --exclude=heldout/sigrok_list/runs --exclude=heldout/sigrok_list/runs_judge_all -cf - src test firmware tools spec macro info.yaml heldout/sigrok_list 2>/dev/null ) | tar -xf - -C $D
cp $WT/heldout/sigrok_list/test/test_$row.py $D/test/ || { echo "SIM_STOP no test_$row.py" | tee $D/done; exit 2; }
[ "$(grep -c '$dumpvars(0, tb);' $D/test/tb.v)" = 1 ] || { echo "SIM_STOP tb.v dumpvars" | tee $D/done; exit 2; }
sed -i 's/$dumpvars(0, tb);/$dumpvars(1, tb);/' $D/test/tb.v
mkdir -p $D/rowout; export ROW_FW=$D/heldout/sigrok_list/fw/$row.pe ROW_OUT=$D/rowout PYTHONDONTWRITEBYTECODE=1
cd $D/test && env COMPILE_ARGS=-DSYNTHESIS nice -n 19 taskset -c ${CORES:-8} timeout ${SIM_TL:-3600} make -B FST=-vcd COCOTB_TEST_MODULES=test_$row COCOTB_TEST_FILTER="$tf\$" > $D/sim.log 2>&1; rc=$?
[ -f tb.fst ] && mv tb.fst tb.vcd
rm -rf sim_build
r=$(grep -oE "TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+" $D/sim.log | tail -1); echo "SIM_DONE $job rc $rc $r vcd $(stat -c %s tb.vcd 2>/dev/null) $(date +%T)" | tee $D/done
case "$r" in "TESTS=1 PASS=1 FAIL=0"*) exit 0;; *) exit 1;; esac
