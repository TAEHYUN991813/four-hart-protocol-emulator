#!/usr/bin/env python3
# JTAG 찾기 시험 한 줄(TSV)을 돌리는 스크립트: map = 자리를 손으로 정해 가며 ARM 코드가 검사 스캔을 바로 읽는지 봄, find 가 든 줄 = OpenOCD 를 거듭 시작해 칩이 스스로 찾게 함, 그 뒤 본 시험의 스크립트를 그대로 부름
"""usage: python3 -B jfind_run.py <serial port> <plan line, tab separated> <folder of the results> <openocd> <folder on the board> <shell on the board ...>

Plan columns as in pc/dap_run.py: name, key in images_jfind.json, -, clocks in kHz as asked for (comma), OpenOCD connections (map: tests of each
place), scans of the list, USER exchanges, seed (hex), limit in s.
Each line begins with the program loaded and started afresh. Lines whose program searches: OpenOCD is started until the chip has ended its search
(find.log, find_openocd.txt, found.txt). The chip is told nothing. Then pc/dap_run.py, unchanged, makes the connections and scans that are judged
(dap.log, openocd.txt, board_answers.txt)."""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../pc"))
sys.path.insert(0, os.path.join(HERE, "../search"))
sys.dont_write_bytecode = True
import dap_lists as L  # noqa: E402
from dap_bridge import Probe, serve  # noqa: E402
from find_bench import Board  # noqa: E402

STARTS = 70             # of OpenOCD for one search at most
WORDS = "get 16 10"     # J_FIND, J_K, J_P, J_SEL, J_M, J_ST, J_LATE, J_EARLY, J_RL, J_RT of the chip
RESET = bytes.fromhex("1208ff")                                                   # these four are what OpenOCD sends at its start, the data scan shorter
DATA = bytes.fromhex("14094100010001009f00000000c1000140410041000100")            # the IDCODE
CHECK = bytes.fromhex("140d410041000100410041000100010085ffc1ff01ff410041000100")


def mark(part, khz, k=0):
    log.write("P %.6f %s %d %d\n" % (time.time(), part, khz, k))
    log.flush()


def chip():
    return list(bytes.fromhex(board.ask(WORDS).split()[-1]))


def by_hand(khz):
    """every place the program can try, from the earliest to the latest: how often ARM's code reads the check scan right"""
    mark("map", khz)
    for c in L.start(khz, True):
        probe.command(c[0])
    probe.command(RESET)
    rl, rt = chip()[8:10]
    low, last = (7 - rl) % 256, (255 - rl - rt) % 256                             # the chip's own rule: CL and CP in make_jfind.py
    for p in range(1, last + 1):
        sel = 1 if p == 1 else 2 if p < low else 3
        board.ask("set 17 %d,%d" % (p, sel))
        board.ask("set 18 %d,0" % (p - sel + 1))
        got = []
        for _ in range(count):
            probe.command(RESET)
            probe.command(DATA)
            probe.command(RESET)
            a = probe.command(CHECK)
            got.append(a[0][2:].hex() if a else "-")
        res.write("%d %d %d %d %d %d %s\n" % (khz, p, sel, p - sel + 1, rl, rt, " ".join(got)))
        res.flush()


def ocd(khz, k):
    """one start of the unchanged OpenOCD with the files of the main test: IDCODE and BYPASS, no USER exchange"""
    env = dict(os.environ, DAP_PORT=str(port), DAP_KHZ=str(khz), DAP_ID="0x%08x" % L.IDCODE, DAP_USER="", DAP_LONG=L.words(seed, name + " find", k)[:8].hex()[1:])
    mark("find", khz, k)
    t = time.time()
    try:
        r = subprocess.run([openocd, "-f", os.path.join(HERE, "../pc/jtag.cfg"), "-f", os.path.join(HERE, "../pc/jtag_row.tcl")], env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        rc, text = r.returncode, r.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as e:
        rc, text = "timeout", (e.stdout or b"").decode(errors="replace")
    ocd_log.write("=== %d kHz start %d, %.2f s, exit code %s\n%s\n" % (khz, k, time.time() - t, rc, text.strip()))
    ocd_log.flush()
    return "Error" not in text and "IDCODE %08x" % L.IDCODE in text


def find(khz):
    res.write("# start of OpenOCD, right (1: no complaint and the right IDCODE), then J_FIND, J_K, J_P, J_SEL, J_M, J_ST, J_LATE, J_EARLY, J_RL, J_RT after it\n")
    for k in range(STARTS):
        ok = ocd(khz, k)
        got = chip()
        res.write("%d %d %s\n" % (k, ok, " ".join(map(str, got))))
        res.flush()
        if got[0] == 0:                                                           # the chip has both ends, or has given up
            break


if __name__ == "__main__":
    serial, line, out, openocd, folder, shell = sys.argv[1], sys.argv[2].split("\t"), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
    name, key, _, clocks, count, amount, exchanges, seed, limit = line
    clocks, count, t0 = [int(c) for c in clocks.split(",")], int(count), time.time()
    images = json.load(open(os.environ.get("IMAGES", os.path.join(HERE, "images_jfind.json"))))
    searches = images[key]["frame"]["16"][0] == 1
    board = Board(folder, shell, open(os.path.join(out, "find_answers.txt"), "w"))
    board.n = 10000 + int(time.time() * 10) % 10 ** 8                             # pc/dap_run.py counts its requests from 1
    if board.ask("load " + key) != "loaded " + key:
        sys.exit("ROW_STOP the program %s was not loaded" % key)
    if name.startswith("map") or searches:
        log, ocd_log = open(os.path.join(out, "find.log"), "w"), open(os.path.join(out, "find_openocd.txt"), "w")
        probe = Probe(serial, log, float(os.environ.get("DAP_PATIENCE", 5)))
        res = open(os.path.join(out, "map.txt" if name.startswith("map") else "found.txt"), "w")
        probe.swclk(0)
        if searches:
            srv = socket.socket()
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            port = srv.getsockname()[1]
            threading.Thread(target=serve, args=(probe, srv, log), daemon=True).start()
            find(clocks[0])
        else:
            for khz in clocks:
                by_hand(khz)
        probe.command(b"\x03")
        mark("end", 0)
        print("SEARCH_RAN %s in %.1f s, %d commands, %d broken frames" % (name, time.time() - t0, probe.n, probe.errors))
    board.close()
    if not name.startswith("map"):
        sys.stdout.flush()
        os.execv(sys.executable, [sys.executable, "-B", os.path.join(HERE, "../pc/dap_run.py")] + sys.argv[1:])
