#!/bin/bash
# 고친 발사기 펌웨어(spi_device_pel_fast_cs.pe)의 가장 짧은 비트와 비트 길이 바꾸기 실행 (코어 7 하나)
# usage: run_launcher_cs.sh <folder with the .pe files> <output folder>
S=$(cd "$(dirname "$0")" && pwd); L=$1/spi_device_pel_fast_cs.pe; O=$2; export NL_SIM=${NL_SIM:-/dev/shm/jane_fastbits/nl_sim2}; cd "$S"
rm -f $O/change_cs.txt; taskset -c 7 nice -n 10 python3 -B clock_change.py run $O/change_cs.txt "launcher_cs=$L:1" 1; echo "L change done $(date '+%F %T')"
SH=$(for t in $(seq 80 -1 38); do printf '%d,%d;' $t $((t / 2)); done); SH=${SH%;}
for j in 1 2 3; do python3 -B run_fw.py $O/short_cs_$j.txt "launcher_cs=$L:1" "$SH" jit=$j; done
echo "ALL DONE $(date '+%F %T')"
