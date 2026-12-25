# 정답을 아는 시험(SCK 상승 근처 자리 판)의 원문을 판정 도구와 공용 모듈 없이 처음부터 다시 세는 독립 계산 (봉인 해시, 줄의 차례, 맞은 수, 자리 안, 아래 끝 기울기, 오차)
import gzip, hashlib, re, sys
from fractions import Fraction as Q
L = gzip.open(sys.argv[1], "rt", errors="replace").read().split("\n"); T = {}; const = None; seq = 0
for l in L:
    seq += 1; w = l.split()
    if l.startswith("#") and "CONST" in w: const = (float(w[w.index("c_lo") + 1]), float(w[w.index("c_hi") + 1])); cseq = seq
    if l.startswith("#") and "GUESS" in w: i = w.index("GUESS"); T.setdefault(int(w[i + 1]), {})["guess"] = seq
    if len(w) > 3 and w[0] == "KA" and w[1].isdigit():
        t = T.setdefault(int(w[1]), {}); k = w[2]
        if k == "SEAL": t["seal"] = (seq, w[3])
        elif k == "CHIP": b = bytes.fromhex(w[3]); t["chip"] = (seq, b[1:7].hex() == w[5] and b[0] == 0 and w[7] == "0", *[v - 256 if v > 127 else v for v in b[7:9]])
        elif k == "ENV": t["env"] = (seq, w[3], int(w[5]), int(w[6]))
H = {i: t for i, t in T.items() if "seal" in t}; print("sealed trials", len(H), "constants", const)
order = sum(cseq < t["seal"][0] < t["chip"][0] < t["guess"] < t["env"][0] for t in H.values()); seals = sum(hashlib.sha256(bytes.fromhex(t["env"][1])).hexdigest() == t["seal"][1] for t in H.values()); maps = sum(t["chip"][1] for t in H.values())
print("in order", order, "seals that open", seals, "maps equal", maps)
R = 50 / 144; zone = 0; xs, ys, ro, late = [], [], [], []; fit = fals = nt = nf = 0; worst = [0, 0, 0, 0]; used = set(); sizes = set()
for t in H.values():
    b = bytes.fromhex(t["env"][1]); sizes.add(len(b)); T0, S0 = t["env"][2:]; lo, hi = t["chip"][2:]; used.add((T0, S0))
    cand = [(a, c) for a, c in ((int.from_bytes(b[p:p + 2], o), int.from_bytes(b[q:q + 2], o)) for p, q, o in ((12, 14, "big"), (12, 14, "little"), (0, 2, "big"), (0, 2, "little"))) if 128 <= a <= 256 and 48 <= c <= 185]
    ET, ES = cand[0]; ok = abs(lo - (R * (ES - ET) + const[0])) <= 2.5 and -2.5 <= hi - (R * ES + const[1]) <= 4.5
    zone += T0 - 8 <= 2 * S0 <= T0 + 20; xs.append(R * (S0 - T0)); ys.append(lo)
    if (ET, ES) == (T0, S0): ro.append(((lo - const[0]) / R + T0 - S0) * 1000 / 144); late.append(hi - (R * S0 + const[1]))
    if (ET, ES) == (T0, S0): nt += 1; fit += ok
    else: nf += 1; fals += not ok
    s = (hi - const[1]) / R; per = s - (lo - const[0]) / R; e = (abs(s - S0) * 1000 / 144, abs(per - T0) * 1000 / 144); worst = [max(worst[0], e[0]), worst[1] + e[0], max(worst[2], e[1]), worst[3] + e[1]]
n = len(H); print("true seals", nt, "matched", fit, "| false seals", nf, "noticed", fals, "| settings", len(used), "| envelope bytes", sizes)
print("read moment: worst %.1f ns, mean %.1f; bit length: worst %.1f ns, mean %.1f (all %d trials against the setting really used)" % (worst[0], worst[1] / n, worst[2], worst[3] / n, n))
mx, my = sum(xs) / n, sum(ys) / n; slope = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs)
print("used settings in the zone %d of %d; early-end slope (all trials, setting really used) %.5f" % (zone, n, slope))
print("read moment from the early end, T known (true envelopes): signed mean %+.1f ns, |mean| %.1f, |max| %.1f; late end - line: max %+.2f clocks, over +4.5: %d" % (
    sum(ro) / len(ro), sum(map(abs, ro)) / len(ro), max(map(abs, ro)), max(late), sum(v > 4.5 for v in late)))
