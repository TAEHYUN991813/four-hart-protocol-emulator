#!/bin/bash
# 기존 cocotb 모듈을 clock duty(high 시간 %)를 바꿔 가며 다시 돌리고 모듈과 duty 별 PASS/FAIL 표를 만드는 스크립트
# usage: run_duty.sh <out dir> [jobs] ["<modules>"] ["<duties>"]
#   Each (module, duty) runs whole in its own copy of this folder with CLK_DUTY=<duty>
#   CLK_HAND=1 (test.py: start_clock), so 50 is the hand-driven clock too. Writes
#   <out>/<module>_d<duty>.log, .xml and <out>/summary.tsv. A FAIL here is a result, not
#   an error of the script: docs/reset_clock.md says which tests are expected to fail.
set -u
OUT=${1:?out dir}; JOBS=${2:-3}
MODS=${3:-"test test_uart test_eth test_eth_rx test_net test_udp test_usb_fs"}
DUTIES=${4:-"40 45 50 55 60"}
HERE=$(dirname "$(realpath "$0")"); ROOT=$(dirname "$HERE")
mkdir -p "$OUT/w"; OUT=$(realpath "$OUT")
one() {
  m=$1; d=$2; w=$OUT/w/${m}_d$d
  mkdir -p "$w"
  for x in "$ROOT"/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$w/$b"; done
  mkdir -p "$w/test"; cp "$HERE"/*.py "$HERE"/*.v "$HERE"/Makefile "$w/test/"; cp -r "$HERE/judges" "$w/test/" 2>/dev/null
  s=$(date +%s)
  # the 10BASE-T modules run on the Protocol Block (tools/ci_shards.py RUNS: ETH_PB, eth_pb_mode)
  case "$m" in test_eth|test_eth_rx|test_net|test_udp) pb="ETH_PB=1"; mods="eth_pb_mode,$m";; *) pb=""; mods="$m";; esac
  ( cd "$w/test" && CLK_DUTY=$d CLK_HAND=1 timeout 7200 make -B NODUMP=1 $pb COCOTB_TEST_MODULES="$mods" ) > "$OUT/${m}_d$d.log" 2>&1; rc=$?
  cp "$w/test/results.xml" "$OUT/${m}_d$d.xml" 2>/dev/null
  t=$(grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+' "$OUT/${m}_d$d.log" | tail -1)
  f=$(grep -E '\*\* +[A-Za-z0-9_.]+ +FAIL' "$OUT/${m}_d$d.log" | awk '{print $2}' | paste -sd, -)
  rm -r "$w"
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$m" "$d" "$rc" "${t:-NO_SUMMARY}" "$(( $(date +%s) - s ))" "$f" >> "$OUT/rows.tsv"
}
export -f one; export OUT HERE ROOT
: > "$OUT/rows.tsv"
for m in $MODS; do for d in $DUTIES; do echo "$m $d"; done; done | xargs -P "$JOBS" -L 1 bash -c 'one $0 $1'
{ printf 'module\tduty\tmake_rc\tresult\twall_s\tfailed_tests\n'; sort -k1,1 -k2,2n "$OUT/rows.tsv"; } > "$OUT/summary.tsv"
rm "$OUT/rows.tsv"; rmdir "$OUT/w" 2>/dev/null
echo "DUTY_SWEEP_DONE $(grep -c 'FAIL=0 ' "$OUT/summary.tsv") of $(( $(wc -l < "$OUT/summary.tsv") - 1 )) runs with FAIL=0"
