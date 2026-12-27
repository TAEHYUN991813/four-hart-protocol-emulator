#!/usr/bin/env python3
# 빠른 프로토콜 예제 재생의 기록에서 칩의 변화를 방향별로 다시 세는 스크립트
"""usage: python3 recount.py <run folder>   (it has run_main/<row>/{truth.json,partner.log,computer.log})

A second count, written apart from tools/replay.py. It does not judge; it says how late falls and rises come.
f2, fp: the chip's changes against its text, time 0 = the first fall of the answer that was heard. A change of the text
        counts as seen when the wire has a change of the same direction 30 ns before it to 100 ns after it, each used
        once. Two changes of one direction are 130 ns apart or more in both texts, so no change fits two places.
fs:     each change of ND against the last rise of CLK before it, up to the rise of SEL."""
import json
import statistics as st
import sys
from pathlib import Path

TICK = 1000 / 170
root = Path(sys.argv[1]) / "run_main"


def exchanges(row):
    for line in (row / "partner.log").read_text().splitlines():
        if line.startswith("r "):
            f = line.split()
            e = [(int(a) * TICK, int(b)) for a, b in (x.split(":") for x in f[10:])]
            yield int(f[7]), e[:int(f[8])], e[int(f[8]):]


late, want_n, high, read, own, wrong = {}, {}, {}, {}, {}, {}
for row in sorted(root.iterdir()):
    t = json.loads((row / "truth.json").read_text())
    p = t["id"]
    got = "".join(l.split()[2] for l in (row / "computer.log").read_text().splitlines() if l[0] in "RTZ" and l.split()[2] != "-")
    read.setdefault(p, []).append(got == t["report"])
    for (worst, w0, w1), w in zip(exchanges(row), t["want"]):
        own[p] = max(own.get(p, 0), worst)
        if p == "fs":
            for u, v in w1:
                before = [r for r in w["rises"] if r <= u]
                if before and u < w["end"]:
                    late.setdefault((p, "W1", v), []).append(u - before[-1])
            for r, b in zip(w["rises"], w["bits"]):
                level = ([1] + [v for u, v in w1 if u <= r + w["half"]])[-1]
                k = wrong.setdefault("fs", [0, 0])
                k[0] += level != b
                k[1] += 1
            continue
        if not any(w["edges"]):
            continue
        wires = [[x for x in s if x[0] > w.get("after", 0)] for s in (w0, w1)]
        ref = wires[0] if w["edges"][0] else wires[1]
        zero = next(u for u, v in ref if v == 0)
        for k in (0, 1):
            left = [(u - zero, v) for u, v in wires[k]]
            for at, v in w["edges"][k]:
                if at == w.get("slow"):
                    continue
                key = (p, "W%d" % k, v)
                want_n[key] = want_n.get(key, 0) + 1
                near = [x for x in left if x[1] == v and -30 <= x[0] - at <= 100]
                if near:
                    x = min(near, key=lambda x: abs(x[0] - at))
                    left.remove(x)
                    late.setdefault(key, []).append(x[0] - at)
            if p == "f2" and k == 1:
                h = high.setdefault(p, [0, 0])
                h[0] += sum(v for _, v in wires[k])
                h[1] += sum(v for _, v in w["edges"][k])

for p in ("f2", "fs", "fp"):
    print("CHIP_READ %s right in %d of %d replays" % (p, sum(read[p]), len(read[p])))
print("OWN_EDGES worst " + " ".join("%s=%d" % x for x in sorted(own.items())) + " ticks of %.2f ns" % TICK)
for key in sorted(late):
    x = late[key]
    lo, hi = (40, 125) if key[0] == "fs" else (-15, 15)
    out = sum(not lo <= u <= hi for u in x)
    print("LATE %s %s %s seen=%d of %s median=%.0f from %.0f to %.0f ns outside=%d" % (
        key[0], key[1], "rise" if key[2] else "fall", len(x), want_n.get(key, "-"), st.median(x), min(x), max(x), out))
for w in (("f2", "W1"), ("fp", "W0"), ("fp", "W1")):
    x = late[w + (0,)] + late[w + (1,)]
    print("SPREAD %s %s %.0f ns; a time 0 that fits all changes exists up to 30 ns" % (w + (max(x) - min(x),)))
print("F2_HIGHS W1 seen %d of %d" % tuple(high["f2"]))
print("FS_BITS wrong at the falling edge of CLK %d of %d" % tuple(wrong["fs"]))
