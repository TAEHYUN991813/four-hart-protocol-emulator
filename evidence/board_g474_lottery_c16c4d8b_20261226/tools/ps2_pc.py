#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 PS/2 host 프로그램(g474_ps2_unit)에 설정과 받기(prx) 또는 명령 보내기(ptx)를 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B ps2_pc.py <vcp tty> <out> rx <ms> <n> <seed hex>
       python3 -B ps2_pc.py <vcp tty> <out> tx <n> <seed hex> <badpar_every> <gap_us> <start delay s>
       python3 -B ps2_pc.py <vcp tty> <out> inh <n> <k> <seed hex>   (board key with mode=rx: the frames inhibited at edge k)
Lines: G474 <answer to an unknown command> | CFG <answer> | RX <answer> | TX <answer> | INH <answer> | OFF <answer> | FAIL <why> | DONE ps2 <answers>"""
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
                if l.startswith("P_") and not l.startswith("P_INIT"): return l
        return "P_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, mode = a[0], a[1], a[2]
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("hello"); w("G474 " + st)
        if st.startswith("P_ERR"):
            w("CFG " + u.cmd("ps"))
            if mode == "rx":
                ms, cnt, seed = int(a[3]), int(a[4]), a[5]
                x = u.cmd("prx %d %d %s" % (ms, cnt, seed), ms / 1000 + 3); w("RX " + x); n += x.startswith("P_RX frames")
            elif mode == "inh":
                cnt, k, seed = int(a[3]), int(a[4]), a[5]
                x = u.cmd("pinh %d %d %s" % (cnt, k, seed), cnt * 0.004 + 13); w("INH " + x); n += x.startswith("P_INH n=")
            else:
                cnt, seed, bad, gap, delay = int(a[3]), a[4], int(a[5]), int(a[6]), float(a[7])
                time.sleep(delay)
                x = u.cmd("ptx %d %s %d %d" % (cnt, seed, bad, gap), cnt * (0.025 + gap / 1e6) + 3); w("TX " + x); n += x.startswith("P_TX cmds")
            w("OFF " + u.cmd("poff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE ps2 %d" % n); return 0 if n else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
