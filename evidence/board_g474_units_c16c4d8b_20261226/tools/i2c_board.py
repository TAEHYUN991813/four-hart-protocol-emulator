# ZCU104 보드 쪽: 칩에 I2C 제어기(i2c_master.pe) 또는 SMBus 호스트(smbus_host.pe)를 올리고 G474 I2C2 대상에 시드 전송을 보내 응답을 세는 스크립트(표 3a, 3b)
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py and pehost/, Python 3.6):
#   python3 -B i2c_board.py <images.json> <key> <seconds> [seed=<hex>] [n=<transfers or rounds>] [probe_s=<s>] [ctl_pec=1]
# The image entry: {"proto": "i2c" | "smb", "addr": 66, "core0": {"words": [...], "hart1": n, "harts": m, "data": {"addr": [bytes]}}}.
# Streams (xorshift32, the same as g474_i2c_unit.c): W = seed (bytes the chip writes), R = seed ^ 0xA5A5A5A5 (bytes the G474 sends),
# lengths and directions from seed ^ 0x3C3C3C3C. First a probe (address ACK wanted, up to probe_s seconds; not compared by the G474).
# It prints counts only (I2C_BOARD ... lines), no verdict. PADS bit 18 is switched on after the load and off before the chip stops.
import json, os, sys, time
from pe_demo import open_chip
from pehost.chip import HostTimeout

key = sys.argv[2]
img = json.load(open(sys.argv[1]))[key]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
seed = int(opt.get("seed", "1"), 16)
n_main = int(opt.get("n", "200"))
probe_s = float(opt.get("probe_s", "20"))
ctl_pec = opt.get("ctl_pec", "0") == "1"
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
t0 = time.time()


def out(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def stop_now():
    return os.path.exists(end) or time.time() - t0 > limit


class Xs(object):
    def __init__(self, s):
        self.x = s & 0xFFFFFFFF or 1

    def next(self):
        x = self.x
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.x = x
        return x


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def i2c_write(chip, addr, data):
    """i2c_master.pe reads the data bytes only after an address ACK, so they go after it: 0xEE comes at once on a NACK."""
    chip.fifo_write([addr << 1, len(data)])
    try:
        return chip.fifo_read(1, polls=300)[0]         # 0xEE on an address NACK; nothing while the chip waits for the data (at least 300 x 200 clocks = 1.2 ms)
    except HostTimeout:
        pass
    chip.fifo_write(data, polls=20000)
    return chip.fifo_read(1, polls=20000)[0]


def i2c_read(chip, addr, n):
    chip.fifo_write([(addr << 1) | 1, n])
    r = chip.fifo_read(1, polls=20000)[0]
    if r != 0xA0:
        return r, []
    return r, chip.fifo_read(n, polls=20000)


def smb_cmd(chip, cmd, addr, wdata, rl):
    chip.fifo_write([cmd, addr, len(wdata), rl] + list(wdata), polls=20000)
    r = chip.fifo_read(rl + 1, polls=20000)
    return r[:-1], r[-1]


for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
chip = open_chip()
c = {}
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0 = img["core0"]
    data = dict((int(k), v) for k, v in c0.get("data", {}).items()) or None
    chip.load(c0["words"], c0.get("hart1", 0), data, c0.get("harts", 1))
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"])))
    out("I2C_BOARD_READY %s %d words proto %s addr 0x%02x seed %08x n %d" % (key, len(c0["words"]), img["proto"], img["addr"], seed, n_main))
    addr, smb = img["addr"], img["proto"] == "smb"
    W, R, L = Xs(seed), Xs(seed ^ 0xA5A5A5A5), Xs(seed ^ 0x3C3C3C3C)
    for k in ("probes", "probe_ack", "ack", "nack", "other", "timeout", "w_msgs", "r_msgs", "w_bytes", "r_bytes", "r_bad",
              "st_a0", "st_a1", "st_a2", "st_a6", "st_a7", "st_other", "wb", "rb", "bw", "ctl"):
        c[k] = 0
    c["first_bad"] = "-"
    # probe: wait until the G474 serves (its PE is 0 until iserve, so the address is NACKed before)
    tp = time.time()
    while time.time() - tp < probe_s and not stop_now():
        c["probes"] += 1
        try:
            if smb:
                _, st = smb_cmd(chip, 0x81, addr, [0x10, 0x00], 0)
                ok = st == 0xA0
            else:
                ok = i2c_write(chip, addr, [0x00]) == 0xA0
        except HostTimeout:
            c["timeout"] += 1
            break
        if ok:
            c["probe_ack"] = 1
            break
        time.sleep(0.05)
    out("I2C_BOARD probe %s after %d tries, %.1f s" % ("ACK" if c["probe_ack"] else "none", c["probes"], time.time() - tp))
    tm = time.time()
    for i in range(n_main):
        if stop_now():
            break
        try:
            if not smb:
                v = L.next()
                n, rd = 1 + v % 16, (v >> 8) & 1
                if rd:
                    c["r_msgs"] += 1
                    r, got = i2c_read(chip, addr, n)
                    if r == 0xA0:
                        c["ack"] += 1
                        for b in got:
                            e = R.next() & 0xFF
                            c["r_bytes"] += 1
                            if b != e:
                                if c["first_bad"] == "-":
                                    c["first_bad"] = c["r_bytes"] - 1
                                c["r_bad"] += 1
                    else:
                        c["nack" if r == 0xEE else "other"] += 1
                else:
                    c["w_msgs"] += 1
                    d = [W.next() & 0xFF for _ in range(n)]
                    r = i2c_write(chip, addr, d)
                    c["w_bytes"] += n
                    c["ack" if r == 0xA0 else "nack" if r == 0xEE else "other"] += 1
            else:
                sts = []
                d = W.next() & 0xFF                                          # Write Byte, PEC by the chip
                sts.append(smb_cmd(chip, 0x81, addr, [0x10, d], 0)[1]); c["wb"] += 1
                got, st = smb_cmd(chip, 0x81, addr, [0x20], 1)                # Read Byte, PEC checked by the chip
                sts.append(st); c["rb"] += 1
                if st == 0xA0 or st == 0xA7:
                    e = R.next() & 0xFF
                    c["r_bytes"] += 1
                    if got[0] != e:
                        if c["first_bad"] == "-":
                            c["first_bad"] = c["r_bytes"] - 1
                        c["r_bad"] += 1
                nb = 1 + L.next() % 16                                        # Block Write, PEC by the chip
                blk = [W.next() & 0xFF for _ in range(nb)]
                sts.append(smb_cmd(chip, 0x81, addr, [0x30, nb] + blk, 0)[1]); c["bw"] += 1
                for st in sts:
                    k = {0xA0: "st_a0", 0xA1: "st_a1", 0xA2: "st_a2", 0xA6: "st_a6", 0xA7: "st_a7"}.get(st, "st_other")
                    c[k] += 1
        except HostTimeout as e:
            c["timeout"] += 1
            out("I2C_BOARD timeout at %d: %s" % (i, e))
            break
    if smb and ctl_pec and not stop_now():
        # control: the PEC given by the host as a data byte (command without the PEC bit), one bit wrong
        d = W.next() & 0xFF
        try:
            _, st = smb_cmd(chip, 0x01, addr, [0x10, d, crc8([addr << 1, 0x10, d]) ^ 0x01], 0)
            c["ctl"] = st
        except HostTimeout:
            c["timeout"] += 1
    c["s"] = round(time.time() - tm, 1)
    st = chip.status()
    out("I2C_BOARD_COUNTS %s %s" % (key, " ".join("%s=%s" % (k, c[k]) for k in sorted(c))))
    out("I2C_BOARD_STATUS %s pc0 %d late0 %d late1 %d halted %d" % (key, st.pc0, st.late0, st.late1, st.halted))
    while not stop_now():
        time.sleep(0.2)
except Exception as e:
    out("I2C_BOARD_ERROR %s %r counts %s" % (key, e, c))
finally:
    chip.p.spi_slave(False)
    chip.stop()
    out("I2C_BOARD_END %s after %.1f s (%s)" % (key, time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
