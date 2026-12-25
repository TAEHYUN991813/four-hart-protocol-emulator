# int3 비트(zcu104_int3_1112, 섹션 1~16) 두 보드 self test: 데몬 정지 확인, KD240 peer, ZCU104 PYNQ 후 JTAG 재적재, VIO/ILA 판정, 복구
set -u
L=/tmp/claude-1000/-home-th/c85835c7-0b76-43fe-85c3-c3330bbdf064/scratchpad
B=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/02_FPGA_BUILD
Z=$B/zcu104_int3_1112
RC=9
echo "--- $(date +%T) stop kd240 daemon"
timeout 40 ssh kd240 'sudo pkill -INT -f "[k]d_cam_daemon.py --cmd"
for i in $(seq 1 10); do pgrep -f "[k]d_cam_daemon.py --cmd" >/dev/null || break; sleep 1; done
pgrep -f "[k]d_cam_daemon.py --cmd" >/dev/null && { sudo pkill -KILL -f "[k]d_cam_daemon.py --cmd"; sleep 2; }
M=$(sudo lsof /dev/mem /dev/spidev* /dev/uio* 2>/dev/null | awk "NR>1{print \$1,\$2,\$NF}" | sort -u)
echo "KD_DEV_USERS=[$M]"
[ -z "$M" ] && ! pgrep -f "[k]d_cam_daemon.py --cmd" >/dev/null && echo KD_DAEMON_GONE' > $L/kd_stop.txt 2>&1
cat $L/kd_stop.txt
grep -q KD_DAEMON_GONE $L/kd_stop.txt || { echo "ABORT kd daemon"; bash $L/restore_kd.sh; exit 2; }
echo "--- $(date +%T) kd240 peer load (xmutil)"
scp -q $B/kd240/kd240_peer.bit.bin kd240:/tmp/ && timeout 90 ssh kd240 'cd /tmp && sudo cat /lib/firmware/xilinx/qspi-bridge/shell.json > shell.json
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
sudo mkdir -p /lib/firmware/xilinx/pe-peer && sudo cp kd240_peer.bit.bin pe_peer.dtbo shell.json /lib/firmware/xilinx/pe-peer/ && sudo xmutil unloadapp; sudo xmutil loadapp pe-peer; sudo xmutil listapps | awk "{print \$1, \$NF}" | grep -E "pe-peer|qspi-rise"'
ping -c2 -W1 <address of kd240> | grep -q time= && echo KD_ALIVE_AFTER_LOAD || { echo "KD_DEAD_AFTER_LOAD"; exit 3; }
echo "--- $(date +%T) stop zcu daemon"
timeout 40 ssh zcu104 'sudo pkill -INT -f "[z]cu_mcu_daemon.py --cmd"
for i in $(seq 1 10); do pgrep -f "[z]cu_mcu_daemon.py --cmd" >/dev/null || break; sleep 1; done
pgrep -f "[z]cu_mcu_daemon.py --cmd" >/dev/null && { sudo pkill -KILL -f "[z]cu_mcu_daemon.py --cmd"; sleep 2; }
M=$(sudo lsof /dev/mem 2>/dev/null | awk "NR>1{print \$1,\$2}" | sort -u)
[ -z "$M" ] && ! pgrep -f "[z]cu_mcu_daemon.py --cmd" >/dev/null && echo ZCU_DAEMON_GONE' > $L/zcu_stop3.txt 2>&1
cat $L/zcu_stop3.txt
if grep -q ZCU_DAEMON_GONE $L/zcu_stop3.txt; then
  timeout 30 ssh zcu104 'mkdir -p ~/pe_test' && scp -q $Z/zcu104_pe.bit zcu104:pe_test/zcu104_pe.bit
  timeout 120 ssh zcu104 'sudo python3 -c "from pynq import Bitstream; Bitstream(\"/home/xilinx/pe_test/zcu104_pe.bit\").download()" && echo TEST_BIT_OK' 2>&1 | tail -2
  ping -c2 -W1 <private address> | grep -q time= && echo ZCU_ALIVE_AFTER_LOAD || echo ZCU_DEAD_AFTER_LOAD
  touch $L/guard.flag
  ( source /tools/Xilinx/Vitis/2023.1/settings64.sh; timeout 900 xsdb $L/a53_guard_fast.tcl $L/guard.flag > $L/guard_int3_h.log 2>&1 ) &
  sleep 3
  echo "--- $(date +%T) vivado judge"
  ( source /tools/Xilinx/Vivado/2023.1/settings64.sh; timeout 900 vivado -mode batch -notrace -nojournal -log $L/int3_ila_vivado_h.log -source $L/int3_ila_test_h.tcl > $L/int3_ila_stdout_h.log 2>&1 )
  RC=$?
  grep -E "^VIO|VIO_REOPEN|NO_VIO|PROGRAMMED|KD_PEER_RUN|ILA_OK|ILA_FAIL|ILA_TEST_DONE|NO_TARGET|^ERROR" $L/int3_ila_stdout_h.log | cut -c1-200
  python3 /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/int1/fpga/board/decode_ila.py $B/ila_results_int3_1112 2>&1 | tail -20
else
  echo "ABORT zcu daemon"
fi
echo "--- $(date +%T) restore (vivado rc=$RC)"
bash $L/restore_kd.sh
timeout 120 ssh zcu104 'cd ~/qspi_bridge && sudo python3 -c "from pynq import Bitstream; Bitstream(\"zcu104_bridge.bit\").download()" && echo BRIDGE_BIT_OK && rm -rf ~/pe_test'
nohup ssh zcu104 'cd ~/qspi_bridge && sudo python3 -u zcu_mcu_daemon.py --cmd-x4 --rsp-x4 serve --port 5555 --fast-slot --record /home/xilinx/qspi_bridge/logs/rec_serve_x4.jsonl 2>&1 | tee -a logs/zcu_mcu_daemon.log' >/tmp/zcu_restore.log 2>&1 &
sleep 10
timeout 10 ssh zcu104 'pgrep -af "[z]cu_mcu_daemon.py --cmd" | tail -1 | cut -c1-90'
timeout 10 ssh kd240 'pgrep -af "[k]d_cam_daemon.py --cmd" | tail -1 | cut -c1-90; sudo xmutil listapps | awk "{print \$1, \$NF}" | grep qspi-rise'
[ -e $L/guard.flag ] && mv $L/guard.flag $L/guard.flag.done
sleep 2
grep GUARD $L/guard_int3_h.log 2>/dev/null | tail -3
ping -c1 -W1 <private address> | grep -q time= && echo ZCU_PING_OK || echo ZCU_PING_FAIL
ping -c1 -W1 <address of kd240> | grep -q time= && echo KD_PING_OK || echo KD_PING_FAIL
echo "INT3_BOARD_END rc=$RC"
