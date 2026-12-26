# ZCU104 보드 쪽: 칩을 SPI 제어기(프로그램 또는 Protocol Block)로 돌려 자기 번호가 든 시드 전송을 보내고, 돌아온 답의 바이트를 G474 가 내는 정해진 답과 비교해 세는 스크립트(판정 없음)
# usage (board, from the folder of pe_demo.py and pehost/, Python 3.6):
#   python3 -B spic_board.py <images.json> <key> <seconds> [seed=<hex>] [n=<bytes 2..30>] [xfers=<n>] [gap_ms=<ms>] [start_s=<s>]
# The image entry: {"kind": "fw" | "pb", "core0": {"words", "hart1", "harts", "data": {...}}, ...}.
# Transfer k (k = 0, 1, ...): n bytes, byte 0 = k & 0xFF, bytes 1..n-1 = low bytes of xorshift32 of (seed + (k & 0xFF)), as
# g474_spic_unit.c checks them. fw: one host FIFO command FLAGS 0x00, LEN n, the bytes; the n bytes of the answer come back.
# pb: harts stopped, count at 0x03 and the bytes at 0xA0, soft reset, run until hart 0 halts (0.5 s limit); the answer is at 0xC0.
# The answer is the same in every transfer: the low bytes of xorshift32 of (seed ^ 0xA5A5A5A5).
# gap_ms (default 20) between transfers: the G474 restarts its receiver while the clock rests, because there is no select line.
# start_s: a wait before the first transfer, so that the G474 listens. PADS bit 18 is on after the load: P0 drives S0 (data),
# P1 drives S1 (clock); P2 reads S2 (the answer); P3, the select of the program, drives nothing.
import json, os, sys, time
from pe_demo import open_chip
from pehost.chip import HostTimeout

key = sys.argv[2]
img = json.load(open(sys.argv[1]))[key]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "71c3a0f5"), 16)
n = int(opt.get("n", "16"))
n_main = int(opt.get("xfers", "400"))
gap = float(opt.get("gap_ms", "20")) / 1000.0
start = float(opt.get("start_s", "0"))
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
t0 = time.time()


def out(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def stop_now():
    return os.path.exists(end) or time.time() - t0 > limit


def miso_block():
    x, b = (seed ^ 0xA5A5A5A5) & 0xFFFFFFFF or 1, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        b.append(x & 0xFF)
    return b


def frame(k):
    x, b = (seed + (k & 0xFF)) & 0xFFFFFFFF or 1, [k & 0xFF]
    for _ in range(n - 1):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        b.append(x & 0xFF)
    return b


for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
chip = open_chip()
c = {"xfers": 0, "timeout": 0, "not_halted": 0, "miso_bad": 0, "miso_xfer_bad": 0, "first_bad": "-"}
want = miso_block()
try:
    if not 2 <= n <= 30:
        raise ValueError("n is 2 to 30")
    pb = img["kind"] == "pb"
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0 = img["core0"]
    data = dict((int(k), v) for k, v in c0.get("data", {}).items()) or None
    if pb:
        chip.xfer([0x46, 0])
        chip.load(c0["words"], c0.get("hart1", 0), data, 0)
    else:
        chip.load(c0["words"], c0.get("hart1", 0), data, c0.get("harts", 1))
    # PADS bit 18: P0 -> S0 (MOSI, PA9 = USART1 RX after SWAP), P1 -> S1 (SCK, PA8 = USART1_CK)
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    out("SPIC_BOARD_READY %s %d words kind %s mode %d seed %08x n %d xfers %d gap_ms %.0f" % (key, len(c0["words"]), img["kind"],
        img["mode"], seed, n, n_main, gap * 1000))
    late = [0, 0]
    time.sleep(start)
    for k in range(n_main):
        if stop_now():
            break
        d = frame(k)
        if pb:
            chip.stop()
            chip.data_write(0x03, [n])
            chip.data_write(0xA0, d)
            chip.soft_reset()
            chip.run(c0.get("harts", 1))
            t = time.time()
            while not chip.status_raw(1)[0] & 0x40:
                if time.time() - t > 0.5:
                    c["not_halted"] += 1
                    break
            lt = chip.late(0)
            late = [late[0] | lt[0], late[1] | lt[1]]
            rep = list(chip.data_read(0xC0, n))
        else:
            try:
                chip.fifo_write([0x00, n] + d, polls=20000)
                rep = chip.fifo_read(n, polls=20000)
            except HostTimeout:
                c["timeout"] += 1
                break
        c["xfers"] += 1
        bad = [j for j in range(n) if rep[j] != want[j]]
        if bad and c["first_bad"] == "-":
            c["first_bad"] = "%d:%d" % (k, bad[0])
        c["miso_bad"] += len(bad)
        c["miso_xfer_bad"] += int(bool(bad))
        time.sleep(gap)
    c["s"] = round(time.time() - t0, 1)
    st = chip.status()
    if not pb:
        late = list(chip.late(0))
    out("SPIC_BOARD_COUNTS %s %s" % (key, " ".join("%s=%s" % (k, c[k]) for k in sorted(c))))
    out("SPIC_BOARD_STATUS %s pc0 %d halted %d late_seen %d %d fifo %s" % (key, st.pc0, st.halted, late[0], late[1],
        "".join("%02x" % x for x in chip.fifo_drain()) or "-"))
    while not stop_now():
        time.sleep(0.2)
except Exception as e:
    out("SPIC_BOARD_ERROR %s %r counts %s" % (key, e, c))
finally:
    chip.p.spi_slave(False)
    chip.stop()
    out("SPIC_BOARD_END %s after %.1f s (%s)" % (key, time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
