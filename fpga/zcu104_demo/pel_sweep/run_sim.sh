#!/bin/bash
# 예측 발사기 G474 sweep 예측 시험을 test/ 의 Makefile 과 tb.v 로, 산출물은 test/ 밖 폴더에 두고 돌리는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && PYTHONPATH="$HERE:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_pel_sweep_g474 COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "PEL G474|TESTS=" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/sweep.txt"
grep -E ": pass from|TESTS=" "$OUT/sweep.txt"
