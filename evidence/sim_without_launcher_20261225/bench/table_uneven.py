# 호스트 클록이 고르지 않은 시뮬레이션(jit.txt, pause.txt)에서 두 펌웨어의 답이 고른 클록의 답과 얼마나 다른지 표로 내는 도구
# usage: table_uneven.py <jitter output> <pause output>
import collections, re, sys
P = re.compile(r"^(\S+) (\S+)=(\S+) (\S+)=(\S+) seed=(\d+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off (-?\d+) chip ([0-9a-f]{12}) host ([0-9a-f]{12})")
runs = lambda m: len(re.findall("1+", bin(m & 0xffffffff)[2:]))        # separate blocks of good reads among the 32 coarse rounds
d = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in open(f):
        if m := P.match(l): d[(m[2], float(m[3]), m[4], float(m[5]), m[1])].append((float(m[7]), int(m[9]), int(m[10]), runs(int(m[13], 16)), m[12] == m[13]))
base = {(k[4], T): [sum(x[i] for x in v if x[0] == T) / sum(x[0] == T for x in v) for i in (1, 2)] for k, v in d.items() if k[0] == "pj" and k[1] == k[3] == 0 for T in (150.0, 228.0)}
print("mean answer with an even clock:", {f"{k[0]} T {k[1]:g}": [round(x, 1) for x in v] for k, v in base.items()})
print(f"{'clock':34} {'firmware':10} {'n':>3}  early end moves by   late end moves by    both within 2 clocks   record has gaps   chip's record = host's")
for k in sorted(d, key=lambda k: (k[0], k[2], k[3], k[1], k[4])):
    v = d[k]; a, x, b, y, fw = k
    name = {"pj": f"bit length +-{x:g} ticks, start +-{y:g}", "pz": f"{x:g} ticks longer, {100 * y:g} % of bits"}[a]
    e = [x[1] - base[fw, x[0]][0] for x in v]; h = [x[2] - base[fw, x[0]][1] for x in v]
    print(f"{name:34} {fw:10} {len(v):3}  {min(e):+6.1f} to {max(e):+6.1f}   {min(h):+6.1f} to {max(h):+6.1f}    {sum(abs(p) <= 2 and abs(q) <= 2 for p, q in zip(e, h)):3} of {len(v):<3}            {sum(x[3] > 1 for x in v):3}               {sum(x[4] for x in v):3}")
