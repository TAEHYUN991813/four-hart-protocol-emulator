#!/usr/bin/env python3
# 시뮬레이션 VCD 에서 칩(uio_oe)과 시험 쪽(ext_oe)이 같은 핀을 동시에 enable 하는 clock 과, 그때 두 값이 다른 clock 을 세는 검사 (sub2, 12-25; rffe·sbw 보드 FAIL 의 원인 조건)
"""usage: overlap_check.py <tb.vcd> <job>   -> one line: OVERLAP <job> clocks <n> differ <n> bits {...}
Counts, from the reset release on, every 20 ns clock (sampled mid-clock) where uio_oe & ext_oe != 0, and among them where
uio_out and ext_out differ on an overlapping bit. A row with differ > 0 is a shared pin driven both ways at once, which the
replayer bit does not reproduce as the simulation's wired AND (093_rffe, 095_sbw on board_rest1 run 1)."""
import sys

vcd, job = sys.argv[1:3]
want = {"uio_oe", "uio_out", "ext_oe", "ext_out", "rst_n"}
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
trst = next((tt for tt, v in ev if v["rst_n"] == 1), None)
if trst is None: sys.exit("OVERLAP %s ERROR no reset release" % job)
per = 20000; k = 0; ov = df = 0; bits = {}
c = 0
while True:
    tt = trst + c * per + per // 2
    while k + 1 < len(ev) and ev[k + 1][0] <= tt: k += 1
    if k + 1 >= len(ev) and tt > ev[-1][0] + per: break
    v = ev[k][1]; o = v["uio_oe"] & v["ext_oe"]
    if o:
        ov += 1; d = (v["uio_out"] ^ v["ext_out"]) & o
        if d:
            df += 1
            for b in range(8):
                if d >> b & 1: bits[b] = bits.get(b, 0) + 1
    c += 1
print("OVERLAP %s clocks %d differ %d bits %s" % (job, ov, df, dict(sorted(bits.items()))))
