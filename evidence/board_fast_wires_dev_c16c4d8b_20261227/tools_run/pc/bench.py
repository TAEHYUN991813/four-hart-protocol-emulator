#!/usr/bin/env python3
# run_inv.sh 가 부르는 벤치 확인 모음: G474 핀 상태, S3 low 유지, J87-8 쉼, 직렬 선 응답, 둘째 보드(F446)의 JTAG 재우기를 한 줄씩 적고 맞으면 0 으로 끝남
"""usage: bench.py pins  <CLI log> <uart_scope3 | id>              the pins right after the program was written
          bench.py low   <CLI log> <id> <START | END>             S3 (PA4) an output at low, for the protocols that do not use W3
          bench.py idle  <ILA csv>                                 J87-8 (S1) stays high while nobody drives it
          bench.py hello <serial port> <uart_scope3 | id>
          bench.py f446  <serial port> <where>                     the debug port of the second board back to JTAG; needs the uart_scope3 program
          bench.py loop  <serial port> <log>                       the check of fast.h on itself, wires without the chip: the lines LOOP, and LOOP_CHECK OK or FAIL; needs g474/fast_loop.c
The CLI log holds the 32-bit reads "0x48000000 : EBFFFFAF"; the last value of an address counts."""
import csv
import re
import sys
import time

WIRES = {"f2": 1, "fs": 13, "fp": 3, "loop": 13}                                        # the wires that fast_setup drives (INTERFACE.md 3)


def registers(log):
    text = open(log, errors="replace").read()
    return {int(a, 16): int(v, 16) for a, v in re.findall(r"0x(480000?[0-9A-Fa-f]{2,3})\s*:\s*([0-9A-Fa-f]{8})\b", text)}


def h(x):
    return "-" if x is None else "%08x" % x


def pins(log, prog):
    r = registers(log)
    ma, ot, pu, od, mb = (r.get(a) for a in (0x48000000, 0x48000004, 0x4800000C, 0x48000014, 0x48000400))
    bad = []
    if None in (ma, ot, pu, od, mb):
        bad.append("a register was not read")
    else:
        used = WIRES.get(prog, 0)
        pa, pb = (lambda k: ma >> 2 * k & 3), (lambda k: mb >> 2 * k & 3)
        want = dict.fromkeys((4, 5, 6, 7, 8, 9, 10, 15), 3)        # 0 input, 1 output, 2 timer, 3 analog
        want_b = dict.fromkeys((3, 5, 13), 3)
        if prog in WIRES:                                          # fast_setup
            want.update({6: 0, 8: 0, 9: 2, 10: 2, 7: 2 if used & 1 else 0})
            want.update({15: 2} if used & 4 else {5: 1})
            if used & 8:
                want_b[3] = 2
            else:
                want[4] = 1
            bad += ["PA%d has no pull-up" % k for k in (6, 7, 8, 9, 10) if pu >> 2 * k & 3 != 1]
            bad += ["PA%d is not driven low" % k for k in (4, 5) if want[k] == 1 and (od >> k & 1 or ot >> k & 1)]
            shared = prog == "fp"
            bad += ["PA%d is %s open drain" % (k, "not" if shared else "wrongly") for k in ((7, 10) if shared else (7,)) if (ot >> k & 1) != shared]
        name = ("an input", "an output", "on its timer", "analog")
        bad += ["PA%d is not %s" % (k, name[v]) for k, v in sorted(want.items()) if pa(k) != v]
        bad += ["PB%d is not %s" % (k, name[v]) for k, v in sorted(want_b.items()) if pb(k) != v]
        mode = lambda reg, k: reg >> 2 * k & 3
        bad += ["PA%d is not the debug port" % k for k in (13, 14) if mode(ma, k) != 2]
    print("G474_PINS %s MODER_A %s OTYPER_A %s PUPDR_A %s ODR_A %s MODER_B %s -> %s" % (prog, h(ma), h(ot), h(pu), h(od), h(mb), "; ".join(bad) or "OK"))
    return not bad


def low(log, prog, where):
    r = registers(log)
    ma, ot, od = (r.get(a) for a in (0x48000000, 0x48000004, 0x48000014))
    ok = None not in (ma, ot, od) and ma >> 8 & 3 == 1 and not od >> 4 & 1 and not ot >> 4 & 1
    print("S3_LOW %s %s %s MODER_A %s OTYPER_A %s ODR_A %s" % (prog, where, "OK" if ok else "FAIL", h(ma), h(ot), h(od)))
    return ok


def idle(path):
    rows = list(csv.reader(open(path)))
    i = [k for k, n in enumerate(rows[0]) if "pad_in" in n][0]
    v = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
    changes = sum(a != b for a, b in zip(v, v[1:]))
    ok = len(v) > 1000 and changes == 0 and v[0] == 1
    print("J87_8_IDLE samples %d level0 %d level1 %d changes %d %s" % (len(v), v.count(0), v.count(1), changes, "OK" if ok else "FAIL"))
    return ok


def port(vcp, timeout):
    import serial
    s = serial.Serial(vcp, 115200, timeout=timeout)
    time.sleep(0.2)
    s.reset_input_buffer()
    return s


def hello(vcp, prog):
    s = port(vcp, 1)
    ask, want = (b"ustat\n", "U_") if prog == "uart_scope3" else (b"hello\n", "P %s ready" % prog)
    r = ""
    for k in range(12):                                            # three questions: a stray character after the reset can spoil the first
        if k % 4 == 0:
            s.write(ask)
        r = s.readline().decode(errors="replace").strip() or r
        if r.startswith(want):
            print("G474_HELLO %s %s" % (prog, r))
            return True
    print("G474_HELLO %s NONE %r" % (prog, r))
    return False


def f446(vcp, where):
    s = port(vcp, 0.5)
    s.write(b"f446 jtag 10 7\n")
    end, r = time.time() + 15, ""
    while time.time() < end and not r.startswith("U_F446"):
        r = s.readline().decode(errors="replace").strip()
    d = dict(x.split("=", 1) for x in r.split() if "=" in x)
    ok = r.startswith("U_F446 mode=jtag") and d.get("ok") == "0" and d.get("ack_bad") == "10"
    print("F446_SLEEP %s %s %s" % (where, "OK" if ok else "FAIL", r or "no answer"))
    return ok


def loop(vcp, log):
    s = port(vcp, 1)
    s.write(b"go 5\n")
    lines, end = [], time.time() + 20
    while time.time() < end and not (lines and lines[-1].startswith("end")):
        lines += [x for x in [s.readline().decode(errors="replace").strip()] if x]
    open(log, "w").write("".join(x + "\n" for x in lines))
    return loop_check(log)


def loop_check(log):
    """What must hold before inv_f2, inv_fs and inv_fp are run: 22 ticks, bits of 130 ns, three wires at once, a moved edge noticed from 3 ticks on."""
    text = open(log).read()
    print("\n".join(l for l in text.splitlines() if l.startswith("LOOP ")))
    need = {"22 ticks": r"^LOOP pair 22 half bad=0 of 20 worst=[012]$", "bits": r"^LOOP bits half bad=0 of 100 worst=[012]$", "three wires": r"^LOOP three bad=0 of 50 worst=[012]$",
            "small moves pass": r"^LOOP moved 0 noticed=0$", "moves are noticed": r"^LOOP moved 4 noticed=1$", "W1": r"^LOOP w1 lost=0 n=2[0-9][0-9] worst=[01]$", "rise": r"^LOOP rise bad=0 n=2 "}
    bad = [k for k, e in need.items() if not re.search(e, text, re.M)]
    z = re.search(r"^LOOP zero (\d+)$", text, re.M)
    k = re.search(r"^LOOP skew W0=(\d+),(\d+) W2=(\d+),(\d+) W3=(\d+),(\d+)$", text, re.M)
    if not z or abs(int(z.group(1)) - 4) > 6:
        bad.append("FAST_ZERO")
    if not k or max(map(int, k.groups())) - min(map(int, k.groups())) > 2:
        bad.append("skew of W0, W2, W3")
    print("LOOP_CHECK " + ("FAIL " + "; ".join(bad) if bad else "OK"))
    return not bad


if __name__ == "__main__":
    f = {"pins": pins, "low": low, "idle": idle, "hello": hello, "f446": f446, "loop": loop, "loop_check": loop_check}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not f:
        sys.exit(__doc__)
    sys.exit(0 if f(*sys.argv[2:]) else 1)
