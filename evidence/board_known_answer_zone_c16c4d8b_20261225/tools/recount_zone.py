# 둘째 정답 시험(SCK 상승 근처 자리)의 원문을 판정 도구와 공용 모듈 없이 처음부터 다시 세는 독립 계산 (봉인, 차례, 자리, 맞은 수, 오차, 기울기)
import gzip, hashlib, sys
L = gzip.open(sys.argv[1], "rt", errors="replace").read().split("\n"); T = {}; const = None
for n, l in enumerate(L, 1):
    w = l.split()
    if l.startswith("#") and "CONST" in w: const = (float(w[w.index("c_lo") + 1]), float(w[w.index("c_hi") + 1])); cn = n
    if l.startswith("#") and "GUESS" in w: T.setdefault(int(w[w.index("GUESS") + 1]), {})["guess"] = n
    if len(w) > 3 and w[0] == "KA" and w[1].isdigit():
        t = T.setdefault(int(w[1]), {}); k = w[2]
        if k == "SEAL": t["seal"] = (n, w[3])
        elif k == "CHIP": b = bytes.fromhex(w[3]); t["chip"] = (n, b[1:7].hex() == w[5] and b[0] == 0 and w[7] == "0", *[v - 256 if v > 127 else v for v in b[7:9]])
        elif k == "ENV": t["env"] = (n, w[3], int(w[5]), int(w[6]))
H = {i: t for i, t in T.items() if "seal" in t}; full = [t for t in H.values() if {"seal", "chip", "guess", "env"} <= set(t)]
print("sealed trials", len(H), "complete", len(full), "constants", const)
print("in order", sum(cn < t["seal"][0] < t["chip"][0] < t["guess"] < t["env"][0] for t in full), "seals that open", sum(hashlib.sha256(bytes.fromhex(t["env"][1])).hexdigest() == t["seal"][1] for t in full), "maps equal", sum(t["chip"][1] for t in full))
R = 50 / 144; ns = 1000 / 144
def ends(t, s): return R * (s - t) + const[0], R * s + const[1]
true, false, zone, used = [], [], 0, set()
for t in full:
    b = bytes.fromhex(t["env"][1]); T0, S0 = t["env"][2:]; lo, hi = t["chip"][2:]; used.add((T0, S0)); zone += -8 <= 2 * S0 - T0 <= 20
    ET, ES = int.from_bytes(b[12:14], "big"), int.from_bytes(b[14:16], "big")
    if not (128 <= ET <= 256): ET, ES = int.from_bytes(b[12:14], "little"), int.from_bytes(b[14:16], "little")
    el, eh = lo - ends(ET, ES)[0], hi - ends(ET, ES)[1]; ok = -2.5 <= el <= 2.5 and -2.5 <= eh <= 4.5
    ul, uh = lo - ends(T0, S0)[0], hi - ends(T0, S0)[1]          # against the setting really used, true and false envelopes alike
    (true if (ET, ES) == (T0, S0) else false).append((ok, ul, uh, T0, S0, lo))
A = true + false; n = len(A)
print("settings in the zone", zone, "different settings", len(used), "of 1871")
print("true envelopes", len(true), "matched", sum(x[0] for x in true), "| false envelopes", len(false), "rejected", sum(not x[0] for x in false))
print("early end (clocks from its line, setting really used): mean %.2f, min %.2f, max %.2f" % (sum(x[1] for x in A) / n, min(x[1] for x in A), max(x[1] for x in A)))
print("late end: mean %.2f, min %.2f, max %.2f" % (sum(x[2] for x in A) / n, min(x[2] for x in A), max(x[2] for x in A)))
r = [abs(x[1]) / R * ns for x in A]; print("read moment from the early end, bit length known: mean |error| %.1f ns, worst %.1f ns" % (sum(r) / n, max(r)))
r = [x[2] / R * ns for x in A]; print("read moment from the late end: mean error %+.1f ns, worst %.1f ns" % (sum(r) / n, max(map(abs, r))))
xs = [R * (x[4] - x[3]) for x in A]; ys = [x[5] for x in A]; mx, my = sum(xs) / n, sum(ys) / n
print("slope of the early end %.5f" % (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)))
