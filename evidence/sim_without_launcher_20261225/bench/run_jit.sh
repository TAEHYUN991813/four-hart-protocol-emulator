#!/bin/bash
# 호스트 클록이 비트마다 흔들릴 때(pj: 쌓이는 흔들림, fj: 쌓이지 않는 흔들림, +- tick) 두 펌웨어가 찾는 창을 견주는 실행
# usage: run_jit.sh <core> <out>
taskset -cp $1 $$ > /dev/null; renice -n 10 $$ > /dev/null; M=/dev/shm/jane_nljit
for f in "launcher 1" "edge2_self 3"; do set -- $f "$2"
  for j in "pj=0 fj=0" "pj=1 fj=0" "pj=2 fj=0" "pj=4 fj=0" "pj=8 fj=0" "pj=0 fj=1" "pj=0 fj=2" "pj=0 fj=4" "pj=0 fj=8"; do
    for s in 1 2 3 4 5 6; do $M/obj/nl_sim fw=$M/$1.hex harts=$2 told=0 jit=$s $j restart=1000 pause=2000 gap=100 sets="150,100;228,148" | grep "KA SIM" | sed "s/^/$1 $j seed=$s /"; done; done; done
echo "ALL DONE $(date '+%F %T')"
