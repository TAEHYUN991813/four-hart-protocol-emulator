#!/usr/bin/env python3
# ILA csv 에서 SWD 또는 JTAG 의 선을 뽑아 이름 붙인 VCD 로 쓰는 도구(S1 은 한 표본 늦어 되돌림, 다른 변경 없음)
"""dap_vcd.py <recording.csv> <out.vcd> swd|jtag

SWD: SWCLK = S0 = pad_in[2], SWDIO = S1 = pad_in[3]. JTAG: TCK = S0, TDO = S1, TDI = S2 = pad_in[7],
TMS = S3 = pad_in[4]. S1 passes one flip-flop more and is moved back by one sample. One sample = 20 ns.
"""
import csv
import os
import sys

WIRES = {"S0": 2, "S1": 3, "S2": 7, "S3": 4}
LINES = {"swd": [("SWCLK", "S0"), ("SWDIO", "S1")],
         "jtag": [("TCK", "S0"), ("TMS", "S3"), ("TDI", "S2"), ("TDO", "S1")]}


def main(src, out, item):
    rows = list(csv.reader(open(src)))
    k = [i for i, n in enumerate(rows[0]) if n.startswith("pad_in")][0]
    v = [int(r[k], 16) for r in rows[2:] if len(r) > k]
    sig = {}
    for name, w in LINES[item]:
        b = WIRES[w]
        x = [s >> b & 1 for s in v]
        if w == "S1":
            x = x[1:] + x[-1:]
        sig[name] = x
    ids = {name: chr(33 + i) for i, (name, _) in enumerate(LINES[item])}
    o = ["$comment %s: %d samples, one per 20 ns, from %s $end" % (item, len(v), os.path.basename(src)),
         "$timescale 10 ns $end", "$scope module board $end"]
    o += ["$var wire 1 %s %s $end" % (ids[n], n) for n, _ in LINES[item]]
    o += ["$upscope $end", "$enddefinitions $end"]
    last = {}
    for t in range(len(v)):
        ch = [(n, sig[n][t]) for n, _ in LINES[item] if last.get(n) != sig[n][t]]
        if ch:
            o.append("#%d" % (2 * t))
            for n, x in ch:
                o.append("%d%s" % (x, ids[n]))
                last[n] = x
    open(out, "w").write("\n".join(o) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
