#!/usr/bin/env python3
# PC 쪽: VCP 로 G474 SAI1 I2S controller 프로그램(g474_i2s_unit)에 한 번 송신을 시키고 그 세기 줄을 파일에 적는 스크립트(판정 없음)
"""usage: python3 -B i2s_pc.py <vcp tty> <out file> <fmt 0..4> <seed hex> <max_ms> <fspol 0|1>
Commands sent, one answer line each: wstat, wserve <fmt> <seed> <max_ms> <fspol>, wstat, woff.
Every answer line is appended to the out file as it came; the file ends with 'DONE i2s_pc ...'. No verdict."""
import sys
import time

import serial

tty, path, fmt, seed, max_ms, fspol = sys.argv[1:7]
f = open(path, "a")


def note(s):
    f.write(s + "\n")
    f.flush()


def ask(s, cmd, tag, wait_s):
    """One command, the first line that starts with tag (or W_ERR) within wait_s seconds; None on time out."""
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < wait_s:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        note("ANS %.3f %s" % (time.time(), r))
        if r.startswith(tag) or r.startswith("W_ERR"):
            return r
    note("ANS %.3f NONE %s (after %.0f s)" % (time.time(), cmd, wait_s))
    return None


ok = 0
try:
    s = serial.Serial(tty, 115200, timeout=0.5)
    time.sleep(0.2)
    ok += ask(s, "wstat", "W_STAT", 3) is not None
    ok += bool((ask(s, "wserve %s %s %s %s" % (fmt, seed, max_ms, fspol), "W_SERVE", int(max_ms) / 1000.0 + 10) or "").startswith("W_SERVE ms="))
    ok += ask(s, "wstat", "W_STAT", 3) is not None
    ok += ask(s, "woff", "W_OFF", 3) is not None
    s.close()
except Exception as e:
    note("ERROR %r" % (e,))
note("DONE i2s_pc fmt=%s seed=%s max_ms=%s fspol=%s answers=%d/4" % (fmt, seed, max_ms, fspol, ok))
f.close()
