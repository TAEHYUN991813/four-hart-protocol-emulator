# 보드 시험의 범위에서 고른 설정들의 결과에서 상수, 직선에서의 거리(표준편차, 최대), 2.5 clock 안의 비율, 기울기를 내고 보드 예측값(c_lo, c_hi)을 셈하는 도구
# usage: table_hid.py <file>      the board values of the launcher (RESULT_known_answer.md) are c_lo -0.62, c_hi -5.94, standard deviation 0.352 / 0.344
import re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_known_answer_20261225")
import ka_common as K
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+)")
D = {}
for l in open(sys.argv[1]):
    if m := P.match(l): D.setdefault(m[1], []).append((float(m[2]), float(m[3]), int(m[4]), int(m[5]), int(m[8])))
sd = lambda v: (sum(x * x for x in v) / len(v)) ** 0.5
base = None
for n, a in D.items():
    c = K.constants([x[:4] for x in a]); base = base or c
    e = [K.errors(x[:2], x[2], x[3], c) for x in a]; lo, hi = [x[0] for x in e], [x[1] for x in e]
    sl = K.slopes([x[:4] for x in a])
    print(f"{n:11s} n {len(a)} maps equal {sum(x[4] == 0 for x in a)}  c_lo {c[0]:+.2f} c_hi {c[1]:+.2f}  sd {sd(lo):.2f} / {sd(hi):.2f}  farthest {max(map(abs, lo)):.2f} / {max(map(abs, hi)):.2f}  within 2.5: {sum(max(abs(x), abs(y)) <= K.TOL for x, y in e)}  slopes {sl[0]:.4f} / {sl[1]:.4f}"
          f"  -> board c_lo {-0.62 + c[0] - base[0]:+.2f}, c_hi {-5.94 + c[1] - base[1]:+.2f}")
