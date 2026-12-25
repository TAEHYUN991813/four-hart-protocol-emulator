#!/bin/bash
# G474 JTAG 보드 예측 시뮬(test_jtag_board.py)을 test/ 의 Makefile 과 tb.v 로 nice -n 19 로 돌리고 예측 파일을 쓰는 스크립트
# usage: run_sim.sh <out dir>   (the out dir holds sim_build, cocotb.log, results.xml, jtag.txt)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && JTAG_WRITE=${JTAG_WRITE-1} PYTHONPATH="$HERE:$PYTHONPATH" nice -n 19 make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_jtag_board COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "JTAG_BOARD|TESTS=|Error|Traceback|AssertionError" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/jtag.txt"
cat "$OUT/jtag.txt"
