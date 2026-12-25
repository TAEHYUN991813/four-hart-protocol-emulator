#!/bin/bash
# 가장 짧은 비트를 개발 때 보지 않은 새 위상 7, 8, 9 로 다시 재는 실행 (발사기, 발사기 없음 두 하트와 한 하트를 번갈아)
# usage: run_short_new.sh <folder with spi_device_edge_fast6.pe> <spi_device_pel_fast.pe> <output folder>
S=$(cd "$(dirname "$0")" && pwd); W=$1/spi_device_edge_fast6.pe; L=$2; O=$3; export NL_SIM=${NL_SIM:-/dev/shm/jane_fastbits/nl_sim2}; taskset -cp 7 $$ > /dev/null; cd "$S"      # run_fw.py sets nice 10 itself
SH=$(for t in $(seq 56 -1 38); do printf '%d,%d;' $t $((t / 2)); done); SH=${SH%;}
for j in 7 8 9; do for f in "launcher_fast=$L:1" "edge2=$W:3" "edge1=$W:1"; do [ -s $O/short_new_${f%%=*}_$j.txt ] || python3 -B run_fw.py $O/short_new_${f%%=*}_$j.txt "$f" "$SH" jit=$j; done; done
echo "ALL DONE $(date '+%F %T')"
