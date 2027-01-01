#!/usr/bin/env python3
# 수집물의 모든 녹음에 고르는 규칙을 적용해 한 줄씩(고름, 또는 빠지는 까닭) 적는 도구
# SPDX-License-Identifier: Apache-2.0
"""Applies the rule of selection (RULE.md) to every recording of sigrok-dumps. The chip takes no part in it.

  census.py RECORDINGS OUTPUT.tsv [--jobs N]     OUTPUT must come out byte for byte as census.tsv
"""
import argparse
import fnmatch
import os
import re
from concurrent.futures import ProcessPoolExecutor

import sigrok
from chip import PROGRAM
from recording import HERE, Recording

X = 3                                                      # fewest samples per bit
Y = {"uart": 2.05, "i2c": 2.05, "dmx512": 2.05}            # longest recording in seconds; 5.05 for all others
# seconds of the shortest bit or clock period that the documents of the programs (docs/) give
FASTEST = {"uart": 1 / 3.125e6, "dmx512": 1 / 3.125e6, "i2c": 0.8e-6, "can": 4e-6, "i2s": 0.4e-6, "ps2": 40e-6, "graycode": 2e-6}
DECODER = {"dmx512": "uart", "rc": "rc_encode"}
HEAD = ["path", "class", "sample_rate", "seconds", "wires (changes, shortest pulse in samples)", "wires used", "sigrok decoder", "settings",
        "settings from", "bit or clock period in samples", "items sigrok reads", "program", "reason to leave out"]


def table(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return [x.rstrip("\n").split("\t") for x in f if x.strip() and x[0] != "#"]


def setting(path):
    """(class, wires, settings, source) of the first line of settings.tsv that fits the path."""
    for pattern, cls, wires, settings, source in table("settings.tsv"):
        if m := re.fullmatch(pattern.removesuffix(".sr").replace("*", ".*") + (r"\.sr" if pattern.endswith(".sr") else ""), path):
            return cls, wires, settings.format(**m.groupdict()) if "{" in settings else settings, source
    return None


def wires(rec, spec):
    """{role: wire} of "scl=clk,sda=#3" or of the data wires "tx|rx" (then w0, w1, ...), without those that the recording does not have."""
    names = {n.split("\n")[0].strip().lower(): w for w, n in rec.names.items()}
    parts = [x.split("=") for x in spec.split(",")] if "=" in spec else [(f"w{i}", x) for i, x in enumerate(spec.split("|"))]
    out = {}
    for role, choice in parts:
        for n in choice.split("|"):
            w = int(n[1:]) if n[0] == "#" else names.get(n)
            if w in rec.names:
                out.setdefault(role, w)
    return out


def one(job):
    """The line of one recording."""
    rec, s = Recording(*job), setting(job[1])
    count = rec.count() if rec.samples and rec.names else None
    first = {n.split("\n")[0].replace("\t", " ").replace(" ", "_"): count[w] for w, n in rec.names.items() if count and w < 9}
    known = s and s[0] != "-"                              # a line with the class "-" leaves the folder out
    row = [rec.path, s[0] if known else rec.path.split("/")[0], rec.rate, f"{rec.seconds:.6g}" if rec.rate else "-",
           " ".join(f"{n}:{c}:{p}" for n, (c, p) in first.items()), "-", "-", "-", "-", "-", "-", "-"]
    if s:
        row[6], row[8] = DECODER.get(s[0], s[0]), s[3]
    why = reason(rec, count, s, row)
    return "\t".join(map(str, [*row, why or "selected"]))


def reason(rec, count, s, row):
    """Why the recording is left out, None if it is not. Fills the columns of the row that are known on the way."""
    if not count:
        return "no logic samples (analog only)"
    if not s:
        return next(why for pattern, why in table("folders.tsv") if fnmatch.fnmatchcase(rec.path, pattern))
    rec.cls, spec, rec.settings, _ = s
    if rec.settings[0] == "!":
        return rec.settings[1:]
    if not rec.rate:
        return "no sample rate in the recording"
    use, row[7] = wires(rec, spec), rec.settings
    if not use or "=" in spec and len(use) < len(spec.split(",")):
        return "no wires named in a README or in the recording"
    moving = [w for w in use.values() if count[w][0]]
    if "=" not in spec:
        use = {f"w{i}": w for i, w in enumerate(moving[:2])}                     # the chip has two cores, so two wires
    elif len(moving) < len(use):
        use = {}
    if not use:
        return "no traffic on the wires (they never change)"
    rec.wires, row[5] = use, " ".join(f"{k}={w}" for k, w in use.items())
    if rec.seconds > (y := Y.get(rec.cls, 5.05)):
        return f"longer than Y = {y:g} s"
    bit = rec.unit()
    row[9] = f"{bit * rec.rate:.3g}" if bit else "-"
    if bit < FASTEST.get(rec.cls, 0) * 0.99:
        return "faster than the documented limit of the program"
    if bit * rec.rate < X:
        return f"fewer than X = {X} samples per bit"
    row[10] = sum(map(len, sigrok.read(rec).values()))
    if not row[10]:
        return "sigrok decodes nothing to compare"
    row[11] = PROGRAM[rec.cls] + ".pe"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recordings")
    ap.add_argument("output")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    files = (os.path.join(d, f) for d, _, names in os.walk(a.recordings) for f in names if f.endswith(".sr"))
    paths = sorted(os.path.relpath(f, a.recordings) for f in files)
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, [(a.recordings, p) for p in paths]))
    with open(a.output, "w", encoding="utf-8") as f:
        f.write("\n".join(["\t".join(HEAD), *rows]) + "\n")
    print(f"CENSUS {len(rows)} recordings: {sum(r.endswith(chr(9) + 'selected') for r in rows)} selected")


if __name__ == "__main__":
    main()
