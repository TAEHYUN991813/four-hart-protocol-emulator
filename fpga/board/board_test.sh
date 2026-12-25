#!/bin/bash
# QSPI 브리지 데몬을 멈추고 두 보드에 시험 비트를 올려 VIO/ILA로 판정한 뒤 브리지를 복구하는 보드 시험 스크립트
set -u
B=${FPGA_BUILD:-$(realpath "$(dirname "$0")/..")/build}
HERE=$(dirname "$(realpath "$0")")

echo "--- stop bridge daemons"
bash $HERE/stop_daemons.sh zcu104 kd240 || { echo "ABORT: a daemon or /dev/mem user is still alive; PL left unchanged"; exit 2; }

echo "--- kd240 peer load"
scp -q $B/kd240/kd240_peer.bit.bin kd240:/tmp/ && timeout 40 ssh kd240 'cd /tmp && sudo cat /lib/firmware/xilinx/qspi-bridge/shell.json > shell.json
cat > pe_peer.dts <<D
/dts-v1/;
/plugin/;
&fpga_full {
    #address-cells = <2>;
    #size-cells = <2>;
    firmware-name = "kd240_peer.bit.bin";
    resets = <&zynqmp_reset 116>, <&zynqmp_reset 117>, <&zynqmp_reset 118>, <&zynqmp_reset 119>;
};
D
dtc -@ -I dts -O dtb -o pe_peer.dtbo pe_peer.dts 2>&1 | tail -1
sudo mkdir -p /lib/firmware/xilinx/pe-peer && sudo cp kd240_peer.bit.bin pe_peer.dtbo shell.json /lib/firmware/xilinx/pe-peer/ && sudo xmutil unloadapp; sudo xmutil loadapp pe-peer; sudo xmutil listapps | grep -E "pe-peer|qspi"'

echo "--- jtag program and judge"
source /tools/Xilinx/Vivado/2023.1/settings64.sh
vivado -mode batch -notrace -nojournal -log $B/ila_results/board_test_vivado.log -source $HERE/ila_test.tcl
RC=$?
python3 $HERE/decode_ila.py $B/ila_results || true

echo "--- restore bridge"
bash $HERE/restore_bridge.sh
echo "BOARD_TEST_END rc=$RC"
