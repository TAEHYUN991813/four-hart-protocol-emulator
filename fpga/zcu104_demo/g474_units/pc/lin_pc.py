#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_lin_unit)에 LIN 설정과 frame 마다 header(+응답) 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B lin_pc.py <vcp tty> <out> <brr> <seed hex> <rounds>
  brr: 144 MHz / baud (7500 for 19200, 15000 for 9600). seed: the SEED of images_lin.json.
  Each round goes through the frame table of make_images_lin.py in order: a frame the chip publishes is
  'lrecv <fid> <n> <classic for the G474>'; a frame the chip subscribes is 'lsend <fid> <n> <classic> <seed + 0x100 * round + 0x10 + entry>'.
Lines: G474 <lstat answer> | CFG <answer> | RECV <round> <answer> | SEND <round> <seed> <answer> | OFF <answer> | FAIL <why>
  | DONE lin <frames answered with L_RECV/L_SEND>"""
import sys, time
import serial
# fid, chip publishes, classic for the G474, n, entry (make_images_lin.py TABLE)
FRAMES = [(0x10, 1, 0, 4, 0), (0x3D, 1, 1, 8, 1), (0x20, 1, 0, 8, 2), (0x11, 0, 0, 4, 3), (0x3C, 0, 1, 8, 4), (0x21, 0, 0, 2, 5), (0x12, 1, 0, 4, 6)]
class Unit:
    """The G474 program over its VCP: one command a line, one answer line a command."""
    def __init__(self, tty):
        self.s = serial.Serial(tty, 115200, timeout=0.2, write_timeout=3); time.sleep(0.2)
    def cmd(self, c, limit=3.0):
        self.s.reset_input_buffer(); self.s.write((c + "\n").encode()); end = time.time() + limit; buf = b""
        while time.time() < end:
            buf += self.s.read(self.s.in_waiting or 1)
            while b"\n" in buf:
                l, buf = buf.split(b"\n", 1); l = l.decode(errors="replace").strip()
                if l.startswith("L_") and not l.startswith("L_INIT"): return l      # skip an empty line or a late banner
        return "L_DEAD no answer to '%s' in %.0f s" % (c, limit)
def main(a):
    tty, out, brr, seed, rounds = a[0], a[1], int(a[2]), int(a[3], 16), int(a[4])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("lstat"); w("G474 " + st)
        if st.startswith("L_STAT"):
            w("CFG " + u.cmd("lin %d" % brr))
            for r in range(rounds):
                for fid, pub, cls, nb, k in FRAMES:
                    if pub:
                        x = u.cmd("lrecv %x %d %d" % (fid, nb, cls)); w("RECV %d %s" % (r, x)); n += x.startswith("L_RECV fid")
                    else:
                        s = seed + 0x100 * r + 0x10 + k
                        x = u.cmd("lsend %x %d %d %x" % (fid, nb, cls, s)); w("SEND %d %08x %s" % (r, s, x)); n += x.startswith("L_SEND fid")
                    time.sleep(0.02)
            w("OFF " + u.cmd("loff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE lin %d" % n); return 0 if n else 3
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
