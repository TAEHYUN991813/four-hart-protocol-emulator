# 새 시험 파일(tests/test_open_*.py)의 시험 하나하나를 실행기가 읽는 경우 목록(cases.json)으로 만드는 도구
"""usage: mk_new_cases.py <cases.json of the main run> <folder of the new tests> <out cases.json>
A file whose text has "bench: wand" or "bench: ethpb" in its docstring runs in that build. Every
undecided mutant and every equal control gets a copy in the shadow run of every new test."""
import glob
import json
import os
import re
import sys

main, tests, out = sys.argv[1:4]
D = json.load(open(main))
ids = list(range(1, 253)) + list(D["equal_controls"])
cases = {}
for f in sorted(glob.glob(tests + "/test_open_*.py")):
    t = open(f, encoding="utf-8").read()
    build = (re.findall(r"bench: (wand|ethpb)", t) or ["rtl"])[0]
    mod = os.path.basename(f)[:-3] + (":ethpb" if build == "ethpb" else "")
    for name in re.findall(r"^@cocotb\.test\(.*?\)\n(?:@\w+\n)*async def (test_\w+)", t, re.M | re.S):
        cases[f"{mod}.{name}"] = {"b": 15.0, "inf": ids, "build": build, "inside": False}
json.dump({**D, "cases": cases}, open(out, "w"))
print(len(cases), "new cases")
