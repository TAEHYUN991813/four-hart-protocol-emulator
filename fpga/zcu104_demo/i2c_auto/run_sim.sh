#!/bin/bash
# I2C 자체 탐색 시험을 저장소 test/ 의 Makefile 과 tb.v 로, 산출물은 밖에 두고 돌리는 스크립트. usage: CASES="low,high,t_read;..." run_sim.sh <저장소> <출력 폴더>
set -u
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$1" && pwd); OUT=$(mkdir -p "$2" && cd "$2" && pwd)
export PYTHONDONTWRITEBYTECODE=1 PE_TEST_DIR=$REPO/test
( cd "$REPO/test" && PYTHONPATH="$HERE:${PYTHONPATH:-}" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 COCOTB_TEST_MODULES=test_i2c_pel_auto COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1
/usr/bin/grep -aE "I2C AUTO|TESTS=|Error|error:" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' | cut -c1-260
