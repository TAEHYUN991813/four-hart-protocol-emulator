# ZCU104 보드 쪽: images_sdcard.json 의 칩 프로그램 하나(코어 하나나 둘)를 적재하고 PADS bit 18 을 켠 뒤 READY 를 남기고, END 파일이나 시간 한도 뒤에 칩의 기록을 읽어 찍고 멈추는 스크립트
"""usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B sdcard_board.py <images.json> <key> <seconds>
As tune_board.py: PADS bit 18 (spi_slave) is on only while the program runs, so J87-8 (S1, MISO) is driven only then.
New: both cores, settings in the data memory, the program read back before the start, and at the end the parts of the data memory that
the image names under "dump", read twice while the program still runs (the host is quiet then, so both have to be the same).
Lines: LOADED, READY, STATUS, DUMP <1 or 2> core <c> addr <a> <bytes>, END. No verdict here. Python 3.6."""
import json
import os
import sys
import time

from pe_demo import open_chip

img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)


def say(s):
    print("%.3f %s" % (time.time(), s), flush=True)


chip = open_chip()
try:
    chip.p.route_can(False)
    chip.p.usb_detach(False)
    chip.p.spi_out(False)
    chip.p.spi_slave(False)
    chip.stop()
    for core in sorted(img["cores"]):
        part, c = img["cores"][core], int(core)
        chip.prog_write(part["words"], core=c)
        (chip.start3 if c else chip.start1)(part["start2"])
        bad = chip.verify(part["words"], core=c)
        if bad != -1:
            raise SystemExit("core %d: word %d read back differs from the image" % (c, bad))
        say("LOADED core %d %s %d words, sha256 %s, .equ %s, read back the same" % (c, part["source"], len(part["words"]), part["sha256"][:16], part["equ"]))
    chip.soft_reset()                                       # resets both cores, all harts stopped
    for core, addr, value in img["data"]:
        chip.data_write(addr, [value], core=core)
    chip.run(img["run"])
    chip.p.spi_slave(True)
    with open(ready, "w") as f:
        f.write("%.3f %s run bits %d\n" % (time.time(), sys.argv[2], img["run"]))
    say("READY %s settings %s run bits %d" % (sys.argv[2], img["data"], img["run"]))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.2)
    say("STATUS %s" % (chip.status(),))
    for k in (1, 2):
        for core, addr, n in img["dump"]:
            say("DUMP %d core %d addr 0x%02x %s" % (k, core, addr, " ".join("%02x" % b for b in chip.data_read(addr, n, core=core))))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    chip.p.spi_slave(False)
    chip.stop()
