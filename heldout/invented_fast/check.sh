#!/bin/bash
# 지어낸 프로토콜 하나의 얼린 시험을 src/ 의 회로에 돌리는 스크립트(Icarus Verilog, cocotb). 결과로 세는 실행도 이것을 씀
# usage: heldout/invented_fast/check.sh <id> [firmware file]        the frozen tests of <id> with <id>/<id>.pe, or with another file in its place
#        heldout/invented_fast/check.sh <id> null                   the same with a program that only halts: every test must fail
# Last line: INVENTED_CHECK <id> PASS|FAIL <passed> of <tests>. Needs what test/ needs (cocotb 2.0.1, Icarus Verilog).
set -u
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../.." && pwd); id=${1:?protocol id}; fw=${2:-}
[ -d "$here/$id/tests" ] || { echo "no tests for $id"; exit 2; }
[ -f "$here/kit/node.py" ] || { echo "no kit/ beside this script"; exit 2; }
t=$(mktemp -d "${TMPDIR:-/tmp}/invented.XXXXXX"); trap 'rm -rf "$t"' EXIT; mkdir "$t/firmware"
for x in src macro tools info.yaml; do ln -s "$root/$x" "$t/$x"; done
cp -r "$root/test" "$t/test"; rm -rf "$t"/test/sim_build "$t"/test/results.xml; cp "$here"/kit/{node,wires}.py "$here/$id"/tests/*.py "$t/test/"
if [ "$fw" = null ]; then printf 'hart1:\n  halt\n' > "$t/firmware/$id.pe"
else
  cp "$here/$id"/"$id"*.pe "$here/$id/$id.host" "$t/firmware/" 2>/dev/null
  case $fw in "") ;; *_core1*) cp "$fw" "$t/firmware/${id}_core1.pe" ;; *) cp "$fw" "$t/firmware/$id.pe" ;; esac
fi
[ -e "$t/firmware/$id.pe" ] || { echo "no firmware for $id"; exit 2; }
( cd "$t/test" && make -B NODUMP=1 COCOTB_TEST_MODULES="test_$id" ) > "$t/log" 2>&1
/usr/bin/env grep -E "(PASS|FAIL) +[0-9.]+ +[0-9.]+ +[0-9.]+ +\*\*|AssertionError" "$t/log" | sed 's/^ *//' | cut -c1-160
[ -n "${KEEP_LOG:-}" ] && cp "$t/log" "$KEEP_LOG"
python3 - "$t/test/results.xml" "$id" <<'PY'
import sys
import xml.etree.ElementTree as E
try:
    cases = list(E.parse(sys.argv[1]).iter("testcase"))
except (OSError, E.ParseError):
    cases = []
bad = [c for c in cases if list(c)]          # a failure, an error or a skip is a child element
good = len(cases) - len(bad)
ok = bool(cases) and not bad
print(f"INVENTED_CHECK {sys.argv[2]} {'PASS' if ok else 'FAIL'} {good} of {len(cases)}")
sys.exit(0 if ok else 1)
PY
