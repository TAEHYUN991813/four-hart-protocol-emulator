#!/usr/bin/env python3
# 칩을 SWD 와 JTAG 의 디버그 대상으로 두는 시험의 등록 문서(PREREG_dap.md, 영어)를 만드는 도구: 본 시험 목록, 판정 규칙, 모사에서 얻은 한계, 쓰는 파일의 sha256 을 적음
"""usage: python3 -B make_prereg.py <notes: a text file, one paragraph a line, in English: what the development runs showed>
Writes PREREG_dap.md beside itself from plan_main.tsv. After it: ots stamp PREREG_dap.md, then once: PLAN=plan_main.tsv DAP_GO=1 bash run_dap.sh"""
import ast
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "pc"))
sys.dont_write_bytecode = True
import dap_lists as L  # noqa: E402

sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
notes = [l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip()]
plan = os.path.join(HERE, "plan_main.tsv")
head = open(plan, encoding="utf8").readline().strip()
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
good, ctl = [r for r in rows if not r[0].startswith("ctl_")], [r for r in rows if r[0].startswith("ctl_")]
images = json.load(open(os.path.join(HERE, "chip/images_dap.json")))
files = subprocess.run(["bash", os.path.join(HERE, "run_dap.sh")], env=dict(os.environ, PLAN=plan, LIST_FILES="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.split()
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
limits = open(os.path.join(HERE, "notes/limits_sim.txt"), encoding="utf8").read().strip()
WHAT = {"swd": "`swd_target_gen.pe` of the repository, unchanged", "swd_s2": "a copy with one line changed: SWCLK on the third wire", "jtag": "`jtag_tap.pe` with the pin numbers of TMS and TDO exchanged"}
BUG = dict(l.split(None, 2)[1:] for l in open(os.path.join(HERE, "chip/images_dap.txt"), encoding="utf8") if l.startswith("image"))
bug = lambda key: BUG[key].split(None, 4)[4].strip()


def amounts(r):
    """what the lists of a row really hold: transfers or scans, commands, for all clocks together"""
    n = c = 0
    for khz in r[3].split(","):
        part = "%s %s" % (r[0], khz)
        l = L.swd(r[7], part, int(r[5])) if r[2] != "-" else L.jtag(r[7], part, int(r[5]), 0)
        n, c = n + l[2], c + len(l[0])
    return n, c


size = {r[0]: amounts(r) for r in good}
table = "\n".join("| %s | %s | %d words | %s | %d | %d %s in %d commands | %s |" % (
    r[0], WHAT[r[1]], len(images[r[1]]["words"]), r[3].replace(",", ", "), int(r[4]) * len(r[3].split(",")), size[r[0]][0], "scans" if r[2] == "-" else "transfers", size[r[0]][1],
    int(r[6]) * len(r[3].split(",")) or "-") for r in good)
controls = "\n".join("| %s | %s | %s |" % (r[0], "JTAG" if r[2] == "-" else "SWD", bug(r[1])) for r in ctl)
rules = ast.get_docstring(ast.parse(open(os.path.join(HERE, "judge_dap.py"), encoding="utf8").read()), clean=False).strip()
swd, scans = sum(size[r[0]][0] for r in good if r[2] != "-"), sum(size[r[0]][0] for r in good if r[2] == "-")
t = """# Registration: the chip as the target of a debugger, over SWD and JTAG

Written %s (KST), before the run. A time stamp (`PREREG_dap.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

Two programs of the repository let the chip play the part of a microcontroller that is being debugged: `firmware/swd_target_gen.pe` (SWD) and `firmware/jtag_tap.pe` (JTAG). So far the generalized SWD target has met one outside probe, which read its ID, and the JTAG port has only been simulated. Does a debugger that we did not write accept the chip as a target, find what is there, and read and write it without a single mistake?

## The two sides

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. Behind its SWD port the program shows a memory access port with a memory of 64 bytes. Behind its JTAG port are an IDCODE, the bypass register and a register USER that reads and sets pins of the chip. There is no processor behind either of them.

**The partner** is code of others, unchanged:

- ARM's CMSIS-DAP firmware, version 2.1.2 (`DAP.c`, `SW_DP.c`, `JTAG_DP.c`), on an STM32G474 microcontroller. It makes every edge on the wires. Ours are only the file that ARM leaves to the maker of a probe, with the pins in it (`g474/DAP_config.h`), and the code that carries the commands over a serial line (`g474/dap_main.c`). The build stops when a file of ARM is not the published one (`g474/arm/SHA256SUMS`).
- OpenOCD on the PC, as the xPack project publishes it: release 0.12.0-7, `openocd` with SHA-256 %s. It speaks to ARM's code through its own backend for probes on a network. Our bridge (`pc/dap_bridge.py`) moves each packet to the serial line and back, and writes it down.

**Wires**: four, on a breadboard, shared with the other tests of this bench. The first two have a resistor of 1.5 kohm to 3.3 V, and there are 220 ohm in the second. The chip can drive only these two. So TMS and TDO of the JTAG program change places (two `.equ` lines). `chip/images_dap.txt` lists every changed line and word.

**A property of this bench**: in this FPGA build the chip's input `ui[7]` is wired to the first wire. The SWD program reads its reply delay from `ui[7:3]` at each start bit, and a clock on the first wire is high at that moment. So the unchanged program always replies 16 steps later than it could, and SWD ends at a lower clock than the documents say. The second SWD row uses a copy whose clock is on the third wire. There the first wire is held low, and the delay is 0.

A second microcontroller board (an STM32F446) is still wired to the same four lines. In the SWD rows the partner holds the fourth line low, so that this board sees no clock. For the JTAG rows, which use that line, the runner puts its debug port to sleep before the first one and checks after each one that it still sleeps.

## The run

`PLAN=plan_main.tsv DAP_GO=1 bash run_dap.sh`, once: %d rows.

| Row | The chip's program | Size | Clocks asked for, kHz | Connections of OpenOCD | The list for ARM's code | USER exchanges |
|---|---|---|---|---|---|---|
%s

- **A connection of OpenOCD** is a new start of the program: it resets the line, identifies the port and prints what it finds. Over SWD it then writes 64 random bytes and reads them back, and the FPGA board reads the same memory from the inside. Over JTAG it checks the chain, reads the IDCODE, sends 60 random bits through BYPASS, and exchanges two values with USER.
- **The list** goes to ARM's code without OpenOCD, %d SWD transfers and %d JTAG scans in all. SWD: single writes and reads, reads that ARM's code compares by itself, blocks, all registers of the two ports. JTAG: scans of all three registers with random lengths, pauses inside a scan, other instruction codes, resets. The seeds come from a hash, so nobody picks them.
- **An exchange over USER**: ARM's code scans a value in, the FPGA board sees it on the pins and answers with a value on other pins, and the next scan must bring that value.

**Controls**: the same steps against a chip with one planted mistake. The partner has to notice it.

| Row | Port | The mistake |
|---|---|---|
%s

**Each row runs once and is judged once.** No row is run again because of its result, no clock is taken out afterwards, and one wrong answer fails the row and the run. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A wrong answer is not a tool failure: it stays a failure and is told as one.

## What counts as right

`judge_dap.py` makes the verdict from the raw records alone:

```
%s
```

## Where the clocks come from

ARM's code makes its clock with a loop, and the real clock is lower than the one asked for. The judge prints both the clock inside a run of bits and the average over all transfers with their pauses. The microcontroller measures them with its cycle counter. Before the run, a simulation of both sides together looked for the highest clock: the machine code of the microcontroller's image, the submitted RTL and a model of the wires. The development run on the bench corrected this model in one number (see below), and the table is from the corrected simulation.

```
%s
```

With the wires as they are on this bench (the first two conditions) the main plan stays below these limits, and below the clock at which the development run failed: %s. The margin of JTAG is the smallest: if the wires rose twice as slowly (the fourth condition), it would already fail when 1500 kHz are asked for.

## What was measured before

%s

No number of the development runs is used for a claim.

## What the run does not show

- One probe firmware and one PC program. Other probes sample SWDIO at another moment, and other programs may ask for something that the chip's programs do not do.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.
- There is a memory behind the access port and no processor: nothing is halted, stepped or flashed.
- The model takes words only. It never answers WAIT, it does not decode the number of the access port, and it does not know the sequence that wakes a sleeping port.
- The USER register reads the first wire in bit 4, and that wire is TCK here. So bit 4 is not compared.
- A mistake that gives right answers in all of these transfers is not found.

## The files

The plan: %s

| File | SHA-256 |
|---|---|
%s
""" % (now, "`%s`" % sha([f for f in files if f.endswith("/bin/openocd")][0]), len(rows), table, swd, scans, controls, rules[rules.index("Rules"):], limits,
       "; ".join("%s at most %s kHz asked for" % (r[0], r[3].split(",")[-1]) for r in good), "\n".join("- " + n for n in notes), head.lstrip("# ").replace("\t", ", "),
       "\n".join("| %s | `%s` |" % (os.path.relpath(f, HERE) if f.startswith(HERE + "/") else os.path.basename(f), sha(f)) for f in files))
out = os.path.join(HERE, "PREREG_dap.md")
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_STOP: PREREG_dap.md is stamped already; it is not written again")
open(out, "w", encoding="utf8").write(t)
print("PREREG_WRITTEN %d rows, %d controls, %d transfers, %d scans, %d files, %d words, sha256 %s" % (len(rows), len(ctl), swd, scans, len(files), len(t.split()), sha(out)[:16]))
