# ZCU104 보드 쪽: 칩에 ISO 7816-3 T=0 카드(iso7816_card.pe 또는 결함 사본)를 ATR 과 시드 파일로 올리고, G474 단말이 끝낸 뒤 카드의 오류 계수와 파일을 찍는 스크립트(표 4b)
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py and pehost/, Python 3.6):
#   python3 -B card_board.py <images.json> <key> <seconds> [seed=<hex>]
# The image entry: {"core0": {"words": [...], "hart1": n, "harts": 3, "data": {"addr": [bytes]}}} (MODE 0, ATRN, ATR at 0xE0).
# The 16-byte file at 0xA0 is the first 16 bytes of xorshift32(seed) (the same as pc/card_pc.py and the simulation).
# The card needs no host while it runs: this script only watches. It prints counts only (CARD_BOARD ... lines), no verdict.
# PADS bit 18 is switched on after the load and off before the chip stops.
import json, os, sys, time
from pe_demo import open_chip

C_PERR, FILE, BUF, ATRB = 0x03, 0xA0, 0xC0, 0xE0
key = sys.argv[2]
img = json.load(open(sys.argv[1]))[key]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "29"), 16)
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
t0 = time.time()


def out(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def xs_bytes(s, n):
    """xorshift32 (x ^= x << 13; x ^= x >> 17; x ^= x << 5), the low byte of each new x."""
    x, r = s & 0xFFFFFFFF or 1, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        r.append(x & 0xFF)
    return r


def hx(b):
    return "".join("%02x" % v for v in b) or "-"


for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
file0 = xs_bytes(seed, 16)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0 = img["core0"]
    data = {int(a): list(v) for a, v in c0["data"].items()}
    data[FILE] = file0
    data[C_PERR] = [0, 0, 0]
    chip.load(c0["words"], c0["hart1"], data, c0["harts"], 0)
    back = {a: list(chip.data_read(a, len(v))) for a, v in data.items()}
    sett_ok = all(back[a] == v for a, v in data.items())
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    out("CARD_BOARD_READY %s words=%d seed=%x settings %s atr=%s file=%s" % (
        key, len(c0["words"]), seed, "ok" if sett_ok else "DIFFER", hx(data[ATRB]), hx(file0)))
    last = None
    while time.time() - t0 < limit and not os.path.exists(end):
        cnt = list(chip.data_read(C_PERR, 3))
        if cnt != last:                            # the card's counters as they change (perr, rep, fail)
            out("CARD_BOARD_CNT perr=%d rep=%d fail=%d" % tuple(cnt))
            last = cnt
        time.sleep(0.5)
finally:
    try:
        cnt = list(chip.data_read(C_PERR, 3))
        out("CARD_BOARD_END_CNT perr=%d rep=%d fail=%d" % tuple(cnt))
        out("CARD_BOARD_FILE now=%s seeded=%s" % (hx(chip.data_read(FILE, 16)), hx(file0)))
        out("CARD_BOARD_BUF %s" % hx(chip.data_read(BUF, 16)))
        out("CARD_BOARD_LATE core0=%d%d" % chip.late(0))
    finally:
        chip.p.spi_slave(False)
        chip.stop()
        out("CARD_BOARD_END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit or error"))
