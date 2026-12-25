#!/usr/bin/env python3
# 공유 핀 행의 가린 판정: 칩의 출력 enable(uio_oe)은 저장된 표본마다, 핀 값(uo_out, uio_in)은 양쪽이 함께 모는 구간의 그 bit 만 빼고 기대값과 견주는 판정기 (sub2, 12-25)
"""usage: judge_masked.py <job> <board csv> <expect json> <mask json> --t0-ts HEX [--run ID]
Board clock of a sample = ila_ts - t0 (as own_replay_judge_d.py). For every stored sample with 5 <= clock < end_clk:
  oe:  the board uio_oe must equal the simulation's uio_oe at clock-1, clock or clock+1;
  pin: uo_out and uio_in must equal the expected state at clock-1, clock or clock+1, except the bits of a mask interval
       that holds the clock (both sides drive those bits there; the replayer cannot reproduce the simulation's wired AND).
PASS: no oe mismatch, no pin mismatch, and at least 98 % of the expected states seen at least once; a state that differs from
the one before it only in masked bits is not counted (it cannot be seen).
Prints one line: ALLPROTO <fw> BOARD_MASKED_JUDGE:PASS|FAIL run=<id> ... and one MASKED_INFO json line."""
import bisect, csv, json, sys

a = sys.argv[1:]
job, cap, ej, mj = a[:4]
t0 = int(a[a.index("--t0-ts") + 1], 16); run = a[a.index("--run") + 1] if "--run" in a else job
E = json.load(open(ej)); M = json.load(open(mj))
st = [(c, int(s, 16)) for c, s in E["steps"]]; sc = [c for c, _ in st]
oe = [(c, int(h, 16)) for c, h in M["oe"]]; oc = [c for c, _ in oe]
mk = M["mask"]; mc = [x[0] for x in mk]


def at(steps, keys, c):
    k = bisect.bisect_right(keys, c) - 1
    return steps[k][1] if k >= 0 else None


def maskbits(c):
    k = bisect.bisect_right(mc, c) - 1
    return mk[k][2] if k >= 0 and c < mk[k][1] else 0


rows = list(csv.reader(open(cap))); h = rows[0]
col = lambda n: next(i for i, x in enumerate(h) if x.startswith(n + "["))
cu, ci, co, ct = col("uo_out"), col("uio_in"), col("uio_oe"), col("ila_ts")
end = min(E.get("end_clk", 1 << 40), M["end_clk"])
judged = oe_bad = pin_bad = 0; seen = set(); first = []
for r in rows[2:]:
    c = (int(r[ct], 16) - t0) & 0xFFFFFFFF
    if c >= 1 << 31 or c < 5 or c >= end: continue
    judged += 1
    boe = int(r[co], 16); bpin = (int(r[cu], 16) << 8) | int(r[ci], 16)
    if not any(at(oe, oc, c + d) == boe for d in (-1, 0, 1)):
        oe_bad += 1; first.append([c, "oe", "%02x" % boe, "%02x" % at(oe, oc, c)])
    m = maskbits(c); keep = 0xFFFF & ~m        # mask bits are uio (low byte) bits
    ok = False
    for d in (-1, 0, 1):
        e = at(st, sc, c + d)
        if e is not None and (e & keep) == (bpin & keep):
            ok = True; seen.add(bisect.bisect_right(sc, c + d) - 1); break
    if not ok:
        pin_bad += 1; first.append([c, "pin", "%04x" % bpin, "%04x" % (at(st, sc, c) or 0), "%02x" % m])
vis = [i for i in range(len(st)) if i == 0 or (st[i][1] ^ st[i - 1][1]) & 0xFFFF & ~maskbits(st[i][0])]   # a state that changes only masked bits cannot be seen
seen &= set(vis); n = len(vis); frac = len(seen) / n if n else 0
v = "PASS" if oe_bad == 0 and pin_bad == 0 and frac >= 0.98 else "FAIL"
print("ALLPROTO %s BOARD_MASKED_JUDGE:%s run=%s states=%d/%d judged=%d oe_mismatch=%d pin_mismatch=%d masked_clocks=%d" % (
    job, v, run, len(seen), n, judged, oe_bad, pin_bad, sum(b - a for a, b, _ in mk)))
print("MASKED_INFO " + json.dumps({"first": sorted(first)[:5], "states_seen": len(seen), "states": n, "judged": judged}))
