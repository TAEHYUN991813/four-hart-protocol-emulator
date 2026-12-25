# 보드 sweep 기록(sweep.tsv)을 예측 표와 대조해 오프셋마다 판정하고 창의 양 끝이 예측 허용 범위 안인지 출력하는 판정 도구(누구나 다시 계산 가능)
"""usage: python3 judge_sweep.py <sweep.tsv> [<prediction.json>]

sweep.tsv: the board record written by drive_pel_sweep.py (br, off, run, miso, ok, time).
prediction.json: the prediction committed before the run (default: prediction_20261123.json
beside this file). For each BR the offsets are classed by the MISO bytes the G474 read
(pass, early, late, mixed, other; the same classes as test_pel_sweep_g474.classify), an
offset passes when every repeat passes, and the window is the run of passing offsets that
contains 0. The run agrees with the prediction when, for each BR in it, each end of the
window lies within the tolerance the prediction gives for it.
"""
import csv
import json
import os
import sys

REGS = [0xA5, 0x5A, 0xC3, 0x3C]


def classify(b):
    if b[1:] == REGS:
        return "pass"
    if b[1:] == [((w << 1) | (w >> 7)) & 0xFF for w in REGS]:
        return "early"
    if b[1:] == [(w >> 1) | (w & 0x80) for w in REGS]:
        return "late"
    return "mixed" if len(b) == 5 else "other"


def main():
    rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
    pred = json.load(open(sys.argv[2] if len(sys.argv) > 2 else
                          os.path.join(os.path.dirname(os.path.abspath(__file__)), "prediction_20261123.json")))
    verdict = True
    for br in sorted({r["br"] for r in rows}):
        by = {}
        for r in rows:
            if r["br"] != br:
                continue
            try:
                b = [int(x, 16) for x in r["miso"].split()]
            except ValueError:
                b = []
            by.setdefault(int(r["off"]), []).append(classify(b))
        offs = sorted(by)
        cls = {o: (by[o][0] if len(set(by[o])) == 1 else "varies") for o in offs}
        passing = [o for o in offs if cls[o] == "pass"]
        print(f"BR {br}: " + " ".join(f"{o:+d}:{cls[o]}({by[o].count('pass')}/{len(by[o])})" for o in offs))
        if 0 not in passing:
            print(f"BR {br}: offset 0 does not pass")
            verdict = False
            continue
        step = min((b - a for a, b in zip(offs, offs[1:])), default=1)
        lo = 0
        while lo - step in passing:
            lo -= step
        hi = 0
        while hi + step in passing:
            hi += step
        p = pred.get(br)
        if not p:
            print(f"BR {br}: window {lo:+d} to {hi:+d} clocks (no prediction for this BR)")
            continue
        ok_lo = abs(lo - p["lo"]) <= p["tol_lo"]
        ok_hi = abs(hi - p["hi"]) <= p["tol_hi"]
        verdict &= ok_lo and ok_hi
        print(f"BR {br}: window {lo:+d} to {hi:+d} clocks; predicted {p['lo']:+d} (+-{p['tol_lo']}) to "
              f"{p['hi']:+d} (+-{p['tol_hi']}): {'AGREES' if ok_lo and ok_hi else 'DIFFERS'}")
    print("SWEEP_JUDGE", "AGREES" if verdict else "DIFFERS")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
