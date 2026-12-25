#!/bin/bash
# [ila_1127 사본: 원본 j87/board1_j87_usb.sh 과 같고 ILA 캡처만 ila_cap3.tcl(CSV + .ila 원본), 11-27 게시 그림용] 회귀 묶음 사본(1 호기 표준 비트 b1pb 용, 11-26 밤): 원본 MORNING_RETEST_20261126/board1_j87_usb.sh 와 같되 비트는 BIT_DIR(수용 표지 필요), ZCU 폴더 ~/pe_regress, 증거 regress_<md5>_j87_*
# (1 호기 아침용 사본, 11-26 10:00: 이더넷 송신 뺌, 시험 사이마다 pin_gate) map1c 비트(11-26 10:20 지휘)로 11-25 밤 통과한 시험(이더넷 송신, CAN, USB preset 1, SWD target preset 4, KD240 UART preset 3)을 다시 돌리며 시험마다 ILA 를 먼저 걸어 README 증거(CSV, 상대 쪽 로그)를 모으고 0eeefc8d 로 복원하는 묶음(보드 배선 변경 없음)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
# 11-26 10:20 director: board 1 takes only the map1c bit (wrapper v2 can drive J55-7, whose wire stays on the S1 row)
B=${BIT_DIR:?accepted bit dir}
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $B
BM=$(md5sum < $B/zcu104_demo.bit | cut -c1-8)
LTX=$B/zcu104_demo.ltx
F=$R/40_BOARD_EVIDENCE_20261119/regress_${BM}_j87_$(date +%Y%m%d_%H%M); mkdir -p $F
H=$R/07_WT/board_ba4a7119/fpga/zcu104_demo/host
S=/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad
Z=${ZCU_HOST:-xilinx@<private address>}; D=pe_regress   # ~/pe_regress = ~/pe_wrapper2 host files + the accepted bit (set up below)
K="env -u LD_LIBRARY_PATH ssh -o BatchMode=yes -o ConnectTimeout=20 ubuntu@<address of kd240>"
KS="env -u LD_LIBRARY_PATH scp -q -o BatchMode=yes"
bash $R/REGRESS_b1pb_20261126/kd240_check.sh $F/readme_v2_kd240_check.txt || { echo "STOP: KD240 not ready (cpuidle state1)"; exit 12; }   # director 11-26 21:1x
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
ssh $Z 'mkdir -p ~/pe_regress && cp -r ~/pe_wrapper2/pe_demo.py ~/pe_wrapper2/pehost ~/pe_wrapper2/*.json ~/pe_wrapper2/*.py ~/pe_regress/ 2>/dev/null; true'
scp -q $B/zcu104_demo.bit $Z:pe_regress/ || exit 3
[ "$(ssh $Z 'md5sum < ~/pe_regress/zcu104_demo.bit' | cut -c1-8)" = $BM ] || { echo BIT_MISMATCH; exit 3; }
mk() { for s in 01_png 03_logs 04_capture_data 05_scripts; do mkdir -p $F/$1/$s; done; cp $0 $F/$1/05_scripts/; }
load() { timeout 120 ssh $Z "cd ~/$D && sudo python3 -c \"from pynq import Bitstream; Bitstream('zcu104_demo.bit').download(); print('BIT_LOADED')\" 2>&1 | tail -1; sudo python3 pe_demo.py id | tail -1"; }
# arm <csv> <pos> <probe value ...>: start the ILA in the background, wait for ARMED (90 s)
arm() { local csv=$1 pos=$2; shift 2
  ( cd $R/MORNING_RETEST_20261126 && ILA_POS=$pos timeout 400 bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $R/MORNING_RETEST_20261126/ila_cap3.tcl -tclargs $LTX $csv trig "$@" > $csv.vivado.log 2>&1 ) & AP=$!
  for i in $(seq 1 90); do grep -q ARMED $csv.vivado.log 2>/dev/null && { echo "ILA armed ($(basename $csv))"; return 0; }; timeout 1 tail -f /dev/null; done
  echo "ILA not armed ($(basename $csv))"; return 1; }
ila_wait() { wait $AP; grep -E "STATUS|ILA_DONE|ILA_NO_TRIGGER" $1.vivado.log | tail -2; }
finish() {
  $K 'sudo ip link set can0 down && sudo ip link set can0 type can bitrate 250000 sample-point 0.8 restart-ms 100 && sudo ip link set can0 up' >/dev/null 2>&1
  $K 'sudo xmutil listapps 2>/dev/null | grep -E "pe-uart|k24-starter" | grep -q "pe-uart .* 0," && { sudo xmutil unloadapp; sudo xmutil loadapp k24-starter-kits; } ; sudo xmutil listapps | grep -E "k24-starter|pe-uart"' > $F/readme_v2_kd240_restore.txt 2>&1
  bash /mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125/idle_board.sh > $F/readme_v2_restore.txt 2>&1   # idle bit, not 0eeefc8d (director 11-25 night)
  cat $F/readme_v2_kd240_restore.txt $F/readme_v2_restore.txt
}
trap finish EXIT
python3 $R/PMOD_HEALTH_20261125/contention_check.py --fw idle,g5b > /dev/null || { echo "STOP: CONTENTION_CHECK FAIL"; exit 10; }   # static contention, 0 violations before any load (director 11-26)
# pin gate state of this bundle (director 11-26 12:05): KD240 on and the breadboard USB cable on the hub, so the far
# side is active on J55-4/6 (USB host) and J87-1/3 (KD240 UART); those pins are logged, not judged (pin_gate.sh mask).
export PIN_GATE_KEY=${PIN_GATE_KEY:-board1_f446_kd240on_usbhub}   # regression copy (11-26 night): new key after the F446 wiring; its first run takes the baseline (GATE_BASE_FIRST in pin_gate_base/base.log)
bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { echo "STOP: G474 did not take HOLD"; exit 6; }   # the far-side state of this key: G474 HOLD, PB5 z
export PIN_GATE_MASK=${PIN_GATE_MASK-"J55-4 J55-6 J87-1 J87-3"}
pg() {   # pin gate between sub-tests (director 11-26 10:00): input-only health; a change stops here (finish restores the idle bit)
  bash $R/PMOD_HEALTH_20261125/pin_gate.sh gate $PIN_GATE_KEY "$1" || { echo "STOP: PIN_CHANGED, see pin_gate gate.log"; exit 9; }
}
ssh $Z "cd ~/$D && md5sum zcu104_demo.bit pe_demo.py can_sp.py zc_uart_board.py images_*.json" | tee $F/readme_v2_board_files.txt
load | tee $F/readme_v2_load.txt; grep -q BIT_LOADED $F/readme_v2_load.txt || exit 3

# 11-26 10:00 (director, user): 10BASE-T TX (J87-6/8 to the NIC, Hermes: first suspect for the J55-1/3 damage via cable transients)
# is out of this bundle until magnetics isolate it; the LAN cable is pulled at the RJ45 gender. ETH_TX_OK=1 runs it anyway.
if [ "${ETH_TX_OK:-0}" = 1 ]; then
# (1) Ethernet 10BASE-T transmit, 50 frames (TD is not an ILA probe: the pcap is the evidence)
T=eth_tx_wrapper2; mk $T; O=$F/$T
NIC=enx00e04c680294; echo "link before: $(cat /sys/class/net/$NIC/carrier 2>/dev/null)" > $O/03_logs/link.txt
sudo timeout 120 tcpdump -i $NIC -c 50 -w $O/04_capture_data/eth.pcap ether src 02:00:00:00:00:01 2> $O/03_logs/tcpdump.err & TP=$!
timeout 2 tail -f /dev/null
timeout 120 ssh $Z "cd ~/$D && sudo python3 pe_demo.py eth 50" > $O/03_logs/eth_send.txt 2>&1
wait $TP; ( cd $H && python3 eth_judge.py $O/04_capture_data/eth.pcap 50 ) > $O/03_logs/eth_judge.txt 2>&1
echo "== ETH: $(tail -1 $O/03_logs/eth_judge.txt)" | tee $O/03_logs/SUMMARY.txt
else echo "== ETH: skipped (10BASE-T TX to the NIC is off until magnetics isolate it; LAN cable out at the RJ45 gender, director 11-26 10:00)" | tee -a $F/SKIPPED.txt; fi

pg "board1_j87_usb: after ETH (or its skip), before CAN"; load | tail -1
# (2) CAN 500 kbit/s, preset 0 route_can, KD240 can0 (ILA: chip TX = uio_out[0] falling while route_can)
T=can_wrapper2; mk $T; O=$F/$T
$KS $H/kd_can.py ubuntu@<address of kd240>:/tmp/kd_can.py
$K 'sudo ip link set can0 down && sudo ip link set can0 type can bitrate 500000 sample-point 0.714 restart-ms 100 && sudo ip link set can0 up && ip -d link show can0 | head -4' > $O/03_logs/kd240_can0_500k.txt 2>&1
arm $O/04_capture_data/can_tx.csv 2048 route_can "eq1'b1" uio_out "eq8'bXXXXXXXF"
( $K 'sudo timeout 28 tcpdump -i can0 -w /tmp/can500_w2.pcap >/tmp/can500_w2_tcpdump.log 2>&1 & python3 /tmp/kd_can.py 24 10:123:1122334455667788 11:18FF1234:A1A2A3A4 12:7FF:55; wait' > $O/03_logs/kd240_kd_can_500.log 2>&1 ) & KP=$!
timeout 4 tail -f /dev/null
timeout 60 ssh $Z "cd ~/$D && sudo python3 can_sp.py images_can_sof.json 20 500 100:0123456789ABCDEF 10000001:0123456789ABCDEE 102:0123456789ABCDED 10000003:0123456789ABCDEC" > $O/03_logs/board_can.txt 2>&1
wait $KP; ila_wait $O/04_capture_data/can_tx.csv
$KS ubuntu@<address of kd240>:/tmp/can500_w2.pcap $O/04_capture_data/kd240_can0_500k.pcap 2>/dev/null
$K 'ip -d -s link show can0' > $O/03_logs/kd240_can0_after_stats.txt 2>&1
echo "== CAN: chip $(grep -c 'tx acked' $O/03_logs/board_can.txt) tx acked, $(grep -c 'rx ok' $O/03_logs/board_can.txt) rx ok, $(grep -E '^TEC' $O/03_logs/board_can.txt); KD240 RX $(grep -c ' RX ' $O/03_logs/kd240_kd_can_500.log)" | tee $O/03_logs/SUMMARY.txt

# director 11-27 12:3x: with the usbfs wiring (pin gate key board1_usbfs*) the low speed USB part is not run: the D+ pull-up is
# on the full speed side and J55-4 (H6, D+) has a damaged input (reads 0 always, BENCH 14); preset 1 must not drive it
case "$PIN_GATE_KEY" in board1_usbfs*) echo "== USB: SKIPPED (usbfs wiring, J55-4 input damaged; key $PIN_GATE_KEY)" | tee -a $F/SKIPPED.txt;; *)
pg "board1_j87_usb: after CAN, before USB"; load | tail -1
# (3) USB low speed, preset 1, 10 runs; ILA on run 1 (chip drives D+ while attached: pad_oe[5] rising)
T=usb_preset1_wrapper2; mk $T; O=$F/$T; t0=$(date '+%Y-%m-%d %H:%M:%S')
for k in $(seq 1 10); do t=$(date '+%Y-%m-%d %H:%M:%S')
  [ $k = 1 ] && arm $O/04_capture_data/usb_first_reply.csv 8192 usb_detach "eq1'b0" pad_oe "eq8'bXXRXXXXX"
  timeout 60 ssh $Z "cd ~/$D && sudo env PE_PRESET=1 timeout 30 python3 pe_demo.py usb images_demo.json 15" > $O/03_logs/run_$k.log 2>&1
  [ $k = 1 ] && ila_wait $O/04_capture_data/usb_first_reply.csv
  f=$(journalctl -k --since "$t" 2>/dev/null | grep -c "New USB device found, idVendor=1209"); e=$(journalctl -k --since "$t" 2>/dev/null | grep -ciE "usb .*error|not accepting|unable to enumerate"); c=$(grep -c "configured=True" $O/03_logs/run_$k.log)
  echo "run $k: chip configured=$c host found=$f kernel errors=$e" | tee -a $O/03_logs/runs.txt; done
journalctl -k --since "$t0" 2>/dev/null | grep -iE "usb|1209" > $O/03_logs/kernel.txt
echo "== USB: $(grep -c 'configured=1 host found=1 kernel errors=0' $O/03_logs/runs.txt)/10 clean runs" | tee $O/03_logs/SUMMARY.txt
;; esac

pg "board1_j87_usb: after USB, before SWD target"; load | tail -1
# (4) SWD target, preset 4, ST-Link V2-1 piece (ILA: chip SWDIO drive = uio_out[1] falling)
T=swd_target_wrapper2; mk $T; O=$F/$T
timeout 60 ssh $Z "cd ~/$D && sudo env PE_PRESET=4 python3 pe_demo.py load images_swd.json swd_target_gen" > $O/03_logs/chip_load.txt 2>&1
arm $O/04_capture_data/swd_reply.csv 4096 uio_out "eq8'bXXXXXXFX"
STLINK_SERIAL=066AFF555557838667173538 bash $R/40_BOARD_EVIDENCE_20261119/swd_target_stlink/run_stlink.sh 480 480 480 240 100 950 1200 > $O/03_logs/stlink.txt 2>&1
ila_wait $O/04_capture_data/swd_reply.csv
echo "== SWD target: $(grep -c 'DPIDR 0x1ba01477' $O/03_logs/stlink.txt) of $(grep -c 'kHz:' $O/03_logs/stlink.txt) speeds read DPIDR 0x1ba01477" | tee $O/03_logs/SUMMARY.txt

pg "board1_j87_usb: after SWD target, before KD240 UART"; load | tail -1
# (5) KD240 UART (KD240 AXI UART16550 app pe-uart), preset 3; ILA on div 3 (chip TX = uio_out[1] falling)
T=kd240_uart_wrapper2; mk $T; O=$F/$T
cp $R/MORNING_RETEST_20261126/kd240uart/kd_uart.py $R/MORNING_RETEST_20261126/kd240uart/zc_uart_board.py $R/MORNING_RETEST_20261126/kd240uart/images_uart_swap.json $O/05_scripts/
$KS $R/MORNING_RETEST_20261126/kd240uart/kd_uart.py ubuntu@<address of kd240>:/tmp/
scp -q $R/MORNING_RETEST_20261126/kd240uart/zc_uart_board.py $R/MORNING_RETEST_20261126/kd240uart/images_uart_swap.json $Z:$D/
$K 'sudo xmutil unloadapp 2>&1 | tail -1; sudo xmutil loadapp pe-uart 2>&1 | tail -1; sleep 2; sudo xmutil listapps | grep pe-uart; md5sum /lib/firmware/xilinx/pe-uart/*' > $O/03_logs/kd240_load.txt 2>&1
TTY=$($K 'for t in /sys/class/tty/ttyS*; do d=$(readlink -f $t/device 2>/dev/null); case "$d" in *a0020000*) basename $t;; esac; done' 2>/dev/null | head -1)
echo "tty ${TTY:-NONE}" | tee -a $O/03_logs/kd240_load.txt
XIN=14608433.7349
echo "| div | baud | chip tick | KD240 -> chip sent / got | chip -> KD240 sent / got |" > $O/03_logs/table.md
for DIV in 3 21 97; do
  BAUD=$(python3 -c "print(round($XIN/(16*$DIV)))"); TK=$(python3 -c "print(round(16*$DIV*50e6/$XIN/2))")
  KTX=$(python3 -c "print(bytes((0x55+0x3b*i+$DIV)&0xff for i in range(6)).hex())"); CTX=$(python3 -c "print(bytes((0xc3+0x29*i+$DIV)&0xff for i in range(6)).hex())")
  [ $DIV = 3 ] && arm $O/04_capture_data/uart_div3_chip_tx.csv 1024 uio_out "eq8'bXXXXXXFX"
  ( timeout 60 ssh $Z "cd ~/$D && sudo env PE_PRESET=3 python3 zc_uart_board.py images_uart_swap.json $TK $CTX 8" > $O/03_logs/zc_div$DIV.txt 2>&1 ) & ZP=$!
  timeout 2 tail -f /dev/null
  timeout 60 $K "sudo python3 /tmp/kd_uart.py /dev/$TTY $BAUD $KTX 16" > $O/03_logs/kd_div$DIV.txt 2>&1
  wait $ZP; [ $DIV = 3 ] && ila_wait $O/04_capture_data/uart_div3_chip_tx.csv
  ZG=$(grep -oE "got [0-9a-f]*" $O/03_logs/zc_div$DIV.txt | cut -d' ' -f2); KG=$(grep -oE "got [0-9a-f]*" $O/03_logs/kd_div$DIV.txt | cut -d' ' -f2)
  echo "| $DIV | $BAUD | $TK | $KTX / $ZG | $CTX / $KG |" | tee -a $O/03_logs/table.md
done
$K 'sudo xmutil unloadapp 2>&1 | tail -1; sudo xmutil loadapp k24-starter-kits 2>&1 | tail -1' >> $O/03_logs/kd240_load.txt 2>&1
pg "board1_j87_usb: after KD240 UART (end)"
echo README_V2_END
