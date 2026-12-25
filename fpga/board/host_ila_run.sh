#!/bin/bash
# 두 보드의 브리지를 멈추고 N 별 host 쪽 ILA 파형을 저장해 ns 단위로 판독한 뒤 브리지를 복구하는 스크립트
set -u
HERE=$(dirname "$(realpath "$0")")
OUT=${FPGA_WORK:-$(realpath "$(dirname "$0")/..")/build/work}/hostila_$(date +%m%d_%H%M)
mkdir -p $OUT
bash $HERE/stop_daemons.sh zcu104 || { echo "ABORT: a daemon or /dev/mem user is still alive; PL left unchanged"; exit 2; }
bash $HERE/host_load.sh 2>&1 | tail -3
scp -q $HERE/pe_xfer.py kd240:/tmp/pe_xfer.py
source /tools/Xilinx/Vivado/2023.1/settings64.sh
vivado -mode batch -notrace -nojournal -log $OUT/vivado.log -source $HERE/host_ila.tcl -tclargs $OUT | grep -E "^(CAP|NO_TARGET|ERROR|HOST_ILA_END)"
python3 $HERE/host_ila_decode.py $OUT | tee $OUT/decode.txt
bash $HERE/restore_bridge.sh
echo "HOST_ILA_RUN_END out=$OUT"
