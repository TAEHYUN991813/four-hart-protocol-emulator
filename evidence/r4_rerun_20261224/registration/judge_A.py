#!/usr/bin/env python3
# 다음 묶음 (가) 28 run 을 PREREG_r4_rerun_A.md 의 판정(시험 이름 집합, 통과·skip, FAIL 0, make 0, ci_shards 판정)으로 판정하는 도구 (sub2)
import os, sys, xml.etree.ElementTree as ET, importlib.util
RA = os.path.dirname(os.path.abspath(__file__))
s = importlib.util.spec_from_file_location("ci", RA + "/tree/tools/ci_shards.py"); ci = importlib.util.module_from_spec(s); s.loader.exec_module(ci)
runs = [l.rstrip("\n").split("\t") for l in open(RA + "/expected_runs_A.tsv") if not l.startswith("#")]
want = {}
for l in open(RA + "/expected_tests_A.tsv"):
    if l.startswith("#"): continue
    r, t, e = l.rstrip("\n").split("\t"); want.setdefault(r, {})[t] = e
rc = {}
for d in ("pc", "th"):
    p = f"{RA}/{d}/summary.tsv"
    if os.path.exists(p):
        for l in open(p):
            c = l.rstrip("\n").split("\t"); rc[c[0]] = (c[5], d)
ok = bad = miss = 0
for run, *_ in runs:
    x = next((f"{RA}/{d}/results/{run}.xml" for d in ("pc", "th") if os.path.exists(f"{RA}/{d}/results/{run}.xml")), None)
    if not x or run not in rc: miss += 1; print("MISSING", run); continue
    got = {}
    for tc in ET.parse(x).getroot().iter("testcase"):
        got[tc.get("name")] = "skipped" if tc.find("skipped") is not None else "fail" if (tc.find("failure") is not None or tc.find("error") is not None) else "pass"
    p = []
    if set(got) != set(want[run]): p.append(f"test names differ (+{sorted(set(got) - set(want[run]))[:3]} -{sorted(set(want[run]) - set(got))[:3]})")
    p += [f"{t} {got[t]} expected {e}" for t, e in want[run].items() if t in got and got[t] != e]
    if rc[run][0] != "0": p.append(f"make rc {rc[run][0]}")
    if ci.judge(x)[0] != "pass": p.append("ci_shards judge " + ci.judge(x)[0])
    if p: bad += 1; print("BAD", run, rc[run][1], "; ".join(p))
    else: ok += 1; print("ok ", run, rc[run][1])
print(f"R4_RERUN_A {'PASS' if ok == len(runs) else 'NOT_PASS'}: ok {ok} bad {bad} missing {miss} of {len(runs)}")
