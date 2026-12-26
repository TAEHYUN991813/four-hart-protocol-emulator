#!/usr/bin/env python3
# PC 쪽: VCP 로 G474 I2C2 대상 프로그램(g474_i2c_unit)을 설정하고 한 번 서비스시킨 뒤 그 세기 줄을 파일에 적는 스크립트(표 3a, 3b)
"""usage: python3 -B i2c_pc.py <vcp tty> <out file> <i2c|smb> <oa hex> <dmax_us> <seed hex> <max_ms> <quiet_ms>
Commands sent, one answer line each: istat, icfg <oa> <proto> <dmax_us> <seed>, iserve <max_ms> <quiet_ms>, istat, ioff.
Every answer line is appended to the out file as it came; the file ends with 'DONE i2c_pc ...'. No verdict."""
import sys
import time

import serial

tty, path, proto, oa, dmax, seed, max_ms, quiet_ms = sys.argv[1:9]
f = open(path, "a")


def note(s):
    f.write(s + "\n")
    f.flush()


def ask(s, cmd, tag, wait_s):
    """One command, the first line that starts with tag (or I_ERR / a fail) within wait_s seconds; None on time out."""
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < wait_s:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        note("ANS %.3f %s" % (time.time(), r))
        if r.startswith(tag) or r.startswith("I_ERR"):
            return r
    note("ANS %.3f NONE %s (after %.0f s)" % (time.time(), cmd, wait_s))
    return None


ok = 0
try:
    s = serial.Serial(tty, 115200, timeout=0.5)
    time.sleep(0.2)
    ok += ask(s, "istat", "I_STAT", 3) is not None
    ok += bool((ask(s, "icfg %s %s %s %s" % (oa, proto, dmax, seed), "I_CFG", 3) or "").startswith("I_CFG ok"))
    ok += bool((ask(s, "iserve %s %s" % (max_ms, quiet_ms), "I_SERVE", int(max_ms) / 1000.0 + 10) or "").startswith("I_SERVE ms="))
    ok += ask(s, "istat", "I_STAT", 3) is not None
    ok += ask(s, "ioff", "I_OFF", 3) is not None
    s.close()
except Exception as e:
    note("ERROR %r" % (e,))
note("DONE i2c_pc %s oa=%s dmax_us=%s seed=%s answers=%d/5" % (proto, oa, dmax, seed, ok))
f.close()
