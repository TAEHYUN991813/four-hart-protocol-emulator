#!/usr/bin/env python3
# 시뮬레이션 VCD 에서 칩과 시험 쪽이 같은 핀을 함께 모는 구간(가리개)과 칩의 출력 enable(uio_oe) 기대값을 뽑는 도구: 공유 핀 행의 가린 판정용 (sub2, 12-25)
"""usage: contention_mask.py <tb.vcd> <job> <out.json> [--guard N]
mask: [[c0, c1, bits], ...] clocks c0 <= c < c1 in which uio_oe & ext_oe != 0 (both drive), widened by N clocks (default 2)
      on each side; bits = the overlapping bits. oe: [[c, 'hh'], ...] the chip's uio_oe from clock c on.
Clock c = (time - reset release) / 20 ns, sampled mid-clock, as own_replay_expect_e.py and the judges count."""
import json, sys

vcd, job, out = sys.argv[1:4]
G = int(sys.argv[sys.argv.index("--guard") + 1]) if "--guard" in sys.argv else 2
want = {"uio_oe", "ext_oe", "rst_n"}
ids, val, ev = {}, {n: 0 for n in want}, []
t = 0; scope = 0
with open(vcd) as f:
    for line in f:
        if line.startswith("$var"):
            p = line.split()
            if p[4] in want and scope == 1 and p[3] not in ids: ids[p[3]] = p[4]
        elif line.startswith("$scope"): scope += 1
        elif line.startswith("$upscope"): scope -= 1
        elif line.startswith("$enddefinitions"): break
    for line in f:
        if line[0] == "#":
            ev.append((t, dict(val))); t = int(line[1:])
        elif line[0] == "b":
            v, i = line[1:].split()
            if i in ids: val[ids[i]] = int(v.replace("x", "0").replace("z", "0"), 2)
        elif line[0] in "01xz":
            i = line[1:].strip()
            if i in ids: val[ids[i]] = 1 if line[0] == "1" else 0
    ev.append((t, dict(val)))
trst = next(tt for tt, v in ev if v["rst_n"] == 1)
per = 20000; k = 0; c = 0; raw = []; oe = []
while True:
    tt = trst + c * per + per // 2
    while k + 1 < len(ev) and ev[k + 1][0] <= tt: k += 1
    if tt > ev[-1][0] + per: break
    v = ev[k][1]
    o = v["uio_oe"] & v["ext_oe"]
    if o: raw.append((c, o))
    h = "%02x" % v["uio_oe"]
    if not oe or oe[-1][1] != h: oe.append([c, h])
    c += 1
mask = []
for cc, o in raw:
    a, b = cc - G, cc + 1 + G
    if mask and a <= mask[-1][1]:
        mask[-1][1] = max(mask[-1][1], b); mask[-1][2] |= o
    else:
        mask.append([a, b, o])
json.dump({"job": job, "guard": G, "end_clk": c, "mask": mask, "oe": oe}, open(out, "w"))
print("MASK %s intervals %d clocks %d (both-drive clocks %d, guard %d); oe steps %d" % (job, len(mask), sum(b - a for a, b, _ in mask), len(raw), G, len(oe)))
