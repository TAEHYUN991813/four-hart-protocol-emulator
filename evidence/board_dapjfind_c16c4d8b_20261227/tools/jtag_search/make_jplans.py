#!/usr/bin/env python3
# JTAG 찾기 시험의 계획표(개발용, 본 시험용)를 만드는 스크립트: 블록의 순서와 씨앗은 해시에서 나옴
"""usage: python3 -B make_jplans.py        writes plan_jfind_dev.tsv and plan_jfind.tsv next to this file

One line is one block: the program is loaded afresh, searches if it has a search, and then OpenOCD makes its connections and ARM's code its scans."""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FAST, SLOW = 2600, 1500         # kHz as asked for; really 1.70 and 1.14 MHz
HEAD = "# name\tkey in images_jfind.json\t-\tclocks in kHz as asked for\tOpenOCD connections (map: tests of each place)\tscans of ARM's list\t-\tseed\tlimit in s\n"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def plan(name, what, tests, connects, scans, blocks, fixed, controls, longs):
    rows = [("plain%d", "plain", c, blocks) for c in (FAST, SLOW)] + [("find%d", "find", c, blocks) for c in (FAST, SLOW)] + [("fixed%d", "fixed", c, fixed) for c in (FAST, SLOW)]
    rows += [("ctl_swap%d", "swap", FAST, controls), ("ctl_ignore%d", "ignore", FAST, controls)]
    out, used = [], {}
    for form, key, khz, n in rows:
        for _ in range(n):
            used[form] = used.get(form, 0) + 1
            out.append((form % used[form], key, khz))
    out.sort(key=lambda r: sha("%s order %s" % (what, r[0])))
    line = lambda r, key, khz, c, s, limit: "\t".join(map(str, (r, key, "-", khz, c, s, 0, sha("%s seed %s" % (what, r))[:8], limit))) + "\n"
    with open(os.path.join(HERE, name), "w") as f:
        f.write(HEAD + line("map1", "fixed", "%d,%d" % (FAST, SLOW), tests, 0, 120))
        for r, key, khz in out:
            f.write(line(r, key, khz, connects, scans, 120))
        for i, (khz, n) in enumerate(longs):
            f.write(line("long%d" % (i + 1), "find", khz, 2, n, 600))
        f.write(line("map2", "fixed", "%d,%d" % (FAST, SLOW), tests, 0, 120))
    print(name, len(out) + 2 + len(longs), "rows")


if __name__ == "__main__":
    plan("plan_jfind_dev.tsv", "jtag search development 20261227", 10, 5, 100, 2, 2, 1, ((FAST, 3000), (SLOW, 1000)))
    plan("plan_jfind.tsv", "jtag search registered 20261227", 20, 10, 100, 10, 5, 2, ((FAST, 100000),))
