#!/bin/bash
# 최종 can_gen 수정본(ifs 의 tsetr + 수신 뒤 intermission 계수)의 SOF 간격, CAN 회귀 전체, SOF 지연을 core 11 에서 하나씩 돌리는 원격 사슬
cd ~/jane_sim/can_gen_fix3/test
export LC_ALL=C PATH=$HOME/jane_sim/sdf_env/iverilog13/bin:$HOME/jane_sim/sdf_env/py310/bin:$PATH
mkdir -p logs
run() { # name "env" make-args...
  local name=$1 envs=$2; shift 2
  local s=$(date +%s)
  env $envs taskset -c 11 make -B NODUMP=1 "$@" > logs/$name.log 2>&1
  echo "$name rc=$? $(( $(date +%s) - s ))s $(grep -o 'TESTS=.*SKIP=[0-9]*' logs/$name.log | tail -1)" >> logs/chain3.txt
}
run gap_final "" COCOTB_TEST_MODULES=test_can_gen COCOTB_TESTCASE=test_can_gen_sof_gap,test_can_gen_sof_third_bit
run third_old "CAN_GEN_FW=$PWD/variants/can_gen_old.pe" COCOTB_TEST_MODULES=test_can_gen COCOTB_TESTCASE=test_can_gen_sof_third_bit
run reg_can_fc "" COCOTB_TEST_MODULES=test_can_fc
run reg_can_j7 "" -f Makefile TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7
run reg_can_dist "" COCOTB_TEST_MODULES=test_can_dist
run reg_inject_can "" COCOTB_TEST_MODULES=test_inject_can
run reg_can_gen "" COCOTB_TEST_MODULES=test_can_gen
run reg_can_b500 "" COCOTB_TEST_MODULES=test_can_b500
echo CHAIN3_DONE >> logs/chain3.txt
