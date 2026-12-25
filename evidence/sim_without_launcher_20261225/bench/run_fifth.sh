#!/bin/bash
# 다섯째 묶음: 풀어 쓴 두 펌웨어와 같은 뼈대의 발사기 판을 짧은 비트에서 cocotb 시험대로 다시 확인하고, 빠른 시험대의 답과 줄 단위로 견주는 실행
# usage: run_fifth.sh <log of the batch before> <its process id>
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; F=$S/../fw
while ! grep -q "ALL DONE" "$1"; do sleep 3; kill -0 "$2" 2>/dev/null || { sleep 2; grep -q "ALL DONE" "$1" || { echo "batch before died"; exit 3; }; }; done
NL_HARTS=1 bash $S/run_nl_cocotb.sh cocotb_pel_fast 9 "44,22;56,28" $F/spi_device_pel_fast.pe 0
NL_HARTS=1 bash $S/run_nl_cocotb.sh cocotb_edge_fast_56 9 "56,28" $F/spi_device_edge_fast.pe 56
NL_HARTS=1 bash $S/run_nl_cocotb.sh cocotb_edge_fast_48 9 "48,24" $F/spi_device_edge_fast.pe 48
NL_HARTS=1 bash $S/run_nl_cocotb.sh cocotb_pel_opt 9 "72,36" $F/spi_device_pel_opt.pe 0
python3 $S/fast/run_cmp.py $O/cocotb_fast_twin.txt launcher_fast "44,22;56,28" jit=0
python3 $S/fast/run_cmp.py $O/cocotb_fast_twin2.txt edge_fast "56,28" jit=0
python3 $S/fast/run_cmp.py $O/cocotb_fast_twin3.txt edge_fast "48,24" jit=0
python3 $S/fast/run_cmp.py $O/cocotb_fast_twin4.txt launcher_opt "72,36" jit=0
echo "ALL DONE $(date '+%F %T')"
