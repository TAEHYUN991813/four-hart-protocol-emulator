#!/usr/bin/env python3
# v4 회귀 증거(r3, blind, x64)의 case 별 시간과 판정, 그때의 파일 blob 을 baseline_seed.json 으로 모으는 준비 도구 (저장소가 있는 PC 에서 한 번 돌림)
"""make_baseline_seed.py WORKTREE OUT_JSON   (읽기만 하며, git ls-tree 와 증거 파일만 씁니다)"""
import csv, json, os, subprocess, sys, tarfile
import xml.etree.ElementTree as ET
sys.dont_write_bytecode = True
wt, out = sys.argv[1:3]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutrun
R3 = wt + "/evidence/regression_r3_8c316b21_20261224"
VAR = {"test_su_adv0": "adv0", "test_mbist.pdk": "pdk", "test_mbist.fault": "fault",
       "test_clock_duty.eth": "ethpb", "test_rx_arm_void.eth": "ethpb"}


def variant(run):
    if run in VAR:
        return VAR[run]
    v = [k for k in mutrun.OWN_BENCH.get(run, {"": 0}) if k != "adv0"]
    return "" if "" in v else v[0]


cases = {}


def put(tag, t, verdict, src):
    r = cases.setdefault(tag, {"time": 0.0, "verdict": "pass", "src": src})
    r["time"] = round(r["time"] + t, 2)
    if verdict != "pass":
        r["verdict"] = verdict


def each(tar, pick=None):
    with tarfile.open(tar) as t:
        for n in sorted(t.getnames()):
            if n.endswith(".xml"):
                yield os.path.basename(n)[:-4], ET.fromstring(t.extractfile(n).read())


for run, root in each(R3 + "/results_xml.tar.xz"):
    v = variant(run)
    for tc in root.iter("testcase"):
        if tc.get("classname") == "eth_pb_mode":
            continue
        verdict = "fail" if tc.find("failure") is not None or tc.find("error") is not None else (
            "error" if tc.find("skipped") is not None else "pass")
        put(f"{tc.get('classname')}{':' + v if v else ''}.{tc.get('name').split('/')[0]}", float(tc.get("time")), verdict, "r3")
for _, root in each(R3 + "/blind/results.tar.xz"):
    for tc in root.iter("testcase"):
        if tc.find("skipped") is None:
            bad = tc.find("failure") is not None or tc.find("error") is not None
            put(f"{tc.get('classname')}.{tc.get('name')}", float(tc.get("time")), "fail" if bad else "pass", "blind")
for r in csv.DictReader(open(wt + "/evidence/x64_8c316b21_a3aca5e2_20261224/jobs_result.tsv"), delimiter="\t"):
    if r["tree"] == "v4" and r["verdict"] == "ok" and r["expected"] == "pass":
        mod = r["make_args"].split("COCOTB_TEST_MODULES=")[1].split()[0]
        tag = f"{mod}.{r['job'].split('@')[0]}"
        if tag not in cases:
            put(tag, float(r["wall_s"]), "pass", "x64")


def blobs(rev):
    o = subprocess.run(["git", "-C", wt, "ls-tree", "-r", rev, "test", "firmware", "host", "macro", "tools", "src"],
                       capture_output=True, text=True, check=True).stdout
    return {l.split("\t")[1]: l.split()[2] for l in o.splitlines()}


b = blobs("HEAD")
b.update(blobs("1eecfff2"))   # r3 가 돈 트리의 blob 이 앞선다
json.dump({"cases": cases, "blobs": b}, open(out, "w"), indent=0, sort_keys=True)
print(len(cases), "cases,", sum(c["verdict"] == "pass" for c in cases.values()), "pass,",
      round(sum(c["time"] for c in cases.values() if c["verdict"] == "pass") / 3600, 1), "h")
