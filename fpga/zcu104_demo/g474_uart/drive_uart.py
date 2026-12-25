#!/usr/bin/env python3
# PC 쪽 UART 구동기: drand 최신 값을 기록하고, 형식마다 G474 에 'F<k>' 를 보내고 칩의 문자를 받은 뒤 'T' 로 G474 문자를 보내게 해 양쪽 결과를 uart.jsonl 에 쓰는 도구
"""usage: python3 drive_uart.py <out dir>

The G474 runs g474_uart.bin; wiring A; the board host is ssh xilinx@<private address> with bit
0eeefc8d loaded and ~/pe_spis holding pe_demo.py (and pehost), uart_board.py,
images_uart.json and uart_cases.json. Nothing else may read the VCP during the run. Writes
<out>/uart.jsonl: a first line with the latest drand round (two relays) and the start time,
then one line per format: {"format", "g474_rx": [[value, flags]], "g474_tx": n,
"chip": {report, ovr, late}}.
"""
import json, os, re, select, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
RXLINE = re.compile(r"UART RX (\d+):((?: [0-9a-f]{2}/\d+)*)")


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drive_uart"})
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
    cases = [c["name"] for c in json.load(open(os.path.join(here, "uart_cases.json")))["formats"]]
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "uart.jsonl"), "a")
    rec.write(json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
    vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 uart_board.py images_uart.json uart_cases.json"],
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
    for k, name in enumerate(cases):
        vcp_until("UART FMT %d" % k, 3.0, send="F%d" % k)
        board("CASE " + name, "LOADED " + name)
        rx = []
        for s in vcp_until("UART IDLE", 3.0):
            m = RXLINE.match(s)
            if m:
                rx = [[int(x.split("/")[0], 16), int(x.split("/")[1])] for x in m.group(2).split()]
        ntx = None
        for s in vcp_until("UART TX", 3.0, send="T"):
            if s.startswith("UART TX"):
                ntx = int(s.split()[2])
        chip = json.loads(board("READ " + name, "CHIP " + name).split(" ", 3)[3])
        rec.write(json.dumps({"format": name, "g474_rx": rx, "g474_tx": ntx, "chip": chip}) + "\n")
        rec.flush()
    board("END", "BOARD_END")


if __name__ == "__main__":
    main()
