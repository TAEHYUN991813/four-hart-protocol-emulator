# 비트 길이 구간 안의 모든 실행에서 펌웨어마다 가장 큰 오차와, 2 와 3 clock 을 넘긴 실행 수를 내는 도구
# usage: table_largest.py <first T> <last T> <file> [file ...]     T in ticks; error = answer minus true end, the larger one of the two ends
import re, sys
R = 50 / 144; lo, hi = float(sys.argv[1]), float(sys.argv[2]); D = {}
for f in sys.argv[3:]:
    for l in open(f):
        if m := re.match(r"(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) ", l):
            t, s = float(m[2]), float(m[3])
            if lo <= t <= hi: D.setdefault(m[1], []).append((max(abs(int(m[4]) - R * (s - t)), abs(int(m[5]) - R * s)), t, s))
for n, v in D.items():
    e, t, s = max(v)
    print(f"{n:13s} T {lo:g} to {hi:g} ticks ({lo * R:.1f} to {hi * R:.1f} clocks): {len(v)} runs, largest error {e:.2f} clocks (T {t:g}, S {s:g}), more than 2 clocks in {sum(x[0] > 2 for x in v)}, more than 3 in {sum(x[0] > 3 for x in v)}")
