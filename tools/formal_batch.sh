#!/bin/bash
# formal 스크립트 여러 개를 한 트리(커밋 복사본 등)에서 함께 돌리고, 스크립트마다 종료 코드와 _ALL PASS 줄을 모두 확인해 하나라도 어긋나면 FAIL 로 보고하는 실행기
# Usage: tools/formal_batch.sh <tree> <name>...   (name: por, coreiso, iso, su, su_line, ... for
#        formal/run_formal_<name>.sh; extra arguments of a script: name=arg1,arg2, e.g. su_pins=60)
# Every script runs at once (nice 19) in <tree>/formal; its whole output goes to
# <tree>/formal_batch_<name>.out with the tree's HEAD on the first line. A script counts as
# PASS only when it exits 0 AND prints a line "<X>_ALL PASS"; anything else (an exit code
# other than 0, YOSYS_ERR, a timeout, no _ALL line) is FAIL. One line per script as it ends,
# then "FORMAL_BATCH PASS" or "FORMAL_BATCH FAIL (names)"; the exit code is 0 only for PASS.
# Environment: YOSYS, SMTBMC (and z3 on PATH) as for the scripts; TMO_BATCH (default 14400 s).
tree=$(cd "$1" && pwd) || { echo "usage: $0 <tree> <name>..."; exit 2; }; shift
[ $# -gt 0 ] || { echo "usage: $0 <tree> <name>..."; exit 2; }
head=$(git -C "$tree" rev-parse HEAD 2>/dev/null || echo unknown)
dirty=$(git -C "$tree" status --porcelain -- src formal 2>/dev/null | head -1)
echo "FORMAL_BATCH tree $tree HEAD $head${dirty:+ (src or formal changed since HEAD)}"
pids=(); names=()
for spec in "$@"; do
  name=${spec%%=*}; args=""; [ "$spec" != "$name" ] && args=${spec#*=}
  s="$tree/formal/run_formal_$name.sh"
  [ -f "$s" ] || { echo "FORMAL_BATCH no script $s"; exit 2; }
  out="$tree/formal_batch_$name.out"
  ( cd "$tree/formal" && { echo "HEAD $head"; timeout "${TMO_BATCH:-14400}" nice -n 19 bash "run_formal_$name.sh" ${args//,/ } 2>&1; echo "EXIT $?"; } > "$out" ) &
  pids+=($!); names+=("$name")
done
bad=()
for k in "${!pids[@]}"; do
  wait "${pids[$k]}"
  name=${names[$k]}; out="$tree/formal_batch_$name.out"
  rc=$(grep -o "^EXIT [0-9]*" "$out" | tail -1 | cut -d' ' -f2)
  all=$(grep -E "^[A-Z_]+_ALL (PASS|FAIL)" "$out" | tail -1)
  logs=$(grep -o "logs[: ]*[a-z_/]*[0-9_]*" "$out" | tail -1)
  if [ "$rc" = 0 ] && echo "$all" | grep -q "_ALL PASS"; then
    echo "FORMAL_BATCH $name PASS ($all; $logs)"
  else
    echo "FORMAL_BATCH $name FAIL (exit ${rc:-none}; ${all:-no _ALL line}; last: $(grep -v '^EXIT' "$out" | tail -1 | cut -c1-120))"
    bad+=("$name")
  fi
done
[ ${#bad[@]} -eq 0 ] && { echo "FORMAL_BATCH PASS"; exit 0; } || { echo "FORMAL_BATCH FAIL (${bad[*]})"; exit 1; }
