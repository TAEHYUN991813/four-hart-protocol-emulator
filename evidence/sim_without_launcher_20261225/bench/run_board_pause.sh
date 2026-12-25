#!/bin/bash
# 보드 호스트(g474_ka/main_ka.c 의 search)의 쉬는 시간(시작 전 1000 us, 첫 읽기 뒤 2000 us, 전송 사이 100 us)으로 두 펌웨어를 돌려, 지금까지의 시간(600, 200, 40 us)과 답을 견주는 실행
# usage: run_board_pause.sh
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; M=/dev/shm/jane_nolauncher; W=$M/ej
Z="128,85;144,100;151,100;160,110;192,114;216,158;229,148;256,157"
python3 $S/fast/asm_words.py $S/../fw/spi_device_edge_auto2.pe $W/edge2_self.hex TOLD=0
python3 $S/fast/asm_words.py /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe $W/launcher.hex
cp $M/final/nl_sim $W/nl_sim
for f in "launcher 1" "edge2_self 3"; do set -- $f
  for t in "sim 600 200 40" "board 1000 2000 100"; do set -- $f $t
    for j in 0 5; do $W/nl_sim fw=$W/$1.hex harts=$2 told=0 jit=$j restart=$4 pause=$5 gap=$6 sets="$Z" | grep "KA SIM" | sed "s/^/$1 $3 jit$j /"; done; done; done > $O/board_pause.txt
echo "ALL DONE $(date '+%F %T')"
