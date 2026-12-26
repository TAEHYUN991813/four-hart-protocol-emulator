#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_dmx_unit)에 DMX 설정과 drecv(칩 controller 수신) 또는 dsend(칩 fixture 로 송신) 명령을 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B dmx_pc.py <vcp tty> <out> tx <brr> <seed hex> <nslot> <npkt> <rounds>
       python3 -B dmx_pc.py <vcp tty> <out> rx <brr> <seed A hex> <seed B hex> <nslot> <npkt>
  brr: 144 MHz / 250 kbit/s = 576. seed: the universe seed of images_dmx.json (or the board argument seed=).
  tx: 'drecv <npkt> <seed> <nslot>' rounds times.
  rx: in this order: 'dsend <npkt> <A> <nslot> 176 16 0' (break 176 us, mark after break 16 us), 'dsend 1 <A> <nslot> 92 12 0'
      (the shortest break and mark a transmitter may send), 'dsend 1 <B> <nslot> 60 16 0' (control: break 60 us, below the
      chip's 80 us), 'dsend 1 <B> <nslot> 176 16 cc' (control: start code 0xCC). The chip's channels must stay those of A.
Lines: G474 <dstat answer> | CFG <answer> | RECV <round> <answer> | SEND <name> <answer> | OFF <answer> | FAIL <why>
  | DONE dmx <commands answered with D_RECV pkts / D_SEND pkts>"""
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
                if l.startswith("D_") and not l.startswith("D_INIT"): return l
        return "D_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, mode, brr = a[0], a[1], a[2], int(a[3])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("dstat"); w("G474 " + st)
        if st.startswith("D_STAT"):
            w("CFG " + u.cmd("dmx %d" % brr))
            if mode == "tx":
                seed, nslot, npkt, rounds = int(a[4], 16), int(a[5]), int(a[6]), int(a[7])
                for r in range(rounds):
                    x = u.cmd("drecv %d %x %d" % (npkt, seed, nslot), 3.0 + 0.05 * npkt)
                    w("RECV %d %s" % (r, x)); n += x.startswith("D_RECV pkts")
            else:
                sa, sb, nslot, npkt = int(a[4], 16), int(a[5], 16), int(a[6]), int(a[7])
                for name, k, sd, brk, mab, sc in (("main", npkt, sa, 176, 16, 0), ("min_92_12", 1, sa, 92, 12, 0),
                                                  ("ctl_brk60", 1, sb, 60, 16, 0), ("ctl_sc_cc", 1, sb, 176, 16, 0xCC)):
                    x = u.cmd("dsend %d %x %d %d %d %x" % (k, sd, nslot, brk, mab, sc), 3.0 + 0.05 * k)
                    w("SEND %s %s" % (name, x)); n += x.startswith("D_SEND pkts")
                    time.sleep(0.02)
            w("OFF " + u.cmd("doff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE dmx %d" % n); return 0 if n else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
