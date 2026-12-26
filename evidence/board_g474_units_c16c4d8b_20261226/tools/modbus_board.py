# ZCU104 보드 쪽: images_modbus.json 의 Modbus RTU slave 칩 프로그램(코어 0 hart 0)을 레지스터 초기값과 함께 적재하고 PADS bit 18 을 켠 뒤 READY 를 남기고, 끝에 계수기·레지스터·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B modbus_board.py <images.json> <key> <seconds>
# Lines: READY, COUNT 00:<MADDR MBUS MCRC MEXC MSLV MCHR hex>, REGS a0:<48 registers hex, high byte first>, STATUS, LATE, END.
# No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0 = img["core0"]
data = dict((int(a, 0), v) for a, v in c0["data"].items())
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
    chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P0 and P1 on S0 and S1
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, brr %d, registers %s" % (sys.argv[2], len(c0["words"]), img["brr"], hexs(data[0xA0][:8])))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("COUNT 00:%s" % hexs(chip.data_read(0x00, 6)))
    say("REGS a0:%s" % hexs(chip.data_read(0xA0, 96)))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
