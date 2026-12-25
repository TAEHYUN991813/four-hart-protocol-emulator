# 개발 실행 1, 2 의 빠르기 3 열린 설정을 모아 S - T/2 의 1 tick 칸마다 위 끝 거리의 평균·표준편차·최댓값을 내고, 숨긴 시험 5,000 번에서 +4.0 clock 을 넘을 기대 횟수를 정규 근사로 어림하는 도구
# 사용: python3 -I dev_zone_bins.py <vcp.txt.gz> [<vcp.txt.gz> ...]   (상수는 첫 시험 본 실행 값 c_lo -0.62, c_hi -5.94)
import collections, gzip, math, re, sys
RHO, C = 50 / 144, (-0.62, -5.94)


def s_range(t): return max(48, t - 170), min(t - 16, 185)
def zone(t, s): return -8 <= 2 * s - t <= 20
def outer(t, s): return 128 <= t <= 256 and s_range(t)[0] <= s <= s_range(t)[1]
def s8(v): return v - 256 if v > 127 else v


rows = []
for path in sys.argv[1:]:
    speed, opened = 3, {}
    for l in gzip.open(path, "rt", errors="replace"):
        l = l.rstrip("\n")
        if l.startswith("KA ID") and "SCKSPEED" in l: speed = int(l.split()[-1])
        elif m := re.match(r"^KA SPEED (\d)$", l): speed = int(m.group(1))
        elif m := re.match(r"^KA (\d+) SET (\d+) (\d+)$", l): opened[int(m.group(1))] = (int(m.group(2)), int(m.group(3)), speed)
        elif (m := re.match(r"^KA (\d+) CHIP ([0-9a-f]{20}) ", l)) and int(m.group(1)) in opened:
            t, s, sp = opened.pop(int(m.group(1))); b = bytes.fromhex(m.group(2))
            if sp == 3 and outer(t, s) and zone(t, s): rows.append((t, s, s8(b[7]), s8(b[8])))
b = collections.defaultdict(list); bl = collections.defaultdict(list)
for t, s, lo, hi in rows:
    k = math.floor(s - t / 2); b[k].append(hi - (RHO * s + C[1])); bl[k].append(lo - (RHO * (s - t) + C[0]))
print("speed 3, zone trials %d; per 1-tick bin of S - T/2 (k <= S - T/2 < k+1): late end n, mean, sd, max | early end mean, sd, min, max" % len(rows))
exp_over, ntot = 0.0, 0
for k in sorted(b):
    v = b[k]; n = len(v); mu = sum(v) / n; sd = (sum((x - mu) ** 2 for x in v) / max(n - 1, 1)) ** 0.5
    w = bl[k]; mw = sum(w) / n; sw = (sum((x - mw) ** 2 for x in w) / max(n - 1, 1)) ** 0.5
    # share of a hidden draw in this bin is about 1/15 of the zone (S - T/2 -4 .. +10, 1 tick each, T even and odd mixed)
    p = 0.5 * math.erfc((4.0 - mu) / (max(sd, 1e-6) * 2 ** 0.5)); exp_over += p * 5000 / 15; ntot += n
    print("  %+3d: n %3d late %+.2f sd %.2f max %+.2f P(>4.0) %.4f | early %+.2f sd %.2f %+.2f..%+.2f" % (k, n, mu, sd, max(v), p, mw, sw, min(w), max(w)))
print("expected hidden trials with late end over +4.0 in 5,000 (normal approx, equal share per bin): %.2f" % exp_over)
