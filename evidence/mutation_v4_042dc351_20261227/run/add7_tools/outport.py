#!/usr/bin/env python3
# 인스턴스의 출력 포트 연결을 바꾼 변이를 찾아, weak 기록에서 감시가 없는 변이(모든 case 에서 감염)로 고쳐 적는 도구 (PREREG_mut_v4 덧붙임 7)
"""usage: outport.py list <OUT>     the mutants whose edit is in the connection of an output or inout port of an instance
       outport.py fix  <OUT>     append to mut/work/records.jsonl one corrected `weakgroup` row per weak group: these ids move
                                 from `ids` (monitored) to `always` (no monitor, infected in every case). Every reader of the
                                 records takes the last row of a group. No row is changed or removed.
OUT is the output folder of run_mut_v4.sh. last line: OUTPORT_LIST <n> or OUTPORT_FIX <n groups>"""
import json, os, sys

what, OUT = sys.argv[1], sys.argv[2]
T, M = OUT + "/tree", OUT + "/mut"; REC = M + "/work/records.jsonl"
sys.dont_write_bytecode = True
sys.path.insert(0, T + "/tools/mutation")
import mutinf                                   # the registered tool: its classify() says which edits got a port monitor
from vparse import Parser
from mutgen import DEFINES, FILES

text, ports = {}, {}
for f in FILES + mutinf.STUBS:
    text[f] = open(os.path.join(T, "src", f), encoding="utf8").read()
    for mod in Parser(text[f], DEFINES.get(f, ())).parse():
        ports[mod["name"]] = mod["ports"]
found, n = [], {}
muts = json.load(open(M + "/mutants.json", encoding="utf8"))["mutants"]
for f in FILES:
    p = Parser(text[f], DEFINES.get(f, ())); mods = p.parse()
    for mod in mods:
        mod["tok"] = p.t
    for m in (m for m in muts if m["file"] == f):
        c = mutinf.classify(text[f], mods, m, ports)
        if c[0] != "port":
            continue
        mod, (a, b) = c[1], c[3]
        site = next(s for s in mod["sites"] if s["ctx"] == "expr" and "." in s["where"]
                    and (p.t[s["node"].start].start, p.t[s["node"].end - 1].end) == (a, b))
        inst, port = site["where"].split(".", 1)
        kind = next(x[0] for x in mod["instances"] if x[1] == inst)
        d = next(x[0] for x in ports[kind] if x[3] == port)
        n[d] = n.get(d, 0) + 1
        if d != "input":
            found.append((m["id"], f"{f}:{m['line']}", f"{kind} {inst}.{port}", d, f"{m['op']} {m['desc']}"))
if what == "list":
    for r in found:
        print("\t".join(r))
    print("port connections by direction:", n)
    print(f"OUTPORT_LIST {len(found)}")
elif what == "fix":
    ids = {r[0] for r in found}
    last = {}
    for line in open(REC, encoding="utf8"):
        r = json.loads(line)
        if r["kind"] == "weakgroup":
            last[r["group"]] = r
    new = []
    for g, r in last.items():
        if not ids & set(r["ids"]):
            continue
        new.append({"kind": "weakgroup", "group": g, "ids": [i for i in r["ids"] if i not in ids],
                    "always": sorted(set(r["always"]) | (ids & set(r["ids"]))), "cases": r["cases"], "corrects": "PREREG_mut_v4_ADD7"})
    with open(REC, "a", encoding="utf8") as fh:
        for r in new:
            fh.write(json.dumps(r) + "\n")
            print(r["group"], "monitored", len(r["ids"]), "without a monitor", len(r["always"]))
    print(f"OUTPORT_FIX {len(new)}")
else:
    sys.exit(__doc__)
