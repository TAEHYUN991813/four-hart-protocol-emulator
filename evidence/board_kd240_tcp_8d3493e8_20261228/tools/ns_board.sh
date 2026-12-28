#!/bin/bash
# raw_open.py 가 넘긴 랜 카드 소켓(RAW_FD)을 받아 권한 없는 네트워크 이름공간 안에서 tap·다리를 세우고 한 단계(net, tcp, nc, loss, ctl_*)의 진짜 커널 통신을 돌리는 스크립트
# usage (through raw_open.py, never directly): ns_board.sh <out dir> <phase> [args]
#   net  <pings> <udp echoes>          net.pe: ping (iputils), the kernel's own ARP, UDP echo on port 7
#   tcp  <seed> <connections> <max>    tcp_echo.pe: client_tcp.py (FIN and RST endings, a closed port)
#   nc   <seed> <bytes>                tcp_echo.pe: the same random file through `nc -N`, compared with cmp
#   loss <seed> <connections> <max>    tcp_echo.pe with the bridge dropping frames: env DROP_SEED, DROP_TO_CHIP, DROP_FROM_CHIP
#   window <seed> <connections> <max>  tcp_echo.pe against a client with the smallest receive buffer that reads only after 3 s
#   rto <seed> 1 <max>                 tcp_echo.pe; the bridge drops every frame to the chip for BLACKHOLE_S (16) s after its
#                                      first data, so the chip repeats its segment: the intervals show the RTO doubling
#   ctl_txsum, ctl_nopseudo (as tcp), ctl_nowindow (as window), ctl_nodouble (as rto): planted-bug copies, expected to be caught
# Writes into <out>/<phase>/: netns_*.txt, snmp_before/after.txt, the client's files, bridge_wall.txt, bridge.json.
set -u
O=$(realpath -m "$1")/$2; PH=$2; shift 2; H=$(cd "$(dirname "$0")" && pwd); SIMD=$H/../sim
mkdir -p "$O"; rm -f "$O/STOP" "$O/BRIDGE_READY"
ip link set lo up
echo 1 > /proc/sys/net/ipv6/conf/all/disable_ipv6; echo 1 > /proc/sys/net/ipv6/conf/default/disable_ipv6   # IPv4 only: no IPv6 noise on the line
ip tuntap add dev tap0 mode tap
ip link set tap0 address 0a:0b:0c:0d:0e:0f
ip addr add <private address>/24 dev tap0
ip link set tap0 up
echo "0 0" > /proc/sys/net/ipv4/ping_group_range
if [ "$PH" != net ]; then ip neigh add <private address> lladdr 02:aa:bb:cc:dd:ee dev tap0 nud permanent
  echo "static neighbour <private address> -> 02:aa:bb:cc:dd:ee (tcp_echo.pe has no ARP)" > "$O/neigh.txt"; fi
{ uname -r; echo "netns $(readlink /proc/self/ns/net) raw fd $RAW_FD on $RAW_IFACE"; ip -d link show tap0; ip addr show tap0; ip neigh show
  for k in tcp_syn_retries tcp_retries2 tcp_timestamps tcp_sack tcp_window_scaling tcp_rmem tcp_wmem tcp_base_mss tcp_mtu_probing; do echo "$k $(cat /proc/sys/net/ipv4/$k)"; done; } > "$O/netns_before.txt" 2>&1
cat /proc/net/snmp /proc/net/netstat > "$O/snmp_before.txt"
DA=(); [ "$PH" = loss ] && DA=(--drop-seed ${DROP_SEED:-7} --drop-to-chip ${DROP_TO_CHIP:-0.05} --drop-from-chip ${DROP_FROM_CHIP:-0.05})
case $PH in rto|ctl_nodouble) DA=(--blackhole-s ${BLACKHOLE_S:-16});; esac
python3 $H/ns_bridge.py tap0 "$O" "${DA[@]}" > "$O/bridge.txt" 2>&1 & BP=$!
for k in $(seq 1 20); do [ -e "$O/BRIDGE_READY" ] && break; sleep 0.5; done
[ -e "$O/BRIDGE_READY" ] || { echo "NS_STOP $PH no bridge"; cat "$O/bridge.txt"; exit 5; }
rc=0
case $PH in
  net)
    ping -c ${1:-1000} -i 0.05 -W 2 <private address> > "$O/ping.txt" 2>&1; tail -2 "$O/ping.txt"; ip neigh show > "$O/neigh_after.txt"
    python3 $H/udp_echo.py "$O/udp.json" ${2:-200} | tail -1 ;;
  tcp|loss|ctl_txsum|ctl_nopseudo)
    TO=120; case $PH in ctl_*) TO=20;; esac
    python3 $SIMD/client_tcp.py "$O/client.json" "$@" --timeout $TO --closed-tries 3 > "$O/client.txt" 2>&1; tail -1 "$O/client.txt" ;;
  window|ctl_nowindow)
    python3 $SIMD/client_tcp.py "$O/client.json" "$@" --rst-every 0 --rcvbuf 1 --read-delay 3 --timeout 120 --closed-tries 0 > "$O/client.txt" 2>&1; tail -1 "$O/client.txt" ;;
  rto|ctl_nodouble)
    python3 $SIMD/client_tcp.py "$O/client.json" "$@" --rst-every 0 --timeout 120 --closed-tries 0 > "$O/client.txt" 2>&1; tail -1 "$O/client.txt" ;;
  nc)
    python3 -c "import random,sys; sys.stdout.buffer.write(random.Random($1).randbytes($2))" > "$O/nc_in.bin"
    timeout 300 nc -N -w 30 <private address> 7 < "$O/nc_in.bin" > "$O/nc_out.bin" 2> "$O/nc_err.txt"; echo "nc rc $?" >> "$O/nc_err.txt"
    if cmp "$O/nc_in.bin" "$O/nc_out.bin" > "$O/nc_cmp.txt" 2>&1; then echo "NC_SAME $2 bytes" | tee -a "$O/nc_cmp.txt"; else echo "NC_DIFFERENT" | tee -a "$O/nc_cmp.txt"; rc=1; fi ;;
  *) echo "NS_STOP unknown phase $PH"; rc=5 ;;
esac
sleep 2; cat /proc/net/snmp /proc/net/netstat > "$O/snmp_after.txt"
touch "$O/STOP"; wait $BP; tail -1 "$O/bridge.txt"
echo "NS_END $PH rc $rc"; exit $rc
