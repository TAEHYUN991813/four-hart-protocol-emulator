#!/usr/bin/env python3
# PC 쪽: VCP 로 진단용 G474 프로그램(g474_spic_diag_unit)에 SPI 장치 역할을 한 번 시키고 세기 줄과 끝의 진단 기록(Y_DIAG)을 파일에 적는 스크립트(판정 없음)
"""usage: python3 -B spic_diag_pc.py <vcp tty> <out file> <mode 0..3> <n> <seed hex> <max_ms> <quiet_ms>
Copy of spic_pc.py with one more command before yoff: ydiag (its answer, one long line, is read until its end).
Commands sent, one answer line each: ystat, yserve <mode> <n> <seed> <max_ms> <quiet_ms> 1 (MISO on), ystat, ydiag, yoff.
Every answer line is appended to the out file as it came; the file ends with 'DONE spic_pc ...'. No verdict."""
import sys
import time

import serial

tty, path, mode, n, seed, max_ms, quiet_ms = sys.argv[1:8]
f = open(path, "a")


def note(s):
    f.write(s + "\n")
    f.flush()


def ask(s, cmd, tag, wait_s):
    """One command, the first line that starts with tag (or Y_ERR) within wait_s seconds; None on time out."""
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < wait_s:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        note("ANS %.3f %s" % (time.time(), r))
        if r.startswith(tag) or r.startswith("Y_ERR"):
            return r
    note("ANS %.3f NONE %s (after %.0f s)" % (time.time(), cmd, wait_s))
    return None


def ask_long(s, cmd, tag, wait_s):
    """Like ask, for an answer line that takes seconds to come (about 25 kB at 115200 baud): bytes are collected until LF."""
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t, buf = time.time(), b""
    while time.time() - t < wait_s:
        buf += s.read(max(1, s.in_waiting))
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            r = line.decode(errors="replace").strip()
            if not r:
                continue
            note("ANS %.3f %s" % (time.time(), r))
            if r.startswith(tag) or r.startswith("Y_ERR"):
                return r
    note("ANS %.3f NONE %s (after %.0f s, %d bytes without end)" % (time.time(), cmd, wait_s, len(buf)))
    return None


ok = 0
try:
    s = serial.Serial(tty, 115200, timeout=0.5)
    time.sleep(0.2)
    ok += ask(s, "ystat", "Y_STAT", 3) is not None
    ok += bool((ask(s, "yserve %s %s %s %s %s 1" % (mode, n, seed, max_ms, quiet_ms), "Y_SERVE", int(max_ms) / 1000.0 + 10) or "").startswith("Y_SERVE ms="))
    ok += ask(s, "ystat", "Y_STAT", 3) is not None
    ok += ask_long(s, "ydiag", "Y_DIAG", 30) is not None
    ok += ask(s, "yoff", "Y_OFF", 3) is not None
    s.close()
except Exception as e:
    note("ERROR %r" % (e,))
note("DONE spic_diag_pc mode=%s n=%s seed=%s answers=%d/5" % (mode, n, seed, ok))
f.close()
