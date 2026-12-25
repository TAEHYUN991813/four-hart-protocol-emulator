#!/usr/bin/env python3
# Microwire 보드 기록(mw.log)을 시뮬 예측과 바이트 단위로 대조하고 93LC46B 데이터시트 값(dummy 0, 프리셋 word, 쓰기/지우기/EWDS 결과, 순차 읽기 wrap)을 따로 확인하는 판정 도구
"""usage: python3 judge_mw.py <mw.log> [<mw_prediction_20261123.json>]

AGREES only when all hold:
  - every T step's reply equals the prediction byte for byte;
  - every P step (busy poll) ended done, with the predicted last reply (the poll count is only
    printed: it depends on the programming time against the G474's byte time);
  - datasheet values from the replies themselves (93LC46B, DS20001749K): the dummy bit before
    the data of every READ is 0; READ 5 gives the preset word 05FAh before and after the
    refused WRITE under EWDS; words 3, 4 read back 1234h, A5C3h after the WRITEs; word 3 reads
    FFFFh after the ERASE; the sequential READ from 62 gives words 62, 63, 0, 1 (wrap);
  - the log starts with a drand round and ends with 'MW END'.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r"MW (\d+) (\S+) (T n \d+|P polls (\d+) done (\d)):((?: [0-9a-f]{2})*)$")


def words_of(rx, n):
    """The n data words at the end of a READ reply, and the dummy bit before them."""
    data = rx[len(rx) - 2 * n:]
    dummy = rx[len(rx) - 2 * n - 1] & 1
    return [(data[2 * i] << 8) | data[2 * i + 1] for i in range(n)], dummy


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    seq = json.load(open(os.path.join(HERE, "mw_seq.json")))
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "mw_prediction_20261123.json")))["steps"]
    raw = [l.strip() for l in open(argv[0], errors="replace") if l.strip()]
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    rounds = []
    if raw and raw[0].startswith("DRAND "):
        d = json.loads(raw[0][6:])
        rounds = [v.get("round") for v in d.get("drand", {}).values() if isinstance(v, dict)]
    say(any(rounds), "drand at start: rounds %s" % rounds)
    say(raw and raw[-1] == "MW END", "ends with 'MW END'")
    got = {}
    for l in raw:
        m = LINE.match(l)
        if m:
            got[int(m.group(1))] = {"name": m.group(2), "poll": m.group(4) is not None,
                                    "polls": int(m.group(4) or 0), "done": m.group(5) == "1",
                                    "rx": [int(x, 16) for x in m.group(6).split()]}
    rx = {}
    for w in pred:
        g = got.get(w["step"])
        if g is None or g["name"] != w["name"]:
            say(False, "step %d %s: no line" % (w["step"], w["name"]))
            continue
        rx[w["name"]] = g["rx"]
        if "rx" in w:
            say(g["rx"] == w["rx"], "step %d %s: %s" % (w["step"], w["name"], " ".join("%02x" % b for b in g["rx"])))
            if g["rx"] != w["rx"]:
                print("      predicted %s" % " ".join("%02x" % b for b in w["rx"]))
        else:
            say(g["done"] and g["rx"] == w["last"], "step %d %s: done %s after %d polls (predicted %d), last %s"
                % (w["step"], w["name"], g["done"], g["polls"], w["polls"], " ".join("%02x" % b for b in g["rx"])))
    pre = seq["preset"]
    checks = [("read_5_preset", 1, [pre[5]]), ("read_3_4", 2, [0x1234, 0xA5C3]), ("read_3_erased", 1, [0xFFFF]),
              ("read_62_wrap", 4, [pre[62], pre[63], pre[0], pre[1]]), ("read_5_after_refused", 1, [pre[5]])]
    for name, n, want in checks:
        if name not in rx:
            continue
        ws, dummy = words_of(rx[name], n)
        say(ws == want and dummy == 0, "datasheet: %s gives %s, dummy bit %d (want %s, 0)"
            % (name, " ".join("%04X" % x for x in ws), dummy, " ".join("%04X" % x for x in want)))
    print("MW_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
