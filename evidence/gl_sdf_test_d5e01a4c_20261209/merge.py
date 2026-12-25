#!/usr/bin/env python3
# 나눈 SDF run 의 results.xml 을 시험 이름별로 합쳐 corner 마다 판정하는 도구
import glob, os, sys, xml.etree.ElementTree as ET
here = os.path.dirname(os.path.abspath(__file__))
rows = {}
for x in sorted(glob.glob(os.path.join(here, "*", "results.xml"))):
    run = os.path.basename(os.path.dirname(x)); corner = run.split("_")[0]
    for tc in ET.parse(x).iter("testcase"):
        if tc.find("skipped") is not None:
            continue                      # not selected in this run
        f = tc.find("failure")
        v = "PASS" if f is None else ("STOPPED" if "prematurely" in (f.get("error_msg") or "") else "FAIL")
        rows.setdefault((corner, tc.get("name")), []).append(f"{run.split('_')[1]}:{v}")
bad = 0
for corner in ("fast", "typ", "slow"):
    names = sorted(n for c, n in rows if c == corner)
    ok = [n for n in names if any(r.endswith(":PASS") for r in rows[(corner, n)])]
    fail = [n for n in names if any(r.endswith(":FAIL") for r in rows[(corner, n)])]
    for n in names:
        print(f"{corner:4} {n:40} {' '.join(rows[(corner, n)])}")
    verdict = "PASS" if len(names) == 19 and len(ok) == 19 and not fail else "FAIL"
    bad += verdict != "PASS"
    print(f"{corner:4} TESTS={len(names)} with a pass={len(ok)} with a fail={len(fail)} -> {verdict}\n")
sys.exit(1 if bad else 0)
