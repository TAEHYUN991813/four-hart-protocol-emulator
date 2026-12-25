#!/usr/bin/env python3
# spi_master_gen 보드 기록(smg.jsonl)을 시뮬 예측과 대조해 모드 0~3 과 LSB first 마다 칩과 G474 가 같은 바이트를 주고받았는지 확인하는 도구
"""usage: python3 judge_smg.py <smg.jsonl> [<smg_prediction_20261123.json>]

For every case (mode 0, 1, 2, 3 and mode 0 LSB first) AGREES needs:
  - the chip's reply (8 MISO bytes) equals the bytes the G474 loads, (3Ch + 40h d + 11h i) & FFh,
    as predicted, and the chip's late flags are 0;
  - the G474 saw exactly one CS frame of the predicted mode, with the 8 MOSI bytes the chip
    sent (as the prediction's slave model took them);
  - the SCK level at the CS fall and at the CS rise is the CPOL of the mode, and there were 128
    SCK edges (16 per byte) in the frame;
  - the record starts with a drand round.
Prints the checks and 'SMG_JUDGE AGREES' or 'SMG_JUDGE DIFFERS'.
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
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "smg_prediction_20261123.json")))["cases"]
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    rounds = [v.get("round") for v in lines[0].get("drand", {}).values() if isinstance(v, dict)] if lines else []
    say(any(rounds), "drand at start: rounds %s" % rounds)
    got = {l["case"]: l for l in lines[1:] if "case" in l}
    for name, w in pred.items():
        g = got.get(name)
        if g is None:
            say(False, "%s: no record" % name)
            continue
        m, cpol = w["mode"], (w["mode"] >> 1) & 1
        c = g["chip"]
        say(c["reply"] == w["reply"] == w["g474_tx"] and list(c["late"]) == [0, 0],
            "%s chip: reply %s, late %s" % (name, " ".join("%02x" % x for x in c["reply"]), c["late"]))
        if c["reply"] != w["reply"]:
            print("      predicted %s" % " ".join("%02x" % x for x in w["reply"]))
        fr = g["frames"]
        want_rx = w["slave_frames"][0]
        say(len(fr) == 1 and g.get("idle") and fr[0]["mode"] == m and fr[0]["rx"] == want_rx == w["mosi_sent"],
            "%s G474: frames %d, mode %s, rx %s" % (name, len(fr), fr[0]["mode"] if fr else None,
                                                   " ".join("%02x" % x for x in fr[0]["rx"]) if fr else ""))
        if fr and fr[0]["rx"] != want_rx:
            print("      predicted %s" % " ".join("%02x" % x for x in want_rx))
        say(fr and fr[0]["idle_fall"] == cpol and fr[0]["idle_rise"] == cpol and fr[0]["edges"] == 128,
            "%s: SCK %s at CS fall, %s at CS rise (CPOL %d), %s edges (want 128)" % (
                name, fr[0]["idle_fall"] if fr else "-", fr[0]["idle_rise"] if fr else "-", cpol, fr[0]["edges"] if fr else "-"))
    print("SMG_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
