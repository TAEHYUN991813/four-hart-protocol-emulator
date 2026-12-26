# ZCU104 보드 쪽: images_swo.json 의 SWO 수신 칩 프로그램(swo_p3.pe, 코어 0 hart 1 만)을 적재하고 host FIFO 의 stimulus 보고를 G474 시드 순서와 대조하며 칩 계수기를 모아 찍는 스크립트(판정 없음)
# usage (board, from the folder of pe_demo.py): python3 -B swo_board.py <images.json> <key> <seconds> seed=<hex> sizes=<1..7>
# Lines: SWO_BOARD_READY, SWO_MARK start|end, SWO_DIFF, SWO_LIST, SWO_CNT0 / SWO_CNT1 (chip counters added up at the start and
# the end marker), SWO_CNTEND (raw bytes 0x10..0x18 after the stop), SWO_DELTA, SWO_LATE, SWO_RAW (every host byte), SWO_BOARD_END.
# Host time: the chip's output FIFO holds 4 bytes and hart 1 waits while it is full (docs/swo.md, Host interface), so this loop
# reads the FIFO all the time; the G474 leaves gap_us (20 ms in the plan) after each packet. The counters are read every
# POLL_S, fewer than 256 counts apart even in the overflow phase (at 250 kbit/s at most about 4000 packets a second).
import json, os, sys, time
from pe_demo import open_chip
from swo_itm import Acc, Tally, lines

POLL_S = 0.02
C0 = 0x10
path, key, limit = sys.argv[1], sys.argv[2], float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
seed, sizes = int(opt["seed"], 16), int(opt["sizes"])
img = json.load(open(path))[key]
c0 = img["core0"]
data = dict((int(a, 0), v) for a, v in c0["data"].items())
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
t = Tally(seed, sizes)
cnt0 = cnt1 = cnt_end = None
late, loop_max = (-1, -1), 0.0
chip = open_chip()
t0 = time.time()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    # hart 1 only (run bit 1): hart 0 of swo.pe is the transmitter and is not used here
    chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    back = list(chip.data_read(0, 3))
    chip.p.spi_slave(True)
    acc = Acc(chip.data_read(C0, 9))
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    say("SWO_BOARD_READY %s %d words, mode %d unit %d ticks (data %s), seed %08x sizes %d" % (
        key, len(c0["words"]), img["mode"], img["unit"], back, seed, sizes))
    t0 = last = time.time()
    poll = t0
    while time.time() - t0 < limit and not os.path.exists(end):
        now = time.time()
        loop_max, last = max(loop_max, now - last), now
        ev = t.feed(chip.fifo_drain())
        if ev or now - poll >= POLL_S:
            tot = acc.add(chip.data_read(C0, 9))
            poll = now
            if ev == "start":
                cnt0 = tot
                say("SWO_MARK start")
            elif ev == "end":
                cnt1 = tot
                say("SWO_MARK end kend %d" % t.kend)
    late = chip.late(0)
finally:
    try:
        chip.p.spi_slave(False)
        chip.stop()
        try:
            t.feed(chip.fifo_drain())
        except Exception as e:
            say("SWO_DRAIN fail %s: %s" % (type(e).__name__, e))
        cnt_end = list(chip.data_read(C0, 9))
        for l in lines(t, cnt0, cnt1, cnt_end, late, loop_max * 1e3):
            print(l)
    finally:
        chip.p.spi_slave(False)
        chip.stop()
        say("SWO_BOARD_END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit or error"))
