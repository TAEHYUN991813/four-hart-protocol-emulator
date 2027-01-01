# test_port.js 의 짝: 같은 입력에 대한 Python 원본(examples/by_ear)의 답을 한 줄에 하나씩 JSON 으로 적는 도구
# SPDX-License-Identifier: Apache-2.0
"""The answers of the Python programs of examples/by_ear, one JSON line per protocol, for test_port.js to compare with.

  python3 test_port.py device|program|draw|learn N TEXT  N protocols of the pilot draw with this text
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 4, "examples", "by_ear"))
sys.dont_write_bytecode = True
import controls  # noqa: E402
import device  # noqa: E402
import draw  # noqa: E402
import learn  # noqa: E402
import program  # noqa: E402
from chip import Record  # noqa: E402


class Noted(random.Random):
    """A random.Random that writes down what random() gave, so that JavaScript can use the same numbers."""

    def random(self):
        self.given.append(super().random())
        return self.given[-1]


def heard(sheet, payload, changes, levels):
    """What read and judge say."""
    got, why = device.read(sheet, changes, levels)
    return [None if got is None else list(got), why, *device.judge(sheet, payload, changes, levels)]


def of_device(p):
    """Every message of the protocol, and signals with one thing wrong for two of them."""
    s, rng, said, wrong = p["sheet"], Noted(p["wave_seed"]), [], []
    levels = device.level_word(device.rest(s))
    for x, damage in [(x, None) for x in p["lesson"] + p["speak"] + p["understand"]] + p["damaged"]:
        x, rng.given = bytes.fromhex(x), []
        ideal, slots = device.message(s, x, damage)
        changes, end = device.send(s, x, 5e6, rng, p["jitter"], damage)
        said.append([list(x), damage, [[slot, pin, v] for slot, moved in ideal for pin, v in moved.items()], slots,
                     rng.given, changes, end, heard(s, x, changes, levels)])
    for x in p["speak"][:2]:
        x, rng.given = bytes.fromhex(x), []
        for name, ideal, before in device.variants(s, x, rng):
            changes, before = device.timed(s, ideal), device.level_word(before)
            wrong.append([name, list(x), changes, before, heard(s, x, changes, before)])
        good = device.timed(s, device.message(s, x)[0])
        for part in (0.24, 0.26, -0.26, 0.5, -0.5, 1.5):       # one change early or late
            i = rng.randrange(1, len(good))
            changes = [(t + part * s["slot_ns"] * (k == i), pin, v) for k, (t, pin, v) in enumerate(good)]
            wrong.append([f"{part} of a slot", list(x), changes, levels, heard(s, x, changes, levels)])
        free = next(pin for pin in range(8) if pin not in s["pins"])
        changes = good + [(good[1][0], free, 0), (good[2][0], s["pins"][0], 1), (good[2][0] + 100, s["pins"][0], 0)]
        wrong.append(["a free pin and a spike", list(x), changes, levels, heard(s, x, changes, levels)])
    return {"sheet": s, "rest": sorted(device.rest(s).items()), "levels": levels, "jitter": p["jitter"], "said": said, "wrong": wrong}


# One field of a sheet with another value: some that the programs still follow, at the end of the range, and some that they refuse.
FIELDS = {"code": ("morse",), "pins": ([], [1, 1], [0, 8], [0, 1, 2, 3]), "idle": (2,), "slot_ns": (589.9, 590.0, 30500.0, 30500.1), "order": ("both",),
          "parity": ("mark", "odd"), "length": ("two",), "mask": (0, 9, 256), "head": ([], [10], [1, 2, 3], [0] * 8, [256]), "stop": (0, 1, 2, 3, 16, 17),
          "start": ([], [1], [2, 0], [17, 2], [16, 16], [3, 1, 3, 1, 3, 1, 5, 2], [1, 1, 2, 2, 5, 2], [1, 2, 3, 4]), "tail": (0, 5, 16, 17), "one": (2, "11"),
          "on": (0, 1, 2), "zero": ([16, 1], [1, 17], [2, 2], [2, 3], [3, 2]),
          "stuff": ({"after": 2, "of": "equal"}, {"after": 16, "of": "ones"}, {"after": 17, "of": "ones"}, {"after": 4, "of": "zeros"}),
          "clock": ({"idle": 2, "edge": "late"}, {"idle": 1, "edge": "middle"}, {"idle": 1, "edge": "early"}),
          "select": ("none", {"active": 2, "lead": 1, "trail": 1}, {"active": 1, "lead": 0, "trail": 1}, {"active": 0, "lead": 1, "trail": 16})}
CHECK = {"kind": ("md5",), "cover": ("head",), "start": (-1, 256), "poly": (65536,), "init": (256, 65535), "xorout": (0, 255, 65536), "first": ("both",)}


def of_program(p):
    """The two programs, or why there is none, for the drawn sheet, for other slots, and for sheets with one field changed."""
    s, rng = p["sheet"], random.Random(p["wave_seed"])
    sheets = [s] + [c for _, c in controls.changes(s)] + [{**s, "slot_ns": rng.randrange(236, 12200) * 2.5} for _ in range(4)]
    sheets += [{**s, k: v} for k, values in FIELDS.items() if k in s for v in (FIELDS["zero"] if k == "one" and "zero" in s else values)]
    if s["check"] != "none":
        sheets += [{**s, "check": {**s["check"], k: v}} for k, values in CHECK.items() if k in s["check"] for v in values]
    out = []
    for sheet in sheets:
        texts = []
        for make in (program.speak, program.understand):
            try:
                texts.append(make(sheet))
            except ValueError as e:
                texts.append(f"ValueError: {e}")
        out.append([sheet, *texts])
    return {"programs": out}


def of_draw(p):
    """The protocol itself, and one sheet from numbers like those of random(): two make a word of 64 bits, the high half first.
    One word in five is the largest one, which the draw must not use for most choices."""
    rng, d, given = random.Random(p["wave_seed"]), draw.Dice(""), []

    def word():
        two = [1 - 2 ** -53] * 2 if rng.random() < 0.2 else [rng.random(), rng.random()]
        given.extend(two)
        return int(two[0] * 2 ** 32) << 32 | int(two[1] * 2 ** 32)
    d.words = iter(word, None)
    return {"protocol": p, "sheet": draw.draw_sheet(d, d.one_of(draw.SHAPES)), "given": given}


def capture(changes, levels, prescale, end_ns, rng):
    """What the capture of the chip keeps (docs/capture.md): deep, armed 300 ticks and a bit before the first change, 64 entries before it."""
    step = 1 << prescale
    arm = int(changes[0][0] // 20) - 300 * step - rng.randrange(1000)
    ticks = lambda clock: (clock + 1) // step              # ticks from the arm to this clock, itself included
    at = {}
    for t, pin, level in changes:
        at.setdefault(int(t // 20) - arm, []).append((pin, level))
    at[int(end_ns // 20) - arm] = []
    entries, trigger, last = [], None, -1
    for clock, moved in sorted(at.items()):
        while len(entries) < 512 and ticks(clock - 1) - ticks(last) >= 256:         # the 256th tick alone is an entry
            last = (ticks(last) + 256) * step - 1
            entries.append((levels, 255))
            if trigger is None:
                entries = entries[-64:]
        new = levels
        for pin, level in moved:
            new = new & ~(1 << pin) | level << pin
        if new != levels and len(entries) < 512:
            trigger = len(entries) if trigger is None else trigger
            entries.append((new, ticks(clock - 1) - ticks(last)))
            levels, last = new, clock
    return Record(entries, trigger, prescale)


def doubts(rng):
    """learn.doubt for records of all time steps, with little and with much jitter."""
    out = []
    for prescale in range(8):
        x = sorted(rng.sample(range(400), rng.randrange(2, 60)))
        given = [x, rng.choice((1, 1.25, 2)), rng.uniform(30, 1500), prescale, sorted((rng.choice((0, rng.uniform(0, 0.05))), rng.uniform(0, 0.05)))]
        out.append([*given, min(learn.doubt(*given), 1e9)])
    return out


def first_runs(rng):
    """learn.starts for messages that begin alike: some runs of one slot, a longer one, and what follows."""
    out = []
    for ones in range(14):
        runs = [[1] * ones + [n] + [rng.randrange(1, 9) for _ in range(3)] for n in [rng.randrange(1, 18)] * 3]
        out += [[runs, code, learn.starts(runs, code)] for code in ("level", "pulse")]
    return out


def of_learn(p):
    """The lesson: what the learner asked for and got, and what it says. In every third one the changes of one instant come up
    to 100 ns apart, in every tenth one the learner is told the payload of the next message in place of each one, in every
    seventh one the messages are short and the jitter is large, so that more than one rule can explain them, and in every fifth one
    the learner is never content with the slot and asks for every message four times."""
    s, number, asked = p["sheet"], int(p["id"][1:]), []
    payloads, jitter = [bytes.fromhex(x) for x in p["lesson"]], p["jitter"]
    if number % 7 == 0:
        payloads, jitter = [x[:1 + (i == 0)] for i, x in enumerate(payloads)], 0.05
    rng, levels = random.Random(p["wave_seed"]), device.level_word(device.rest(s))

    def hear(i, prescale):
        changes, end = device.send(s, payloads[i], 1e8, rng, jitter)
        if number % 3 == 0:
            changes = [(t + rng.uniform(0, 100), pin, v) for t, pin, v in changes]
        r = capture(changes, levels, prescale, end + p["gap"] * s["slot_ns"], rng)
        asked.append([i, prescale, "".join("%02x%02x" % e for e in r.entries), r.trigger, r.full])
        return r

    told = payloads[1:] + payloads[:1] if number % 10 == 0 else payloads
    measure, endless = learn.measure, number % 5 == 1
    if endless:
        learn.measure = lambda *given: measure(*given[:-1], float("inf"))
    sheet, notes = learn.learn(hear, told)
    learn.measure = measure
    # beside the lesson: the words for the drawn sheet and for changed ones, and the small functions that write and round numbers
    sheets = [[c, str({k: v for k, v in c.items() if k != "slot_ns"}), learn.describe(c)] for c in [s] + [c for _, c in controls.changes(s)]]
    numbers = [rng.randrange(5, 4000) / 8 for _ in range(20)] + [rng.uniform(0.6, 480) for _ in range(20)] + [round(rng.uniform(1, 480), 3) for _ in range(20)]
    return {"told": [list(x) for x in told], "endless": endless, "asked": asked, "learned": sheet, "notes": notes, "sheets": sheets,
            "doubts": doubts(rng), "starts": first_runs(rng), "numbers": [[x, round(x), f"{x:.1f}", f"{x:.4g}"] for x in numbers], "probes": [list(x) for x in learn.probes([s, {"mask": 7}])]}


def main():
    part, n, text = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    for p in draw.pilot(text, n)["protocols"]:
        print(json.dumps({"id": p["id"], "shape": p["shape"], **{"device": of_device, "program": of_program, "draw": of_draw, "learn": of_learn}[part](p)}))


if __name__ == "__main__":
    main()
