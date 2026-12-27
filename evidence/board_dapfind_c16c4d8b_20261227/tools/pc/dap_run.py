#!/usr/bin/env python3
# 시험 한 줄(TSV)을 PC 에서 돌리는 스크립트: OpenOCD 를 클록마다 여러 번 붙이고, ARM 코드에 DAP 명령 목록을 보내고, 보드에 칩 메모리를 물어보며 원본 기록만 남김(판정 없음)
"""usage: python3 -B dap_run.py <serial port> <plan line, tab separated> <folder of the results> <openocd> <folder on the board> <command that runs a shell line on the board ...>

Plan columns: name, key in images_dap.json, wire of SWCLK (S0, S2, or - for JTAG), clocks in kHz as asked for (comma), OpenOCD connections
for each clock, transfers or scans of the list for each clock, USER exchanges for each clock (JTAG), seed (hex), limit in s.
Files: dap.log (dap_bridge.py: every command and answer; lines "P <time> <part> <kHz> <number>" tell what the next ones belong to),
openocd.txt (what OpenOCD printed, its exit code, the 64 bytes it read back), board_answers.txt (what the board said)."""
import os
import shlex
import socket
import subprocess
import sys
import threading
import time

import dap_lists as L
from dap_bridge import Probe, serve

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = ("cd %s && while read -r n c; do echo \"$n $c\" > DAP_CMD.new && mv -f DAP_CMD.new DAP_CMD; i=0; "
        "while ! grep -q \"^$n \" DAP_ACK 2>/dev/null; do sleep 0.02; i=$((i+1)); [ $i -lt 250 ] || break; done; "
        "grep \"^$n \" DAP_ACK 2>/dev/null || echo \"$n none\"; done")


class Board:
    """Requests to board/dap_board.py through files in its folder, over one shell that stays open."""

    def __init__(self, folder, shell, log):
        self.p = subprocess.Popen(shell + [LOOP % shlex.quote(folder)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True, bufsize=1)
        self.n, self.log = 0, log

    def ask(self, text):
        self.n += 1
        self.p.stdin.write("%d %s\n" % (self.n, text))
        a = self.p.stdout.readline().strip()
        self.log.write("%.3f %s -> %s\n" % (time.time(), text, a))
        self.log.flush()
        return a.partition(" ")[2]

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def mark(part, khz, k=0):
    log.write("P %.6f %s %d %d\n" % (time.time(), part, khz, k))
    log.flush()


def commands(l):
    for c in l:
        probe.command(c[0])


def ocd(khz, k, extra):
    back = os.path.join(out, "back.bin")
    if os.path.exists(back):
        os.remove(back)
    env = dict(os.environ, DAP_PORT=str(port), DAP_KHZ=str(khz), DAP_ID="0x%08x" % (L.IDCODE if jtag else L.DPIDR), DAP_BACK=back, **extra)
    cfg = "jtag" if jtag else "swd"
    mark("ocd", khz, k)
    t = time.time()
    try:
        r = subprocess.run([openocd, "-f", os.path.join(HERE, cfg + ".cfg"), "-f", os.path.join(HERE, cfg + "_row.tcl")], env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        rc, text = r.returncode, r.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as e:
        rc, text = "timeout", (e.stdout or b"").decode(errors="replace")
    got = open(back, "rb").read().hex() if os.path.exists(back) else "-"
    ocd_log.write("=== %d kHz connection %d, %.2f s, exit code %s, read back %s\n%s\n" % (khz, k, time.time() - t, rc, got, text.strip()))
    ocd_log.flush()


serial, line, out, openocd, folder, shell = sys.argv[1], sys.argv[2].split("\t"), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
name, key, wire, clocks, connects, amount, exchanges, seed, limit = line
jtag, clocks, connects, amount, exchanges = wire == "-", [int(c) for c in clocks.split(",")], int(connects), int(amount), int(exchanges)
log, ocd_log = open(os.path.join(out, "dap.log"), "w"), open(os.path.join(out, "openocd.txt"), "w")
probe = Probe(serial, log, float(os.environ.get("DAP_PATIENCE", 5)))      # s; the simulation is slower than real time and sets more
board = Board(folder, shell, open(os.path.join(out, "board_answers.txt"), "w"))
srv = socket.socket()
srv.bind(("127.0.0.1", 0))
srv.listen(1)
port = srv.getsockname()[1]
threading.Thread(target=serve, args=(probe, srv, log), daemon=True).start()
probe.swclk(1 if wire == "S2" else 0)
t0, last = time.time(), 0                    # last: what uo[7:2] shows, 0 after the start of the chip
for khz in clocks:
    part = "%s %d" % (name, khz)
    if jtag:
        uo, ui = L.user(seed, part + " ocd", 2 * connects, last)
        last = uo[-1] if uo else last
        board.ask("gpi %d" % ui[0])
        board.ask("arm " + ",".join(map(str, ui[1:])))
    for k in range(connects):
        data = L.words(seed, part, k)
        with open(os.path.join(out, "words.bin"), "wb") as f:
            f.write(data)
        if jtag:
            ocd(khz, k, {"DAP_USER": " ".join("0x%02x" % v for v in uo[2 * k:2 * k + 2]), "DAP_LONG": data[:8].hex()[1:]})
        else:
            ocd(khz, k, {"DAP_BIN": os.path.join(out, "words.bin")})
            board.ask("state")
    if amount:
        gpi = L.rng(seed, part, "gpi").randrange(16)
        if jtag:
            board.ask("arm")
            board.ask("gpi %d" % gpi)
        mark("list", khz)
        commands(L.start(khz, jtag))
        if jtag:
            l, last, _, _ = L.jtag(seed, part, amount, gpi)
            commands(l)
            board.ask("uo")
        else:
            board.ask("state")
            commands(L.swd(seed, part, amount)[0])
            board.ask("state")
    if exchanges:
        uo, ui = L.user(seed, part + " list", exchanges, last)
        last = uo[-1]
        board.ask("gpi %d" % ui[0])
        t = L.Tap(0)
        t.reset()
        t.scan(True, 4, 2)
        mark("user", khz)
        commands(L.start(khz, jtag))
        commands(L.sequences(t.p))
        board.ask("arm " + ",".join(map(str, ui[1:])))
        for v in uo:
            t.p = []
            t.scan(False, 8, v)
            c, first = L.sequences(t.p)[0][0], None
            for _ in range(60):
                a = probe.command(c)
                g = a and a[0][2] & 15
                if first is None:
                    first = g
                elif g != first:
                    break
                time.sleep(0.003)
        board.ask("uo")
    if amount or exchanges:
        probe.command(b"\x03")
mark("end", 0)
board.close()
for f in ("words.bin", "back.bin"):
    if os.path.exists(os.path.join(out, f)):
        os.remove(os.path.join(out, f))
log.flush()
print("ROW_RAN %s in %.1f s, %d commands, %d broken frames" % (name, time.time() - t0, probe.n, probe.errors))
