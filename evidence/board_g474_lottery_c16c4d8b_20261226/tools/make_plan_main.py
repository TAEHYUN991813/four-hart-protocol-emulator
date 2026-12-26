#!/usr/bin/env python3
# 추첨 프로토콜·PS/2 등록 시험의 본 목록(plan_main.tsv)을 개발 목록(dev_all.tsv)에서 만드는 도구: 줄은 같고 시드만 sha256 으로 새로 정함
"""usage: python3 -B make_plan_main.py <seed text>  > plan_main.tsv
Each row of dev_all.tsv with a new seed: the first word of SHA-256(<seed text> <row name>), so nobody picks it. The seed stands in the
board arguments (seed=...), in the PC arguments, or in both; both get the same new one. The rows of the DS1302 have it in the PC arguments only."""
import hashlib, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
text = sys.argv[1]
print("# part\tG474 program\tboard script\timages\tkey\tseconds\tboard args\tPC script\tPC args   (seeds from SHA-256 of \"%s <part>\")" % text)
for l in open(HERE + "/dev_all.tsv", encoding="utf8"):
    if not l.strip() or l[0] == "#":
        continue
    c = l.rstrip("\n").split("\t")
    m = re.search(r"seed=([0-9a-f]+)", c[6])
    old = m.group(1) if m else re.search(r"\bd513[0-9a-f]{4}\b", c[8]).group(0)
    new = "%08x" % (int.from_bytes(hashlib.sha256(("%s %s" % (text, c[0])).encode()).digest()[:4], "big") or 1)
    assert c[8].split().count(old) == (0 if c[1] in ("mbus", "hdq") else 1), (c[0], old, c[8])
    c[6] = c[6].replace("seed=" + old, "seed=" + new)
    c[8] = " ".join(new if x == old else x for x in c[8].split())
    print("\t".join(c))
