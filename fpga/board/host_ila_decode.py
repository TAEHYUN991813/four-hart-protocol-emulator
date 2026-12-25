#!/usr/bin/env python3
# KD240 host 쪽 300 MHz ILA 캡처에서 칩 응답 edge 와 host 샘플 edge 사이 시간을 ns 로 재는 판독 도구
# Usage: host_ila_decode.py <dir with spi_N*.csv / i2c_N*.csv>
import csv
import glob
import os
import re
import statistics
import sys

T = 1000 / 300  # ns per sample


def load(path):
    rows = list(csv.reader(open(path)))
    head = [h.strip() for h in rows[0]]
    ip = next(i for i, h in enumerate(head) if h.startswith("smp_pad_q"))
    idr = next(i for i, h in enumerate(head) if h.startswith("smp_drv_q"))
    return [(int(r[ip], 16), int(r[idr], 16)) for r in rows[2:]]


def bit(v, b):
    return (v >> b) & 1


def edges(s, b, rising):
    return [i for i in range(1, len(s)) if bit(s[i][0], b) != bit(s[i - 1][0], b) and bit(s[i][0], b) == rising]


def spi(s, sck=2, miso=4):
    falls, rises = edges(s, sck, 0), edges(s, sck, 1)
    ch = [i for i in range(1, len(s)) if bit(s[i][0], miso) != bit(s[i - 1][0], miso)]
    late, setup = [], []
    for c in ch:
        f = [x for x in falls if x <= c]
        r = [x for x in rises if x > c]
        if f and r:
            late.append((c - f[-1]) * T)
            setup.append((r[0] - c) * T)
    return late, setup


def i2c(s, scl=6, sda=7):
    # chip ACK: SDA falls while the host has released it (drv bit7 = sda_t = 1)
    out = []
    for i in range(1, len(s)):
        if bit(s[i - 1][0], sda) and not bit(s[i][0], sda) and bit(s[i][1], 7) and not bit(s[i][0], scl):
            f = [x for x in edges(s, scl, 0) if x <= i]
            r = [x for x in edges(s, scl, 1) if x > i]
            if f and r:
                out.append(((i - f[-1]) * T, (r[0] - i) * T))
    return out


def stat(v):
    return f"{min(v):7.1f}..{max(v):7.1f} (mean {statistics.mean(v):7.1f})" if v else "none"


for path in sorted(glob.glob(os.path.join(sys.argv[1], "*_N*.csv")), key=lambda p: (p.split("/")[-1][:3], int(re.search(r"N(\d+)", p).group(1)))):
    name = os.path.basename(path)[:-4]
    s = load(path)
    if name.startswith("spi"):
        late, setup = spi(s)
        print(f"{name:8s} MISO after SCK fall {stat(late)} ns | MISO before next SCK rise {stat(setup)} ns | n={len(late)}")
    else:
        a = i2c(s)
        print(f"{name:8s} chip ACK after SCL fall {stat([x for x, _ in a])} ns | ACK before SCL rise {stat([y for _, y in a])} ns | n={len(a)}")
