# 보드 예측표: 보드 시험의 범위에서 무작위로 고른 설정들의 결과를 보드의 판정기와 같은 셈(상수, 2.5 clock, 읽는 순간의 추정)으로 펌웨어마다 정리하는 도구
# usage: table_pred.py <hid file> ...      the first 64 settings of the first file stand for the open settings: only they make the two constants
import re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_known_answer_20261225")
import ka_common as K
N = r"([+-][\d.]+)"
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off (-?\d+) chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+) rx0 (\S+) \| place min " + N + " max " + N + ".* low " + N + r"\.\." + N + " up " + N + r"\.\." + N)
D = {}
for f in sys.argv[1:]:
    for l in open(f):
        if m := P.match(l): D.setdefault(m[1], []).append(((int(m[2]), int(m[3])), int(m[4]), int(m[5]), m[7] == m[8] and m[10] == "00", *[float(m[i]) for i in range(11, 17)]))
ns = lambda t: t * 1000 / 144
base = None
for n, a in D.items():
    c = K.constants([(*x[0], x[1], x[2]) for x in a[:64]]); base = base or c; h = a[64:]
    e = [K.errors(x[0], x[1], x[2], c) for x in h]; g = [K.guess(x[1], x[2], c) for x in h]
    ds = [ns(abs(b[1] - x[0][1])) for b, x in zip(g, h)]; dt = [ns(abs(b[0] - x[0][0])) for b, x in zip(g, h)]
    far = [max(abs(x), abs(y)) for x, y in e]; sd = lambda v: (sum((x - sum(v) / len(v)) ** 2 for x in v) / len(v)) ** 0.5
    print(f"== {n}: constants from 64 settings c_lo {c[0]:+.2f} c_hi {c[1]:+.2f} -> board c_lo {-0.62 + c[0] - base[0]:+.2f} c_hi {-5.94 + c[1] - base[1]:+.2f}; {len(h)} others, {len(set(x[0] for x in h))} different")
    print(f"   chip map = host map {sum(x[3] for x in h)}/{len(h)}; both ends within 2.5 clocks {sum(K.matches(x[0], x[1], x[2], c) for x in h)}/{len(h)}")
    print(f"   read moment error: mean |e| {sum(ds) / len(ds):.1f} ns, max {max(ds):.1f} ns; bit length: mean {sum(dt) / len(dt):.1f}, max {max(dt):.1f}")
    print(f"   distance from the line [clock]: lower {min(x for x, _ in e):+.2f}..{max(x for x, _ in e):+.2f} sd {sd([x for x, _ in e]):.2f}; upper {min(y for _, y in e):+.2f}..{max(y for _, y in e):+.2f} sd {sd([y for _, y in e]):.2f}; beyond 1.5: {sum(x > 1.5 for x in far)}, beyond 2.0: {sum(x > 2 for x in far)}, farthest {max(far):.2f}")
    print(f"   placed minus wanted [clock]: all 48 rounds {min(x[4] for x in a):+.2f}..{max(x[5] for x in a):+.2f}; rounds at the lower end {min(x[6] for x in a):+.2f}..{max(x[7] for x in a):+.2f}, at the upper end {min(x[8] for x in a):+.2f}..{max(x[9] for x in a):+.2f}")
