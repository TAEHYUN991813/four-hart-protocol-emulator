#!/usr/bin/env python3
# tools/petime.py 옛 판과 새 판의 --json 전체 펌웨어 판정을 파일·하트별로 비교해 바뀐 판정, 사유, 포인터 store 를 한 줄씩 쓰는 스크립트
"""Usage: petime_compare.py old.json new.json LABEL"""
import json
import os
import sys

o, n, label = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
assert sorted(o) == sorted(n), "the two runs checked different files"
for f in sorted(o):
    a, b, name = o[f], n[f], os.path.basename(f)
    if a["verdict"] != b["verdict"]:
        print(f"{label} verdict {name} {a['verdict']} -> {b['verdict']}")
    for h in sorted(a["harts"]):
        if a["harts"][h]["verdict"] != b["harts"][h]["verdict"]:
            print(f"{label} hart {name} {h} {a['harts'][h]['verdict']} -> {b['harts'][h]['verdict']}")
    if sorted(a["reasons"]) != sorted(b["reasons"]):
        print(f"{label} reasons {name} {','.join(sorted(a['reasons'])) or '-'} -> {','.join(sorted(b['reasons'])) or '-'}")
    if ("all" in a["written"]) != ("all" in b["written"]):
        print(f"{label} unbounded-store {name} {'all' in a['written']} -> {'all' in b['written']}")
print(f"{label} files {len(o)}")
