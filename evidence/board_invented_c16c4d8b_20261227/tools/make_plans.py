#!/usr/bin/env python3
# 보드 시험 목록(plan_dev.tsv, plan_dev2.tsv, plan_dev3.tsv 개발용, plan_main.tsv 등록용)을 만드는 도구: 줄의 순서, 수, 시간, 대조군의 목록은 여기 표에서 나오고 나머지 시드는 글에서 sha256 으로 나옴
"""usage: python3 -B make_plans.py dev                > plan_dev.tsv
       python3 -B make_plans.py dev2               > plan_dev2.tsv      (the second development run: other seeds)
       IDS="od ds fd" python3 -B make_plans.py dev3 > plan_dev3.tsv      (the third one: the three that were changed after the second, longer lists)
       python3 -B make_plans.py main <seed text>   > plan_main.tsv
IDS="<id> <id> ..." in the environment takes only these protocols; the runner, make_prereg.py and the evidence builder take theirs from the plan.
Each protocol: right exchanges, exchanges of which about half have a fault, and one control row for each planted mistake that is used.
The protocols that use W2 and W3 (ds, fd) come last. The seed of a right or faulty row is the first word of SHA-256("<seed text> <row>"), so
nobody picks it; the seed text of the main plan is the SHA-256 of the result lines of the last development run, which nobody can choose either.
A control has a fixed list, the same in every plan: one with which the judge noticed the mistake in the co-simulation. Another list may hold no
exchange in which the mistake shows. The planted mistakes are named by their number here, counted from 1 in the order of their names."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = ["w1", "w2", "cd", "od", "cb", "dp", "ds", "fd"]
IDS = os.environ.get("IDS", "").split() or ALL
NUMBER = {"dev": (20, 20), "dev2": (20, 20), "dev3": (100, 100), "main": (300, 200)}              # exchanges of good, faults
LEFT_OUT = {"cd": [1], "cb": [2], "dp": [2], "fd": [3]}     # PREREG_inv_wires.md says why
CONTROL = {                                                 # number -> kind, seed, exchanges
    "w1": {k: ("faults", "7e0d4440", 200) for k in (1, 2, 3)},
    "w2": {k: ("faults", "3138c23d", 100) for k in (1, 2, 3)},
    "cd": {k: ("faults", "f91ac2f0", 200) for k in (2, 3)},
    "od": {k: ("faults", "bacef3f8", 200) for k in (1, 2, 3)},
    "cb": {k: ("faults", "ebd0d91e", 40) for k in (1, 3)},
    "dp": {k: ("faults", "daa02adc", 200) for k in (1, 3)},
    "ds": {k: ("faults", "3ae865d7", 200) for k in (1, 2, 3)},
    "fd": {k: ("faults", "c303", 200) for k in (1, 2)},
}
SLOW = {"cb": 5}                                            # more seconds than the others: up to 0.1 s for each exchange

mode = sys.argv[1]
if [i for i in ALL if i in IDS] != IDS:
    sys.exit("IDS: only these, in this order: " + " ".join(ALL))
text = {"dev": "development", "dev2": "development 2", "dev3": "development 3"}.get(mode) or sys.argv[2]
keys = json.load(open(HERE + "/chip/images_inv.json"))
rows = []
for i in IDS:
    rows += [(i + "_good", i, i, "good", None, NUMBER[mode][0]), (i + "_faults", i, i, "faults", None, NUMBER[mode][1])]
    for number, k in enumerate(sorted(k for k in keys if k.startswith(i + "_")), 1):
        if number not in LEFT_OUT.get(i, []):
            rows.append(("ctl_" + k, i, k) + CONTROL[i][number])
print("# row\tid\tkey in images_inv.json\tkind\tseed\tn\tseconds   (seeds from SHA-256 of \"%s <row>\", controls with fixed lists)" % text)
for name, i, k, kind, seed, n in rows:
    seed = seed or "%08x" % (int.from_bytes(hashlib.sha256(("%s %s" % (text, name)).encode()).digest()[:4], "big") or 1)
    print("%s\t%s\t%s\t%s\t%s\t%d\t%d" % (name, i, k, kind, seed, n, 10 + SLOW.get(i, 0) + -(-n // 10)))
