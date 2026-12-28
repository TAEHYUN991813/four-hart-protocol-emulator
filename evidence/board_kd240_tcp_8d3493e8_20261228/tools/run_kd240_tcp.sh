#!/bin/bash
# 여분 KD240(kd240b)에 제출판 칩 rxsel 비트를 올리고, 단계마다 칩 설정을 다시 보낸 뒤 이 PC 의 진짜 Linux TCP/IP(권한 없는 이름공간)와 실제 10BASE-T 로 통신시켜 세 판정을 남기는 실행기
# usage: KD_TCP_HUMAN_OK=WIRING_AS_1217 KD_WANT_MD5=<bit md5> run_kd240_tcp.sh [phase ...]
#   default phases (PREREG): net tcp nc loss window rto ctl_txsum ctl_nopseudo ctl_nowindow ctl_nodouble
# exit: 0 KD_TCP_JUDGE AGREES, 1 DIFFERS, 2 no human mark, 3 the ZCU104 soak is running, 4 no carrier, 5 file/bit/cable/AXI problem
# env KD_DEV=1: a development run, its folder is named kd240_tcp_dev_<time> (the registered run: kd240_tcp_<time>).
# The ZCU104 soak must not be running: the runner stops if /tmp/jane_zcu104.owner exists (it does while that soak runs) or if
# flock -n /tmp/jane_zcu104_soak.lock fails (the file itself stays after the soak, so its existence alone says nothing). Fixed paths.
# Nothing here uses sudo or changes the system's network settings: the card is opened once per phase by raw_open.py
# (python3-raw, cap_net_raw, a packet socket only) and everything else runs in `unshare -Urn`.
set -u
H=$(cd "$(dirname "$0")" && pwd); B=$(cd "$H/.." && pwd); R=<work>
RN=$R/BOARD_STAGE_b8d62230/kd240_chip/runners
I=${KD_IFACE:-<network card>}
BD=${KD_BUILD:-$R/02_FPGA_BUILD/kd240_chip_v4_8c316b21/out}; BN=${KD_BN:-kd240_chip_jtag_rxsel}; BIT=$BD/$BN.bit; LTX=$BD/$BN.ltx
PHASES=${*:-net tcp nc loss window rto ctl_txsum ctl_nopseudo ctl_nowindow ctl_nodouble}
echo "KD_TCP start $(date '+%F %T') phases: $PHASES"
soak_running() { [ -e /tmp/jane_zcu104.owner ] && { echo "owner file /tmp/jane_zcu104.owner exists"; return 0; }
  flock -n /tmp/jane_zcu104_soak.lock true 2>/dev/null || { echo "flock -n /tmp/jane_zcu104_soak.lock failed"; return 0; }; return 1; }
if W=$(soak_running); then echo "STOP_SOAK the ZCU104 soak is running ($W): nothing was started"; exit 3; fi
if [ "${KD_TCP_HUMAN_OK:-}" != WIRING_AS_1217 ]; then
  echo "STOP_HUMAN no mark: the KD240 (kd240b, cable <JTAG cable serial>) J2 wiring must be that of 2026-12-17 (TD+ J2-3, TD- J2-5 to the card;"
  echo "           the card's TD through the SN65LVDS2 to J2-7). Run again with KD_TCP_HUMAN_OK=WIRING_AS_1217. Nothing touched a device."; exit 2; fi
O=${KD_OUT_BASE:-$R/40_BOARD_EVIDENCE_20261119}/kd240_tcp_$([ "${KD_DEV:-0}" = 1 ] && echo dev_)$(date +%Y%m%d_%H%M%S); mkdir -p $O/setups; cd $O || exit 5
cp -r $H $O/board_tools; cp $B/sim/client_tcp.py $B/sim/test_tcp_linux.py $O/board_tools/; cp $B/PREREG_kd240_tcp.md $O/ 2>/dev/null
cp $B/setups/setup_*.json $O/setups/ || { echo "STOP_FILES no setups in $B/setups"; exit 5; }
md5sum $BIT $LTX > md5.txt; sha256sum setups/*.json >> md5.txt
grep -q "^${KD_WANT_MD5:?bit md5 of the build}" md5.txt || { echo "STOP_MD5 the bit is not the registered one:"; cat md5.txt; exit 5; }
{ ip -d link show $I; ip addr show $I; ethtool $I 2>&1 | grep -E "Speed|Duplex|Auto-neg|Link detected"; ethtool -i $I 2>&1 | head -3; } > card_before.txt 2>&1
# The card keeps the address NetworkManager gives it (a private network address); the host's own frames share the wire and are counted
# by the judge. The chip's frames go to the tap's address, so the host's stack sees them as for another host and drops them.
ip -4 addr show $I | grep inet | sed "s/^/card IPv4: /" | tee card_ipv4.txt
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
source $R/BOARD_STAGE_PIPELINE/vivado_reaped.sh
PORT=$(bash $R/BOARD_STAGE_PIPELINE/pick_port.sh ${KD_AXI_PORT:-}) || { echo "STOP_PORT"; exit 5; }; export KD_AXI_PORT=$PORT
echo "#### bit and check $(date +%T)"
vivado_reaped env KR260_BITNAME=$BN timeout 600 vivado -mode batch -nojournal -nolog -notrace -source $RN/kr260_chip_check.tcl -tclargs $BD $O/ila > chip_check.log 2>&1
grep -E "^KR260_(AXI|PROGRAM|NO|CABLE)" chip_check.log | cut -c1-160
grep -q "KR260_AXI id 0x0C 50e0de01" chip_check.log || { echo "STOP_BIT the bit check failed"; exit 5; }
( vivado_reaped timeout 14400 vivado -mode batch -nojournal -nolog -notrace -source $RN/axi_server.tcl -tclargs $LTX $PORT > axi_server.log 2>&1 ) & SP=$!
for k in $(seq 1 90); do grep -q "AXI_SERVER_READY\|KR260_\|ERROR" axi_server.log 2>/dev/null && break; sleep 2; done
grep -q AXI_SERVER_READY axi_server.log || { echo "STOP_AXI server not ready"; tail -3 axi_server.log; kill $SP 2>/dev/null; exit 5; }
quit_server() { bash $R/BOARD_STAGE_PIPELINE/reap_cs_server.sh $SP cs_reap.log &
  python3 -c "import socket; s=socket.create_connection(('127.0.0.1',$PORT)); f=s.makefile('rw'); f.write('wr 0x18 0\n'); f.flush(); print('PADS close', f.readline().strip()); f.write('quit\n'); f.flush(); print(f.readline().strip())" 2>/dev/null; wait $SP; }
trap 'quit_server' EXIT
args() { case $1 in   # the registered amounts; the seeds are fixed here and in the PREREG
  net) echo "${KD_PINGS:-1000} ${KD_UDP:-200}";; tcp) echo "101 ${KD_CONNS:-300} 4096 --rst-every 5";; nc) echo "102 20000";;
  # loss: FIN endings only, because a lost RST is never sent again (see PREREG)
  loss) echo "103 ${KD_LOSS_CONNS:-50} 2048 --rst-every 0";; window) echo "104 10 6000 --minlen 4000";; rto) echo "105 1 32";;
  ctl_txsum|ctl_nopseudo) echo "106 5 512 --rst-every 0";; ctl_nowindow) echo "104 10 6000 --minlen 4000";; ctl_nodouble) echo "105 1 32";; esac; }
setup() { case $1 in net) echo setups/setup_net.json;; ctl_*) echo setups/setup_$1.json;; *) echo setups/setup_tcp.json;; esac; }
for ph in $PHASES; do
  echo "#### $ph $(date +%T)"
  if W=$(soak_running); then echo "STOP_SOAK the ZCU104 soak is running ($W): no further phase"; break; fi
  timeout 1800 python3 $H/chip_tcp.py $(setup $ph) $O $ph > chip_$ph.txt 2>&1 & CP=$!
  for k in $(seq 1 600); do grep -q "CHIP_READY\|CHIP_STOP\|Traceback" chip_$ph.txt && break; kill -0 $CP 2>/dev/null || break; sleep 1; done
  grep -q CHIP_READY chip_$ph.txt || { echo "STOP_CHIP $ph"; tail -3 chip_$ph.txt; kill $CP 2>/dev/null; exit 5; }
  grep CHIP_READY chip_$ph.txt | cut -c1-160
  sg wireshark -c "echo \$\$ > $O/dumpcap_$ph.pid; exec timeout 3600 dumpcap -q -i $I -P -w $O/$ph.pcap" > dumpcap_$ph.log 2>&1 & TP=$!
  for k in $(seq 1 40); do [ "$(cat /sys/class/net/$I/carrier 2>/dev/null)" = 1 ] && break; sleep 0.5; done
  CA=$(cat /sys/class/net/$I/carrier 2>/dev/null); echo "carrier $CA after the TD pair opened" | tee carrier_$ph.txt
  if [ "$CA" != 1 ]; then touch chip_stop_$ph; wait $CP; kill -INT $(cat dumpcap_$ph.pid) 2>/dev/null; wait $TP; echo "STOP_CARRIER $ph"; exit 4; fi
  sleep 2
  env DROP_SEED=${KD_DROP_SEED:-7} DROP_TO_CHIP=${KD_DROP:-0.05} DROP_FROM_CHIP=${KD_DROP:-0.05} BLACKHOLE_S=${KD_BLACKHOLE_S:-16} \
    sg wireshark -c "/usr/local/bin/python3-raw $H/raw_open.py $I $H/ns_board.sh $O $ph $(args $ph)" < /dev/null > ns_$ph.txt 2>&1
  tail -3 ns_$ph.txt
  sleep 2; kill -INT $(cat dumpcap_$ph.pid) 2>/dev/null; wait $TP; touch chip_stop_$ph; wait $CP; grep CHIP_END chip_$ph.txt | cut -c1-200
done
{ ethtool -S $I 2>&1; ethtool $I 2>&1 | grep -E "Speed|Duplex|Link detected"; } > card_after.txt
python3 $H/judge_kd240_tcp.py $O | tee judge.txt; JR=${PIPESTATUS[0]}
echo "RUN_KD_TCP_END $O rc $JR"; exit $JR
