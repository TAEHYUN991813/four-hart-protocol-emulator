#!/bin/bash
# 넷째 묶음: 자리(off)마다 비트가 놓인 시각의 폭을 회차별로 찍고, 창의 끝이 하강 edge 바로 둘레에 오는 설정(보드 범위 밖)을 재는 실행
# usage: run_fourth.sh <log of the batch before> <its process id>
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; M=/dev/shm/jane_nolauncher/final
while ! grep -q "ALL DONE" "$1"; do sleep 3; kill -0 "$2" 2>/dev/null || { sleep 2; grep -q "ALL DONE" "$1" || { echo "batch before died"; exit 3; }; }; done
Z="128,64;148,74;160,80;179,89;192,96;206,103;229,114;256,128"
: > $O/zone_rounds.txt
for f in "launcher 1 0" "edge2_told 3 same" "edge1_told 1 same"; do set -- $f
  for j in 1 2 3 4; do $M/nl_sim fw=$M/$1.hex harts=$2 told=$3 jit=$j v=1 sets="$Z" | sed "s/^/$1 /" >> $O/zone_rounds.txt; done; done
L=""; for t in 128 148 192 229; do for d in 2 4 6 8 10 12 14 16; do L="$L$t,$((t - d));"; done; done
for s in 12 16 18 20 22 24 26 28 30; do L="${L}128,$s;148,$s;"; done
python3 $S/fast/run_cmp.py $O/near_edge.txt launcher,launcher_opt,edge2_told,edge1_told "${L%;}" jit=6
echo "ALL DONE $(date '+%F %T')"
