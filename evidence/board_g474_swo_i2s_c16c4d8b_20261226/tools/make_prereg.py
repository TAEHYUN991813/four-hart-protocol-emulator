#!/usr/bin/env python3
# G474 의 SWO(TPIU)와 I2S(SAI1)를 칩이 받는 시험의 등록 문서(PREREG_swo_i2s.md, 영어)를 만드는 도구: 본 시험 목록과 판정에 쓰는 파일의 sha256 을 표로 적음
"""usage: make_prereg.py <development notes: a text file with one paragraph a line, in English>
Writes PREREG_swo_i2s.md beside itself. After it: ots stamp PREREG_swo_i2s.md, then PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh, once."""
import glob, hashlib, os, subprocess, sys
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
SI = os.path.dirname(os.path.abspath(__file__))
BIT = J + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
notes = [l.strip() for l in open(sys.argv[1], encoding="utf8") if l.strip()]
plan = SI + "/plan_main.tsv"
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
files = [plan, SI + "/run_units.sh", BIT] + sorted(sum((glob.glob(SI + "/" + g) for g in ("g474/build/*_flash.bin", "g474/*.c", "g474/common.h", "board/*.py", "pc/*.py", "chip/*.pe", "images_*.json", "swd_hold.cfg", "judge_*.py")), []))
rules = []
for f in ("judge_swo.py", "judge_i2s.py"):
    doc = open(SI + "/" + f, encoding="utf8").read().split('"""')[1]
    rules.append(doc[doc.index("Rules"):].strip())
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], capture_output=True, text=True).stdout.strip()
t = """# Registration: the trace port and the audio port of an STM32G474 as senders to the chip

Written %s (KST), before the run. A time stamp (`PREREG_swo_i2s.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

The run of the morning (`board_g474_units_c16c4d8b_20261226`) put eleven protocols against hardware units of the microcontroller. Two more of the repository's programs read signals that such a microcontroller makes in hardware, and so far only our own test benches had sent them.

| Unit of the microcontroller | What it makes in its own hardware | The chip runs |
|---|---|---|
| ITM, DWT and TPIU, the trace units that a debugger normally uses: SWO on pin PB3 | the packets of the ITM protocol: synchronization, software packets of 1, 2 and 4 bytes, time stamps, samples of the program counter, and the overflow packet when more is to be sent than the line carries; as UART characters or in Manchester code | `swo.pe` of the repository, its receiving hart, with its pin number changed |
| SAI1, the audio unit, as I2S controller: bit clock, word select and data | the clock, the word select one clock before the first bit, and the data, in frames of 32 or 64 clocks | `i2s.pe` of the repository, its receiving hart, with two pin numbers changed |

No audio device takes part, and only the chip reads the trace: a program on the microcontroller switches the units on and gives them numbers from a seed. During the rows of the trace port the ST-LINK of the microcontroller's board keeps an SWD connection open. Pin PB3 carries the trace only while the debug port is in its SWD mode (RM0440, section 47.3); in JTAG mode the same pin is JTDO. The connection reads one identification register at its start and nothing else. The chip only listens. What it reports is compared with the same numbers on the computer of the FPGA board.

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the microcontroller by wires on a breadboard.

## The run

`PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh`, once: %d rows, %d of them controls. The seeds come from a hash, so nobody picks them. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure: it stays a failure and is told as one.

## The rules

The judge is `judge_units.py`, which calls `judge_swo.py` for the rows of the trace port and `judge_i2s.py` for those of the audio port. It prints PASS only if every row passes, and a control passes when the planted error shows.

```
%s
```

## What was measured before

%s

In the first development run (2026-12-26, 20:29) the chip received nothing in any row, and both causes were in our program for the microcontroller and its runner. The trace port: no SWD connection was open, so the pin was JTDO and did not move; the microcontroller, reading its own pin, counted no edge without a connection and 162 edges in 2 ms with one. The audio port: the first of the two audio blocks does not run unless its bit clock has a pin, so the word select never moved. The runner now keeps the connection open and stops if it is lost, and the clock has a pin that is not wired. The chip's programs were not changed.

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each.
- The chip receives here and does not send. Its own SWO and I2S transmitters have been checked only in simulation.
- The program of the microcontroller is ours: it tells the units what to send. The form of the packets, the code of the line and the clocks are the units'.

## The files

| File | SHA-256 |
|---|---|
%s
""" % (now, len(rows), sum(r[0].startswith("ctl_") for r in rows), "\n\n".join(rules), "\n".join("- " + n for n in notes),
       "\n".join("| %s | `%s` |" % (os.path.relpath(f, SI) if f.startswith(SI) else os.path.basename(f), sha(f)) for f in files))
open(SI + "/PREREG_swo_i2s.md", "w", encoding="utf8").write(t)
print("PREREG_WRITTEN %d rows, %d files, %d words, sha256 %s" % (len(rows), len(files), len(t.split()), sha(SI + "/PREREG_swo_i2s.md")[:16]))
