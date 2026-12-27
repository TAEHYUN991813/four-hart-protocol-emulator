# ZCU104 보드 쪽: images_find.json 의 칩 프로그램 하나를 올려 돌리고, PC 가 파일로 부탁하는 일(메모리 읽기, 입력 핀 값)을 하며, 출력 핀이 바뀔 때마다 적고 다음 입력 값을 거는 스크립트(판정 없음)
"""usage (on the board as root, in the folder of pe_demo.py):  python3 -B find_board.py <images_find.json> <key> <limit s> <log>

Files in this folder: DAP_READY is written when the chip runs; DAP_CMD ("<n> <command>") is a request, DAP_ACK its answer ("<n> <answer>");
DAP_END ends the script. Commands: "state" (memory, CTRL/STAT, protocol errors, read while the chip runs), "uo" (the value of uo[7:2]),
"gpi <v>" (ui[6:3]), "arm <v,v,...>": from now on every change of uo[7:2] is logged and puts the next value on ui[6:3]; "arm" alone ends that;
"set <word> <v,v,...>" writes an even number of bytes into the frame buffer of the chip while it runs, "get <word> <count>" reads them.
Log lines: "<time> LOADED | GPI | GPO | STATE | ARM | LATE | STATUS | END ...". Python 3.6."""
import json
import os
import sys
import time

from pe_demo import open_chip

images, key, limit, log = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
here = os.getcwd()
path = lambda n: os.path.join(here, n)
READY, CMD, ACK, END = path("DAP_READY"), path("DAP_CMD"), path("DAP_ACK"), path("DAP_END")
for f in (READY, CMD, ACK, END, log):
    if os.path.exists(f):
        os.remove(f)
out = open(log, "w")
hexs = lambda b: "".join("%02x" % v for v in b)


def say(s):
    out.write("%.3f %s\n" % (time.time(), s))
    out.flush()


def put(name, text):
    with open(name + ".new", "w") as f:
        f.write(text + "\n")
    os.rename(name + ".new", name)


def state():
    """The chip's own view: 64 bytes behind DRW (frame buffer words 0x20 on), and data memory 0x0C to 0x19 (docs/swd.md)."""
    return "mem %s data0C %s" % (hexs(chip.frame_read(0x20, 64)), hexs(chip.data_read(0x0C, 14)))


img = json.load(open(images))[key]
chip = open_chip()                                      # resets the chip, all pins of the chip released
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False)
    chip.p.spi_slave(True)                              # PADS bit 18: S0 to S3 are P0 to P3 (P2 and P3 inputs only)
    chip.stop()
    chip.prog_write(img["words"])
    bad = chip.verify(img["words"])
    say("LOADED %s %d words, first difference %d" % (key, len(img["words"]), bad))
    if bad >= 0:
        raise SystemExit("VERIFY FAIL: the program memory does not hold the program")
    chip.start1(0)
    chip.soft_reset()
    for a in sorted(img["data"]):
        chip.data_write(int(a), img["data"][a])
    chip.frame_write(0x20, bytearray(64))                # the 64 bytes behind the MEM-AP
    for a in sorted(img["frame"]):                       # settings of the search
        chip.frame_write(int(a), img["frame"][a])
    chip.set_gpi(0)
    chip.run(img["ctrl"])
    armed, later, seen, done, end = False, [], chip.gpo(), "", time.time() + limit
    say("RUNS, GPO %02x" % seen)
    put(READY, "%.3f %s %d words" % (time.time(), key, len(img["words"])))
    while not os.path.exists(END) and time.time() < end:
        now = chip.gpo()
        if armed and now != seen:
            if later:
                chip.set_gpi(later[0])
            say("GPO %02x%s" % (now, " GPI %d" % later.pop(0) if later else ""))
        seen = now
        if os.path.exists(CMD):
            c = open(CMD).read().split()
            if c and c[0] != done:
                done, a = c[0], "?"
                if c[1] == "state":
                    a = state()
                elif c[1] == "uo":
                    a = "uo %02x" % now
                elif c[1] == "set":
                    chip.frame_write(int(c[2]), [int(v) for v in c[3].split(",")])
                    a = "set %s %s" % (c[2], c[3])
                elif c[1] == "get":
                    a = "get %s %s" % (c[2], hexs(chip.frame_read(int(c[2]), int(c[3]))))
                elif c[1] == "gpi":
                    chip.set_gpi(int(c[2]))
                    a = "gpi %d" % int(c[2])
                elif c[1] == "arm":
                    later = [int(v) for v in c[2].split(",")] if len(c) > 2 else []
                    armed = len(c) > 2
                    a = "armed %d at uo %02x" % (len(later), now)
                say("%s %s %s" % (c[1].upper(), done, a))
                put(ACK, "%s %s" % (done, a))
        time.sleep(0.001)
    say("ENDED %s" % ("by DAP_END" if os.path.exists(END) else "by the limit of %g s" % limit))
    say("LATE %d %d" % chip.late())
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("END")
finally:
    try:
        chip.stop()
    finally:
        chip.p.spi_slave(False)
