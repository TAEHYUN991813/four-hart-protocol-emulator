# I2C 장치 펌웨어 5종(tmp102, pca9555, pmbus, smbus_target, i2c_uart_bridge)이 바이트를 보내는 도중이나 host ACK/NACK clock 에 온 반복 START·STOP 을 보는지 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""START and STOP while a target firmware sends a byte, group B: firmware/tmp102.pe,
pca9555.pe, pmbus.pe, smbus_target.pe, i2c_uart_bridge.pe (commit ce200d23).

UM10204 Rev. 7.0, 3.1.10 note 4: a device resets its bus logic on a START or repeated
START, also when it is not placed according to the format. A START needs SDA to fall
while SCL is high, so the controller can only make one in a clock in which the target
sends a 1 (or has released SDA for the host's ACK). Per device, five cases, each from a
fresh load of the firmware (a firmware that missed the START may hold the bus):

  sr_mid   S, address + R, K bits of BYTES[device], repeated START in the next clock,
           address + R: ACK and the expected bytes
  p_mid    the same with STOP, then START, address + R
  p_ack    all 8 bits, host ACK, STOP while SCL is high in that ACK clock, START, address + R
  sr_nack  all 8 bits, host NACK, START in that NACK clock, address + R
  normal   S, address + R, the bytes (control)

The controller is the UM10204 model of test_i2c.py with the look-first Sr and STOP of
test_i2c_midread.py (GATE/v3v4_20261222/i2c_midread_start). The expected bytes come from
each device's documented rule (docs/<device>.md and the firmware header), see WANT.
Extra tests: a STOP inside a read must not commit a pending write on pmbus (OPERATION
with a refused PEC, CLEAR_FAULTS) nor stale M_LO/M_HI on smbus_target, and the next PEC is
right.

MIDSEND_FW_DIR selects the folder of the five .pe files (default <repo>/firmware); the
negative control points it at the pre-fix copies. Every case has a time limit and every
case of a test is run and logged ('MIDSEND B ...' lines) before the test fails.
Run as: make COCOTB_TEST_MODULES=test_i2c_midsend_b (test/Makefile).
"""
import os
import sys

import cocotb
from cocotb.triggers import First, FallingEdge, SimTimeoutError, Timer, with_timeout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import CTL_SHAPE, SPEC, Bus, Controller, Monitor  # noqa: E402
from test_smbus import pec  # noqa: E402

FW_DIR = os.environ.get("MIDSEND_FW_DIR", os.path.join(HERE, "..", "firmware"))
SCL, SDA = 6, 7
HOLD = {"Sm": 300, "Fm": 300}
CASE_MS = 10                    # longest case: Sm, about 12 bytes = 1.1 ms


def fw_path(name):
    return os.path.join(FW_DIR, name + ".pe")


# ------------------------------------------------------------------ devices
# Addresses: tmp102 1001000 (Table 6-4, ADD0 = GND), pca9555 20h (A2..A0 = 0 at 0x10),
# pmbus 40h (default of 0x00), smbus_target 42h (default of 0x00), bridge 4Dh.
ADDR = {"tmp102": 0x48, "pca9555": 0x20, "pmbus": 0x40, "smbus_target": 0x42, "i2c_uart_bridge": 0x4D}

# The byte that is cut short: (command or register, value).
#   tmp102: pointer 3 = T_HIGH, MSB written 0xFF (any MSB is kept; the LSB keeps D7..D3)
#   pca9555: command 2 = output port 0, written 0xFF (also its power-up value)
#   pmbus: 8Bh READ_VOUT page 0, low byte = host value at 0x0C, set 0xFF by DATA_W
#   smbus_target: command 1 = word register 1, low byte written 0xFF (Write Word with PEC)
#   i2c_uart_bridge: the only byte it sends is n = bytes in the ring not yet sent
#     (0..15); with hart 1 (UART) stopped and 15 bytes written, n = 15 = 0Fh. Its top four
#     bits are always 0, so the START or STOP goes after K = 4 bits, into the fifth (a 1).
BYTES = {"tmp102": (3, 0xFF), "pca9555": (2, 0xFF), "pmbus": (0x8B, 0xFF),
         "smbus_target": (0x01, 0xFF), "i2c_uart_bridge": (None, 0x0F)}
K = {"tmp102": 3, "pca9555": 3, "pmbus": 3, "smbus_target": 3, "i2c_uart_bridge": 4}

PM_R, SM_R = 0x40 << 1 | 1, 0x42 << 1 | 1      # 81h, 85h

WANT = {
    # tmp102 (docs/tmp102.md, firmware rd/rbyte): a read sends MSB, LSB, MSB, ... of the
    # pointed register and never moves the pointer (only a write sets it, 6.3.5). T_HIGH
    # written FFh A0h (A0h & F8h = A0h kept). Every new read starts at the MSB, whatever
    # happened to the read before: FFh A0h in all five cases.
    "tmp102": {"sr_mid": [0xFF, 0xA0], "p_mid": [0xFF, 0xA0], "p_ack": [0xFF, 0xA0],
               "sr_nack": [0xFF, 0xA0], "normal": [0xFF, 0xA0]},
    # pca9555 (docs/pca9555.md, 8.5.2.4.2): reads alternate inside the pair; the stored
    # command moves to the other register after an ACK and stays on the last one after a
    # NACK. Write [2, FFh, A6h]: OUT0 = FFh, OUT1 = A6h, the command back on 2.
    #   sr_mid / p_mid: the cut byte got no ACK, the command stays 2: FFh, A6h
    #   p_ack: FFh was ACKed, the command moved to 3: A6h, FFh
    #   sr_nack: FFh was NACKed, the command stays 2: FFh, A6h
    "pca9555": {"sr_mid": [0xFF, 0xA6], "p_mid": [0xFF, 0xA6], "p_ack": [0xA6, 0xFF],
                "sr_nack": [0xFF, 0xA6], "normal": [0xFF, 0xA6]},
    # pmbus (docs/pmbus.md, firmware read/rd_b): READ_VOUT sends RB, RB+1 = low, high of
    # the host value, then the PEC, then FFh; the command is the last one written (8Bh,
    # set by S 80h 8Bh P). The PEC (SMBus 6.4, firmware header) is a CRC-8 over every byte
    # from the START, both address bytes included; the target clears it at a START from
    # idle and not at a repeated START, and a byte it sends enters the CRC when it is
    # loaded, before its first bit. So:
    #   sr_mid: CRC over 81h, FFh (the cut byte, loaded whole), 81h, FFh, A6h
    #   p_mid, p_ack, normal: a new START from idle: CRC over 81h, FFh, A6h
    #   sr_nack: no START from idle in between: CRC over 81h, FFh, 81h, FFh, A6h
    "pmbus": {"sr_mid": [0xFF, 0xA6, pec([PM_R, 0xFF, PM_R, 0xFF, 0xA6])],
              "p_mid": [0xFF, 0xA6, pec([PM_R, 0xFF, 0xA6])],
              "p_ack": [0xFF, 0xA6, pec([PM_R, 0xFF, 0xA6])],
              "sr_nack": [0xFF, 0xA6, pec([PM_R, 0xFF, PM_R, 0xFF, 0xA6])],
              "normal": [0xFF, 0xA6, pec([PM_R, 0xFF, 0xA6])]},
    # smbus_target (docs/smbus.md: "the register is cleared at START, not at a repeated
    # START; target: each byte received or sent"): Read Word of M_PTR = 1 (set by the Write
    # Word that stored A6FFh): low FFh, high A6h, PEC; the same PEC rule as pmbus.
    "smbus_target": {"sr_mid": [0xFF, 0xA6, pec([SM_R, 0xFF, SM_R, 0xFF, 0xA6])],
                     "p_mid": [0xFF, 0xA6, pec([SM_R, 0xFF, 0xA6])],
                     "p_ack": [0xFF, 0xA6, pec([SM_R, 0xFF, 0xA6])],
                     "sr_nack": [0xFF, 0xA6, pec([SM_R, 0xFF, SM_R, 0xFF, 0xA6])],
                     "normal": [0xFF, 0xA6, pec([SM_R, 0xFF, 0xA6])]},
    # i2c_uart_bridge (docs/bridge.md: "S 0x9B A n A n ... N P"): every byte read is n,
    # and a read does not change the ring: 0Fh 0Fh in all five cases.
    "i2c_uart_bridge": {c: [0x0F, 0x0F] for c in ("sr_mid", "p_mid", "p_ack", "sr_nack", "normal")},
}


async def prep_tmp102(c):
    acks = await c.write(0x48, [3, 0xFF, 0xA0])         # pointer 3, T_HIGH MSB, LSB
    return None if acks == [True] * 4 else f"T_HIGH write acks {acks}"


async def prep_pca9555(c):
    acks = await c.write(0x20, [2, 0xFF, 0xA6])         # OUT0, OUT1; command back on 2
    return None if acks == [True] * 4 else f"output write acks {acks}"


async def prep_pmbus(c):
    acks = await c.write(0x40, [0x8B])                  # command only: M_CMD = READ_VOUT
    return None if acks == [True] * 2 else f"command write acks {acks}"


async def prep_smbus(c):
    msg = [0x42 << 1, 0x01, 0xFF, 0xA6]
    acks = await c.write(0x42, msg[1:] + [pec(msg)])   # Write Word with PEC: reg 1, M_PTR 1
    return None if acks == [True] * 5 else f"Write Word acks {acks}"


async def prep_bridge(c):
    acks = await c.write(0x4D, list(range(1, 16)))     # 15 bytes: the ring is full
    return None if acks == [True] * 16 else f"ring write acks {acks}"


# fw, harts (CTRL run bits), DATA_W settings before the run, controller speed, prep
DEV = {
    "tmp102": ("tmp102", 3, {}, "Fm", prep_tmp102),
    "pca9555": ("pca9555", 3, {0x10: [0]}, "Fm", prep_pca9555),
    # test_pmbus.boot: 32 zero bytes from 0x00 (defaults), here with VOUT page 0 = A6FFh
    "pmbus": ("pmbus", 1, {0x00: [0] * 12 + [0xFF, 0xA6] + [0] * 18}, "Sm", prep_pmbus),
    "smbus_target": ("smbus_target", 1, {}, "Sm", prep_smbus),
    # hart 0 only: hart 1 would send the ring on the UART and n would change. HEAD and
    # TAIL cleared as hart 1 does at its start.
    "i2c_uart_bridge": ("i2c_uart_bridge", 1, {0x10: [0, 0]}, "Fm", prep_bridge),
}


# ------------------------------------------------------------------ controller

class Mid(Controller):
    """The controller of test_i2c.py, with a repeated START and a STOP that look at the
    line first (copied from test_i2c_midread.py): with SDA held low by the target neither
    can be put on the bus, and the clock is then a plain one (returns False)."""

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


def mid(bus, mode):
    sp = SPEC[mode]
    low, high = CTL_SHAPE[mode]
    return Mid(bus, low_ns=low, high_ns=high, hold_ns=HOLD[mode], su_sta=sp["su_sta"],
               hd_sta=sp["hd_sta"], su_sto=sp["su_sto"], buf=sp["buf"], name="host")


async def leave(c, addr, k, how):
    """S, address + R, k data bits, then `how` in the next clock: 'Sr', or 'P' and a new
    S. k = 8: the next clock is the host's ACK clock ('P' pulls SDA there = ACK, 'Sr'
    releases it = NACK). Returns (bits read, error)."""
    await c.start()
    a = await c.write_byte((addr << 1) | 1)
    if not a:
        return [], "first address " + ("lost" if c.lost else "NACK")
    bits = [await c._clock(1, arb=False) for _ in range(k)]
    if how == "Sr":
        if not await c.sr():
            return bits, "SDA low in the clock of the Sr"
    else:
        if not await c.p():
            return bits, "SDA held low, no STOP"
        await c.start()
    return bits, None


async def new_read(c, addr, n):
    """Address + R after a START, then n bytes (ACK, last NACK), STOP. Returns (ack, data)."""
    a = await c.write_byte((addr << 1) | 1)
    if c.lost:
        return "lost", []
    if not a:
        await c.stop()
        return "NACK", []
    data = [await c.read_byte(i < n - 1) for i in range(n)]
    await c.stop()
    return "ACK", data


# ------------------------------------------------------------------ bench

class Rig:
    def __init__(self, dut, dev):
        self.dut, self.dev = dut, dev
        name, self.harts, self.settings, self.mode, self.prep = DEV[dev]
        self.path = fw_path(name)
        with open(self.path, encoding="utf8") as f:
            self.words, self.labels = assemble(f.read())
        self.b = Bench(dut)
        self.bus = Bus(self.b, SCL, SDA)

    async def start(self):
        await self.b.start()
        self.mon = Monitor(self.bus, chip_pins=True)
        self.dut._log.info(f"MIDSEND B {self.dev}: firmware {self.path}, {len(self.words)} words, "
                           f"hart 1 at {self.labels.get('hart1', 0)}")

    async def load(self):
        """Let go of the bus, load the firmware and its settings, soft reset, run."""
        b = self.b
        for pin in (SCL, SDA):
            self.bus.pulls[pin].clear()
            b.drive(pin, None)
        await b.xfer([0x01, 0])
        await b.load(self.words)
        for a, d in self.settings.items():
            await b.xfer([0x12, a] + list(d))
        h1 = self.labels.get("hart1", 0)
        await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
        await b.xfer([0x01, 4])
        await b.xfer([0x01, self.harts])
        await Timer(20, unit="us")                 # start-up code (defaults, pins)
        self.mon.clear()
        return mid(self.bus, self.mode)


CASES = (("sr_mid", None, "Sr"), ("p_mid", None, "P"), ("p_ack", 8, "P"), ("sr_nack", 8, "Sr"),
         ("normal", 0, None))


async def run_device(dut, dev):
    r = Rig(dut, dev)
    await r.start()
    addr, byte0 = ADDR[dev], BYTES[dev][1]
    bad = []
    for name, k, how in CASES:
        k = K[dev] if k is None else k
        want = WANT[dev][name]
        c = await r.load()
        st = {"ack": "-", "data": []}

        async def body():
            err = await r.prep(c)
            if err:
                return "prep: " + err
            if how is None:
                await c.start()
            else:
                bits, err = await leave(c, addr, k, how)
                if err:
                    return err
                first = [(byte0 >> (7 - i)) & 1 for i in range(k)]
                if bits != first:
                    return f"bits before the {how} {bits}, expected {first}"
            st["ack"], st["data"] = await new_read(c, addr, len(want))
            return None

        try:
            err = await with_timeout(body(), CASE_MS, "ms")
        except SimTimeoutError:
            err = f"timeout {CASE_MS} ms"
        except AssertionError as e:
            err = f"assertion: {e}"
        ok = err is None and st["ack"] == "ACK" and st["data"] == want
        if r.mon.drive_high:
            ok, err = False, f"chip drove a line high at {r.mon.drive_high[:2]}"
        text = (f"{name} (k={k} {how or 'read'}): {'pass' if ok else 'FAIL'} new address {st['ack']} "
                f"data {[hex(x) for x in st['data']]} expected {[hex(x) for x in want]}"
                f"{', ' + err if err else ''}")
        dut._log.info(f"MIDSEND B {dev}: {text}")
        if not ok:
            bad.append(text)
    dut._log.info(f"MIDSEND B {dev}: {len(CASES) - len(bad)} of {len(CASES)} cases pass")
    assert not bad, f"{dev}: {len(bad)} of {len(CASES)} cases fail, first: {bad[0]}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_tmp102(dut):
    """tmp102: T_HIGH FFh A0h; Sr / STOP after 3 bits of FFh, STOP in the ACK clock,
    START in the NACK clock, a normal read."""
    await run_device(dut, "tmp102")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_pca9555(dut):
    """pca9555: output pair FFh A6h from command 2; the same five cases."""
    await run_device(dut, "pca9555")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_pmbus(dut):
    """pmbus: READ_VOUT FFh A6h and its PEC, 100 kHz; the same five cases."""
    await run_device(dut, "pmbus")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_smbus_target(dut):
    """smbus_target: Read Word of register 1 (FFh A6h) and its PEC, 100 kHz; the same
    five cases."""
    await run_device(dut, "smbus_target")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_bridge(dut):
    """i2c_uart_bridge (hart 0 only): n = 0Fh; Sr / STOP after 4 bits, STOP in the ACK
    clock, START in the NACK clock, a normal read."""
    await run_device(dut, "i2c_uart_bridge")


# ------------------------------------------------------------------ STOP inside a read: no commit

async def cut_read(c, addr, n, k, cmd=None):
    """[S addr+W cmd Sr] or S, addr+R, n bytes all ACKed, k bits of the next byte, STOP.
    Returns (acks, bytes, bits, error)."""
    await c.start()
    acks = []
    if cmd is not None:
        acks += [await c.write_byte(addr << 1), await c.write_byte(cmd)]
        await c.restart()
    acks.append(await c.write_byte((addr << 1) | 1))
    if not all(acks):
        await c.stop()
        return acks, [], [], "NACK"
    data = [await c.read_byte(True) for _ in range(n)]
    bits = [await c._clock(1, arb=False) for _ in range(k)]
    if not await c.p():
        return acks, data, bits, "SDA held low, no STOP"
    return acks, data, bits, None


async def form_read(c, addr, cmd, n):
    """S addr+W cmd Sr addr+R, n bytes (last NACK), P. Returns (acks, bytes)."""
    await c.start()
    acks = [await c.write_byte(addr << 1), await c.write_byte(cmd)]
    if not all(acks):
        await c.stop()
        return acks, []
    await c.restart()
    acks.append(await c.write_byte((addr << 1) | 1))
    if not acks[-1]:
        await c.stop()
        return acks, []
    data = [await c.read_byte(i < n - 1) for i in range(n)]
    await c.stop()
    return acks, data


async def run_steps(dut, tag, steps):
    """steps: (text, coroutine function returning (ok, detail)). All run and logged."""
    bad = []
    for text, fn in steps:
        try:
            ok, detail = await with_timeout(fn(), CASE_MS, "ms")
        except SimTimeoutError:
            ok, detail = False, f"timeout {CASE_MS} ms"
        except AssertionError as e:
            ok, detail = False, f"assertion: {e}"
        dut._log.info(f"MIDSEND B {tag}: {text}: {'pass' if ok else 'FAIL'} {detail}")
        if not ok:
            bad.append(f"{text}: {detail}")
    dut._log.info(f"MIDSEND B {tag}: {len(steps) - len(bad)} of {len(steps)} steps pass")
    assert not bad, f"{tag}: {len(bad)} of {len(steps)} steps fail, first: {bad[0]}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_pmbus_stop_commits_nothing(dut):
    """pmbus: pstop carries out a write whose bytes all came (M_N - 1 = write length of
    M_CMD). A STOP inside a sent byte goes to idle, so neither a refused OPERATION write
    still in M_CMD/M_D0/M_N nor CLEAR_FAULTS named by the read form is carried out; the
    next reads have the right PEC."""
    r = Rig(dut, "pmbus")
    await r.start()
    c = await r.load()                               # OPERATION page 0 = 00h, STATUS_CML = 0
    A, W, R = 0x40, 0x80, 0x81

    async def s1():
        # OPERATION 80h with a PEC off by one bit: the PEC NACKed, CML bit 5 (PEC failed);
        # left behind: M_CMD = 01h, M_D0 = 80h, M_N = 2, what pstop would commit
        msg = [W, 0x01, 0x80]
        acks = await c.write(A, msg[1:] + [pec(msg) ^ 1])
        return acks == [True, True, True, False], f"acks {acks}"

    async def s2():
        # S 81h: OPERATION 00h, PEC over 81h 00h, then FFh (rd_f): STOP after 3 bits of FFh
        acks, data, bits, err = await cut_read(c, A, 2, 3)
        want = [0x00, pec([R, 0x00])]
        return err is None and data == want and bits == [1, 1, 1], \
            f"acks {acks} bytes {[hex(x) for x in data]} expected {[hex(x) for x in want]} bits {bits} {err or ''}"

    async def s3():
        # OPERATION still 00h (pstop would have stored 80h); PEC over 80h 01h 81h 00h
        acks, data = await form_read(c, A, 0x01, 2)
        want = [0x00, pec([W, 0x01, R, 0x00])]
        return acks == [True] * 3 and data == want, \
            f"acks {acks} bytes {[hex(x) for x in data]} expected {[hex(x) for x in want]}"

    async def s4():
        # S 80h 03h Sr 81h: CLEAR_FAULTS has no read data: the PEC first (80h 03h 81h),
        # then FFh: STOP after 3 bits of FFh (pstop: M_N - 1 = 0 = write length: would clear CML)
        acks, data, bits, err = await cut_read(c, A, 1, 3, cmd=0x03)
        want = [pec([W, 0x03, R])]
        return acks == [True] * 3 and err is None and data == want and bits == [1, 1, 1], \
            f"acks {acks} bytes {[hex(x) for x in data]} expected {[hex(x) for x in want]} bits {bits} {err or ''}"

    async def s5():
        # STATUS_CML still 20h (PEC failed, from s1); PEC over 80h 7Eh 81h 20h
        acks, data = await form_read(c, A, 0x7E, 2)
        want = [0x20, pec([W, 0x7E, R, 0x20])]
        return acks == [True] * 3 and data == want, \
            f"acks {acks} bytes {[hex(x) for x in data]} expected {[hex(x) for x in want]}"

    await run_steps(dut, "pmbus no commit", [
        ("OPERATION 80h with a wrong PEC refused", s1),
        ("read OPERATION, STOP inside the FFh after the PEC", s2),
        ("OPERATION still 00h, PEC right", s3),
        ("read form of CLEAR_FAULTS, STOP inside the FFh after the PEC", s4),
        ("STATUS_CML still 20h, PEC right", s5)])
    assert not r.mon.drive_high, f"chip drove a line high at {r.mon.drive_high[:2]}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_midsend_b_smbus_stop_commits_nothing(dut):
    """smbus_target: pstop writes M_LO/M_HI to the register of M_PTR when r2 = 3. A Write
    Word with a wrong PEC leaves M_PTR = 2, M_LO = 11h, M_HI = 22h behind; a STOP inside
    the read of register 2 must not write them, the written count stays, and the next
    Read Word has the right PEC."""
    r = Rig(dut, "smbus_target")
    await r.start()
    c = await r.load()
    A, W, R = 0x42, 0x84, 0x85
    C_WR = 8

    async def mem3():
        return (await r.b.xfer([0x13, C_WR, 0, 0, 0]))[2:]

    async def s1():
        msg = [W, 0x02, 0xF0, 0x0F]                    # register 2 = 0FF0h, with PEC
        acks = await c.write(A, msg[1:] + [pec(msg)])
        return acks == [True] * 5, f"acks {acks}"

    async def s2():
        msg = [W, 0x02, 0x11, 0x22]                    # wrong PEC: NACKed, not written
        acks = await c.write(A, msg[1:] + [pec(msg) ^ 0x80])
        cnt = await mem3()
        return acks == [True] * 4 + [False] and cnt == [1, 1, 0], f"acks {acks} counters {cnt}"

    async def s3():
        # S 85h: low byte F0h of register 2 (M_PTR = 2); STOP after 3 bits (the 4th is 1)
        acks, data, bits, err = await cut_read(c, A, 0, 3)
        return acks == [True] and err is None and bits == [1, 1, 1], f"acks {acks} bits {bits} {err or ''}"

    async def s4():
        # register 2 still 0FF0h (not 2211h); PEC over 84h 02h 85h F0h 0Fh; counters kept
        acks, data = await form_read(c, A, 0x02, 3)
        want = [0xF0, 0x0F, pec([W, 0x02, R, 0xF0, 0x0F])]
        cnt = await mem3()
        return acks == [True] * 3 and data == want and cnt == [1, 1, 0], \
            f"acks {acks} bytes {[hex(x) for x in data]} expected {[hex(x) for x in want]} counters {cnt}"

    await run_steps(dut, "smbus_target no commit", [
        ("Write Word 0FF0h to register 2", s1),
        ("Write Word 2211h with a wrong PEC refused", s2),
        ("read register 2, STOP inside the low byte", s3),
        ("register 2 still 0FF0h, PEC right, nothing more written", s4)])
    assert not r.mon.drive_high, f"chip drove a line high at {r.mon.drive_high[:2]}"
