# ZCU104 보드 쪽: images_tune.json 의 칩 프로그램 하나를 적재하고 PADS bit 18 을 켠 뒤 READY 를 남기고, END 파일이나 시간 한도까지 기다렸다가 bit 18 을 끄고 칩을 멈추는 스크립트
"""usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B tune_board.py <images.json> <key> <seconds>
As k3b_board.py: PADS bit 18 (spi_slave) is on only while the program runs, so J87-8 (S1, MISO) is driven only then.
Lines: READY, STATUS, END. No verdict here."""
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
    chip.load(img["words"], img["hart1"], None, img["harts"])
    chip.p.spi_slave(True)
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(img["words"])))
    say("READY %s %d words of %s, sha256 %s" % (sys.argv[2], len(img["words"]), img["source"], img["sha256"][:16]))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.2)
    say("STATUS %s" % (chip.status(),))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    chip.p.spi_slave(False)
    chip.stop()
