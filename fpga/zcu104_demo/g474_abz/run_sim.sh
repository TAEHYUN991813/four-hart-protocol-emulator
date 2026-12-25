#!/bin/bash
# ABZ 보드 예측 시뮬(test_abz_board.py)을 test/ 의 Makefile 과 tb.v 로 돌리고 예측 파일을 쓰는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && ABZ_WRITE=1 PYTHONPATH="$HERE:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_abz_board COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "ABZ_BOARD|TESTS=|Error|Traceback" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/abz.txt"
cat "$OUT/abz.txt"
