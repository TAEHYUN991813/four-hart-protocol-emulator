#!/bin/bash
# K3 자기 offset 탐색 예측 시험을 test/ 의 Makefile 과 tb.v 로, 산출물은 test/ 밖 폴더에 두고 돌리는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
( cd "$REPO/test" && PYTHONPATH="$HERE:$HERE/../pel_sweep:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_pel_auto COCOTB_TEST_FILTER="${FILTER:-}" COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "PEL AUTO|TESTS=|FAIL|Error" "$OUT/cocotb.log" | grep -v "PEL AUTO VCP" | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/auto.txt"
grep -E "PEL AUTO VCP" "$OUT/cocotb.log" | sed 's/.*PEL AUTO VCP //' > "$OUT/vcp_sim.txt"
grep -v "PEL AUTO VCP\| k [ 0-9]* off" "$OUT/auto.txt"
