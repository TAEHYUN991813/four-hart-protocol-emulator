# 빠르기 스캔에서 비트 길이 구간마다 두 끝의 오차 범위와, 한도(3, 4 clock)를 넘긴 실행 수를 내는 도구
# usage: table_fast.py <file> ...
import re, sys
R = 50 / 144
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+)")
D = {}
for f in sys.argv[1:]:
    for l in open(f):
        if m := P.match(l): D.setdefault(m[1], []).append((float(m[2]), int(m[4]) - R * (float(m[3]) - float(m[2])), int(m[5]) - R * float(m[3]), int(m[8])))
B = [(104, 200), (80, 103), (66, 79), (56, 65), (46, 55), (44, 45), (38, 43)]
for n, a in D.items():
    print("==", n)
    for lo, hi in B:
        v = [x for x in a if lo <= x[0] <= hi]
        if not v: continue
        e = [max(abs(x[1]), abs(x[2])) for x in v]
        print(f"  T {lo:3d}..{hi:3d} ticks ({lo * R:5.2f}..{hi * R:5.2f} clocks) runs {len(v):3d}: lower {min(x[1] for x in v):+6.2f}..{max(x[1] for x in v):+6.2f}  upper {min(x[2] for x in v):+6.2f}..{max(x[2] for x in v):+6.2f}  beyond 3 clocks {sum(x > 3 for x in e):3d}, beyond 4 {sum(x > 4 for x in e):3d}, maps differ {sum(x[3] > 0 for x in v)}")
