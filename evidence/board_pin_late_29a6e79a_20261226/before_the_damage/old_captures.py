#!/usr/bin/env python3
# 손상(2026-12-22) 전의 ILA 기록 여섯 개에서 J55-8 과 J87-4 가 칩의 출력을 몇 표본 뒤에 따랐는지 세는 스크립트
"""usage: python3 -I old_captures.py [folder of the *.csv.gz files]
Every change of the chip's output while the pin is driven is counted; one sample is 20 ns.
J55-8 (pad 7) carries P2 in all six captures. J87-4 (pad 4) carries P3 in the captures b1_* and P0 in the captures regress_*."""
import collections, csv, glob, gzip, os, sys
d = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
fmt = lambda c: "{" + " ".join("%s:%d" % (k, c[k]) for k in sorted(c, key=str)) + "}"
for pin, pad, out in (("J55-8", 7, lambda f: 2), ("J87-4", 4, lambda f: 3 if f.startswith("b1_") else 0)):
    tot = {1: collections.Counter(), 0: collections.Counter()}
    for p in sorted(glob.glob(os.path.join(d, "*.csv.gz"))):
        r = csv.reader(gzip.open(p, "rt")); h = next(r); next(r); u = out(os.path.basename(p))
        col = [next(i for i, n in enumerate(h) if n.strip().startswith(k + "[")) for k in ("pad_in", "pad_oe", "uio_out")]
        s = [tuple(int(x[i], 16) for i in col) for x in r if len(x) == len(h)]
        c = {1: collections.Counter(), 0: collections.Counter()}
        for i in range(1, len(s) - 6):
            a, b = s[i - 1], s[i]
            if (a[1] & b[1]) >> pad & 1 and (a[2] ^ b[2]) >> u & 1:
                y = b[2] >> u & 1; c[y][next((k for k in range(6) if s[i + k][0] >> pad & 1 == y), None)] += 1
        print("%s %-62s rises %-7s falls %s" % (pin, os.path.basename(p), fmt(c[1]), fmt(c[0])))
        for y in (0, 1): tot[y].update(c[y])
    print("%s ALL rises %s falls %s" % (pin, fmt(tot[1]), fmt(tot[0])))
