#!/usr/bin/env python3
# r3_full 의 블라인드 73(eb4ff994 트리)을 blind4_on_v4/judge_add1.py 와 같은 규칙으로 판정하는 도구 (sub2, 그 사본; expected.tsv 는 blind4_on_v4 의 것)
import re, os, sys
B = os.path.dirname(os.path.abspath(__file__)); E = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/blind4_on_v4/expected.tsv"; ok = bad = miss = same = 0; diff = []
for l in open(E):
    if l.startswith("#"): continue
    p, t, seed, ns, _ = l.rstrip("\n").split("\t"); f = f"{B}/logs/{t}.log"
    s = open(f, errors="replace").read() if os.path.exists(f) else ""
    m = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", s)
    if not m: miss += 1; print("NO_RESULT", t); continue
    r = re.search(r"\*\* test_%s\.%s\s+(\w+)\s+([\d.]+)" % (p, t), s); sd = re.search(r"random module with (?:supplied seed )?(\d+)", s)
    if m.groups() == ("1", "1", "0", "0") and r and r[1] == "PASS" and sd and sd[1] == seed: ok += 1
    else: bad += 1; print("BAD", t, m[0], sd and sd[1]); continue
    if r[2] == ns: same += 1
    else: diff.append((t, ns, r[2]))
for d in diff: print("SIM_TIME_DIFFERS", *d)
print(f"R3_BLIND73 {'PASS' if ok == 73 and not bad and not miss else 'NOT_PASS'} pass {ok} bad {bad} no_result {miss} same_sim_time {same}")
