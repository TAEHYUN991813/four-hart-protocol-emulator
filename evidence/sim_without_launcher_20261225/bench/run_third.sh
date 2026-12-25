#!/bin/bash
# 셋째 묶음: 읽는 순간 S 를 비트의 여러 자리에 두고 짧은 비트를 다시 재고(빠르기 한계가 S = T/2 에만 맞는 말인지), 음성 대조 -2 가 어디서 어긋나는지 회차마다 찍음
# usage: run_third.sh <log of the batch before> <its process id>
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; M=/dev/shm/jane_nolauncher/final
while ! grep -q "ALL DONE" "$1"; do sleep 3; kill -0 "$2" 2>/dev/null || { sleep 2; grep -q "ALL DONE" "$1" || { echo "batch before died"; exit 3; }; }; done
L=""; for t in 80 84 88 92 96 100 104 108 116; do for q in 35 42 50 58 66 74 80; do L="$L$t,$((t * q / 100));"; done; done
python3 $S/fast/run_cmp.py $O/grid_mid.txt launcher,launcher_opt,edge2_told,edge2_self,edge1_told "${L%;}" jit=5
L=""; for t in 46 48 52 56 60 66 72 80; do for q in 42 50 58 66 74 80; do L="$L$t,$((t * q / 100));"; done; done
python3 $S/fast/run_cmp.py $O/grid_fast.txt launcher_fast,edge_fast "${L%;}" jit=5
$M/nl_sim fw=$M/edge2_told.hex harts=3 told=same toldadd=-2 jit=1 v=1 sets="192,114" > $O/ctl_minus2_rounds.txt
echo "ALL DONE $(date '+%F %T')"
