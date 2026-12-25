# PC 쪽에서 USB HID 장치(VID:PID)의 hidraw 를 열어 인터럽트 IN 보고서를 읽어 세는 기록기(리눅스 usbhid 는 누가 열어야 폴링함)
import glob, os, select, sys, time
vid, pid, secs = int(sys.argv[1], 16), int(sys.argv[2], 16), float(sys.argv[3])
want = "HID_ID=0003:%08X:%08X" % (vid, pid)
t0 = time.time(); node = None
while time.time() - t0 < 10 and node is None:
    for u in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
        if want in open(u).read().upper():
            node = "/dev/" + u.split("/")[4]; break
    if node is None:
        time.sleep(0.2)
if node is None:
    print("HIDRAW_NOT_FOUND %s after %.1f s" % (want, time.time() - t0)); sys.exit(2)
# 11-30 (sub2): the node can appear before udev applies the rule's mode (run 2 of b4e_old_a50a2d70_20261130_1139:
# root 600 at the open); retry for up to 3 s before giving up. Harness change before U-PB; the judge is unchanged.
fd, t_open = None, time.time()
while fd is None:
    try:
        fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
    except PermissionError:
        if time.time() - t_open > 3:
            print("HIDRAW_NO_PERMISSION %s after %.1f s (needs the udev rule for %04x:%04x)" % (node, time.time() - t_open, vid, pid)); sys.exit(3)
        time.sleep(0.1)
print("HIDRAW_OPEN %s at %.2f s" % (node, time.time() - t0))
n, first, t1 = 0, [], time.time()
while time.time() - t1 < secs:
    r, _, _ = select.select([fd], [], [], 0.5)
    if r:
        try:
            d = os.read(fd, 64)
        except OSError as e:
            print("HIDRAW_READ_ERROR %s" % e); break
        n += 1
        if len(first) < 6:
            first.append(d.hex())
os.close(fd)
print("HIDRAW_REPORTS %d in %.1f s first %s" % (n, time.time() - t1, " ".join(first)))
