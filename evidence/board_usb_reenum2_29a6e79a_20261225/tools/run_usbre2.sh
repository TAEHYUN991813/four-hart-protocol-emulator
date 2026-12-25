#!/bin/bash
# USB 재열거 보드 시험의 두 번째 실행기(D- 배선만 손상 행 밖으로 옮긴 비트 29a6e79a, D- 확인 단계를 앞에 더함): v4 칩이 스스로 USB 두 선을 내렸다 놓아, 인식을 포기한 이 PC 가 칩을 새 장치로 다시 인식하는지 봄(대조군 한 번, 실행 세 번, 파형 셋). 래퍼의 떼기는 시험 동안 쓰지 않음(등록 PREREG_usb_reenum2.md)
# usage: PRECHECK_ONLY=1 bash run_usbre2.sh (board and USB untouched) | USB_GO=1 bash run_usbre2.sh (once, only after the user's own yes to a second run) | DRY=<stub file> bash run_usbre2.sh (nothing real is touched)
set -u
R=<work>
HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_usb_reenum2.md
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm; BITF=zcu104_demo_dm_strip.bit; LTXF=zcu104_demo_dm.ltx; BIT_WANT=29a6e79ac805c7219203e7b2b2bfda50
B0=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh; ZE=$Y03/zcu_exec_y03.sh
M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125; OLD=$R/BOARD_STAGE_b8d62230/b4e
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
Z=${ZCU_HOST:-<account>@<address>}; RD=usbre; SECS=22; READ_SECS=16; CTL_SECS=15
PORT=/sys/bus/usb/devices/1-3:1.0/1-3-port3/state; DEV=/sys/bus/usb/devices/1-3.3
KPAT='usb 1-3\.3[: ]|1-3-port3|1209:0001'                                    # kernel lines about our port and our device
KERR='error|not accepting address|unable to enumerate|not responding|reset full-speed|attempt power cycle|HC died|invalid context'
KCTL='xhci_hcd 0000:09:00\.0'                                                 # the controller of buses 1 and 2
G=/usr/bin/grep
FILES="$HERE/run_usbre2.sh $HERE/usbre_board.py $HERE/hid_seq.py $HERE/se0_ila.py $HERE/dm_ila.py $HERE/judge_usbre2.py $HERE/dm_loop.pe $HERE/make_images.py $HERE/images_usbre.json $OLD/ila_usbfs.py $M/ila_cap3.tcl $M/ila_csv.py $HP/pe_demo.py $B/$BITF $B/$LTXF"
RES=/dev/null; CHIP_ON=0; LOGPID=; O=
say() { echo "$(date +%T) $*" | tee -a $RES; }
stop() { say "USBRE_STOP $1"; exit ${2:-2}; }

# ---- what touches the board, the G474, the JTAG cable or the PC's USB (the dry run replaces these functions)
mm() { ZCU_HOST=$Z ZE_TIMEOUT=${ZT:-120} bash $ZE mmio $RD "$@"; }
chip() { mm env PE_PRESET=1 PYTHONDONTWRITEBYTECODE=1 python3 -B usbre_board.py images_usbre.json "$@"; }
zssh() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z "$@"; }
kcur() { journalctl -k -n 1 --show-cursor --no-pager 2>/dev/null | sed -n 's/^-- cursor: //p'; }
klines() { journalctl -k --after-cursor "$1" --no-pager -o short-precise 2>/dev/null | $G -E "$2"; }
usb_list() { local d; for d in /sys/bus/usb/devices/[12]-*; do [ -f $d/devnum ] && echo "$(basename $d) $(cat $d/devnum) $(cat $d/idVendor):$(cat $d/idProduct)"; done | sort; }
port() { cat $PORT 2>/dev/null || echo none; }
devnum() { cat $DEV/devnum 2>/dev/null || echo 0; }
sysfs() { echo "DEV $DEV NUMBER $(devnum) SPEED $(cat $DEV/speed) PRODUCT $(cat $DEV/idProduct) BCD $(cat $DEV/bcdUSB 2>/dev/null)"; echo "DRIVER $(basename "$(readlink -f $DEV/1-3.3:1.0/driver)")"
          lsusb -v -d 1209:0001 2>/dev/null | $G -E "bcdUSB|idVendor|idProduct|bMaxPacketSize0|bInterfaceClass|bEndpointAddress|bInterval"; }
reader() { exec python3 -I $HERE/hid_seq.py "$@"; }
arm_ila() { cd $M && export ILA_POS=$2 && exec timeout 400 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $B/$LTXF $1 trig "${@:3}"; }
gate() { bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "$1"; }
g474() { bash $R/REGRESS_b1pb_20261126/fwid_check.sh $O/03_logs/fwid.txt && bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/fwid.txt; }
board_load() {
  zssh "mkdir -p ~/$RD/pehost && rm -f ~/$RD/STOP" && scp -q $HP/pe_demo.py $HERE/usbre_board.py $HERE/images_usbre.json $Z:$RD/ && scp -q $V/host/pehost/*.py $Z:$RD/pehost/ || return 1
  scp -q $B/$BITF $Z:$RD/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$RD/zcu104_demo.bit chip v4k3b_8c316b21_y03_dm && echo BIT_LOADED; }
guard() { source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; chip_guard $Z $RD ${BIT_WANT:0:8}; }
boot_id() { mm cat /proc/sys/kernel/random/boot_id 2>&1 | $G -oE '^[0-9a-f-]{36}$' | tail -1; }
current() { zssh 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input) $(cat /sys/class/hwmon/hwmon1/curr2_input) $(cat $a/in_temp2_pl_temp_raw 2>/dev/null)"'; }
idle_bit() { bash $Y03/idle_board_y03.sh; }
board_free() { [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true; }
bus_free() {   # nobody uses the other devices of the hub: serial ports without a reader, no client of hw_server
  local d p; for d in /dev/ttyUSB* /dev/ttyACM*; do [ -e $d ] || continue; p=$(udevadm info -q path -n $d); case $p in */1-3/*) [ -z "$(fuser $d 2>/dev/null)" ] || { echo "in use: $d"; return 1; };; esac; done
  [ -z "$(ss -Htn state established '( sport = :3121 or dport = :3121 )' 2>/dev/null)" ] || { echo "hw_server has a client"; return 1; }; }
own() { echo "JANE $(date '+%F %T') usb_reenum2 pid $$ (stop: touch $O/STOP)" > /tmp/jane_zcu104.owner; }
disown_board() { rm -f /tmp/jane_zcu104.owner; }
OUTDIR=$R/40_BOARD_EVIDENCE_20261119
[ -n "${DRY:-}" ] && { source "$DRY" || exit 2; }

# ---- 1. checks without the board
python3 -I -B $HERE/judge_usbre2.py --selftest | tail -1 | $G -q PASS || stop "judge self-test"
python3 -I -B $HERE/dm_ila.py --selftest | tail -1 | $G -q PASS || stop "D- judge self-test"
[ "$(md5sum < $B/$BITF | cut -c1-32)" = $BIT_WANT ] || stop "bit is not $BIT_WANT"
$G -q '^OK: design stays out of the damaged area' $B/strip_dm.out || stop "strip not OK"
$G -q '^OE_CHECK PASS' $B/oe_check_dm.txt || stop "OE check not PASS"
for p in j87_6 'j55_io\[6\]'; do $G -qE "^$p .* LIVE " $B/oe_check_dm.txt || stop "$p is not LIVE in the OE check"; done
for p in "j55_io\[6\]" j87_6; do l=$($G -E "^PORT $p " $B/port_rows_dm.txt); [ -n "$l" ] && ! echo "$l" | $G -q "damaged rows: X" || stop "wiring of $p uses a damaged FPGA row"; done
for p in pad_in pad_oe uio_out usb_detach; do $G -q "\"name\": \"$p\"" $B/$LTXF || stop "probe $p not in $LTXF"; done
C1=$(python3 -B $OLD/contention_usbfs.py --fw g5b,idle --presets 1 2>&1) || stop "contention (USB table)" 10
C2=$(python3 -B $B0/contention_check_k3b.py --fw g5b,idle --presets 1 --bits map1c,k3b 2>&1) || stop "contention (table with J87-8)" 10
if [ -z "${DRY:-}" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $FILES; do [ -f $PREREG ] && $G -q "$(sha256sum < $f | cut -c1-64)" $PREREG || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $f) not in the table of $(basename $PREREG)" || stop "$(basename $f) differs from $(basename $PREREG)"; }; done
  allow_local $B/$BITF || stop "bit not in allow_md5.txt" 11
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PORT 1-3-port3 $(port), device number $(devnum), other devices on buses 1 and 2: $(usb_list | wc -l)"; bus_free && echo "BUS_FREE yes" || echo "BUS_FREE no"
  board_free && echo "BOARD_FREE yes" || echo "BOARD_FREE no"; echo "PRECHECK_PASS run_usbre2 (board, G474 and USB untouched)"; exit 0
fi
[ -n "${USB_GO:-}${DRY:-}" ] || stop "USB_GO not set: the director starts the board run"
[ -z "${DRY:-}" ] && ls -d $OUTDIR/usb_reenum2_29a6e79a_* > /dev/null 2>&1 && stop "this second test has already run once; the permission was for one run"
board_free || stop "the board has an owner or the soak lock is held" 3
bus_free || stop "another program uses a device of the same hub" 3
[ "$(port)" != "not attached" ] || stop "1-3-port3 not attached: the USB cable needs a hand" 6
usb_list | $G -q 1209:0001 && stop "a 1209:0001 device is already there" 6

# ---- 2. board: owner, G474, pin gate, bit
O=$OUTDIR/usb_reenum2_29a6e79a_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts; RES=$O/RESULT_lines.txt; : > $RES; L=$O/03_logs
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
own; cp $FILES $PREREG* $O/05_scripts/ 2>/dev/null; rm -f $O/05_scripts/$BITF
echo "$C1" > $L/contention_usbfs.txt; echo "$C2" > $L/contention_k3b.txt
cleanup() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ $CHIP_ON = 1 ]; then chip end >> $L/restore.txt 2>&1; idle_bit >> $L/restore.txt 2>&1; tail -1 $L/restore.txt; CHIP_ON=0; fi
  disown_board; }
trap cleanup EXIT
( while :; do echo "$(date +%s)	$(date '+%F %T')	$(current)"; sleep 20; done >> $L/current.tsv 2>/dev/null ) & LOGPID=$!
usb_list > $L/usb_before.txt; say "PORT before: $(port), devices on buses 1 and 2: $(wc -l < $L/usb_before.txt)"
g474 || stop "the G474 does not run the regression firmware or did not take HOLD" 6
K0=$(kcur); [ -n "$K0" ] || stop "no kernel log cursor"
gate "before usb_reenum2" || stop "pin gate before" 9
say "CURRENT before load: $(current) (VCCINT mA, 3.3 V mA, raw temperature)"
board_load > $L/load.txt 2>&1; $G -q BIT_LOADED $L/load.txt || stop "bit not loaded" 4
CHIP_ON=1; say "CURRENT after load: $(current)"
guard >> $O/chip_guard.log 2>&1 || stop "chip guard"
BOOT0=$(boot_id); [ -n "$BOOT0" ] || stop "boot id unreadable"; echo "$BOOT0" > $L/boot.txt
chip idle > $L/idle.board.txt 2>&1; $G -q "^IDLE RTL_REV 0x10 detach 0" $L/idle.board.txt || stop "the chip is not RTL_REV 0x10 with the detach bit clear"
say "$($G '^IDLE' $L/idle.board.txt)"
q=0; for i in $(seq 12); do c=$(kcur); sleep 5; [ -z "$(klines "$c" "$KPAT")" ] && q=$((q + 1)) || q=0; [ $q -ge 2 ] && break; done
[ $q -ge 2 ] || stop "the PC still works on the port after a minute"
klines "$K0" "$KPAT" > $L/preparation.kernel.txt; say "PORT after the load, quiet for 10 s: $(port), device number $(devnum); kernel lines about the port since the start: $(wc -l < $L/preparation.kernel.txt)"
KJ=$(kcur)

# ---- 3. control and the three runs
watch_kernel() {   # watch_kernel <cursor> <seconds> <name>: an enumeration failure or a line of the controller drops the lines at once
  local e=$((SECONDS + $2)) l
  while [ $SECONDS -lt $e ] && kill -0 $BP 2>/dev/null; do
    l=$( { klines "$1" "$KPAT" | $G -iE "$KERR"; klines "$1" "$KCTL"; } | head -1)
    [ -n "$l" ] || { [ -e $O/STOP ] && l="STOP file"; }
    [ -n "$l" ] && { zssh "touch ~/$RD/STOP"; say "KERNEL_STOP $3: $l"; touch $O/KERNEL_STOP; return 1; }
    sleep 1
  done; }
arm() {   # arm <name> <position> <probe value ...>: the ILA waits for its trigger
  local n=$1 p=$2 i k; shift 2
  for i in 1 2 3; do
    rm -f $O/04_capture_data/$n.csv; ( arm_ila $O/04_capture_data/$n.csv $p "$@" ) > $L/$n.vivado.log 2>&1 & AP=$!
    for k in $(seq 150); do $G -q '^ARMED' $L/$n.vivado.log && { say "ILA $n armed (try $i)"; return 0; }; kill -0 $AP 2>/dev/null || break; sleep 1; done
    kill $AP 2>/dev/null; wait $AP 2>/dev/null; cp $L/$n.vivado.log $L/$n.vivado.try$i.log
  done; return 1; }
run() {   # run <k>: the new firmware is loaded and started; the PC should find a new device
  local k=$1 c old RP; old=$(devnum); c=$(kcur)
  ( ZT=$((SECS + 60)); chip run usb_fs_pb_reenum $SECS > $L/run_$k.board.txt 2>&1 ) & BP=$!
  ( reader $old $READ_SECS $O/04_capture_data/run_$k.reports.txt > $L/run_$k.hidraw.txt 2>&1 ) & RP=$!
  watch_kernel "$c" $((SECS + 60)) run_$k & WP=$!
  sleep 12; sysfs > $L/run_$k.sysfs.txt 2>&1
  wait $BP; wait $RP; wait $WP; klines "$c" "$KPAT" > $L/run_$k.kernel.txt
  say "RUN $k: $($G FINAL $L/run_$k.board.txt) | $(tail -1 $L/run_$k.hidraw.txt) | $($G -E '^DEV|^DRIVER' $L/run_$k.sysfs.txt | tr '\n' ' ')| $(wc -l < $L/run_$k.kernel.txt) kernel lines"
  [ ! -e $O/KERNEL_STOP ]; }
finish_ila() { for i in $(seq 40); do kill -0 $AP 2>/dev/null || break; sleep 1; done; kill $AP 2>/dev/null; wait $AP 2>/dev/null; }
dm_check() {   # D- alone, before anything the PC can see: the chip drives D- to 1 for 0.34 us while D+ stays up; the pin must read 1
  local c t; c=$(kcur)
  for t in 1 2 3; do       # again only when the capture tool gives no file
    arm dm_loop 64 pad_oe "eq8'bXRXXXXXX" || { say "ILA not armed for the D- check"; return 1; }
    ( ZT=60; chip run dm_loop 1 > $L/dm_loop.board.txt 2>&1 ); finish_ila
    [ -s $O/04_capture_data/dm_loop.csv ] && break; say "NO_CAPTURE of dm_loop (try $t)"; mv $L/dm_loop.vivado.log $L/dm_loop.vivado.nocap$t.log
  done
  python3 -I -B $HERE/dm_ila.py $O/04_capture_data/dm_loop.csv > $L/dm_loop.txt 2>&1; local r=$?
  klines "$c" "$KPAT" > $L/dm_loop.kernel.txt; say "$(tail -1 $L/dm_loop.txt) | $(wc -l < $L/dm_loop.kernel.txt) kernel lines"
  [ $r = 0 ] && [ ! -s $L/dm_loop.kernel.txt ]; }
sequence() {
  dm_check || { say "D- CHECK not passed: no USB firmware started, the PC saw nothing"; return 1; }
  local c; c=$(kcur); ( ZT=$((CTL_SECS + 60)); chip run usb_fs_pb $CTL_SECS > $L/control.board.txt 2>&1 ) & BP=$!
  wait $BP; klines "$c" "$KPAT" > $L/control.kernel.txt
  say "CONTROL: $($G FINAL $L/control.board.txt) | $(wc -l < $L/control.kernel.txt) kernel lines | port $(port), device number $(devnum)"
  # one waveform a run; when the capture tool gives no file, the same waveform is tried again in the next run, five runs at most
  local k=0 w r csv
  for w in first_answer se0_start se0_end; do
    csv=$O/04_capture_data/$w.csv
    while :; do
      k=$((k + 1)); [ $k -le 5 ] || { say "five runs made, $w still not captured"; return 1; }
      case $w in
        first_answer) arm $w 64 uio_out "eq8'bXXXXXXRX";;
        se0_start) arm $w 1024 pad_oe "eq8'bXXRXXXXX" uio_out "eq8'bXXXXXX00";;
        se0_end) arm $w 1024 pad_oe "eq8'bXXFXXXXX" uio_out "eq8'bXXXXXX00";;
      esac || { say "ILA not armed for run $k: not started"; return 1; }
      run $k; r=$?; finish_ila; [ $r = 0 ] || return 1
      [ -s $csv ] && break; say "NO_CAPTURE of $w in run $k ($(tail -1 $L/$w.vivado.log | cut -c1-120))"; mv $L/$w.vivado.log $L/$w.vivado.run$k.log
    done
    case $w in
      first_answer) python3 -B $OLD/ila_usbfs.py $csv $M > $L/ila_$w.txt 2>&1; r=$?; say "$(tail -1 $L/ila_$w.txt) | $($G -o 'chip first K [0-9.]* bit times' $L/ila_$w.txt)"; [ $r = 0 ] || return 1;;
      se0_start) python3 -I -B $HERE/se0_ila.py start $csv > $L/ila_$w.txt 2>&1; say "$(tail -1 $L/ila_$w.txt)";;
      se0_end) python3 -I -B $HERE/se0_ila.py end $csv > $L/ila_$w.txt 2>&1; say "$(tail -1 $L/ila_$w.txt)";;
    esac
  done; }
sequence && say "SEQUENCE complete" || say "SEQUENCE ended early"

# ---- 4. the wrapper holds the lines low, the PC lets the device go; judgement
c=$(kcur); chip end > $L/end.board.txt 2>&1; sleep 4; klines "$c" "$KPAT" > $L/end.kernel.txt
usb_list > $L/usb_after.txt; klines "$KJ" "$KCTL" > $L/controller.txt
B1=$(boot_id); echo "$B1" >> $L/boot.txt; [ "$B1" = "$BOOT0" ] && say "BOOT same" || say "BOOT CHANGED or unreadable: '$B1' after '$BOOT0'"
say "CURRENT at the end: $(current)"
python3 -I -B $HERE/judge_usbre2.py $O | tee -a $RES $O/judge.txt

# ---- 5. idle bit and pin gate; the pull-up shows the port a device without firmware again, as after every earlier run
c=$(kcur); trap - EXIT; cleanup
gate "after usb_reenum2" || say "PIN_GATE_AFTER changed: see gate.log"
sleep 3; klines "$c" "$KPAT|$KCTL" > $L/after.kernel.txt; usb_list > $L/usb_last.txt
say "AFTER: kernel lines $(wc -l < $L/after.kernel.txt), port $(port), the other devices $(cmp -s $L/usb_before.txt $L/usb_last.txt && echo same || echo NOT the same)"
echo "USBRE_RUN_DONE $O $($G -o 'USB_REENUM_JUDGE [A-Z_]*' $O/judge.txt | tail -1)" | tee -a $RES
