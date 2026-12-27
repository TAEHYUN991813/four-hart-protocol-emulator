#!/usr/bin/env python3
# PC 쪽: 직렬 선(VCP)으로 상대 장치 프로그램에 목록(partner.txt)을 주고 go 로 시작시키며, 칩 뒤 컴퓨터의 시작 명령을 알맞은 때에 돌리고 받은 줄을 partner.log 에 적는 스크립트(판정 없음)
"""usage: python3 -B inv_pc.py <vcp> <id> <partner.txt> <partner.log> <go seconds> <node|partner> <start command ...>
  node: "go" first, then the start command (w1, cd, ds). partner: the start command, 0.5 s, then "go" (w2, od, fd, dp, cb).
  The start command prints one line when the computer's script has started; the 0.5 s count from that line, not from its end.
The log holds the lines of the microcontroller only: P <id> ready, ok, ok <k>, r <k> ..., end <n>. One command at a time: the next line is
sent after the answer to the one before. Prints one line PC ...; exit 0 if the program answered everything and wrote end."""
import subprocess
import sys
import time

import serial

vcp, pid, lists, log, go, first = sys.argv[1:7]
start = sys.argv[7:]
go_s = float(go)
out = open(log, "w")
s = serial.Serial(vcp, 115200, timeout=0.2, write_timeout=5)
time.sleep(0.2)
s.reset_input_buffer()
buf = b""


def line(limit):
    global buf
    end = time.time() + limit
    while True:
        if b"\n" in buf:
            l, buf = buf.split(b"\n", 1)
            l = l.decode("ascii", "replace").strip()
            if l:
                return l
        elif time.time() > end:
            return None
        else:
            buf += s.read(s.in_waiting or 1)


def stop(why):
    print("PC %s FAIL %s" % (pid, why))
    sys.exit(3)


def cmd(c, limit=3.0):
    s.write((c + "\n").encode())
    l = line(limit)
    if l is not None:
        out.write(l + "\n")
        out.flush()
    return l


a = None
for _ in range(3):                                  # a line that was cut off before the program's start is not looked at
    a = cmd("hello")
    if a == "P %s ready" % pid:
        break
else:
    stop("hello was answered with %r" % a)
out.seek(0)
out.truncate()
out.write(a + "\n")
if cmd("new") != "ok":
    stop("no ok after new")
rows = [l.rstrip() for l in open(lists) if l.strip() and not l.startswith("#")]
t = time.time()
for k, l in enumerate(rows):
    a = cmd(l, 5.0)
    if a != "ok %d" % k:
        stop("line %d of partner.txt was answered with %r" % (k, a))
sent = time.time() - t


def run_start():
    p = subprocess.Popen(start, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    if not p.stdout.readline():
        stop("the start command wrote nothing, exit %d" % p.wait())


t0 = time.time()
if first == "partner":
    run_start()
    time.sleep(0.5)
s.write(("go %d\n" % go_s).encode())
if first == "node":
    run_start()
n, end = 0, None
limit = time.time() + go_s + 30 + 0.05 * len(rows)
while time.time() < limit:
    l = line(1.0)
    if l is None:
        continue
    out.write(l + "\n")
    out.flush()
    if l.startswith("r "):
        n += 1
    if l.startswith("end "):
        end = l
        break
out.close()
print("PC %s %s x_lines=%d in %.1f s, r_lines=%d, %s after %.1f s" % (pid, "OK" if end else "FAIL no end", len(rows), sent, n,
                                                                      end or "-", time.time() - t0))
sys.exit(0 if end else 3)
