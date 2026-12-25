#!/usr/bin/env python3
# PC 쪽 ABZ 구동기: drand 최신 값을 기록하고, ZCU104 의 abz_board.py 에 이동을 하나씩 시키며 G474 VCP 로 TIM3, TIM2 값을 읽어 abz.jsonl 에 쓰는 도구
"""usage: python3 drive_abz.py <out dir>

The G474 runs g474_abz.bin; the board host is ssh xilinx@<private address> with bit 0eeefc8d
loaded and ~/pe_spis holding pe_demo.py (and pehost), abz_board.py, abz_seq.py,
abz_moves.json and images_abz.json. Nothing else may read the VCP during the run.
Writes <out>/abz.jsonl: a first line with the latest drand round (two relays) and the start
time, then one line per move: {"move", "tim3", "z", "chip"}; <out>/drive.log has every line.
"""
import json, os, select, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_abz"})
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
    rec = open(os.path.join(out, "abz.jsonl"), "a")
    moves = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "abz_moves.json")))["moves"]
    rec.write(json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 abz_board.py images_abz.json"],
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

    def g474(cmd, want, timeout=3.0):
        os.write(vcp, cmd.encode())
        end = time.time() + timeout
        while time.time() < end:
            if b"\n" in buf[0]:
                l, buf[0] = buf[0].split(b"\n", 1)
                s = l.decode(errors="replace").strip()
                if s:
                    log.write("V " + s + "\n"); log.flush()
                    if s.startswith(want):
                        return s
                continue
            r, _, _ = select.select([vcp], [], [], 0.1)
            if r:
                buf[0] += os.read(vcp, 4096)
        sys.exit("no '%s' from the G474" % want)

    board(None, "BOARD_READY")
    board("START", "STARTED")
    time.sleep(0.2)
    g474("Z", "ABZ ZERO")
    for k in range(len(moves)):
        c = json.loads(board("MOVE %d" % k, "CHIP %d " % k).split(" ", 3)[3])
        s = g474("C", "ABZ CNT").split()
        rec.write(json.dumps({"move": k, "tim3": int(s[2]), "z": int(s[4]), "chip": c}) + "\n"); rec.flush()
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
