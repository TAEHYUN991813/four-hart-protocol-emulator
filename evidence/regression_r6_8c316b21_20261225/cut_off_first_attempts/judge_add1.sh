#!/bin/bash
# r7_full ADD1 판정: 등록된 판정 도구를 두 번 돌림. (a) 그대로(끊긴 첫 시도 여덟 줄이 남아 있으므로 판정 1 은 FAIL 이어야 함) (b) 그 여덟 줄만 뺀 사본에서(정하는 판정)
#   사본은 r7_full 옆의 r7_full_add1_view (판정 도구가 옆 폴더의 표를 읽으므로 같은 깊이에 둠)
# 사용: judge_add1.sh <커밋> <tools 폴더>      출력: add1_cutoff/judge_a.out, judge_b.out
set -u
A=$(cd "$(dirname "$0")" && pwd); R=$(dirname "$A"); C=${1:?commit}; T=$(cd "${2:?tools}" && pwd); V=$(dirname "$R")/r7_full_add1_view
rm -rf "$(dirname "${R:?}")/r7_full_add1_view"; mkdir -p "$V/q"
for x in "$R"/*; do b=$(basename "$x"); case "$b" in q|add1_cutoff|judge_r5_full.py) ;; *) ln -s "$x" "$V/$b" ;; esac; done
for x in "$R"/q/*; do b=$(basename "$x"); [ "$b" = summary_all.tsv ] || ln -s "$x" "$V/q/$b"; done
cp "$R/judge_r5_full.py" "$V/judge_r5_full.py"
/usr/bin/grep -vxF -f "$A/first_rows_summary.tsv" "$R/q/summary_all.tsv" > "$V/q/summary_all.tsv"
n=$(( $(wc -l < "$R/q/summary_all.tsv") - $(wc -l < "$V/q/summary_all.tsv") ))
echo "ADD1 rows of cut off first attempts taken out: $n (must be 8)"; [ "$n" = 8 ] || exit 2
( cd "$R" && python3 -I judge_r5_full.py "$C" "$T" ) > "$A/judge_a.out" 2>&1; echo "(a) as registered, first attempts in: rc $?; $(/usr/bin/grep -cE 'FAILED_died' "$R/q/summary_all.tsv") rows FAILED_died"
( cd "$V" && python3 -I judge_r5_full.py "$C" "$T" ) > "$A/judge_b.out" 2>&1; rc=$?; echo "(b) with the runs made again: rc $rc"; tail -n 6 "$A/judge_b.out"; exit $rc
