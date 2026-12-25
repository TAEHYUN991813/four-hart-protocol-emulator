# PREREG_fw_tap_rule_20261209 의 모델 M1 을 v2 netlist a00336ae 의 sdf_tap 값(evidence/sdf_tap_a00336ae_20261223 의 P0, P1 출력선 tap 0, tap 46)으로 다시 돌린 판; 그 밖은 v1 판과 같음. 원 설명: 모델 M1(cal 12..45, tap 범위 전수)으로 펌웨어 tap 규칙 가족 F 를 전수 탐색하는 계산
pts = {  # (netlist corner, cal read low): output-line mean ns per tap, P0 r/f, P1 r/f
    ("a00336ae fast", 36): [(24300-955)/46e3, (24870-1005)/46e3, (24192-788)/46e3, (24630-798)/46e3],
    ("a00336ae typ", 24): [(35626-1503)/46e3, (37046-1522)/46e3, (35336-1227)/46e3, (36816-1237)/46e3],
    ("a00336ae slow", 15): [(56374-2381)/46e3, (59274-2421)/46e3, (56043-2007)/46e3, (58913-1997)/46e3],
    ("333edc3a slow", 16): [1.1618, 1.1638, 1.2242, 1.2264],
}
r_lo = min(s * c / 20 for (_, c), ss in pts.items() for s in ss)
r_hi = max(s * (c + 1) / 20 for (_, c), ss in pts.items() for s in ss)
T0, T1 = 10 / 3, 20 / 3
def taps(c, a, d): return (2 * c + a) // d
def U_range(n0, n1, smin, smax):
    e1 = (n0 * smin - T0, n0 * smax - T0); e2 = (n1 * smin - T1, n1 * smax - T1)
    return max(0, e1[1], e2[1]) - min(0, e1[0], e2[0])
def M1(c, n0, n1): return U_range(n0, n1, r_lo * 20 / (c + 1), r_hi * 20 / c)
def M2(ss, n0, n1): return U_range(n0, n1, min(ss), max(ss))
CUR = (7, 12, 4, 6)  # a0, d0, a1, d1
print(f"r band {r_lo:.4f}..{r_hi:.4f}")
for (name, c), ss in pts.items():
    n0, n1 = taps(c, CUR[0], CUR[1]), taps(c, CUR[2], CUR[3])
    print(f"control {name} cal {c}: current taps {n0},{n1}, M2 {M2(ss, n0, n1):.3f} ns")
# best possible per cal (any integers), then family F
best = {}
for c in range(12, 46):
    best[c] = min((M1(c, n0, n1), n0, n1) for n0 in range(0, 12) for n1 in range(0, 24))
worst_best = max(best.values())
print("M1 best possible over all integer taps, worst cal:", f"{worst_best[0]:.3f} ns", "cal", max(best, key=lambda c: best[c][0]))
print("cals where even the best integer pair exceeds 1.0:", [c for c in best if best[c][0] > 1.0])
cur_worst = max((M1(c, taps(c, 7, 12), taps(c, 4, 6)), c) for c in range(12, 46))
print(f"current rule M1 worst {cur_worst[0]:.3f} ns at cal {cur_worst[1]}")
fam = []
for d0 in range(1, 31):
    for a0 in range(0, 2 * d0 + 31):
        n0s = [taps(c, a0, d0) for c in range(12, 46)]
        for d1 in range(1, 31):
            for a1 in range(0, 2 * d1 + 31):
                if 90 + max(a0, a1) > 255: continue
                w = max(M1(c, n0s[c - 12], taps(c, a1, d1)) for c in range(12, 46))
                fam.append((w, a0, d0, a1, d1))
fam.sort()
print("family F best 5 (worst M1, a0, d0, a1, d1):", [(round(x[0], 3),) + x[1:] for x in fam[:5]])
print("family F rules with worst M1 <= 1.0:", sum(1 for x in fam if x[0] <= 1.0))
