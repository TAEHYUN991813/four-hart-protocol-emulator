#!/bin/bash
# margin_i2c.pe 의 고장 사본을 임시 폴더에 만들고 test_margin 모듈이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_margin.sh [jobs] [name-regex]   (default 1 job, all controls; logs in $CTRL_LOG or a temp folder)
# Each line: name @ sed script on firmware/margin_i2c.pe. A control is "caught" when the sed
# changed the file and at least one test of the whole test_margin module fails; it "SURVIVED"
# when every test passes, and is "NOT_APPLIED" when the sed changed nothing.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-1}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t margin_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name script <<< "$1"
  local fw="$LOG/$name.pe"
  sed -e "$script" "$ROOT/firmware/margin_i2c.pe" > "$fw"
  if cmp -s "$ROOT/firmware/margin_i2c.pe" "$fw"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  local x="$HERE/sim_build/results_ctl_$name.xml"
  rm -f "$x"
  ( cd "$HERE" && MARGIN_FW="$fw" timeout 7200 make -B NODUMP=1 SIM_BUILD="sim_build/ctl_$name" \
      COCOTB_RESULTS_FILE="$x" COCOTB_TEST_MODULES=test_margin > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local n=0 f=0
  [ -f "$x" ] && { n=$(grep -c "<testcase" "$x"); f=$(grep -c "<failure" "$x"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL)"; fi
}
export -f one; export ROOT HERE LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# The offset is never stepped: every point is measured at OFF0
no_step@s/^        addi r0, 1              ; next offset/        nop/
# The map starts one entry late (every count lands at the next offset)
map_shift@s/^        ldi r0, MAP$/        ldi r0, MAP+1/
# The window is computed one clock too far right (LEFT = OFF0 + last - longest + 2)
eye_left@s/^        addi r0, 1$/        addi r0, 2/
# SDA changed by the hart at once instead of by the launcher at the SCL fall + offset
no_launch@s/plaunchr SDA, 0, r0/low SDA/;s/plaunchr SDA, 1, r0/high SDA/
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
