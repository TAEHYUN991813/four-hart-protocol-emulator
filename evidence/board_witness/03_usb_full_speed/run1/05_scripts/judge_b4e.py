#!/usr/bin/env python3
# 묶음 4e 판정 도구: run 마다 칩 기록(usbfs_board: FINAL cfg, seq, late), PC 커널 기록(new full-speed USB device, idVendor=1209, 오류 줄), sysfs speed 12, usbhid 결합을 보고, 예측(test_usb_fs 535cab7e PASS)과 같은 끝 상태(구성 1, 보고서 증가)인지 판정
"""usage: judge_b4e.py <out dir>   (files run_<k>.board.txt, run_<k>.kernel.txt, run_<k>.sysfs.txt from run_b4e.sh)"""
import glob, os, re, sys
d = sys.argv[1]
ok, n = True, 0
for bf in sorted(glob.glob(os.path.join(d, "run_*.board.txt"))):
    k = bf.split("run_")[1].split(".")[0]
    b = open(bf).read(); kern = open(os.path.join(d, "run_%s.kernel.txt" % k)).read(); sy = open(os.path.join(d, "run_%s.sysfs.txt" % k)).read()
    m = re.search(r"FINAL cfg (\d+) seq (\d+) late (\d+)", b)
    cfg, seq, late = (int(x) for x in m.groups()) if m else (None, None, None)
    fs = len(re.findall(r"new full-speed USB device", kern))
    ven = len(re.findall(r"idVendor=1209, idProduct=0001", kern))
    err = [l for l in kern.splitlines() if re.search(r"error|not accepting address|unable to enumerate|device descriptor read|reset full-speed", l, re.I)]
    speed = re.search(r"SPEED (\S+)", sy); drv = re.search(r"DRIVER (\S+)", sy)
    # SEQ (0x09) is one byte and wraps: reports are seen as at least two different seq values while configured
    seqs = {int(x) for c, x in re.findall(r"STATE cfg (\d+) seq (\d+)", b) if c == "1"} | ({seq} if cfg == 1 else set())
    good = cfg == 1 and len(seqs) >= 2 and late == 0 and fs >= 1 and ven >= 1 and not err and speed and speed.group(1) == "12" and drv and drv.group(1) == "usbhid"
    ok &= bool(good); n += 1
    print("%s run %s: chip cfg %s seq %s (values while configured %d) late %s; kernel new full-speed %d, 1209:0001 %d, error lines %d; sysfs speed %s, driver %s%s" % (
        "ok   " if good else "WRONG", k, cfg, seq, len(seqs), late, fs, ven, len(err), speed and speed.group(1), drv and drv.group(1),
        "; first error: " + err[0][:120] if err else ""))
print("B4E_JUDGE", "AGREES" if ok and n else "DIFFERS", "(%d runs; prediction: test_usb_fs 10a3853f enumeration to configuration 1 and reports)" % n)
sys.exit(0 if ok and n else 1)
