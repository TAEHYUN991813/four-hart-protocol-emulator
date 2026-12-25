# Aig.land 의 간단화가 함수를 바꾸지 않는지 무작위 회로의 진리표로 보는 시험
import sys, random; sys.path.insert(0, sys.argv[1])
from core_iso import Aig
r = random.Random(7); bad = 0; saved = 0; total = 0
for t in range(6000):
    g = Aig(); v = [g.input() for _ in range(5)]; tt = {0: 0}; full = (1 << 32) - 1
    for i, x in enumerate(v): tt[x] = sum(1 << k for k in range(32) if k >> i & 1)
    val = lambda l: tt[l & ~1] ^ (full if l & 1 else 0); lits = v + [1]
    for _ in range(60):
        k = r.random(); x, y = r.choice(lits[-12:]) ^ r.randint(0, 1), r.choice(lits) ^ r.randint(0, 1); c = r.choice(v)
        want, f = (val(x) & val(y), lambda: g.land(x, y)) if k < .5 else ((val(c) & val(x)) | (full ^ val(c)) & val(y), lambda: g.mux(c, x, y)) if k < .8 else (val(x) ^ val(y), lambda: g.xor(x, y))
        n = len(g.node); z = f(); total += 1; saved += len(g.node) == n
        for q in range(n, len(g.node)): _, a, b = g.node[q]; tt[2 * q] = val(a) & val(b)
        bad += val(z) != want; lits.append(z)
        if g.mux(c, x, x) != x: bad += 1
        for q in range(n, len(g.node)):
            if 2 * q not in tt: _, a, b = g.node[q]; tt[2 * q] = val(a) & val(b)
print(f'RULES {"PASS" if not bad else "FAIL"} {total} functions in 6000 random circuits, {bad} wrong, {saved} without a new gate')
