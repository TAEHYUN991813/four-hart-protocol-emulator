# ZCU104 보드 쪽: images_spi.json 의 SPI device 칩 프로그램을 코어 0 hart 0 에 적재하고 레지스터(데이터 메모리·frame buffer)와 모드 바이트를 쓴 뒤 PADS bit 18 을 켜고 READY 를 남기고, 끝에 128 레지스터·FIFO·STATUS·late 를 적고 칩을 멈추는 스크립트
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B spi_board.py <images.json> <key> <seconds> [seed=<hex>]
# seed: the registers are made from it (the layout of make_images_spi.py); without it they are those of the image, whose seed is 5a17c0de
# Lines: READY, WATCH 00:<128 registers hex>, FIFO <framing codes 0xE0 + k, hex>, STATUS, LATE (harts 0 to 3), END. No verdict.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
c0 = img["core0"]
data = dict((int(a, 0), v) for a, v in c0["data"].items())


def bytes16(x):
    r = []
    for _ in range(16):
        x ^= (x << 13) & 0xFFFFFFFF; x ^= x >> 17; x ^= (x << 5) & 0xFFFFFFFF
        r.append(x & 0xFF)
    return r


def crc(b, nbits, poly):
    c, top = 0, 1 << (nbits - 1)
    for v in b:
        for i in range(7, -1, -1):
            fb = bool(c & top) ^ ((v >> i) & 1)
            c = ((c << 1) & ((1 << nbits) - 1)) ^ (poly if fb else 0)
    return [c] if nbits == 8 else [c >> 8, c & 0xFF]


def registers(seed):
    regs = [0xEE] * 128
    a, b, c = bytes16(seed), bytes16(seed + 1), bytes16(seed + 2)
    regs[0x00:0x11] = a + crc([0] + a, 8, 0x07)
    regs[0x11:0x23] = b + crc([0] + b, 16, 0x8005)
    regs[0x23:0x34] = c + [crc([0] + c, 8, 0x07)[0] ^ 1]
    return regs


assert registers(img["seed"]) == list(data[0]) + list(img["frame"]), "registers() and make_images_spi.py differ"
for a in sys.argv[4:]:
    if a.startswith("seed="):
        r = registers(int(a[5:], 16)); data[0], img["frame"] = r[:32], r[32:]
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
    chip.load(c0["words"], c0["hart1"], data, 0, 0)          # loaded, data memory written, not running
    chip.frame_write(0, img["frame"])                        # registers 0x20-0x7F (soft reset keeps the frame buffer)
    back = list(chip.data_read(0, 32)) + list(chip.frame_read(0, 96))
    chip.run(c0["harts"])
    chip.p.spi_slave(True)                                   # PADS bit 18: S2 -> P2 (SCK), S3 -> P3 (CS), P0 MOSI in, P1 MISO out
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, level %02x, registers read back %s" % (sys.argv[2], len(c0["words"]), data.get(255, [0])[0],
        "same" if back == list(data[0]) + list(img["frame"]) else "DIFFER " + hexs(back)))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()                                              # the data memory is read with the harts stopped
    regs = list(chip.data_read(0, 32)) + list(chip.frame_read(0, 96))
    say("WATCH 00:%s" % hexs(regs))
    say("FIFO %s" % (hexs(chip.fifo_drain()) or "-"))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d %d %d" % (chip.late(0) + chip.late(1)))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
