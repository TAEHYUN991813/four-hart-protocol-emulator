#!/usr/bin/env python3
# tools/petime.py --json 의 전체 펌웨어 집계 두 개(A: data memory 미지, B: --data-default 0)를 한 줄씩 요약하는 스크립트
"""Usage: petime_summary.py petime_all_none.json petime_all_zero.json > petime_summary.txt"""
import collections
import json
import os
import sys

for label, path in zip("AB", sys.argv[1:3]):
    d = json.load(open(path))
    files = collections.Counter(r["verdict"] for r in d.values())
    kinds = collections.Counter(r["kind"] for r in d.values() if r["verdict"] == "VIOLATION")
    harts = collections.Counter(h["verdict"] for r in d.values() for h in r["harts"].values())
    tw = collections.Counter(t["cls"] for r in d.values() for h in r["harts"].values() for t in h["twaits"])
    why = collections.Counter(x for r in d.values() if r["verdict"] == "UNDECIDED" for x in r["reasons"])
    why_tw = collections.Counter(x for r in d.values() for h in r["harts"].values() for t in h["twaits"]
                                 if t["cls"] == "maybe" for x in t["reasons"])
    print(f"{label} files {len(d)}")
    for v in ("PASS", "NO-DEADLINE", "VIOLATION", "UNDECIDED"):
        print(f"{label} files {v} {files[v]}")
    for k in ("every-run", "worst-path"):
        print(f"{label} files VIOLATION {k} {kinds[k]}")
    print(f"{label} harts {sum(harts.values())}")
    for v in ("PASS", "NO-DEADLINE", "VIOLATION", "UNDECIDED"):
        print(f"{label} harts {v} {harts[v]}")
    print(f"{label} twaits {sum(tw.values())}")
    for c, name in (("ok", "in-time"), ("late", "late"), ("maybe", "not-decided")):
        print(f"{label} twaits {name} {tw[c]}")
    for x, n in sorted(why.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"{label} undecided-files reason {x} {n}")
    for x, n in sorted(why_tw.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"{label} undecided-twaits reason {x} {n}")
    print(f"{label} files with an unbounded store {sum('all' in r['written'] for r in d.values())}")
    for f, r in sorted(d.items()):
        if r["verdict"] == "VIOLATION":
            for h, hr in sorted(r["harts"].items()):
                for t in hr["twaits"]:
                    if t["cls"] == "late":
                        s = t["segment"]
                        print(f"{label} late {os.path.basename(f)} hart {h} line {t['line']} {t['kind']} "
                              f"instructions {s['instructions']} period {s['period']}")
