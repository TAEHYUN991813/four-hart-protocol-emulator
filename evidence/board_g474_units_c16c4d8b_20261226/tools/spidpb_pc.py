#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 SPI1 마스터 프로그램(kit/g474/g474_spi_unit)에 CRC8 설정과 보드 일정과 같은 sread/swrite 를 차례로 보내고 답을 적는 스크립트(판정 없음)
"""usage: python3 -B spidpb_pc.py <vcp tty> <out file> <mode 0..3> <br 0..7> <seed hex> <rounds> [gap_ms]
Round k: `sread 00 16 <seed + 2k>` then `swrite 40 16 <seed + 2k + 1>` (spidpb_board.py arms the chip for each in this order),
gap_ms (default 200) before each, so the board has re-armed the chip. Lines: CMD/ANS as they came; ends with
'DONE spidpb_pc ... answered=<S_READ/S_WRITE answers>/<2 x rounds>'. No verdict."""
import sys
import time

import serial

tty, path, mode, br, seed, rounds = sys.argv[1:7]
gap = float(sys.argv[7]) / 1000.0 if len(sys.argv) > 7 else 0.2
seed, rounds = int(seed, 16), int(rounds)
f = open(path, "a")


def note(s):
    f.write(s + "\n")
    f.flush()


def ask(s, cmd, tag, wait_s=3):
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    note("CMD %.3f %s" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < wait_s:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        note("ANS %.3f %s" % (time.time(), r))
        if r.startswith(tag) or r.startswith("S_ERR"):
            return r
    note("ANS %.3f NONE %s (after %.0f s)" % (time.time(), cmd, wait_s))
    return None


n = 0
try:
    s = serial.Serial(tty, 115200, timeout=0.5)
    time.sleep(0.2)
    ask(s, "sstat", "S_STAT")
    ask(s, "spi %s %s 8" % (mode, br), "S_CFG")
    for k in range(rounds):
        time.sleep(gap)
        n += (ask(s, "sread 00 16 %x" % (seed + 2 * k), "S_READ") or "").startswith("S_READ n=")
        time.sleep(gap)
        n += (ask(s, "swrite 40 16 %x" % (seed + 2 * k + 1), "S_WRITE") or "").startswith("S_WRITE n=")
    ask(s, "soff", "S_OFF")
    s.close()
except Exception as e:
    note("ERROR %r" % (e,))
note("DONE spidpb_pc mode=%s br=%s seed=%08x answered=%d/%d" % (mode, br, seed, n, 2 * rounds))
f.close()
