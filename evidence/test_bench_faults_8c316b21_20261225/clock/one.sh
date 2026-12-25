#!/bin/bash
# 커밋된 시험대(661e84d5)에서 시험 하나를 돌려 클록 발생기 수, 위상, 실제 주기를 재는 도구
# usage: one.sh <core> <module.test> <make args...>
C=$1; K=$2; shift 2; D=/dev/shm/jane_clkold; cd $D; export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
T=$(mktemp -d $D/t.XXXXXX); cp -r tree/. $T/; cp clkmon.py $T/test/clkmon.py; t0=$(date +%s); L=out/$K.log
( cd $T/test && timeout 14400 taskset -c $C nice -n 19 make -B NODUMP=1 "$@" COCOTB_TEST_FILTER="$K" > $D/$L 2>&1 ); rc=$?
n=$(/usr/bin/grep -c CLKMON $L); w=$(/usr/bin/grep -c 'CLKMON.*WRONG' $L); p=$(/usr/bin/grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+' $L | tail -n 1); ph=$(/usr/bin/grep -oE 'phases \[[^]]*\] of [0-9]+' $L | awk '{if(length($0)>length(l))l=$0} END{print substr(l,1,90)}')
printf 'many\t%s\trc=%s\t%s s\t%s\tstarts %s\tWRONG %s\t%s\n' $K $rc $(( $(date +%s) - t0 )) "$p" $n $w "$ph" >> results.txt; tail -n 1 results.txt; rm -rf "${T:?}/sim_build" "${T:?}"
