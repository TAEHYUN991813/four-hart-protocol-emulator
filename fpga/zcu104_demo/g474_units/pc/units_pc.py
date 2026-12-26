#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_uart_unit)에 UART 되돌림, encoder 계수, PWM 포착 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B units_pc.py <vcp tty> <out> <part> ...
  uart <brr> <8N1|8E1|8O1> <block> <gap_bits> <n> <seed hex> [<n> <seed hex> ...]   one echo run for each n and seed
  enc <moves> <seconds>     counter on, read every 50 ms; one line for every place where the count rests for 0.5 s; ends after 1 + <moves> of them or <seconds>
  pwm <n> <times>           n periods, measured <times> times
Lines: G474 <ustat answer> | CFG <answer> | ECHO <n> <seed> <block> <gap> <answer>
  | ENC_ON <answer> | ENC_REST <i> t=<s> <answer> delta=<signed change of the count> | ENC_OFF <answer> | PWM <i> <n> <answer> | FAIL <why> | OFF <uoff answer> | DONE <part> <echo runs, rests or measurements>"""
import sys, time
import serial
FK = 144e6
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
                if l.startswith("U_") and not l.startswith("U_INIT"): return l      # skip an empty line or a late banner
        return "U_DEAD no answer to '%s' in %.0f s" % (c, limit)
def uart(u, w, a):
    brr, fmt, block, gap, runs = int(a[0]), a[1], int(a[2]), int(a[3]), a[4:]
    w("CFG " + u.cmd("uart %d %s" % (brr, fmt)))
    for n, seed in zip(runs[::2], runs[1::2]):
        n = int(n); bits = n * (10 if fmt == "8N1" else 11) + n // block * gap
        w("ECHO %d %s %d %d %s" % (n, seed, block, gap, u.cmd("echo %d %s %d %d" % (n, seed, block, gap), 5 + 1.2 * bits * brr / FK)))
    return len(runs) // 2
def enc(u, w, a):
    moves, seconds, t0 = int(a[0]), float(a[1]), time.time()
    w("ENC_ON " + u.cmd("enc on")); last, since, shown, i = None, t0, None, 0
    while time.time() - t0 < seconds and i <= moves:
        v = u.cmd("enc read"); now = time.time()
        if not v.startswith("U_ENC cnt="): w("FAIL " + v); break
        if v != last: last, since = v, now
        elif v != shown and now - since >= 0.5:
            c = int(v.split("cnt=")[1].split()[0]); d = (c - (int(shown.split("cnt=")[1].split()[0]) if shown else c) + 32768) % 65536 - 32768
            w("ENC_REST %d t=%.1f %s delta=%d" % (i, now - t0, v, d)); shown = v; i += 1
        time.sleep(0.05)
    w("ENC_OFF " + u.cmd("enc off")); return i
def pwm(u, w, a):
    n, times = int(a[0]), int(a[1])
    for i in range(times): w("PWM %d %d %s" % (i, n, u.cmd("pwm %d" % n, 25)))
    return times
def main(a):
    tty, out, part = a[0], a[1], a[2]; f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0; u = None
    try:
        u = Unit(tty); st = u.cmd("ustat"); w("G474 " + st)
        if st.startswith("U_STAT"): n = {"uart": uart, "enc": enc, "pwm": pwm}[part](u, w, a[3:])
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    try:                                       # every pin of the shared lines analog again, also after a failure
        if u: w("OFF " + u.cmd("uoff"))
    except Exception as e: w("FAIL uoff %s: %s" % (type(e).__name__, e))
    w("DONE %s %d" % (part, n)); return 0 if n else 3
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
