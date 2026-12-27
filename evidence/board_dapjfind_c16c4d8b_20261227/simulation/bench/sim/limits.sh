#!/bin/bash
# 모사에서 SWD 와 JTAG 클록의 한계를 찾는 스크립트: 클록 오차, 선이 오르는 시간, 위상을 바꿔 가며 plan_limits.tsv 를 돌리고 클록마다 맞은 답 수를 모음
# usage: bash sim/limits.sh <folder of the results> <condition 1 to 4>        environment as for sim/row.sh
#   1, 2: clocks of the two boards 100 ppm apart, one way and the other; 3: wires that rise about twice as fast as on the bench; 4: twice as slow
set -u; K=$(cd "$(dirname "$0")/.." && pwd); D=$1/c$2; mkdir -p $D/run_main
C=("" "seed=1 ppm=100" "seed=2 ppm=-100" "seed=3 ppm=40 rise=60,90 push=60,60" "seed=4 ppm=-40 rise=216,320 push=216,241")
for r in swd swd_s2 jtag; do bash $K/sim/row.sh $K/sim/plan_limits.tsv $r $D/run_main/$r ${C[$2]} > $D/$r.txt; done
echo "--- ${C[$2]}"; python3 -B $K/judge_dap.py $K/sim/plan_limits.tsv $D | command grep asked | sed 's/OpenOCD 0 of 0 connections right, *//; s/OpenOCD 0 of 0 connections right//'
echo LIMITS_DONE $2
