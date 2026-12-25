#!/usr/bin/env python3
# 두 번째 USB 시험의 기록에서 PC 가 낸 edge 가 D+ 와 D- 핀에 몇 ns 늦게 닿는지, 칩이 낸 edge 와 견주어 재는 스크립트
"""usage, from the root of the repository: python3 -I evidence/<this evidence>/pc_edges/pc_edges.py
One sample is 20 ns; one bit of the PC is 83.33 ns and its clock is not ours, so the average of many edges is finer than a sample.
For each packet of the PC the bit clock is fitted to all its edges; the mean distance of the four kinds of edges from that clock is their delay against each other."""
import collections, csv, glob, io, lzma, os, sys
EV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); BIT = 1000 / 12 / 20
OLD = sorted(glob.glob(EV + "/board_int9_*/**/usbfs_first_answer.csv.xz", recursive=True)) + [EV + "/board_witness_20261210/03_usb_full_speed/run1/04_capture_data/usbfs_first_answer.csv"]
NEW = [EV + "/board_usb_reenum2_29a6e79a_20261225/run/04_capture_data/first_answer.csv"]
KIND = ("D+ rise", "D+ fall", "D- rise", "D- fall")

def load(p):
    r = list(csv.reader(io.StringIO((lzma.open(p) if p.endswith(".xz") else open(p, "rb")).read().decode()))); h = [x.strip() for x in r[0]]
    c = [next(i for i, x in enumerate(h) if k in x) for k in ("pad_in", "pad_oe")]
    return [tuple(int(x[i], 16) for i in c) for x in r[1:] if x[0].strip().isdigit()]

def packets(s):
    """lists of (sample, kind) for the edges of each packet the PC sent (our side does not drive); a packet ends after 8 bits without an edge"""
    cur, out, last = [], [], -99
    for i in range(1, len(s)):
        if (s[i][1] | s[i - 1][1]) >> 5 & 3:                                  # the chip drives: the packet of the PC is over
            if len(cur) >= 12: out.append(cur)
            cur, last = [], -99; continue
        for pad, up, dn in ((5, 0, 1), (6, 2, 3)):
            a, b = s[i - 1][0] >> pad & 1, s[i][0] >> pad & 1
            if a != b:
                if i - last > 8 * BIT:
                    if len(cur) >= 12: out.append(cur)
                    cur = []
                cur.append((i, up if b else dn)); last = i
    if len(cur) >= 12: out.append(cur)
    return out

def fit(pk):
    """residuals of every edge from the best bit clock of this packet"""
    t0 = pk[0][0]; best = None
    for f in range(0, 200):
        ph = t0 - 2 + f * 4 / 200; n = [round((t - ph) / BIT) for t, _ in pk]; r = [t - ph - k * BIT for (t, _), k in zip(pk, n)]
        m = sum(r) / len(r); e = sum((x - m) ** 2 for x in r)
        if best is None or e < best[0]: best = (e, [x - m for x in r])
    return best[1]

for name, files in (("7 captures of 2026-11-27 and 2026-12-10", OLD), ("second USB run, 2026-12-25", NEW)):
    d = collections.defaultdict(list); np = 0
    for f in files:
        for pk in packets(load(f)):
            if max(abs(x) for x in fit(pk)) > 2: continue                     # end of packet (both wires low) or noise: not a chain of plain bits
            np += 1
            for (t, k), r in zip(pk, fit(pk)): d[k].append(r * 20)
    m = {k: sum(v) / len(v) for k, v in d.items()}
    print(f"{name}: {np} packets of the PC, " + ", ".join(f"{KIND[k]} {m[k]:+.1f} ns ({len(d[k])})" for k in sorted(m)))
    if len(m) == 4: print(f"  D- against D+: rise {m[2] - m[0]:+.1f} ns, fall {m[3] - m[1]:+.1f} ns")
