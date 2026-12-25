# USB 재열거 두 번째 실행기의 모의 실행용 대역: 보드, G474, JTAG, 커널 기록, USB 장치 목록을 파일로 흉내 내어 순서와 판정 경로를 확인함(FAULT 로 결함을 하나 심음)
W=${DRY_DIR:?}; OUTDIR=$W/out; mkdir -p $OUTDIR; echo 0 > $W/dev; echo 0 > $W/clock; : > $W/klog; echo 3 > $W/next; READ_SECS=1; SECS=3; CTL_SECS=1
klog() { echo "$*" >> $W/klog; }
kcur() { echo "c$(wc -l < $W/klog)"; }
klines() { tail -n +$(( ${1#c} + 1 )) $W/klog | $G -E "$2"; }
usb_list() { echo "1-3 2 174c:2074"; echo "1-3.4.3 14 0403:6011"; [ "$(cat $W/dev)" != 0 ] && echo "1-3.3 $(cat $W/dev) 1209:0001"; [ -e $W/lost ] || echo "2-2 11 0bda:8156"; return 0; }
port() { [ "$(cat $W/dev)" != 0 ] && echo configured || echo default; }
devnum() { cat $W/dev; }
sysfs() { echo "DEV x NUMBER $(cat $W/dev) SPEED 12 PRODUCT 0001 BCD 2.00"; echo "DRIVER usbhid"; }
gone() { [ "$(cat $W/dev)" != 0 ] && { klog "x usb 1-3.3: USB disconnect, device number $(cat $W/dev)"; echo 0 > $W/dev; }; }
enumerate() { local n; n=$(cat $W/next); echo $((n + 1)) > $W/next; klog "x usb 1-3.3: new full-speed USB device number $n using xhci_hcd"
  if [ "${FAULT:-}" = "enum$1" ]; then klog "x usb 1-3.3: device descriptor read/64, error -32"; sleep 1; else klog "x usb 1-3.3: New USB device found, idVendor=1209, idProduct=0001, bcdDevice= 1.00"; echo $n > $W/dev; fi; }
chip() {
  case $1 in
    idle) echo "IDLE RTL_REV 0x10 detach 0 STATUS 10 9e 00 00";;
    end) gone; rm -f $W/STOP; echo "DETACHED detach 1";;
    run) echo "1.0 START $2 657 words read back same, detach 0, STATUS 10"
         [ $2 = dm_loop ] && { sleep 1; echo "1.0 FINAL cfg 0 seq 0 late 0 detach 0"; return; }
         if [ $2 = usb_fs_pb ]; then [ "${FAULT:-}" = control ] && enumerate 0; sleep $3; echo "$3.0 FINAL cfg $([ "${FAULT:-}" = control ] && echo 1 || echo 0) seq 0 late 0 detach 0"; return; fi
         local k; k=$(cat $W/clock); k=$((k + 1)); echo $k > $W/clock; sleep 1; gone; enumerate $k
         echo "0.5 STATE cfg 1 seq 0 status 10"; echo "0.9 STATE cfg 1 seq 50 status 10"
         for i in $(seq $3); do [ -e $W/STOP ] && { gone; echo "STOPPED by the STOP file"; return 3; }; sleep 1; done
         echo "$3.0 FINAL cfg 1 seq 90 late $([ "${FAULT:-}" = late$k ] && echo 1 || echo 0) detach 0";;
  esac; }
zssh() { case "$1" in *STOP*) touch $W/STOP;; esac; }
reader() { local i; for i in $(seq 60); do [ "$(cat $W/dev)" != 0 ] && [ "$(cat $W/dev)" != $1 ] && break; sleep 0.2; done
  [ "$(cat $W/dev)" != 0 ] && [ "$(cat $W/dev)" != $1 ] || { echo "HIDRAW_NOT_FOUND"; return 2; }; sleep $2; echo "HIDRAW_REPORTS 2000 in 16.0 s, of two bytes 2000, sequence steps other than one 0, first 0610 last d510"; }
sleep() { command sleep "$(awk -v s=$1 'BEGIN { print (s > 4) ? 2.5 : s * 0.7 }')"; }
arm_ila() { [ "${FAULT:-}" = noarm ] && return 1; echo ARMED; command sleep 4; [ "${FAULT:-}" = lostcsv ] && [ ! -e $W/lostcsv ] && { touch $W/lostcsv; return 1; }
  python3 -I - "$1" "$(basename $1 .csv)" "${FAULT:-}" <<'PY'
import csv, shutil, sys
p, n, fault = sys.argv[1:]
if n == "first_answer":
    shutil.copy("<work>/40_BOARD_EVIDENCE_20261119/b4e_pb_45bdd3f5_20261217_1010/04_capture_data/usbfs_first_answer.csv", p); sys.exit()
if n == "dm_loop":
    hi = lambda i: 64 <= i < 81
    g = csv.writer(open(p, "w")); g.writerow(["Sample in Buffer", "Sample in Window", "TRIGGER", "pad_in[7:0]", "pad_oe[7:0]", "uio_out[7:0]"]); g.writerow(["Radix - UNSIGNED"] + ["HEX"] * 5)
    for i in range(16384): g.writerow([i, i, int(i == 64), "%02x" % (0xa0 | (0x40 if hi(i) and i > 64 and fault != "dmdead" else 0)), "40" if 64 <= i < 87 else "00", "02" if hi(i) else "00"])
    sys.exit()
h = ["Sample in Buffer", "Sample in Window", "TRIGGER", "pad_in[7:0]", "pad_oe[7:0]", "uio_out[7:0]"]
J, Z = 0xa0, 0x80
f = (lambda i: (J if i < 1026 or fault == "weak" else Z, 0 if i < 1024 else (0x20 if i < 1028 else 0x60))) if n == "se0_start" else (lambda i: (Z if i < 1033 else J, 0x60 if i < 1024 else (0x40 if i < 1028 else 0)))
with open(p, "w") as g:
    w = csv.writer(g); w.writerow(h); w.writerow(["Radix - UNSIGNED"] + ["HEX"] * 5)
    for i in range(16384): a, b = f(i); w.writerow([i, i, int(i == 1024), "%02x" % a, "%02x" % b, "00"])
PY
}
gate() { echo "GATE_OK dry $1"; [ "${FAULT:-}" = gate ] && return 9; return 0; }
g474() { echo "G474 dry"; }
board_load() { echo BIT_LOADED; }
guard() { echo CHIP_GUARD_OK dry; }
boot_id() { echo 7f2d7aad-0000-0000-0000-000000000000; }
current() { echo "4400 800 0"; }
idle_bit() { echo "IDLE_BIT dry"; [ "${FAULT:-}" = lost ] && touch $W/lost; klog "x usb 1-3.3: new full-speed USB device number 99 using xhci_hcd"; klog "x usb 1-3-port3: unable to enumerate USB device"; }
board_free() { return 0; }
bus_free() { return 0; }
own() { :; }
disown_board() { :; }
