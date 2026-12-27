#!/usr/bin/env python3
# run_um_g474.sh 가 부르는 벤치 확인 모음(지어낸 프로토콜 시험의 bench.py 사본, 되보내기 프로그램 uart_echo 추가): G474 핀 상태, S3 low 유지, J87-8 쉼, 직렬 선 응답, 둘째 보드(F446)의 JTAG 재우기를 한 줄씩 적고 맞으면 0 으로 끝남
"""usage: bench.py pins  <CLI log> <uart_scope3 | id>              the pins right after the program was written
          bench.py low   <CLI log> <id> <START | END>             S3 (PA4) an output at low, for the protocols that do not use W3
          bench.py idle  <ILA csv>                                 J87-8 (S1) stays high while nobody drives it
          bench.py hello <serial port> <uart_scope3 | id>
          bench.py f446  <serial port> <where>                     the debug port of the second board back to JTAG; needs the uart_scope3 program
          bench.py rise  <serial port> <log>                       how long W0 and W1 need to rise when they are let go: two lines, no verdict; needs g474/rise.c
The CLI log holds the 32-bit reads "0x48000000 : EBFFFFAF"; the last value of an address counts."""
import csv
import re
import sys
import time

WIRES = {"w1": 1, "w2": 3, "cd": 3, "od": 3, "cb": 3, "dp": 3, "ds": 15, "fd": 15, "rise": 3, "uart_echo": 0}      # which of W0 to W3 the program drives when it rests
PIN = {1: 7, 2: 6, 4: 5, 8: 4}                                                          # W0..W3 = PA7..PA4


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
        mode = lambda reg, k: reg >> 2 * k & 3
        for w, k in PIN.items():
            if used & w:
                if mode(ma, k) != 1:
                    bad.append("PA%d is not an output" % k)
            elif prog in WIRES and w >= 4:                         # unused W2, W3: wires_setup drives them low
                if mode(ma, k) != 1 or od >> k & 1 or ot >> k & 1:
                    bad.append("PA%d is not driven low" % k)
            elif mode(ma, k) != (0 if prog in WIRES else 3):       # unused W1: an input with its pull-up, as the other pins on W0 and W1
                bad.append("PA%d is not %s" % (k, "an input" if prog in WIRES else "analog"))
        if prog in WIRES:                                          # wires_setup: pull-ups on W0 (PA7, PA9) and W1 (PA6, PA8, PA10)
            bad += ["PA%d is not an input" % k for k in (8, 9, 10) if mode(ma, k) != 0]
            bad += ["PA%d has no pull-up" % k for k in (6, 7, 8, 9, 10) if mode(pu, k) != 1]
        else:
            bad += ["PA%d is not analog" % k for k in (8, 9, 10) if mode(ma, k) != 3]
        bad += ["PA15 is not analog"] if mode(ma, 15) != 3 else []
        bad += ["PB%d is not analog" % k for k in (3, 5, 13) if mode(mb, k) != 3]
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


def rise(vcp, log):
    s = port(vcp, 1)
    s.write(b"go 5\n")
    lines, end = [], time.time() + 10
    while time.time() < end and not (lines and lines[-1].startswith("end")):
        lines += [x for x in [s.readline().decode(errors="replace").strip()] if x]
    open(log, "w").write("".join(x + "\n" for x in lines))
    got = [x for x in lines if x.startswith("RISE W")]
    ok = len(got) == 2 and lines[-1] == "end 2"
    print("\n".join(got) if ok else "RISE not measured: the program wrote %r" % lines[-3:])
    return ok


if __name__ == "__main__":
    f = {"pins": pins, "low": low, "idle": idle, "hello": hello, "f446": f446, "rise": rise}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not f:
        sys.exit(__doc__)
    sys.exit(0 if f(*sys.argv[2:]) else 1)
