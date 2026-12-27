#!/usr/bin/env python3
# UART 수신기가 비트를 읽는 때를 재는 시험의 등록 문서(PREREG_uart_moment*.md, 영어)를 만드는 도구: 예상 값, 실행 목록, 판정 규칙, 개발 실행에서 본 것, 쓰는 파일의 sha256 을 적음
"""usage: python3 -B make_prereg.py <notes> [part=g474 | part=conv]
<notes> is a text file in English, one paragraph a line: what the development runs showed and what was changed because of them. A line that begins with
"g474: " or "conv: " goes only into a registration that holds this part, and each registered part needs at least one such line. Lines with # are left out.
Writes PREREG_uart_moment.md for both parts, or PREREG_uart_moment_g474.md or PREREG_uart_moment_conv.md for one. After it: ots stamp <file>, then the
runner of the part with UM_GO=1. A file with a time stamp is never written again.
       python3 -B make_prereg.py draft      the same text for both parts, without notes, as RULES_draft.md"""
import ast
import hashlib
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(HERE, "pc")]
import um_plan  # noqa: E402
from um_set import SPACE  # noqa: E402

arg = [a for a in sys.argv[1:] if not a.startswith("part=")]
parts = [a[5:] for a in sys.argv[1:] if a.startswith("part=")] or ["g474", "conv"]
if len(arg) != 1 or len(parts) > 2 or set(parts) - {"g474", "conv"}:
    sys.exit(__doc__)
DRAFT, BOTH = arg[0] == "draft", len(parts) == 2
G, C = "g474" in parts, "conv" in parts
name = "RULES_draft.md" if DRAFT else "PREREG_uart_moment.md" if BOTH else "PREREG_uart_moment_%s.md" % parts[0]
notes = [] if DRAFT else [l.strip() for l in open(arg[0], encoding="utf-8") if l.strip() and not l.startswith("#")]
for p in parts:
    if not DRAFT and not any(l.startswith(p + ": ") for l in notes):
        sys.exit('PREREG_STOP: no line "%s: ..." in the notes: say what the development runs of this part showed, or that there was none' % p)
private = re.compile(r"/home/|/mnt/|/dev/|@[a-z0-9]|\b\d{1,3}(\.\d{1,3}){3}\b|[0-9A-F]{16,}|3Serial_|STLINK-V3_|\blinux-\w|" + re.escape(os.uname().nodename))
for l in notes:
    if private.search(l):
        sys.exit("PREREG_STOP: a path, an address, the name of a computer or a serial number in the notes: %s" % l[:120])
notes = [l.split(": ", 1)[1] if l[:6] in ("g474: ", "conv: ") else l for l in notes if not (l.startswith("g474: ") and not G or l.startswith("conv: ") and not C)]

num = "{:,}".format
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
doc = ast.get_docstring(ast.parse(open(os.path.join(HERE, "judge/judge_um.py"), encoding="utf-8").read()), clean=False)
rows = {p: um_plan.rows(p) for p in parts}
minutes = lambda p: sum(r["seconds"] for r in rows[p]) / 60
span = lambda a, b: "%.1f to %.1f" % (a, b)

# ---------------------------------------------------------------- the tables
g_table = []
for k in um_plan.MOMENTS:
    periods, over8, onebit, told = um_plan.G474[k]
    n, t = 8 if over8 else 16, float(periods / um_plan.COUNTS)
    zone = lambda j, t=t, n=n: span((j + 1.5) * t, (j + 1.5 + 1.0 / n) * t)
    g_table.append("| `%s` | %s | %d | %s | %.3f | %s | %s | %.2f |" % (k, num(round(144e6 / periods)), n, "one look" if onebit else "two of three looks", t, zone(0), zone(7), t / n))
c_table = []
for k in um_plan.SPEEDS:
    asked, told = um_plan.CONV[k]
    d, t = um_plan.eighths(asked), float(um_plan.conv_bit(asked))
    c_table.append("| %s | %s | %.3f | %.1f, %.2f wide | %.1f, %.2f wide | %.1f, %.2f wide |" % (
        num(asked) + (" (control: the chip is told %s)" % num(told) if told != asked else ""), num(round(96e6 / d)), t, 1.5 * t, t / 10, 1.4 * t, t / 10, 1.5 * t, t / 16))
files = {p: subprocess.run(["bash", os.path.join(HERE, "run_um_%s.sh" % p)], env=dict(os.environ, TABLE="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.splitlines() for p in parts}
table = list(dict.fromkeys(l for p in parts for l in files[p]))
gone = [l.split("|")[1].strip() for l in table if "``" in l or hashlib.sha256(b"").hexdigest() in l]
if gone and not DRAFT:
    sys.exit("PREREG_STOP: missing or empty: " + ", ".join(gone))

# ---------------------------------------------------------------- the text
TWO = {"g474": """**Part `g474`: the USART of an STM32G474 microcontroller, over the wires of a breadboard.** ST's manual RM0440 says when it looks. So this part checks the method: the chip must find what the manual says.""",
       "conv": """**Part `conv`: channel D of an FT4232H, a finished USB serial converter on the FPGA board.** Its data sheet names only "a x16 or a x10 clock" for the baud rates. It does not say when the part reads a bit, and we found it nowhere else. On the PC a small program sends every character back. We predict no place of the read here that could pass or fail. What the chip finds is reported with its uncertainty, or as "no answer"."""}
if G:
    s8, s16 = (sum(1 for k in um_plan.MOMENTS if um_plan.G474[k][1] == v) for v in (1, 0))
    G_TEXT = """## What the manual says about the microcontroller

RM0440 Rev 9, 40.5.6 with figures 570 and 571 and table 373: the receiver looks at the line 16 times in a bit, or 8 times with the bit OVER8. Look 1 is the one that sees the start edge, so it comes 0 to 1 look after the edge. With 16 looks a bit is what two of the looks 8, 9 and 10 say; with 8 looks, two of 4, 5 and 6. With the bit ONEBIT it is one look in the middle. Our pulse has only one rising edge, so two of three looks always say the same as the middle one. The middle look (9 of 16, or 5 of 8) comes exactly half a bit after look 1.

So data bit j is read j + 1.5 bits after look 1. The zone of bit j goes from j + 1.5 bits to j + 1.5 + 1/16 bits after the start edge, or to j + 1.5 + 1/8 bits with 8 looks. We wrote this down before the first program and the first run. In steps, for the exact 144 MHz of the microcontroller and 50 MHz of the chip:

| Setting | Baud | Looks | A bit is | Bit time | Zone of bit 0 | Zone of bit 7 | Width |
|---|---:|---:|---|---:|---:|---:|---:|
%s

`ctl_slow_2pct` is a control. The receiver's bit is 2 %% longer than the chip is told; the table shows where the zones really are.

**A correction that is measured, not fitted.** On this bench a rising edge reaches the microcontroller later than a falling one: an earlier run showed 28 to 49 ns. A pulse is then longer at the pin than the chip sent it, and all eight zones come too early by this time. So a timer of the microcontroller measures pulses of three lengths on the same pin, before and after the other runs. The judge moves the zones of the table by what this timer says, and takes the ratio of the two clocks from it. Nothing is fitted to the zones.

**Why a tolerance of 2 steps.** With a model of the receiver, all 1,440 ends of 90 runs lay at the true end of the zone or 1 step inside it (`sim/results/tolerance.txt`). A length 1 step inside the zone gives the rare answer so seldom that it can be missed. One more step is for the bench. There the receiver looks only at the beats of its own clock, and the rising edge jitters: in the earlier run 60,000 pulses of one length spread over 3 periods of 144 MHz, which fits a standard deviation of 0.2 to 0.4 periods. With both in the model and 0.4 periods, all 1,440 ends lay within 1 step of the true end. With 1.4 periods none was more than 2 steps off, with 2.8 periods 139 of them were. Of 20 whole simulated runs of the microcontroller's plan, all passed with 0.4 and with 1.0 periods, 19 with 1.4 and none with 2.0. So the limit holds up to a jitter of about 1 period, and not much further. At 921,600 baud 2 steps are 3.7 %% of a bit, at 57,600 baud 0.23 %%.

""" % "\n".join(g_table)
if C:
    C_TEXT = """## What we expect of the converter

These are expectations, not rules. The Linux driver sets the bit time in steps of 1/96 us and has the comment "hi-speed baud rate is 10-bit sampling instead of 16-bit". So 10 looks in a bit are the first candidate and 16 the second. The deciding look should lie near the middle of the bit. In steps, without a late edge:

| Speed | Set by the driver | Bit time T | Zone of bit 0 from, if look 6 of 10 decides | Look 5 of 10 | Look 9 of 16 |
|---|---:|---:|---:|---:|---:|
%s

- Bit j lies j bit times later. The bit time in the table is the one that the driver sets. The two crystals may differ by some 100 ppm; that is far less than the judge's limit.
- We have not measured the edges on this line. A late rising edge moves all zones to smaller lengths by a fixed time; we expect 0 to 3 steps. The place of the read is a share of the bit and grows with the bit time. So the seven speeds separate the two. A fixed delay inside the converter that only the start edge has would look the same as a late edge.
- At 2,000,000 and 3,000,000 baud a zone is only 1 to 3 steps wide. One speed alone cannot tell 10 looks from 16 there. The slow speeds tell it.

**What counts as "no answer".** The rules below name the conditions for each of the four answers (place, late edge, number of looks, which look). In short: too few good speeds, speeds that do not lie on one line, or a number of looks that is not close to one whole number. "No answer" is a result and is told as one. It does not make the run fail, and no limit is changed after the run.

**Changed before the registration** (2026-12-27 08:35 KST, no value from the board was known). The number of looks counts when it lies within 0.25 of a whole number and its 95 %% interval stays below 0.5 to each side. Before, the interval had to hold exactly one whole number. A perfect receiver with 10 looks then got no answer in 5 of 40 simulated runs without jitter and in 1 of 40 with 3 ns of jitter. The judge prints the number and its interval in every case, so a reader can apply the old rule.

""" % "\n".join(c_table)
RUN = []
if G:
    RUN.append("- `UM_GO=1 bash run_um_g474.sh`, once: %d rows. Eight settings and the control, %d rounds of them, and %d rows for the timer. About %.0f minutes of measuring." % (len(rows["g474"]), um_plan.ROUNDS, sum(r["kind"] == "width" for r in rows["g474"]), minutes("g474")))
    assert len(um_plan.MOMENTS) == 9
if C:
    RUN.append("- `UM_GO=1 bash run_um_conv.sh`, once: %d rows. Seven speeds and the control, %d rounds of them. About %.0f minutes of measuring." % (len(rows["conv"]), um_plan.ROUNDS, minutes("conv")))
    assert len(um_plan.SPEEDS) == 8
t = """# %s: when does a UART receiver read a bit?

%s

Parts registered here: %s

## The question

A UART receiver gets no clock from the sender. It takes the falling edge of the start bit and then looks at the line by its own clock. When does it read each bit, and how often does it look? The chip finds out from outside, with one low pulse:

- The chip sends a low pulse of length L. The receiver takes the falling edge as a start bit. Every data bit that it reads inside the pulse is a zero. So the character is FF, FE, FC, F8 and so on down to 00. Something behind the receiver sends the character back.
- The chip changes L by 20 ns at a time (one step). The length at which one more zero comes back is the time from the start edge to the read of that bit. The chip does this for each of the eight data bits.
- A receiver that looks N times in a bit notices the start edge up to 1/N bit late. So there is no sharp length but a zone. In it the answer is sometimes the one and sometimes the other. The zone is 1/N bit wide, so its width tells N.
- The eight zones lie on a straight line. Its slope is the bit time of the receiver, in clocks of the chip.

Another entry finds the sample point of a UART device in simulation, by changing its own bit rate. Here one low pulse gives all eight reads and the number of looks in a bit, on hardware.

## Who is tested

%s

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. One of its four small processors sends the pulses, another one counts the answers (`chip/uart_moment.pe`).

%s## The run

%s

One row is one search for all eight zones. For each bit the program halves the interval until it is inside the zone. Then it goes down and up in steps of 20 ns, until %d lengths in a row gave only one answer. Each length gets %d pulses, and up to %d while all answers are alike. From one start edge to the next it takes %d bit times plus a random part, so that the looks of the receiver meet the pulses in every phase. The random numbers start from a hash of the row's name, so nobody picks them. A burst of %d pulses with a missing or an extra answer is thrown away, counted, and sent again.

If a tool fails (the cable, the debugger, the board's network, the USB port), the whole part is started again once, and both attempts are kept and told. A wrong zone is not a tool failure. It stays a failure and is told as one.

## The rules

`judge/judge_um.py` gives the verdict from the raw counts:

```
%s
```

## What was measured before

%s

## What it cannot show

- An FPGA is not the chip.
- %s
- One pulse has one rising edge. So a receiver that takes two of three looks cannot be told from one that takes only the middle look.%s
- The method sees the first moment at which a longer pulse changes the answer. It does not see looks that change nothing.%s

## The files

The names are relative to the folder of the runners. `outside/` stands for files that lie elsewhere: the bits of the FPGA and the host library that runs on the board.

| File | SHA-256 |
|---|---|
%s
""" % ("Draft of the registration" if DRAFT else "Registration",
       "Made %s (KST) by `make_prereg.py draft`. This is not a registration: the real one is made by the same tool after the development runs, and gets a time stamp." % now if DRAFT else
       "Written %s (KST), before the run. A time stamp (`%s.ots`) proves that this text and the files of the table at the end existed before it." % (now, name),
       ", ".join(parts), "\n\n".join(TWO[p] for p in parts), (G_TEXT if G else "") + (C_TEXT if C else ""), "\n".join(RUN),
       um_plan.KEEP, um_plan.BURST, um_plan.BURST * um_plan.BMAX, SPACE, um_plan.BURST, doc.strip(),
       "\n".join("- " + n for n in notes) or "- (The notes on the development runs come here.)",
       "One microcontroller, one converter and one set of wires." if BOTH else "One microcontroller and one set of wires." if G else "One converter on one board.",
       " On the microcontroller its noise flag shows the difference." if G else "",
       "\n- The late edge of the converter takes up a part of the jitter of the edges, and its interval does not show this. In a model with 3 ns of jitter it came out 1 ns too long, with 7 ns of jitter 7.5 ns. The place of the read moved by less than 0.001 bit." if C else "", "\n".join(table))
out = os.path.join(HERE, name)
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_STOP: %s is stamped already; it is not written again" % name)
open(out, "w", encoding="utf-8").write(t)
print("PREREG_WRITTEN %s: parts %s, %s rows, %d files, %d words, sha256 %s" % (name, " and ".join(parts), " + ".join(str(len(rows[p])) for p in parts), len(table), len(t.split()), hashlib.sha256(t.encode()).hexdigest()[:16]))
