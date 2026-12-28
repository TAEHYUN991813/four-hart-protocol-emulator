#!/usr/bin/env python3
# PC 에서 새로 나타난 USB 장치(포트 1-3.3, 1209:0001)의 hidraw 를 열어 보고를 모두 적고, 순번이 하나씩 오르는지 세는 기록기
"""usage: hid_seq.py <device number before, 0 = none> <seconds> <file for the reports>
Waits up to 25 s for a 1209:0001 device on port 1-3.3 whose number is not the one before (the old device may still be
listed when this starts), opens its hidraw and reads. Every report is two bytes: sequence number, inputs."""
import glob, os, select, sys, time
old, secs, out = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
D = "/sys/bus/usb/devices/1-3.3"


def rd(f):
    try:
        return open(D + "/" + f).read().strip()
    except OSError:
        return ""


t0, node, num = time.time(), None, 0
while time.time() - t0 < 25 and node is None:
    num = int(rd("devnum") or 0)
    if num and num != old and rd("idVendor") == "1209" and rd("idProduct") == "0001":
        h = glob.glob(D + "/1-3.3:1.0/0003:1209:0001.*/hidraw/hidraw*")
        node = "/dev/" + os.path.basename(h[0]) if h else None
    if node is None:
        time.sleep(0.05)
if node is None:
    print("HIDRAW_NOT_FOUND new device on 1-3.3 (before %d, now %d) after %.1f s" % (old, num, time.time() - t0)); sys.exit(2)
fd, t1 = None, time.time()
while fd is None:
    try:
        fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
    except (PermissionError, FileNotFoundError):       # the node can appear before udev sets its mode
        if time.time() - t1 > 3:
            print("HIDRAW_NO_PERMISSION %s" % node); sys.exit(3)
        time.sleep(0.05)
print("HIDRAW_OPEN %s device number %d (before %d) at %.2f s" % (node, num, old, time.time() - t0), flush=True)
rows, t2 = [], time.time()
while time.time() - t2 < secs:
    if select.select([fd], [], [], 0.5)[0]:
        try:
            d = os.read(fd, 64)
        except OSError as e:
            print("HIDRAW_READ_ERROR %s after %d reports" % (e, len(rows))); break
        rows.append((time.time() - t2, d))
el = time.time() - t2
os.close(fd)
with open(out, "w") as f:
    f.write("# seconds since the open, report\n" + "".join("%.4f\t%s\n" % (t, d.hex()) for t, d in rows))
s = [d[0] for _, d in rows if len(d) == 2]
bad = [i for i in range(1, len(s)) if (s[i] - s[i - 1]) & 255 != 1]
print("HIDRAW_REPORTS %d in %.1f s, of two bytes %d, sequence steps other than one %d, first %s last %s" % (
    len(rows), el, len(s), len(bad), rows[0][1].hex() if rows else "none", rows[-1][1].hex() if rows else "none"))
