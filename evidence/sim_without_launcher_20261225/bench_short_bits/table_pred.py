# 예측표: 열린 설정 64 개로 상수 둘을 정하고 나머지를 숨긴 설정으로 보아, 판정 도구(judge_fast.py)와 같은 셈으로 펌웨어마다 정리하고 첫 펌웨어와의 차이를 찍는 도구
# usage: table_pred.py <file> ...      every file begins with the 64 open settings of ka_common.py; the wire delays of the board are in the simulation (mf, mr)
import os, re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off (-?\d+) chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+) rx0 (\S+)")
ns = lambda t: t * 1000 / 144; mean = lambda v: sum(v) / len(v); sd = lambda v: (sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)) ** 0.5
D, base = {}, None
for f in sys.argv[1:]:
    B = {}
    for l in open(f):
        if m := P.match(l): B.setdefault(m[1], []).append(((int(m[2]), int(m[3])), int(m[4]), int(m[5]), m[7] == m[8] and m[10] == "00"))
    for n, a in B.items():
        assert [x[0] for x in a[:64]] == K.open_settings(), "the first 64 settings of %s are not the open settings" % f
        c = K.constants([(*x[0], x[1], x[2]) for x in a[:64]]); d = D.setdefault(n, {"c": [], "h": []}); d["c"].append(c)
        d["h"] += [(x, K.errors(x[0], x[1], x[2], c)) for x in a[64:]]
for n, d in D.items():
    h = d["h"]; hi = [ns(e[1] / K.RHO) for _, e in h]; lo = [ns(e[0] / K.RHO) for _, e in h]; far = [max(map(abs, e)) for _, e in h]
    A, B = [abs(x) for x in hi], [abs(x) for x in lo]
    print("== %s: constants %s; %d hidden settings, %d different" % (n, ", ".join("%+.2f %+.2f" % c for c in d["c"]), len(h), len({x[0] for x, _ in h})))
    print("   %s: chip's map = host's map %d of %d; both ends within 2.5 clocks %d of %d" % (n, sum(x[3] for x, _ in h), len(h), sum(f <= K.TOL for f in far), len(h)))
    print("   %s: reading moment, from the upper end: mean |error| %.2f ns (standard error %.2f), largest %.1f ns; from the lower end: %.2f, %.1f ns" % (n, mean(A), sd(A) / len(A) ** .5, max(A), mean(B), max(B)))
    print("   %s: distance from the line [clock]: lower end %+.2f to %+.2f, sd %.2f; upper end %+.2f to %+.2f, sd %.2f" % (n, min(e[0] for _, e in h), max(e[0] for _, e in h), sd([e[0] for _, e in h]), min(e[1] for _, e in h), max(e[1] for _, e in h), sd([e[1] for _, e in h])))
    if base is None: base = (n, A, B)
    else:
        q = [x - y for x, y in zip(A, base[1])]; w = [x - y for x, y in zip(B, base[2])]
        print("   %s minus %s, the %d settings both have: upper end %+.2f ns (95 %% interval %+.2f to %+.2f), lower end %+.2f (%+.2f to %+.2f)" % (n, base[0], len(q), mean(q), mean(q) - 1.96 * sd(q) / len(q) ** .5, mean(q) + 1.96 * sd(q) / len(q) ** .5,
              mean(w), mean(w) - 1.96 * sd(w) / len(w) ** .5, mean(w) + 1.96 * sd(w) / len(w) ** .5))
