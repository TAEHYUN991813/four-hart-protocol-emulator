# ZCU104 보드 쪽: images_dmx.json 의 DMX512 칩 프로그램(코어 0, hart 0·1)을 적재하고 controller 면 universe 를 FIFO 로 넣고 fixture 면 끝에 512 channel 을 FIFO 로 읽어 세는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B dmx_board.py <images.json> <key> <seconds> [seed=<hex>]
# Lines: READY, LOADED (tx: messages, HOLD left), DATA 00:<data memory 0x00-0x1F hex>, CHAN 1:<512 channels hex> and
# CHBAD <channels different from the universe of the seed> first <channel or -1> (rx), STATUS, LATE, END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
seed = img["seed"]
for a in sys.argv[4:]:
    if a.startswith("seed="):
        seed = int(a[5:], 16)
c0 = img["core0"]
data = dict((int(a, 0), v) for a, v in c0["data"].items())
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)


def universe(sd, n):
    """start code 0 and n slots: the low byte of each new x of xorshift32 (g474_dmx_unit.c next_x)"""
    x, u = sd & 0xFFFFFFFF, [0]
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF; x ^= x >> 17; x ^= (x << 5) & 0xFFFFFFFF
        u.append(x & 0xFF)
    return u


u = universe(seed, img["nslot"])
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    if img["mode"] == "tx":
        # universe bytes {nh, nl} and up, 256 a message (len 0 = 256): slots 1..256, 257..512 (dmx512_tx.pe header)
        load_u = list(u)
        if img["change"] is not None:
            load_u[img["change"]] ^= 0xFF
        msgs = []
        for k in range(1, img["nslot"] + 1, 256):
            part = load_u[k:k + 256]
            msgs += [k >> 8, k & 0xFF, len(part) & 0xFF] + part
        chip.fifo_write(msgs)
        time.sleep(0.05)
        say("LOADED %d bytes of messages, HOLD left %d, change %s" % (len(msgs), chip.data_read(0x05)[0], img["change"]))
    chip.p.spi_slave(True)          # PADS bit 18: P0 and P1 on S0 and S1
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %s %d words, seed %08x, nslot %d" % (sys.argv[2], img["mode"], len(c0["words"]), seed, img["nslot"]))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    if img["mode"] == "rx":
        # hart 0 answers 'kh kl len' with channels k..k+len-1 (len 0 = 256): read while the harts still run
        got = []
        try:
            for k in (0, 1):
                chip.fifo_write([k, 1, 0])
                got += chip.fifo_read(256)
        except Exception as e:
            say("CHAN fail %s: %s" % (type(e).__name__, e))
        if len(got) == 512:
            bad = [i + 1 for i in range(512) if got[i] != u[i + 1]]
            say("CHAN 1:%s" % hexs(got))
            say("CHBAD %d first %d" % (len(bad), bad[0] if bad else -1))
    chip.stop()
    say("DATA 00:%s" % hexs(chip.data_read(0x00, 32)))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
