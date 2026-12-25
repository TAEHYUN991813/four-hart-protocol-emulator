#!/usr/bin/env python3
# 공개 CI 가 만든 제출 파일과 로컬 v2 제출 파일을 비교하는 스크립트: GDS 는 시각 필드(BGNLIB, BGNSTR)를 지운 뒤, SPEF 는 DATE 줄을 뺀 뒤 해시 비교
import csv, hashlib, struct, sys
a, b, n = sys.argv[1:4]
def gds(p):
    d = bytearray(open(p, "rb").read()); i = c = 0
    while i + 4 <= len(d):
        ln, t = struct.unpack_from(">HH", d, i)
        if ln < 4: break
        if t in (0x0102, 0x0502): d[i + 4:i + ln] = bytes(ln - 4); c += 1
        i += ln
    return hashlib.sha256(d).hexdigest(), c
def spef(p):
    h = hashlib.sha256(); k = 0
    for l in open(p, "rb"):
        if l.startswith(b"*DATE"): k += 1; continue
        h.update(l)
    return h.hexdigest(), k
raw = lambda p: (hashlib.sha256(open(p, "rb").read()).hexdigest(), 0)
bad = 0
for e, f in (("gds", gds), ("oas", raw), ("v", raw), ("lef", raw), ("nom.spef", spef)):
    x, y = f(f"{a}/{n}.{e}"), f(f"{b}/{n}.{e}"); bad += x != y
    print(f"{e:9s} {'SAME' if x == y else 'DIFF'} {x[0][:16]} {y[0][:16]} masked {x[1]} {y[1]}")
m = [dict((r[0], r[1]) for r in csv.reader(open(f"{p}/stats/metrics.csv")) if len(r) > 1) for p in (a, b)]
d = sorted(k for k in set(m[0]) | set(m[1]) if m[0].get(k) != m[1].get(k))
print("metrics", len(m[0]), len(m[1]), "different:", [(k, m[0].get(k), m[1].get(k)) for k in d if not (k.endswith("_s") or "runtime" in k)], "time keys", sum(k.endswith("_s") or "runtime" in k for k in d))
print("CMP_CI", "PASS" if not bad else f"FAIL {bad}"); sys.exit(bad > 0)
