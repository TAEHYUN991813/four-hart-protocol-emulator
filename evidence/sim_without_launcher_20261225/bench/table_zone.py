# 회차별 출력(RND 줄)에서 자리(off)의 구간마다 비트가 놓인 시각의 오차 범위와 한 회차 안의 폭, 같은 자리를 모든 씨앗으로 모은 폭을 내는 도구
# usage: table_zone.py <file>
import collections, re, sys
P = re.compile(r"^(\S+) RND\s+(\d+) off\s+([+-]?\d+) .*place ([+-][\d.]+)\.\.([+-][\d.]+)")
Q = re.compile(r"^(\S+) KA SIM T (\S+)")
Z = [("off <= -3", lambda o: o <= -3), ("-2 .. 9", lambda o: -2 <= o <= 9), ("off >= 10", lambda o: o >= 10)]
D, buf = collections.OrderedDict(), []
for l in open(sys.argv[1]):
    if m := P.match(l): buf.append((m[1], int(m[3]), float(m[4]), float(m[5])))
    elif m := Q.match(l):
        for n, o, a, b in buf: D.setdefault(n, collections.OrderedDict()).setdefault((float(m[2]), o), []).append((a, b))
        buf = []
for n, d in D.items():
    print("==", n)
    for name, f in Z:
        v = {k: x for k, x in d.items() if f(k[1])}
        if not v: continue
        a = [x for k in v for x in v[k]]
        w = {k: max(b for _, b in x) - min(a for a, _ in x) for k, x in v.items()}
        k = max(w, key=w.get)
        print(f"  {name:10s} rounds {len(a):5d}  placement error {min(x[0] for x in a):+.2f} .. {max(x[1] for x in a):+.2f}  widest within one (T, off) over the seeds {w[k]:.2f} (T {k[0]:.0f}, off {k[1]:+d}), median {sorted(w.values())[len(w) // 2]:.2f}")
