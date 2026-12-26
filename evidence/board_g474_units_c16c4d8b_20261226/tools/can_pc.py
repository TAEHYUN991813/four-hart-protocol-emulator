# PC 쪽: VCP 로 G474 의 CAN 판정 프로그램(g474_can_unit)에 속도와 두 프레임 목록을 주고 답을 줄 단위로 파일에 적는 스크립트(판정 없음)
# usage: python3 -B can_pc.py <vcp tty> <out file> <kbit> <n_tx> <seed_tx> <n_rx> <seed_rx> <gap_us>
#   tx: the frames the G474 sends, rx: the frames the chip sends (in can_board.py it is the other way round)
# Lines: CAN_PC <the settings> | the answers as they come (C_STAT, C_CFG, C_RUN, C_OFF) | EXPECT rx <i> ... (the listed frame
#   where the first difference was) | NO_ANSWER <command> | ERROR <text> | DONE can_pc (always the last line)
import os, sys, time
import serial
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
from can_frames import CHIP, can_frames

tty, out = sys.argv[1:3]
kbit, n_tx, seed_tx, n_rx, seed_rx, gap_us = [int(a) for a in sys.argv[3:9]]
frame_ms = 160 / kbit                           # the longest frame with its stuff bits (docs/can.md)
# twice the time both lists should take, and 3 s; the board script needs about 4 ms for a frame of the chip
limit_ms = int(3000 + 2 * max(n_tx * (gap_us / 1000 + frame_ms), n_rx * (4 + 2 * frame_ms)))
f = open(out, "w")


def w(line):
    f.write(line + "\n")
    f.flush()
    print(line, flush=True)


def cmd(s, c, tag, wait):
    """Send one command and keep every line that comes, up to the answer, which starts with tag."""
    s.write((c + "\n").encode())
    t0, buf = time.time(), b""
    while time.time() - t0 < wait:              # not readline(): it does not end while bytes without a line end keep coming
        buf += s.read(s.in_waiting or 1)
        while b"\n" in buf:
            r, buf = buf.split(b"\n", 1)
            r = r.decode(errors="replace").strip()
            if r:
                w(r)
            if r.startswith((tag, "C_ERR")):
                return r
    w("NO_ANSWER %s (%.0f s), %d bytes without a line end" % (c, wait, len(buf)))
    return ""


def main():
    s = serial.Serial(tty, 115200, timeout=1, write_timeout=3)
    s.write(b"\n")                              # ends a half line that may stand in the G474's buffer
    time.sleep(0.2)
    s.reset_input_buffer()
    try:
        cmd(s, "cstat", "C_STAT", 3)
        if cmd(s, "can %d" % kbit, "C_CFG", 3).startswith("C_CFG ok"):
            r = cmd(s, "run %d %d %d %d %d %d" % (n_tx, seed_tx, n_rx, seed_rx, gap_us, limit_ms), "C_RUN", limit_ms / 1000 + 5)
            if "first_bad=" in r and " first_bad=-1 " not in r:
                k = int(r.split("first_bad=")[1].split()[0])
                e = can_frames(k + 1, seed_rx, CHIP)[k]
                w("EXPECT rx %d ext %d id %X data %s" % (k, e[0], e[1], bytes(e[2]).hex()))
            cmd(s, "cstat", "C_STAT", 3)
    finally:
        cmd(s, "coff", "C_OFF", 3)


w("CAN_PC kbit %d, G474 sends %d seed %d, chip sends %d seed %d, gap_us %d, limit_ms %d" % (kbit, n_tx, seed_tx, n_rx, seed_rx, gap_us, limit_ms))
try:
    main()
except Exception as e:                          # no port, or the port went away: the file still ends with DONE
    w("ERROR %s: %s" % (type(e).__name__, e))
w("DONE can_pc")
