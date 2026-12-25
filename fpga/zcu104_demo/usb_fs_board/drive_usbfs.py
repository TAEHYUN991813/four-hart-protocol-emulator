#!/usr/bin/env python3
# PC 쪽 USB full-speed 열거 기록기: drand 를 기록하고 보드에 usb_fs 를 붙인 뒤 PC 의 sysfs 에서 1209:0001 의 속도, 디스크립터, HID report 디스크립터와 커널 메시지를 모아 usbfs.json 에 쓰는 도구
"""usage: python3 drive_usbfs.py <out dir> [seconds]

The PC is the USB host (the device connector of README.md on one of its ports, directly or
through at most two hubs). The board host is ssh xilinx@<private address> with bit 0eeefc8d and
~/pe_spis holding pe_demo.py (and pehost), usbfs_board.py and images_usbfs.json.
Reads without root: /sys/bus/usb/devices/*/{idVendor,idProduct,speed,descriptors},
/sys/class/hidraw/*/device/report_descriptor; reads /dev/hidrawN for reports when allowed.
Writes <out>/usbfs.json and <out>/board.log, <out>/kernel.txt (journalctl -k).
"""
import glob, json, os, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_usbfs"})
            out[base] = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        except (OSError, ValueError) as e:
            out[base] = {"error": str(e)}
    return out


def find_dev():
    for d in glob.glob("/sys/bus/usb/devices/*"):
        try:
            if open(d + "/idVendor").read().strip() == "1209" and open(d + "/idProduct").read().strip() == "0001":
                return d
        except OSError:
            pass
    return None


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    seconds = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    os.makedirs(out, exist_ok=True)
    rec = {"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}
    since = time.strftime("%Y-%m-%d %H:%M:%S")
    blog = open(os.path.join(out, "board.log"), "w")
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 usbfs_board.py images_usbfs.json %d" % seconds],
                         stdout=subprocess.PIPE, text=True, bufsize=1)
    attach_t = None
    dev = None
    t_end = time.time() + seconds + 30
    while time.time() < t_end:
        line = p.stdout.readline()
        if not line:
            break
        blog.write(line); blog.flush()
        if " ATTACH" in line:
            attach_t = time.time()
        if attach_t and dev is None:
            for _ in range(100):
                dev = find_dev()
                if dev:
                    rec["found_after_s"] = round(time.time() - attach_t, 2)
                    break
                time.sleep(0.1)
            if dev:
                rd = lambda n: open(os.path.join(dev, n), "rb").read()
                rec["sysfs"] = dev
                rec["speed"] = rd("speed").decode().strip()
                rec["descriptors_hex"] = rd("descriptors").hex()
                hr = glob.glob(dev + "/*/*/hidraw/hidraw*") + glob.glob(dev + "/*/*:*/hidraw/hidraw*")
                rec["hidraw"] = sorted(set(os.path.basename(h) for h in hr))
                for h in rec["hidraw"]:
                    try:
                        rec["report_descriptor_hex"] = open("/sys/class/hidraw/%s/device/report_descriptor" % h, "rb").read().hex()
                    except OSError as e:
                        rec["report_descriptor_error"] = str(e)
                    try:
                        fd = os.open("/dev/" + h, os.O_RDONLY)
                        reps = []
                        for _ in range(20):
                            reps.append(os.read(fd, 64).hex())
                        os.close(fd)
                        rec["reports"] = reps
                    except OSError as e:
                        rec["reports_error"] = str(e)
    p.wait()
    rec["kernel"] = subprocess.run(["journalctl", "-k", "--since", since, "--no-pager"], capture_output=True, text=True).stdout[-20000:]
    open(os.path.join(out, "kernel.txt"), "w").write(rec["kernel"])
    json.dump(rec, open(os.path.join(out, "usbfs.json"), "w"), indent=1)
    print("found" if dev else "NOT FOUND", rec.get("speed"), rec.get("hidraw"))


if __name__ == "__main__":
    main()
