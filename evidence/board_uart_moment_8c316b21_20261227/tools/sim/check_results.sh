#!/bin/bash
# 시뮬레이션과 마른 시험의 결과 파일이 있고, 통과했고, 그 뒤로 바뀐 파일이 없는지 보는 스크립트(실행기 둘의 PRECHECK 가 부름)
# usage: check_results.sh <g474|conv>      one line RESULTS_OK, or RESULTS_BAD <why> and exit 1
# sim_um.txt and dry_<part>.txt must say ALL_PASS, every file that they name must be unchanged, and the judge of today must say PASS to the records of the dry run
set -u
K=$(cd "$(dirname "$0")/.." && pwd)
bad() { echo "RESULTS_BAD $1"; exit 1; }
for f in sim_um.txt dry_$1.txt; do
  p=$K/sim/results/$f; [ -s $p ] || bad "no sim/results/$f"
  /usr/bin/grep -q '^ALL_PASS' $p || bad "sim/results/$f has no line ALL_PASS"
  n=0
  while read -r _ h name; do
    [ "$(sha256sum < $K/$name 2>/dev/null | cut -c1-64)" = "$h" ] || bad "$name changed after sim/results/$f was made"; n=$((n + 1))
  done < <(/usr/bin/grep '^SHA ' $p)
  [ $n -ge 5 ] || bad "sim/results/$f names only $n files"
done
v=$(UM_DRY=1 python3 -B $K/judge/judge_um.py $1 $K/sim/results/dry_$1 2>&1 | tail -1)
[ "$v" = "UM_JUDGE $1 PASS" ] || bad "the judge says to the records of the dry run: $v"
echo "RESULTS_OK $1"
