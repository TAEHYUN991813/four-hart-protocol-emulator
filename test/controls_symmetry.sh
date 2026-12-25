#!/bin/bash
# hart 1 쪽만 깨진 RTL 사본을 임시 폴더에 만들고 test_symmetry 가 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_symmetry.sh [jobs] [name-regex]   (default 1 job, all controls; logs in $CTRL_LOG or a temp folder)
# Same format as the controls.sh of the int2 branch, so the lines can join its list:
# name @ file in src/ @ sed script @ test module @ test name regex.
# A control passes ("caught") when the sed changed the file and at least one selected test
# fails; it fails when the weakened RTL still passes, or when the sed did not apply.
# Each control leaves hart 0 exactly as it is (the slot 0 side of the mux is unchanged), so
# every existing test that runs on hart 0 alone still passes; only the swap shows it.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-1}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t pe_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script mod filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  cp -r "$ROOT/src" "$T/src"
  sed -e "$script" "$ROOT/src/$file" > "$T/src/$file"
  if cmp -s "$ROOT/src/$file" "$T/src/$file"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  for d in macro firmware tools spec; do ln -s "$ROOT/$d" "$T/$d"; done
  mkdir "$T/test"; cp "$ROOT"/test/*.py "$ROOT"/test/tb.v "$ROOT"/test/Makefile "$T/test/"
  ( cd "$T/test" && timeout 7200 make -B FST=-none COCOTB_TEST_MODULES="$mod" COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $mod $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $mod $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# Hart swap symmetry (test/test_symmetry.py): hart 1 reads one register of hart 0
sym_h1_period@pe_core.v@s/wire \[15:0\] per_q = perA;/wire [15:0] per_q = slot ? perB : perA;/@test_symmetry@test_sym_
sym_h1_zflag@pe_core.v@s/wire        z_q   = zA;/wire        z_q   = slot ? zB : zA;/@test_symmetry@test_sym_
sym_h1_crc@pe_core.v@s/wire \[15:0\] crc_q = crcA;/wire [15:0] crc_q = slot ? crcB : crcA;/@test_symmetry@test_sym_
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
