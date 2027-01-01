#!/usr/bin/env python3
# 똑같이 읽힌 녹음 40개에서 비트 하나씩을 망가뜨려 칩에 틀고, 비교가 그것을 알아채는지 보는 대조 시험
# SPDX-License-Identifier: Apache-2.0
"""Does the comparison notice one wrong bit? (RULE.md, "Controls")

  controls.py RECORDINGS [PATH ...] [--jobs N] [--part I/N] [-o FILE]     options as in run.py

Takes 40 recordings that were read the same (results/recordings.jsonl) and changes one bit of each. The chip hears the changed signal.
Its list is compared with what sigrok reads in the original, and with what sigrok reads in the changed signal.
The last line is "CONTROLS n changed: ...".
"""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import chip
import sigrok
from recording import HERE, Recording, census
from run import compare, jobs, options, text

DATA = {"i2c": "sda", "can": "rx", "i2s": "sd", "ps2": "data", "wiegand": "d1", "graycode": "a", "qi": "qi", "rc": "data",
        "ir_nec": "ir", "ir_rc5": "ir", "ir_rc6": "ir"}                          # the wire that gets the wrong bit
SHIFT = {"i2c": ("scl", 0), "i2s": ("sck", 0), "ps2": ("clk", 1)}                # the clock edge at which the data may change


def pick():
    """[(row, kind of change)]: the first recording of each class, then evenly spaced ones of at most 1.3 s."""
    with open(os.path.join(HERE, "results", "recordings.jsonl"), encoding="utf-8") as f:
        ok = {r["path"] for r in map(json.loads, f) if not r["practice"] and r["verdict"] == "the same" and r["items"] >= 3}
    rows = sorted((r for r in census() if r.path in ok), key=lambda r: (r.cls, r.path))
    first = {}
    for r in sorted(rows, key=lambda r: (float(r.seconds) > 1.3, r.cls, r.path)):
        first.setdefault(r.cls, r)
    rest = [r for r in rows if r not in first.values() and float(r.seconds) <= 1.3]
    n = 40 - len(first)
    return [(r, ("move", "drop", "invert")[i % 3]) for i, r in enumerate([*first.values(), *(rest[i * len(rest) // n] for i in range(n))])]


def damage(rec, want, kind):
    """(the recording with one bit changed in its middle item, what was changed); None if no item has an edge or a pulse to change."""
    role = DATA.get(rec.cls) or max(want, key=lambda k: len(want[k]))
    items, wire = want.get(role) or next(iter(want.values())), rec.wires[role]
    edges, bit = [k for k, _ in rec.changes(wire)[1:]], max(1, round(rec.unit() * rec.rate))
    for item, s, e in items[len(items) // 2:] + items[:len(items) // 2]:
        if rec.cls == "i2c" and item[0] not in "AD":
            continue
        inside = [k for k in edges if s < k < e]
        if kind == "move" and inside:                      # an edge comes one bit later
            at = inside[len(inside) // 2]
            hit = {at, at + bit}
        elif kind == "drop" and (p := [x for x in zip(inside, inside[1:]) if x[1] - x[0] <= 1.5 * bit]):
            hit = set(p[len(p) // 2])                      # a pulse of one bit is missing
        elif kind == "invert" and rec.cls in SHIFT:        # one bit has the other level, from one edge of the clock to the next
            clock, level = SHIFT[rec.cls]
            q = [k + 1 for k, v in rec.changes(rec.wires[clock])[1:] if v == level and s < k < e]
            if len(q) < 4:
                continue
            hit = {q[len(q) // 2 - 1], q[len(q) // 2]}
        elif kind == "invert":
            at = s + round(round((e - s) / bit / 2) * bit)
            hit = {at, at + bit}
        else:
            continue
        return rec.with_edges(wire, set(edges) ^ hit), f"{kind}: {role}, in item {item!r} at {s / rec.rate:.6f} s, samples {sorted(hit)}"
    return None


def one(job):
    root, row, kind = job
    t = time.time()
    r = {"path": row.path, "class": row.cls, "kind": kind}
    try:
        rec = Recording.of(root, row)
        want = sigrok.read(rec)
        if d := damage(rec, want, kind):
            changed, r["change"] = d
            now = sigrok.read(changed)
            got, r["notes"] = chip.read(changed)
            r["sigrok_changed"] = text(want) != text(now)
            r["noticed"] = bool(compare(rec, want, got)[2])
            r["differences"] = compare(rec, now, got)[2]   # chip against sigrok, both on the changed signal
            r["verdict"] = "not the same" if r["differences"] else "the same"
        else:
            r["verdict"] = "nothing to change"
    except Exception as e:  # noqa: BLE001
        r["verdict"] = f"error: {type(e).__name__}: {e}"
    r["s"] = round(time.time() - t, 1)
    return r


def main():
    a = options(__doc__)
    todo = [(float(r.seconds), (a.recordings, r, kind)) for r, kind in pick() if not a.path or r.path in a.path]
    with ProcessPoolExecutor(a.jobs) as ex, open(a.output, "w", encoding="utf-8") as out:
        done = []
        for r in ex.map(one, jobs(a.part, todo)):
            done.append(r)
            out.write(json.dumps(r) + "\n")
            out.flush()
            print(r["path"], r.get("change", r["kind"]), "| noticed:", r.get("noticed"), "| changed signal:", r["verdict"],
                  *r.get("differences", []), flush=True)
    made = [r for r in done if "noticed" in r]
    print(f"CONTROLS {len(made)} changed: {sum(r['noticed'] for r in made)} noticed "
          f"(sigrok reads something else in {sum(r['sigrok_changed'] for r in made)}); chip and sigrok read the changed signal the same in "
          f"{sum(r['verdict'] == 'the same' for r in made)}; nothing to change in {sum(r['verdict'] == 'nothing to change' for r in done)}")
    return 1 if any(r["verdict"].startswith("error") or r.get("sigrok_changed") and not r["noticed"] for r in done) else 0


if __name__ == "__main__":
    sys.exit(main())
