# ZCU104 보드 쪽: images_hdq.json 의 HDQ device 칩 프로그램(hdq_device.pe 또는 결함 사본, 코어 0 hart 0)에 128 개 레지스터(시드)를 넣고 PADS bit 18 을 켠 뒤 READY 를 남기고, 끝에 레지스터·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B hdq_board.py <images.json> <key> <seconds> [seed=<hex>]
# Lines: READY .. regs <hex>, HDQ_REGS 00:<128 bytes hex>, STATUS, LATE, END. No verdict.
# Register k (data memory byte k, hdq_device.pe) = the low byte of the k-th new xorshift32 value of the seed.
# The host link has bytes 0 to 31 of the data memory at 0x00 and bytes 32 to 127 at 0xA0 (test/test_hdq.py start_device).
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "4d0a0000"), 16)
regs, x = [], seed
for _ in range(128):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    regs.append(x & 0xFF)
c0 = img["core0"]
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % v for v in b)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.load(c0["words"], c0["hart1"], {0x00: regs[:32], 0xA0: regs[32:]}, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P0 on S0
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, seed %08x regs %s" % (sys.argv[2], len(c0["words"]), seed, hexs(regs)))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("HDQ_REGS 00:%s" % hexs(chip.data_read(0x00, 32) + chip.data_read(0xA0, 96)))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
