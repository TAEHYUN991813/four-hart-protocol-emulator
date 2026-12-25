#!/bin/bash
# G474 배선 판 I2C 자체 탐색 시험을 core 8 에 묶어 돌리는 실행기
# usage: run_sim.sh <verilator|icarus> <tr ns> "low,high,t_read;..." <name>   ([G474=0] for the original pins P6/P7 and firmware, as a control)
set -u
H=$(cd "$(dirname "$0")" && pwd); SIM=$1; TR=$2; CASES=$3; OUT=$H/out/$4; mkdir -p $OUT
export PYTHONDONTWRITEBYTECODE=1 PE_TEST_DIR=$H/test PYTHONPATH="$H" CASES TR_NS=$TR
D=$(python3 -c "print(int(round($TR*0.5)))")
EXTRA=""; MOD=test_i2c_pel_auto; export FW=i2c_target_g474.pe
if [ "${G474:-1}" = 1 ]; then EXTRA="-DG474 -DG474_CHIP_RISE=$D"; else MOD=test_i2c_pel_auto_orig; export FW=i2c_target_pel_auto.pe; fi
ARGS=""
if [ $SIM = verilator ]; then
  OSS=/mnt/ext/01_TOOLS_INSTALLED/OSS_CAD_SUITE_20261106/oss-cad-suite
  export VERILATOR_ROOT=$OSS/share/verilator PATH=$H/vbin:$PATH      # only the verilator of OSS CAD, cocotb and python of the system
  ARGS="--timing -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY -O3 --x-assign 0 --x-initial 0"
  EXTRA="$EXTRA $ARGS"
fi
start=$(date +%s)
( cd $H/test && COMPILE_ARGS="$EXTRA" taskset -c 8 nice -n 19 make -s SIM=$SIM SIM_BUILD=$OUT/sim_build NODUMP=1 COCOTB_TEST_MODULES=$MOD COCOTB_RESULTS_FILE=$OUT/results.xml ) > $OUT/cocotb.log 2>&1
echo "RC $? wall $(( $(date +%s) - start )) s"
grep -aE "I2C AUTO|TESTS=|rror" $OUT/cocotb.log | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' | cut -c1-280 | tail -20
