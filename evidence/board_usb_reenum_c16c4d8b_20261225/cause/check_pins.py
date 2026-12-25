#!/usr/bin/env python3
# 핀 배선이 손상된 행을 지나는지와 2026-12-22 의 핀 측정을 견주고, 시험 비트의 USB 핀을 같은 규칙으로 보는 스크립트
"""usage: python3 -I check_pins.py     (reads the files beside it)
   ports_*.txt: one line per port of a routed FPGA design from port_rows.tcl, with the tiles of its nets (I data out, T output
   enable, IN input) that lie in the INT rows whose configuration reads back wrong since 2026-12-22.
   pins_20261222_*.txt: 'R p<n> <enable> <value> <read back>', every pin driven alone to 0 and to 1 with that bit, once with the
   FPGA's pull-downs and once with its pull-ups."""
import os, re
H = os.path.dirname(os.path.abspath(__file__))
HEADER = dict(G8="J55-1", H8="J55-3", G7="J55-5", H7="J55-7", G6="J55-2", H6="J55-4", J6="J55-6", J7="J55-8",
              J9="J87-1", K9="J87-3", K8="J87-5", L8="J87-7", L10="J87-2", M10="J87-4", M8="J87-6", M9="J87-8")
rd = lambda f: open(os.path.join(H, f)).read()


def ports(f):
    out = {}
    for port, pin, rest in re.findall(r"^PORT (\S+) (\S+) \S+ (.*)$", rd(f), re.M):
        nets = {n: t.split() for n, t in re.findall(r"\| (I|T|IN) top row \d*, tiles in damaged rows: ([^|]*)", rest + " ")}
        out[port] = (HEADER.get(pin, pin), nets)
    return out


def measured(f):
    """pins whose read back follows the driven value"""
    rows = [(a, int(b, 16), int(c, 16), int(d, 16)) for a, b, c, d in re.findall(r"^R (p\d+) (\w+) (\w+) (\w+)$", rd(f), re.M)]
    return {n: all((d >> n & 1) == (c >> n & 1) for a, b, c, d in rows if a == "p%d" % n) for n in range(16)}


down, up = measured("pins_20261222_pull_down.txt"), measured("pins_20261222_pull_up.txt")
print("bit 66f184e4 (the pin test of 2026-12-22): pin, tiles of its nets in damaged rows, read back follows the drive")
same = 0
for port, (name, nets) in ports("ports_health_66f184e4.txt").items():
    m = re.fullmatch(r"pmod\[(\d+)\]", port)
    if not m:
        continue
    n = int(m.group(1)); bad = sorted({t for v in nets.values() for t in v}); good = down[n] and up[n]
    same += (not bad) == good
    print("  %-6s %-9s %s" % (name, "follows" if good else "does not", "none" if not bad else " ".join(bad)))
print("PINS_VS_ROWS %d of 16 pins: damaged rows in the route exactly when the pin does not follow" % same)
print("bit c16c4d8b: the pins of this run")
p = ports("ports_c16c4d8b.txt")
for port, use in (("j87_6", "USB D+"), ("j55_io[6]", "USB D-")):
    name, nets = p[port]
    print("  %-6s %s: %s" % (name, use, "; ".join("%s %s" % ({"I": "data out", "T": "enable", "IN": "input"}[k], " ".join(v) or "none") for k, v in nets.items())))
