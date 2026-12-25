#!/bin/bash
# sigrok 목록 한 행의 cocotb 시험을 작업 트리의 사본(/dev/shm)에서 핀 기록(EDGE_LOG)과 함께 돌리는 공용 실행기(src·test·firmware 는 바꾸지 않음)
# usage: run_row.sh <row> [FW=<file in fw/> for a planted-bug run]    e.g. run_row.sh stepper_motor   |   FW=stepper_motor_bug.pe run_row.sh stepper_motor
# The row's test is heldout/sigrok_list/test/test_<row>.py; it reads its firmware path from $ROW_FW (default fw/<row>.pe) and
# writes $ROW_OUT/expect.json (see RULES_for_agents.md). Output: heldout/sigrok_list/runs/<row>[_<fw>]/{sim.log, results.xml, edges.log, expect.json}
set -u
S=$(cd "$(dirname "$0")" && pwd); WT=$(cd "$S/../.." && pwd); ROW=${1:?row}
FWF=${FW:-$ROW.pe}; TAG=$ROW; [ -n "${FW:-}" ] && TAG=${ROW}_${FWF%.pe}
SC=/dev/shm/sigrok_rows/$TAG; OUT=$S/runs/$TAG
rm -rf "${SC:?}" "${OUT:?}"; mkdir -p $SC $OUT
( cd $WT && tar --exclude=.git --exclude=heldout/sigrok_list/runs -cf - src test firmware tools spec macro info.yaml heldout/sigrok_list 2>/dev/null ) | tar -xf - -C $SC
cp $S/test/test_$ROW.py $SC/test/ || exit 3
export ROW_FW=$SC/heldout/sigrok_list/fw/$FWF ROW_OUT=$OUT PYTHONDONTWRITEBYTECODE=1
start=$(date +%s)
( cd $SC/test && taskset -c 5,6 nice -n 19 make -s -B NODUMP=1 COCOTB_TEST_MODULES=test_$ROW EDGE_LOG=$OUT/edges.log COCOTB_RESULTS_FILE=$OUT/results.xml ) > $OUT/sim.log 2>&1
rc=$?; echo "ROW $TAG rc $rc wall $(( $(date +%s) - start )) s $(grep -a -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]*' $OUT/sim.log | tail -1)"
rm -rf "${SC:?}"
