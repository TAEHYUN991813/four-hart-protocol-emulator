#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_swo_unit)에 SWO 설정, ITM sync, 시작 표시, stimulus 순서, PC 표본 넘침, 끝 표시 명령을 차례로 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B swo_pc.py <vcp tty> <out> <mode 0|1> <acpr> <ts 0|1> <seed hex> <n_a> <n_b> <gap_us> <sizes> <ovf_ms> <pp> <sync_ms>
  In this order: wstat, wcfg <mode> <acpr> <ts>, wsync <sync_ms> (brings the chip into step after the line was loose),
  wmark s <gap>, wsend <n_a> <seed> <gap> <sizes>, wovf <ovf_ms> <pp>, wsync <sync_ms>, wsend <n_b> ..., wmark e <gap>, wstat, woff.
  wsend goes in parts of at most 1000 packets.
Lines: G474 <wstat answer> | CFG | SYNC | MARK | SEND | OVF | STAT | OFF <answer> | FAIL <why> | DONE swo <answers that start with W_ and not with ... fail>"""
import sys, time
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
                # skip an empty line or a late banner
                if l.startswith("W_") and not l.startswith("W_INIT"): return l
        return "W_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out = a[0], a[1]
    mode, acpr, ts, seed, n_a, n_b, gap, sizes, ovf_ms, pp, sync_ms = [int(x, 16) if i == 3 else int(x) for i, x in enumerate(a[2:13])]
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = [0]

    def run(tag, c, limit=3.0):
        x = u.cmd(c, limit); w("%s %s" % (tag, x)); n[0] += x.startswith("W_") and " fail" not in x and not x.startswith("W_DEAD")
        return x

    def send(k):
        while k > 0:
            m = min(k, 1000)
            run("SEND", "wsend %d %x %d %d" % (m, seed, gap, sizes), 3.0 + m * (gap + 1000) * 1.2e-6)
            k -= m

    try:
        u = Unit(tty); st = u.cmd("wstat"); w("G474 " + st)
        if st.startswith("W_STAT"):
            if run("CFG", "wcfg %d %d %d" % (mode, acpr, ts)).startswith("W_CFG ok"):
                run("SYNC", "wsync %d" % sync_ms, 3.0 + sync_ms / 1000)
                run("MARK", "wmark s %d" % gap)
                send(n_a)
                run("OVF", "wovf %d %d" % (ovf_ms, pp), 3.0 + ovf_ms / 1000)
                run("SYNC", "wsync %d" % sync_ms, 3.0 + sync_ms / 1000)
                send(n_b)
                run("MARK", "wmark e %d" % gap)
                run("STAT", "wstat")
            run("OFF", "woff")
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE swo %d" % n[0]); return 0 if n[0] else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
