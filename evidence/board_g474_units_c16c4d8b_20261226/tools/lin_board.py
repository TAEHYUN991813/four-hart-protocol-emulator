# ZCU104 보드 쪽: images_lin.json 의 LIN slave 칩 프로그램(코어 0 hart 1)과 S1 -> S0 중계(코어 1 hart 2)를 적재하고 frame 표를 쓴 뒤 PADS bit 18 을 켜고 READY 를 남기고, 끝에 slave 계수기·frame 표·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B lin_board.py <images.json> <key> <seconds>
# Lines: READY, COUNT <STH STL SHH SHL SHDR SOK SERR ...: data memory 0x0A-0x17 hex>, TABLE a0:<frame table hex>, STATUS, STATUS2, LATE, END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0, c1 = img["core0"], img["core1"]
at = lambda core: dict((int(a, 0), v) for a, v in core.get("data", {}).items())
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    # core 0 first without its run bits, then core 1 with all of them: CTRL bits 0, 1 are harts 0, 1 and bits 3, 4 harts 2, 3
    chip.load(c0["words"], c0["hart1"], at(c0), 0, 0)
    chip.load(c1["words"], c1["hart1"], at(c1), c0["harts"] | c1["harts"] << 3, 1)
    chip.p.spi_slave(True)          # PADS bit 18: P0 and P1 on S0 and S1 (both drive and read)
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d + %d words, table %s" % (sys.argv[2], len(c0["words"]), len(c1["words"]), hexs(at(c0)[0xA0])))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("COUNT 0a:%s" % hexs(chip.data_read(0x0A, 14)))
    say("TABLE a0:%s" % hexs(chip.data_read(0xA0, len(at(c0)[0xA0]))))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("STATUS2 %s" % hexs(chip.status_raw(16, 1)))
    say("LATE %d %d %d %d" % (chip.late(0) + chip.late(1)))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
