# ZCU104 보드 쪽: images_psx.json 의 PlayStation 패드 칩 프로그램(핀만 바꾼 psx_pad_g474.pe 또는 결함 사본, 코어 0 hart 0)에 ID·스위치·아날로그 값(시드)을 넣고 PADS bit 18 을 켠 뒤 READY 를 남기고, 끝에 host 명령 4D 로 마지막 MOT byte 와 답한 access 수를 묻고 칩을 멈추는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B psx_board.py <images.json> <key> <seconds> [seed=<hex>] [id=<hex>]
# Lines: READY .. data <hex>, PSX_MOT <4D answer: A0 MOT0 MOT1 NACC>, DATA 00:<0x00..0x0A>, STATUS, LATE, END. No verdict.
# Data memory (psx_pad.pe): 0 = ID, 1..6 = the low byte of six successive xorshift32 values of the seed (switches low, high, adc0..3).
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed, pid = int(opt.get("seed", "95c00000"), 16), int(opt.get("id", "73"), 16)
vals, x = [], seed
for _ in range(6):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    vals.append(x & 0xFF)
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
    chip.load(c0["words"], c0["hart1"], {0x00: [pid] + vals}, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P1 (DAT) driven by the chip; P0 (CMD), P2 (/SEL), P3 (CLK) read
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, seed %08x data %s" % (sys.argv[2], len(c0["words"]), seed, hexs([pid] + vals)))
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    try:
        chip.fifo_write([0x4D])
        say("PSX_MOT %s" % hexs(chip.fifo_read(4)))
    except Exception as e:
        say("PSX_MOT fail %s" % type(e).__name__)
    chip.p.spi_slave(False)
    chip.stop()
    say("DATA 00:%s" % hexs(chip.data_read(0x00, 11)))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
