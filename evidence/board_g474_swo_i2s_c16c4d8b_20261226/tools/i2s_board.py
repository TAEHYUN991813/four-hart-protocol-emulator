# ZCU104 보드 쪽: images_i2s.json 의 I2S target 수신기(코어 0, hart 1 만)를 적재하고, G474 SAI1 이 보내는 동안 data memory ring 을 되풀이해 읽어 받은 frame 을 세는 스크립트(판정 없음)
# usage (board, from the folder of pe_demo.py): python3 -B i2s_board.py <images.json> <key> <seconds> [seed=<hex>] [k=<frames>] [cap=<ms>]
# Lines: READY, I2S_SNAP <rptr1> <rcnt1> <hex> <rptr2> <rcnt2> <status> <us> (every SNAP_EVERY-th snapshot that was not idle),
# I2S_BOARD_COUNTS <counts of i2s_ring.Tally> ms_per_snap=, DATA 00:<data memory 0x00-0x1F>, STATUS <16 bytes>, STEAL, LATE, END.
import json, os, sys, time
from pe_demo import open_chip
from i2s_ring import Tally, reads

SNAP_EVERY = 10
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
seed, k, cap = img["seed"], img["k"], img["cap"]
for a in sys.argv[4:]:
    if a.startswith("seed="):
        seed = int(a[5:], 16)
    elif a.startswith("k="):
        k = int(a[2:])
    elif a.startswith("cap="):
        cap = float(a[4:])
c0 = img["core0"]
data = dict((int(a, 0), v) for a, v in c0["data"].items())
rxa, rxe = data[8][1], data[8][2] or 0x100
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
    # hart 1 only (harts 2): hart 0 of i2s.pe is the transmitter and would drive P0..P2
    chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    # PADS bit 18: S0 and S1 to P0 and P1 (the receiver drives neither), S2 to P2, S3 to P3
    chip.p.spi_slave(True)
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, hart1 %d, harts %d, seed %08x, k %d, cap %.2f ms, ring %02x..%02x" % (sys.argv[2], len(c0["words"]), c0["hart1"], c0["harts"], seed, k, cap, rxa, rxe))
    t = Tally(seed, k, cap, rxa, rxe)
    t0, busy, nbusy, shown = time.time(), 0.0, 0, 0
    while time.time() - t0 < limit and not os.path.exists(end):
        ts = time.time()
        a = chip.data_read(0x0B, 2)
        rd, _ = reads(a[0], k, rxa, rxe) if rxa <= a[0] < rxe else ([], 0)
        got = []
        for addr, n in rd:
            got += chip.data_read(addr, n)
        b = chip.data_read(0x0B, 2)
        dt = time.time() - ts
        st = t.add(a[0], a[1], got, b[0], b[1], 1000.0 * dt)
        if st == "idle":
            time.sleep(0.005)
            continue
        busy += dt
        nbusy += 1
        if nbusy % SNAP_EVERY == 1:
            say("I2S_SNAP %02x %02x %s %02x %02x %s %d" % (a[0], a[1], hexs(got) or "-", b[0], b[1], st, round(1e6 * dt)))
            shown += 1
    chip.p.spi_slave(False)
    say("I2S_BOARD_COUNTS %s ms_per_snap=%.3f shown=%d" % (t.line(), 1000.0 * busy / max(nbusy, 1), shown))
    chip.stop()
    say("DATA 00:%s" % hexs(chip.data_read(0x00, 32)))
    s = chip.status_raw(16)
    say("STATUS %s" % hexs(s))
    # STATUS byte 6 bit 5 steal, bit 4 wdrop (docs/architecture.md, STATUS)
    say("STEAL %d WDROP %d" % ((s[6] >> 5) & 1, (s[6] >> 4) & 1))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
