# 같은 설정을 여러 번 되풀이한 결과에서 펌웨어마다 답(lo, hi)이 흔들린 폭과 참값과의 차이를 표로 내는 도구
# usage: table_rep.py <file>
import collections, re, sys
R = 50 / 144
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+)")
D = collections.OrderedDict()
for l in open(sys.argv[1]):
    if m := P.match(l): D.setdefault(m[1], collections.OrderedDict()).setdefault((float(m[2]), float(m[3])), []).append((int(m[4]), int(m[5]), int(m[8])))
sd = lambda v: (sum((x - sum(v) / len(v)) ** 2 for x in v) / len(v)) ** 0.5
show = lambda v: " ".join(f"{k:+d}x{n}" for k, n in sorted(collections.Counter(v).items()))
for n, d in D.items():
    print(f"== {n}")
    a = []
    for (t, s), v in d.items():
        lo, hi = [x[0] for x in v], [x[1] for x in v]
        a.append((max(lo) - min(lo), max(hi) - min(hi), sd(lo), sd(hi), max(abs(x - R * (s - t)) for x in lo), max(abs(x - R * s) for x in hi), sum(x[2] for x in v)))
        print(f"  T {t:4.0f} S {s:4.0f} ({t * R:5.2f} clk) n {len(v)}  lower: {show(lo):24s} true {R * (s - t):+7.2f}   upper: {show(hi):24s} true {R * s:+6.2f}")
    c = list(zip(*a))
    print(f"  widest range of the answer {max(c[0])} / {max(c[1])} clocks, mean standard deviation {sum(c[2]) / len(a):.2f} / {sum(c[3]) / len(a):.2f}, farthest from the truth {max(c[4]):.2f} / {max(c[5]):.2f}, places where the chip's map differs from the host's {sum(c[6])}")
