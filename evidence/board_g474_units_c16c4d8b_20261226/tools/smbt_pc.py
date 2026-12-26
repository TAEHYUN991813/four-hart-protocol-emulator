#!/usr/bin/env python3
# PC 쪽: VCP 로 G474 I2C2 SMBus host 프로그램(g474_smbt_unit)에 설정, 세션, 틀린 PEC 대조를 시키고 답을 파일에 적는 스크립트(판정 없음)
"""usage: python3 -B smbt_pc.py <vcp tty> <out file> <100|400> <addr hex> <seed hex> <rounds> [bad seed hex | -]
Commands, one answer line each: bstat, bcfg <khz> <addr>, bsess <seed> <rounds>, bbad <bad seed> (unless '-'), bstat, boff.
Ends with 'DONE smbt_pc ... answers=<k>/<m>'. No verdict."""
import sys
import time

import serial

tty, path, khz, addr, seed, rounds = sys.argv[1:7]
bad = sys.argv[7] if len(sys.argv) > 7 else "0bad0bad"
f = open(path, "a")


def note(s):
    f.write(s + "\n")
    f.flush()


def ask(s, cmd, tag, wait_s=3):
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < wait_s:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        note("ANS %.3f %s" % (time.time(), r))
        if r.startswith(tag) or r.startswith("B_ERR"):
            return r
    note("ANS %.3f NONE %s (after %.0f s)" % (time.time(), cmd, wait_s))
    return None


ok, want = 0, 5 + (bad != "-")
try:
    s = serial.Serial(tty, 115200, timeout=0.5)
    time.sleep(0.2)
    ok += ask(s, "bstat", "B_STAT") is not None
    ok += bool((ask(s, "bcfg %s %s" % (khz, addr), "B_CFG") or "").startswith("B_CFG ok"))
    ok += bool((ask(s, "bsess %s %s" % (seed, rounds), "B_SESS", 5 + int(rounds) * 0.05) or "").startswith("B_SESS rounds="))
    if bad != "-":
        ok += bool((ask(s, "bbad %s" % bad, "B_BAD", 5) or "").startswith("B_BAD ww_st="))
    ok += ask(s, "bstat", "B_STAT") is not None
    ok += ask(s, "boff", "B_OFF") is not None
    s.close()
except Exception as e:
    note("ERROR %r" % (e,))
note("DONE smbt_pc khz=%s addr=%s seed=%s rounds=%s bad=%s answers=%d/%d" % (khz, addr, seed, rounds, bad, ok, want))
f.close()
