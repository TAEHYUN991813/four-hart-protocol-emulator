#!/bin/bash
# 이름 공간 안에서(unshare -Urn) 다리(slip_tun.py)를 띄우고 주소를 준 뒤 시험 명령을 돌리고, 리눅스 스스로의 셈을 앞뒤로 적는 스크립트(root 필요 없음)
# usage: unshare -Urn bash pc/ns.sh <serial port> <bit rate> <folder of the results> <flip=<n>:<seed>, or -> <rto_min of the route, or -> <command ...>
# The computer is <private address>, the chip 192.168.7.2. Nothing of the computer's own network is touched: the namespace has its own.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); PORT=$1; RATE=$2; O=$3; FLIP=$4; RTO=$5; shift 5
[ "$(id -u)" = 0 ] && [ "$(ls /sys/class/net 2>/dev/null | wc -l)" != "" ] || { echo "NS_FAIL not inside unshare -Urn"; exit 2; }
echo 1 > /proc/sys/net/ipv6/conf/all/disable_ipv6; echo 1 > /proc/sys/net/ipv6/conf/default/disable_ipv6      # else Linux sends IPv6 packets of its own
ip link set lo up; mkdir -p "$O"
[ "$FLIP" = - ] && FLIP=
python3 -B "$HERE/slip_tun.py" "$PORT" "$RATE" slip0 "$O/line.pcap" $FLIP > "$O/slip_tun.txt" 2>&1 & BP=$!
for i in $(seq 100); do command grep -q "SLIP_TUN ready" "$O/slip_tun.txt" && break; kill -0 $BP 2>/dev/null || break; sleep 0.05; done
command grep -q "SLIP_TUN ready" "$O/slip_tun.txt" || { echo "NS_FAIL the bridge did not start"; cat "$O/slip_tun.txt"; exit 3; }
ip addr add <private address> peer <private address> dev slip0; ip link set slip0 mtu 1500 up
[ "$RTO" = - ] || ip route change <private address> dev slip0 src <private address> rto_min "$RTO"
cat /proc/net/snmp /proc/net/netstat > "$O/linux_before.txt"
"$@"; RC=$?
cat /proc/net/snmp /proc/net/netstat > "$O/linux_after.txt"
sleep "${SETTLE:-0.5}"; kill $BP; wait $BP
{ ip -s link show slip0 2>/dev/null; ip route show; } >> "$O/slip_tun.txt" 2>&1
tail -1 "$O/slip_tun.txt" > /dev/null; echo "NS_END rc $RC"; exit $RC
