#!/usr/bin/env python3
# 실제 전선에서 저장한 기록만으로 배우기와 모든 판정을 다시 해서 결과표와 같은지 확인하는 도구 (보드 없이 돌아감)
# SPDX-License-Identifier: Apache-2.0
"""usage: replay.py DRAW.json FOLDER [FOLDER ...]

Each FOLDER holds one stretch of the run on real wires: results.jsonl, what the run reported, and records.jsonl.gz,
what the chip recorded in the lesson and what the microcontroller recorded while the chip spoke.
This program drives nothing. For each protocol it lets the learner learn again from the recorded entries, judges every
message that the chip spoke or understood again, and compares the sheet, each verdict and the outcome with the report.
It also names the protocols of the draw that the folders do not have.

A protocol can be there twice only if the first time ended in "bench", a fault of the test bench; the last time counts.
Where a run broke off, what is there is judged; the report must then not say "right" or "not sure".
"""
import gzip
import json
import os
import sys

import box
import device
from chip import Record


def again(p, raw, said):
    """(sheet, verdicts on the spoken messages, verdicts on the understood ones, outcome or None if the record breaks off)."""
    left = list(raw["heard"])

    def hear(i, prescale):
        if not left:
            raise EOFError
        step, trigger, full, text = left.pop(0)
        if step != prescale:
            raise ValueError(f"the learner asks for time step {prescale}, the record has {step}")
        b = bytes.fromhex(text)
        r = Record(list(zip(b[::2], b[1::2])), trigger, step)
        r.full = full
        return r

    try:
        sheet = box.learner(hear, [bytes.fromhex(x) for x in p["lesson"]])[0]
    except EOFError:
        return None, [], [], None
    except RuntimeError:                                  # the learner itself gave up with an error
        return None, [], [], "wrong"
    if left:
        raise ValueError(f"{len(left)} records were not asked for")
    if sheet is None:
        return None, [], [], "not sure"
    drawn, spoken, understood = {**p["sheet"], "pins": raw["pins"]}, [], []
    for x, (levels, whole, answer, changes) in zip(p["speak"], raw["spoken"]):
        payload = bytes.fromhex(x)
        spoken.append(device.judge(drawn, payload, [tuple(c) for c in changes], levels)[0] and whole and answer == [len(payload)])
    for x, text in zip(p["understand"] + [None] * len(p["damaged"]), said):
        understood.append(text == bytes([0, len(x) // 2]).hex() + x if x else text[:2] == "01" and " " not in text)
    if not all(spoken + understood):
        return sheet, spoken, understood, "wrong"
    whole = len(spoken) == (0 if len(raw["pins"]) == 3 else 8) and len(understood) == 8 + len(p["damaged"])
    return sheet, spoken, understood, "right" if whole else None


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        drawn = {p["id"]: p for p in json.load(f)["protocols"]}
    last, sums, bad = {}, [0, 0, 0, 0], []
    for folder in sys.argv[2:]:
        with open(os.path.join(folder, "results.jsonl"), encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        with gzip.open(os.path.join(folder, "records.jsonl.gz"), "rt", encoding="ascii") as f:
            raws = []
            try:
                raws += (json.loads(line) for line in f)
            except EOFError:                              # the run was stopped while it wrote
                pass
        if [r["id"] for r in rows] != [w["id"] for w in raws]:
            bad.append(f"{folder}: the two files do not list the same protocols")
            continue
        for r, w in zip(rows, raws):
            name = r["id"]
            if last.get(name, "bench") != "bench":
                bad.append(f"{name}: there twice, and the first time was no fault of the test bench")
            last[name] = r["outcome"]
            try:
                sheet, spoken, understood, outcome = again(drawn[name], w, [x[1] for x in r.get("understand", [])])
            except Exception as e:  # noqa: BLE001  whatever goes wrong here, the record does not carry the report
                bad.append(f"{name}: {type(e).__name__}: {e}")
                continue
            sums = [a + b for a, b in zip(sums, (sum(spoken), len(spoken), sum(understood), len(understood)))]
            if sheet != r.get("sheet"):
                bad.append(f"{name}: another sheet than in the report")
            if "speak" in r and spoken != [x[0] for x in r["speak"]] or "understand" in r and understood != [x[0] for x in r["understand"]]:
                bad.append(f"{name}: another verdict on a message than in the report")
            if outcome != r["outcome"] and not (outcome is None and r["outcome"] in ("wrong", "undecided", "bench")):
                bad.append(f"{name}: the report says {r['outcome']}, the record {outcome or 'breaks off'}")
    print("\n".join(bad))
    count = {k: list(last.values()).count(k) for k in ("right", "not sure", "wrong", "undecided", "bench")}
    print(f"{len(last)} of the {len(drawn)} protocols of the draw: " + ", ".join(f"{k} {v}" for k, v in count.items()) + f"; not there {len(drawn.keys() - last.keys())}")
    print(f"spoken messages right {sums[0]} of {sums[1]}, understood {sums[2]} of {sums[3]}")
    print(("REPLAY SAME" if not bad else f"REPLAY DIFFERENT, {len(bad)} differences") + f": {len(last)} of {len(drawn)} protocols")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
