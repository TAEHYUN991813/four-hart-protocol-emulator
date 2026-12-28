#!/bin/bash
# 손상되지 않은 여분 KD240 에서 제출판 칩의 USB 재열거 시험 실행기(12-25 run_usbre2.sh 의 방법과 판정 그대로, 칩 host 만 JTAG-to-AXI): D- 확인, 바꾸지 않은 펌웨어 대조, 세 번의 재열거, 끝내기, 판정
# usage: PRECHECK_ONLY=1 bash run_usbkd.sh (board and USB untouched) | KD_USB_HUMAN_OK=WIRES_MOVED_POWER_OFF USB_GO=1 bash run_usbkd.sh (once, after the user's yes)
#        env KD_DEV=1: a development run, folder usb_kd240_dev_<time>
# Differs from run_usbre2.sh only where the board differs: the chip is driven through axi_server_usb.tcl (JTAG-to-AXI) by
# usbkd_board.py, the ILA of the KD240 bit is armed through the same server and its CSV is moved to the ZCU104 layout by
# ila_kd2zcu.py before the registered readers read it, the end holds the lines low with se0_hold.pe. The ZCU104 steps that
# have no KD240 counterpart (strip and damaged rows, pin gate, G474 hold, contention tables, PYNQ boot id and currents) are
# left out. The kernel side, the readers, the judge, the timing (SECS, READ_SECS, CTL_SECS) and the stop rules are the same.
# The PC's USB ports are never reset or re-authorized here.
set -u
R=<work>
HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/../PREREG2_usb_kd240.md
B=$R/02_FPGA_BUILD/kd240_chip_usb_v4_8c316b21/out; BN=kd240_chip_jtag_usbsel; BIT=$B/$BN.bit; LTX=$B/$BN.ltx; BIT_WANT=${KD_USB_BIT_MD5:-f5010159278bc60a646799b0ba35da9e}
RN=$R/BOARD_STAGE_b8d62230/kd240_chip/runners
RD=usbkd; SECS=22; READ_SECS=16; CTL_SECS=15
PORT=/sys/bus/usb/devices/1-3:1.0/1-3-port3/state; DEV=/sys/bus/usb/devices/1-3.3
KPAT='usb 1-3\.3[: ]|1-3-port3|1209:0001'                                    # kernel lines about our port and our device
KERR='error|not accepting address|unable to enumerate|not responding|reset full-speed|attempt power cycle|HC died|invalid context'
KCTL='xhci_hcd 0000:09:00\.0'                                                 # the controller of buses 1 and 2
G=/usr/bin/grep
FILES="$HERE/run_usbkd2.sh $HERE/usbkd_board.py $HERE/axi_server_usb.tcl $HERE/ila_kd2zcu.py $HERE/hid_seq.py $HERE/se0_ila.py $HERE/dm_ila.py $HERE/judge_usbre2.py $HERE/dm_loop.pe $HERE/se0_hold.pe $HERE/make_images_kd.py $HERE/images_usbkd.json $HERE/ila_usbfs.py $HERE/ila_csv.py"
RES=/dev/null; CHIP_ON=0; O=; SP=
say() { echo "$(date +%T) $*" | tee -a $RES; }
stop() { say "USBKD_STOP $1"; exit ${2:-2}; }

# ---- what touches the board, the JTAG cable or the PC's USB
chip() { KD_OUT=$O python3 -B $HERE/usbkd_board.py $HERE/images_usbkd.json "$@"; }
axi() { python3 -c "import socket,sys; s=socket.create_connection(('127.0.0.1',$KD_AXI_PORT)); f=s.makefile('rw'); f.write(sys.argv[1]+'\n'); f.flush(); print(f.readline().strip())" "$1"; }
kcur() { journalctl -k -n 1 --show-cursor --no-pager 2>/dev/null | sed -n 's/^-- cursor: //p'; }
klines() { journalctl -k --after-cursor "$1" --no-pager -o short-precise 2>/dev/null | $G -E "$2"; }
usb_list() { local d; for d in /sys/bus/usb/devices/[12]-*; do [ -f $d/devnum ] && echo "$(basename $d) $(cat $d/devnum) $(cat $d/idVendor):$(cat $d/idProduct)"; done | sort; }
port() { cat $PORT 2>/dev/null || echo none; }
devnum() { cat $DEV/devnum 2>/dev/null || echo 0; }
sysfs() { echo "DEV $DEV NUMBER $(devnum) SPEED $(cat $DEV/speed) PRODUCT $(cat $DEV/idProduct) BCD $(cat $DEV/bcdUSB 2>/dev/null)"; echo "DRIVER $(basename "$(readlink -f $DEV/1-3.3:1.0/driver)")"
          lsusb -v -d 1209:0001 2>/dev/null | $G -E "bcdUSB|idVendor|idProduct|bMaxPacketSize0|bInterfaceClass|bEndpointAddress|bInterval"; }
reader() { exec python3 -I $HERE/hid_seq.py "$@"; }
soak_running() { [ -e /tmp/jane_zcu104.owner ] && { echo "owner file /tmp/jane_zcu104.owner exists"; return 0; }
  flock -n /tmp/jane_zcu104_soak.lock true 2>/dev/null || { echo "flock -n /tmp/jane_zcu104_soak.lock failed"; return 0; }; return 1; }
bus_free() {   # nobody uses the other devices of the hub: serial ports without a reader
  local d p; for d in /dev/ttyUSB* /dev/ttyACM*; do [ -e $d ] || continue; p=$(udevadm info -q path -n $d); case $p in */1-3/*) [ -z "$(fuser $d 2>/dev/null)" ] || { echo "in use: $d"; return 1; };; esac; done; }
OUTDIR=$R/40_BOARD_EVIDENCE_20261119

# ---- 1. checks without the board
python3 -I -B $HERE/judge_usbre2.py --selftest | tail -1 | $G -q PASS || stop "judge self-test"
python3 -I -B $HERE/dm_ila.py --selftest | tail -1 | $G -q PASS || stop "D- judge self-test"
[ -f $BIT ] && [ "$(md5sum < $BIT | cut -c1-32)" = "$BIT_WANT" ] || stop "bit is not $BIT_WANT"
$G -q '^OE_CHECK PASS' $B/oe_check.txt 2>/dev/null || $G -q 'live outside {pmod\[0\] pmod\[1\] pmod\[2\] pmod\[4\]}: 0' $B/oe_check.txt || stop "OE check: only pmod[0], [1], [2], [4] may have a live output enable"
for p in pin_in uio_out; do $G -q "\"name\": \"$p\"" $LTX || stop "probe $p not in $LTX"; done
if [ -z "${PRECHECK_ONLY:-}" ]; then
  [ -f $PREREG.ots ] || stop "$(basename $PREREG) not stamped"
  for f in $FILES; do $G -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from the table of $(basename $PREREG)"; done
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PORT 1-3-port3 $(port), device number $(devnum), other devices on buses 1 and 2: $(usb_list | wc -l)"; bus_free && echo "BUS_FREE yes" || echo "BUS_FREE no"
  W=$(soak_running) && echo "SOAK running ($W)" || echo "SOAK not running"; echo "PRECHECK_PASS run_usbkd (board and USB untouched)"; exit 0
fi
[ -n "${USB_GO:-}" ] || stop "USB_GO not set: the director starts the board run"
[ "${KD_USB_HUMAN_OK:-}" = WIRES_MOVED_POWER_OFF ] || stop "no human mark: a person moves the two USB wires to KD240 J2-1/J2-2 with the power off (see the figure) and then sets KD_USB_HUMAN_OK=WIRES_MOVED_POWER_OFF" 2
W=$(soak_running) && stop "the ZCU104 soak is running ($W)" 3
bus_free || stop "another program uses a device of the same hub" 3
[ "$(port)" != "not attached" ] || stop "1-3-port3 not attached: the USB cable needs a hand" 6
usb_list | $G -q 1209:0001 && stop "a 1209:0001 device is already there" 6

# ---- 2. board: bit, AXI server, chip idle
O=$OUTDIR/usb_kd240_$([ "${KD_DEV:-0}" = 1 ] && echo dev_)$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts; RES=$O/RESULT_lines.txt; : > $RES; L=$O/03_logs
cp $FILES $PREREG* $O/05_scripts/ 2>/dev/null; md5sum $BIT $LTX > $L/md5.txt
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1; source $R/BOARD_STAGE_PIPELINE/vivado_reaped.sh; export VR_LOG=$L/cs_reap.log
KD_AXI_PORT=$(bash $R/BOARD_STAGE_PIPELINE/pick_port.sh) || stop "no free port"; export KD_AXI_PORT
cleanup() {
  if [ $CHIP_ON = 1 ]; then chip end >> $L/restore.txt 2>&1; tail -1 $L/restore.txt; axi "wr 0x18 0" >> $L/restore.txt; CHIP_ON=0; fi
  [ -n "$SP" ] && { axi quit > /dev/null 2>&1; bash $R/BOARD_STAGE_PIPELINE/reap_cs_server.sh $SP $L/cs_reap.log; wait $SP 2>/dev/null; SP=; }; }
trap cleanup EXIT
usb_list > $L/usb_before.txt; say "PORT before: $(port), devices on buses 1 and 2: $(wc -l < $L/usb_before.txt)"
K0=$(kcur); [ -n "$K0" ] || stop "no kernel log cursor"
vivado_reaped env KR260_BITNAME=$BN timeout 600 vivado -mode batch -nojournal -nolog -notrace -source $RN/kr260_chip_check.tcl -tclargs $B $O/ila_check > $L/chip_check.log 2>&1
$G -q "KR260_AXI id 0x0C 50e0de01" $L/chip_check.log || stop "bit check failed" 4
( vivado_reaped timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source $HERE/axi_server_usb.tcl -tclargs $LTX $KD_AXI_PORT > $L/axi_server.log 2>&1 ) & SP=$!
for k in $(seq 1 90); do $G -q "AXI_SERVER_READY\|KR260_\|ERROR" $L/axi_server.log 2>/dev/null && break; sleep 2; done
$G -q AXI_SERVER_READY $L/axi_server.log || stop "AXI server not ready" 5
CHIP_ON=1
chip idle > $L/idle.board.txt 2>&1; $G -q "^IDLE RTL_REV 0x10 detach 0" $L/idle.board.txt || stop "the chip is not RTL_REV 0x10 with the detach bit clear"
say "$($G '^IDLE' $L/idle.board.txt)"
q=0; for i in $(seq 12); do c=$(kcur); sleep 5; [ -z "$(klines "$c" "$KPAT")" ] && q=$((q + 1)) || q=0; [ $q -ge 2 ] && break; done
[ $q -ge 2 ] || stop "the PC still works on the port after a minute"
klines "$K0" "$KPAT" > $L/preparation.kernel.txt; say "PORT after the load, quiet for 10 s: $(port), device number $(devnum); kernel lines about the port since the start: $(wc -l < $L/preparation.kernel.txt)"
KJ=$(kcur)

# ---- 3. control and the three runs (as run_usbre2.sh)
watch_kernel() {
  local e=$((SECONDS + $2)) l
  while [ $SECONDS -lt $e ] && kill -0 $BP 2>/dev/null; do
    l=$( { klines "$1" "$KPAT" | $G -iE "$KERR"; klines "$1" "$KCTL"; } | head -1)
    [ -n "$l" ] || { [ -e $O/STOP ] && l="STOP file"; }
    [ -n "$l" ] && { touch $O/STOP; say "KERNEL_STOP $3: $l"; touch $O/KERNEL_STOP; return 1; }
    sleep 1
  done; }
arm() {   # arm <name> <position> <probe value ...>, KD240 bit positions: D+ = bit 0, D- = bit 4 of pin_in and pad_oe; uio_out is the chip's
  local n=$1 p=$2 r; shift 2; r=$(axi "arm $p $*"); echo "$r" > $L/$n.arm.txt
  case $r in armed*) say "ILA $n armed ($r)";; *) say "ILA $n not armed: $r"; return 1;; esac; }
fetch() {   # fetch <name>: the capture as the KD240 wrote it, then in the ZCU104 layout for the registered readers
  axi "ilaget $O/04_capture_data/$1.kd240.csv" > $L/$1.get.txt
  [ -s $O/04_capture_data/$1.kd240.csv ] && python3 -I -B $HERE/ila_kd2zcu.py $O/04_capture_data/$1.kd240.csv $O/04_capture_data/$1.csv >> $L/$1.get.txt; }
OE=$(python3 -c "import json;d=json.load(open('$LTX'))['ltx_root']['ltx_data'][0];print(next(n['name'] for c in d['debug_cores'] if c['type'].startswith('ILA') for p in c['pins'] if p['name']=='probe1' for n in p['nets']))")
run() {
  local k=$1 c old RP; old=$(devnum); c=$(kcur)
  ( chip run usb_fs_pb_reenum $SECS > $L/run_$k.board.txt 2>&1 ) & BP=$!
  ( reader $old $READ_SECS $O/04_capture_data/run_$k.reports.txt > $L/run_$k.hidraw.txt 2>&1 ) & RP=$!
  watch_kernel "$c" $((SECS + 60)) run_$k & WP=$!
  for _ in $(seq 30); do sleep 1; [ "$(devnum)" != 0 ] && [ "$(devnum)" != "$old" ] && break; done; sleep 2; sysfs > $L/run_$k.sysfs.txt 2>&1
  wait $BP; wait $RP; wait $WP; klines "$c" "$KPAT" > $L/run_$k.kernel.txt
  say "RUN $k: $($G FINAL $L/run_$k.board.txt) | $(tail -1 $L/run_$k.hidraw.txt) | $($G -E '^DEV|^DRIVER' $L/run_$k.sysfs.txt | tr '\n' ' ')| $(wc -l < $L/run_$k.kernel.txt) kernel lines"
  [ ! -e $O/KERNEL_STOP ]; }
dm_check() {
  local c t; c=$(kcur)
  for t in 1 2 3; do
    arm dm_loop 64 $OE "eq8'bXXXRXXXX" || { say "ILA not armed for the D- check"; return 1; }
    ( chip run dm_loop 1 > $L/dm_loop.board.txt 2>&1 ); fetch dm_loop
    [ -s $O/04_capture_data/dm_loop.csv ] && break; say "NO_CAPTURE of dm_loop (try $t)"
  done
  python3 -I -B $HERE/dm_ila.py $O/04_capture_data/dm_loop.csv > $L/dm_loop.txt 2>&1; local r=$?
  klines "$c" "$KPAT" > $L/dm_loop.kernel.txt; say "$(tail -1 $L/dm_loop.txt) | $(wc -l < $L/dm_loop.kernel.txt) kernel lines"
  [ $r = 0 ] && [ ! -s $L/dm_loop.kernel.txt ]; }
sequence() {
  dm_check || { say "D- CHECK not passed: no USB firmware started, the PC saw nothing"; return 1; }
  local c; c=$(kcur); ( chip run usb_fs_pb $CTL_SECS > $L/control.board.txt 2>&1 ) & BP=$!
  wait $BP; klines "$c" "$KPAT" > $L/control.kernel.txt
  say "CONTROL: $($G FINAL $L/control.board.txt) | $(wc -l < $L/control.kernel.txt) kernel lines | port $(port), device number $(devnum)"
  local k=0 w r csv
  for w in first_answer se0_start se0_end; do
    csv=$O/04_capture_data/$w.csv
    while :; do
      k=$((k + 1)); [ $k -le 5 ] || { say "five runs made, $w still not captured"; return 1; }
      case $w in
        first_answer) arm $w 64 uio_out "eq8'bXXXXXXRX";;
        se0_start) arm $w 1024 $OE "eq8'bXXXXXXXR" uio_out "eq8'bXXXXXX00";;
        se0_end) arm $w 1024 $OE "eq8'bXXXXXXXF" uio_out "eq8'bXXXXXX00";;
      esac || { say "ILA not armed for run $k: not started"; return 1; }
      run $k; r=$?; fetch $w; [ $r = 0 ] || return 1
      [ -s $csv ] && break; say "NO_CAPTURE of $w in run $k ($(tail -1 $L/$w.get.txt | cut -c1-120))"
    done
    case $w in
      first_answer) python3 -B $HERE/ila_usbfs.py $csv $HERE > $L/ila_$w.txt 2>&1; r=$?; say "$(tail -1 $L/ila_$w.txt) | $($G -o 'chip first K [0-9.]* bit times' $L/ila_$w.txt)"; [ $r = 0 ] || return 1;;
      se0_start) python3 -I -B $HERE/se0_ila.py start $csv > $L/ila_$w.txt 2>&1; say "$(tail -1 $L/ila_$w.txt)";;
      se0_end) python3 -I -B $HERE/se0_ila.py end $csv > $L/ila_$w.txt 2>&1; say "$(tail -1 $L/ila_$w.txt)";;
    esac
  done; }
sequence && say "SEQUENCE complete" || say "SEQUENCE ended early"

# ---- 4. the chip holds the lines low, the PC lets the device go; judgement
c=$(kcur); chip end > $L/end.board.txt 2>&1; sleep 4; klines "$c" "$KPAT" > $L/end.kernel.txt
usb_list > $L/usb_after.txt; klines "$KJ" "$KCTL" > $L/controller.txt
python3 -I -B $HERE/judge_usbre2.py $O | tee -a $RES $O/judge.txt
trap - EXIT; cleanup
sleep 3; klines "$c" "$KPAT|$KCTL" > $L/after.kernel.txt; usb_list > $L/usb_last.txt
say "AFTER: kernel lines $(wc -l < $L/after.kernel.txt), port $(port), the other devices $(cmp -s $L/usb_before.txt $L/usb_last.txt && echo same || echo NOT the same)"
echo "USBKD_RUN_DONE $O $($G -o 'USB_REENUM_JUDGE [A-Z_]*' $O/judge.txt | tail -1)" | tee -a $RES
