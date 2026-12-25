#!/bin/bash
# I2C/SMBus 보드 예측 시뮬(test_i2c_board.py)을 test/ 의 Makefile 과 tb.v 로 돌려 i2c_prediction_20261123.json 을 쓰는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && I2C_OUT="$HERE/i2c_prediction_20261123.json" PYTHONPATH="$HERE:$PYTHONPATH" nice -n 19 make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_i2c_board COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "I2C_BOARD|TESTS=|Traceback|Error" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' | tee "$OUT/i2c.txt"
