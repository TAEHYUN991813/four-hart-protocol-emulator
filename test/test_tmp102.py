# TMP102 흉내 펌웨어를 데이터시트(SBOS397I)에서 쓴 동작 모델, Linux tmp102 드라이버 접근 순서, 실제 시간 기준으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/tmp102.pe, a TI TMP102 seen from the bus.

Reference: TI SBOS397I (August 2007, revised June 2024). Tmp102Model below is written
from that text, not from the firmware: 6.3.1 and Tables 6-2, 6-3 (result format, 0 C
until the first conversion), 6.3.5 to 6.3.8 (pointer, reads, writes, alert response,
general call), 6.4.1 and Table 6-5 (conversion every 1 / rate, 10 ms conversion),
6.4.3 to 6.4.5 (shutdown, one-shot, comparator and interrupt mode), 6.5.3 (configuration
bits, power-up value 60A0h, fault queue Table 6-12, AL bit), 6.5.4 (limits, interrupt
clearing). Where the datasheet is silent the model takes a stated assumption (see
docs/tmp102.md); the firmware takes the same one.

Every operation runs on the chip and on the model, and the chip's answers (bytes, ACKs,
its own drive of the ALERT pin) must equal the model's. The model is time driven: a
conversion ends conv_ns after it starts and the next one starts 1 / rate later. The
firmware works on a base period (100 us), so its events can lag the model by about one
base period; every operation is therefore placed outside a guard window around each
conversion start and end, where the outcome would depend on that lag.

Two time scales:
- real time: the firmware's own constants (10 ms conversion, 4 Hz and 8 Hz periods),
  tests named test_tmp102_realtime_*;
- scaled: the same firmware with only its time constants changed (base period 10 us
  instead of 100 us, all counts / 10), so every time is 100 times shorter: 100 us
  conversion, 40 / 10 / 2.5 / 1.25 ms periods for 0.25 / 1 / 4 / 8 Hz. The model uses the
  datasheet times divided by 100.

The I2C controller and the bus timing monitor are the UM10204 models of test_i2c.py.
TMP102_FW selects another firmware file (planted-bug controls). Measured values are
printed as 'TMP102 ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import SPEC, Bus, Controller, Latency, Monitor, ctl, fmt_mins  # noqa: E402

FW = os.environ.get("TMP102_FW", "tmp102.pe")
ALERT, SCL, SDA = 0, 6, 7
ADDR = 0x48                    # Table 6-4, ADD0 = GND
ARA_ADDR = 0x0C                # 6.3.7: 0001 100
TICK_NS = 40
BASE_TICKS = 2500              # firmware time base (100 us)
CONV_NS = 10_000_000           # 5.5: conversion time 10 ms typical
CONV_MAX_NS = 15_000_000       # 5.5: 15 ms maximum
RATE_HZ = (0.25, 1, 4, 8)      # Table 6-5, CR1 CR0 = 00, 01, 10, 11
FAULTS = (1, 2, 4, 6)          # Table 6-12, F1 F0 = 00, 01, 10, 11
SCALED = 100


def now_ns():
    return get_sim_time("ns")


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def deg(c):
    """Sensor input for the firmware: 13-bit format of Table 6-3, left adjusted (C x 128)."""
    return int(round(c * 16)) * 8 & 0xFFFF


def defines(scale):
    """Firmware time constants for a time scale (None: the firmware's own, real time)."""
    if scale == 1:
        return None
    base = BASE_TICKS * TICK_NS * 10 // scale                  # 10 us for scale 100
    d = {"BASEH": (BASE_TICKS // 10) >> 8, "BASEL": (BASE_TICKS // 10) & 0xFF,
         "TCONV": CONV_NS // scale // base}
    assert base * scale // 10 == BASE_TICKS * TICK_NS
    for cr, name in enumerate(("P00", "P01", "P10", "P11")):
        rest = (int(1e9 / RATE_HZ[cr]) // scale - CONV_NS // scale) // base
        d[name + "H"], d[name + "L"] = rest >> 8, rest & 0xFF
    return d


# ------------------------------------------------------------------ datasheet model

class Tmp102Model:
    """TMP102 device behaviour from SBOS397I (see the module docstring)."""

    def __init__(self, t0, scale):
        self.conv = CONV_NS // scale
        self.period = [int(1e9 / r) // scale for r in RATE_HZ]
        self.x = deg(25.0)             # sensor input (the firmware's default)
        self.last_end = None
        self.reset(t0)

    def reset(self, t):
        """Power-up or general call reset (6.3.8): power-up register values, 0 C until the
        first conversion, comparator mode; a conversion starts at once (Figure 6-5)."""
        self.ptr, self.temp = 0, 0
        self.os_req, self.f, self.pol, self.tm, self.sd, self.cr, self.em = False, 0, 0, 0, 0, 2, 0
        self.tlow, self.thigh = 0x4B00, 0x5000
        self.comp = self.pending = self.armed_low = self.cause_low = False
        self.hc = self.lc = 0
        self.state, self.t_end = "run", t + self.conv     # run, one (one-shot), shut

    # --- time
    def next_end(self):
        return self.t_end if self.state in ("run", "one") else None

    def next_start(self):
        return self.t_end - self.conv if self.state == "run" else None

    def advance(self, t):
        while self.state in ("run", "one") and self.t_end <= t:
            te, was = self.t_end, self.state
            self._convert()
            self.last_end = te
            if self.sd:
                if was == "run":
                    self.clear()       # placed in shutdown (6.5.4)
                self.state = "shut"
                self._take_one_shot(te)
            else:
                self.state, self.t_end = "run", te + self.period[self.cr]

    def _take_one_shot(self, t):
        if self.state == "shut" and self.os_req:
            self.os_req, self.state, self.t_end = False, "one", t + self.conv

    def _convert(self):
        """End of a conversion: Tables 6-2, 6-3 format, limits in the same format (6.5.4),
        fault queue (6.5.3.4), comparator (6.4.5.1, 6.5.3.8) and interrupt (6.4.5.2)."""
        n = s16(self.x) >> 3                               # 0.0625 C counts
        if self.em:
            n = max(-4096, min(4095, n))
            self.temp = ((n & 0x1FFF) << 3) | 1
            hn, ln = s16(self.thigh) >> 3, s16(self.tlow) >> 3
        else:
            n = max(-2048, min(2047, n))                   # 128 C reads 7FFh
            self.temp = (n & 0xFFF) << 4
            hn, ln = s16(self.thigh) >> 4, s16(self.tlow) >> 4
        self.hc = self.hc + 1 if n >= hn else 0
        self.lc = self.lc + 1 if n < ln else 0
        q = FAULTS[self.f]
        if not self.comp and self.hc >= q:
            self.comp = True
        elif self.comp and self.lc >= q:
            self.comp = False
        if not self.tm:
            self.pending = self.armed_low = False
        elif not self.pending:
            if not self.armed_low and self.hc >= q:
                self.pending, self.cause_low = True, False
            elif self.armed_low and self.lc >= q:
                self.pending, self.cause_low = True, True

    def clear(self):
        """Interrupt cleared: active again only at the other limit (6.5.4)."""
        if self.pending:
            self.pending, self.armed_low = False, not self.armed_low

    # --- outputs
    def alert_low(self):
        """The device pulls ALERT low (open drain) when active != POL (6.5.3.3)."""
        active = self.pending if self.tm else self.comp
        return active != bool(self.pol)

    def conf(self):
        al = int(not self.comp) ^ self.pol
        os_bit = int(self.state == "shut")
        return ((os_bit << 15) | 0x6000 | (self.f << 11) | (self.pol << 10) | (self.tm << 9)
                | (self.sd << 8) | (self.cr << 6) | (al << 5) | (self.em << 4))

    # --- bus operations
    def read(self, n):
        """Any register read clears an interrupt (6.5.4). MSB then LSB (6.3.6.2), then
        again MSB, LSB while the controller ACKs (assumed)."""
        self.clear()
        reg = (self.temp, self.conf(), self.tlow, self.thigh)[self.ptr]
        return [(reg >> 8) if i % 2 == 0 else (reg & 0xFF) for i in range(n)]

    def write(self, data, t):
        """Pointer byte (P1 P0, 6.5.1), then the register bytes one by one (6.5.3: "All
        registers are updated byte by byte"); a third byte is ignored (assumed)."""
        self.ptr = data[0] & 3
        for i, v in enumerate(data[1:3]):
            if self.ptr == 1 and i == 0:
                self.f, self.pol, self.tm = (v >> 3) & 3, (v >> 2) & 1, (v >> 1) & 1
                sd, self.sd = self.sd, v & 1
                if (v & 0x81) == 0x81:
                    self.os_req = True                     # OS = 1 with SD = 1 (assumed)
                if self.state == "run" and self.sd and t < self.t_end - self.conv:
                    self.clear()                           # SD in the delay: shut down now
                    self.state = "shut"
                elif self.state == "shut" and not self.sd:
                    self.state, self.t_end = "run", t + self.conv
                self._take_one_shot(t)
            elif self.ptr == 1:
                self.cr, self.em = v >> 6, (v >> 4) & 1    # AL is read only (6.5.3.8)
            elif self.ptr in (2, 3):
                reg = self.tlow if self.ptr == 2 else self.thigh
                reg = (v << 8) | (reg & 0xFF) if i == 0 else (reg & 0xFF00) | (v & 0xF8)
                if self.ptr == 2:
                    self.tlow = reg
                else:
                    self.thigh = reg

    def ara(self):
        """Alert response (6.3.7): only while an interrupt-mode alert is active (assumed:
        not in comparator mode). Address byte, LSB 0 for THIGH, 1 for TLOW, POL inverts."""
        if not (self.tm and self.pending):
            return None
        self.clear()
        return (ADDR << 1) | (int(self.cause_low) ^ self.pol)


# ------------------------------------------------------------------ other bus devices

class AlertDevice:
    """A second SMBus device with an alert of its own: answers the alert response address
    with its address byte and checks every bit it sends (UM10204 3.1.8 arbitration)."""

    def __init__(self, bus, addr, name):
        self.bus, self.addr, self.name = bus, addr, name
        self.alert, self.answered, self.lost = False, 0, 0
        cocotb.start_soon(self._run())

    def _sda(self, low):
        self.bus.pull(self.name, self.bus.sda, low)

    async def _run(self):
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        while True:
            await FallingEdge(sda)
            if not self.bus.level(self.bus.scl):
                continue
            v = 0
            for _ in range(8):
                await RisingEdge(scl)
                v = (v << 1) | self.bus.level(self.bus.sda)
            await FallingEdge(scl)
            if v != (ARA_ADDR << 1) | 1 or not self.alert:
                continue
            await Timer(100, unit="ns")
            self._sda(True)                                # ACK
            await RisingEdge(scl)
            await FallingEdge(scl)
            byte, won = self.addr << 1, True
            for i in range(7, -1, -1):
                await Timer(100, unit="ns")
                bit = (byte >> i) & 1
                self._sda(not bit)
                await RisingEdge(scl)
                if bit and not self.bus.level(self.bus.sda):
                    won = False
                    break
                await FallingEdge(scl)
            await Timer(100, unit="ns")
            self._sda(False)
            if won:
                self.alert, self.answered = False, self.answered + 1
            else:
                self.lost += 1


# ------------------------------------------------------------------ bench

class Rig:
    """The chip and the model side by side. Each operation is placed outside the guard
    windows, done on both, and the answers are compared."""

    def __init__(self, dut, scale, mode="Fm", controller=None):
        self.dut, self.scale = dut, scale
        self.base = BASE_TICKS * TICK_NS if scale == 1 else BASE_TICKS // 10 * TICK_NS   # ns
        self.guard = 3 * self.base + 2000
        self.b = Bench(dut)
        self.bus = Bus(self.b, SCL, SDA)
        self.mode, self.controller = mode, controller
        self.checks = 0
        self.edges = []                                    # (time, chip pulls ALERT low)

    async def start(self):
        await self.b.start()
        self.mon = Monitor(self.bus, chip_pins=True)
        self.c = self.controller or ctl(self.bus, self.mode)
        with open(os.path.join(HERE, "..", "firmware", FW), encoding="utf8") as f:
            words, labels = assemble(f.read(), defines(self.scale))
        b = self.b
        await b.xfer([0x01, 0])
        await b.load(words)
        h1 = labels["hart1"]
        await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
        await b.xfer([0x01, 4])
        await b.xfer([0x01, 3])
        self.t0 = now_ns()
        self.m = Tmp102Model(self.t0, self.scale)
        self.words = len(words)
        self.hart1 = h1
        cocotb.start_soon(self._watch_alert())
        return self

    async def _watch_alert(self):
        dut = self.dut
        last = int(dut.uio_oe.value) & 1
        self.edges.append((now_ns(), last))
        while True:
            await Edge(dut.uio_oe)
            v = int(dut.uio_oe.value) & 1
            assert not (int(dut.uio_out.value) & int(dut.uio_oe.value) & 1), "chip drove ALERT high"
            if v != last:
                self.edges.append((now_ns(), v))
                last = v

    def chip_alert_low(self):
        return bool(int(self.dut.uio_oe.value) & 1)

    def dur(self, nbits):
        return nbits * (self.c.low + self.c.high) + 10000

    async def quiet(self, dur):
        """Return when [now, now + dur] is at least one guard away from every conversion
        start and end of the model."""
        while True:
            t = now_ns()
            self.m.advance(t)
            marks = [x for x in (self.m.last_end, self.m.next_start(), self.m.next_end()) if x is not None]
            busy = [x for x in marks if t - self.guard < x < t + dur + self.guard]
            if not busy:
                return
            await Timer(round((max(busy) + self.guard - t + 1) * 1000), unit="ps")

    async def settle(self):
        """Let the firmware act on the last operation (one base period), then check."""
        await Timer(2 * self.base, unit="ns")
        await self.quiet(0)

    def cmp(self, what, got, want):
        self.checks += 1
        assert got == want, f"{what}: chip {got} model {want} at {now_ns() / 1e6:.3f} ms"

    async def read(self, ptr=None, n=2, what="read"):
        nbits = 9 * (n + 1) + (20 if ptr is not None else 2)
        await self.quiet(self.dur(nbits))
        acks, out = await self.c.read(ADDR, n, ptr=ptr)
        self.m.advance(now_ns())
        if ptr is not None:
            self.m.ptr = ptr & 3
        want = self.m.read(n)
        self.cmp(f"{what} ptr {ptr} ACKs", acks, [True] * len(acks))
        self.cmp(f"{what} ptr {ptr} bytes", [hex(x) for x in out], [hex(x) for x in want])
        return (out[0] << 8) | out[1] if n >= 2 else out[0]

    async def write(self, ptr, data=(), what="write"):
        data = [ptr] + list(data)
        await self.quiet(self.dur(9 * (len(data) + 1) + 2))
        acks = await self.c.write(ADDR, data)
        t = now_ns()
        self.m.advance(t)
        self.m.write(data, t)
        self.cmp(f"{what} {[hex(x) for x in data]} ACKs", acks, [True] * len(data) + [True])

    async def ara(self, what="alert response"):
        await self.quiet(self.dur(22))
        acks, out = await self.c.read(ARA_ADDR, 1)
        self.m.advance(now_ns())
        want = self.m.ara()
        if want is None:
            self.cmp(f"{what} ACK", acks, [False])
        else:
            self.cmp(f"{what} ACK and byte", (acks, [hex(x) for x in out]), ([True], [hex(want)]))
        return out[0] if out else None

    async def general_call(self, code=0x06):
        await self.quiet(self.dur(22))
        acks = await self.c.write(0x00, [code])
        t = now_ns()
        self.m.advance(t)
        if code == 0x06:
            self.m.reset(t)
        self.cmp(f"general call {code:02x} ACKs", acks, [True, code == 0x06])

    async def temp(self, c=None, x=None):
        """Sensor input through the host FIFO, two bytes, high byte first."""
        x = deg(c) if x is None else x
        await self.quiet(20000)
        await self.b.xfer([0x20, x >> 8])
        await self.b.xfer([0x20, x & 0xFF])
        self.m.advance(now_ns())
        self.m.x = x

    async def check_alert(self, what="ALERT"):
        await self.settle()
        self.cmp(f"{what} pulled low", self.chip_alert_low(), self.m.alert_low())

    async def conversions(self, k=1):
        """Wait until k more conversions have ended (plus the guard)."""
        for _ in range(k):
            self.m.advance(now_ns())
            te = self.m.next_end()
            assert te is not None, "no conversion scheduled"
            await Timer(round((te + self.guard - now_ns()) * 1000), unit="ps")
            self.m.advance(now_ns())

    async def until(self, t_abs):
        d = round((t_abs - now_ns()) * 1000)     # whole ps: a float ns difference may not fit the 1 ps grid
        if d > 0:
            await Timer(d, unit="ps")
        self.m.advance(now_ns())

    async def alert_edge(self, low, timeout_ns):
        """Time of the next change of the chip's ALERT drive to `low`."""
        n0 = len(self.edges)
        t_end = now_ns() + timeout_ns
        while now_ns() < t_end:
            for t, v in self.edges[n0:]:
                if v == low:
                    return t
            await Timer(max(1, round(min(10000, t_end - now_ns()) * 1000)), unit="ps")
        return None


def table_check(model_reg, want, what):
    assert model_reg == want, f"model against the datasheet table, {what}: {model_reg:04x} != {want:04x}"


# ------------------------------------------------------------------ Linux tmp102.c

# drivers/hwmon/tmp102.c (Linux v5.15, copy read for this test): configuration bits as the
# driver names them, after the big-endian 16-bit regmap read (MSB first).
CONF_SD, CONF_TM, CONF_POL, CONF_F0, CONF_F1 = 0x0100, 0x0200, 0x0400, 0x0800, 0x1000
CONF_R0, CONF_R1, CONF_OS, CONF_EM, CONF_AL = 0x2000, 0x4000, 0x8000, 0x0010, 0x0020
CONF_CR0, CONF_CR1 = 0x0040, 0x0080
CONFREG_MASK = (CONF_SD | CONF_TM | CONF_POL | CONF_F0 | CONF_F1 | CONF_OS | CONF_EM
                | CONF_AL | CONF_CR0 | CONF_CR1)
CONFIG_CLEAR = CONF_SD | CONF_OS | CONF_CR0
CONFIG_SET = CONF_TM | CONF_EM | CONF_CR1
CONVERSION_TIME_MS = 35


def ctrunc(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def reg_to_mC(val):
    """tmp102_reg_to_mC: left adjusted 13-bit value to milli-Celsius."""
    return ctrunc((s16(val) & ~0x01) * 1000, 128)


def mC_to_reg(val):
    """tmp102_mC_to_reg, after clamp_val(temp, -256000, 255000)."""
    val = max(-256000, min(255000, val))
    return ctrunc(val * 128, 1000) & 0xFFFF


class LinuxTmp102:
    """The driver's bus accesses in order. With an adapter that has I2C_FUNC_I2C (i2c-xiic
    does), regmap-i2c reads a register as S addr+W reg Sr addr+R MSB LSB P and writes it as
    S addr+W reg MSB LSB P. The register cache (REGCACHE_RBTREE, no defaults) keeps
    TLOW, THIGH and the configuration after the first access; only the temperature
    register is volatile, so only temp1_input reads reach the bus again."""

    def __init__(self, rig):
        self.rig, self.cache, self.log = rig, {}, []

    async def regmap_read(self, reg):
        if reg != 0 and reg in self.cache:
            return self.cache[reg]
        v = await self.rig.read(reg, 2, what=f"regmap_read({reg})")
        if reg != 0:
            self.cache[reg] = v
        return v

    async def regmap_write(self, reg, val):
        await self.rig.write(reg, [val >> 8, val & 0xFF], what=f"regmap_write({reg})")
        self.cache[reg] = val

    async def probe(self):
        regval = await self.regmap_read(1)
        ok = (regval & ~CONFREG_MASK & 0xFFFF) == (CONF_R0 | CONF_R1)
        self.log.append(f"probe config {regval:04x} check {'ok' if ok else 'ENODEV'}")
        assert ok, "unexpected config register value"
        self.config_orig = regval
        regval = (regval & ~CONFIG_CLEAR) | CONFIG_SET
        await self.regmap_write(1, regval)
        self.ready_ns = now_ns() + CONVERSION_TIME_MS * 1_000_000 // self.rig.scale
        self.log.append(f"probe wrote {regval:04x}")
        return regval

    async def temp1_input(self):
        if now_ns() < self.ready_ns:
            return "EAGAIN"
        return reg_to_mC(await self.regmap_read(0))

    async def temp1_max(self):
        return reg_to_mC(await self.regmap_read(3))

    async def temp1_max_hyst(self):
        return reg_to_mC(await self.regmap_read(2))

    async def set_temp1_max(self, mC):
        await self.regmap_write(3, mC_to_reg(mC))

    async def set_temp1_max_hyst(self, mC):
        await self.regmap_write(2, mC_to_reg(mC))

    async def remove(self):
        await self.regmap_write(1, self.config_orig)       # tmp102_restore_config


async def smbus_alert(rig):
    """drivers/i2c/i2c-smbus.c smbus_alert(): read the alert response address with
    i2c_smbus_read_byte until it fails; each answer names a device (status >> 1) and a
    flag (status & 1). tmp102 has no alert() callback, so the core only warns."""
    got = []
    while True:
        v = await rig.ara(what="smbus_alert read")
        if v is None:
            return got
        got.append((v >> 1, v & 1))


# ================================================================== scaled tests

@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_registers(dut):
    """Pointer, power-up values, read-only bits, byte-by-byte writes, current-pointer and
    long reads, result formats of Tables 6-2 and 6-3 (12 and 13 bits, 128 C clamp,
    negative values), wrong addresses and the HS-mode code, at 400 and 100 kHz with
    the bus checked against UM10204 Table 11 and the TMP102 data valid time."""
    r = await Rig(dut, SCALED).start()
    dut._log.info(f"TMP102 firmware {FW}: {r.words} words, hart 1 at {r.hart1}")
    lat = Latency(r.b, SDA)
    await r.conversions(1)
    assert await r.read(0) == 0x1900                     # 25 C, Table 6-2: 190h
    assert await r.read(1) == 0x60A0                     # Tables 6-10, 6-11
    assert await r.read(2) == 0x4B00 and await r.read(3) == 0x5000      # 6.5.4: 75 C, 80 C
    await r.read(None, 2, what="current pointer")
    await r.read(None, 4, what="four bytes")
    await r.write(1, [0x1E, 0xFF], what="R1 R0, AL and D3..D0 are read only")
    assert await r.read(1) == 0x7ED0 | (r.m.conf() & 0x20)
    await r.check_alert("POL = 1, inactive")             # active high: pulled low when inactive
    await r.write(1, [0x60, 0xE0])                       # back to comparator, POL 0, 8 Hz
    await r.write(2, [0x12, 0x37])
    await r.write(3, [0x7F, 0xFF, 0xAB], what="third byte")
    assert await r.read(2) == 0x1230 and await r.read(3) == 0x7FF8
    await r.write(0, [0x55, 0xAA], what="temperature is read only")
    await r.write(3)                                     # pointer only
    await r.read(None, 2, what="current pointer after a pointer write")
    await r.write(3, [0x50, 0x00])
    await r.write(2, [0x4B, 0x00])
    await r.check_alert()
    # Result formats: Tables 6-2 (EM = 0) and 6-3 (EM = 1).
    rows = ((150, 0x7FF0, 0x4B01), (128, 0x7FF0, 0x4001), (127.9375, 0x7FF0, 0x3FF9),
            (100, 0x6400, 0x3201), (25, 0x1900, 0x0C81), (0.25, 0x0040, 0x0021),
            (0, 0x0000, 0x0001), (-0.25, 0xFFC0, 0xFFE1), (-25, 0xE700, 0xF381),
            (-55, 0xC900, 0xE481))
    for em in (0, 1):
        await r.write(1, [0x60, 0xC0 | (em << 4)])
        for c, want12, want13 in rows:
            await r.temp(c)
            await r.conversions(1)
            table_check(r.m.temp, (want13 if em else want12), f"{c} C EM={em}")
            got = await r.read(0, what=f"{c} C EM={em}")
            dut._log.info(f"TMP102 format EM={em} {c:>9} C -> {got:04x}")
    await r.write(1, [0x60, 0xA0])
    await r.temp(25)
    await r.conversions(1)
    # Other addresses: no ACK. HS-mode controller code 0000 1xxx: no ACK (6.3.9).
    await r.quiet(r.dur(40))
    for a in (0x49, 0x4C, 0x04):                         # 0x04 << 1 = 08h, an HS-mode code
        assert await r.c.write(a, [0x00]) == [False], hex(a)
    acks, _ = await r.c.read(0x49, 2)
    assert acks == [False]
    tokens, mins, errs = r.mon.check("Fm")
    vd = max(lat.values())
    dut._log.info(f"TMP102 400 kHz bus: {fmt_mins(mins)}, SCL fall to chip SDA change max {vd} ns")
    assert not errs, errs
    assert vd <= SPEC["Fm"]["vd_dat"]                    # 900 ns, also 5.6 t(HDDAT) max
    # Standard mode (the KD240 AXI IIC runs at 100 kHz) and the TMP102's own minimum
    # Fast-mode clock (5.6: tLOW 1300 ns, tHIGH 600 ns).
    for name, c in (("100 kHz", ctl(r.bus, "Sm")),
                    ("tLOW 1300 tHIGH 600", Controller(r.bus, low_ns=1300, high_ns=600, hold_ns=300,
                                                         su_sta=600, hd_sta=600, su_sto=600, buf=1300))):
        r.c = c
        r.mon.clear()
        await r.write(3, [0x51, 0x80])
        assert await r.read(3) == 0x5180 and await r.read(1) == 0x60A0 and await r.read(0) == 0x1900
        tokens, mins, errs = r.mon.check("Sm" if name == "100 kHz" else "Fm", skip=("period", "high"))
        dut._log.info(f"TMP102 {name}: pass, {fmt_mins(mins)}")
        assert not errs, errs
    dut._log.info(f"TMP102 registers pass: {r.checks} comparisons with the model")


async def fault_run(r, q_index, pol, hot, mid, cold, dut):
    """One fault queue setting in comparator mode: runs of q-1 and q faults on each side."""
    q = FAULTS[q_index]
    await r.write(1, [0x60 | (q_index << 3) | (pol << 2), 0xE0])     # TM 0, 8 Hz
    seq = [hot] * (q - 1) + [mid] + [hot] * q + [hot] + [cold] * (q - 1) + [mid] + [cold] * q + [mid]
    trace = []
    for c in seq:
        await r.temp(c)
        await r.conversions(1)
        await r.check_alert(f"F={q} POL={pol} input {c}")
        conf = await r.read(1, what=f"F={q} POL={pol} AL")
        trace.append(f"{c}:{'L' if r.chip_alert_low() else 'H'}{(conf >> 5) & 1}")
    dut._log.info(f"TMP102 fault queue {q} POL={pol}: " + " ".join(trace))


@cocotb.test(timeout_time=1500, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_comparator_fault_queue(dut):
    """Comparator mode: ALERT and AL follow T >= THIGH and T < TLOW only after 1, 2, 4 or
    6 consecutive faults (Table 6-12), with POL 0 and 1 (6.5.3.3, 6.5.3.8). Checked
    after every conversion; the limits are 30 C and 28 C."""
    r = await Rig(dut, SCALED).start()
    await r.write(3, [0x1E, 0x00])
    await r.write(2, [0x1C, 0x00])
    for qi, pol in ((0, 0), (1, 1), (2, 0), (3, 1)):
        await fault_run(r, qi, pol, 31, 29, 27, dut)
    dut._log.info(f"TMP102 comparator fault queue pass: {r.checks} comparisons with the model")


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_interrupt_and_alert_response(dut):
    """Interrupt mode (6.4.5.2, 6.5.4): ALERT at THIGH, cleared by a register read, then
    armed for TLOW; cleared by the alert response (6.3.7) with the cause in the LSB, POL
    inverting it; no answer when nothing is pending or in comparator mode; shutdown
    clears it; arbitration in the alert response against a lower and a higher address;
    general call reset (6.3.8) back to power-up values and comparator mode."""
    r = await Rig(dut, SCALED).start()
    await r.write(3, [0x1E, 0x00])                       # THIGH 30 C
    await r.write(2, [0x1C, 0x00])                       # TLOW 28 C
    await r.write(1, [0x62, 0xE0])                       # TM 1, 8 Hz
    await r.ara(what="nothing pending")
    await r.temp(31)
    await r.conversions(1)
    await r.check_alert("hot")
    await r.conversions(2)
    await r.check_alert("still hot, not cleared")
    await r.read(0, what="read clears")
    await r.check_alert("cleared by a read")
    await r.ara(what="after the read")
    await r.conversions(2)
    await r.check_alert("hot, armed for TLOW")
    await r.temp(27)
    await r.conversions(1)
    await r.check_alert("cold")
    assert await r.ara(what="cause TLOW") == 0x91
    await r.check_alert("cleared by the alert response")
    await r.ara(what="second alert response")
    await r.temp(31)
    await r.conversions(1)
    assert await r.ara(what="cause THIGH") == 0x90
    # POL = 1: active high, the cause bit inverted.
    await r.temp(27)
    await r.conversions(1)
    await r.read(0)
    await r.write(1, [0x66, 0xE0])
    await r.check_alert("POL 1")
    await r.temp(31)
    await r.conversions(1)
    await r.check_alert("POL 1, hot")
    assert await r.ara(what="POL 1, cause THIGH") == 0x91
    await r.check_alert("POL 1, cleared")
    # Comparator mode: ALERT active but no alert response (assumed).
    await r.write(1, [0x60, 0xE0])
    await r.conversions(1)
    await r.check_alert("comparator, hot")
    await r.ara(what="comparator mode")
    # Shutdown clears an interrupt.
    await r.write(1, [0x62, 0xE0])
    await r.temp(27)
    await r.conversions(1)
    await r.read(0)
    await r.temp(31)
    await r.conversions(1)
    await r.check_alert("interrupt before shutdown")
    await r.write(1, [0x63, 0xE0], what="SD")
    await r.check_alert("cleared by shutdown")
    assert (await r.read(1)) & 0x8000, "OS reads 1 in shutdown"
    await r.write(1, [0x62, 0xE0])
    await r.temp(27)
    await r.conversions(1)
    await r.read(0)
    # Arbitration: a device at 0x10 wins, one at 0x4A loses (6.3.7: lowest address wins).
    low_dev, high_dev = AlertDevice(r.bus, 0x10, "dev10"), AlertDevice(r.bus, 0x4A, "dev4a")
    await r.temp(31)
    await r.conversions(1)
    await r.check_alert("alert before arbitration")
    low_dev.alert = high_dev.alert = True
    await r.quiet(r.dur(22))
    acks, out = await r.c.read(ARA_ADDR, 1)
    assert acks == [True] and out == [0x20] and low_dev.answered == 1, (acks, out)
    assert high_dev.lost == 1
    await r.check_alert("lost arbitration: ALERT stays")
    assert await r.ara(what="won against 0x4A") == 0x90
    assert high_dev.lost == 2 and high_dev.alert
    await r.check_alert("won: cleared")
    await r.quiet(r.dur(22))
    acks, out = await r.c.read(ARA_ADDR, 1)
    assert acks == [True] and out == [0x94] and high_dev.answered == 1, (acks, out)
    tokens, mins, errs = r.mon.check("Fm")
    assert not errs, errs
    # General call: 06h resets (6.3.8), another second byte is not acknowledged (assumed).
    await r.write(3, [0x10, 0x00])
    await r.general_call(0x04)
    await r.general_call(0x06)
    await r.check_alert("after general call reset")
    assert await r.read(1) == 0x60A0 and await r.read(3) == 0x5000
    await r.conversions(1)
    await r.read(0, what="first conversion after reset")
    dut._log.info(f"TMP102 interrupt and alert response pass: {r.checks} comparisons with the model")


@cocotb.test(timeout_time=1500, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_read_across_conversion_end(dut):
    """A temperature read (pointer 0, MSB then LSB) whose conversion end falls anywhere in
    the read, scaled time, 8 Hz: the input alternates between 7FF0h and 0010h, one new value
    per conversion (inputs 7FF0h and 0008h in the 13-bit input format, which the 12-bit result
    format holds as 7FF0h and 0010h, both read once through the model first), and each read starts at one of 21 offsets from 150 us before to 30 us after
    the conversion end that takes the new value (a read lasts about 120 us). The two bytes of
    one read must be one result (6.3.5, Figure 6-7: the bytes of a read are the register's),
    the old or the new one, never the MSB of one and the LSB of the other. Every read and its
    offset is printed as a 'TMP102 midread' line, with 'between' when hart 1 stored the new MSB
    (data memory byte 1, seen in the SRAM model) after the SCL fall that starts the MSB and before
    the one that starts the LSB: the reads in which the firmware before 2026-12-23 sent one byte
    of each result. Their number is printed too, so a pass with no such read is not taken for one."""
    from cocotb.triggers import ClockCycles
    mem = dut.user_project.u_shm.u_sram.u_sram.i_SRAM_1P_behavioral_bm_bist.memory

    async def store_time(out):
        w0 = int(mem[0].value)
        while True:
            await ClockCycles(dut.clk, 25)
            w = int(mem[0].value)
            if (w & 0xFF) != (w0 & 0xFF):                 # TH is byte 1: the low byte of word 0
                out.append(now_ns())
                return
    r = await Rig(dut, SCALED).start()
    await r.write(1, [0x60, (3 << 6) | 0x20])           # CR = 11: 8 Hz
    inputs, vals = (0x7FF0, 0x0008), (0x7FF0, 0x0010)
    for x, v in zip(inputs[::-1], vals[::-1]):
        await r.temp(x=x)
        await r.conversions(2)
        assert await r.read(ptr=0, what="result of the input") == v
    cur, rows, mixed, n_between = vals[0], [], [], 0
    for off in range(-150_000, 30_001, 9_000):
        new = vals[1] if cur == vals[0] else vals[0]
        await r.conversions(1)                           # just after an end: the next is one period away
        await r.temp(x=inputs[vals.index(new)])          # taken at the next conversion end
        te = r.m.next_end()
        await r.until(te + off)
        n0, st = len(r.mon.ev), []
        watch = cocotb.start_soon(store_time(st))
        acks, out = await r.c.read(ADDR, 2, ptr=0)
        watch.cancel()
        ev = r.mon.ev[n0 - 1:]
        falls = [b[0] for a, b in zip(ev, ev[1:]) if a[1] == 1 and b[1] == 0]
        between = bool(st) and len(falls) >= 18 and falls[-18] < st[0] < falls[-9]
        assert acks == [True] * len(acks), (off, acks)
        got = (out[0] << 8) | out[1]
        rows.append(f"{off / 1e3:+.0f} us {got:04X} ({'old' if got == cur else 'new' if got == new else 'MIX'}"
                    f"{', between' if between else ''})")
        n_between += between
        if got not in (cur, new):
            mixed.append((off, f"{got:04X}", f"old {cur:04X}", f"new {new:04X}"))
        cur = new
    dut._log.info("TMP102 midread " + "; ".join(rows))
    dut._log.info(f"TMP102 midread: {n_between} of {len(rows)} reads had the store of the new MSB between the two bytes")
    assert not mixed, f"reads that mix two results: {mixed}"


@cocotb.test(timeout_time=2500, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_rates(dut):
    """Conversion period for all four CR settings (Table 6-5), measured on the ALERT pin
    (comparator mode, one fault, input toggled across the limits after each change).
    Scaled time: the datasheet times / 100."""
    r = await Rig(dut, SCALED).start()
    await r.write(3, [0x1E, 0x00])
    await r.write(2, [0x1C, 0x00])
    results = []
    for cr in (3, 2, 1, 0):
        await r.write(1, [0x60, (cr << 6) | 0x20])
        await r.temp(27)
        await r.conversions(2)                           # the new delay is in use
        edges = []
        for c, low in ((31, 1), (27, 0), (31, 1)) if cr else ((31, 1), (27, 0)):
            await r.temp(c)
            t = await r.alert_edge(low, int(2.2e9 / RATE_HZ[cr] / SCALED))
            assert t is not None, f"CR={cr}: no ALERT change"
            edges.append(t)
            await r.check_alert(f"CR={cr} input {c}")
        per = [b - a for a, b in zip(edges, edges[1:])]
        want = r.m.period[cr]
        results.append(f"{RATE_HZ[cr]} Hz: {', '.join(f'{p / 1e3:.2f}' for p in per)} us (datasheet / 100: {want / 1e3:.2f})")
        for p in per:
            assert abs(p - want) <= r.base, (cr, p, want)
    dut._log.info("TMP102 periods " + "; ".join(results))
    dut._log.info(f"TMP102 rates pass: {r.checks} comparisons with the model")


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_shutdown_one_shot(dut):
    """Shutdown in the delay stops conversions at once and OS reads 1 (6.4.3); one-shot
    (6.4.4) converts once, one conversion time after the configuration MSB arrives;
    clearing SD restarts conversions. Scaled time: the datasheet times / 100."""
    r = await Rig(dut, SCALED).start()
    await r.write(3, [0x1E, 0x00])
    await r.write(2, [0x1C, 0x00])
    # Shutdown during the delay: at once, OS = 1, no more conversions.
    await r.write(1, [0x60, 0x60])                       # 1 Hz, so the write is in the delay
    await r.temp(27)
    await r.conversions(1)
    await r.write(1, [0x61, 0x60], what="SD in the delay")
    await r.settle()
    assert await r.read(1) == 0xE160
    await r.temp(31)
    await r.until(now_ns() + 2 * r.m.period[1])
    assert await r.read(0) == 0x1B00, "no conversion in shutdown"
    await r.check_alert("shutdown keeps the comparator state")
    # One-shot: OS = 1 with SD = 1; the result comes one conversion time later. Only the
    # MSB is sent (6.3.11: a STOP after the first byte updates the MSB alone), so the end
    # of the write is a few us after the chip took the OS bit.
    await r.write(1, [0xE1], what="one-shot")
    t_w = now_ns()
    t = await r.alert_edge(1, 4 * r.m.conv)
    assert t is not None
    conv = t - t_w
    dut._log.info(f"TMP102 one-shot: write to ALERT {conv / 1e3:.1f} us (datasheet / 100: "
                  f"{CONV_NS / SCALED / 1e3:.0f} typ, {CONV_MAX_NS / SCALED / 1e3:.0f} max)")
    assert CONV_NS / SCALED - r.base <= conv <= CONV_MAX_NS / SCALED
    await r.settle()
    assert await r.read(1) == 0xE140 and await r.read(0) == 0x1F00
    await r.temp(27)
    await r.until(now_ns() + 2 * r.m.period[1])
    assert await r.read(0) == 0x1F00, "only one conversion"
    await r.write(1, [0x60, 0x60], what="SD cleared")
    await r.conversions(1)
    assert await r.read(1) == 0x6060 and await r.read(0) == 0x1B00
    await r.check_alert("continuous again")
    dut._log.info(f"TMP102 shutdown and one-shot pass: {r.checks} comparisons with the model")


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_linux_driver(dut):
    """drivers/hwmon/tmp102.c (v5.15) at 100 kHz, scaled time (the driver's 35 ms also /
    100): probe (configuration read and check, write 62B0h), temp1_input, temp1_max and
    temp1_max_hyst through the register cache, limit writes, an interrupt-mode alert
    answered by the i2c-smbus alert loop, one cleared by temp1_input, and the configuration
    restored at remove."""
    r = await Rig(dut, SCALED, mode="Sm").start()
    drv = LinuxTmp102(r)
    await r.conversions(1)
    assert await drv.probe() == 0x62B0
    log = []
    v = await drv.temp1_input()
    log.append(f"temp1_input at once: {v}")
    assert v == "EAGAIN"
    await r.until(drv.ready_ns)
    v = await drv.temp1_input()
    log.append(f"temp1_input at +35 ms: {v} (register {r.m.temp:04x})")
    await r.conversions(1)
    v = await drv.temp1_input()
    log.append(f"after a conversion: {v}")
    assert v == 25000
    log.append(f"temp1_max {await drv.temp1_max()} temp1_max_hyst {await drv.temp1_max_hyst()}")
    await drv.set_temp1_max(30000)
    await drv.set_temp1_max_hyst(28000)
    assert await drv.temp1_max() == 30000 and await drv.temp1_max_hyst() == 28000
    await r.temp(31)
    await r.conversions(1)
    await r.check_alert("31 C in interrupt mode")
    got = await smbus_alert(r)
    log.append("smbus_alert: " + ", ".join(f"address {a:#04x} flag {f}" for a, f in got) + ", then NACK")
    assert got == [(ADDR, 0)]
    await r.check_alert("after the alert loop")
    v = await drv.temp1_input()
    assert v == 31000
    await r.temp(27)
    await r.conversions(1)
    await r.check_alert("27 C: TLOW alert")
    v = await drv.temp1_input()
    log.append(f"temp1_input {v} clears the TLOW alert")
    assert v == 27000
    await r.check_alert("cleared by temp1_input")
    await drv.remove()
    assert await r.read(1) == 0x60A0
    await r.conversions(1)
    await r.check_alert("comparator mode after remove")
    tokens, mins, errs = r.mon.check("Sm")
    assert not errs, errs
    for line in drv.log + log:
        dut._log.info(f"TMP102 linux {line}")
    dut._log.info(f"TMP102 linux driver pass: {r.checks} comparisons with the model")


# ================================================================== real time

@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_realtime_conversion_and_rates(dut):
    """Real time, the firmware's own constants: the temperature reads 0 until the first
    conversion ends 10 ms (15 ms max) after power-up (6.3.1, 5.5), the default rate is
    4 Hz (250 ms) and CR = 11 gives 8 Hz (125 ms), measured on the ALERT pin."""
    r = await Rig(dut, 1).start()
    await r.temp(85)
    await r.until(r.t0 + 5_000_000)
    assert await r.read(0) == 0 and await r.read(1) == 0x60A0
    await r.until(r.t0 + 9_400_000)
    assert await r.read(0) == 0, "0 C until the first conversion"
    t1 = await r.alert_edge(1, 20_000_000)
    first = t1 - r.t0
    dut._log.info(f"TMP102 realtime first conversion: ALERT {first / 1e6:.4f} ms after the run command")
    assert CONV_NS <= first <= CONV_MAX_NS
    assert await r.read(0) == 0x5500
    await r.check_alert("85 C")
    await r.write(1, [0x60, 0xE0])                       # 8 Hz from the next conversion end on
    await r.temp(70)
    t2 = await r.alert_edge(0, 300_000_000)
    await r.check_alert("70 C")
    await r.temp(85)
    t3 = await r.alert_edge(1, 200_000_000)
    await r.check_alert("85 C again")
    dut._log.info(f"TMP102 realtime periods: 4 Hz {(t2 - t1) / 1e6:.4f} ms, 8 Hz {(t3 - t2) / 1e6:.4f} ms")
    assert abs((t2 - t1) - 250_000_000) <= r.base and abs((t3 - t2) - 125_000_000) <= r.base
    dut._log.info(f"TMP102 realtime conversion and rates pass: {r.checks} comparisons with the model")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_tmp102_realtime_linux_driver(dut):
    """Real time at 100 kHz: tmp102.c probe after the first conversion, temp1_input at the
    driver's 35 ms (the next conversion is 250 ms after the previous one, so the register
    still holds the 12-bit result: the driver's double reading of Linux bug 197167), then
    after the next conversion; one-shot with OS read during and after the 10 ms
    conversion."""
    r = await Rig(dut, 1, mode="Sm").start()
    drv = LinuxTmp102(r)
    await r.until(r.t0 + 12_000_000)
    assert await drv.probe() == 0x62B0
    await r.until(drv.ready_ns)
    v = await drv.temp1_input()
    dut._log.info(f"TMP102 realtime linux temp1_input at probe + 35 ms: {v} (register {r.m.temp:04x})")
    await r.conversions(1)
    v2 = await drv.temp1_input()
    dut._log.info(f"TMP102 realtime linux temp1_input after the next conversion: {v2}")
    assert v2 == 25000
    await r.write(1, [0x63, 0xB0], what="SD")
    await r.settle()
    assert await r.read(1) == 0xE3B0
    await r.temp(30)
    await r.write(1, [0xE3, 0xB0], what="one-shot")
    t_w = now_ns()
    await r.until(t_w + 5_000_000)
    assert await r.read(1) == 0x63B0, "OS reads 0 during the conversion"
    await r.until(t_w + 12_000_000)
    assert await r.read(1) == 0xE3B0 and await r.read(0) == 0x0F01
    dut._log.info(f"TMP102 realtime linux driver pass: {r.checks} comparisons with the model")
