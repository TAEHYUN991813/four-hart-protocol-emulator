#!/usr/bin/env python3
# PC 쪽 SPI 장치 흉내 묶음 구동기: drand 최신 값을 기록하고, ZCU104 의 spidev_board.py 로 장치 이미지를 적재한 뒤 G474 VCP 명령으로 순서를 돌려 응답 줄을 spidev.log 에 모으는 도구
"""usage: python3 drive_spidev.py <out dir> [w25q fram sd]

The G474 runs g474_spidev.bin; the board host is ssh xilinx@<private address> with bit 0eeefc8d
loaded and ~/pe_spis holding pe_demo.py (and pehost), spidev_board.py and images_spidev.json.
Nothing else may read the VCP during the run. Writes <out>/spidev.log: a first line
'DRAND {...}' with the latest drand round from two relays and the start time, then every
'SPIDEV ...' line the G474 printed, in order.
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
    devs = sys.argv[2:] or ["w25q", "fram", "sd"]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "spidev.log"), "a")
    rec.write("DRAND " + json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 spidev_board.py images_spidev.json"],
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
    for dev in devs:
        board("LOAD " + dev, "READY " + dev)
        time.sleep(0.1)
        for line in g474_run(letter[dev], dev):
            rec.write(line + "\n")
        rec.flush()
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
