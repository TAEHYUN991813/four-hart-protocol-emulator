# 24LC256 I2C EEPROM(eeprom256.pe)과 MB85RS64V SPI FRAM(fram.pe) 흉내를 데이터시트 모델, UM10204 controller, SPI host 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/eeprom256.pe and firmware/fram.pe (docs/eeprom256_fram.md). Run from
a private run directory with COCOTB_TEST_MODULES=test_eeprom256_fram; EE256_FW and FRAM_FW
select other firmware files (controls).

Eeprom256 is written from Microchip DS20001203W (24AA256/24LC256/24FC256, 2019): 2.1 and
5.0 control byte 1010 A2 A1 A0 compared with the pins; 5.0 two address bytes, A15 don't
care; 6.1/6.2 a 64-byte page buffer whose six low address bits roll over, written at the
STOP; 6.3 WP high at the STOP: acknowledged, nothing written, no write cycle; 7.0 no ACK
during the write cycle, TWC 5 ms max (table 1-2); 8.1-8.3 reads from the counter, which
rolls over from 7FFFh to 0000h. The Linux order is that of drivers/misc/eeprom/at24.c for a
24c256 (16-bit addresses, writes never cross a page, retry every 1 to 1.5 ms up to 25 ms).
Fram is written from Fujitsu DS501-00015-4v0-E (MB85RS64V, 2013): op-codes, status
register, WEL rules, BLOCK PROTECT and WRITING PROTECT tables, address roll-over from
1FFFh, RDID bytes. The array windows (128 bytes repeating for the EEPROM, 256 for the
FRAM) are the firmwares' documented host interface. The I2C controller and monitor are
the UM10204 models of test_i2c.py; the SPI host is FlashHost of test_w25q.py (DI changes
at the falling edge, DO is read at the rising edge, DO changes while CLK is high fail).
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_eeprom24 import chip_array, preload  # noqa: E402
from test_i2c import SPEC, Bus, Controller, Monitor, fmt_mins, gpi  # noqa: E402
from test_i2c_maps import tvd_max  # noqa: E402
from test_w25q import FlashHost  # noqa: E402

EE_FW = os.environ.get("EE256_FW", os.path.join(HERE, "..", "firmware", "eeprom256.pe"))
FR_FW = os.environ.get("FRAM_FW", os.path.join(HERE, "..", "firmware", "fram.pe"))
SCL, SDA = 6, 7
TWC_MAX_NS = 5_000_000
CLK_NS = 20


def now_ns():
    return get_sim_time("ns")


async def load(dut, fw, mem=None, fb=None):
    b = Bench(dut)
    await b.start()
    with open(fw, encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    if mem is not None:
        await preload(b, list(mem))
    if fb is not None:
        await b.xfer([0x40, 0] + list(fb))
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    return b, len(words)


# ============================================================== 24LC256

class Eeprom256:
    """24LC256 behaviour (DS20001203W, see the module docstring) over the firmware's
    128-byte array window: address a is stored at a & 7Fh."""

    def __init__(self, win):
        self.win = list(win)
        self.ptr = 0
        self.stop_ns = None
        self.busy_seen, self.first_ack = [], []

    def control(self, ack, t):
        dt = None if self.stop_ns is None else t - self.stop_ns
        if not ack:
            assert dt is not None and dt <= TWC_MAX_NS, f"NACK {dt} ns after the write STOP"
            self.busy_seen.append(dt)
        elif dt is not None:
            self.first_ack.append(dt)
            self.stop_ns = None

    def write(self, addr, data, t_stop, wp=False):
        """6.2: page buffer from the start address, six low bits rolling; at the STOP."""
        addr &= 0x7FFF
        page = addr & ~0x3F
        buf = {}
        p = addr & 0x3F
        for v in data:
            buf[p] = v
            p = (p + 1) & 0x3F
        self.ptr = page | p
        if data and not wp:
            for q, v in buf.items():
                self.win[(page | q) & 0x7F] = v
            self.stop_ns = t_stop

    def read(self, n, addr=None):
        if addr is not None:
            self.ptr = addr & 0x7FFF
        out = []
        for _ in range(n):
            out.append(self.win[self.ptr & 0x7F])
            self.ptr = (self.ptr + 1) & 0x7FFF
        return out


class EeHost:
    """Transfers with a 16-bit address, each outcome checked against the model."""

    def __init__(self, c, ee, addr):
        self.c, self.ee, self.addr = c, ee, addr

    async def write(self, word, data, wp=False):
        t = now_ns()
        acks = await self.c.write(self.addr, [word >> 8, word & 0xFF] + list(data))
        self.ee.control(bool(acks[0]), t)
        if not all(acks) or len(acks) != len(data) + 3:
            assert not acks[0], f"control ACKed but data NACKed: {acks}"
            return False
        self.ee.write(word, data, now_ns(), wp)
        return True

    async def read(self, n, word=None):
        t = now_ns()
        await self.c.start()
        acks = [await self.c.write_byte(self.addr << 1)]
        if acks[0] and word is not None:
            acks += [await self.c.write_byte(word >> 8), await self.c.write_byte(word & 0xFF)]
            await self.c.restart()
            acks.append(await self.c.write_byte((self.addr << 1) | 1))
        elif acks[0]:
            await self.c.restart()
            acks.append(await self.c.write_byte((self.addr << 1) | 1))
        out = []
        if all(acks):
            out = [await self.c.read_byte(i < n - 1) for i in range(n)]
        await self.c.stop()
        self.ee.control(bool(acks[0]), t)
        if not acks[0]:
            return None
        assert all(acks), acks
        want = self.ee.read(n, word)
        assert out == want, f"read {[hex(x) for x in out]}, model {[hex(x) for x in want]}"
        return out

    async def poll(self, limit_ns=6_000_000):
        t0, n = now_ns(), 0
        while True:
            n += 1
            t = now_ns()
            acks = await self.c.write(self.addr, [])
            self.ee.control(bool(acks[0]), t)
            if acks[0]:
                return n
            assert now_ns() - t0 < limit_ns, "still busy"


async def ee_boot(dut, seed=256):
    rng = random.Random(seed)
    win = [rng.randrange(256) for _ in range(128)]
    b, words = await load(dut, EE_FW, fb=win)
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    await ClockCycles(dut.clk, 200)
    return b, bus, mon, Eeprom256(win), words


async def ee_window(b):
    return (await b.xfer([0x32, 0] + [0] * 128))[2:]


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_24c256_datasheet(dut):
    """400 kHz with the chip select pins at A2 A1 A0 = 101: 55h answers, 50h and 54h do
    not; byte write and ACK polling; a full 64-byte page; 70 bytes from 3F0h that wrap in
    their page; a write ended by a repeated START (dropped, assumption); WP high at the
    STOP (acknowledged, nothing written, no write cycle); WP set high during the data and
    low again before the STOP (written: WP is sampled at the STOP); A15 don't care;
    random, current and sequential reads, 7FFEh -> 0000h; the window against the model."""
    b, bus, mon, ee, words = await ee_boot(dut)
    gpi(b, 0b0101)
    c = Controller(bus, low_ns=1300, high_ns=1200, hold_ns=300)
    h = EeHost(c, ee, 0x55)
    mon.clear()
    assert (await c.write(0x50, [0, 0]))[0] is False
    assert (await c.write(0x54, [0, 0]))[0] is False
    assert await h.write(0x1234, [0xA5])
    assert await h.poll() >= 2
    assert await h.write(0x0040, list(range(0x40, 0x80)))
    await h.poll()
    assert await h.write(0x03F0, [(0xC0 + i) & 0xFF for i in range(70)])
    await h.poll()
    await c.start()                                       # repeated START: dropped
    for v in (0xAA, 0x00, 0x10, 0x11, 0x22):
        assert await c.write_byte(v)
    await c.restart()
    assert await c.write_byte(0xAB)
    v = await c.read_byte(False)
    await c.stop()
    ee.ptr = 0x0012
    assert v == ee.read(1)[0], hex(v)
    gpi(b, 0b1101)                                        # WP high
    assert await h.write(0x0020, [1, 2, 3], wp=True)
    assert (await c.write(0x55, []))[0], "busy after a write with WP high"
    t_wp = now_ns()

    async def wp_pulse():
        await Timer(30, unit="us")
        gpi(b, 0b1101)
        await Timer(20, unit="us")
        gpi(b, 0b0101)

    gpi(b, 0b0101)
    cocotb.start_soon(wp_pulse())
    assert await h.write(0x0024, list(range(10)))         # WP high only inside the data
    await h.poll()
    assert await h.write(0x8000 | 0x0050, [0x5A])          # A15 don't care
    await h.poll()
    assert await h.read(4, 0x0020) is not None
    assert await h.read(3) is not None                    # current address
    assert await h.read(5, 0x7FFE) is not None            # 7FFE 7FFF 0000 0001 0002
    assert await h.read(1, 0x0050) == [0x5A]
    got = await ee_window(b)
    assert got == ee.win, f"window differs at {[i for i in range(128) if got[i] != ee.win[i]][:8]}"
    cw = (await b.xfer([0x13, 0x01, 0, 0]))[2:]
    assert cw == [5, 1], cw                              # write cycles, WP drops
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    tvd = tvd_max(mon.ev)
    assert tvd <= 900, tvd
    dut._log.info(f"24LC256: {words} words; write cycle first ACK {min(ee.first_ack) / 1e3:.1f} to "
                  f"{max(ee.first_ack) / 1e3:.1f} us after the STOP (TWC 5 ms), NACKs "
                  f"{len(ee.busy_seen)}; tVD;DAT max {tvd:.0f} ns ({tvd / CLK_NS:.0f} clocks); "
                  f"bus {fmt_mins(mins)}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_24c256_linux_at24(dut):
    """100 kHz, the order of Linux at24 for a 24c256 with pagesize 64: probe's one-byte read
    at 0; 100 bytes at 1FD0h as two page-limited chunks (48 and 52 bytes), the second
    retried every 1.25 ms while the first one's write cycle runs; the read-back, retried
    while the second write cycle runs. Every NACK must fall inside 5 ms of the last STOP."""
    b, bus, mon, ee, words = await ee_boot(dut, seed=24)
    gpi(b, 0)
    c = Controller(bus, low_ns=4700, high_ns=5300, hold_ns=300, su_sta=4700, hd_sta=4000,
                   su_sto=4000, buf=4700)
    h = EeHost(c, ee, 0x50)
    log = []

    async def retry(op, what):
        t0, n = now_ns(), 0
        while True:
            n += 1
            ok = await op()
            if ok not in (None, False):
                log.append(f"{what}: {n} tries")
                return n
            await Timer(1250, unit="us")
            assert now_ns() - t0 < 25_000_000, f"{what}: -ETIMEDOUT"

    assert await retry(lambda: h.read(1, 0x0000), "probe read") == 1
    payload = [(0x30 + 7 * i) & 0xFF for i in range(100)]
    for off, n in ((0x1FD0, 48), (0x2000, 52)):
        await retry(lambda o=off, k=n: h.write(o, payload[o - 0x1FD0:o - 0x1FD0 + k]),
                    f"write {n}@{off:#x}")
    n = await retry(lambda: h.read(100, 0x1FD0), "read 100@0x1fd0")
    assert n >= 2, "the read-back should meet the second write cycle"
    assert sum(1 for x in log if not x.endswith(": 1 tries")) >= 2, log
    assert await ee_window(b) == ee.win
    # UM10204 Table 11, Standard-mode: the minimums on the bus and the chip's data valid
    # time (3.45 us; the datasheet's TAA is 3.5 us)
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs
    tvd = tvd_max(mon.ev)
    assert tvd <= SPEC["Sm"]["vd_dat"], f"tVD;DAT {tvd} ns"
    dut._log.info(f"24LC256 at24: {log}; NACKs at {[round(x / 1e3) for x in ee.busy_seen]} us "
                  f"after the write STOP; tVD;DAT max {tvd:.0f} ns (Sm limit {SPEC['Sm']['vd_dat']} ns); "
                  f"bus {fmt_mins(mins)}")


# ============================================================== MB85RS64V

PROT = {0: None, 1: 0x1800, 2: 0x1000, 3: 0x0000}       # BLOCK PROTECT


class Fram:
    """MB85RS64V behaviour (DS501-00015-4v0-E) over the firmware's 256-byte window."""

    def __init__(self, mem):
        self.mem = list(mem)
        self.sr = 0                       # WPEN, bits 6-4, BP1, BP0 (WEL kept apart)
        self.wel = False

    def status(self):
        return (self.sr & 0xFC) | (2 if self.wel else 0)

    def frame(self, data, wp=1, cut=False):
        """One /CS frame with these bytes on SI; returns the expected SO bytes (None where
        SO is not checked). cut: /CS rose inside the last byte."""
        op = data[0]
        full = data if not cut else data[:-1]
        out = [None] * len(data)
        if cut and len(data) == 1:
            return out                                      # inside the op-code
        if op == 0x06:
            self.wel = True
        elif op == 0x04:
            self.wel = False
        elif op == 0x05:
            out = [None] + [self.status()] * (len(data) - 1)
        elif op == 0x9F:
            ids = [0x04, 0x7F, 0x03, 0x02]
            out = [None] + [ids[i] if i < 4 else 0x00 for i in range(len(data) - 1)]
        elif op == 0x03 and len(full) >= 3:
            a = ((data[1] << 8) | data[2]) & 0x1FFF
            for i in range(3, len(data)):
                out[i] = self.mem[a & 0xFF]
                a = (a + 1) & 0x1FFF
        elif op == 0x02:
            if len(full) >= 3:
                a = ((data[1] << 8) | data[2]) & 0x1FFF
                lim = PROT[(self.sr >> 2) & 3]
                for v in full[3:]:
                    if self.wel and (lim is None or a < lim):
                        self.mem[a & 0xFF] = v
                    a = (a + 1) & 0x1FFF
            self.wel = False
        elif op == 0x01:
            if len(full) >= 2 and self.wel and not (self.sr & 0x80 and wp == 0):
                self.sr = full[1] & 0xFC
            self.wel = False
        return out


async def fram_boot(dut, mode=0, half=500_000):
    rng = random.Random(64)
    mem = [rng.randrange(256) for _ in range(256)]
    b, words = await load(dut, FR_FW, mem=mem)
    b.drive(6, 1)                                           # /WP high
    host = FlashHost(b, mode=mode, half=half, deselect=2_000_000)
    await ClockCycles(dut.clk, 200)
    return b, host, Fram(mem), words


async def fx(host, fr, data, wp=1, cut_bits=None):
    """Run a frame and check every SO byte the model gives."""
    want = fr.frame(data, wp=wp, cut=cut_bits is not None)
    got, driven, _, _ = await host.frame(data, cut_bits=cut_bits)
    for i, w in enumerate(want):
        if w is not None:
            assert got[i] == w and driven[i], f"{data[0]:02x} byte {i}: got {got[i]:02x}, want {w:02x}"
        elif i < (3 if data[0] in (0x02, 0x03) else 1) or data[0] in (0x06, 0x04, 0x01, 0x02):
            assert not driven[i], f"{data[0]:02x} byte {i}: SO driven while input"
    return got


async def fram_suite(dut, b, host, fr):
    await fx(host, fr, [0x9F, 0, 0, 0, 0, 0])            # RDID, then the last bit held
    await fx(host, fr, [0x05, 0, 0])
    await fx(host, fr, [0x02, 0x00, 0x10, 0x11, 0x22])   # no WREN: not written
    await fx(host, fr, [0x03, 0x00, 0x10, 0, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x05, 0])                        # WEL 1
    await fx(host, fr, [0x02, 0x00, 0x10] + list(range(0x30, 0x40)))
    await fx(host, fr, [0x05, 0])                        # WEL reset at the CS rise
    await fx(host, fr, [0x03, 0xE0, 0x10] + [0] * 16)    # upper 3 bits ignored
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x02, 0x1F, 0xFE, 0xA1, 0xA2, 0xA3, 0xA4])   # 1FFE 1FFF 0000 0001
    await fx(host, fr, [0x03, 0x1F, 0xFD, 0, 0, 0, 0, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x02, 0x00, 0x40, 0x55, 0x66], cut_bits=5)   # cut data byte
    await fx(host, fr, [0x03, 0x00, 0x40, 0, 0])
    await fx(host, fr, [0x06], cut_bits=6)               # cut op-code: nothing
    await fx(host, fr, [0x05, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x01, 0x04])                     # BP = 01: 1800h-1FFFh
    await fx(host, fr, [0x05, 0, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x02, 0x17, 0xFE, 1, 2, 3, 4])   # 17FE 17FF written, 1800 1801 not
    await fx(host, fr, [0x03, 0x17, 0xFE, 0, 0, 0, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x01, 0x8C])                     # WPEN, BP = 11 (all)
    await fx(host, fr, [0x06])
    b.drive(6, 0)                                        # /WP low: status protected
    await fx(host, fr, [0x01, 0x00], wp=0)
    await fx(host, fr, [0x05, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x02, 0x00, 0x70, 9, 9])         # all protected
    b.drive(6, 1)
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x01, 0x70])                     # WP high: written; bits 6-4 kept
    await fx(host, fr, [0x05, 0, 0])
    await fx(host, fr, [0x06])
    await fx(host, fr, [0x04])                           # WRDI
    await fx(host, fr, [0x05, 0])
    await fx(host, fr, [0x03, 0x00, 0x00] + [0] * 8)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_fram_ops(dut):
    """Mode 0 at 1 MHz: RDID (then SO holds the last bit), RDSR repeated, WRITE without
    WREN, WREN/WRDI, WRITE and READ with the upper address bits ignored and the roll-over
    from 1FFFh, a data byte cut by /CS (not written), an op-code cut by /CS (nothing),
    WRSR with block protect 01 and 11, WPEN with /WP low and high, bits 6-4 kept; SO only
    changes while SCK is low and is released while data is input; the whole array."""
    b, host, fr, words = await fram_boot(dut)
    t0 = now_ns() * 1000
    await fram_suite(dut, b, host, fr)
    bad, lat, margin = host.do_timing(t0, now_ns() * 1000)
    assert not bad, f"SO changed while SCK high at {bad[:3]}"
    got = await chip_array(b)
    assert got == fr.mem, f"array differs at {[i for i in range(256) if got[i] != fr.mem[i]][:8]}"
    dut._log.info(f"FRAM mode 0 1 MHz: {words} words; SO change at most {lat:.0f} ns after the "
                  f"SCK fall ({lat / CLK_NS:.0f} clocks; tODV 20 ns at 20 MHz), at least "
                  f"{margin:.0f} ns before the sampling rise")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_fram_mode3_speed(dut):
    """The same suite in mode 3 at 1 MHz, then (mode 0) RDID, WREN, a 4-byte WRITE and a
    READ around it at rising SCK rates until one fails: the fastest rate where all work."""
    b, host, fr, words = await fram_boot(dut, mode=3)
    t0 = now_ns() * 1000
    await fram_suite(dut, b, host, fr)
    bad, lat, margin = host.do_timing(t0, now_ns() * 1000)
    assert not bad, f"mode 3: SO changed while SCK high at {bad[:3]}"
    host.stop()
    rows, best = [], None
    for half in (500_000, 470_000, 450_000, 430_000, 400_000, 360_000):
        h2 = FlashHost(b, mode=0, half=half, deselect=2_000_000)
        ok = True
        try:
            fr2 = Fram(await chip_array(b))
            fr2.sr = fr.sr
            await fx(h2, fr2, [0x9F, 0, 0, 0, 0])
            await fx(h2, fr2, [0x06])
            await fx(h2, fr2, [0x02, 0x00, 0x90, 0x5A, 0xA5, half & 0xFF, 0x3C])
            await fx(h2, fr2, [0x03, 0x00, 0x8F, 0, 0, 0, 0, 0, 0])
        except AssertionError:
            ok = False
        h2.stop()
        rows.append((round(1e6 / (2 * half), 2), ok))
        if ok:
            best = half
        else:
            break
    assert best is not None and best <= 500_000, rows
    assert best == 400_000 and rows[-1] == (1.39, False), rows   # docs/eeprom256_fram.md: 1.25 MHz right, 1.39 MHz wrong
    dut._log.info(f"FRAM mode 3 1 MHz: SO at most {lat:.0f} ns after the fall, {margin:.0f} ns "
                  f"before the rise; speed (MHz, pass): {rows}")
