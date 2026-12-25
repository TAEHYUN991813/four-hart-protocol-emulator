#!/usr/bin/env python3
# USB 두 핀의 ILA 기록에서 칩이 낸 edge 를 핀이 몇 표본 뒤에 따르는지, PC 가 낸 edge 사이에 두 선이 모두 0 인 표본이 끼는지 세는 도구
"""usage, from the root of the repository: python3 -I evidence/board_usb_reenum2_29a6e79a_20261225/cause/usb_pins.py
   Each capture is one sample per clock (20 ns) of the pins (pad_in), of what the chip drives (uio_out) and of when it drives (pad_oe).
   D+ is pad 5 and uio_out 0, D- is pad 6 and uio_out 1."""
import collections, csv, glob, io, lzma, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); EV = os.path.dirname(HERE)
OLD = sorted(glob.glob(EV + "/board_int9_*/**/usbfs_first_answer.csv.xz", recursive=True)) + [EV + "/board_witness_20261210/03_usb_full_speed/run1/04_capture_data/usbfs_first_answer.csv"]


def load(p):
    raw = lzma.open(p).read() if p.endswith(".xz") else open(p, "rb").read()
    r = list(csv.reader(io.StringIO(raw.decode()))); h = [x.strip() for x in r[0]]
    c = [next(i for i, x in enumerate(h) if k in x) for k in ("pad_in", "pad_oe", "uio_out")]
    return [tuple(int(x[i], 16) for i in c) for x in r[1:] if x[0].strip().isdigit()]


def chip(s, pad, out):
    """{1: rises, 0: falls} of one pin while the chip drives it: how many samples after uio_out the pin shows the new level"""
    d = {1: collections.Counter(), 0: collections.Counter()}
    for i in range(1, len(s)):
        y = s[i][2] >> out & 1
        if s[i][1] >> pad & 1 and s[i - 1][1] >> pad & 1 and y != s[i - 1][2] >> out & 1:
            n = next((k for k in range(20) if i + k < len(s) and s[i + k][0] >> pad & 1 == y), None)
            d[y][n] += 1
    return d


def pc(s):
    """edges of the PC's packets: J is D+ 1 and D- 0, K the other way round; how many pass through one sample of 0 0"""
    st = ["-" if o >> 5 & 3 else "0JK1"[v >> 5 & 3] for v, o, _ in s]; n = collections.Counter()
    for i in range(1, len(st) - 1):
        if st[i - 1] + st[i] in ("JK", "KJ"):
            n[st[i - 1] + st[i], 0] += 1
        elif st[i] == "0" and st[i - 1] + st[i + 1] in ("JK", "KJ"):
            n[st[i - 1] + st[i + 1], 1] += 1
    return n


txt = lambda c: " ".join("%s:%d" % (k, v) for k, v in sorted(c.items())) or "-"
tot = {k: collections.Counter() for k in ("D+ rise", "D+ fall", "D- rise", "D- fall")}; pct = collections.Counter()
print("samples after the chip's edge until the pin follows, as samples:count; the PC's edges with one 0 0 sample between, of all")
for p in OLD + [None, HERE + "/run/04_capture_data/first_answer.csv"]:
    if p is None:
        print("SUM of the %d earlier captures  " % len(OLD) + "  ".join("%s {%s}" % (k, txt(v)) for k, v in tot.items()) + "  PC J->K %d of %d, K->J %d of %d" % (pct["JK", 1], pct["JK", 0] + pct["JK", 1], pct["KJ", 1], pct["KJ", 0] + pct["KJ", 1]))
        continue
    s = load(p); a, b, n = chip(s, 5, 0), chip(s, 6, 1), pc(s)
    row = {"D+ rise": a[1], "D+ fall": a[0], "D- rise": b[1], "D- fall": b[0]}
    print(os.path.relpath(p, EV).split("/04_capture_data")[0] + "  " + "  ".join("%s {%s}" % (k, txt(v)) for k, v in row.items()) + "  PC J->K %d of %d, K->J %d of %d" % (n["JK", 1], n["JK", 0] + n["JK", 1], n["KJ", 1], n["KJ", 0] + n["KJ", 1]))
    if p in OLD:
        [tot[k].update(v) for k, v in row.items()]; pct.update(n)
