#!/bin/bash
# 두 보드의 브리지를 멈추고 KD240 host 와 ZCU104 칩 device 를 올려 응답 지연 sweep 을 돌린 뒤 브리지를 복구하는 스크립트
set -u
HERE=$(dirname "$(realpath "$0")")
OUT=${FPGA_WORK:-$(realpath "$(dirname "$0")/..")/build/work}/board_$(date +%m%d_%H%M)
REPS=${1:-20}
PROTOS=${2:-"i2c 1 spi 2"}   # e.g. "spi 3" for the launcher SPI device
mkdir -p $OUT

echo "--- stop zcu104 bridge daemon"
bash $HERE/stop_daemons.sh zcu104 || { echo "ABORT: a daemon or /dev/mem user is still alive; PL left unchanged"; exit 2; }
bash $HERE/host_load.sh 2>&1 | tail -8
scp -q $HERE/pe_xfer.py kd240:/tmp/pe_xfer.py

echo "--- sweep"
source /tools/Xilinx/Vivado/2023.1/settings64.sh
vivado -mode batch -notrace -nojournal -log $OUT/vivado.log -source $HERE/skew_sweep.tcl -tclargs $OUT $REPS "$PROTOS" | grep -E "^(LOAD|SWEEP|NO_TARGET|ERROR)"
RC=$?

echo "--- restore bridge"
bash $HERE/restore_bridge.sh
echo "SKEW_RUN_END out=$OUT"
