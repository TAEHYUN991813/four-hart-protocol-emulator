# 시뮬레이션에서 칩이 찾은 창의 양 끝을 직선 모형(ka_common.py)과 견주어 거리의 분포를 찍는 도구. 사용: summary.py <로그 ...>
import re, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K
P = re.compile(r"KA SIM T (\d+) S (\d+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+)")
rows, out, maps = [], [], 0
for f in sys.argv[1:]:
    for l in open(f, errors="replace"):
        if m := P.search(l):
            t, s, lo, hi = map(int, m.groups()[:4]); maps += m.group(5) == m.group(6)
            (rows if K.allowed(t, s) else out).append((t, s, lo, hi))
rows, out = sorted(set(rows)), sorted(set(out))
c = K.constants(rows)
print("inside the range of the experiment: %d settings, constants c_lo %+.2f c_hi %+.2f clocks" % (len(rows), *c))
for t, s, lo, hi in rows: print("  T %3d S %3d  lo %+3d hi %+3d  distance %+.2f %+.2f" % (t, s, lo, hi, *K.errors((t, s), lo, hi, c)))
e = [K.errors((t, s), lo, hi, c) for t, s, lo, hi in rows]
print("largest distance: lower end %.2f, upper end %.2f clocks (limit of the experiment %.1f)" % (max(abs(x) for x, y in e), max(abs(y) for x, y in e), K.TOL))
print("outside the range (not used):")
for t, s, lo, hi in out: print("  T %3d S %3d  lo %+3d hi %+3d  distance %+.2f %+.2f" % (t, s, lo, hi, *K.errors((t, s), lo, hi, c)))
print("chip map equal to the host's map in %d of %d searches" % (maps, len(rows) + len(out)))
