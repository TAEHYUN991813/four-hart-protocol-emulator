#!/usr/bin/env python3
# UART 보드 기록(uart.jsonl)을 시뮬 예측과 대조해 형식마다 칩→G474 문자(오류 플래그 없음)와 G474→칩 보고 바이트가 맞는지 확인하는 판정 도구
"""usage: python3 judge_uart.py <uart.jsonl> [<uart_prediction_20261123.json>]

For every format of uart_cases.json AGREES needs:
  - the G474's USART1 received the chip's n characters as predicted, each with no PE, FE,
    NE or ORE flag;
  - the G474 sent its bytes ('UART TX <n>') and the chip's report equals the prediction (the
    G474's bytes, as uart_gen reports them), with OVR 0 and no late flag;
  - the record starts with a drand round.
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
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "uart_prediction_20261123.json")))["formats"]
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    rounds = [v.get("round") for v in lines[0].get("drand", {}).values() if isinstance(v, dict)] if lines else []
    say(any(rounds), "drand at start: rounds %s" % rounds)
    got = {l["format"]: l for l in lines[1:] if "format" in l}
    for name, w in pred.items():
        g = got.get(name)
        if g is None:
            say(False, "%s: no record" % name)
            continue
        want_rx = [[x["value"], 0] for x in w["g474_rx"]]
        say(g["g474_rx"] == want_rx and [x["value"] for x in w["g474_rx"]] == w["chip_sent"],
            "%s chip -> G474: %s" % (name, " ".join("%02x/%d" % (v, f) for v, f in g["g474_rx"])))
        c = g["chip"]
        say(g["g474_tx"] == len(w["g474_sent"]) and c["report"] == w["chip_report"] and c["ovr"] == 0 and list(c["late"]) == [0, 0],
            "%s G474 -> chip: sent %s, report %s, OVR %s, late %s" % (name, g["g474_tx"], " ".join("%02x" % x for x in c["report"]), c["ovr"], c["late"]))
        if c["report"] != w["chip_report"]:
            print("      predicted %s" % " ".join("%02x" % x for x in w["chip_report"]))
    print("UART_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
