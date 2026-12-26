# ZCU104 보드 쪽: images_uart.json 의 칩 프로그램 하나를 (두) 코어에 적재하고 설정 바이트를 쓴 뒤 PADS bit 18 을 켜고 READY 파일을 남기고, END 파일이나 시간 한도까지 기다렸다가 지켜볼 바이트, STATUS, late flag 를 적고 칩을 멈추는 스크립트
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B units_board.py <images.json> <key> <seconds> [addr=hex ...]
#   addr=hex: bytes for the data memory of core 0 from addr, in place of the image's bytes at the same address (UART: 0=<BITH BITL NBITS PAR STOP AUTO 00 00 00>)
# Lines: READY, MOVE (encoder), WATCH, STATUS, STATUS2, LATE (harts 0 to 3), END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
START_WAIT, PAUSE = 10.0, 2.0      # seconds from READY to the first encoder move (the PC side turns its counter on in that time), and between moves
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0, c1 = img["core0"], img.get("core1")
at = lambda core: dict((int(a, 0), v) for a, v in core.get("data", {}).items())
data = at(c0)
for a in sys.argv[4:]:
    addr, h = a.split("=")
    data[int(addr, 0)] = list(bytearray.fromhex(h))
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    if c1:                         # core 0 first without its run bits, then core 1 with all of them: CTRL bits 0, 1 are harts 0, 1 and bits 3, 4 harts 2, 3
        chip.load(c0["words"], c0["hart1"], data, 0, 0)
        chip.load(c1["words"], c1["hart1"], at(c1), c0["harts"] | c1["harts"] << 3, 1)
    else:
        chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    chip.p.spi_slave(True)
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, data %s" % (sys.argv[2], len(c0["words"]), " ".join("%02x:%s" % (a, hexs(v)) for a, v in sorted(data.items()))))
    t0 = time.time()
    moves, t_next = list(img.get("moves", [])), t0 + START_WAIT
    while time.time() - t0 < limit and not os.path.exists(end):
        if moves and time.time() >= t_next:
            d, per, n = moves.pop(0)
            chip.fifo_write([d, per >> 8, per & 255, n >> 8, n & 255])
            say("MOVE dir %d period %d ticks states %d" % (d, per, n))
            t_next = time.time() + per * n * 40e-9 + PAUSE
        time.sleep(0.1)
    say("WATCH %02x:%s" % (img["watch"][0], hexs(chip.data_read(img["watch"][0], img["watch"][1]))))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("STATUS2 %s" % hexs(chip.status_raw(16, 1)))
    say("LATE %d %d %d %d" % (chip.late(0) + chip.late(1)))
    say("END after %.1f s (%s), moves left %d" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit", len(moves)))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
