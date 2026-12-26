#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_stk_unit)에 SeaTalk 1 설정과 받기(srecv) 또는 보내기(ssend) 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B stk_pc.py <vcp tty> <out> <brr> recv <ms> <n> <seed hex>
       python3 -B stk_pc.py <vcp tty> <out> <brr> send <n> <seed hex> <gap_us> <start delay s>
  brr: 144 MHz / bit rate (30000 for 4800). recv: the chip sends (board key with mode=send); send: the chip listens.
Lines: G474 <answer to a bad command> | CFG <answer> | RECV <answer> | SEND <answer> | OFF <answer> | FAIL <why> | DONE stk <answers>"""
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
                if l.startswith("S_") and not l.startswith("S_INIT"): return l
        return "S_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, brr, mode = a[0], a[1], int(a[2]), a[3]
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("hello"); w("G474 " + st)
        if st.startswith("S_ERR"):
            w("CFG " + u.cmd("st %d" % brr))
            if mode == "recv":
                ms, cnt, seed = int(a[4]), int(a[5]), a[6]
                x = u.cmd("srecv %d %d %s" % (ms, cnt, seed), ms / 1000 + 3); w("RECV " + x); n += x.startswith("S_RECV dg")
            else:
                cnt, seed, gap, delay = int(a[4]), a[5], int(a[6]), float(a[7])
                time.sleep(delay)
                x = u.cmd("ssend %d %s %d" % (cnt, seed, gap), cnt * (0.05 + gap / 1e6) + 3); w("SEND " + x); n += x.startswith("S_SEND dg")
            w("OFF " + u.cmd("soff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE stk %d" % n); return 0 if n else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
