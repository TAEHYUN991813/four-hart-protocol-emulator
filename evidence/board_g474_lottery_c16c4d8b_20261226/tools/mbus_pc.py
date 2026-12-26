#!/usr/bin/env python3
# PC 쪽: libmbus(pc/build/mbus_tool)로 M-Bus 요청 telegram 을 만들어 VCP 의 G474 프로그램(g474_mbus_unit)에 round 마다 보내고 답과 libmbus 의 풀이를 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B mbus_pc.py <vcp tty> <out> <brr> <addr> <rounds>
  brr: 144 MHz / bit rate (15000 for 9600). addr: the primary address loaded into the chip (board argument addr=).
  Each round sends requests(addr, round) in order as 'mreq <e|o> <hex>'; every frame comes from libmbus (mbus_tool nke, ud2,
  sndud); the planted faults are a check sum + 1 (ctl_cs) and odd parity (ctl_par).
Lines: G474 <mstat answer> | CFG <answer> | REQ <round> <name> <par> <hex> <answer> || <mbus_tool parse of the answer>
  | OFF <answer> | FAIL <why> | DONE mbus <requests answered with MB_RESP sent>"""
import os, subprocess, sys, time

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build", "mbus_tool")


def tool(*a):
    return subprocess.run([TOOL] + [str(x) for x in a], stdout=subprocess.PIPE, universal_newlines=True, timeout=10).stdout.strip()


def requests(addr, r):
    """(name, parity, frame hex) of round r. Answers wanted from mbus.pe (docs of the file): E5 to SND_NKE, RSP_UD to
    REQ_UD2 (own address or FE), nothing to another address, a wrong check sum, a parity error or SND_UD."""
    other = (addr + 1 + r % 200) % 251
    other = other if other != addr else (addr + 1) % 251
    ud2 = tool("ud2", addr, 1)
    bad = ud2[:-4] + "%02x" % ((int(ud2[-4:-2], 16) + 1) & 0xFF) + ud2[-2:]
    sd = "".join("%02x" % ((r * 37 + k * 11) & 0xFF) for k in range(8))
    return [
        ("nke", "e", tool("nke", addr)),
        ("ud2_fcb1", "e", ud2),
        ("ud2_fcb0", "e", tool("ud2", addr, 0)),
        ("ud2_fe", "e", tool("ud2", 0xFE, r & 1)),
        ("nke_other", "e", tool("nke", other)),
        ("ud2_other", "e", tool("ud2", other, 1)),
        ("ctl_cs", "e", bad),
        ("ctl_par", "o", ud2),
        ("sndud", "e", tool("sndud", addr, sd)),
        ("ud2_after", "e", tool("ud2", addr, 0)),
    ]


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
                if l.startswith("MB_") and not l.startswith("MB_INIT"): return l
        return "MB_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, brr, addr, rounds = a[0], a[1], int(a[2]), int(a[3], 0), int(a[4])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("mstat"); w("G474 " + st)
        if st.startswith("MB_STAT"):
            w("CFG " + u.cmd("mb %d" % brr))
            for r in range(rounds):
                for name, par, hx in requests(addr, r):
                    x = u.cmd("mreq %s %s" % (par, hx))
                    d = x.split("data=")[1].split()[0] if "data=" in x else "-"
                    w("REQ %d %s %s %s %s || %s" % (r, name, par, hx, x, tool("parse", d))); n += x.startswith("MB_RESP sent")
            w("OFF " + u.cmd("moff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE mbus %d" % n); return 0 if n else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
