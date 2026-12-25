#!/usr/bin/env python3
# (judge_A.py 사본, ADD1: test_tmp102 는 조각 a·b·c 의 합집합으로, 기대 9 시험) 다음 묶음 (가) 28 run 을 PREREG_r4_rerun_A.md 의 판정(시험 이름 집합, 통과·skip, FAIL 0, make 0, ci_shards 판정)으로 판정하는 도구 (sub2)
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
TMP = ["test_tmp102_registers", "test_tmp102_comparator_fault_queue", "test_tmp102_interrupt_and_alert_response", "test_tmp102_read_across_conversion_end", "test_tmp102_rates", "test_tmp102_shutdown_one_shot", "test_tmp102_linux_driver", "test_tmp102_realtime_conversion_and_rates", "test_tmp102_realtime_linux_driver"]
def tmp102():
    ran, p = [], []
    for k in "abc":
        n = "test_tmp102." + k
        x = next((f"{RA}/{d}/results/{n}.xml" for d in ("pc", "th") if os.path.exists(f"{RA}/{d}/results/{n}.xml")), None)
        if not x or n not in rc: return None
        if rc[n][0] != "0": p.append(f"{n} make rc {rc[n][0]}")
        for tc in ET.parse(x).getroot().iter("testcase"):
            if tc.find("skipped") is not None: continue
            ran.append(tc.get("name"))
            if tc.find("failure") is not None or tc.find("error") is not None: p.append(f"{n} {tc.get('name')} fail")
    if sorted(ran) != sorted(TMP): p.append(f"ran {sorted(ran)} is not the nine names once each")
    return p
for run, *_ in runs:
    if run == "test_tmp102":
        p = tmp102()
        if p is None: miss += 1; print("MISSING test_tmp102 (pieces a, b, c)"); continue
        if p: bad += 1; print("BAD test_tmp102 (pieces)", "; ".join(p))
        else: ok += 1; print("ok  test_tmp102 (pieces a, b, c)")
        continue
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
print(f"R4_RERUN_A_ADD1 {'PASS' if ok == len(runs) else 'NOT_PASS'}: ok {ok} bad {bad} missing {miss} of {len(runs)}")
