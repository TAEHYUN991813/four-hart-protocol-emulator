# 둘째 진단의 VCP 원문을 읽어 옛 순서(P)와 고친 순서(Q)의 C0, U1, 펄스 수, 첫 edge 의 지연을 표로 냄
import re, sys
d = None
print("order    p     C0    U1  pulses  first rise lat  other rise lat   fall lat   first width / others")
for l in open(sys.argv[1]):
    m = re.match(r"CF DBG (\w) C0 (\d+) U1 (\d+)", l)
    if m: d = (m[1], int(m[2]), int(m[3]))
    m = re.match(r"CF RUN P (\d+) H (\d+) UPD (\d+)", l)
    if m: p, h = int(m[1]), int(m[2])
    if l.startswith("CF T ") and d:
        c = [int(x, 16) for x in l.split()[2:]]; e = [c[0]]
        for a, b in zip(c, c[1:]): e.append(e[-1] + (b - a) % 65536)
        r, f = e[0::2], e[1::2]; g = 2 if d[0] == "Q" else 0
        lr = [x - (g + k * p) for k, x in enumerate(r)]; lf = [x - (g + k * p + h) for k, x in enumerate(f)]; w = [b - a for a, b in zip(r, f)]
        print(f"  {d[0]}   {p:5d} {d[1]:6d} {d[2]:5d}   {len(f):3d}       {lr[0]:4d}          {min(lr[1:]):3d}..{max(lr[1:]):3d}       {min(lf):3d}..{max(lf):3d}    {w[0]} / {min(w[1:])}..{max(w[1:])}"); d = None
