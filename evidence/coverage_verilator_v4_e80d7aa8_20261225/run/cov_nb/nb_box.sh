#!/bin/bash
# 노트북(linux-notebook)에서 linux-mini 와 같은 경로(/home/th/...)로 명령을 돌리는 받침: bwrap 으로 /home/th 를 만들고 정한 코어와 nice 19 에 묶음
# 사용법: nb_box.sh <명령> [인수...]      (기본 NB_CORES=16-19, ISPD 가 알린 뒤 16-23)
B=/home/linux-mini/jane
mkdir -p $B/home_th/ispd27 $B/tmp
exec taskset -c "${NB_CORES:-16-19}" nice -n 19 bwrap --ro-bind / / --tmpfs /home \
  --bind $B/home_th /home/th --ro-bind /home/linux-mini/ispd27 /home/th/ispd27 \
  --bind $B/tmp /tmp --dev /dev --bind /dev/shm /dev/shm --proc /proc \
  --chdir /home/th --setenv HOME /home/th --setenv PATH /home/th/jane_sim/gitbin:/usr/bin:/bin "$@"
