#!/usr/bin/env python3
# 가린 판정의 대조군 두 가지를 시뮬레이션 자료만으로 만드는 도구: 칩이 혼자 모는 구간의 값 한 bit 를 뒤집은 기대값, uio_oe 를 2 clock 늦춘 가리개 (sub2, 12-25)
"""usage: make_masked_negs.py <expect json> <mask json> <out expect negbit json> <out mask oe2 json>
negbit: of the changes of the expected state at clocks outside every mask interval and at least 10 clocks from one, the
        middle one; the bit that changes there (lowest such bit) keeps its old value for 3 clocks more. Judged against it,
        the board capture must FAIL (a pin mismatch the masked judge sees).
oe2:    the simulation's uio_oe steps moved 2 clocks later (the judge allows 1). Judged with it, the capture must FAIL."""
import bisect, json, sys

ej, mj, on, om = sys.argv[1:5]
E = json.load(open(ej)); M = json.load(open(mj))
st = [(c, int(s, 16)) for c, s in E["steps"]]
mk = M["mask"]; mc = [x[0] for x in mk]


def near_mask(c, g=10):
    k = bisect.bisect_right(mc, c + g) - 1
    return k >= 0 and mk[k][1] + g > c


cand = [(i, c) for i, (c, s) in enumerate(st) if i > 0 and c > 200 and not near_mask(c)]
if not cand: sys.exit("MASKED_NEG_STOP no change outside the mask")
i, c0 = cand[len(cand) // 2]
d = st[i][1] ^ st[i - 1][1]; b = (d & -d).bit_length() - 1; m = 1 << b
new = []
for k, (c, s) in enumerate(st):
    n = st[k + 1][0] if k + 1 < len(st) else 1 << 60
    for a, z, x in ((c, min(n, c0), 0), (max(c, c0), min(n, c0 + 3), m), (max(c, c0 + 3), n, 0)):
        if a < z and (not new or new[-1][1] != s ^ x): new.append((a, s ^ x))
name = "uo_out[%d]" % (b - 8) if b >= 8 else "uio[%d]" % b
json.dump(dict(E, job=E["job"] + "_negbit", neg="change of %s at clock %d comes 3 clocks later (outside the mask)" % (name, c0),
               steps=[[c, "%04x" % s] for c, s in new], n_steps=len(new)), open(on, "w"))
M2 = dict(M, oe=[[c + 2, h] for c, h in M["oe"]], neg="uio_oe steps 2 clocks later")
json.dump(M2, open(om, "w"))
print("MASKED_NEG %s: change of %s at clock %d 3 clocks later; uio_oe 2 clocks later (%d steps)" % (E["job"], name, c0, len(M["oe"])))
