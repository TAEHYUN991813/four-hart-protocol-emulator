#!/usr/bin/env python3
# 찾기 시험 한 줄(TSV)을 돌리는 스크립트: moment = 마이크로컨트롤러가 ARM 코드의 읽는 때를 혼자 잼(칩은 멈춤), 나머지 = 칩이 OpenOCD 의 접속만 보고 스스로 찾음 (판정 없음)
"""usage: python3 -B find_run.py <serial port> <plan line, tab separated> <folder of the results> <openocd> <folder on the board> <shell on the board ...>

Plan columns: name, key in images_find.json, wire of SWCLK, clocks in kHz as asked for (comma), sweeps for each clock (moment) or searches in
all, 1 if the clock stays the first one whatever the list says (ctl_frozen), 0, seed (hex), limit in s.
The clock of search k is chosen by a hash of the seed, the row and k. The chip is told nothing: before a search it gets the same bytes every time.
Files: dap.log (every command of the probe; the number behind R holds the clocks of the command in bits 0 to 21 and in bits 22 to 31 the time of
the reply's fall, g474/find_main.c), moment.txt or found.txt, openocd.txt, board_answers.txt."""
import hashlib
import os
import socket
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../pc"))
sys.dont_write_bytecode = True
import dap_lists as L  # noqa: E402
from dap_bridge import Probe, serve  # noqa: E402
from find_bench import Board  # noqa: E402

STARTS = 12             # of OpenOCD for one search at most. Two are enough, unless OpenOCD gives up (after 0.5 s) before the end is found


def clock_of(seed, name, k, clocks):
    return clocks[hashlib.sha256(("%s %s %d" % (seed, name, k)).encode()).digest()[0] % len(clocks)]


def mark(part, khz, k=0):
    log.write("P %.6f %s %d %d\n" % (time.time(), part, khz, k))
    log.flush()


def sweep(khz, first, last, step, length):
    """TIM1 of the microcontroller pulls S1 low, one clock later each time; ARM's code reads: [(place, time of the fall, what ARM's code returned)]"""
    out = []
    while first <= last:
        n = min(160, (last - first) // step + 1)
        a = probe.command(struct.pack("<HBBH", first, step, n, length), b"DM")
        if not a or len(a[0]) != 3 * n:
            break
        out += [(first + i * step,) + struct.unpack("<HB", a[0][3 * i:3 * i + 3]) for i in range(n)]
        first += n * step
    return out


def moment(khz):
    mark("moment", khz)
    for c in L.start(khz, False):
        probe.command(c[0])
    period = 144000 // khz                                              # clocks of the microcontroller, as asked for; the real one is longer
    length, taken = 5 * period, []
    for d in range(17 * period, 0, -(period // 10)):                    # from late to early: no pulse falls into the request, where the probe drives S1
        a = sweep(khz, d, d, 1, length)
        if not a or a[0][2] == 0:
            break
        taken += [d] if a[0][2] in (1, 8) else []
    res.write("# kHz, sweep, end (0: ACK[0] is read, 1: ACK[1] is read), start of the pulse, clocks from the fall of SWCLK to the fall of S1, what SWD_Transfer returned\n")
    for k in range(count if taken else 0):
        for end, at in enumerate((taken[-1], taken[0])):
            for d, t, a in sweep(khz, at - 48, at + 48, 1, length):
                res.write("%d %d %d %d %d %d\n" % (khz, k, end, d, t, a))
    res.flush()


def ocd(khz, k):
    """one start of the unchanged OpenOCD, as in pc/dap_run.py"""
    data, back = L.words(seed, name, k), os.path.join(out, "back.bin")
    with open(os.path.join(out, "words.bin"), "wb") as f:
        f.write(data)
    if os.path.exists(back):
        os.remove(back)
    env = dict(os.environ, DAP_PORT=str(port), DAP_KHZ=str(khz), DAP_ID="0x%08x" % L.DPIDR, DAP_BACK=back, DAP_BIN=os.path.join(out, "words.bin"))
    mark("ocd", khz, k)
    t = time.time()
    try:
        r = subprocess.run([openocd, "-f", os.path.join(HERE, "../pc/swd.cfg"), "-f", os.path.join(HERE, "../pc/swd_row.tcl")], env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        rc, text = r.returncode, r.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as e:
        rc, text = "timeout", (e.stdout or b"").decode(errors="replace")
    got = open(back, "rb").read() if os.path.exists(back) else b""
    ocd_log.write("=== %d kHz connection %d, %.2f s, exit code %s, read back %s\n%s\n" % (khz, k, time.time() - t, rc, got.hex() or "-", text.strip()))
    ocd_log.flush()
    return rc == 0 and got == data


def find():
    res.write("# search, clock of the list, clock that was set, start of OpenOCD, right (1: connected and 64 bytes read back), "
              "then the chip's place, cycle, find, pending, early, late, delay, refused\n")
    for k in range(count):
        listed = clock_of(seed, name, k, clocks)
        khz = clocks[0] if frozen else listed
        board.ask("set 16 0,1,1,0,0,0,1,0")
        for start in range(STARTS):
            ok = ocd(khz, STARTS * k + start)
            got = bytes.fromhex(board.ask("get 16 8").split()[-1])
            res.write("%d %d %d %d %d %s\n" % (k, listed, khz, start, ok, " ".join(str(v) for v in got)))
            res.flush()
            if got[1] == 0:                                             # the chip has both ends
                break


if __name__ == "__main__":
    serial, line, out, openocd, folder, shell = sys.argv[1], sys.argv[2].split("\t"), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
    name, _, wire, clocks, count, frozen, _, seed, limit = line
    clocks, count, frozen = [int(c) for c in clocks.split(",")], int(count), frozen == "1"
    log, ocd_log = open(os.path.join(out, "dap.log"), "w"), open(os.path.join(out, "openocd.txt"), "w")
    probe = Probe(serial, log, float(os.environ.get("DAP_PATIENCE", 5)))
    board = Board(folder, shell, open(os.path.join(out, "board_answers.txt"), "w"))
    res, t0 = open(os.path.join(out, "moment.txt" if name.startswith("moment") else "found.txt"), "w"), time.time()
    probe.swclk(1 if wire == "S2" else 0)
    probe.command(b"\x01", b"DT")
    try:
        if name.startswith("moment"):
            for khz in clocks:
                moment(khz)
        else:
            srv = socket.socket()
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            port = srv.getsockname()[1]
            threading.Thread(target=serve, args=(probe, srv, log), daemon=True).start()
            find()
    finally:
        probe.command(b"\x03")                                          # DAP_Disconnect, then the pins of the timers as they were
        probe.command(b"\x00", b"DT")
        mark("end", 0)
        board.close()
    for f in ("words.bin", "back.bin"):
        if os.path.exists(os.path.join(out, f)):
            os.remove(os.path.join(out, f))
    print("ROW_RAN %s in %.1f s, %d commands, %d broken frames" % (name, time.time() - t0, probe.n, probe.errors))
