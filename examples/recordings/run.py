#!/usr/bin/env python3
# 녹음마다 칩이 읽은 목록과 sigrok 이 읽은 목록을 견주어 결과 한 줄씩 남기는 도구
# SPDX-License-Identifier: Apache-2.0
"""Plays recordings of sigrok-dumps to the simulated chip and compares what it reads with what sigrok reads (RULE.md).

  run.py RECORDINGS [PATH ...] [--jobs N] [--part I/N] [-o FILE]
      RECORDINGS   the folder of sigrok-dumps
      PATH         only these of the selected recordings, written as in census.tsv (default: all, and the practice)
      --jobs       recordings at the same time (default 2)
      --part       part I of N, counted from 0, about equally long
      -o           one JSON line per recording

The last line is "RECORDINGS n played: the same a, not the same b; practice m played: the same c, not the same d".
"""
import argparse
import json
import os
import sys
import time
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor

import chip
import sigrok
from recording import HERE, Recording, census


def common(a, b):
    """Length of the longest common subsequence of two lists (Hunt and Szymanski 1977)."""
    places, tail = {}, []
    for j in reversed(range(len(b))):
        places.setdefault(b[j], []).append(j)
    for x in a:
        for j in places.get(x, ()):
            k = bisect_left(tail, j)
            tail[k:k + 1] = [j]
    return len(tail)


def compare(rec, want, got):
    """want: what sigrok reads, got: what the chip reads. Returns (items of sigrok, the same ones in the same order, the first
    difference of each wire, items at the end of the recording that are not or not fully compared)."""
    items = same = cut = 0
    differences = []
    for role in want:
        a, b = [x[0] for x in want[role]], [x[0] for x in got[role]]
        if len(b) == len(a) + 1 and b[:-1] == a and (got[role][-1][1] > rec.seconds or rec.cls == "graycode"):
            b.pop()                                        # reported after the last sample; sigrok never writes the last Gray code count
            cut += 1
        if rec.cls in ("uart", "dmx512") and a and len(a) == len(b) and a[-1] != b[-1]:
            stop = want[role][-1][2] + rec.unit() * rec.rate * (0.5 + (rec.settings.split()[1][1] != "n"))
            if stop > rec.samples and a[-1][:2] == b[-1].replace("BRK", "00")[:2]:
                b[-1] = a[-1]                              # the recording ends before the stop bit: only the value counts
                cut += 1
        if rec.cls == "ir_nec":                            # "aa bb *": sigrok has shown only these two bytes
            b = [x if y[-1] != "*" or y[:5] != x[:5] else y for x, y in zip(b, a)] + b[len(a):]
        items += len(a)
        same += len(a) if a == b else common(a, b)
        if a != b:
            i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            at = f"at {want[role][i][1] / rec.rate:.6f} s" if i < len(a) else "after the last one"
            differences.append(f"{role}, item {i} of {len(a)}, {at}: sigrok {a[i:i + 4]}, chip {b[i:i + 4]}")
    return items, same, differences, cut


def text(lists):
    return {role: ",".join(x[0] for x in items) for role, items in lists.items()}


def one(job):
    """One recording. An error of the tools is a result, too, so that every recording leaves a line."""
    root, row, practice = job
    t = time.time()
    r = {"path": row.path, "class": row.cls, "practice": practice, "settings": row.settings}
    try:
        rec = Recording.of(root, row)
        r["program"] = chip.PROGRAM[row.cls] + ".pe"
        want = sigrok.read(rec)
        got, r["notes"] = chip.read(rec)
        r["items"], r["same"], r["differences"], r["cut"] = compare(rec, want, got)
        r["verdict"] = "not the same" if r["differences"] else "the same"
        r["sigrok"] = text(want)
        r["chip"] = {k: v for k, v in text(got).items() if v != r["sigrok"][k]}      # only where it is another list
    except Exception as e:  # noqa: BLE001
        r["verdict"] = f"error: {type(e).__name__}: {e}"
    r["s"] = round(time.time() - t, 1)
    return r


def jobs(part, todo):
    """Every n-th of the jobs, the longest first. todo: [(seconds of signal, job)]"""
    i, n = map(int, part.split("/"))
    return [x[1] for x in sorted(todo, key=lambda x: -x[0])[i::n]]


def options(doc):
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recordings")
    ap.add_argument("path", nargs="*")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("-o", "--output", default=os.devnull)
    return ap.parse_args()


def main():
    a = options(__doc__)
    with open(os.path.join(HERE, "practice.lst"), encoding="utf-8") as f:
        practice = {x.rstrip("\n").split("\t")[1] for x in f}
    rows = [r for r in census() if r.reason == "selected" or r.path in practice]
    if unknown := set(a.path) - {r.path for r in rows}:
        sys.exit(f"not selected, see census.tsv: {' '.join(unknown)}")
    todo = [(float(r.seconds), (a.recordings, r, r.path in practice)) for r in rows if not a.path or r.path in a.path]
    count, errors = {(p, v): 0 for p in (False, True) for v in ("the same", "not the same")}, 0
    with ProcessPoolExecutor(a.jobs) as ex, open(a.output, "w", encoding="utf-8") as out:
        for r in ex.map(one, jobs(a.part, todo)):
            out.write(json.dumps(r) + "\n")
            out.flush()
            print(r["verdict"], r.get("same", "-"), "of", r.get("items", "-"), r["path"], *r.get("differences", []), flush=True)
            if r["verdict"].startswith("error"):
                errors += 1
            else:
                count[r["practice"], r["verdict"]] += 1
    n = list(count.values())
    print(f"RECORDINGS {n[0] + n[1]} played: the same {n[0]}, not the same {n[1]}; "
          f"practice {n[2] + n[3]} played: the same {n[2]}, not the same {n[3]}" + f"; ERRORS {errors}" * bool(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
