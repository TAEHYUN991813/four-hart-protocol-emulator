# 새 시험의 경우 목록(cases.json)을 만들되, 원본에서 잰 시간과 "(only: 모듈)" 표시를 넣는 도구
"""usage: mk_new_cases2.py <cases.json of the main run> <folder of the new tests> <out cases.json> [tryn_*.jsonl ...]
As mk_new_cases.py, with two additions. The time b of a case is five times the measured Verilator
time of the original (at least 15 s), read from the result files of run/orig.sh. A test whose
docstring has "(only: pe_pel)" is run only for the mutants of that module (a very long test)."""
import ast
import glob
import json
import os
import re
import sys

main, tests, out = sys.argv[1:4]
took = {}
for f in sys.argv[4:]:
    for l in open(f):
        r = json.loads(l)
        if r["verdict"] == "pass":
            took[r["case"]] = r["time"]
D = json.load(open(main))
here = os.path.dirname(os.path.abspath(main))
IDS = [""] + open(os.path.join(here, "..", "all.ids")).read().split()
ids = list(range(1, 253)) + list(D["equal_controls"])
cases = {}
for f in sorted(glob.glob(tests + "/test_open_*.py")):
    t = open(f, encoding="utf-8").read()
    build = (re.findall(r"bench: (wand|ethpb)", t) or ["rtl"])[0]
    mod = os.path.basename(f)[:-3] + (":ethpb" if build == "ethpb" else "")
    for fn in ast.parse(t).body:
        if not isinstance(fn, ast.AsyncFunctionDef) or not fn.name.startswith("test_") or not fn.decorator_list:
            continue
        only = re.findall(r"\(only: ([\w, ]+)\)", ast.get_docstring(fn) or "")
        inf = [n for n in ids if not only or IDS[n].rsplit("_", 1)[0] in [m.strip() for m in only[0].split(",")]]
        name = f"{mod}.{fn.name}"
        cases[name] = {"b": max(15.0, round(5 * took.get(f"{os.path.basename(f)[:-3]}.{fn.name}", 3), 1)),
                       "inf": inf, "build": build, "inside": False}
json.dump({**D, "cases": cases}, open(out, "w"))
print(len(cases), "new cases,", sum(len(x["inf"]) < len(ids) for x in cases.values()), "for one module only, longest",
      max((x["b"], c) for c, x in cases.items()))
