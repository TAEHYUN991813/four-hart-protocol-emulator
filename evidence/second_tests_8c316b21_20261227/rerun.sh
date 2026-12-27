#!/bin/bash
# 두 번째 시험 하나를 이 저장소의 회로(src)와 제출된 프로그램에 다시 돌리는 스크립트: 임시 폴더에 heldout 의 그 프로토콜을 두고 tests/ 만 얼린 두 번째 시험으로 바꿈
# usage: bash evidence/second_tests_8c316b21_20261227/rerun.sh <id> [corrected]      (corrected: the tests of corrected/frozen/ and not of frozen/; from the top of the repository; needs what test/ needs: cocotb 2.0.1, Icarus Verilog)
set -eu
id=${1:?id, for example inv_f4}; here=$(cd "$(dirname "$0")" && pwd); top=$(cd "$here/../.." && pwd)
case $id in inv_f?) r=invented_fast;; *) r=invented;; esac
case ${2:-} in "") f=$here/frozen/$id;; corrected) f=$here/corrected/frozen/$id;; *) echo "unknown: $2"; exit 2;; esac
[ -d "$f" ] || { echo "no tests in $f"; exit 2; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; mkdir -p "$t/heldout/$r"
for x in src macro tools info.yaml; do ln -s "$top/$x" "$t/$x"; done
cp -r "$top/test" "$t/test"
cp -r "$top/heldout/$r/check.sh" "$top/heldout/$r/kit" "$top/heldout/$r/$id" "$t/heldout/$r/"
rm -rf "$t/heldout/$r/$id/tests"; mkdir "$t/heldout/$r/$id/tests"; cp "$f"/*.py "$t/heldout/$r/$id/tests/"
bash "$t/heldout/$r/check.sh" "$id"
# the last line and the exit code are those of check.sh: INVENTED_CHECK <id> PASS|FAIL <passed> of <tests>
