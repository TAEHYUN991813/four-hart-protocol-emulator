#!/usr/bin/env python3
# 웹 시험의 등록 문서(PREREG_web.md, 영어)를 만드는 도구: 질문, 행과 양, 판정 규칙, 모사와 개발 실행에서 본 것, 보이지 않는 것, 쓰는 파일의 sha256
"""usage: python3 -B make_prereg.py <notes: a text file in English, one paragraph a line: what the simulation and the development runs showed> [<file to write, for a look; default PREREG_web.md>]
After it: ots stamp PREREG_web.md, then once: PLAN=plan_main.tsv WEB_GO=1 bash run_web.sh"""
import ast
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def raw(name):
    with open(os.path.join(HERE, name), "rb") as f:
        return f.read()


def sha(name):
    return hashlib.sha256(raw(name)).hexdigest()


out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "PREREG_web.md")
if os.path.exists(out + ".ots"):
    sys.exit("PREREG_STOP: %s is stamped already; it is not written again" % out)
if b"[TO FILL" in raw(os.path.abspath(sys.argv[1])) and len(sys.argv) < 3:
    sys.exit("PREREG_STOP: the notes still have places to fill in; only a draft can be written")
notes = [x.strip() for x in raw(os.path.abspath(sys.argv[1])).decode().splitlines() if x.strip()]
lines = raw("plan_main.tsv").decode().splitlines()
rows = [dict(zip(lines[0].split("\t"), x.split("\t"))) for x in lines[1:]]
images = json.loads(raw("chip/images_web.json"))
plan = os.path.join(HERE, "plan_main.tsv")
files = subprocess.run(["bash", os.path.join(HERE, "run_web.sh")], env=dict(os.environ, PLAN=plan, LIST_FILES="1"), stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.split()
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
rules = ast.get_docstring(ast.parse(raw("judge_web.py").decode()))
rules = rules[rules.index("Rules"):]
least = [x for x in raw("judge_web.py").decode().splitlines() if x.startswith("MIN_BROKEN")][0]


def amount(r):
    k = r["kind"].split()
    a = [int(x) for x in k[1:]]
    if k[0] == "ping":
        sizes = len(range(a[1], a[2] + 1, a[3]))
        return "%s pings: %d sizes, %d to %d bytes, %d each" % (format(sizes * a[0], ","), sizes, a[1], a[2], a[0])
    if k[0] == "pages":
        return "%s pages: %s" % (format(a[0] * a[1], ","), "one client" if a[0] == 1 else "%d clients, %d each" % (a[0], a[1]))
    return "3 pings, %d pages asked for" % a[0] if k[0] == "refuse" else "3 pages"


table = "\n".join("| %s | %s | %s | %s | %s |" % (r["name"], format(int(r["rate"]), ","), amount(r), "one of %s packets" % r["flip"] if r["flip"] != "-" else "-", r["what"]) for r in rows if not r["name"].startswith("ctl_"))
controls = "\n".join("| %s | %s | %s |" % (r["name"], amount(r), images[r["key"]]["what"]) for r in rows if r["name"].startswith("ctl_"))
hashes = "\n".join("| %s | `%s` |" % (os.path.relpath(f, HERE) if f.startswith(HERE + "/") else os.path.basename(f), sha(f)) for f in files)
text = f"""# Second registration: the chip serves a web page over a serial line

Written {now} (KST), before the run. A time stamp (`PREREG_web.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A program for the chip (`chip/web.pe`, {len(images["web"]["words"])} words, one core) answers ping and serves one small web page over a serial line: UART, SLIP, IPv4, ICMP echo, and as much TCP and HTTP as the page needs. Do the network stack of Linux, ping, curl and Chrome, all unchanged, accept it as a host, without one wrong byte?

## The two sides

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. After the program is loaded and started, its host link is silent.

**The partner** is code of others, unchanged: the kernel of a PC with its TCP, ping, curl and Chrome. A USB serial converter on the FPGA board, an FT4232H, makes the serial line. Between the converter and the kernel stands a script of ours, `pc/slip_tun.py`. It adds and removes the SLIP frame, writes down every packet, and turns single bits in the rows that ask for it. It does not know TCP, checksums or the page. All of it runs in a network namespace, apart from the PC's own network.

## The run

`PLAN=plan_main.tsv WEB_GO=1 bash run_web.sh`, once: {len(rows)} rows. The program is loaded afresh for each row, so the visit number begins at 1.

| Row | Bit rate asked for | Amount | Turned bits | What |
|---|---|---|---|---|
{table}

**Controls**: a copy of the program with one planted mistake, at 3,000,000 bit/s.

| Row | Amount | The mistake |
|---|---|---|
{controls}

**Each row runs once and is judged once.** One wrong answer fails the row and the run. If a tool fails (the network of the board, the USB connection, Chrome does not start), the whole run is started again once, and both attempts are kept and told. A wrong answer is not a tool failure, and neither is a fault in a script of ours.

## What counts as right

`judge_web.py` makes the verdict from the raw records alone. In it, `{least}`.

```
{rules}
```

Packets that the chip had no room for are allowed with several clients at a time, because Linux sends them again. Their number is told and has no limit. Speed and waiting times are told too and are not judged.

## What was seen before

{chr(10).join("- " + n for n in notes)}

No number of the development runs is used for a claim.

## What the run does not show

- One PC, one kernel, one serial converter, one FPGA. An FPGA is not the chip.
- This is not a full TCP. The chip keeps no table of connections. Its first sequence number is the client's own, which RFC 9293 does not allow. It never sends anything again by itself, it closes each connection after one answer, and it does not answer a bare ACK to a closed port with a reset.
- Only a request that begins with `GET / `, `GET /1 ` or `GET /0 ` gets the page. The request must come in one segment without TCP options.
- A repeated request keeps its visit number only while it is among the last 32 that were counted.
- The bit turns are made in packets to the chip, before the SLIP frame. Errors on the wire itself are not made.
- The pin that the page moves, P2, does not leave the FPGA in this build. Its level is read from a register of the FPGA.
- The counter that shows a silent host link has 8 bits: 256 transfers would look like none.

## The files

| File | SHA-256 |
|---|---|
{hashes}
"""
with open(out, "w", encoding="utf-8") as f:
    f.write(text)
print("PREREG_WRITTEN %d rows, %d files, sha256 %s" % (len(rows), len(files), sha(out)[:16]))
