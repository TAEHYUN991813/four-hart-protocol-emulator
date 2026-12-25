#!/bin/bash
# seatalk1 심은 버그 대조군을 각자 지정 시험에 한 번씩 돌려 실패(FAIL)해야 통과로 적는 실행기
# Usage (from a private run folder that is a copy of test/, sibling of src/):
#   ../test/fw_controls/seatalk1_run.sh [name ...]     default: all five
# Writes ctl_<name>.log and keeps tb.fst of cmdbit_all as ctl_cmdbit_all.fst (judge control 3).
declare -A T=([no_readback]=test_seatalk1_tx_collision [idle10]=test_seatalk1_tx_wait_idle [idle9]=test_seatalk1_tx_wait_idle
              [cmdbit_all]=test_seatalk1_tx_datagrams [no_cancel]=test_seatalk1_rx_cancel
              [msb_first]=test_seatalk1_rx_datagrams)
names=${*:-"no_readback idle9 cmdbit_all no_cancel msb_first"}
for n in $names; do
    t=${T[$n]}; m=${t%_*}; m=${m%_*}
    case $t in *_tx_*) m=test_seatalk1_tx;; *) m=test_seatalk1_rx;; esac
    SEATALK1_FW=$(realpath ../test/fw_controls/seatalk1_$n.pe) timeout 5400 \
        make -B COCOTB_TEST_MODULES=$m COCOTB_TEST_FILTER=$t > ctl_$n.log 2>&1
    if grep -q "TESTS=1 PASS=0 FAIL=1" ctl_$n.log; then v="CAUGHT (test failed)"; else v="NOT CAUGHT"; fi
    [ $n = cmdbit_all ] && cp tb.fst ctl_cmdbit_all.fst
    echo "$(date -u +%FT%TZ) $n $t: $v; $(grep -m1 -E 'Error' ctl_$n.log | sed 's/^ *//' | cut -c1-200)"
done
