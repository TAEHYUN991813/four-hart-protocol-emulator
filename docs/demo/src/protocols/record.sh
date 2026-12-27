#!/bin/bash
# 목록(catalog.js)의 시험을 기록기(rec.v)와 함께 Verilator 로 시뮬레이션해 <폴더>/<id>/rec.txt 를 남기는 스크립트
# usage: docs/demo/src/protocols/record.sh <folder> [id ...]     needs cocotb 2.0.1, Verilator (made with 5.053) and node
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
out=$(cd "$1" && pwd)
shift
cd "$here/../../../../test"
export PYTHONDONTWRITEBYTECODE=1
node -e '
const { ROWS } = new Function(require("fs").readFileSync(process.argv[1], "utf8") + ";return { ROWS };")(), ids = process.argv.slice(2);
for (const r of ROWS) if (!ids.length || ids.includes(r.id)) console.log(r.id, r.test[0].replace(/.*\/|\.py$/g, ""), r.test[1], r.pe);
' "$here/catalog.js" "$@" | while read -r id module name pe; do
  mkdir -p "$out/$id"
  # ROW_FW and ROW_OUT are for the tests of heldout/sigrok_list
  ROW_FW=$PWD/../$pe ROW_OUT=$out/$id make -s -f "$here/record.mk" NODUMP=1 REC="$out/$id/rec.txt" SIM_BUILD="$out/build" \
    COCOTB_TEST_MODULES="$module" COCOTB_TESTCASE="$name" COCOTB_RESULTS_FILE="$out/$id/results.xml" < /dev/null > "$out/$id/sim.log" 2>&1 \
    || { echo "$id failed, see $out/$id/sim.log"; exit 1; }
  echo "$id $(grep -a -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]*' "$out/$id/sim.log" | tail -1), $(wc -l < "$out/$id/rec.txt") lines"
done
rm -r "$out/build"
