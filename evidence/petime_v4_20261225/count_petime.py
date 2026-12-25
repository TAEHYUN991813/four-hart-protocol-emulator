#!/usr/bin/env python3
# petime 의 파일별 출력을 판정 표(results.tsv)와 합계(totals.txt), 두 묶음의 원문(out_unknown.txt, out_zero.txt)으로 모으는 집계기. 시험용 사본(버그를 심은 *_bug_* 열다섯 개와 ds1302_tick10us)은 따로 셈
"""usage: count_petime.py <folder with rc.txt and <file>.a / .b> <output folder>"""
import collections, re, sys
src, out = sys.argv[1:3]; F = sorted(l.split()[2] for l in open(f"{src}/rc.txt"))
C = {(g, s): [collections.Counter() for _ in range(3)] for g in ("firmware", "test copies") for s in "ab"}   # files, harts, twaits
rows, raw = [], {"a": [], "b": []}
for f in F:
    g = "test copies" if "_bug_" in f or "ds1302_tick10us" in f else "firmware"; r = [f, g]
    for s in "ab":
        t = re.sub(r'File "[^"]*/tools/', 'File "tools/', open(f"{src}/{f.replace('/', '_')}.{s}").read()); raw[s].append(f"==== {f}\n{t}"); V, H, T = C[g, s]
        if "AssertionError" in t: v = "NOT-READ"
        else:
            v = re.match(r"\S+: (PASS|NO-DEADLINE|VIOLATION|UNDECIDED)", t)[1]
            for h, reach, ok in re.findall(r"^\s+hart \d \(entry \d+\): ([A-Z-]+), (\d+) twait reached, (\d+) always in time", t, re.M): H[h] += 1; T["reached"] += int(reach); T["in time"] += int(ok)
        V[v] += 1; r.append(v)
    rows.append(r)
open(f"{out}/results.tsv", "w").write("file\tgroup\tdata_memory_unknown\tevery_setting_0\n" + "".join("\t".join(r) + "\n" for r in rows))
K = ("PASS", "NO-DEADLINE", "VIOLATION", "UNDECIDED")
with open(f"{out}/totals.txt", "w") as o:
    for (g, s), (V, H, T) in C.items():
        print(f"{g}, {'data memory unknown' if s == 'a' else 'every setting 0'}: {sum(V.values())} files: " + ", ".join(f"{k} {V[k]}" for k in K + ("NOT-READ",)), file=o)
        print("  harts: " + ", ".join(f"{k} {H[k]}" for k in K) + f"; twait reached {T['reached']}, always in time {T['in time']}", file=o)
for s, n in (("a", "out_unknown.txt"), ("b", "out_zero.txt")): open(f"{out}/{n}", "w").write("".join(raw[s]))
print(open(f"{out}/totals.txt").read(), end="")
