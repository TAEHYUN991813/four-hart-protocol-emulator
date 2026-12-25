#!/usr/bin/env python3
# ILA 캡처에서 프로토콜별 핀 사이 간격(skew)을 칩 Clock 단위로 재는 측정 도구
# Usage: skew_table.py <ila_results dir>   (CSV sampled at the chip clock, 48 MHz = 20.833 ns)
import collections
import sys

from decode_ila import load

NS = 1000 / 48


def edges(p, bit):
    return [(i, (p[i] >> bit) & 1) for i in range(1, len(p)) if ((p[i] ^ p[i - 1]) >> bit) & 1]


def spans(name, values, out):
    if values:
        c = collections.Counter(values)
        out.append((name, min(values), max(values), len(values), dict(sorted(c.items()))))


def spi(p, sck=2, mosi=3, miso=4, cs=5):
    out = []
    rise = [i for i, v in edges(p, sck) if v]
    fall = [i for i, v in edges(p, sck) if not v]
    csf = [i for i, v in edges(p, cs) if not v]
    csr = [i for i, v in edges(p, cs) if v]
    spans("CS fall -> first SCK rise", [min(r for r in rise if r > c) - c for c in csf if any(r > c for r in rise)], out)
    spans("last SCK fall -> CS rise", [c - max(f for f in fall if f < c) for c in csr if any(f < c for f in fall)], out)
    spans("SCK high (clocks)", [min(f for f in fall if f > r) - r for r in rise if any(f > r for f in fall)], out)
    spans("SCK low (clocks)", [min(r for r in rise if r > f) - f for f in fall if any(r > f for r in rise)], out)
    for lab, b in (("MOSI", mosi), ("MISO", miso)):
        ch = [i for i, _ in edges(p, b)]
        spans(f"{lab} change -> next SCK rise (setup)", [min(r for r in rise if r > i) - i for i in ch if any(r > i for r in rise)], out)
        spans(f"SCK fall -> {lab} change", [i - max(f for f in fall if f <= i) for i in ch if any(f <= i for f in fall)], out)
    return out


def i2c(p, scl=6, sda=7):
    out = []
    se, de = edges(p, scl), edges(p, sda)
    lvl = lambda i, b: (p[i] >> b) & 1
    srise = [i for i, v in se if v]
    sfall = [i for i, v in se if not v]
    start = [i for i, v in de if not v and lvl(i, scl) and lvl(i - 1, scl)]
    stop = [i for i, v in de if v and lvl(i, scl) and lvl(i - 1, scl)]
    data = [i for i, _ in de if not lvl(i, scl)]
    spans("START: SDA fall -> SCL fall (tHD;STA)", [min(f for f in sfall if f > s) - s for s in start if any(f > s for f in sfall)], out)
    spans("STOP: SCL rise -> SDA rise (tSU;STO)", [s - max(r for r in srise if r < s) for s in stop if any(r < s for r in srise)], out)
    spans("SCL high (clocks)", [min(f for f in sfall if f > r) - r for r in srise if any(f > r for f in sfall)], out)
    spans("SCL low (clocks)", [min(r for r in srise if r > f) - f for f in sfall if any(r > f for r in srise)], out)
    spans("SCL fall -> SDA change (tHD;DAT)", [i - max(f for f in sfall if f <= i) for i in data if any(f <= i for f in sfall)], out)
    spans("SDA change -> SCL rise (tSU;DAT)", [min(r for r in srise if r > i) - i for i in data if any(r > i for r in srise)], out)
    return out


def uart(p, pin):
    out = []
    e = [i for i, _ in edges(p, pin)]
    gaps = [b - a for a, b in zip(e, e[1:]) if b - a < 1000]
    spans(f"P{pin} edge spacing (clocks)", gaps, out)
    return out


def show(title, rows):
    print(f"== {title}")
    for name, lo, hi, n, hist in rows:
        h = " ".join(f"{k}x{v}" for k, v in list(hist.items())[:6])
        print(f"  {name:42s} min {lo:4d} max {hi:4d} clk ({lo*NS:7.1f}..{hi*NS:7.1f} ns) n={n:3d}  [{h}]")


d = sys.argv[1]
p, _ = load(f"{d}/zcu_spi.csv")
show("SPI (chip master, KD240 peer answers MISO)", spi(p))
p, _ = load(f"{d}/zcu_i2c.csv")
show("I2C (chip master, KD240 peer ACKs)", i2c(p))
p, _ = load(f"{d}/zcu_uart.csv")
show("UART (P0 chip TX, P1 peer TX)", uart(p, 0) + uart(p, 1))
