# ZCU104 보드 쪽: 칩 Protocol Block SPI 장치(su_spi_slave_g474.pe)를 CS 프레임마다 다시 무장해 G474 SPI1 마스터의 sread/swrite 가 레지스터 장치와 대화하는 것처럼 보이게 하고, 받은 MOSI byte 를 세는 스크립트
# usage (board, from the folder of pe_demo.py and pehost/, Python 3.6):
#   python3 -B spidpb_board.py <images.json> <key> <seconds> [seed=<hex>] [rounds=<n>] [ctl_crc=<round, -1 none>]
# The image entry: {"core0": {"words", "hart1", "harts", "data": {"0": [CLKC, 0, 0, 18]}}, "mode", "early"}.
# Schedule (the PC script spidpb_pc.py sends the same): round k = frame 2k `sread 00 16 <seed + 2k>`, frame 2k + 1
# `swrite 40 16 <seed + 2k + 1>`. Before a read frame the MISO bytes at 0xA0 are [0x00] + 16 xorshift32 bytes + CRC8 of
# [0x00] + data (CRC bit 0 turned in round ctl_crc); before a write frame 18 zeros. The hart halts after 18 MOSI bytes; the
# script reads them from 0xC0 and arms the next frame. Counts only (SPIDPB_BOARD lines). PADS bit 18 on after the first load.
import json, os, sys, time
from pe_demo import open_chip

key = sys.argv[2]
img = json.load(open(sys.argv[1]))[key]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "6b1d0e55"), 16)
rounds = int(opt.get("rounds", "50"))
ctl_crc = int(opt.get("ctl_crc", "-1"))
N = 16
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
t0 = time.time()


def out(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def stop_now():
    return os.path.exists(end) or time.time() - t0 > limit


def xs_bytes(s, k):
    x, b = s & 0xFFFFFFFF or 1, []
    for _ in range(k):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        b.append(x & 0xFF)
    return b


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def frame_miso(f):
    if f % 2:
        return [0] * (N + 2)
    d = xs_bytes(seed + f, N)
    return [0x00] + d + [crc8([0x00] + d) ^ (1 if f // 2 == ctl_crc else 0)]


def arm(chip, f):
    chip.stop()
    chip.data_write(0x03, [N + 2])
    chip.data_write(0xA0, frame_miso(f))
    chip.soft_reset()
    chip.run(img["core0"].get("harts", 1))


for fl in (ready, end):
    if os.path.exists(fl):
        os.remove(fl)
chip = open_chip()
c = {}
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0 = img["core0"]
    data = dict((int(k), v) for k, v in c0.get("data", {}).items()) or None
    chip.xfer([0x46, 0])
    chip.load(c0["words"], c0.get("hart1", 0), data, 0)
    arm(chip, 0)
    # PADS bit 18: S2 -> P2 (SCK), S3 -> P3 (CS), P0 MOSI in, P1 MISO out
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    out("SPIDPB_BOARD_READY %s %d words clkc %02x seed %08x rounds %d ctl_crc %d" % (key, len(c0["words"]), c0["data"]["0"][0], seed,
        rounds, ctl_crc))
    for k in ("frames", "reads", "writes", "cmd_bad", "w_bad", "w_crc_bad", "late"):
        c[k] = 0
    c["first_bad"] = "-"
    f = 0
    while f < 2 * rounds and not stop_now():
        if not chip.status_raw(1)[0] & 0x40:
            time.sleep(0.001)
            continue
        got = list(chip.data_read(0xC0, N + 2))
        lt = chip.late(0)
        c["late"] += lt[0] | lt[1]
        c["frames"] += 1
        if f % 2 == 0:
            c["reads"] += 1
            c["cmd_bad"] += int(got[0] != 0x80)
        else:
            c["writes"] += 1
            d = xs_bytes(seed + f, N)
            want = [0x40] + d + [crc8([0x40] + d)]
            for j in range(N + 1):
                if got[j] != want[j]:
                    if c["first_bad"] == "-":
                        c["first_bad"] = "f%d:%d" % (f, j)
                    c["w_bad"] += 1
            c["w_crc_bad"] += int(got[N + 1] != want[N + 1])
        f += 1
        if f < 2 * rounds:
            arm(chip, f)
    c["s"] = round(time.time() - t0, 1)
    st = chip.status()
    out("SPIDPB_BOARD_COUNTS %s %s" % (key, " ".join("%s=%s" % (k, c[k]) for k in sorted(c))))
    out("SPIDPB_BOARD_STATUS %s pc0 %d halted %d" % (key, st.pc0, st.halted))
    while not stop_now():
        time.sleep(0.2)
except Exception as e:
    out("SPIDPB_BOARD_ERROR %s %r counts %s" % (key, e, c))
finally:
    chip.p.spi_slave(False)
    chip.stop()
    out("SPIDPB_BOARD_END %s after %.1f s (%s)" % (key, time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
