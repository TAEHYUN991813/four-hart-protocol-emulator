#!/bin/bash
# K3c 시뮬(test_k3c.py)을 test/ 의 Makefile 과 tb.v 로, 계획 파일과 산출물 폴더를 받아 돌리는 스크립트
# usage: run_k3c.sh <plan file> <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
PLAN=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
OUT=$(mkdir -p "$2" && cd "$2" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && K3C_PLAN="$PLAN" PYTHONPATH="$HERE:$HERE/../pel_sweep:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_k3c COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "K3C |TESTS=" "$OUT/cocotb.log" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/k3c.txt"
tail -1 "$OUT/k3c.txt"
