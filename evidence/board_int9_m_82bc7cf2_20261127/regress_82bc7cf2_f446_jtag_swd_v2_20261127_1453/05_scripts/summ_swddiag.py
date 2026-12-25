#!/usr/bin/env python3
# swddiag 기록(f446.jsonl 의 mode swddiag 줄)을 펌웨어·HALF·idle 별로 세션 통과 수와 첫 실패 전송으로 묶는 요약 도구
"""usage: python3 summ_swddiag.py <f446.jsonl> [<f446_expect.json>]
A session passes when every transfer has status ACK 1 with no parity error (status 0x1), the four DPIDR
reads and the last one equal the RM0390 DPIDR, CTRL/STAT has bits 31 and 29 set."""
import json, os, sys
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
exp = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "f446_expect.json")))
DP = exp["swd"]["dpidr"]
g = defaultdict(lambda: [0, 0, defaultdict(int)])
for l in open(sys.argv[1]):
    if not l.strip():
        continue
    r = json.loads(l).get("run", {})
    if r.get("mode") != "swddiag":
        continue
    k = (r["image"], r["half"], r["idle"])
    first = None
    for idx, (name, st, v) in enumerate(r["t"]):
        bad = st != 1 or (name == "dpidr" and v != DP) or (name == "ctrlstat" and (v is None or v & 0xA0000000 != 0xA0000000))
        if bad:
            first = "%d:%s st %s v %s" % (idx, name, st, v if v is None else "0x%08X" % v)
            break
    g[k][1] += 1
    if first is None:
        g[k][0] += 1
    else:
        g[k][2][first.split(" v ")[0]] += 1
for k in sorted(g):
    p, n, f = g[k]
    print("%-24s HALF %4d idle %d: %d of %d sessions pass; first failures %s" % (k[0], k[1], k[2], p, n, dict(f)))
