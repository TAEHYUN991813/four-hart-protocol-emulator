#!/bin/bash
# 시연 비트를 ZCU104 에 올리고 칩 ID, 이더넷 송신(PC 캡처), USB 열거(PC dmesg)를 차례로 시험하는 스크립트
# usage: run_demo_tests.sh <bit> <pc nic for 10BASE-T> [usb seconds]
set -u
BIT=$1; NIC=$2; USB_S=${3:-90}
Z=xilinx@<private address>
S=$(dirname "$(realpath "$0")")
L=$S/logs_$(date +%m%d_%H%M); mkdir -p $L
echo "logdir $L"

echo "== load bit $(md5sum $BIT | cut -c1-8)"
scp -q $BIT $Z:pe_demo/zcu104_demo.bit || exit 1
scp -q $S/pe_demo.py $S/images_demo.json $Z:pe_demo/ || exit 1
timeout 120 ssh $Z 'cd ~/pe_demo && sudo python3 -c "from pynq import Bitstream; Bitstream(\"zcu104_demo.bit\").download(); print(\"BIT_LOADED\")"' 2>&1 | tail -2 | tee $L/load.txt
grep -q BIT_LOADED $L/load.txt || { echo "LOAD FAIL"; exit 2; }

echo "== id"
timeout 60 ssh $Z 'cd ~/pe_demo && sudo python3 pe_demo.py id' 2>&1 | tee $L/id.txt
grep -q "chip id 0x50" $L/id.txt || { echo "ID FAIL"; exit 3; }

echo "== ethernet: chip -> PC on $NIC"
sudo ip link set $NIC up
sudo timeout 40 tcpdump -i $NIC -n -e -l -c 50 'ether src 02:00:00:00:00:01' > $L/eth_tcpdump.txt 2> $L/eth_tcpdump.err &
TP=$!
sleep 2
timeout 60 ssh $Z 'cd ~/pe_demo && sudo python3 pe_demo.py eth 20' > $L/eth_send.txt 2>&1
sleep 3
(ethtool $NIC 2>/dev/null | grep -E "Speed|Duplex|Link detected"; cat /sys/class/net/$NIC/carrier) > $L/eth_link.txt
sudo kill $TP 2>/dev/null; wait $TP 2>/dev/null
echo "sent $(grep -c '^sent' $L/eth_send.txt), captured $(grep -c 'PE chip\|UDP\|9999' $L/eth_tcpdump.txt)"; cat $L/eth_link.txt
head -3 $L/eth_tcpdump.txt

echo "== usb: chip as low-speed device, PC dmesg"
sudo dmesg --time-format iso | tail -1 > $L/dmesg_before.txt
timeout $((USB_S + 60)) ssh $Z "cd ~/pe_demo && sudo python3 pe_demo.py usb images_demo.json $USB_S" > $L/usb_host.txt 2>&1
sudo dmesg --time-format iso | awk -v t="$(cut -c1-25 $L/dmesg_before.txt)" '$0 > t' | grep -iE "usb|low-speed|1209" > $L/usb_dmesg.txt
lsusb | grep -i "1209:0001" > $L/usb_lsusb.txt
tail -5 $L/usb_host.txt; tail -8 $L/usb_dmesg.txt; cat $L/usb_lsusb.txt
echo "DEMO_TESTS_END $L"
