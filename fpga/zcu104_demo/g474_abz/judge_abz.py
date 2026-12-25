#!/usr/bin/env python3
# ABZ 보드 기록(abz.jsonl)을 시뮬 예측과 대조해 G474 TIM3 encoder 와 TIM2 의 계수가 칩이 낸 상태 수, 방향, index 와 맞는지 판정하는 도구
"""usage: python3 judge_abz.py <abz.jsonl> [<abz_prediction_20261123.json>]

After each move the G474's TIM3 count (encoder x4, from 0 after the start) must equal the
prediction: forward n states count down by n, reverse count up by n (RM0440 Table 296 with
TI1 = B, TI2 = A), modulo 65536; the TIM2 count of Z rising edges must equal the prediction;
the chip's own counter (CNT, CERR, CIDX) must equal the simulation's. The first line must
carry a drand round. Prints one line per move and 'ABZ_JUDGE AGREES' or 'ABZ_JUDGE DIFFERS'.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    lines = [json.loads(l) for l in open(argv[0]) if l.strip()]
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "abz_prediction_20261123.json")))
    want = pred["after_each_move"]
    ok = True
    head, rows = lines[0], [l for l in lines[1:] if "move" in l]
    rounds = [v.get("round") for v in head.get("drand", {}).values() if isinstance(v, dict)]
    good = any(rounds)
    print(("ok    " if good else "WRONG ") + "drand at start: rounds %s" % rounds)
    ok &= good
    if len(rows) != len(want):
        print("WRONG %d moves recorded, %d predicted" % (len(rows), len(want)))
        ok = False
    for r, w in zip(rows, want):
        same = r["tim3"] == w["tim3"] and r["z"] == w["z"] and \
            all(r["chip"][k] == w["chip"][k] for k in ("cnt", "cerr", "cidx"))
        ok &= same
        print(("ok    " if same else "WRONG ") + "move %d: TIM3 %d Z %d chip %s; predicted TIM3 %d Z %d chip %s"
              % (r["move"], r["tim3"], r["z"], r["chip"], w["tim3"], w["z"], w["chip"]))
    print("ABZ_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
