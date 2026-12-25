#!/bin/bash
# SPI 장치 흉내 묶음 예측 시뮬(test_spidev_board.py)을 장치마다 따로 돌리고 결과를 spidev_prediction_20261123.json 으로 합치는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
for d in w25q fram sd; do
  ( cd "$REPO/test" && SPIDEV_ONLY=$d SPIDEV_OUT="$OUT/$d.json" PYTHONPATH="$HERE:$PYTHONPATH" nice -n 19 make -s \
      SIM_BUILD="$OUT/sim_build_$d" NODUMP=1 COCOTB_TEST_MODULES=test_spidev_board COCOTB_RESULTS_FILE="$OUT/results_$d.xml" \
      > "$OUT/cocotb_$d.log" 2>&1 || true ) &
done
wait
grep -h -E "SPIDEV |TESTS=|Traceback|Error" "$OUT"/cocotb_*.log | sed 's/^ *[0-9.]*ns INFO *cocotb.tb *//' > "$OUT/spidev.txt"
python3 - "$OUT" "$HERE" <<'PY'
import json, os, sys
out, here = sys.argv[1:]
res = {}
for d in ("w25q", "fram", "sd"):
    p = os.path.join(out, d + ".json")
    if os.path.exists(p):
        res.update(json.load(open(p))["results"])
json.dump({"rule": "spidev-board-v1", "source": "test_spidev_board.py (RTL of src/, icarus)", "results": res},
          open(os.path.join(here, "spidev_prediction_20261123.json"), "w"), indent=1)
print("devices:", sorted(res))
PY
cat "$OUT/spidev.txt"
