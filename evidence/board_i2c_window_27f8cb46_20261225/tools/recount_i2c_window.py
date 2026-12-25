#!/usr/bin/env python3
# I2C 창 시험의 원문 줄(SWEEP, AUTO, COUNT)만 읽어 판정기 없이 다시 세는 스크립트: 예측은 분주값에서 바로 계산함
"""usage: python3 -I recount_i2c_window.py <folder with 03_logs> [figure data out.tsv]
Reads 03_logs/i2cw_run*.txt, i2cw_c1.txt and i2cw_c2.txt. Shares no code with the judge, the board program or make_plan.py."""
import glob, os, re, sys
from collections import Counter, defaultdict
from fractions import Fraction as F
L = os.path.join(sys.argv[1], "03_logs")
text = "".join(open(p).read() for p in sorted(glob.glob(L + "/i2cw_run*.txt")))
sweep = {int(d): s for d, s in re.findall(r"^SWEEP (\d+) 4 -128 ([0-4]{255})$", text, re.M)}
auto = defaultdict(list)
for m in re.finditer(r"^AUTO (\d+) (\d+) ([0-9a-f]{12}) ([0-9a-f]{12}) (-?\d+) (-?\d+) (-?\d+) (\d+\.\d+) (\d) (\d)$", text, re.M):
    g = m.groups(); auto[int(g[0])].append((g[2], g[3], int(g[4]), int(g[5]), float(g[7]), g[8] + g[9]))
rate = {int(d): int(hz) for d, hz in re.findall(r"^INIT (\d+) BM_INIT OK ref 299999997 scl asked \d+ got (\d+)$", text, re.M)}
ends, holes = {}, 0
for d, s in sweep.items():                      # the longest stretch of 4s
    stretch = max(re.finditer(r"4+", s), key=lambda m: m.end() - m.start()); ends[d] = (stretch.start() - 128, stretch.end() - 1 - 128); holes += len(re.findall(r"4+", s)) - 1
rule = {d: (-F(4 * d, 6) - F(3, 2), -F(4 * d, 6) - F(3, 2) + F(22 * d, 6) - 1) for d in ends}
lo_err = {d: float(ends[d][0] - rule[d][0]) for d in ends}; hi_in = [d for d in ends if rule[d][1] < 126]; hi_err = {d: float(ends[d][1] - rule[d][1]) for d in hi_in}
print("SCL rates %d, from %.1f to %.1f kHz; searches of the chip %d (%s a rate)" % (len(ends), min(rate.values()) / 1e3, max(rate.values()) / 1e3, sum(map(len, auto.values())), sorted({len(v) for v in auto.values()})))
print("host's sweep: %d offsets a rate, other stretches of right reads %d" % (len(next(iter(sweep.values()))), holes))
print("lower end, sweep minus rule -(4*D/6)-1.5: %.2f to %.2f clocks; upper end within the sweep at %d rates: %s" % (min(lo_err.values()), max(lo_err.values()), len(hi_in), "%.2f to %.2f clocks" % (min(hi_err.values()), max(hi_err.values())) if hi_err else "-"))
dl = Counter(a[2] - ends[d][0] for d, v in auto.items() for a in v); dh = Counter(a[3] - ends[d][1] for d, v in auto.items() for a in v if ends[d][1] < 125); out = sum(a[3] >= 125 for d, v in auto.items() for a in v if ends[d][1] >= 125); n_out = sum(len(v) for d, v in auto.items() if ends[d][1] >= 125)
print("lower end, chip minus sweep, clocks: %s; upper end: %s; upper end outside the sweep: the chip says so in %d of %d" % (dict(sorted(dl.items())), dict(sorted(dh.items())), out, n_out))
print("different answers at one rate: at most %d lower ends" % max(len({a[2] for a in v}) for v in auto.values()))
print("chip's bitmap and the host's record differ in %d searches; result read twice and ID bytes wrong in %d" % (sum(a[0] != a[1] for v in auto.values() for a in v), sum(a[5] != "11" for v in auto.values() for a in v)))
print("period measured by the chip against 22*D/6: at most %.3f clocks off" % max(abs(a[4] - 22 * d / 6) for d, v in auto.items() for a in v))
cnt = [(int(a), int(b)) for a, b in re.findall(r"transfers (\d+) not acknowledged (\d+)", text + "".join(open(L + "/i2cw_%s.txt" % c).read() for c in ("c1", "c2")))]
print("transfers %d, not acknowledged %d; BAD lines %d" % (sum(a for a, _ in cnt), sum(b for _, b in cnt), len(re.findall(r"^BAD ", text, re.M))))
c1 = re.findall(r"^AUTO \d+ \d+ \S+ \S+ (-?\d+) (-?\d+) ", open(L + "/i2cw_c1.txt").read(), re.M); c2 = re.findall(r"^AUTO \d+ \d+ (\S+) (\S+) ", open(L + "/i2cw_c2.txt").read(), re.M)
print("control 1 (the host spoils some answers): %d searches, upper end %s, lower end %s; control 2 (launcher unused): %d searches, all 48 rounds right in %d" % (len(c1), dict(Counter(int(h) for _, h in c1)), dict(Counter(int(l) for l, _ in c1)), len(c2), sum(a == b == "f" * 12 for a, b in c2)))
if len(sys.argv) > 2:
    with open(sys.argv[2], "w") as f:
        f.write("D\tscl_hz\tperiod_clk\tsweep_lo\tsweep_hi\trule_lo\tchip_lo_min\tchip_lo_max\tsearches\n")
        for d in sorted(ends): v = [a[2] for a in auto[d]]; f.write("%d\t%d\t%.3f\t%d\t%d\t%.2f\t%d\t%d\t%d\n" % (d, rate[d], 22 * d / 6, ends[d][0], ends[d][1], float(rule[d][0]), min(v), max(v), len(v)))
