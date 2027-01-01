#!/usr/bin/env python3
# 다시 돌린 결과가 저장된 결과와 녹음마다 같은지 견주는 도구(걸린 시간만 빼고 모두)
# SPDX-License-Identifier: Apache-2.0
"""usage: same.py RECORDED.jsonl AGAIN.jsonl [AGAIN.jsonl ...]

Every line of AGAIN must be the line of RECORDED for the same recording: the lists that both sides read, the verdict, the counters.
Only the seconds that it took may differ. The last line is SAME n or DIFFERENT n of m; exit code 0 or 1."""
import json
import sys


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [{k: v for k, v in json.loads(x).items() if k != "s"} for x in f]


recorded = {r["path"]: r for r in rows(sys.argv[1])}
again = [r for path in sys.argv[2:] for r in rows(path)]
bad = [r for r in again if r != recorded.get(r["path"])]
for r in bad:
    was = recorded.get(r["path"], {})
    print(r["path"])
    for k in sorted({*r, *was}):
        if r.get(k) != was.get(k):
            print(f"    {k}: {str(was.get(k))[:200]} -> {str(r.get(k))[:200]}")
print(f"DIFFERENT {len(bad)} of {len(again)}" if bad or not again else f"SAME {len(again)}")
sys.exit(1 if bad or not again else 0)
