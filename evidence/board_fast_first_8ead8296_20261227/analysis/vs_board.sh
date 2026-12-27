#!/bin/bash
# 새 예측표를 첫 실행(inv6f 1 차)의 보드 캡처에 견주는 분석: 등록 판정은 바꾸지 않음 (sub2 12-27)
cd "$(dirname "$0")"; R=<board evidence>/board_inv5_v4_8ead8296_20261227_1806/run1; A=<work>/GATE/allproto_board_20261216
one(){ k=$1; j=${k%__in}; f=/tmp/claude-1000/-home-th/9c092ff4-a26f-4ac0-ae06-8ae5db2f1c43/scratchpad/$k.j; python3 -B $A/add14b/own_replay_judge_d.py x $R/04_capture_data/$k.csv rexp/$j.json --t0-ts 10000004 --watch ffff --run $k --pre-start 1 > $f; echo "$k $(python3 -B tools/first_mismatch_r2.py $f rexp/$k.phase.json $R/04_capture_data/$k.csv 10000004 | cut -c1-170)"; }
for p in rexp/*__in.phase.json; do one $(basename $p .phase.json) & [ $(jobs -r | wc -l) -ge 6 ] && wait -n; done; wait
