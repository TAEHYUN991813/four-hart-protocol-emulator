#!/usr/bin/env python3
# 찾기 시험(칩이 손대지 않은 호스트가 응답을 읽는 때를 스스로 찾음)의 등록 문서 PREREG_dap_find.md(영어)를 만드는 도구
"""usage: python3 -B make_prereg_find.py <notes: a text file, one paragraph a line, in English: what the development run showed>
Writes PREREG_dap_find.md beside itself from plan_find.tsv. After it: ots stamp PREREG_dap_find.md, then once:
PLAN=search/plan_find.tsv DAP_GO=1 bash search/run_find.sh"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import judge_find as F  # noqa: E402
from find_run import STARTS, clock_of  # noqa: E402

out = os.path.join(HERE, "PREREG_dap_find.md")
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_dap_find.md is stamped")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
notes = "\n\n".join(l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip())
draft = "DRAFT, not stamped: the line that begins with OPEN is not filled in yet.\n\n" if "OPEN:" in notes else ""
plan = os.path.join(HERE, "plan_find.tsv")
rows = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"}
files = subprocess.run(["bash", os.path.join(HERE, "run_find.sh")], env=dict(os.environ, PLAN=plan, LIST_FILES="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.split()
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
words = {k: len(v["words"]) for k, v in json.load(open(os.path.join(HERE, "images_find.json"))).items()}
clocks = rows["find1"][3].split(",")
finds = [r for r in rows if r.startswith("find")]
listed = lambda r: [clock_of(rows[r][7], r, k, clocks) for k in range(int(rows[r][4]))]
each = [sum(listed(r).count(c) for r in finds) for c in clocks]
other = sum(c != clocks[0] for c in listed("ctl_frozen"))
n = dict(clocks=", ".join(clocks[:-1]) + " or " + clocks[-1], first=clocks[0], sweeps=rows["moment1"][4], places=F.PLACES, reads=F.PLACES * 2 * int(rows["moment1"][4]), rows=len(finds), per=rows["find1"][4],
         all=sum(int(rows[r][4]) for r in finds), each=", ".join("%d at %s kHz" % x for x in zip(each, clocks)), starts=STARTS, ctl=rows["ctl_no_search"][4], other=other, same=int(rows["ctl_frozen"][4]) - other,
         limit=F.LIMIT, ns=20 * F.LIMIT, noted=F.NOTED, noted_ns=F.NOTED * F.NS, clear=F.CLEAR, clear_ns=F.CLEAR * F.NS, words=words["find"], now=now, notes=notes, draft=draft)
t = """# Registration: the chip finds by itself when a debug probe reads its reply (SWD)

{draft}Written {now} (KST), before the run. A time stamp (`PREREG_dap_find.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A debugger reads each bit of a target's reply at one moment of its clock, and it does not say when. Can the chip, as the target, find this moment by itself, while a debugger that is not ours does nothing but connect? And is it the moment at which the debugger really reads?

## The only evidence that the chip has

The debugger's first question is a read of the register DPIDR. The reply begins with the three bits 1, 0, 0, so SWDIO falls once in them. The debugger takes the reply only if this fall lies between its reading of the first bit and its reading of the second.

The chip sees what the host does next. If OpenOCD did not get a right reply, it resets the line and asks for DPIDR again, for half a second, without an error. If the reply was right, its next request is a write to the register ABORT. The chip has no other evidence. It gets the same eight bytes from us before every search, and nobody tells it the clock.

## How the chip searches

- **The early end**: the fall comes too early at first, before the first bit is read. After each refused reply the chip makes it 20 ns later, until the host takes the reply.
- **The late end**: at the next start of OpenOCD the fall comes too late at first, after the second bit is read. After each refused reply the chip makes it 20 ns earlier, until the host takes the reply.

To know where to begin, the chip measures the low phase of SWCLK during the line reset, on the wire. The early search starts 20 steps before the end of the low phase as the chip counts it. In the simulation the first fall comes 200 to 280 ns before the reading on the wire, because a change of the chip needs about 180 ns to get there. The late search starts 8 steps behind the early end.

From then on the chip changes each bit of its replies half a period away from both ends. It counts places in steps of 20 ns from the moment at which it sees SWCLK fall. The program is `search/swd_target_find.pe` ({words} words, one hart): `firmware/swd_target_gen.pe` of the repository with this search added.

## The truth, measured on the partner's side

ARM's source shows the order of the steps for one bit: clock low, wait, read, clock high (`SW_READ_BIT` in `g474/arm/SW_DP.c`). It does not show the time. So the microcontroller measures by itself when ARM's code reads. In these rows the chip runs a program that halts at once and drives no wire. A timer of the microcontroller pulls SWDIO low, one of its clocks (6.94 ns) later from one read of DPIDR to the next, and ARM's unchanged function `SWD_Transfer` reads the wire. What it returns says whether each of the two bits was read before or after the fall.

A second timer notes the time from the fall of SWCLK to the fall of SWDIO. Both edges are taken at pins on the same two wires. In the searches the same timer notes the same time for every reply of the chip. So both sides of the comparison are on one clock, and no number is fitted to the truth.

One constant turns the chip's places into times on the wire: the delay through the chip and the wires. It is the mean of (noted time - 20 ns x place) over all falls of the searches. The truth is not used for it.

## The setting that moves the moment

The moment depends on the clock that OpenOCD asks for: {clocks} kHz. For search number k of a row the clock is chosen by a hash, SHA-256 of "seed row k". The seeds are in `search/plan_find.tsv`.

## The two sides

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The partner is ARM's CMSIS-DAP firmware on an STM32G474 and OpenOCD in the release of the xPack project, as in `PREREG_dap.md`. No line of either is changed. Our program around ARM's files (`search/g474/find_main.c`) is the one of that registration with the two timers added. The wires are the same too. SWCLK is on the third wire.

## The run

`PLAN=search/plan_find.tsv DAP_GO=1 bash search/run_find.sh`, once.

| Row | What happens |
|---|---|
| moment1 | The microcontroller measures the two moments without the chip: {sweeps} sweeps at each clock, {places} falls around each of the two readings, {reads} reads of DPIDR at each clock. |
| find1 to find{rows} | {per} searches each, {all} in all: {each}. In each one OpenOCD is started until the chip has both ends ({starts} times at most). At each start it connects, writes 64 bytes and reads them back. |
| ctl_no_search | A copy of the program with one planted mistake: every reply counts as taken. {ctl} searches. |
| ctl_polarity | A copy in which the two answers are exchanged: a taken reply counts as refused, a refused one as taken. {ctl} searches. |
| ctl_frozen | The right program, but the PC leaves the clock at {first} kHz, whatever the list says. {ctl} searches; the list has another clock in {other} of them. |
| moment2 | As moment1, after all searches. |

**Each row runs once and is judged once.** No row is run again because of its result, and one wrong search fails its row and the run. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A wrong search is not a tool failure: it stays a failure and is told as one.

## What counts as right

`search/judge_find.py` makes the verdict from the raw records alone.

- **moment1 and moment2**, all sweeps of both rows together: at each clock and for each of the two readings, the latest fall that ARM's code read as fallen and the earliest one that it did not lie at most {clear} clocks ({clear_ns:.0f} ns) apart.
- **find1 to find{rows}**: every search ends. Both ends lie at most {limit} steps ({ns} ns) from ARM's two readings at the clock of the list by the chip's own numbers, and at most {noted} clocks ({noted_ns:.0f} ns) by the timer's notes of the two replies that the host took. The chip counted as many refused replies as the raw record holds. The last start of OpenOCD connects and reads the 64 bytes back right, with the reply time that the chip computed from its two ends. OpenOCD asked for the clock of the list, and the chip got the same bytes before every search.
- **ctl_no_search and ctl_polarity**: every search is judged wrong.
- **ctl_frozen**: the {other} searches with another clock in the list are judged wrong, and the other {same} right.

A distance of a step or two is expected. The chip samples SWCLK every 20 ns, so the fall moves by about a step from one reply to the next. Near an end some replies are taken and some are not, and the chip stops at the first one that is taken.

## What was measured before

{notes}

No number of the development run is used for a claim.

## What the run does not show

- One probe firmware and one PC program. The search needs a host that asks again after a wrong reply, without giving up, and goes on in another way after a right one.
- One edge: the change from 1 to 0. On this bench a change from 0 to 1 takes about 120 ns longer.
- The place where the search begins fits probes that read late in the low phase of SWCLK. A probe that reads more than about 200 ns earlier than this one would need another place.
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
