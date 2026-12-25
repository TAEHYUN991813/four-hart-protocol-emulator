# I2C target 펌웨어 다섯 개(i2c_target, eeprom24, eeprom256, edid, qsfp)가 바이트를 보내는 도중이나 ACK/NACK clock 에 온 START·STOP 을 보는지 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""START and STOP while the target sends, group A: firmware/i2c_target.pe, eeprom24.pe,
eeprom256.pe, edid.pe and qsfp.pe (commit ce200d23 carried the fix of i2c_target_gen.pe
over to them; its own reproduction is test_i2c_midread.py of the i2c_midread_start gate).

UM10204 Rev. 7.0, 3.1.10 note 4: a device resets its bus logic on a START or repeated
START, also when it is not placed according to the format. A START needs SDA to fall while
SCL is high, so it can only be made in a clock in which the target sends a 1 (or has let go
of SDA for the host's ACK); the byte cut short here has its top four bits 1 (BYTES), so the
abort in the fourth clock finds SDA released. For each device, five cases, each from a soft
reset with the memory loaded again and the pointer set by a write:
  1  S, address + R, 3 data bits, a repeated START in the 4th clock, address + R, 2 bytes
  2  the same with STOP in the 4th clock, then S, address + R, 2 bytes
  3  all 8 bits, the host ACKs and makes a STOP in that clock, then S, address + R, 2 bytes
  4  all 8 bits, the host NACKs and makes a START in that clock, address + R, 2 bytes
  5  a normal read of 3 bytes (NACK, STOP)
The bytes expected after the new address follow each firmware's pointer rule (EXPECT, one
comment per device). test_i2c_midsend_a_qsfp_intl checks the one place where the fix skips
work: qsfp.pe leaves out `upd` (IntL and byte 2) after a repeated START in the NACK clock.

Every case runs under a 5 ms bound and is logged ('I2C midsend ...' lines) before the test
fails on any of them. MIDSEND_FW_DIR selects the folder of the five firmware files (the
negative control points it at the copies from before the fix).
Run from a private run directory: make COCOTB_TEST_MODULES=test_i2c_midsend_a
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, SimTimeoutError, Timer, with_timeout
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_eeprom24 import preload  # noqa: E402
from test_i2c import CTL_SHAPE, SPEC, Bus, Controller, Monitor, gpi  # noqa: E402
from test_i2c_maps import Qsfp, edid_base, edid_ext, qsfp_map  # noqa: E402

FW_DIR = os.environ.get("MIDSEND_FW_DIR", os.path.join(HERE, "..", "firmware"))
SCL, SDA = 6, 7
MODSEL, INTL = 4, 5                             # qsfp.pe: ModSelL input, IntL open drain
HOLD = 300                                      # host SDA change after the SCL fall (ns)
QSFP_BUF = 20000                                # SFF-8636 Table 5-1 tBUF 20 us

PAT = [0xFF, 0xA6, 0x5C, 0x93]                  # the byte cut short, then what follows
# device: (7-bit address, offset of the byte cut short in cases 1 to 4, its value)
BYTES = {
    "i2c_target": (0x42, 0x00, 0xFF),           # register 0, written over I2C (PAT)
    "eeprom24": (0x50, 0x40, 0xFF),             # array byte 40h, loaded before the run (PAT)
    "eeprom256": (0x50, 0x0040, 0xFF),          # window byte 40h, loaded before the run (PAT)
    "edid": (0x50, 0x4B, 0xFD),                 # a real EDID byte: tag FDh of the range limits
                                                # descriptor (A2 3.10.3.3) at 48h-59h, then 00h 3Bh 3Dh
    "qsfp": (0x50, 0xE0, 0xFF),                 # vendor specific byte 224 (outside CC_EXT), PAT
}

# Expected bytes after the new address, cases 1 to 4 (2 bytes each), case 5 (3 bytes).
EXPECT = {
    # i2c_target.pe: rsel loads reg[ptr] at the address ACK and after every sent byte; the
    # pointer goes up (addi r2, 1) only after txbyte returns, i.e. once 8 bits are out. A
    # byte cut inside txbyte (cases 1, 2) does not count: the next read starts at it again.
    # In cases 3 and 4 the 8 bits were sent, so the pointer is at register 1. Registers wrap
    # mod 4.
    "i2c_target": [[0xFF, 0xA6], [0xFF, 0xA6], [0xA6, 0x5C], [0xA6, 0x5C], [0xFF, 0xA6, 0x5C]],
    # eeprom24.pe (DS20001709M 8.3): rb loads [ptr] and increments when the byte is put up,
    # after the address ACK and after each host ACK has been followed by an SCL fall. So the
    # cut byte counts as read (cases 1, 2: ptr = 41h); in case 3 the STOP comes before that
    # SCL fall, so 41h is not loaded and the pointer stays 41h; case 4: 41h.
    "eeprom24": [[0xA6, 0x5C], [0xA6, 0x5C], [0xA6, 0x5C], [0xA6, 0x5C], [0xFF, 0xA6, 0x5C]],
    # eeprom256.pe (DS20001203W 8.3): rb fetches [ptr] and increments while SCL is high in the
    # ACK clock before the byte (the address ACK and every host ACK), then watches for a STOP.
    # Cases 1, 2: 41h. Case 3: the host's ACK fetched 41h before the STOP, so 41h counts as
    # read and the next read starts at 42h. Case 4 (NACK, no fetch): 41h.
    "eeprom256": [[0xA6, 0x5C], [0xA6, 0x5C], [0x5C, 0x93], [0xA6, 0x5C], [0xFF, 0xA6, 0x5C]],
    # edid.pe (E-DDC 6.1 to 6.3): the read loop is the one of eeprom24.pe (load and increment
    # after the SCL fall), so cases 1 to 4 all continue at 4Ch: 00h, 3Bh.
    "edid": [[0x00, 0x3B], [0x00, 0x3B], [0x00, 0x3B], [0x00, 0x3B], [0xFD, 0x00, 0x3B]],
    # qsfp.pe (SFF-8636 5.3.1): rb fetches [ptr] and moves the counter (inside the page) while
    # SCL is high in the ACK clock, as eeprom256.pe. Cases 1, 2: E1h; case 3: E2h (E1h was
    # fetched at the host's ACK); case 4: E1h.
    "qsfp": [[0xA6, 0x5C], [0xA6, 0x5C], [0x5C, 0x93], [0xA6, 0x5C], [0xFF, 0xA6, 0x5C]],
}

CASES = [(1, "Sr after 3 bits", 3, "Sr"), (2, "P after 3 bits", 3, "P"),
         (3, "ACK then P in the ACK clock", 8, "P"), (4, "NACK then Sr in the NACK clock", 8, "Sr"),
         (5, "normal read", None, None)]


def fw_path(name):
    return os.path.join(FW_DIR, name + ".pe")


# ------------------------------------------------------------------ memories

def ee24_mem():
    rng = random.Random(2402)
    m = [rng.randrange(256) for _ in range(256)]
    m[0x40:0x44] = PAT
    return m


def ee256_win():
    rng = random.Random(256)
    w = [rng.randrange(256) for _ in range(128)]
    w[0x40:0x44] = PAT
    return w


def edid_mem():
    return list(edid_base() + edid_ext())


def qsfp_mem(patched=True):
    m = list(qsfp_map())
    if patched:
        m[0xE0:0xE4] = PAT
    return m


async def load_mem(b, name, qsfp_patched=True):
    """The device's memory before the run (it survives the soft reset, docs/eeprom24.md)."""
    if name == "eeprom24":
        await preload(b, ee24_mem())
    elif name == "eeprom256":
        await b.xfer([0x40, 0] + ee256_win())
    elif name == "edid":
        await preload(b, edid_mem())
    elif name == "qsfp":
        await preload(b, qsfp_mem(qsfp_patched))


def mem_byte(name, off):
    """The value the memory loaded for `name` holds at `off` (not for i2c_target)."""
    if name == "eeprom256":
        return ee256_win()[off & 0x7F]
    return {"eeprom24": ee24_mem, "edid": edid_mem, "qsfp": qsfp_mem}[name]()[off]


# ------------------------------------------------------------------ controller

class Mid(Controller):
    """The controller of test_i2c.py with a repeated START and a STOP that look at the line
    first (copied from test_i2c_midread.py): with SDA held low by the target neither can be
    put on the bus, and the clock is then a plain one (returns False)."""

    async def sr(self):
        await Timer(self.hold, unit="ns")
        self._sda(False)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.su_sta, unit="ns")
        if not self.bus.level(self.bus.sda):
            await Timer(self.high, unit="ns")
            self._scl(True)
            return False
        self._sda(True)
        await First(Timer(self.hd_sta, unit="ns"), FallingEdge(self.bus.line(self.bus.scl)))
        self._scl(True)
        return True

    async def p(self):
        await self.stop()
        return bool(self.bus.level(self.bus.sda))


def mid(bus, name):
    sp = SPEC["Fm"]
    low, high = CTL_SHAPE["Fm"]
    return Mid(bus, low_ns=low, high_ns=high, hold_ns=HOLD, su_sta=sp["su_sta"], hd_sta=sp["hd_sta"],
               su_sto=sp["su_sto"], buf=QSFP_BUF if name == "qsfp" else sp["buf"], name="host")


# ------------------------------------------------------------------ bench

async def boot(dut, name):
    """Bench, bus, monitor; load the firmware with the harts stopped (rearm runs it)."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    gpi(b, 0)                                   # skew N 0, A2..A0 = 000, no Rx LOS
    if name == "qsfp":
        b.drive(MODSEL, 0)                      # selected
    with open(fw_path(name), encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, 0])
    dut._log.info(f"I2C midsend {name}: firmware {fw_path(name)}, {len(words)} words")
    return b, bus, mon


async def rearm(b, bus, name, qsfp_patched=True):
    """Let go of the bus, stop, load the memory again, soft reset, run, let it start up."""
    for pin in (SCL, SDA):
        bus.pulls[pin].clear()
        b.drive(pin, None)
    await b.status()                            # keeps the late bits of the case before
    await b.xfer([0x01, 0])
    await load_mem(b, name, qsfp_patched)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    if name == "edid":
        await Timer(100, unit="us")             # two checksum loops, then HPD (46 us measured)
    elif name == "qsfp":
        await Timer(40, unit="us")              # CC_BASE, CC_EXT, clearing, upd
    else:
        await ClockCycles(b.dut.clk, 200)


async def prep(c, name):
    """Set the pointer to the byte of BYTES (i2c_target: write the registers first)."""
    addr, off, _ = BYTES[name]
    if name == "i2c_target":
        acks = await c.write(addr, [0x00] + PAT)
        if acks != [True] * 6:
            return f"register write acks {acks}"
    data = [off >> 8, off & 0xFF] if name == "eeprom256" else [off]
    acks = await c.write(addr, data)
    if acks != [True] * (len(data) + 1):
        return f"pointer write acks {acks}"
    return None


async def leave(c, addr, k, how):
    """S, address + R, k data bits, then `how` in the next clock: 'Sr', or 'P' and a new S.
    Returns (bits read, error)."""
    await c.start()
    if not await c.write_byte((addr << 1) | 1):
        return [], "first address NACK"
    bits = [await c._clock(1, arb=False) for _ in range(k)]
    if how == "Sr":
        if not await c.sr():
            return bits, "SDA low in the clock of the repeated START"
    else:
        if not await c.p():
            return bits, "SDA held low, no STOP"
        await c.start()
    return bits, None


async def new_read(c, addr, n):
    """Address + R after a START, then n bytes, NACK, STOP. Returns (ack, data)."""
    ack = await c.write_byte((addr << 1) | 1)
    if c.lost:
        return "lost", []
    if not ack:
        await c.stop()
        return "NACK", []
    data = [await c.read_byte(i < n - 1) for i in range(n)]
    await c.stop()
    return "ACK", data


async def case(b, bus, name, num, what, k, how):
    addr, off, value = BYTES[name]
    want = EXPECT[name][num - 1]
    await rearm(b, bus, name)
    c = mid(bus, name)
    res = {"ack": "-", "data": [], "bits": None}

    async def body():
        err = await prep(c, name)
        if err:
            return err
        if k is None:                           # case 5: a normal read
            acks, data = await c.read(addr, len(want))
            res["ack"], res["data"] = ("ACK" if acks == [True] else "NACK"), data
            return None
        bits, err = await leave(c, addr, k, how)
        res["bits"] = bits
        if err:
            return err
        first = [(value >> (7 - i)) & 1 for i in range(k)]
        if bits != first:
            return f"bits before the abort {bits}, expected {first}"
        res["ack"], res["data"] = await new_read(c, addr, len(want))
        return None

    try:
        err = await with_timeout(body(), 5, "ms")
    except SimTimeoutError:
        err = "timeout 5 ms"
    except AssertionError as e:
        err = f"assertion: {e}"
    ok = err is None and res["ack"] == "ACK" and res["data"] == want
    text = (f"case {num} {what} (byte {off:#04x} = {value:#04x}): {'pass' if ok else 'FAIL'} new address "
            f"{res['ack']} data {[hex(x) for x in res['data']]} expected {[hex(x) for x in want]}"
            f"{', ' + err if err else ''}")
    return ok, text


async def run_device(dut, name):
    b, bus, mon = await boot(dut, name)
    addr, off, value = BYTES[name]
    if name != "i2c_target":
        assert mem_byte(name, off) == value, f"{name}: memory byte {off:#x} is not {value:#x}"
    bad = []
    for num, what, k, how in CASES:
        mon.clear()
        ok, text = await case(b, bus, name, num, what, k, how)
        if mon.drive_high:
            ok, text = False, text + f"; chip drove a line high at {mon.drive_high[:2]}"
        dut._log.info(f"I2C midsend {name}: {text}")
        if not ok:
            bad.append(text)
    dut._log.info(f"I2C midsend {name}: {len(CASES) - len(bad)} of {len(CASES)} cases pass")
    assert not bad, f"{name}: {len(bad)} of {len(CASES)} cases fail, first: {bad[0]}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_i2c_target(dut):
    """i2c_target.pe at 0x42, registers FF A6 5C 93, cases 1 to 5 at 400 kHz."""
    await run_device(dut, "i2c_target")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_eeprom24(dut):
    """eeprom24.pe at 0x50, FF A6 5C 93 at 40h, cases 1 to 5 at 400 kHz."""
    await run_device(dut, "eeprom24")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_eeprom256(dut):
    """eeprom256.pe at 0x50 (A2..A0 = 000), FF A6 5C 93 at 0040h, cases 1 to 5 at 400 kHz."""
    await run_device(dut, "eeprom256")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_edid(dut):
    """edid.pe at 0x50 with the EDID of test_i2c_maps.py, byte 4Bh = FDh, cases 1 to 5."""
    await run_device(dut, "edid")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_qsfp(dut):
    """qsfp.pe at 0x50 with the map of test_i2c_maps.py and FF A6 5C 93 at E0h, ModSelL
    low, tBUF 20 us, cases 1 to 5."""
    await run_device(dut, "qsfp")


# ------------------------------------------------------------------ qsfp: IntL after a skipped upd

async def intl_case(b, bus, variant):
    """Power-up state of qsfp_map(): IntL asserted, byte 2 = 04h, flags in bytes 4, 6, 9,
    masks 0. Transfer A: S A0h 02h Sr A1h, bytes 2 to 21 (byte 2 read ends the power-up
    interrupt, the flags are cleared as they are read; qsfp.pe rb2 and rb3), the last one
    NACKed with a START in that clock: qsfp.pe rnak goes to start and skips `upd`, so IntL
    and byte 2 bit 1 are not recomputed there. Transfer B ends normally:
      'read':  A1h, byte 22 (26 C, 1Ah), NACK (rnak, no START: upd), STOP
      'write': A0h 02h, STOP (stop -> sdone -> upd)
    docs/i2c_maps.md: IntL and byte 2 are updated at every STOP, recomputed in 4.6 to 8.1 us,
    inside tBUF. With all flags read and no power-up interrupt left (masks 0, Table 6-13),
    IntL must be released within tBUF after B and byte 2 must read 06h (Flat_mem, IntL bit 1
    = not asserted, 6.2.2 / Table 6-3); the flags read back 0 (6.2.3)."""
    raw = qsfp_mem(patched=False)
    q = Qsfp(raw)
    await rearm(b, bus, "qsfp", qsfp_patched=False)
    c = mid(bus, "qsfp")
    log = {}

    async def body():
        if b.level(INTL) != 0:
            return "IntL not asserted after power up"
        await c.start()
        if not (await c.write_byte(0xA0) and await c.write_byte(0x02)):
            return "A: A0h 02h not acknowledged"
        await c.restart()
        if not await c.write_byte(0xA1):
            return "A: A1h not acknowledged"
        got = [await c.read_byte(True) for _ in range(19)]
        v = 0
        for _ in range(8):
            v = (v << 1) | await c._clock(1, arb=False)
        got.append(v)
        want = q.read(20, 2)
        log["A"] = bytes(got).hex()
        if got != want:
            return f"A: bytes {bytes(got).hex()}, model {bytes(want).hex()}"
        if not await c.sr():
            return "A: SDA low in the NACK clock"
        log["IntL after Sr"] = b.level(INTL)    # informative: upd was skipped, no STOP yet
        if not await c.write_byte(0xA1 if variant == "read" else 0xA0):
            return "B: address after the Sr not acknowledged"
        if variant == "read":
            v = await c.read_byte(False)
            await c.stop()
            log["B"] = hex(v)
            if v != q.m[22]:
                return f"B: byte 22 = {v:#x}, model {q.m[22]:#x}"
        else:
            if not await c.write_byte(0x02):
                return "B: offset 02h not acknowledged"
            await c.stop()
        # c.stop() already waited tBUF (20 us) after the STOP
        log["IntL after B"] = b.level(INTL)
        if b.level(INTL) != 1:
            return "IntL still asserted a tBUF after transfer B"
        if variant == "read":
            acks, out = await c.read(0x50, 1, ptr=2)
        else:
            acks, out = await c.read(0x50, 1)   # current address: 02h set by B
        log["byte 2"] = [hex(x) for x in out]
        if acks != [True] * len(acks) or out != [0x06]:
            return f"byte 2 read {acks} {out}, expected [0x6]"
        acks, out = await c.read(0x50, 19, ptr=3)
        if acks != [True, True, True] or out != [0] * 19:
            return f"flags 3-21 read {acks} {bytes(out).hex()}, expected all 0"
        if b.level(INTL) != 1:
            return "IntL asserted again after reading byte 2 and the flags"
        return None

    try:
        err = await with_timeout(body(), 5, "ms")
    except SimTimeoutError:
        err = "timeout 5 ms"
    except AssertionError as e:
        err = f"assertion: {e}"
    return err is None, f"{variant}: {'pass' if err is None else 'FAIL'} {log}{', ' + err if err else ''}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midsend_a_qsfp_intl(dut):
    """qsfp.pe: after a read left by a repeated START in the NACK clock (no `upd`), the next
    transfer that ends with NACK or STOP brings IntL and byte 2 up to date."""
    b, bus, mon = await boot(dut, "qsfp")
    bad = []
    for variant in ("read", "write"):
        mon.clear()
        ok, text = await intl_case(b, bus, variant)
        if mon.drive_high:
            ok, text = False, text + f"; chip drove a line high at {mon.drive_high[:2]}"
        dut._log.info(f"I2C midsend qsfp IntL: {text}")
        if not ok:
            bad.append(text)
    assert not bad, f"qsfp IntL: {len(bad)} of 2 cases fail, first: {bad[0]}"
