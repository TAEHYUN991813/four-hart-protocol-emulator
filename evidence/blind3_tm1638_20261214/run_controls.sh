#!/bin/bash
# tm1638 심은 버그 대조군 3 개와 경계 시험 모듈을 한 번에 하나씩 돌리고 로그·결과·핀 VCD 를 남기는 스크립트
set -u
cd "$(dirname "$0")/../../test"
E=../evidence/blind3_tm1638_20261214
for c in write_msb_first twait_1200ns key_bit_read_after_fall; do
  echo "control $c start $(date -u +%FT%TZ)"
  TM1638_FW=$PWD/$E/controls/tm1638_$c.pe timeout 3600 make -B COCOTB_TEST_MODULES=test_tm1638 > $E/ctl_$c.log 2>&1
  cp results.xml $E/ctl_${c}_results.xml
  grep -a "TESTS=" $E/ctl_$c.log
  grep -aE "^\*\* test_tm1638\." $E/ctl_$c.log
  if [ $c = write_msb_first ]; then fst2vcd tb.fst | python3 $E/vcd_pins.py $E/ctl_${c}_pins.vcd; fi
done
echo "bound start $(date -u +%FT%TZ)"
timeout 3600 make -B COCOTB_TEST_MODULES=test_tm1638_bound > $E/run2_bound.log 2>&1
cp results.xml $E/run2_bound_results.xml
grep -aE "^\*\* test_tm1638|TESTS=" $E/run2_bound.log
fst2vcd tb.fst | python3 $E/vcd_pins.py $E/bound_pins.vcd
echo "all done $(date -u +%FT%TZ)"
