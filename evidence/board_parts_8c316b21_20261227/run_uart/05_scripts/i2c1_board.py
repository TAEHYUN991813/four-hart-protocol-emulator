# 칩이 보드의 I2C1 버스에서 EEPROM·TCA6416A·INA226 을 읽고(1초 안 되는 구간), 구간 앞뒤에 리눅스가 자기 드라이버로 같은 값을 읽어 원자료(JSON)로 남기는 보드 스크립트(판정은 judge_parts.py)
"""usage (root, from the folder of pe_demo.py): python3 -B i2c1_board.py <images.json> <raw out.jsonl> <windows per speed> <kHz> [kHz ...]
       python3 -B i2c1_board.py <images.json> release       after a broken run: a held bus freed, every pin off
The chip and Linux never use the bus at the same time: Linux reads, then the pins are switched on (preset 10), the chip
reads, the pins are switched off, Linux reads again. The interrupt count of the controller shows that Linux was silent."""
import hashlib
import json
import sys
import time
import i2c1_rules as R
from i2c1_linux import Linux
from pe_demo import open_chip

PRESET = 10
TICKS = {100: (120, 122), 400: (34, 20)}      # T_LOW, T_HIGH of i2c_master_gen.pe in ticks of 40 ns
OK, NACK = 0xA0, 0xA1
LIMIT = 0.8                                   # s: no new EEPROM read after this time in a window
MA_3V3 = 1100                                 # stop when the 3.3 V supply gives more than this twice in a row
QUIET = 12                                    # s before the first window in which Linux must not use the bus by itself


def say(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def hexs(b):
    return "".join("%02x" % x for x in b)


class Fail(Exception):
    pass


class Bus:
    """The only way to the chip's FIFO in this file: every transfer passes R.command first."""

    def __init__(self, chip):
        self.chip, self.start, self.sent = chip, None, []

    def xfer(self, a7, wr=(), nrd=0):
        cmd = R.command(a7, wr, nrd, self.start)
        self.chip.fifo_write(cmd, polls=300)
        got = self.chip.fifo_read(nrd + 1, polls=300)
        self.sent.append([a7, list(wr), nrd, got[-1]])
        return got[-1], got[:-1]

    def need(self, a7, wr=(), nrd=0):
        st, data = self.xfer(a7, wr, nrd)
        if st != OK:
            raise Fail("address 0x%02x answered status 0x%02x" % (a7, st))
        return data

    def switch(self, value=None):
        if value is not None:
            self.need(R.SWITCH, [value])
        v = self.need(R.SWITCH, (), 1)[0]
        if value is not None and v != value:
            raise Fail("switch reads 0x%02x after 0x%02x" % (v, value))
        return v


def lines(chip):
    """Levels of SCL and SDA at the FPGA's pins (bits 0 and 1 of the chip's uio inputs in preset 10)."""
    return chip.p.uio() & 3


def load(chip, words, khz):
    lo, hi = TICKS[khz]
    chip.load(words, 0, {0: [lo >> 8, lo & 255, hi >> 8, hi & 255, 0xFF, 0xFF]}, 1)


def restart(chip, words, khz):
    """Hard reset (every pin of the chip off) and the program loaded again. If a part still holds SDA (a read was cut in
    the middle), nine clocks free it first (UM10204 3.1.16). Returns the levels of the two lines after that."""
    for _ in range(3):
        chip.hard_reset(50)
        v = lines(chip)
        load(chip, words, khz)
        if v == 3:
            break
        chip.fifo_write([0x04])
        chip.fifo_read(1, polls=300)
    return v


def release(chip, words, khz):
    """The end of every window: both lines free, every pin of the chip off, then the wrapper's pins off."""
    v = restart(chip, words, khz)
    chip.hard_reset(50)
    chip.p.preset(0)
    return v


def window(chip, words, khz, linux):
    rec = {"khz": khz, "err": None, "ee": "", "linux": {}}
    before = rec["linux"]["before"] = {"ee": hexs(linux.eeprom()), "tca": linux.tca_in(), "absent": linux.absent(R.ABSENT)}
    before["mv"] = linux.ina_mv()              # last: the switch now stands on channel 3, not on the power devices
    chip.hard_reset(50)
    load(chip, words, khz)
    irq = linux.irqs()
    bus, t0 = Bus(chip), time.time()
    chip.p.preset(PRESET)
    try:
        idle = [lines(chip) for _ in range(100)]
        if idle != [3] * 100:
            raise Fail("bus not idle: %d of 100 samples" % sum(v != 3 for v in idle))
        v = bus.switch()
        if v & R.CH_POWER:
            raise Fail("switch at 0x%02x: channel 2 is open, nothing written" % v)
        bus.start = rec["sw0"] = v
        try:
            bus.switch(R.CH_EEPROM)
            ee = []
            for a7 in R.EEPROM:
                for off in (0, 128):
                    if time.time() - t0 > LIMIT:
                        raise Fail("window too long")
                    ee += bus.need(a7, [off], 128)
            rec["ee"] = hexs(ee)
            bus.switch(R.CH_INA)
            rec["ina"] = dict(("%02x" % r, hexs(bus.need(R.INA, [r], 2))) for r in R.INA_REGS)
            rec["tca"] = bus.need(R.TCA, [0], 2)
            rec["absent"] = bus.xfer(R.ABSENT)[0]
        except Exception as e:                 # the switch goes back to its start value also after an error
            rec["err"] = "%s: %s" % (type(e).__name__, e)
            restart(chip, words, khz)
        rec["sw1"] = bus.switch(bus.start)
    except Exception as e:
        rec["err"] = "%s%s: %s" % (rec["err"] + ", then " if rec["err"] else "", type(e).__name__, e)
    finally:
        rec["lines_end"] = release(chip, words, khz)
        rec["ms"] = round(1000 * (time.time() - t0), 1)
    rec["irq"] = [irq, linux.irqs()]
    rec["sent"] = bus.sent
    rec["linux"]["switch"] = linux.switch()    # a plain read, before any driver could move the switch
    if bus.start is not None and rec["linux"]["switch"] != bus.start:
        rec["repair"] = linux.set_switch(bus.start)
    after = rec["linux"]["after"] = {"mv": linux.ina_mv(), "ee": hexs(linux.eeprom()), "tca": linux.tca_in()}
    after["id"] = [linux.ina_reg(0xFE), linux.ina_reg(0xFF)]
    return rec


def main(argv):
    words = json.load(open(argv[1]))["i2c"]["core0"]["words"]
    if argv[2] == "release":
        chip = open_chip()
        chip.hard_reset(50)
        chip.p.preset(PRESET)
        v = release(chip, words, 100)
        chip.stop()
        say("RELEASED lines %d (3 = both high)" % v)
        return 0 if v == 3 else 1
    n, speeds = int(argv[3]), [int(k) for k in argv[4:]]
    linux = Linux()
    say("LINUX " + linux.describe())
    chip = open_chip()
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    bad = high = 0
    with open(argv[2], "w") as raw:
        try:
            quiet = [linux.irqs(), time.sleep(QUIET), linux.irqs()]
            if quiet[0] is None or quiet[0] != quiet[2]:
                say("STOP something on this Linux uses the I2C bus by itself: interrupts %s, then %s after %s s" % (quiet[0], quiet[2], QUIET))
                return 3
            for khz in speeds:
                for k in range(n):
                    ma = linux.currents()
                    say("CUR vccint_mA %d v3v3_mA %d" % tuple(ma))
                    high = high + 1 if ma[1] > MA_3V3 else 0
                    if high == 2:
                        say("STOP 3.3 V current above %d mA twice" % MA_3V3)
                        return 3
                    r = window(chip, words, khz, linux)
                    r["k"] = k
                    raw.write(json.dumps(r, sort_keys=True) + "\n"); raw.flush()
                    a = r["linux"]["after"]
                    diff = sum(x != y for x, y in zip(bytearray.fromhex(r["ee"]), bytearray.fromhex(a["ee"]))) if len(r["ee"]) == len(a["ee"]) else -1
                    say("WIN %d kHz %d: %s, switch %s, EEPROM %d bytes sha %s diff %d, INA %s Linux %d mV, TCA %s Linux %s, empty 0x%02x, irq %s, %.1f ms" % (
                        k, khz, r["err"] or "ok", r.get("sw0"), len(r["ee"]) // 2, hashlib.sha256(bytes(bytearray.fromhex(r["ee"]))).hexdigest()[:8], diff,
                        r.get("ina"), a["mv"], hexs(r.get("tca", [])), a["tca"], r.get("absent", 0), r["irq"], r["ms"]))
                    bad = bad + 1 if r["err"] else 0
                    if bad == 2 or r["lines_end"] != 3 or r["linux"]["switch"] != r.get("sw0", r["linux"]["switch"]):
                        say("STOP after window %d: %s" % (k, "two failed windows" if bad == 2 else "a line stayed low" if r["lines_end"] != 3 else "the switch was not back"))
                        return 3
                    time.sleep(0.2)
        finally:
            chip.hard_reset(50); chip.p.preset(0); chip.stop()
    say("END all windows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
