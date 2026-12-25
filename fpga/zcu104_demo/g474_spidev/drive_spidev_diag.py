#!/usr/bin/env python3
# SPI 장치 흉내 1차 DIFFERS 진단 PC 구동기: 보드가 칩 핀 P0~P3 를 capture 하는 동안 G474 가 장치 순서를 한 번 돌리고, capture 와 STATUS 를 받아 저장하는 도구
"""usage: python3 drive_spidev_diag.py <out dir> <w25q|fram|sd>

Diagnosis of the first board run (SPIDEV_JUDGE DIFFERS, MISO all FFh): the board arms a deep
capture of the chip's own pins P0..P3 (MOSI, MISO, SCK, CS as the chip sees them) at the
first CS fall, the G474 runs the device's steps once, and the board prints the capture,
STATUS and STATUS2. Writes <out>/diag_<dev>.json and <out>/drive.log. Needs
spidev_diag_board.py and images_spidev.json in ~/pe_spis.
"""
import json, os, select, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_spidev"})
            out[base] = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        except (OSError, ValueError) as e:
            out[base] = {"error": str(e)}
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    devs = sys.argv[2:3]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "diag_%s.txt" % devs[0]), "a")
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 spidev_diag_board.py images_spidev.json " + devs[0]],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    buf = [b""]

    def board(cmd, want):
        if cmd:
            p.stdin.write(cmd + "\n"); p.stdin.flush()
        while True:
            l = p.stdout.readline()
            if not l:
                sys.exit("board script ended")
            log.write("B " + l); log.flush()
            if want in l:
                return l

    def g474_run(cmd, dev, timeout=60.0):
        """Send one command letter; return the SPIDEV lines up to 'SPIDEV <dev> END'."""
        os.write(vcp, cmd.encode())
        got, end = [], time.time() + timeout
        while time.time() < end:
            if b"\n" in buf[0]:
                l, buf[0] = buf[0].split(b"\n", 1)
                s = l.decode(errors="replace").strip()
                if s:
                    log.write("V " + s + "\n"); log.flush()
                    if s.startswith("SPIDEV "):
                        got.append(s)
                        if s == "SPIDEV %s END" % dev:
                            return got
                continue
            r, _, _ = select.select([vcp], [], [], 0.1)
            if r:
                buf[0] += os.read(vcp, 4096)
        got.append("SPIDEV %s TIMEOUT" % dev)
        return got

    board(None, "BOARD_READY")
    letter = {"w25q": "w", "fram": "f", "sd": "s"}
    dev = devs[0]
    board("ARM", "ARMED")
    time.sleep(0.1)
    for line in g474_run(letter[dev], dev):
        rec.write(line + "\n")
    d = board("READ", "DIAG ")
    rec.write(d)
    rec.flush()
    json.dump(json.loads(d.split("DIAG ", 1)[1]), open(os.path.join(out, "diag_%s.json" % dev), "w"))
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
