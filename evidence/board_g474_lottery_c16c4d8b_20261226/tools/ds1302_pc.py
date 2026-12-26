#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_ds1302_unit, 공개 DS1302 드라이버)에 설정·레지스터 round·시계 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B ds1302_pc.py <vcp tty> <out> <seed hex> <rounds> <clock s>
Lines: G474 <answer to an unknown command> | CFG <answer> | REG <answer> | CLK <answer> | OFF <answer> | FAIL <why> | DONE ds1302 <answers>"""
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
                if l.startswith("D_") and not l.startswith("D_INIT"): return l
        return "D_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, seed, rounds, s = a[0], a[1], a[2], int(a[3]), int(a[4])
    f = open(out, "a"); w = lambda x: (f.write(x + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("hello"); w("G474 " + st)
        if st.startswith("D_ERR"):
            w("CFG " + u.cmd("dcfg"))
            x = u.cmd("dreg %s %d" % (seed, rounds), rounds * 0.01 + 3); w("REG " + x); n += x.startswith("D_REG rounds")
            x = u.cmd("dclk %d" % s, s + 6); w("CLK " + x); n += x.startswith("D_CLK s")
            w("OFF " + u.cmd("doff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE ds1302 %d" % n); return 0 if n == 2 else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
