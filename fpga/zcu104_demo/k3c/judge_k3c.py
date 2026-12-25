#!/usr/bin/env python3
# K3c 보드 기록(react, reactd, pel8 의 sweep.tsv)을 시뮬 예측과 대조해 반응형이 창의 앞쪽에 닿지 못하고 launcher 는 닿는지 판정하는 도구
"""usage: python3 judge_k3c.py <out dir> [<prediction.json>]

<out dir> holds react/sweep.tsv, reactd/sweep.tsv and pel8/sweep.tsv, written by drive_k3c.py
(columns br, off, run, miso, ok, time; `off` is the delay in loop passes for reactd and the
launch offset for pel8). A value passes when every repeat read 00 A5 5A C3 3C.

The run agrees with prediction_k3c_20261123.json (made in simulation before the board run)
when all of these hold:
  (a) react passes at BR 6 and at BR 7;
  (b) reactd: the passing delays are 0 .. d_last with no gap, and d_last is within the
      tolerance of the prediction at each BR;
  (c) pel8 at BR 6: the passing offsets form one run whose low and high ends are within the
      tolerance of the prediction, and it contains an offset of -10 or below;
  (d) the contrast: the low end of pel8's run is below the lowest MISO change time of a
      reactive reply in the simulation (react, fall to MISO) by more than 20 clocks.
Prints each check and 'K3C_JUDGE AGREES' or 'K3C_JUDGE DIFFERS'.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def passes(path):
    """{br: {value: all repeats right}} of one sweep.tsv."""
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            d = out.setdefault(int(r["br"]), {})
            v = int(r["off"])
            d[v] = d.get(v, True) and r["ok"] == "1"
    return out


def run_of(d):
    ok = sorted(v for v, good in d.items() if good)
    return ok


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    out = argv[0]
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "prediction_k3c_20261123.json")))
    j = pred["judge"]
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    try:
        react = passes(os.path.join(out, "react", "sweep.tsv"))
        reactd = passes(os.path.join(out, "reactd", "sweep.tsv"))
        pel8 = passes(os.path.join(out, "pel8", "sweep.tsv"))
    except OSError as e:
        print("WRONG missing record:", e)
        print("K3C_JUDGE DIFFERS")
        return 1
    for br in (6, 7):
        d = react.get(br, {})
        say(d and all(d.values()), "react BR %d: %s" % (br, "pass" if d and all(d.values()) else d))
    for br in (6, 7):
        d = reactd.get(br, {})
        p = j["reactd"][str(br)]
        good = run_of(d)
        last = good[-1] if good else None
        contiguous = bool(good) and good[0] == min(d) and all(d[v] for v in d if v <= last)
        say(contiguous and last is not None and abs(last - p["last_pass"]) <= p["tol"] and not any(d[v] for v in d if v > last),
            "reactd BR %d: passes for delays %s, last %s (predicted %d +- %d)" % (br, good, last, p["last_pass"], p["tol"]))
    d = pel8.get(6, {})
    p = j["pel8"]["6"]
    good = run_of(d)
    one_run = bool(good) and all(d.get(v) for v in range(good[0], good[-1] + 1) if v in d)
    say(one_run and abs(good[0] - p["low"]) <= p["low_tol"] and abs(good[-1] - p["high"]) <= p["high_tol"] and good[0] <= -10,
        "pel8 BR 6: window %s .. %s (predicted %+d .. %+d, +- %d)" % (good[0] if good else None, good[-1] if good else None,
                                                                     p["low"], p["high"], p["low_tol"]))
    react_lo = pred["sim"]["react"]["6"]["0"]["fall_to_miso_clocks"][0]
    say(bool(good) and react_lo - good[0] > 20,
        "contrast BR 6: a reactive reply changes MISO %.1f clocks after the SCK fall at the earliest (simulation); "
        "the launcher's window starts at %s clocks on the board" % (react_lo, good[0] if good else None))
    print("K3C_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
