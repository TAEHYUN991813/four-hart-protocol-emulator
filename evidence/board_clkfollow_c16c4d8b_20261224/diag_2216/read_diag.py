# 진단판의 VCP 원문에서 메아리 edge 의 시각을 펼쳐 펄스 수, 폭, 지연을 보고 남는 edge 의 위치를 찾는 도구
import re, sys
p = None
for l in open(sys.argv[1]):
    m = re.match(r"CF RUN P (\d+) H (\d+) UPD (\d+) W (\d+) L (\d+) CAP (\d+) OVF (\d+) X (\d+)", l)
    if m: p, h = int(m[1]), int(m[2]); print(l.strip())
    if l.startswith("CF T ") and p:
        c = [int(x, 16) for x in l.split()[2:]]; e = [c[0]]
        for a, b in zip(c, c[1:]): e.append(e[-1] + (b - a) % 65536)
        rise, fall = e[0::2], e[1::2]; w = [f - r for r, f in zip(rise, fall)]
        lr = [r - (2 + k * p) for k, r in enumerate(rise)]; lf = [f - (2 + k * p + h) for k, f in enumerate(fall)]
        print(f"  edges {len(e)} pulses {len(w)}; width min {min(w[:-1])} max {max(w[:-1])} last {w[-1]} (h {h}); latency rise {min(lr)}..{max(lr)} last {lr[-1]}, fall {min(lf[:-1])}..{max(lf[:-1])} last {lf[-1]}")
        print("  last four pulses (rise, fall, width):", [(r, f, f - r) for r, f in list(zip(rise, fall))[-4:]]); p = None
