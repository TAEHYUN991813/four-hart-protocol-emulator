#!/usr/bin/env python3
# 지어낸 프로토콜 여덟을 실제 선으로 주고받는 시험의 등록 문서(PREREG_inv_wires.md, 영어)를 만드는 도구: 본 시험 목록, 모든 판정기의 규칙, 쓰는 파일의 sha256 을 적음
"""usage: python3 -B make_prereg.py <notes: a text file, one paragraph a line, in English: what the development runs showed>
Writes PREREG_inv_wires.md beside itself from plan_main.tsv. After it: ots stamp PREREG_inv_wires.md, then once: PLAN=plan_main.tsv INV_GO=1 bash run_inv.sh
PART=<name> in the environment makes PREREG_inv_wires<name>.md from plan_main<name>.tsv: a second registration beside the first, for the protocols that
were not ready then. The runner and the evidence builder take the same PART."""
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WHAT = {        # name, wires, who starts an exchange
    "w1": ("inv_w1", "1", "one open-drain wire, 26 us a bit; two senders may start together", "the chip"),
    "w2": ("Slowtail (inv_w2)", "2", "one wire each way, 800 ns a bit; a time stamp in each frame", "the partner"),
    "cd": ("inv_cd", "2", "a clock and one data wire for both directions, 400 kHz; a scrambled payload", "the chip"),
    "od": ("inv_od", "2", "open-drain clock and data, 400 kHz; a faulty frame on command", "the partner"),
    "cb": ("Longburst (inv_cb)", "2", "bursts of a 36 kHz carrier, one wire each way; a time stamp in each frame", "the partner"),
    "dp": ("inv_dp", "2", "two wires with opposite levels, 26 us a bit; an urgent byte inside a running frame", "the partner"),
    "ds": ("inv_ds", "4", "data and strobe, a pair each way, 1.6 us a bit; an answer inside a time window", "the chip"),
    "fd": ("inv_fd", "4", "a clock, a select and a data wire each way, 625 kHz; addresses and groups", "the partner")}
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
doc = lambda p: ast.get_docstring(ast.parse(open(p, encoding="utf8").read()), clean=False).strip()

notes = [l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip()]
PART = os.environ.get("PART", "")
plan = os.path.join(HERE, "plan_main%s.tsv" % PART)
head = open(plan, encoding="utf8").readline().strip()
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
ids = list(dict.fromkeys(r[1] for r in rows))
ctl = [r for r in rows if r[0].startswith("ctl_")]
images = json.load(open(os.path.join(HERE, "chip/images_inv.json")))
words = lambda k: sum(len(images[k][c]["words"]) for c in ("core0", "core1") if images[k].get(c))
files = subprocess.run(["bash", os.path.join(HERE, "run_inv.sh")], env=dict(os.environ, PLAN=plan, LIST_FILES="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.split()
count = lambda i, kind: sum(int(r[5]) for r in rows if r[1] == i and r[3] == kind and r not in ctl)
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()

table = "\n".join("| %s | %s | %s | %s | %d words | %d | %d | %d |" % (
    WHAT[i][0], WHAT[i][1], WHAT[i][2], WHAT[i][3], words(i), count(i, "good"), count(i, "faults"), sum(r[1] == i for r in ctl)) for i in ids)
fd = """ Nothing in them was changed for this test, with one exception: in `inv_fd` the numbers of two pins differ (`chip/fd_wires.pe`), because the bench has its
wires in another order. The frozen tests of `inv_fd` were run again with the same change of pins in their bench; the paragraph on the measurements before says how they ended.""" if "fd" in ids else " Nothing in them was changed for this test."
fd = fd.replace("\n", " ")
# the planted mistakes that are not used: id -> name in images_inv.json, why
WHY = {
    "cb": ("cb_bug2_waits_for_computer", "shows only while the computer does not take its reports, and the program on the FPGA board always takes them at once"),
    "dp": ("dp_hold", "shows only when a command of the computer is complete within one moment of 13 us at the end of a frame, and the computer does not see the wires, so it cannot aim"),
    "fd": ("fd_bug_not_busy", "shows only when a command of the computer is complete within the 0.1 ms of a request, and again the computer cannot aim"),
    "cd": ("cd_bug1_status_order", "could be used, but the partner's author saw this name in a list of runs at 04:14, after the list and the judge had been written")}
used = {r[2] for r in ctl}
every = [k for i in ids for k in sorted(images) if k.startswith(i + "_")]
unused = [k for k in every if k not in used]
if sorted(unused) != sorted(WHY[i][0] for i in ids if i in WHY):
    sys.exit("PREREG_STOP: the plan leaves out %s, and the reasons here are for %s" % (sorted(unused), sorted(WHY[i][0] for i in ids if i in WHY)))
left = "\n\nThere are %d planted mistakes for these protocols, and %s not used:\n\n%s" % (
    len(every), "%d of them are" % len(unused) if len(unused) > 1 else "one of them is", "\n".join("- `%s` %s." % WHY[i] for i in ids if i in WHY)) if unused else ""


def judge(i):       # the rules at the head of the judge, and the section of the notes that three of them point to
    s = doc(os.path.join(HERE, "judge", i + ".py"))
    n = re.search(r"^## (Widening of the limits in the judge)\n+(.*?)\s*(?=^## |\Z)", open(os.path.join(HERE, "notes", i + ".md"), encoding="utf8").read(), re.M | re.S)
    if "notes/%s.md says why" % i in s and not n:
        sys.exit("PREREG_STOP: judge/%s.py points to notes/%s.md, and the section on the widening is not there" % (i, i))
    return "### The judge of %s, `judge/%s.py`\n\n```\n%s\n```" % (WHAT[i][0], i, s) + ("\n\nFrom `notes/%s.md`, \"%s\":\n\n%s" % (i, n[1], n[2]) if n else "")


rules = "\n\n".join(judge(i) for i in ids)
run = doc(os.path.join(HERE, "judge_inv.py"))
t = """# Registration: invented protocols over wires

Written %s (KST), before the run. A time stamp (`PREREG_inv_wires%s.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A public random number put together twelve protocols that did not exist when the circuit was fixed. For each of them one author wrote the text, and another author wrote the program of the chip from the text alone. All of that ran in simulation. Do %d of them also work over wires, with a partner on the other side whose program was written by a third author who has read the text of the protocol, and not the program of the chip?

| Protocol | Wires | What it is | Who starts an exchange | The chip's program | Right exchanges | Exchanges, about half with a fault | Controls |
|---|---|---|---|---|---|---|---|
%s

Four of the twelve protocols need five wires or more, or three that the chip drives. This bench has four, and the chip can drive two of them.

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the partner by wires on a breadboard. It runs the programs that were judged in the simulation.%s The computer behind the chip is a small program on the processor of the FPGA board (`board/pump.c`). It gives the chip the bytes of the list and writes down every byte that comes back.

**The partner** is an STM32G474 microcontroller. Its pins on the two wires with a resistor have their internal pull-ups on, so that these wires rise faster. Three authors wrote its programs (`g474/inv_<id>.c`), the lists of exchanges (`lists/<id>.py`) and the judges (`judge/<id>.py`). They had the text of the protocol with its example, and the description of the wires and tools. They did not have the chip's program, its notes or its tests. All authors are AI agents, each in a session of its own.

**Right exchanges** cover what the text allows: lengths, kinds, values, and the partner's own times spread over the range that the text gives it. **Faults** are mistakes of the partner or of the computer for which the text says how the chip must react. In a **control** the chip runs a copy of its program with one planted mistake, and the judge has to notice it. The partner's authors were not told what these mistakes are. With the first lists, five of these mistakes would not have shown, or only rarely. The authors were told the numbers of the five and nothing else, and made their lists more varied.%s

A second microcontroller board (an STM32F446) is still wired to the same four lines. It can pull a line low by itself, when nobody drives the fourth line and noise on that line works as its debug clock. So the runner puts its debug port to sleep before the first row, before the first row of the protocols that use the fourth line, and after each of their rows. In all other rows the partner's program holds the fourth line low from its start. The runner checks both and stops if a check fails.

## The run

`%sPLAN=plan_main%s.tsv INV_GO=1 bash run_inv.sh`, once: %d rows, %d of them controls. The seeds of the right and the faulty rows come from a hash, so nobody picks them. A control has a fixed list: one with which the judge noticed the mistake in the simulation, because not every list holds an exchange in which it shows. Before the first row the runner measures how long the two wires with a resistor need to rise when they are let go (`g474/rise.c`); these numbers have no verdict. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong exchange is not a tool failure: it stays a failure and is told as one, protocol by protocol.

## The rules

`judge_inv.py` gives the verdict of each row, each protocol and the whole run:

```
%s
```

Each protocol has the judge that its partner's author wrote. The authors agreed on one rule for all of them: an exchange is right when the partner got exactly what the text says, bit for bit, the computer got exactly the reports that the text says, and every time of the chip that the text limits lies in its limits, as far as the microcontroller can measure it. Where a text can be read in more than one way, `notes/<id>.md` says how the author read it.

%s

## What was measured before

%s

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each, with 3.3 V levels.
- Two authors can misread the same sentence in the same way. Then the chip and the partner agree, and the text is still not followed.
- The partner sees a change on a wire up to 0.1 us after it happened. A time of the chip that is wrong by less than that is not noticed. The program on the FPGA board that plays the computer can be held for a moment now and then, and the wires do not show that. So a single late report, or a single start that waited for that program, is only counted; in inv_w1, inv_cd, inv_od, inv_ds and inv_fd many late ones are a mistake of the chip, and in the other three they are not judged.
- The lists hold only mistakes that this partner and this computer can make.

## The files

The plan: %s

| File | SHA-256 |
|---|---|
%s
""" % (now, PART, len(ids), table, fd, left, "PART=%s " % PART if PART else "", PART, len(rows), len(ctl), run[run.index("Rules"):], rules, "\n".join("- " + n for n in notes), head.lstrip("# ").replace("\t", ", "),
       "\n".join("| %s | `%s` |" % (os.path.relpath(f, HERE) if f.startswith(HERE + "/") else os.path.basename(f), sha(f)) for f in files))
out = os.path.join(HERE, "PREREG_inv_wires%s.md" % PART)
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_STOP: PREREG_inv_wires%s.md is stamped already; it is not written again" % PART)
open(out, "w", encoding="utf8").write(t)
print("PREREG_WRITTEN %d rows, %d controls, %d files, %d words, sha256 %s" % (len(rows), len(ctl), len(files), len(t.split()), sha(out)[:16]))
