#!/bin/bash
# 호스트 클록이 전송 도중 가끔 쉬거나 늦어질 때(pz tick, 비트마다 확률 pq) 두 펌웨어가 찾는 창을 견주는 실행
# usage: run_pause.sh <core>
taskset -cp $1 $$ > /dev/null; renice -n 19 $$ > /dev/null; M=/dev/shm/jane_nljit
for f in "launcher 1" "edge2_self 3"; do set -- $f
  for j in "pz=10 pq=0.125" "pz=50 pq=0.125" "pz=200 pq=0.125" "pz=50 pq=0.025" "pz=200 pq=0.025" "pz=1000 pq=0.025"; do
    for s in 1 2 3 4; do $M/obj/nl_sim fw=$M/$1.hex harts=$2 told=0 jit=$s $j restart=1000 pause=2000 gap=100 sets="150,100;228,148" | /usr/bin/grep "KA SIM" | sed "s/^/$1 $j seed=$s /"; done; done; done
echo "ALL DONE $(date '+%F %T')"
