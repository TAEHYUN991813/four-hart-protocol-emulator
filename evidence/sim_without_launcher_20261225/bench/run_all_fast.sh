#!/bin/bash
# 빠른 시험대에서 본 실험 묶음(가 정확도, 나 되풀이, 다 빠르기, 라 가장 이른 자리, 음성 대조)을 차례로 돌리는 스크립트
# usage: run_all_fast.sh <step ...>   (acc early ctl speed rep); results in sim/out/
set -eu
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; RUN="python3 $S/fast/run_cmp.py"
S37="192,45;192,60;192,78;192,114;192,132;192,150;192,168;192,176;128,45;128,64;128,85;128,112;256,86;256,107;256,128;256,157;256,185;192,30;192,38;128,30;256,70;256,200;160,50;160,144;228,80;194,88;206,88;148,89;193,45;235,122;232,181;151,76;178,122;179,80;229,148;216,158;192,96"
S8="128,85;144,100;151,100;160,110;192,114;216,158;229,148;256,157"
ALL=launcher,launcher_opt,edge2_told,edge2_self,edge1_told,edge1_self
for step in "$@"; do case $step in
  acc)   $RUN $O/acc_37.txt $ALL "$S37" jit=1 ;;
  early) L=""; for s in 60 50 45 42 40 38 36 34 32 30 28 26 24 22 20; do L="${L}192,$s;"; done
         $RUN $O/early.txt launcher,launcher_opt,edge2_told,edge1_told "${L%;}" jit=2 ;;
  ctl)   for d in 0 2 -2; do $RUN $O/ctl_told_$d.txt edge2_told "$S8" jit=1 toldadd=$d; done ;;
  speed) L=""; for t in $(seq 112 -1 60); do L="${L}$t,$((t / 2));"; done
         for j in 1 2 3; do $RUN $O/speed_$j.txt launcher,launcher_opt,edge2_told,edge2_self,edge1_told "${L%;}" jit=$j; done ;;
  rep)   $RUN $O/rep.txt launcher,edge2_told,edge2_self,edge1_told "$S8" jit=7 rep=32 ;;
esac; done
echo "ALL DONE $(date '+%F %T')"
