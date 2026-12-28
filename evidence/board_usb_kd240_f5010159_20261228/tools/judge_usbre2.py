#!/usr/bin/env python3
# USB 재열거 두 번째 보드 시험의 판정기: D- 확인(M), 대조군(바꾸지 않은 펌웨어), 세 번의 실행, 파형 셋, 떼기, PC 의 다른 USB 장치를 등록문 6 절의 기준으로 판정함
"""usage: judge_usbre2.py <run folder> | --selftest      (reads <run folder>/03_logs only)"""
import os, re, sys, tempfile
ERR = re.compile(r"error|not accepting address|unable to enumerate|not responding|reset full-speed|attempt power cycle|HC died|invalid context", re.I)
N_MIN, N_MAX = 1900, 2100


def judge(folder):
    L = os.path.join(folder, "03_logs")

    def rd(f):
        try:
            return open(os.path.join(L, f), errors="replace").read()
        except OSError:
            return ""
    out, res = [], {}

    def item(k, ok, text):
        res[k] = bool(ok); out.append("%s %s %s" % (k, "ok" if ok else "NOT", text))

    fin = re.compile(r"FINAL cfg (\d+) seq (\d+) late (\d+) detach (\d+)")
    # M: D- alone, before the USB firmware: driven to 1 by the chip it reads 1, and the PC sees nothing
    x = rd("dm_loop.txt").strip(); lines = [y for y in rd("dm_loop.kernel.txt").splitlines() if y.strip()]
    item("M", x.endswith("-> OK") and "START dm_loop " in rd("dm_loop.board.txt") and os.path.exists(os.path.join(L, "dm_loop.kernel.txt")) and not lines,
         "%s; kernel lines about the port %d" % (x.splitlines()[-1] if x else "no dm_loop.txt", len(lines)))
    # C: the unchanged firmware runs, the PC does not look
    b, k = rd("control.board.txt"), rd("control.kernel.txt")
    m = fin.search(b); lines = [x for x in k.splitlines() if x.strip()]
    good = "START usb_fs_pb " in b and m and m.groups() == ("0", "0", "0", "0") and os.path.exists(os.path.join(L, "control.kernel.txt")) and not lines
    item("C", good, "unchanged firmware: FINAL cfg/seq/late/detach %s, kernel lines about the port %d%s" % (m.groups() if m else None, len(lines), "; first: " + lines[0][:120] if lines else ""))
    prev = None
    runs = [n for n in range(1, 6) if n <= 3 or os.path.exists(os.path.join(L, "run_%d.board.txt" % n))]   # three, or up to five when a capture was repeated
    for n in runs:
        b, k, sy, hi = (rd("run_%d.%s.txt" % (n, x)) for x in ("board", "kernel", "sysfs", "hidraw"))
        m = fin.search(b)
        seqs = {x for c, x in re.findall(r"STATE cfg (\d+) seq (\d+)", b) if c == "1"}
        new = re.findall(r"new full-speed USB device number (\d+)", k)
        ven = len(re.findall(r"idVendor=1209, idProduct=0001", k)); gone = re.findall(r"USB disconnect, device number (\d+)", k)
        err = [x for x in k.splitlines() if ERR.search(x)]
        sp, dr = re.search(r"SPEED (\S+)", sy), re.search(r"DRIVER (\S+)", sy)
        rep = re.search(r"HIDRAW_REPORTS (\d+) in ([\d.]+) s, of two bytes (\d+), sequence steps other than one (\d+)", hi)
        rn, r2, rs = (int(rep.group(1)), int(rep.group(3)), int(rep.group(4))) if rep else (0, 0, -1)
        order = n == 1 or (prev and gone == [prev] and k.find("USB disconnect") < k.find("new full-speed"))
        good = ("START usb_fs_pb_reenum " in b and m and m.group(1) == "1" and m.group(3) == "0" and m.group(4) == "0" and len(seqs) >= 2
                and len(new) == 1 and ven == 1 and not err and order and (n > 1 or not gone)
                and sp and sp.group(1) == "12" and dr and dr.group(1) == "usbhid"
                and N_MIN <= rn <= N_MAX and r2 == rn and rs == 0)
        item("R%d" % n, good, "chip %s, sequence values seen %d; kernel: new device %s, 1209:0001 %d, disconnect %s, error lines %d; speed %s, driver %s; reports %d, steps other than one %s%s" % (
            m.groups() if m else None, len(seqs), new, ven, gone, len(err), sp and sp.group(1), dr and dr.group(1), rn, rs, "; first error: " + err[0][:140] if err else ""))
        prev = new[-1] if new else None
    w = rd("ila_first_answer.txt")
    t = re.search(r"turnaround host EOP end -> chip first K ([\d.]+) bit times", w)
    item("W", re.search(r"^ILA_USBFS AGREES", w, re.M), "first answer on the pins: turnaround %s bit times" % (t.group(1) if t else None))
    for k, f in (("S", "ila_se0_start.txt"), ("E", "ila_se0_end.txt")):
        x = rd(f).strip(); item(k, x.endswith("-> OK"), x or "no " + f)
    b, k = rd("end.board.txt"), rd("end.kernel.txt"); gone = re.findall(r"USB disconnect, device number (\d+)", k)
    after = rd("usb_after.txt")
    item("D", "DETACHED detach 1" in b and prev and gone == [prev] and after and "1209:0001" not in after, "after the last run: disconnect %s, 1209:0001 still listed: %s" % (gone, "1209:0001" in after))
    before = rd("usb_before.txt"); ctl = [x for x in rd("controller.txt").splitlines() if x.strip()]
    item("P", before and before == after and not ctl, "the PC's other USB devices: %d before, %d after, %s; lines of the controller %d" % (
        len(before.splitlines()), len(after.splitlines()), "same" if before == after else "NOT the same", len(ctl)))
    ok = all(res.values()) and len(res) == 7 + len(runs)
    out.append("USB_REENUM_JUDGE %s %s" % ("PASS" if ok else "NOT_PASS", " ".join("%s=%s" % (k, "ok" if v else "NOT") for k, v in res.items())))
    return ok, out


def fake(d, **ch):
    """a folder with the logs of a run in which everything goes as predicted; ch replaces files"""
    L = os.path.join(d, "03_logs"); os.makedirs(L)
    f = {"control.board.txt": "1.0 START usb_fs_pb 657 words read back same, detach 0, STATUS 10\n0.0 STATE cfg 0 seq 0 status 10\n15.0 FINAL cfg 0 seq 0 late 0 detach 0\n",
         "dm_loop.board.txt": "1.0 START dm_loop 14 words read back same, detach 0, STATUS 10\n", "dm_loop.kernel.txt": "",
         "dm_loop.txt": "DM_LOOP sample 64 of 16384: driven to 1 for 17 samples, D- read 1 in 14 of the last 14 of them -> OK\n",
         "control.kernel.txt": "", "usb_before.txt": "Bus 001 Device 001: ID a\nBus 001 Device 009: ID b\n", "usb_after.txt": "Bus 001 Device 001: ID a\nBus 001 Device 009: ID b\n",
         "controller.txt": "", "end.board.txt": "DETACHED detach 1\n", "end.kernel.txt": "usb 1-3.3: USB disconnect, device number 7\n",
         "ila_first_answer.txt": "ok    turnaround host EOP end -> chip first K 4.56 bit times (prediction\nILA_USBFS AGREES\n",
         "ila_se0_start.txt": "SE0_START sample 1024 of 16384 -> OK\n", "ila_se0_end.txt": "SE0_END sample 1024 of 16384 -> OK\n"}
    for n in (1, 2, 3):
        f["run_%d.board.txt" % n] = "1.0 START usb_fs_pb_reenum 657 words read back same, detach 0, STATUS 10\n0.5 STATE cfg 1 seq 0 status 10\n0.9 STATE cfg 1 seq 50 status 10\n22.0 FINAL cfg 1 seq 90 late 0 detach 0\n"
        f["run_%d.kernel.txt" % n] = ("usb 1-3.3: USB disconnect, device number %d\n" % (n + 3) if n > 1 else "") + (
            "usb 1-3.3: new full-speed USB device number %d using xhci_hcd\nusb 1-3.3: New USB device found, idVendor=1209, idProduct=0001, bcdDevice= 1.00\n" % (n + 4))
        f["run_%d.sysfs.txt" % n] = "DEV x SPEED 12 PRODUCT 0001\nDRIVER usbhid\n"
        f["run_%d.hidraw.txt" % n] = "HIDRAW_REPORTS 2000 in 16.0 s, of two bytes 2000, sequence steps other than one 0, first 0610 last d510\n"
    for k, v in ch.items():
        f[k.replace("__", ".")] = v
    for k, v in f.items():
        if v is not None:
            open(os.path.join(L, k), "w").write(v)


def selftest():
    base = "usb 1-3.3: new full-speed USB device number %d using xhci_hcd\nusb 1-3.3: New USB device found, idVendor=1209, idProduct=0001\n"
    cases = [("as predicted", {}, None),
             ("the PC looked during the control", {"control__kernel__txt": "usb 1-3.3: new full-speed USB device number 5 using xhci_hcd\n"}, "C"),
             ("control log missing", {"control__kernel__txt": None}, "C"),
             ("no enumeration in run 1", {"run_1__kernel__txt": ""}, "R1"),
             ("a retry in run 2", {"run_2__kernel__txt": "usb 1-3.3: USB disconnect, device number 5\nusb 1-3.3: device descriptor read/64, error -32\n" + base % 6}, "R2"),
             ("no disconnect before run 3's device", {"run_3__kernel__txt": base % 7}, "R3"),
             ("late flag in run 1", {"run_1__board__txt": "1 START usb_fs_pb_reenum 657\n0 STATE cfg 1 seq 0\n1 STATE cfg 1 seq 50\n22.0 FINAL cfg 1 seq 9 late 1 detach 0\n"}, "R1"),
             ("the wrapper held the lines in run 2", {"run_2__board__txt": "1 START usb_fs_pb_reenum 657\n0 STATE cfg 1 seq 0\n1 STATE cfg 1 seq 50\n22.0 FINAL cfg 1 seq 9 late 0 detach 1\n"}, "R2"),
             ("a report lost in run 3", {"run_3__hidraw__txt": "HIDRAW_REPORTS 1999 in 16.0 s, of two bytes 1999, sequence steps other than one 1, first 0610 last d510\n"}, "R3"),
             ("a fourth run without a device", {"run_4__board__txt": "1 START usb_fs_pb_reenum 657\n22.0 FINAL cfg 0 seq 0 late 0 detach 0\n"}, "R4"),
             ("the D- input is dead", {"dm_loop__txt": "DM_LOOP sample 64 of 16384: driven to 1 for 17 samples, D- read 1 in 0 of the last 14 of them -> NOT_OK\n"}, "M"),
             ("the PC saw the D- check", {"dm_loop__kernel__txt": "usb 1-3.3: new full-speed USB device number 9 using xhci_hcd\n"}, "M"),
             ("too few reports", {"run_1__hidraw__txt": "HIDRAW_REPORTS 900 in 16.0 s, of two bytes 900, sequence steps other than one 0, first 0610 last d510\n"}, "R1"),
             ("waveform differs", {"ila_first_answer__txt": "ILA_USBFS DIFFERS\n"}, "W"),
             ("SE0 start not captured", {"ila_se0_start__txt": "SE0_START NO_EVENT in 16384 samples\n"}, "S"),
             ("SE0 end wrong", {"ila_se0_end__txt": "SE0_END sample 1024 of 16384 -> NOT_OK\n"}, "E"),
             ("device still listed", {"usb_after__txt": "Bus 001 Device 001: ID a\nBus 001 Device 007: ID 1209:0001\nBus 001 Device 009: ID b\n"}, "D"),
             ("another device gone", {"usb_after__txt": "Bus 001 Device 001: ID a\n"}, "P"),
             ("the controller complained", {"controller__txt": "xhci_hcd 0000:09:00.0: HC died\n"}, "P")]
    bad = 0
    for name, ch, want in cases:
        with tempfile.TemporaryDirectory() as d:
            fake(d, **{k.replace("__txt", "__txt"): v for k, v in ch.items()})
            ok, out = judge(d)
        hit = [x.split("=")[0] for x in out[-1].split()[2:] if x.endswith("=NOT")]
        good = ok if want is None else (not ok and want in hit)
        bad += not good
        print("%s %-40s -> %s" % ("ok   " if good else "WRONG", name, out[-1]))
    print("USB_REENUM_JUDGE_SELFTEST %s (%d cases)" % ("FAIL" if bad else "PASS", len(cases)))
    return bad


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(1 if selftest() else 0)
    ok, out = judge(sys.argv[1]); print("\n".join(out)); sys.exit(0 if ok else 1)
