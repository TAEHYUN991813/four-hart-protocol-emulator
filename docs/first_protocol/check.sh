#!/bin/bash
# 이 폴더의 예제가 문서대로 도는지 확인하는 점검(정상 펌웨어는 통과, 심은 버그와 HALF=4 는 정한 이유로만 실패)
# usage: docs/first_protocol/check.sh   (from anywhere; writes test/results.xml and test/sim_build)
cd "$(dirname "$0")/../../test" || exit 1
EX=../docs/first_protocol
TMP=$(mktemp -d) && trap 'rm -rf "$TMP"' EXIT
sed 's/HALF, 6/HALF, 4/' $EX/sr595.pe > "$TMP/half4.pe"
fail=0

# name, firmware, tests that must fail, text their message must hold
sim() {
  rm -f results.xml
  FW=$2 PYTHONPATH=$EX make -B NODUMP=1 COCOTB_TEST_MODULES=test_sr595 > "$TMP/$1.log" 2>&1
  if python3 - "$3" "$4" <<'PY'
import sys
from xml.etree import ElementTree
cases = {c.get("name"): c for c in ElementTree.parse("results.xml").iter("testcase")}
bad = {n: c.find("failure").get("error_msg", "") for n, c in cases.items() if c.find("failure") is not None}
print("  ran", *sorted(cases), "| failed", *(f"{n}: {m.splitlines()[0]}" for n, m in bad.items()))
ran = set(cases) == {"test_bytes", "test_timing"} and all(c.find("skipped") is None for c in cases.values())
sys.exit(not (ran and set(bad) == set(sys.argv[1].split()) and all(sys.argv[2] in m for m in bad.values())))
PY
  then echo "ok   $1"; else echo "FAIL $1"; tail -30 "$TMP/$1.log"; fail=1; fi
}

for f in $EX/sr595.pe $EX/sr595_bug_lsb.pe; do python3 ../tools/petime.py $f || fail=1; done
sim good sr595.pe "" ""
sim planted_bug sr595_bug_lsb.pe test_bytes "byte 0: sent 0x35, the 595 shows 0xac"
sim too_fast "$TMP/half4.pe" test_timing "SER before SRCLK: 80 ns"
[ $fail = 0 ] && echo "FIRST_PROTOCOL PASS" || echo "FIRST_PROTOCOL FAIL"
exit $fail
