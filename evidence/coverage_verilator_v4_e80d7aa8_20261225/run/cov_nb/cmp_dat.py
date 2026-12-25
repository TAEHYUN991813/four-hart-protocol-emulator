# 두 PC 에서 잰 Verilator coverage.dat 를 견주는 검사: 점의 이름과 횟수가 같은지만 세어 알리고 coverage 수치는 출력하지 않음
# 사용법: cmp_dat.py <한쪽 out 폴더> <다른 쪽 out 폴더> <run> [run ...]
import re, sys
PRE = re.compile(r"/[^\x01\x02' ]*?/w[0-9]+/")
LINE = re.compile(r"^C '(.*)' (\d+)\s*$", re.S)
def load(p):
    d, bad = {}, 0
    for l in open(p, encoding="latin1"):
        m = LINE.match(l)
        if not m:
            bad += not l.startswith("#")
            continue
        k = PRE.sub("", m.group(1))
        d[k] = d.get(k, 0) + int(m.group(2))
    return d, bad
a, b, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
ok = True
for r in runs:
    x, bx = load(f"{a}/{r}.dat"); y, by = load(f"{b}/{r}.dat")
    only = len(x.keys() ^ y.keys()); diff = sum(1 for k in x.keys() & y.keys() if x[k] != y[k])
    same = only == 0 and diff == 0 and len(x) > 1000 and bx == by == 0
    ok &= same
    print(f"{r}: 점 {len(x)}/{len(y)}, 한쪽에만 있는 점 {only}, 횟수가 다른 점 {diff}, 읽지 못한 줄 {bx}/{by} -> {'SAME' if same else 'DIFFERENT'}")
print("NB_HOST_CHECK", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
