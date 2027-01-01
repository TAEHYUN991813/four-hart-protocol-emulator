#!/usr/bin/env python3
# 배우는 쪽에 틀린 바이트를 알려 주거나 규칙 하나를 틀리게 바꾼 프로그램을 칩에 실어, 시험이 그것을 알아채는지 보는 대조군
# SPDX-License-Identifier: Apache-2.0
"""Two controls for run.py. In both something is wrong on purpose, and the test has to notice it.

  controls.py DRAW.json told  [--jobs N] [-o FILE]   the learner is told seven payloads as they are and one with a single
                                                     bit turned over: no sheet explains that, so the right answer is "not sure"
  controls.py DRAW.json sheet [--jobs N] [-o FILE]   the programs are made from the drawn sheet with one rule changed:
                                                     the test must refuse them

The last line is "CONTROLS told|sheet: noticed a of n".
"""
import argparse
import copy
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor

import device
import program
import run
from chip import Chip


def changes(s):
    """Every single change of a rule that fits this sheet: [(name, changed sheet)]."""
    out = []

    def add(name, **fields):
        c = copy.deepcopy(s)
        c.update(fields)
        out.append((name, c))

    add("slot 3 % longer", slot_ns=s["slot_ns"] * 1.03)
    add("other bit order", order="msb" if s["order"] == "lsb" else "lsb")
    add("one bit of the mask", mask=s["mask"] ^ 0x10)
    for i in range(len(s["head"])):
        add("one bit of the head", head=[b ^ 1 if k == i else b for k, b in enumerate(s["head"])])
    if s["length"] != "none":
        add("length counts otherwise", length="rest" if s["length"] == "payload" else "payload")
    if s["parity"] != "none":
        add("other parity", parity="odd" if s["parity"] == "even" else "even")
    if s["stuff"] != "none":
        add("stuffing one bit later", stuff={**s["stuff"], "after": s["stuff"]["after"] + 1})
    if s["check"] != "none":
        c = s["check"]
        for f in ("start", "init", "xorout"):
            if f in c:
                add(f"one bit of {f}", check={**c, f: c[f] ^ 1})
        if "poly" in c:
            add("one bit of the polynomial", check={**c, "poly": c["poly"] ^ 4})
        add("check over other bytes", check={**c, "cover": "all" if c["cover"] == "payload" else "payload"})
    if s.get("start"):
        add("start one slot longer", start=[s["start"][0] + 1, *s["start"][1:]])
    if s.get("tail"):
        add("tail one slot longer", tail=s["tail"] + 1)
    if s["code"] == "pulse":
        add("one of the pulses longer", one=[s["one"][0] + 1, s["one"][1]])
    elif s["code"] == "halves":
        add("halves the other way", one=s["one"][::-1])
    elif "one" in s:
        add("level of a 1", one=1 - s["one"])
    if "on" in s:
        add("the other bit changes the wire", on=1 - s["on"])
    if "clock" in s:
        add("other clock edge", clock={**s["clock"], "edge": "late" if s["clock"]["edge"] == "early" else "early"})
    return out


def programs(sheet):
    """The two programs, or None: a longer slot or start can leave what program.py can make."""
    try:
        return program.speak(sheet), program.understand(sheet)
    except ValueError:
        return None


def one(job):
    p, kind = job
    rng = random.Random(p["wave_seed"])
    r = {"id": p["id"], "shape": p["shape"]}
    chip = Chip()
    try:
        chip.device([(chip.now(), pin, level) for pin, level in device.rest(p["sheet"]).items()])
        chip.wait(45 * p["sheet"]["slot_ns"])
        if kind == "told":
            told = [bytearray.fromhex(x) for x in p["lesson"]]
            i = rng.randrange(8)
            bit = rng.randrange(8 * len(told[i]))
            told[i][bit // 8] ^= 0x80 >> bit % 8
            sheet, _, _, notes, _ = run.lesson(chip, p, told)
            r.update(noticed=sheet is None, notes=notes)
        else:
            says = [bytes.fromhex(x) for x in p["speak"]]
            fit = [(n, c) for n, c in changes(p["sheet"])        # a change that no test message shows is none
                   if (c["slot_ns"] != p["sheet"]["slot_ns"] or any(device.message(c, x) != device.message(p["sheet"], x) for x in says)) and programs(c)]
            r["changed"], sheet = rng.choice(fit)
            chip.load(*programs(sheet), harts=0)
            spoke, heard = run.speak(chip, p), run.understand(chip, p)
            r.update(refused_speaking=sum(not x[0] for x in spoke), refused_hearing=sum(not x[0] for x in heard))
            r["noticed"] = r["refused_speaking"] > 0   # the chip hears with the same wrong rule; what it refuses is only counted
    except Exception as e:  # noqa: BLE001  a crash is not a control that noticed something
        r.update(noticed=False, error=f"{type(e).__name__}: {e}")
    finally:
        chip.close()
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("draw")
    ap.add_argument("kind", choices=("told", "sheet"))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    with open(a.draw, encoding="utf-8") as f:
        todo = json.load(f)["protocols"]
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, [(p, a.kind) for p in todo]))
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    for r in rows:
        if not r["noticed"]:
            print(json.dumps(r))
    n = sum(r["noticed"] for r in rows)
    print(f"CONTROLS {a.kind}: noticed {n} of {len(rows)}")
    return 0 if n == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
