# ZCU104 보드 쪽: images_uart.json 의 칩 프로그램을 단계 목록대로(설정 바이트를 바꿔 되돌림을 돌리거나, 하트를 돌리지 않아 P0·P1 을 놓음) 적재하고 READY 파일을 남긴 뒤 END 파일이나 시간 한도까지 단계를 차례로 되풀이하고, 단계마다 칩 계수기를 적는 스크립트(units_board.py 꼴)
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B uart_scope_board.py <images.json> <key> <seconds> <phase> [<phase> ...]
#   phase  <addr>=<hex>:<s>   the image runs with these data bytes from addr (UART: 0=<BITH BITL NBITS PAR STOP AUTO 00 00 00>) for s seconds
#          rel:<s>            the image loaded but no hart runs: the soft reset of the load releases every pin (docs/architecture.md), for s seconds
#   The phases repeat in order until the time is over. PADS bit 18 stays on while a phase runs and is switched off for each reload.
# Lines: READY, PHASE (each start), WATCH and STATUS (at each phase end), LATE, END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0, c1 = img["core0"], img.get("core1")
at = lambda core: dict((int(a, 0), v) for a, v in core.get("data", {}).items())
phases = []
for p in sys.argv[4:]:
    what, s = p.rsplit(":", 1)
    if what == "rel":
        phases.append((None, float(s)))
    else:
        addr, h = what.split("=")
        phases.append(((int(addr, 0), list(bytearray.fromhex(h))), float(s)))
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)
def load(over):
    """Core 0 first without run bits, then core 1 with all of them (as units_board.py); over None: no hart runs."""
    data = at(c0)
    if over:
        data[over[0]] = over[1]
    run = over is not None
    chip.p.spi_slave(False)
    if c1:
        chip.load(c0["words"], c0["hart1"], data, 0, 0)
        chip.load(c1["words"], c1["hart1"], at(c1), (c0["harts"] | c1["harts"] << 3) if run else 0, 1)
    else:
        chip.load(c0["words"], c0["hart1"], data, c0["harts"] if run else 0, 0)
    chip.p.spi_slave(True)
    return data
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    t0, i, first = time.time(), 0, True
    while time.time() - t0 < limit and not os.path.exists(end):
        over, sec = phases[i % len(phases)]
        data = load(over)
        say("PHASE %d %s for %.0f s, data %s" % (i, "rel" if over is None else "run", sec, " ".join("%02x:%s" % (a, hexs(v)) for a, v in sorted(data.items()))))
        if first:
            with open(ready, "w") as f:
                f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
            say("READY %s %d words, %d phases" % (sys.argv[2], len(c0["words"]), len(phases)))
            first = False
        tp = time.time()
        while time.time() - tp < sec and time.time() - t0 < limit and not os.path.exists(end):
            time.sleep(0.1)
        say("WATCH %d %02x:%s" % (i, img["watch"][0], hexs(chip.data_read(img["watch"][0], img["watch"][1]))))
        say("STATUS %d %s" % (i, hexs(chip.status_raw(16))))
        i += 1
    say("LATE %d %d %d %d" % (chip.late(0) + chip.late(1)))
    say("END after %.1f s (%s), phases %d" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit", i))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
