#!/usr/bin/env python3
# PC 쪽: 공개 HDQ host hdq_python 의 hdq.py 를 고치지 않고 돌리되, 그것이 여는 직렬 포트를 VCP 의 G474 다리(g474_hdq_unit: 쓰기, 읽기, break 를 칩 HDQ 선에서 USART1 이 함)로 바꿔 주고 출력과 읽은 byte 를 적는 스크립트(판정 없음)
"""usage: python3 -B hdq_pc.py <vcp tty> <out> <brr> <rounds>
  brr: the G474's bit time in 144 MHz clocks (2500 = 57600, what hdq.py asks for; another value is the rate control).
  First hdq.py without -f (its demo: writes 01 to register 0 and 00 to register 1, reads both back, prints the value), then
  <rounds> times hdq.py -f with a CSV of the 64 register pairs 0x00/0x01 .. 0x7E/0x7F (it prints each pair as a 16-bit value).
  hdq.py (third_party/hdq_python, the commit of SOURCES.md) runs unchanged: only the module 'serial' it imports is replaced by
  Bridge below, which turns Serial(port, 57600, stopbits=2, timeout=1).write/read/send_break into the commands hw, hr, hbrk.
Lines: G474 <answer> | CFG <answer> | RUN <k> <args> | PY <k> <line printed by hdq.py> | R <k> <n asked> <H_R answer> | W <k> <H_W answer>
  | BRK <k> <answer> | END <k> rc=<0|exception> | OFF <answer> | FAIL <why> | DONE hdq <runs ended>"""
import io, os, runpy, sys, time, types

HDQ_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "third_party", "hdq_python", "hdq.py")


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
                if l.startswith("H_") and not l.startswith("H_INIT"): return l
        return "H_DEAD no answer to '%s' in %.0f s" % (c, limit)


def fake_serial(unit, log, k):
    class Serial:
        def __init__(self, port=None, baudrate=9600, stopbits=1, timeout=None, **kw):
            pass

        def write(self, data):
            x = unit.cmd("hw " + bytes(data).hex(), 3.5); log("W %d %s" % (k, x))
            return len(data)

        def read(self, n=1):
            x = unit.cmd("hr %d" % n); log("R %d %d %s" % (k, n, x))
            d = x.split("data=")[1].split()[0] if "data=" in x else "-"
            return b"" if d == "-" else bytes.fromhex(d)

        def send_break(self, duration=0.25):
            x = unit.cmd("hbrk %d" % round(duration * 1000), 5); log("BRK %d %s" % (k, x))
    m = types.ModuleType("serial")
    m.Serial = Serial
    return m


def run_hdq(unit, log, k, args):
    log("RUN %d %s" % (k, " ".join(args)))
    real, argv, out = sys.modules.get("serial"), sys.argv, sys.stdout
    sys.modules["serial"], sys.argv, sys.stdout = fake_serial(unit, log, k), [HDQ_PY, "g474-bridge"] + args, io.StringIO()
    rc = "0"
    try:
        runpy.run_path(HDQ_PY, run_name="__main__")
    except BaseException as e:
        rc = "%s:%s" % (type(e).__name__, e)
    finally:
        text = sys.stdout.getvalue()
        sys.stdout, sys.argv = out, argv
        if real is not None:
            sys.modules["serial"] = real
    for l in text.splitlines():
        log("PY %d %s" % (k, l))
    log("END %d rc=%s" % (k, rc))
    return rc == "0"


def main(a):
    tty, out, brr, rounds = a[0], a[1], int(a[2]), int(a[3])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush()); n = 0
    csv = os.path.join(os.path.dirname(os.path.abspath(out)), "hdq_regs_%d.csv" % os.getpid())
    with open(csv, "w") as c:
        c.write("name,shortname,regaddrs,unit\n")
        for r in range(0, 128, 2):
            c.write("Reg%02X,R%02X,0x%02X/0x%02X,raw\n" % (r, r, r, r + 1))
    try:
        u = Unit(tty); st = u.cmd("hello"); w("G474 " + st)
        if st.startswith("H_ERR"):
            w("CFG " + u.cmd("hb %d 2" % brr))
            n += run_hdq(u, w, 0, [])
            for k in range(1, rounds + 1):
                n += run_hdq(u, w, k, ["-f", csv])
            w("OFF " + u.cmd("hoff"))
        else: w("FAIL no answer from the G474 program")
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    finally:
        os.remove(csv)
    w("DONE hdq %d" % n); return 0 if n == rounds + 1 else 3


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
