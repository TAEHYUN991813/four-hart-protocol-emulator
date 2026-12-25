#!/bin/bash
# 첫 묶음이 끝난 뒤에 돌리는 둘째 묶음: 보드 시험의 범위에서 고른 200 설정(예측용)과, 새 펌웨어를 cocotb 시험대로 다시 확인하는 실행
# usage: run_second.sh <log of the first batch> <its process id>
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out; M=/dev/shm/jane_nolauncher
while ! grep -q "ALL DONE" "$1"; do sleep 3; kill -0 "$2" 2>/dev/null || { sleep 2; grep -q "ALL DONE" "$1" || { echo "first batch died"; exit 3; }; }; done
python3 $S/fast/run_cmp.py $O/hid200.txt launcher,edge2_self,edge1_self "$(python3 $S/make_sets.py 200)" jit=11
sed 's/^\.equ TOLD, 1 /.equ TOLD, 0 /' $S/../fw/spi_device_edge_auto2.pe > $M/spi_device_edge_auto2_self.pe
C="128,85;148,89;192,114;229,148"
NL_HARTS=3 bash $S/run_nl_cocotb.sh cocotb_edge2_self 9 "$C" $M/spi_device_edge_auto2_self.pe 0
NL_HARTS=3 bash $S/run_nl_cocotb.sh cocotb_edge2_told 9 "192,114" $S/../fw/spi_device_edge_auto2.pe 192
python3 $S/fast/run_cmp.py $O/cocotb_twin.txt edge2_self "$C" jit=0
python3 $S/fast/run_cmp.py $O/cocotb_twin_told.txt edge2_told "192,114" jit=0
echo "ALL DONE $(date '+%F %T')"
