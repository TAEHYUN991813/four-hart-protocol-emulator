# run_cmp.py 의 결과에서 펌웨어마다 두 끝의 참값과의 차이, 직선에서의 거리(기존 판정기의 식), 놓인 시각의 폭, 표 일치 수를 표로 내는 도구
# usage: table_cmp.py <file> [-v]
import re, sys, os
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_known_answer_20261225")
import ka_common as K
R = 50 / 144
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+).* low (\S+)\.\.(\S+) up (\S+)\.\.(\S+)$")
D = {}
for l in open(sys.argv[1]):
    m = P.match(l.strip())
    if m: D.setdefault(m[1], []).append((float(m[2]), float(m[3]), int(m[4]), int(m[5]), int(m[8]), *[float(m[i]) for i in range(9, 13)]))
names = list(D)
def rng(v): return f"{min(v):+.2f} .. {max(v):+.2f}"
print("firmware     n  maps  | in range (n): lower end - truth, upper end - truth: mean (min .. max) | constants, largest distance from the line | placement error in the fine rounds: lower, upper")
for n in names:
    a = D[n]; r = [x for x in a if K.allowed(int(x[0]), int(x[1]))]
    el = [x[2] - R * (x[1] - x[0]) for x in r]; eu = [x[3] - R * x[1] for x in r]
    c = K.constants([x[:4] for x in r]); e = [K.errors((x[0], x[1]), x[2], x[3], c) for x in r]
    f = [x for x in r if x[5] < 1e6]
    print(f"{n:11s} {len(a):3d} {sum(x[4] == 0 for x in a):3d}   | ({len(r)}) {sum(el)/len(el):+.2f} ({rng(el)}), {sum(eu)/len(eu):+.2f} ({rng(eu)}) | {c[0]:+.2f} {c[1]:+.2f}, {max(abs(x) for x, y in e):.2f} {max(abs(y) for x, y in e):.2f} | {min(x[5] for x in f):+.2f} .. {max(x[6] for x in f):+.2f}, {min(x[7] for x in f):+.2f} .. {max(x[8] for x in f):+.2f}; widest one setting {max(x[6]-x[5] for x in f):.2f}, {max(x[8]-x[7] for x in f):.2f}")
if "-v" in sys.argv:
    print("\nT, S in host ticks; clocks; then lower/upper end minus truth of every firmware")
    print(" " * 44 + "".join(f"{n:>16s}" for n in names))
    for i, x in enumerate(D[names[0]]):
        t, s = x[0], x[1]
        print(f"T {t:4.0f} S {s:4.0f} = {t*R:6.2f} {s*R:6.2f}  true {R*(s-t):+7.2f} {R*s:+6.2f}{' ' if K.allowed(int(t), int(s)) else '*'} " + "".join(f"  {D[n][i][2]-R*(s-t):+6.2f} {D[n][i][3]-R*s:+6.2f} " for n in names))
    print("* outside the range used on the board")
