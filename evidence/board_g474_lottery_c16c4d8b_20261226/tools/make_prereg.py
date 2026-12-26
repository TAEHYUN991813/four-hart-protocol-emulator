#!/usr/bin/env python3
# 추첨 프로토콜 다섯과 PS/2 를 G474 와 실제 선으로 주고받는 시험의 등록 문서(PREREG_lottery_g474.md, 영어)를 만드는 도구: 본 시험 목록과 판정에 쓰는 파일의 sha256 을 표로 적음
"""usage: make_prereg.py <development notes: a text file with one paragraph a line, in English>
Writes PREREG_lottery_g474.md beside itself. After it: ots stamp PREREG_lottery_g474.md, then PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh, once."""
import glob, hashlib, os, subprocess, sys
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
LK = os.path.dirname(os.path.abspath(__file__))
BIT = J + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
notes = [l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip()]
plan = LK + "/plan_main.tsv"
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
files = [plan, LK + "/run_units.sh", BIT] + sorted(sum((glob.glob(LK + "/" + g) for g in (
    "g474/build/*_flash.bin", "g474/*.c", "g474/*.cpp", "g474/*.h", "s3_lock.cfg", "board/*.py", "pc/*.py", "pc/*.c", "pc/build/mbus_tool", "chip/*.pe", "images_*.json",
    "judge_*.py", "count2_*.py", "third_party/hdq_python/hdq.py", "third_party/arduino-ds1302/DS1302.*", "third_party/libmbus/mbus/mbus-protocol.*")), []))
doc = open(LK + "/judge_lottery5.py", encoding="utf8").read().split('"""')[1]
rules = doc[doc.index("Rules"):].strip()
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], capture_output=True, text=True).stdout.strip()
t = """# Registration: protocols from the lottery, and PS/2, over wires

Written %s (KST), before the run. A time stamp (`PREREG_lottery_g474.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A public random source picked 14 protocols from our list after the circuit was fixed, and each got its firmware then. All of them ran in simulation, against models that we wrote. Do five of them also work over wires, with something on the other side that is not ours? And PS/2, the one protocol of the competition's list that had not met any real device?

| Protocol | The chip is | On the other side: an STM32G474 microcontroller, and what in it is not ours |
|---|---|---|
| M-Bus (from the lottery) | a meter, `mbus.pe` unchanged | the UART unit of the microcontroller, with parity, framing and noise checks in hardware; the public library libmbus makes every request and parses every answer |
| SeaTalk 1 (from the lottery) | a talker and a listener on one wire, `seatalk1.pe` unchanged | the UART unit in its single-wire mode with 9-bit characters |
| DS1302 (from the lottery) | the clock chip, `ds1302.pe` with its pin numbers changed | the public driver arduino-ds1302, compiled unchanged; we gave it only its four pin functions |
| HDQ (from the lottery) | the battery gauge, `hdq_device.pe` unchanged | the public script hdq.py, run unchanged on a PC; the UART unit is its serial port |
| PlayStation pad (from the lottery) | the pad, `psx_pad.pe` with its pin numbers changed | the SPI unit as the console; the wire that acknowledges a byte is not connected, because the board has four wires |
| PS/2 | a keyboard, `ps2_device.pe` unchanged | a timer unit that captures each edge of the clock, and the DMA that reads or writes the data line at that edge; the program that checks the frames is ours |

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the microcontroller by wires on a breadboard.

A second microcontroller board (an STM32F446) is still wired to the same four lines. On the evening of 2026-12-26 a separate test showed that it can pull a line low by itself, when nobody drives the fourth line and noise on that line works as its debug clock. So the runner puts its debug port back to sleep before the first row and after the rows that use the fourth line as a clock. In all other rows the pin of the microcontroller on the fourth line is set to low and locked. The runner checks both and stops if a check fails.

## The run

`PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh`, once: %d rows, %d of them controls. The seeds come from a hash, so nobody picks them. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure: it stays a failure and is told as one, protocol by protocol.

## The rules

The judge is `judge_units.py`, which calls `judge_lottery5.py`. It prints PASS only if every row passes, and a control passes when the planted error shows. A protocol counts as shown only if all of its rows pass. The scripts `count2_*.py` count the same lines a second time; they share no code with the judge.

```
%s
```

## What was measured before

%s

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each.
- No meter, instrument, battery, console or keyboard of a maker takes part. What is not ours is named in the table.
- The levels are 3.3 V. M-Bus, SeaTalk 1 and PS/2 have other levels on their real cables.

## The files

| File | SHA-256 |
|---|---|
%s
""" % (now, len(rows), sum(r[0].startswith("ctl_") for r in rows), rules, "\n".join("- " + n for n in notes),
       "\n".join("| %s | `%s` |" % (os.path.relpath(f, LK) if f.startswith(LK) else os.path.basename(f), sha(f)) for f in files))
open(LK + "/PREREG_lottery_g474.md", "w", encoding="utf8").write(t)
print("PREREG_WRITTEN %d rows, %d files, %d words, sha256 %s" % (len(rows), len(files), len(t.split()), sha(LK + "/PREREG_lottery_g474.md")[:16]))
