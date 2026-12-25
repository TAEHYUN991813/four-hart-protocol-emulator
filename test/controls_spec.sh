#!/bin/bash
# test_spec 이 아무것도 판정하지 않는 실행을 통과시키지 않는지 확인하는 대조군 스크립트
# Usage: controls_spec.sh [log dir]
# Each case runs test_spec in its own copy of this folder. "must fail" cases pass the
# control when at least one test fails; the "must pass" case shows that a real selection
# of one table still passes.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(dirname "$HERE")
LOG=${1:-$(mktemp -d -t spec_controls.XXXX)}; mkdir -p "$LOG"; LOG=$(realpath "$LOG")
run() {  # name want(pass|fail) filter env...
  name=$1; want=$2; filt=$3; shift 3
  w=$LOG/w_$name; mkdir -p "$w/test"
  for x in "$ROOT"/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$w/$b"; done
  cp "$HERE"/*.py "$HERE"/*.v "$HERE"/Makefile "$w/test/"; cp -r "$HERE/judges" "$w/test/"
  ( cd "$w/test" && env "$@" COCOTB_TEST_FILTER="$filt" timeout 3600 make -B NODUMP=1 COCOTB_TEST_MODULES=test_spec ) > "$LOG/$name.log" 2>&1
  rc=$?
  t=$(grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+' "$LOG/$name.log" | tail -1)
  f=$(echo "$t" | grep -oE 'FAIL=[0-9]+' | cut -d= -f2)
  why=$(grep -m1 -oE 'AssertionError: .{0,90}' "$LOG/$name.log")
  rm -r "$w"
  if [ "$rc" -eq 124 ]; then r="TIME_LIMIT (stopped by timeout, no verdict)"
  elif [ "$want" = fail ]; then [ -n "$t" ] && [ "${f:-0}" -gt 0 ] && r=caught || r=SURVIVED
  else [ -n "$t" ] && [ "${f:-1}" -eq 0 ] && r=ok || r=BROKEN; fi
  echo "CONTROL $name ($want): $r ${t:-NO_SUMMARY} $why" | tee -a "$LOG/summary.txt"
}
: > "$LOG/summary.txt"
run unknown_table      fail test_spec_spi  SPEC_TABLES=no_such_table
run other_protocol     fail test_spec_uart SPEC_TABLES=spi_mode0
run blind_judge        fail test_spec_spi  SPEC_TABLES=spi_mode0 SPEC_CONTROL_BLIND_JUDGE=1
run one_table          pass test_spec_spi  SPEC_TABLES=spi_mode0
echo "logs: $LOG"
if grep -q 'SURVIVED\|BROKEN\|TIME_LIMIT' "$LOG/summary.txt"; then echo "CONTROLS_ALL FAIL"; exit 1; fi
echo "CONTROLS_ALL PASS ($(grep -c caught "$LOG/summary.txt") of 3 caught, the one-table run passes)"
