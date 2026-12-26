# ZCU104 보드 쪽: images_ds1302.json 의 DS1302 칩 프로그램(핀만 바꾼 ds1302_g474.pe 또는 결함 사본, 코어 0 hart 0·1)을 올리고 PADS bit 18 을 켠 뒤 READY 를 남기고, 끝에 data memory(사용자 buffer, 제어, 두 bank, RAM)·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B ds1302_board.py <images.json> <key> <seconds>
# Lines: READY, DS_MEM 00:<0x00..0x1F hex>, DS_RAM a0:<31 bytes hex>, STATUS, LATE, END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0 = img["core0"]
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
    chip.load(c0["words"], c0["hart1"], {}, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P0 (I/O) driven by the chip; P2 (CE) and P3 (SCLK) read
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, hart1 %d, harts %d" % (sys.argv[2], len(c0["words"]), c0["hart1"], c0["harts"]))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("DS_MEM 00:%s" % hexs(chip.data_read(0x00, 32)))
    say("DS_RAM a0:%s" % hexs(chip.data_read(0xA0, 31)))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
