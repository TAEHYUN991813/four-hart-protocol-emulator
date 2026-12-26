#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 콘솔 프로그램(g474_psx_unit)에 SPI 설정과 poll 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B psx_pc.py <vcp tty> <out> <n> <seed hex> <id hex> <card_every> <parts>
  parts xpoll commands of n accesses each, all with the same seed: the MOT pair of the last pad access is that of access n - 1
  (or of the last k below n that is not a memory card access).
Lines: G474 <answer> | CFG <answer> | POLL <p> <answer> | OFF <answer> | FAIL <why> | DONE psx <answers>"""
import sys, time


class Unit:
    """The G474 program over its VCP: one command a line, one answer line a command."""
    def __init__(self, tty):
        import serial
        self.s = serial.Serial(tty, 115200, timeout=0.2, write_timeout=3); time.sleep(0.2)

    def cmd(self, c, limit=3.0):
        self.s.reset_input_buffer(); self.s.write((c + "\n").encode()); end = time.time() + limit; buf = b""
        while time.time() < end:
            buf += self.s.read(self.s.in_waiting or 1)
            while b"\n" in buf:
                l, buf = buf.split(b"\n", 1); l = l.decode(errors="replace").strip()
                if l.startswith("X_") and not l.startswith("X_INIT"): return l
        return "X_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, n, seed, pid, card, parts = a[0], a[1], int(a[2]), a[3], a[4], int(a[5]), int(a[6])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); k = 0
    try:
        u = Unit(tty); st = u.cmd("hello"); w("G474 " + st)
        if st.startswith("X_ERR"):
            w("CFG " + u.cmd("xcfg"))
            for p in range(parts):
                x = u.cmd("xpoll %d %s %s %d" % (n, seed, pid, card), n * 0.0006 + 3); w("POLL %d %s" % (p, x)); k += x.startswith("X_POLL n=")
            w("OFF " + u.cmd("xoff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE psx %d" % k); return 0 if k == parts else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
