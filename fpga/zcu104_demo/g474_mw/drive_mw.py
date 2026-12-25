#!/usr/bin/env python3
# PC 쪽 Microwire 구동기: drand 최신 값을 기록하고, ZCU104 의 spidev_board.py 로 eeprom93 이미지를 적재한 뒤 G474 VCP 'm' 으로 명령 순서를 돌려 MW 줄을 mw.log 에 모으는 도구
"""usage: python3 drive_mw.py <out dir>

The G474 runs g474_mw.bin; the board host is ssh xilinx@<private address> with bit 0eeefc8d loaded
and ~/pe_spis holding pe_demo.py (and pehost), spidev_board.py (of ../g474_spidev, unchanged)
and images_mw.json. Nothing else may read the VCP during the run. Writes <out>/mw.log: a first
line 'DRAND {...}' with the latest drand round from two relays and the start time, then every
'MW ...' line the G474 printed, in order.
"""
import json, os, select, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_mw"})
            out[base] = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        except (OSError, ValueError) as e:
            out[base] = {"error": str(e)}
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "mw.log"), "a")
    rec.write("DRAND " + json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 spidev_board.py images_mw.json"],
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
        """Send one command letter; return the MW lines up to 'MW END'."""
        os.write(vcp, cmd.encode())
        got, end = [], time.time() + timeout
        while time.time() < end:
            if b"\n" in buf[0]:
                l, buf[0] = buf[0].split(b"\n", 1)
                s = l.decode(errors="replace").strip()
                if s:
                    log.write("V " + s + "\n"); log.flush()
                    if s.startswith("MW "):
                        got.append(s)
                        if s == "MW END":
                            return got
                continue
            r, _, _ = select.select([vcp], [], [], 0.1)
            if r:
                buf[0] += os.read(vcp, 4096)
        got.append("MW TIMEOUT")
        return got

    board(None, "BOARD_READY")
    board("LOAD eeprom93", "READY eeprom93")
    time.sleep(0.1)
    for line in g474_run("m", "eeprom93"):
        rec.write(line + "\n")
    rec.flush()
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
