# 첫 시험의 개발 실행 원문에서 SCK 상승 근처 자리(S - T/2 가 -4 ~ +10 tick)의 열린 설정만 골라, 아래 끝·위 끝의 직선 거리와 아래 끝만으로 낸 읽는 순간 오차를 SCK 핀 빠르기별로 세는 도구
# 사용: python3 -I dev_zone_check.py <vcp.txt.gz> [기본 빠르기, ID 줄에 SCKSPEED 가 없을 때. 기본 3]
import gzip, re, sys
RHO = 50 / 144
LO_TOL, HI_LO, HI_HI = 2.5, -2.5, 4.0


def s_range(t): return max(48, t - 170), min(t - 16, 185)
def zone(t, s): return -8 <= 2 * s - t <= 20
def outer(t, s): return 128 <= t <= 256 and s_range(t)[0] <= s <= s_range(t)[1]
def s8(v): return v - 256 if v > 127 else v


path = sys.argv[1]; speed = int(sys.argv[2]) if len(sys.argv) > 2 else 3
SET = re.compile(r"^KA (\d+) SET (\d+) (\d+)$")
CHIP = re.compile(r"^KA (\d+) CHIP ([0-9a-f]{20}) HOST ([0-9a-f]{12}) ERR (\d+)$")
opened, rows, nbad = {}, [], 0
for l in gzip.open(path, "rt", errors="replace"):
    l = l.rstrip("\n")
    if l.startswith("KA ID") and "SCKSPEED" in l: speed = int(l.split()[-1])
    elif m := re.match(r"^KA SPEED (\d)$", l): speed = int(m.group(1))
    elif m := SET.match(l): opened[int(m.group(1))] = (int(m.group(2)), int(m.group(3)), speed)
    elif (m := CHIP.match(l)) and int(m.group(1)) in opened:
        b = bytes.fromhex(m.group(2)); t, s, sp = opened.pop(int(m.group(1)))
        same = b[0] == 0 and b[1:7].hex() == m.group(3) and m.group(4) == "0"
        nbad += not same
        rows.append((t, s, sp, s8(b[7]), s8(b[8]), same))
print("file", path.split("/")[-3], "open trials", len(rows), "maps not equal or ERR", nbad)
for sp in sorted({r[2] for r in rows}, reverse=True):
    R = [r for r in rows if r[2] == sp and outer(r[0], r[1])]
    out = [r for r in R if not zone(r[0], r[1])]; inz = [r for r in R if zone(r[0], r[1])]
    if not out or not inz:
        print("speed %d: outside %d, zone %d (skip)" % (sp, len(out), len(inz))); continue
    for cname, c in (("own outside-zone mean", (sum(lo - RHO * (s - t) for t, s, _, lo, hi, _ in out) / len(out), sum(hi - RHO * s for t, s, _, lo, hi, _ in out) / len(out))),
                     ("main run constants", (-0.62, -5.94))):
        el = [lo - (RHO * (s - t) + c[0]) for t, s, _, lo, hi, _ in inz]; eh = [hi - (RHO * s + c[1]) for t, s, _, lo, hi, _ in inz]
        eo = [lo - (RHO * (s - t) + c[0]) for t, s, _, lo, hi, _ in out]
        rd = [((lo - c[0]) / RHO + t - s) * 1000 / 144 for t, s, _, lo, hi, _ in inz]          # read moment from the early end, T known
        rh = [((hi - c[1]) / RHO - s) * 1000 / 144 for t, s, _, lo, hi, _ in inz]              # same from the late end (first test's way)
        fail = sum(not (abs(a) <= LO_TOL and HI_LO <= b <= HI_HI) for a, b in zip(el, eh))
        # a false envelope 24 ticks away in S moves the late-end line by 8.33 clocks; worst margin to the limits
        marg = min(min(b + 24 * RHO - HI_HI, HI_LO - (b - 24 * RHO)) for b in eh)
        print("speed %d [%s c_lo %+.2f c_hi %+.2f]: zone n %d (outside n %d)" % (sp, cname, *c, len(inz), len(out)))
        print("   early end - line: min %+.2f max %+.2f mean %+.2f | outside zone: min %+.2f max %+.2f mean %+.2f" % (min(el), max(el), sum(el) / len(el), min(eo), max(eo), sum(eo) / len(eo)))
        print("   late end - line : min %+.2f max %+.2f mean %+.2f | over +3.5: %d, over +4.0: %d, under -2.5: %d" % (min(eh), max(eh), sum(eh) / len(eh), sum(b > 3.5 for b in eh), sum(b > 4.0 for b in eh), sum(b < -2.5 for b in eh)))
        print("   would fail (early |e|<=2.5 and late -2.5..+4.0): %d of %d; worst margin of a false envelope (S 24 ticks off) past the late-end limits %+.2f clocks" % (fail, len(inz), marg))
        print("   read moment from early end [ns]: signed mean %+.1f, |mean| %.1f, |max| %.1f | from late end: signed mean %+.1f, |max| %.1f" % (
            sum(rd) / len(rd), sum(map(abs, rd)) / len(rd), max(map(abs, rd)), sum(rh) / len(rh), max(map(abs, rh))))
        top = sorted(zip(eh, inz), reverse=True)[:3]
        print("   largest late-end distances: " + ", ".join("%+.2f (T %d S %d, S-T/2 %+.1f)" % (b, r[0], r[1], r[1] - r[0] / 2) for b, r in top))
