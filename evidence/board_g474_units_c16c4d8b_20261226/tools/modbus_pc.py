#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 프로그램(g474_modbus_unit)에 Modbus 설정과 요청 표(읽기·쓰기·예외·CRC 대조)를 round 마다 보내고 답을 그대로 적는 스크립트(판정 없음)
"""usage: python3 -B modbus_pc.py <vcp tty> <out> <brr> <rounds>
  brr: 144 MHz / bit rate: 7500 for 19200 (modbus, modbus_bug_par), 1250 for 115200 (modbus_115k).
  Each round sends REQUESTS(round) in order, as 'mreq <badbit> <hex>' (the G474 adds the CRC). requests() is also
  imported by the simulation (sim2/modbus/test_g474_modbus.py).
Lines: G474 <mstat answer> | CFG <answer> | REQ <round> <name> <badbit> <hex> <answer> | OFF <answer> | FAIL <why>
  | DONE modbus <requests answered with M_RESP sent>"""
import sys, time

PRESET = [(k, 0x5A ^ k) for k in range(48)]


def requests(r):
    """(name, badbit, request bytes without CRC) for round r; values change with r (low byte)."""
    r &= 0xFF
    v6, a16, b16, vbad, vb = 0x5A00 | r, 0xAB00 | r, 0x0100 | r, 0x6600 | r, 0x7700 | r
    w = lambda v: [v >> 8, v & 0xFF]
    return [
        ("rd0_3", 0, [1, 3, 0, 0, 0, 3]),
        ("wr6_r5", 0, [1, 6, 0, 5] + w(v6)),
        ("rd5", 0, [1, 3, 0, 5, 0, 1]),
        ("wr16_r10_2", 0, [1, 16, 0, 10, 0, 2, 4] + w(a16) + w(b16)),
        ("rd10_2", 0, [1, 3, 0, 10, 0, 2]),
        ("ex01_fn4", 0, [1, 4, 0, 0, 0, 1]),
        ("ex02_addr48", 0, [1, 3, 0, 48, 0, 1]),
        ("ex03_qty0", 0, [1, 3, 0, 0, 0, 0]),
        ("ctl_crc_wr6_r7", 1, [1, 6, 0, 7] + w(vbad)),
        ("other_slave2", 0, [2, 6, 0, 7, 0x11, 0x11]),
        ("bcast_wr6_r8", 0, [0, 6, 0, 8] + w(vb)),
        ("rd7_2", 0, [1, 3, 0, 7, 0, 2]),
        ("rd0_48", 0, [1, 3, 0, 0, 0, 48]),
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
                # skip an empty line or a late banner
                if l.startswith("M_") and not l.startswith("M_INIT"): return l
        return "M_DEAD no answer to '%s' in %.0f s" % (c, limit)


def main(a):
    tty, out, brr, rounds = a[0], a[1], int(a[2]), int(a[3])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    try:
        u = Unit(tty); st = u.cmd("mstat"); w("G474 " + st)
        if st.startswith("M_STAT"):
            w("CFG " + u.cmd("mb %d" % brr))
            for r in range(rounds):
                for name, bad, req in requests(r):
                    hx = "".join("%02x" % b for b in req)
                    x = u.cmd("mreq %d %s" % (bad, hx)); w("REQ %d %s %d %s %s" % (r, name, bad, hx, x)); n += x.startswith("M_RESP sent")
                    # more than t3.5 + half a bit between frames at 19200 (2.03 ms)
                    time.sleep(0.02)
            w("OFF " + u.cmd("moff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    w("DONE modbus %d" % n); return 0 if n else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
