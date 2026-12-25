#!/bin/bash
# 두 보드 브리지를 멈추고 spi-xilinx 원본/수정판 잔류 회복 시험(drvfix_run.tcl)을 돌린 뒤 브리지를 복구하는 스크립트
# Usage: drvfix_run.sh <fixed spi-xilinx.ko built for the KD240 kernel>
set -u
HERE=$(dirname "$(realpath "$0")")
KO=$1
OUT=${FPGA_WORK:-$(realpath "$(dirname "$0")/..")/build/work}/drvfix_$(date +%m%d_%H%M)
mkdir -p $OUT
echo "--- stop zcu104 bridge daemon"
bash $HERE/stop_daemons.sh zcu104 || { echo "ABORT: a daemon or /dev/mem user is still alive; PL left unchanged"; exit 2; }
bash $HERE/host_load.sh 2>&1 | tail -6
scp -q $HERE/drvfix_test.py kd240:/tmp/drvfix_test.py
scp -q $KO kd240:/tmp/spi-xilinx-fix.ko
timeout 20 ssh kd240 'md5sum /tmp/spi-xilinx-fix.ko /lib/modules/$(uname -r)/kernel/drivers/spi/spi-xilinx.ko; cat /sys/module/spi_xilinx/srcversion' | tee $OUT/modules.txt
source /tools/Xilinx/Vivado/2023.1/settings64.sh
SOAK_BATCH=${SOAK_BATCH:-0} SOAK_TRACE=${SOAK_TRACE:-0} vivado -mode batch -notrace -nojournal -log $OUT/vivado.log -source $HERE/drvfix_run.tcl -tclargs $OUT "${MODS:-stock /tmp/spi-xilinx-fix.ko stock}" | grep -E "^(RUN|NO_TARGET|ERROR|DRVFIX_END)"
echo "--- module after test"
timeout 20 ssh kd240 'cat /sys/module/spi_xilinx/srcversion; md5sum /lib/modules/$(uname -r)/kernel/drivers/spi/spi-xilinx.ko; rm -f /tmp/spi-xilinx-fix.ko' | tee -a $OUT/modules.txt
echo "--- restore bridge"
bash $HERE/restore_bridge.sh
echo "DRVFIX_RUN_END out=$OUT"
