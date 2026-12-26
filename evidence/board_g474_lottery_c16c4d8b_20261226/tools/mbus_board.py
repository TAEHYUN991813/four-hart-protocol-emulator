# ZCU104 보드 쪽: images_mbus.json 의 M-Bus slave 칩 프로그램(mbus.pe 또는 결함 사본, 코어 0 hart 0)에 주소·CI·user data(시드에서 만든 변수 data 구조)를 넣고 PADS bit 18 을 켠 뒤 READY 를 남기고, 끝에 data memory·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B mbus_board.py <images.json> <key> <seconds> [seed=<hex>] [addr=<0..250>] [nrec=<n>]
# Lines: READY <key> .. addr .. n .. payload <hex>, DATA 00:<MB_ADDR MB_CI MB_N>, DATA a0:<user data>, STATUS, LATE, END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed, addr, nrec = int(opt.get("seed", "6d627573"), 16), int(opt.get("addr", "42"), 0), int(opt.get("nrec", "8"))


def xs(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def payload(seed, nrec):
    """Variable data structure (M-Bus documentation 6.3 and 8.2): header = identification number (8 BCD digits, low first),
    manufacturer JSA (0x2A61, low byte first), version, medium 07 (water), access number, status 0, signature 0; then nrec
    records DIF 04 (32-bit integer) VIF 13 (volume, 1e-3 m3) with a 31-bit value, low byte first."""
    x = xs(seed)
    idn = x % 100000000
    d = [((idn // 10 ** (2 * k + 1)) % 10) << 4 | (idn // 10 ** (2 * k)) % 10 for k in range(4)]
    x = xs(x)
    d += [0x61, 0x2A, x & 0xFF, 0x07, (x >> 8) & 0xFF, 0, 0, 0]
    for _ in range(nrec):
        x = xs(x)
        v = x & 0x7FFFFFFF
        d += [0x04, 0x13] + [(v >> (8 * k)) & 0xFF for k in range(4)]
    return d


pay = payload(seed, nrec)
c0 = img["core0"]
data = {0x00: [addr, 0x72, len(pay)], 0xA0: pay}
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
    say("READY %s %d words, addr %d n %d seed %08x payload %s" % (sys.argv[2], len(c0["words"]), addr, len(pay), seed, hexs(pay)))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("DATA 00:%s" % hexs(chip.data_read(0x00, 3)))
    say("DATA a0:%s" % hexs(chip.data_read(0xA0, len(pay))))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
