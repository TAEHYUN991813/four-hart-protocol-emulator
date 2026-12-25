#!/usr/bin/env python3
# PC 쪽 spi_master_gen 구동기: drand 최신 값을 기록하고, 모드마다 G474 에 'M<d>' 를 보낸 뒤 보드에서 칩을 돌리고 G474 의 프레임 줄을 모아 smg.jsonl 에 쓰는 도구
"""usage: python3 drive_smg.py <out dir>

The G474 runs g474_smg.bin; the board host is ssh xilinx@<private address> with bit 0eeefc8d
loaded and ~/pe_spis holding pe_demo.py (and pehost), smg_board.py, images_smg.json and
smg_cases.json. Nothing else may read the VCP during the run. Writes <out>/smg.jsonl: a first
line with the latest drand round (two relays) and the start time, then one line per case:
{"case", "mode", "chip": {reply, late}, "frames": [{mode, idle_fall, idle_rise, edges, rx}]}.
"""
import json, os, re, select, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
FRAME = re.compile(r"SMG FRAME (\d+) mode (\d+) idle_fall (\d) idle_rise (\d) edges (\d+) rx:((?: [0-9a-f]{2})*)")


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_smg"})
            out[base] = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        except (OSError, ValueError) as e:
            out[base] = {"error": str(e)}
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    cases = [(c["name"], c["mode"]) for c in json.load(open(os.path.join(here, "smg_cases.json")))["cases"]]
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "smg.jsonl"), "a")
    rec.write(json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 smg_board.py images_smg.json smg_cases.json"],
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

    def vcp_until(want, timeout, send=None):
        if send:
            os.write(vcp, send.encode())
        got, end = [], time.time() + timeout
        while time.time() < end:
            if b"\n" in buf[0]:
                l, buf[0] = buf[0].split(b"\n", 1)
                s = l.decode(errors="replace").strip()
                if s:
                    log.write("V " + s + "\n"); log.flush()
                    got.append(s)
                    if s.startswith(want):
                        return got
                continue
            r, _, _ = select.select([vcp], [], [], 0.1)
            if r:
                buf[0] += os.read(vcp, 4096)
        got.append("TIMEOUT " + want)
        return got

    board(None, "BOARD_READY")
    for name, mode in cases:
        vcp_until("SMG MODE %d" % mode, 3.0, send="M%d" % mode)
        chip = json.loads(board("CASE " + name, "CHIP " + name).split(" ", 3)[3])
        lines = vcp_until("SMG IDLE", 5.0)
        frames = []
        for s in lines:
            m = FRAME.match(s)
            if m:
                frames.append({"mode": int(m.group(2)), "idle_fall": int(m.group(3)), "idle_rise": int(m.group(4)),
                               "edges": int(m.group(5)), "rx": [int(x, 16) for x in m.group(6).split()]})
        rec.write(json.dumps({"case": name, "mode": mode, "chip": chip, "frames": frames,
                              "idle": any(s.startswith("SMG IDLE") for s in lines)}) + "\n")
        rec.flush()
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
