# 발사기 비교 시험(run_<k>_<L|E>/vcp.txt.gz)의 원문을 판정 도구와 공용 모듈 없이 처음부터 다시 세는 독립 계산 (봉인, 차례, 상수, 맞은 수, 읽는 순간 오차)
# usage: recount_cmp.py <run folder>
import glob, gzip, hashlib, os, re, statistics as st, sys
R, NS = 50 / 144, 1000 / 144                     # chip clocks per host tick, ns per host tick
G = {"L": [], "E": []}; bad = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], "run_*_[LE]", "vcp.txt.gz")), key=lambda p: int(re.search(r"run_(\d+)_", p)[1])):
    k, f = re.search(r"run_(\d+)_([LE])", p).groups(); T, opened, const = {}, {}, None
    for n, l in enumerate(gzip.open(p, "rt", errors="replace"), 1):
        w = l.split()
        if l.startswith("#"):
            if "CONST" in w: const = (float(w[w.index("c_lo") + 1]), float(w[w.index("c_hi") + 1])); cn = n
            if "GUESS" in w: T[int(w[w.index("GUESS") + 1])]["guess"] = n
        elif len(w) > 3 and w[0] == "KA" and w[1].isdigit():
            i, what = int(w[1]), w[2]
            if what == "SET": opened[i] = [int(w[3]), int(w[4])]
            elif what == "SEAL": T[i] = {"seal": n, "sha": w[3]}
            elif what == "CHIP":
                b = bytes.fromhex(w[3]); a = [v - 256 if v > 127 else v for v in b[7:9]] + [b[1:7].hex() == w[5], w[7] == "0"]
                if i in T: T[i].update(chip=n, a=a)
                else: opened[i] += a
            elif what == "ENV": T[i].update(env=n, body=bytes.fromhex(w[3]), used=(int(w[5]), int(w[6])))
    o = [v for v in opened.values() if len(v) == 6]
    mine = (st.mean(v[2] - R * (v[1] - v[0]) for v in o), st.mean(v[3] - R * v[1] for v in o))
    if len(o) != 64 or max(abs(x - y) for x, y in zip(mine, const)) > 0.0051: bad.append(f"block {k}: {len(o)} open settings, constants {mine} against {const}")
    t = [v for v in T.values() if {"seal", "chip", "guess", "env"} <= set(v)]
    if not all(cn < v["seal"] < v["chip"] < v["guess"] < v["env"] for v in t): bad.append(f"block {k}: a trial is out of order")
    if not all(hashlib.sha256(v["body"]).hexdigest() == v["sha"] for v in t): bad.append(f"block {k}: a seal does not open")
    if len(t) != len(T) or not all(v["a"][3] for v in t): bad.append(f"block {k}: {len(T) - len(t)} incomplete, {sum(not v['a'][3] for v in t)} with a read error")
    for v in t:
        said = (int.from_bytes(v["body"][12:14], "big"), int.from_bytes(v["body"][14:16], "big")); lo, hi = v["a"][:2]
        fit = abs(lo - R * (said[1] - said[0]) - const[0]) <= 2.5 and abs(hi - R * said[1] - const[1]) <= 2.5
        true = said == v["used"]
        G[f].append(dict(k=k, true=true, right=fit == true and v["a"][2], maps=v["a"][2],
                         late=((hi - const[1]) / R - v["used"][1]) * NS, early=(v["used"][0] + (lo - const[0]) / R - v["used"][1]) * NS))
    print(f"block {k} {f}: constants {mine[0]:+.2f} {mine[1]:+.2f}, trials {len(t)}, wrong {sum(not x['right'] for x in G[f] if x['k'] == k)}")
M = {}
for f in "LE":
    x = G[f]; tr = [v for v in x if v["true"]]; a = [abs(v["late"]) for v in tr]; b = [abs(v["early"]) for v in tr]; M[f] = st.mean(a)
    print(f"{f}: trials {len(x)}, right {sum(v['right'] for v in x)}; true {len(tr)}, false {len(x) - len(tr)}; maps not equal {sum(not v['maps'] for v in x)}; "
          f"read moment from the late end mean {M[f]:.2f} worst {max(a):.1f} ns, from the early end mean {st.mean(b):.2f} worst {max(b):.1f} ns")
print(f"without minus with: {M['E'] - M['L']:+.2f} ns"); print("RECOUNT", "OK" if not bad else "WRONG " + "; ".join(bad))
