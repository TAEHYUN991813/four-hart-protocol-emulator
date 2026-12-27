#!/bin/bash
# 입력 대조군 하나를 AND 핀 모형의 RTL 시험대로 돌려 첫 불일치를 예측하고 보드 캡처와 견주는 분석 (sub2 12-27)
B=<work>/GATE/v3v4_20261222/board_rest_v4_20261225; A=<work>/GATE/allproto_board_20261216
R=<board evidence>/board_inv5_v4_8ead8296_20261227_1806/run1/04_capture_data
c=$1; j=$2; k=${j}__in; W=$B/board_inv6f; X=$B/par/x7_$j; mkdir -p $X/rwork; cd $X; ln -sfn $B/tree_e2efae78 tree; P="taskset -c $c nice -n 19 python3 -B"; T=$B/par/x5_half_1227/andt
python3 -c "import json;d=json.load(open('$W/plan/$k.json'));d['play_json']='$W/play/$k.json';json.dump(d,open('plan.json','w'))"
v=$(python3 -c "import hashlib;print('rwork/replay_%s.vvp'%hashlib.sha256(('$X/tree'+open('$T/tb_replay_board.v').read()).encode()).hexdigest()[:12])")
M=tree/macro/RM_IHPSG13_1P_512x16_c2_bm_bist; S=$(python3 -c "import re;print(re.search(r'SRC = \"([^\"]*)\"',open('$T/replay_check_board_t.py').read()).group(1))")
taskset -c $c iverilog -g2012 -DFUNCTIONAL -I tree/src -s tb_replay_board -o $v $M/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist.v tree/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $(for s in $S; do echo tree/src/$s; done) $T/tb_replay_board.v
$P $T/mock_capture.py $W/play/$k.json plan.json $X/tree rwork rwork/m | tail -n1; $P $A/add9g/stitch_csv_r3.py plan.json $W/play/$k.json rwork/m.csv $(ls rwork/m_w*.csv | sort -V) > /dev/null
t0=$($P $A/replay/replay_ila.py t0 rwork/m.csv $W/boardtab/$k.tsv | tail -n1 | awk '{print $2}')
for x in "RTL_AND rwork/m.csv $t0" "BOARD $R/$k.csv 10000004"; do set -- $x; echo "$k $1 $($P $A/add14b/own_replay_judge_d.py x $2 $W/rexp/$j.json --t0-ts $3 --watch ffff --run x --pre-start 1 | grep -oE 'mismatch": [0-9]+, "first_mismatch.*\]\]')"; done
