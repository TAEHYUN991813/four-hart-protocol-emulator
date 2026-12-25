#!/usr/bin/env python3
# inject_spi 보드 기록(inject.jsonl)을 시뮬 예측과 대조해 칩이 주입한 오류를 G474 가 같은 프레임에서 같은 상태로 판정했는지 확인하는 도구
"""usage: python3 judge_inject.py <inject.jsonl> [<inject_prediction_20261123.json>]

For every case: the chip's TRY, RES and table counts equal the prediction; the G474's frames
(kind, bit count, status, and for data frames the bytes) equal the predicted frames one for
one. Datasheet-free checks beside it: the clean case has one data frame of 40 bits whose last
byte is the CRC-8 (07h) of the payload; the table case's first data frame has 25 bits (the
extra SCK pulse, status 2) and its second a CRC byte XOR 80h (status 1). The first line must
carry a drand round. Prints the checks and 'INJ_JUDGE AGREES' or 'INJ_JUDGE DIFFERS'.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    lines = [json.loads(l) for l in open(argv[0]) if l.strip()]
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "inject_prediction_20261123.json")))["cases"]
    pay = json.load(open(os.path.join(HERE, "inject_cases.json")))["payload"]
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
        c = g["chip"]
        say(c["try"] == w["try"] and c["res"] == w["res"] and c["counts"] == w["counts"],
            "%s chip: TRY %d RES %d counts %s (predicted %d %d %s)" % (name, c["try"], c["res"], c["counts"], w["try"], w["res"], w["counts"]))
        pf = [(f["kind"], f["bits"], f.get("status", f.get("sent")), f["bytes"] if f["kind"] == "data" else None) for f in w["frames"]]
        gf = [(f["kind"], f["bits"], f["status"], f["bytes"] if f["kind"] == "data" else None) for f in g["frames"]]
        say(pf == gf and g.get("idle"), "%s G474 frames %s" % (name, [(k, b, s) for k, b, s, _ in gf]))
        if pf != gf:
            print("      predicted %s" % [(k, b, s) for k, b, s, _ in pf])
    if "clean" in got:
        d = [f for f in got["clean"]["frames"] if f["kind"] == "data"]
        say(len(d) == 1 and d[0]["bits"] == 40 and d[0]["bytes"] == pay + [crc8(pay)],
            "clean: one 40-bit frame, CRC-8 %02x of the payload" % crc8(pay))
    if "table" in got:
        d = [f for f in got["table"]["frames"] if f["kind"] == "data"]
        say(len(d) >= 2 and d[0]["bits"] == 25 and d[0]["status"] == 2 and d[1]["bytes"][4:5] == [crc8(pay) ^ 0x80] and d[1]["status"] == 1,
            "table: extra SCK pulse seen (25 bits, status 2), flipped CRC seen (status 1)")
    print("INJ_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
