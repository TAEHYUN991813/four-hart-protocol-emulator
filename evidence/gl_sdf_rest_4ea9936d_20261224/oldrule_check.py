#!/usr/bin/env python3
# v4 USB 재시험(ADD3) 로그의 OLDRULE, CHSKEW, TESTS 줄로 DECISION_oe_rule_director_A1.md 의 세는 조건 1, 2 를 판정하는 도구
"""oldrule_check.py <corner_G>=<run.log> ...   (예: slow_G7=/path/run.log). 아홉 개가 모두 있어야 최종 COUNT 를 냄.
조건 1: 옛 규칙에 걸린 응답마다 first D-, D- enable < D- change, 0 < t_oe-t_sop < 1000 ps.
조건 2: G7 의 세 corner 각각에서 걸린 응답이 1 개 이상(엄격한 쪽으로 읽음)."""
import re, sys
NEED = [f"{c}_{g}" for g in ("G6", "G7", "G8") for c in ("slow", "typ", "fast")]
ANS = re.compile(r"OLDRULE (\w+): (.+?) t_oe-t_sop (-?[\d.]+) ps, first (\S+), D\+ enable (\S+) change (\S+), D- enable (\S+) change (\S+) ps")
TOT = re.compile(r"OLDRULE \w+: (\d+) of (\d+) answers")
f = lambda x: None if x == "None" else float(x)
def check(path):
    s = open(path, errors="replace").read(); bad = []
    t = re.findall(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", s); a = ANS.findall(s); tot = TOT.findall(s)
    for unit, kind, d, first, en0, ch0, en1, ch1 in a:
        ok = first == "D-" and f(en1) is not None and f(ch1) is not None and f(en1) < f(ch1) and 0 < float(d) < 1000
        if not ok: bad.append(f"{kind}: t_oe-t_sop {d}, first {first}, D- enable {en1} change {ch1}")
    n = sum(int(x) for x, _ in tot)
    if n != len(a): bad.append(f"answer lines {len(a)} != total lines {n}")
    if not tot: bad.append("no OLDRULE total line")
    passed = bool(t) and t[-1][1] == t[-1][0] != "0" and t[-1][2] == "0" and t[-1][3] == "0"
    return passed, (t[-1] if t else None), n, sum(int(y) for _, y in tot), bad, re.findall(r"CHSKEW \w+: .*?min (\S+) ps, max (\S+) ps", s)
got = dict(a.split("=", 1) for a in sys.argv[1:]); res = {}
for k, p in got.items():
    if k not in NEED: sys.exit(f"unknown run {k}")
    r = res[k] = check(p); print(k, "PASS" if r[0] else "FAIL", "TESTS,PASS,FAIL,SKIP", r[1], "old rule hits", r[2], "of", r[3], "CHSKEW", r[5], "cond1", "OK" if not r[4] else r[4][:3])
miss = [k for k in NEED if k not in res]
if miss: print("OLDRULE_CHECK INCOMPLETE missing", *miss); sys.exit(3)
all9 = all(r[0] for r in res.values()); c1 = all(not r[4] for r in res.values()); c2 = all(res[f"{c}_G7"][2] > 0 for c in ("slow", "typ", "fast"))
print("nine PASS", all9, "| cond1", c1, "| cond2", c2); ok = all9 and c1 and c2
print("OLDRULE_CHECK", "COUNT" if ok else "NOT_COUNTED"); sys.exit(0 if ok else 1)
