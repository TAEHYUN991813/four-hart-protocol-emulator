# 비트 길이마다 읽는 순간 S 를 여러 자리에 둔 결과에서, 양 끝을 못 찾은 설정과 오차의 범위를 펌웨어마다 내는 도구
# usage: table_grid.py <file> [limit in clocks, 3.5]
import re, sys
R = 50 / 144; LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 3.5
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) .* n_diff (\d+)")
D = {}
for l in open(sys.argv[1]):
    if m := P.match(l):
        t, s = float(m[2]), float(m[3]); D.setdefault(m[1], {}).setdefault(t, []).append((s, int(m[4]) - R * (s - t), int(m[5]) - R * s, int(m[6])))
for n, d in D.items():
    print("==", n)
    for t in sorted(d, reverse=True):
        v = d[t]; bad = [x for x in v if max(abs(x[1]), abs(x[2])) > LIM or x[3]]
        ok = [x for x in v if x not in bad]
        print(f"  T {t:4.0f} = {t * R:5.2f} clocks: right {len(ok)}/{len(v)}" + (f", errors lower {min(x[1] for x in ok):+.1f}..{max(x[1] for x in ok):+.1f} upper {min(x[2] for x in ok):+.1f}..{max(x[2] for x in ok):+.1f}" if ok else "") + ("; wrong at S/T " + ", ".join(f"{x[0] / t:.2f} ({x[1]:+.1f}/{x[2]:+.1f})" for x in bad) if bad else ""))
