#!/usr/bin/env python3
# 다시 돌린 결과가 저장된 본시험 결과와 프로토콜마다 같은지 견주는 도구(걸린 시간만 빼고 모두)
# SPDX-License-Identifier: Apache-2.0
"""usage: same.py RECORDED.json AGAIN.json [AGAIN.json ...]

Every line of AGAIN must be the line of RECORDED for the same protocol: the rules that were found, the messages asked for, each
verdict, each offset. Only the seconds that it took may differ. The last line is SAME n or DIFFERENT n of m; exit code 0 or 1."""
import json
import sys


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [{k: v for k, v in json.loads(x).items() if k not in ("s", "learn_s")} for x in f]


recorded = {r["id"]: r for r in rows(sys.argv[1])}
again = [r for path in sys.argv[2:] for r in rows(path)]
bad = [r["id"] for r in again if r != recorded.get(r["id"])]
print(f"DIFFERENT {len(bad)} of {len(again)}: {' '.join(bad[:20])}" if bad or not again else f"SAME {len(again)}")
sys.exit(1 if bad or not again else 0)
