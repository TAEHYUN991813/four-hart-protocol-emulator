#!/usr/bin/env python3
# I2C/SMBus 보드 기록(i2c.jsonl)을 시뮬 예측과 대조하고, G474 I2C2 의 하드웨어 PEC 판정(틀린 PEC 에 NACK, PECERR)과 칩의 PEC 검사를 따로 확인하는 판정 도구
"""usage: python3 judge_i2c.py <i2c.jsonl> [<i2c_prediction_20261123.json>]

AGREES only when all hold:
  - every step's chip result equals the prediction (smbus_host: data bytes and STATUS;
    inject_i2c: TRY, RES, the table count), with no late flag;
  - the G474's transaction lines equal the ones the predicted bus record gives (bytes it
    received with the PEC byte, repeated START, bytes it put in TXDR, PECERR, NACKF);
  - SMBus values from the record itself: the word written to 20h reads back 1234h with
    STATUS A0h; the read of F0h ends with A7h (the chip found the G474's wrong PEC); the
    inject_i2c step shows two transactions to 42h, the first with PECERR 1 (the G474's
    hardware NACKed the flipped PEC) and the second with PECERR 0, and TRY 2; 21h then reads
    5678h; the write to 43h gets A1h and no G474 line;
  - the record starts with a drand round.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def expect(txns, addr=0x42, bad_cmd=0xF0):
    """The G474's lines for a bus record (the same rule as ../g474_fwcheck/check_fw.py)."""
    out = []
    for t in txns:
        if not t or t[0] == "Sr" or t[0][0] >> 1 != addr or t[0][1] != "A":
            continue
        w, r, sr, nackf, k = [], [], 0, 0, 1
        while k < len(t) and t[k] != "Sr":
            w.append(t[k][0]); k += 1
        if k < len(t):
            sr = 1
            rd = t[k + 2:]
            r = [x[0] for x in rd]
            nackf = int(bool(rd) and rd[-1][1] == "N")
            if not (w and w[0] == bad_cmd):
                r = r[:-1]
        pecerr = int(not sr and len(w) == 4 and t[4][1] == "N")
        out.append({"w": w, "sr": sr, "r": r, "pecerr": pecerr, "nackf": nackf})
    return out


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    lines = [json.loads(l) for l in open(argv[0]) if l.strip()]
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "i2c_prediction_20261123.json")))["steps"]
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    rounds = [v.get("round") for v in lines[0].get("drand", {}).values() if isinstance(v, dict)] if lines else []
    say(any(rounds), "drand at start: rounds %s" % rounds)
    got = {l["step"]: l for l in lines[1:] if "step" in l}
    for w in pred:
        g = got.get(w["name"])
        if g is None:
            say(False, "%s: no record" % w["name"])
            continue
        c = dict(g["chip"])
        late = c.pop("late", [0, 0])
        say(c == w["chip"] and list(late) == [0, 0], "%s chip %s late %s (predicted %s)" % (w["name"], c, late, w["chip"]))
        want = expect(w["wire"])
        say(g["g474"] == want and (g.get("idle") or not want), "%s G474 %s" % (w["name"], [(x["w"], x["sr"], x["r"], x["pecerr"], x["nackf"]) for x in g["g474"]]))
        if g["g474"] != want:
            print("      want %s" % [(x["w"], x["sr"], x["r"], x["pecerr"], x["nackf"]) for x in want])
    s = lambda n: got.get(n, {"chip": {}, "g474": []})
    say(s("write_20_pec")["chip"].get("status") == 0xA0 and s("read_20_pec")["chip"].get("data") == [0x34, 0x12],
        "SMBus: Write Word 1234h to 20h with PEC, read back 34 12")
    say(s("read_f0_bad_pec")["chip"].get("status") == 0xA7, "SMBus: the chip found the wrong PEC of F0h (A7h)")
    inj = s("inject_pec_flip")
    say(inj["chip"].get("try") == 2 and [x["pecerr"] for x in inj["g474"]] == [1, 0],
        "G474 hardware PEC: flipped PEC NACKed with PECERR, the retry taken (TRY %s, PECERR %s)" % (inj["chip"].get("try"), [x["pecerr"] for x in inj["g474"]]))
    say(s("read_21_pec")["chip"].get("data") == [0x78, 0x56], "the retried write stored 5678h at 21h")
    say(s("addr_43_nack")["chip"].get("status") == 0xA1 and s("addr_43_nack")["g474"] == [], "address 43h NACKed, no G474 line")
    print("I2C_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
