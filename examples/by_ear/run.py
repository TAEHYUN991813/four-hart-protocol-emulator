#!/usr/bin/env python3
# 뽑힌 프로토콜마다 장치의 메시지를 칩에 들려주고, 배운 규칙으로 만든 프로그램을 같은 칩에 실어 말하기와 알아듣기를 판정하는 도구
# SPDX-License-Identifier: Apache-2.0
"""Listen, learn, speak, understand: the lesson and the test of rules.md, one simulated chip per protocol.

  run.py DRAW.json [--id e0001 ...] [--jobs N] [--from-the-sheet] [-o FILE]
      DRAW.json          a draw made by draw.py
      --id               only these protocols
      --jobs             protocols at the same time (default 2)
      --from-the-sheet   no lesson: the programs are made from the drawn sheet itself
      -o                 one JSON line per protocol (default: only the summary on the screen)

The last line is "BY_EAR n protocols: learned a, not sure b, wrong c" (with --from-the-sheet: "right a, wrong c").
"""
import argparse
import json
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import box
import device
import program
from chip import Chip


def noise(p, *what):
    """The jitter of one message of the device: the same for everybody who repeats the run."""
    return random.Random("/".join(map(str, (p["wave_seed"], *what))))


def lesson(chip, p, told=None):
    """The device says the eight messages of the lesson as often as the learner asks. 
    Returns the sheet, the two programs, the notes and the requests. The learner runs in a process of its own (box.py).

    told: what the learner hears about the payloads, if it is not the truth (controls.py)."""
    sheet, slot, asked = p["sheet"], p["sheet"]["slot_ns"], []
    payloads = [bytes.fromhex(x) for x in p["lesson"]]

    def hear(i, prescale):
        chip.listen(prescale)
        changes, end = device.send(sheet, payloads[i], chip.now() + slot, noise(p, "lesson", i, len(asked)), p["jitter"])
        chip.device(changes)
        chip.until(end + p["gap"] * slot)
        r = chip.heard(prescale)
        asked.append((i, prescale, len(r.entries)))
        return r

    return (*box.learner(hear, told or payloads), asked)


def speak(chip, p):
    """The chip says eight new messages, the device judges them. Returns [(right, reason, largest offset in slots)]."""
    sheet, slot, out = p["sheet"], p["sheet"]["slot_ns"], []
    chip.device([(chip.now(), pin, None) for pin in sheet["pins"]])
    chip.run(0b0011)
    chip.wait(45 * slot)
    chip.changes()
    quiet = chip.now() - 45 * slot
    for x in p["speak"]:
        payload = bytes.fromhex(x)
        level = chip.log[-1][1]
        chip.send([len(payload), *payload])
        long = (device.message(sheet, payload)[1] + 200) * slot + 1e6
        answer = chip.get(1, patience_ns=long)
        chip.wait(2 * slot)
        changes, last = [], level
        for t, bus, _ in chip.changes():
            changes += [(t, pin, bus >> pin & 1) for pin in range(8) if (bus ^ last) >> pin & 1]
            last = bus
        ok, why, off = device.judge(sheet, payload, changes, level)
        if ok:
            ideal, slots = device.message(sheet, payload)
            begin = changes[0][0] - ideal[0][0] * slot
            if begin - quiet < 39.75 * slot:
                ok, why = False, f"only {(begin - quiet) / slot:.1f} slots of silence before the message"
            quiet = begin + slots * slot
        out.append((ok and answer == [len(payload)], why or ("" if answer == [len(payload)] else f"the chip answered {answer}"), off))
    chip.wait(45 * slot)                                  # after the last message the wires rest too, and nothing is left to read
    if chip.changes() or chip.read():
        out[-1] = (False, "something came after the last message", out[-1][2])
    return out


def understand(chip, p):
    """The device says eight new messages, and four damaged ones if there is a check. Returns [(right, what the chip said)]."""
    sheet, slot, out = p["sheet"], p["sheet"]["slot_ns"], []
    chip.run(0)
    idle = device.rest(sheet)
    chip.device([(chip.now(), pin, level) for pin, level in idle.items()])
    chip.run(0b1100)
    end = chip.now() + 45 * slot
    for i, (x, bit) in enumerate([(x, None) for x in p["understand"]] + [tuple(d) for d in p["damaged"]]):
        payload = bytes.fromhex(x)
        changes, stop = device.send(sheet, payload, max(chip.now() + slot, end), noise(p, "understand", i), p["jitter"], bit)
        chip.device(changes)
        chip.until(stop)
        said = chip.get(2, core=1, patience_ns=200 * slot + 1e6)
        if len(said) == 2:
            said += chip.get(said[1], core=1)
        end = stop + p["gap"] * slot
        want = [0, len(payload), *payload] if bit is None else [1]
        out.append((said == want if bit is None else said[:1] == want, bytes(said).hex()))
    chip.wait(45 * slot)
    if left := chip.read(core=1):                         # one answer for each message, and nothing after the last
        out[-1] = (False, out[-1][1] + " and then " + bytes(left).hex())
    return out


def one(job):
    """The whole test of one protocol; never raises, so that every protocol leaves a line."""
    p, from_sheet = job
    t0 = time.time()
    r = {"id": p["id"], "shape": p["shape"]}
    chip = Chip()
    try:
        chip.device([(chip.now(), pin, level) for pin, level in device.rest(p["sheet"]).items()])
        chip.wait(45 * p["sheet"]["slot_ns"])
        if from_sheet:
            sheet = p["sheet"]
            core0, core1 = program.speak(sheet), program.understand(sheet)
        else:
            sheet, core0, core1, r["notes"], r["asked"] = lesson(chip, p)
            r["sheet"] = sheet
        r["learn_s"] = round(time.time() - t0, 1)
        if sheet is None:
            r["outcome"] = "not sure"
        else:
            r["words"] = chip.load(core0, core1, harts=0)
            r["speak"], r["understand"] = speak(chip, p), understand(chip, p)
            right = all(x[0] for x in r["speak"] + r["understand"])
            r["outcome"] = ("right" if from_sheet else "learned") if right else "wrong"
    except Exception as e:  # noqa: BLE001  a crash counts against the learner or the programs, never disappears
        r["outcome"], r["error"] = "wrong", f"{type(e).__name__}: {e}"
    finally:
        chip.close()
    r["s"] = round(time.time() - t0, 1)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("draw")
    ap.add_argument("--id", nargs="*")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--from-the-sheet", action="store_true")
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    with open(a.draw, encoding="utf-8") as f:
        todo = [p for p in json.load(f)["protocols"] if not a.id or p["id"] in a.id]
    count = {"right" if a.from_the_sheet else "learned": 0, **({} if a.from_the_sheet else {"not sure": 0}), "wrong": 0}
    out = open(a.output, "w", encoding="utf-8") if a.output else None
    with ProcessPoolExecutor(a.jobs) as ex:
        for r in ex.map(one, [(p, a.from_the_sheet) for p in todo]):
            count[r["outcome"]] += 1
            if out:
                out.write(json.dumps(r) + "\n")
                out.flush()
            if r["outcome"] == "wrong" or a.id:
                print(json.dumps(r))
    print(f"BY_EAR {len(todo)} protocols: " + ", ".join(f"{k} {v}" for k, v in count.items()))
    return 1 if count["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
