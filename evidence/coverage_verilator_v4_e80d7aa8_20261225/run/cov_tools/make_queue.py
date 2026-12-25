#!/usr/bin/env python3
# 칩 Makefile run 목록에서 끝난 run 을 빼고, 예상 시간이 긴 것부터 대기열로 쓰는 도구
import re, sys
runs, exp, res, only = sys.argv[1:5]
t = dict(l.rstrip("\n").split("\t")[:2] for l in open(exp) if not l.startswith("#"))
done = {l.split("\t")[0] for l in open(res)}
rows = [l.rstrip("\n").split("\t", 1) for l in open(runs)]
rows = [r for r in rows if r[0] not in done and re.search(only, r[0])]
# 시간을 모르는 run 은 길다고 보고 앞에 둔다
for r in sorted(rows, key=lambda r: -float(t.get(r[0], 1e9))):
    print("\t".join(r))
