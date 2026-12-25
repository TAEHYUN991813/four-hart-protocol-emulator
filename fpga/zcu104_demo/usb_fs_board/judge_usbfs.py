#!/usr/bin/env python3
# USB full-speed 보드 기록(usbfs.json)을 판정해 PC host 가 usb_fs.pe 를 12 Mb/s 장치로 열거했는지, 디스크립터가 문서값과 바이트 단위로 같은지, 보고서가 오는지 확인하는 도구
"""usage: python3 judge_usbfs.py <usbfs.json>

AGREES only when: a drand round is recorded; the PC found 1209:0001 at speed 12 (full speed);
the sysfs device and configuration descriptors equal DEVICE + CONFIG of test/test_usb_fs.py
byte for byte; the HID report descriptor equals REPORT; the kernel log names a full-speed
USB device and no error of it (descriptor read, device not accepting address, reset loop).
Reports are checked when /dev/hidrawN could be read: 2 bytes each, the first counting up by
one. Prints 'USBFS_JUDGE AGREES' or 'USBFS_JUDGE DIFFERS'.
"""
import json
import re
import sys

DEVICE = bytes([18, 1, 0x00, 0x02, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 0, 0, 0, 1])
CONFIG = bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50, 9, 4, 0, 0, 1, 3, 0, 0, 0,
                9, 0x21, 0x11, 0x01, 0, 1, 0x22, 21, 0, 7, 5, 0x81, 3, 2, 0, 10])
REPORT = bytes([0x06, 0x00, 0xFF, 0x09, 0x01, 0xA1, 0x01, 0x15, 0x00, 0x26, 0xFF, 0x00,
                0x75, 0x08, 0x95, 0x02, 0x09, 0x01, 0x81, 0x02, 0xC0])


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    r = json.load(open(argv[0]))
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    rounds = [v.get("round") for v in r.get("drand", {}).values() if isinstance(v, dict)]
    say(any(rounds), "drand: rounds %s" % rounds)
    say(r.get("sysfs") and r.get("speed") == "12", "found 1209:0001 at %s, speed %s (want 12)" % (r.get("sysfs"), r.get("speed")))
    d = bytes.fromhex(r.get("descriptors_hex", ""))
    say(d == DEVICE + CONFIG, "sysfs descriptors %d bytes equal DEVICE + CONFIG (%d)" % (len(d), len(DEVICE + CONFIG)))
    say(bytes.fromhex(r.get("report_descriptor_hex", "")) == REPORT, "HID report descriptor equals REPORT")
    k = r.get("kernel", "")
    say(re.search(r"new full-speed USB device", k), "kernel: a new full-speed USB device")
    bad = re.findall(r".*(?:device descriptor read|device not accepting address|unable to enumerate|reset full-speed USB device).*", k)
    say(not bad, "kernel: no enumeration error (%d lines)" % len(bad))
    for l in bad[:5]:
        print("      " + l.strip())
    if "reports" in r:
        reps = [bytes.fromhex(x) for x in r["reports"]]
        seq = [x[0] for x in reps]
        say(all(len(x) == 2 for x in reps) and all((b - a) % 256 == 1 for a, b in zip(seq, seq[1:])),
            "%d reports of 2 bytes, sequence %s" % (len(reps), seq[:8]))
    else:
        print("note  reports not read: %s" % r.get("reports_error", "no hidraw"))
    print("USBFS_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
