#!/usr/bin/env python3
# 보드 캡처의 칩 출력 enable(uio_oe)·핀 값을 시뮬레이션 VCD 와 clock 마다 견주어, 불일치가 칩 쪽인지 공유 핀의 시험 쪽 구동 구간인지 가르는 진단 도구 (sub2, 12-25)
"""usage: diag_shared_pin.py <tb.vcd> <board capture csv> <t0 hex> [bit]
Clock c = (time - reset release) / 20 ns in the simulation, and ila_ts - t0 on the board (as own_replay_judge_d.py).
For every stored board sample: compares uio_oe (the chip's own enables) with the simulation at c-1..c+1, and for the pin
bit (default: every bit) the pad level; for each pad mismatch it says who drove the pin in the simulation at c:
the chip (uio_oe bit 1), the test side (ext_oe bit 1), both, or nobody (pull-up)."""
import bisect, csv, sys

vcd, cap, t0 = sys.argv[1], sys.argv[2], int(sys.argv[3], 16)
want = {"uio_oe", "uio_out", "bus", "ext_oe", "ext_out", "rst_n", "uio_in"}
ids, cur, ser = {}, {}, {n: [] for n in want}
t = 0
with open(vcd) as f:
    scope = 0
    for line in f:
        if line.startswith("$var"):
            p = line.split()
            if p[4] in want and p[3] not in ids and scope == 1:
                ids[p[3]] = p[4]
        elif line.startswith("$scope"):
            scope += 1
        elif line.startswith("$upscope"):
            scope -= 1
        elif line.startswith("#"):
            t = int(line[1:])
        elif line[:1] == "b":
            v, i = line[1:].split()
            if i in ids:
                ser[ids[i]].append((t, int(v.replace("x", "1").replace("z", "1"), 2)))
        elif line[:1] in "01xz" and line[1:].strip() in ids:
            ser[ids[line[1:].strip()]].append((t, 1 if line[0] in "1xz" else 0))
unit = 1e-12   # cocotb VCD timescale 1 ps
trst = next(tt for tt, v in ser["rst_n"] if v == 1)
per = int(20e-9 / unit)


def at(name, c):
    s = ser[name]; tt = trst + c * per + per // 2       # mid-clock, after the edge's changes settle
    k = bisect.bisect_right([x[0] for x in s], tt) - 1
    return s[k][1] if k >= 0 else 0


rows = list(csv.reader(open(cap)))
h = rows[0]; d = rows[2:]
col = lambda n: next(i for i, x in enumerate(h) if x.startswith(n + "["))
cp, co, ct = col("uio_in"), col("uio_oe"), col("ila_ts")   # the pins as the chip reads them, the column the judge uses
bits = [int(sys.argv[4])] if len(sys.argv) > 4 else range(8)
oe_bad = pad_bad = 0; who = {}; first_oe = None
for r in d:
    c = ((int(r[ct], 16) - t0) & 0xFFFFFFFF)
    if c >= 1 << 31 or c < 0: continue
    boe = int(r[co], 16); bpad = int(r[cp], 16)
    if not any(at("uio_oe", c + k) == boe for k in (-1, 0, 1)):
        oe_bad += 1; first_oe = first_oe or (c, "%02x" % boe, "%02x" % at("uio_oe", c))
    for b in bits:
        if not any((at("uio_in", c + k) >> b & 1) == (bpad >> b & 1) for k in (-1, 0, 1)):
            pad_bad += 1
            ch = at("uio_oe", c) >> b & 1; te = at("ext_oe", c) >> b & 1
            k = "chip" if ch and not te else "test side" if te and not ch else "both" if ch and te else "nobody (pull-up)"
            who[(b, k)] = who.get((b, k), 0) + 1
print("SAMPLES %d; uio_oe differs from the simulation (+-1 clock) in %d%s" % (len(d), oe_bad, "" if not first_oe else ", first at clock %d board %s sim %s" % first_oe))
print("PAD mismatches %d, by who drove the pin in the simulation: %s" % (pad_bad, ", ".join("bit %d %s %d" % (b, k, n) for (b, k), n in sorted(who.items()))))
