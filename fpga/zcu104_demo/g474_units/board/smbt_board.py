# ZCU104 보드 쪽: 칩에 SMBus target(smbus_target_g474.pe)을 올리고 G474 I2C2 host 의 세션이 끝난 뒤 칩의 레지스터와 세기(쓴 수, PEC 거부, timeout)를 적는 스크립트
# usage (board, from the folder of pe_demo.py and pehost/, Python 3.6):
#   python3 -B smbt_board.py <images.json> <key> <seconds> [seed=<hex>] [rounds=<n>]
# seed and rounds are those the PC script gives `bsess` (g474_smbt_unit.c): the script computes the word registers (data memory
# 0xA0 + 2 cmd, low byte first) and byte registers (0xB0 + cmd) the session leaves, all others 0xEE as preset, and counts the
# registers that differ. The `bbad` control must change nothing. Counters of the chip (docs: 0x08 values written, 0x09 writes
# refused for a wrong PEC, 0x0A timeouts) are one byte each (they wrap at 256). Counts only (SMBT_BOARD lines).
import json, os, sys, time
from pe_demo import open_chip

key = sys.argv[2]
img = json.load(open(sys.argv[1]))[key]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "2c0ffee1"), 16)
rounds = int(opt.get("rounds", "100"))
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
t0 = time.time()


def out(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def stop_now():
    return os.path.exists(end) or time.time() - t0 > limit


def expected():
    x = seed & 0xFFFFFFFF or 1
    regs = [0xEE] * 48

    def nx(x):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        return x
    for k in range(rounds):
        x = nx(x)
        regs[2 * (k & 15)], regs[2 * (k & 15) + 1] = x & 0xFF, (x >> 8) & 0xFF
        x = nx(x)
        regs[0x20 + (k & 15)] = x & 0xFF
    return regs


for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0 = img["core0"]
    data = dict((int(k), v) for k, v in c0.get("data", {}).items()) or None
    chip.load(c0["words"], c0.get("hart1", 0), data, c0.get("harts", 1))
    # PADS bit 18 (pin preset 0): P0 <-> S0 (SCL, PA9), P1 <-> S1 (SDA, PA8)
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    out("SMBT_BOARD_READY %s %d words addr 0x%02x seed %08x rounds %d" % (key, len(c0["words"]), c0["data"]["0"][0], seed, rounds))
    while not stop_now():
        time.sleep(0.2)
    st = chip.status()
    lt = chip.late(0)
    chip.p.spi_slave(False)
    chip.stop()
    dm = list(chip.data_read(0x00, 16))
    regs = list(chip.data_read(0xA0, 48))
    exp = expected()
    diff = [i for i in range(48) if regs[i] != exp[i]]
    out("SMBT_BOARD_COUNTS %s c_wr=%d c_pec=%d c_to=%d reg_diff=%d first_diff=%s late0=%d late1=%d pc0=%d" % (key, dm[8], dm[9], dm[10],
        len(diff), ("0x%02x" % (0xA0 + diff[0])) if diff else "-", lt[0], lt[1], st.pc0))
    out("SMBT_BOARD_REGS %s A0:%s DM00:%s" % (key, "".join("%02x" % v for v in regs), "".join("%02x" % v for v in dm)))
except Exception as e:
    out("SMBT_BOARD_ERROR %s %r" % (key, e))
finally:
    chip.p.spi_slave(False)
    chip.stop()
    out("SMBT_BOARD_END %s after %.1f s (%s)" % (key, time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
