#!/usr/bin/env python3
# JTAG 찾기 시험(칩이 손대지 않은 호스트가 TDO 를 읽는 때를 스스로 찾음)의 등록 문서 PREREG_dap_jfind.md(영어)를 만드는 도구
"""usage: python3 -B make_prereg_jfind.py <notes: a text file, one paragraph a line, in English: what the simulation and the development run showed>
Writes PREREG_dap_jfind.md beside itself from plan_jfind.tsv. After it: ots stamp PREREG_dap_jfind.md, then once:
PLAN=jtag_search/plan_jfind.tsv DAP_GO=1 bash jtag_search/run_jfind.sh"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import judge_jfind as F  # noqa: E402
from jfind_run import STARTS  # noqa: E402

out = os.path.join(HERE, "PREREG_dap_jfind.md")
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_dap_jfind.md is stamped")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
notes = "\n\n".join(l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip())
draft = "DRAFT, not stamped: a line that begins with OPEN is not filled in yet.\n\n" if "OPEN:" in notes else ""
plan = os.path.join(HERE, "plan_jfind.tsv")
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
files = subprocess.run(["bash", os.path.join(HERE, "run_jfind.sh")], env=dict(os.environ, PLAN=plan, LIST_FILES="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.split()
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
words = {k: len(v["words"]) for k, v in json.load(open(os.path.join(HERE, "images_jfind.json"))).items()}
fast, slow = rows[0][3].split(",")
number = lambda kind, khz=None: sum(r[0].rstrip("0123456789") == kind and khz in (None, r[3]) for r in rows)
one = {r[0].rstrip("0123456789"): r for r in rows}
assert number("plain", fast) == number("plain", slow) == number("find", fast) == number("find", slow) and number("fixed", fast) == number("fixed", slow) and number("ctl_swap") == number("ctl_ignore")
n = dict(fast=fast, slow=slow, tests=rows[0][4], both=2 * int(rows[0][4]), blocks=number("plain", fast), connects=one["plain"][4], scans=one["plain"][5], fixed=number("fixed", fast), ctl=number("ctl_swap"),
         total=len(rows) - 2 - number("long"), all=number("plain", fast) * int(one["plain"][4]), few=int(F.FEW * number("plain", fast) * int(one["plain"][4])), longs=" and ".join("%s at %s kHz" % (format(int(r[5]), ","), r[3]) for r in rows if r[0].startswith("long")),
         starts=STARTS, limit=F.LIMIT, ns=40 * F.LIMIT, words=words["find"], plain=words["plain"], now=now, draft=draft)
n["notes"] = notes.replace("{fast}", fast).replace("{slow}", slow).replace("{limit}", str(F.LIMIT))
t = """# Registration: a debugger that fails, and works after the chip has searched (JTAG)

{draft}Written {now} (KST), before the run. A time stamp (`PREREG_dap_jfind.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

With the program of the repository, `firmware/jtag_tap.pe`, OpenOCD works with the chip at a JTAG clock of {slow} kHz as asked for (really 1.14 MHz) and fails at {fast} kHz (really 1.70 MHz) on this bench: TDO comes too late for the debug probe. Can the chip find by itself when it must change TDO, while OpenOCD does nothing but start again and again? And does the same OpenOCD then work at {fast} kHz, with nothing changed on the PC and in the probe?

## The only evidence that the chip has

At each start OpenOCD sends a reset, a data scan, a reset and an instruction scan, the check scan. It must read 1, 0, 0, 0 in the check scan and then the ones that it sent itself. If it does, it goes on with an ordinary scan. If it does not, it reports an error and sends one more reset. The chip sees this reset, or does not see it. It has no other evidence. Nobody writes to the chip during a search, and nobody tells it the clock or the program that is on the other side.

## How the chip searches

IEEE 1149.1 lets TDO change after the falling edge of TCK. A host cannot see when TDO changes, as long as each bit is there when it reads it. The chip uses this freedom: it can put a bit out up to a whole high phase of TCK earlier than the standard has it. A place is the number of ticks (40 ns) from a falling edge of TCK to the change of TDO that belongs to the next one.

- The chip measures the low phase and the period of TCK during the first reset. It begins 160 ns before the rising edge of TCK at which the next bit is due. With the slow rise of this bench that is too late. On a faster wire OpenOCD could accept this first place, and then it would count as the late end.
- At each start of OpenOCD the check scan has one place. After each start the chip goes one place earlier. The first place that OpenOCD accepts is the **late end**. The chip goes on until OpenOCD refuses again. The last accepted place is the **early end**. There TDO loses a bit before the probe has read it.
- Then all scans get the middle of the two ends. If that is earlier than the program can be, it is as early as it can.
- During the search all other scans are as early as the program can be. Otherwise OpenOCD would already fail in the data scan, and the check scan could not say anything.

The program is `jtag_search/jtag_tap_find.pe` ({words} words, one hart): `firmware/jtag_tap.pe` ({plain} words) with this search and with loops that can change TDO earlier.

## The truth, measured on the partner's side

In the rows map1 and map2 no search runs. We set the place by hand, one after the other, and ARM's code sends OpenOCD's own commands: reset, data scan, reset, check scan. What it reads is the truth: {tests} tests at each place, clock and row. So the two ends are known from ARM's code, with places that the chip did not choose.

## The two sides

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The partner is ARM's CMSIS-DAP firmware on an STM32G474 and OpenOCD in the release of the xPack project, as in `PREREG_dap.md`, with the same program in the microcontroller. No line of either is changed.

## The run

`PLAN=jtag_search/plan_jfind.tsv DAP_GO=1 bash jtag_search/run_jfind.sh`, once. Each row begins with the program loaded and started afresh, so no row knows the result of another one. The {total} blocks between the maps and the long list run in an order that a hash gives (`jtag_search/make_jplans.py`). In each block OpenOCD connects {connects} times and exchanges two values with the chip each time, and ARM's code makes {scans} scans of a random list.

| Rows | Program | Blocks |
|---|---|---|
| map1, map2 | the truth, before and after everything else | - |
| plain | `jtag_tap.pe`, no search | {blocks} at {fast} kHz, {blocks} at {slow} kHz |
| find | the search, then the connections | {blocks} at {fast} kHz, {blocks} at {slow} kHz |
| fixed | the program of the search with the search switched off and TDO as early as it can be | {fixed} at {fast} kHz, {fixed} at {slow} kHz |
| ctl_swap | the search with one planted mistake: the two answers are exchanged | {ctl} at {fast} kHz |
| ctl_ignore | the search with one planted mistake: every answer counts as a refusal | {ctl} at {fast} kHz |
| long | the search, then a long random list | {longs} |

**Each row runs once and is judged once.** No row is run again because of its result. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A search that ends wrong is not a tool that fails.

## What counts as right

`jtag_search/judge_jfind.py` makes the verdict from the raw records alone. A connection is right by the rules of `PREREG_dap.md`: no complaint of OpenOCD, the right IDCODE and register lengths, the right bits through BYPASS, and both values exchanged.

- **map1, map2**: at each clock the places that ARM's code reads right have no gap, both ends can be seen, and the two rows agree to one place.
- **find**: every search ends by itself within {starts} starts of OpenOCD. The last place of a search is one that OpenOCD refused, so the early end is found and is not only the earliest place of the program. Both ends lie at most {limit} places ({ns} ns) from the ends that ARM's code saw. In every start the chip's note, OpenOCD's own message and the raw record say the same. After the search every connection and every answer to ARM's code is right.
- **plain**: at {slow} kHz everything is right. At {fast} kHz at most {few} of {all} connections are right. If more are right, the statement "it fails" is wrong for this bench, and the run says so.
- **ctl_swap, ctl_ignore**: after the search no connection of OpenOCD is right, and fewer than half of the answers to ARM's code. A few can be right: a short command in which no bit changes from 0 to 1 is read right at any time.
- **long**: every answer is right.
- **fixed**: told, without a claim. We expect that it works too.

## What was measured before

{notes}

No number of the development run is used for a claim.

## What the run does not show

- That a search is needed. Somebody who knows how the probe reads can choose the place by hand; the fixed program is such a choice. The search does without this knowledge.
- That the standard is kept. The setting that the chip finds leaves the rule for TDO on purpose. A chain with other devices, or a host that reads after the rising edge of TCK, could need the ordinary program.
- One probe firmware and one PC program. The search needs a host that behaves differently after a right and a wrong check scan.
- The slow rise belongs to this bench: the line of TDO has a resistor of 220 ohm and three pins of the microcontroller on it, and a 1 arrives about 120 ns later than a 0. With another wire the plain program may work at {fast} kHz.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## The files

| File | SHA-256 |
|---|---|
""".format(**n)
for f in files:
    name = os.path.relpath(f, os.path.join(HERE, ".."))
    t += "| %s | `%s` |\n" % (os.path.basename(f) if name.startswith("..") else name, sha(f))
open(out, "w", encoding="utf8").write(t)
print("%s %s, %d files" % ("PREREG_DRAFT" if draft else "PREREG_WRITTEN", os.path.basename(out), len(files)))
