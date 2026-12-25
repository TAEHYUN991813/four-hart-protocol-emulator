#!/usr/bin/env python3
# (judge_A.py 사본, ADD1~ADD4 반영: test_tmp102 는 042dc351 의 통짜(fpga-work ADD2 또는 taehyun ADD3, 있는 것 모두, 기대 9 시험), test_thirdparty 는 fpga-work 의 test_thirdparty.fw(ADD4; taehyun 의 skip 14 는 판정할 수 없음으로 적음)) 다음 묶음 (가) 28 run 을 PREREG_r4_rerun_A.md 의 판정(시험 이름 집합, 통과·skip, FAIL 0, make 0, ci_shards 판정)으로 판정하는 도구 (sub2)
import os, sys, xml.etree.ElementTree as ET, importlib.util
RA = os.path.dirname(os.path.abspath(__file__))
s = importlib.util.spec_from_file_location("ci", RA + "/tree/tools/ci_shards.py"); ci = importlib.util.module_from_spec(s); s.loader.exec_module(ci)
runs = [l.rstrip("\n").split("\t") for l in open(RA + "/expected_runs_A.tsv") if not l.startswith("#")]
want = {}
for l in open(RA + "/expected_tests_A.tsv"):
    if l.startswith("#"): continue
    r, t, e = l.rstrip("\n").split("\t"); want.setdefault(r, {})[t] = e
rc = {}
for d in ("pc", "th", "th_add3"):
    p = f"{RA}/{d}/summary.tsv"
    if os.path.exists(p):
        for l in open(p):
            c = l.rstrip("\n").split("\t"); rc[c[0]] = (c[5], d)
ok = bad = miss = 0
TMP = {"test_tmp102_registers", "test_tmp102_comparator_fault_queue", "test_tmp102_interrupt_and_alert_response", "test_tmp102_read_across_conversion_end", "test_tmp102_rates", "test_tmp102_shutdown_one_shot", "test_tmp102_linux_driver", "test_tmp102_realtime_conversion_and_rates", "test_tmp102_realtime_linux_driver"}
want["test_tmp102"] = {t: "pass" for t in TMP}                       # ADD1
def one(x, rcode, w):
    got = {}
    for tc in ET.parse(x).getroot().iter("testcase"):
        got[tc.get("name")] = "skipped" if tc.find("skipped") is not None else "fail" if (tc.find("failure") is not None or tc.find("error") is not None) else "pass"
    p = []
    if set(got) != set(w): p.append(f"test names differ (+{sorted(set(got) - set(w))[:3]} -{sorted(set(w) - set(got))[:3]})")
    p += [f"{t} {got[t]} expected {e}" for t, e in w.items() if t in got and got[t] != e]
    if rcode != "0": p.append(f"make rc {rcode}")
    if ci.judge(x)[0] != "pass": p.append("ci_shards judge " + ci.judge(x)[0])
    return p
rcd = {}
for d in ("pc", "th", "th_add3"):
    pth = f"{RA}/{d}/summary.tsv"
    if os.path.exists(pth):
        for l in open(pth):
            c = l.rstrip("\n").split("\t"); rcd[(d, c[0])] = c[5]
notes = []
for run, *_ in runs:
    if run == "test_tmp102":                                          # ADD2, ADD3: whole run on 042dc351, every copy that has ended
        got = [(d, f"{RA}/{d}/results/test_tmp102.xml") for d in ("pc", "th_add3") if (d, "test_tmp102") in rcd and os.path.exists(f"{RA}/{d}/results/test_tmp102.xml")]
        if not got: miss += 1; print("MISSING test_tmp102 (whole run on 042dc351)"); continue
        ps = {d: one(x, rcd[(d, "test_tmp102")], want[run]) for d, x in got}
        if any(ps.values()): bad += 1; print("BAD test_tmp102", "; ".join(f"{d}: {', '.join(p)}" for d, p in ps.items() if p))
        else: ok += 1; print("ok  test_tmp102", " and ".join({"pc": "fpga-work (ADD2)", "th_add3": "taehyun (ADD3)"}[d] for d in ps))
        if len(got) == 1: notes.append("test_tmp102: the other copy has not ended yet")
        continue
    if run == "test_thirdparty":                                      # ADD4
        x = f"{RA}/pc/results/test_thirdparty.fw.xml"
        if not os.path.exists(x): miss += 1; print("MISSING test_thirdparty.fw (ADD4)"); continue
        p = one(x, rcd[("pc", "test_thirdparty.fw")], want[run])
        if p: bad += 1; print("BAD test_thirdparty.fw", "; ".join(p))
        else: ok += 1; print("ok  test_thirdparty (fpga-work, ADD4)")
        notes.append("test_thirdparty on taehyun: every test skipped, cocotbext not installed there; not judgeable (ADD4)")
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
for n_ in notes: print("NOTE", n_)
print(f"R4_RERUN_A_FINAL {'PASS' if ok == len(runs) else 'NOT_PASS'}: ok {ok} bad {bad} missing {miss} of {len(runs)}")
