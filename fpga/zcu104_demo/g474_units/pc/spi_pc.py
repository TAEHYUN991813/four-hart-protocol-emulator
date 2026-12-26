#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_spi_unit)에 SPI1 설정, CRC8·CRC16 읽기·쓰기, 틀린 CRC 영역 읽기 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B spi_pc.py <vcp tty> <out> <mode 0..3> <br 0..7> <seed hex> [<rounds>]
  seed: the SEED of images_spi.json (make_images_spi.py); the register layout is the one written there.
Lines: G474 <sstat answer> | CFG8 <answer> | READ8 <answer> | READBAD <answer> | WRITE8 <answer> | CFG16 <answer>
  | READ16 <answer> | WRITE16 <answer> | SUM <tag> n= right= bytes= bad= crcerr= ... (every round of that transfer added up)
  | OFF <answer> | FAIL <why> | DONE spi <commands answered with S_READ/S_WRITE>"""
import re, sys, time
import serial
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
                if l.startswith("S_") and not l.startswith("S_INIT"): return l      # skip an empty line or a late banner
        return "S_DEAD no answer to '%s' in %.0f s" % (c, limit)
def main(a):
    tty, out, mode, br, seed = a[0], a[1], int(a[2]), int(a[3]), int(a[4], 16); rounds = int(a[5]) if len(a) > 5 else 1
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    steps = [("CFG8", "spi %d %d 8" % (mode, br)), ("READ8", "sread 00 16 %x" % seed), ("READBAD", "sread 23 16 %x" % (seed + 2)),
             ("WRITE8", "swrite 40 16 %x" % (seed + 3)), ("CFG16", "spi %d %d 16" % (mode, br)),
             ("READ16", "sread 11 16 %x" % (seed + 1)), ("WRITE16", "swrite 58 16 %x" % (seed + 4))]
    try:
        u = Unit(tty); st = u.cmd("sstat"); w("G474 " + st)
        if st.startswith("S_STAT"):
            w("ARGS mode=%d br=%d sck_hz=%d seed=%08x" % (mode, br, 144000000 // (2 << br), seed))
            for part in (steps[:4], steps[4:]):             # the settings with CRC-8, then those with CRC-16
                r = u.cmd(part[0][1]); w(part[0][0] + " " + r); s = {}
                for i in range(rounds):
                    for tag, c in part[1:]:
                        r = u.cmd(c); ok = r.startswith("S_READ n=") or r.startswith("S_WRITE n="); n += ok
                        if i == 0 or not ok: w(tag + " " + r)
                        if not ok: raise RuntimeError("round %d of %s: %s" % (i, tag, r))
                        d = s.setdefault(tag, dict(n=0, bytes=0, bad=0, crcerr=0, ovr=0, modf=0, miso_nonzero=0, cmd=0)); d["n"] += 1
                        for k, v in re.findall(r"(\w+)=([0-9A-Fa-f]+)", r):
                            if k == "n": d["bytes"] += int(v)
                            elif k == "cmd": d["cmd"] += int(v, 16) != 0
                            elif k in d: d[k] += int(v)
                for tag, d in s.items(): w("SUM %s " % tag + " ".join("%s=%d" % kv for kv in d.items()))
            w("OFF " + u.cmd("soff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE spi %d" % n); return 0 if n else 3
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
