#!/bin/bash
# 위 실험을 이 PC 의 Verilator 로 코어 7 에서 차례로 돌리는 도구
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite
export PATH=$J/07_WT/static_k/.venv3p/bin:$OSS/bin:$PATH VERILATOR_ROOT=$OSS/share/verilator
cd /dev/shm/jane_vl2; [ -d t ] || { mkdir t; ( cd $J/07_WT/v4_demo_readme_director_20261225 && git archive HEAD src macro test firmware tools spec fpga host docs info.yaml ) | tar -x -C t; }
cp test_vl_cause.py t/test/; cd t/test; : > ../../vl_results.txt
for o in 0 5 9 13; do
  OFF_NS=$o taskset -c 7 nice -n 12 make -s SIM=verilator FST= NODUMP=1 EXTRA_ARGS="--timing -Wno-fatal -Wno-lint -Wno-style" COCOTB_TEST_MODULES=test_vl_cause COCOTB_TEST_FILTER=$([ $o = 0 ] && echo test_ || echo test_1553) SIM_BUILD=sim_build_v > ../../vl_$o.log 2>&1
  /usr/bin/grep -hoE "INS u_core.*|response times .*|TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+" ../../vl_$o.log | sort -u | cut -c1-260 | sed "s/^/verilator off $o ns: /" >> ../../vl_results.txt
done; echo "VL_DONE $(date '+%F %T')" >> ../../vl_results.txt
