#!/bin/bash
# inject_spi 보드 예측 시뮬(test_inject_board.py)을 test/ 의 Makefile 과 tb.v 로 돌려 inject_prediction_20261123.json 을 쓰는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && INJ_OUT="$HERE/inject_prediction_20261123.json" PYTHONPATH="$HERE:$PYTHONPATH" nice -n 19 make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_inject_board COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "INJ_BOARD|TESTS=|Traceback|Error" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' | tee "$OUT/inject.txt"
