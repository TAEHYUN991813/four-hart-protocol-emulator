# 칩을 I2C target / SPI device로 돌려 기능과 GPI skew N에 따른 응답 edge 이동을 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Runs at RTL and at gate level: the stimulus is aligned to the hart slot from the clock
(hart_slot.py), checked against u_core.slot on the RTL only.

Run from a copy of this folder:  make COCOTB_TEST_MODULES=test_device
Latencies are printed as 'LAT ...' lines, bus edge to bus edge, in clocks.
"""
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, ReadOnly
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402
sys.path.insert(0, HERE)
from hart_slot import align as slot_align, note_xfer  # noqa: E402

CLK_PS = 20000
TICK = 2  # clocks per tick
HOST_HALF = 5
SCK, MOSI, MISO, CS = 2, 3, 4, 5
SCL, SDA = 6, 7
I2C_STEP = 4
RESET_REGS = [0xA5, 0x5A, 0xC3, 0x3C]


def clocks_now():
    return get_sim_time("ps") / CLK_PS


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00000010
        self.oe = 0
        self.out = 0
        self.soft_reset_ps = None  # end of the last soft reset transfer (hart_slot.py)

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.ext_oe.value = 0
        dut.ext_out.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)

    def gpi(self, n):
        self.ui = (self.ui & 0x07) | ((n & 0x1F) << 3)
        self.dut.ui_in.value = self.ui

    def drive(self, pin, level):
        """Drive a chip pin from the test side. None releases it (pull-up)."""
        mask = 1 << pin
        if level is None:
            self.oe &= ~mask
        else:
            self.oe |= mask
            self.out = (self.out & ~mask) | (mask if level else 0)
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def level(self, pin):
        return int(getattr(self.dut, f"p{pin}").value)

    async def host_xfer(self, data):
        """Chip host SPI on ui_in[2:0]."""
        dut = self.dut

        async def half():
            dut.ui_in.value = self.ui
            await ClockCycles(dut.clk, HOST_HALF)

        self.ui &= ~2
        await half()
        for byte in data:
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                await half()
                self.ui |= 1
                await half()
                self.ui &= ~1
                await half()
        self.ui |= 2
        await half()
        note_xfer(self, data)

    async def run_program(self, name, defines=None):
        with open(os.path.join(HERE, "..", "firmware", name), encoding="utf8") as f:
            words, labels = assemble(f.read(), defines)
        await self.host_xfer([0x01, 0])
        data = [0x10, 0]
        for w in words:
            data += [w >> 8, w & 0xFF]
        await self.host_xfer(data)
        await self.host_xfer([0x02, labels.get("hart1", 0)])
        await self.host_xfer([0x01, 4])
        await self.host_xfer([0x01, 1])
        await ClockCycles(self.dut.clk, 50)

    async def align(self, parity=0):
        """Return just after a falling clock edge whose next rising edge runs hart `parity`."""
        await slot_align(self, parity, CLK_PS)

    async def wait(self, clocks):
        await ClockCycles(self.dut.clk, clocks, rising=False)


class EdgeLog:
    """Times (in clocks) of a bus line's falls and of a response signal's changes."""

    def __init__(self, ref, resp, bit=None):
        self.ref_falls, self.resp = [], []
        self.cut = None  # ignore response edges after this time
        cocotb.start_soon(self._ref(ref))
        cocotb.start_soon(self._resp(resp, bit))

    async def _ref(self, sig):
        last = int(sig.value)
        while True:
            await Edge(sig)
            v = int(sig.value)
            if last == 1 and v == 0:
                self.ref_falls.append(clocks_now())
            last = v

    async def _resp(self, sig, bit):
        get = (lambda: int(sig.value)) if bit is None else (lambda: (int(sig.value) >> bit) & 1)
        last = get()
        while True:
            await Edge(sig)
            await ReadOnly()
            v = get()
            if v != last:
                self.resp.append(clocks_now())
            last = v

    def clear(self):
        self.ref_falls.clear()
        self.resp.clear()
        self.cut = None

    def latencies(self):
        out = []
        for t in self.resp:
            if self.cut is not None and t > self.cut:
                continue
            before = [f for f in self.ref_falls if f <= t]
            if before:
                out.append(round(t - before[-1], 3))
        return out


# ---------------------------------------------------------------- SPI device

async def spi_xfer(b, data, half, log=None):
    """Mode 0 master on P2..P5. Returns MISO bytes sampled at each SCK rise."""
    b.drive(SCK, 0)
    b.drive(CS, 0)
    rx = []
    for byte in data:
        v = 0
        for bit in range(7, -1, -1):
            b.drive(MOSI, (byte >> bit) & 1)
            await b.wait(half)
            v = (v << 1) | b.level(MISO)
            b.drive(SCK, 1)
            await b.wait(half)
            b.drive(SCK, 0)
        rx.append(v)
    await b.wait(half)
    b.drive(CS, 1)
    if log is not None:
        log.cut = clocks_now()
    await b.wait(400)  # longer than TMO (64 ticks)
    return rx


async def spi_setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    await b.run_program("spi_device.pe")
    return b


async def spi_read_lat(b, log, n, half, parity, nbytes=4):
    b.gpi(n)
    await b.align(parity)
    log.clear()
    rx = await spi_xfer(b, [0x80] + [0] * nbytes, half, log)
    return rx[1:], log.latencies()


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_rw(dut):
    b = await spi_setup(dut)
    half = 100
    got = (await spi_xfer(b, [0x80, 0, 0, 0, 0, 0], half))[1:]
    assert got == RESET_REGS + [RESET_REGS[0]], f"reset values {got}"
    for n in (0, 15, 31):
        b.gpi(n)
        data = [0x12 ^ n, 0xFE, 0x70 + n, 0x81]
        await spi_xfer(b, [0x00] + data, half)
        got = (await spi_xfer(b, [0x80, 0, 0, 0, 0, 0], half))[1:]
        assert got == data + [data[0]], f"N={n}: {got}"
        await spi_xfer(b, [0x00] + RESET_REGS, half)
    dut._log.info("SPI device write/read PASS for N = 0, 15, 31")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_skew(dut):
    """Each MISO change moves by exactly N ticks."""
    b = await spi_setup(dut)
    log = EdgeLog(dut.p2, dut.p4)
    half = 100
    base = {}
    for parity in (0, 1):
        for n in (0, 1, 7, 16, 31):
            rx, lat = await spi_read_lat(b, log, n, half, parity)
            assert rx == RESET_REGS, f"N={n}: {rx}"
            body = lat
            assert len(set(body)) == 1, f"N={n} parity={parity}: latencies vary {body}"
            if n == 0:
                base[parity] = body[0]
            shift = body[0] - base[parity]
            dut._log.info(f"LAT spi parity={parity} N={n} fall->MISO {body[0]} clk "
                          f"(shift {shift} clk, {len(body)} edges)")
            assert shift == n * TICK, f"N={n}: shift {shift} != {n * TICK}"
    dut._log.info(f"LAT spi N=0 fall->MISO min {min(base.values())} max {max(base.values())} clk")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_max_sck(dut):
    """Smallest SCK half period (clocks) that still reads and writes correctly at N = 0."""
    b = await spi_setup(dut)
    b.gpi(0)
    best = None
    for half in range(16, 3, -1):
        ok = True
        for parity in (0, 1):
            await b.align(parity)
            data = [(0x3C + half) & 0xFF, 0x96, 0x55 ^ half, 0xA0 + parity]
            await spi_xfer(b, [0x00] + data, half)
            await b.align(parity)
            got = (await spi_xfer(b, [0x80, 0, 0, 0, 0], half))[1:]
            ok &= got == data
        dut._log.info(f"LAT spi half={half} clk ({50 / (2 * half):.2f} MHz) {'pass' if ok else 'FAIL'}")
        if not ok:
            break
        best = half
    dut._log.info(f"LAT spi max SCK: half {best} clk = {50 / (2 * best):.2f} MHz")
    assert best is not None and best <= 12


# ---------------------------------------------------------------- I2C target

class I2CHost:
    """Open-drain master on P6/P7. Times in clocks; SDA changes `hold` clocks after SCL falls."""

    def __init__(self, b, low, high, hold):
        self.b, self.low, self.high, self.hold = b, low, high, hold

    def sda(self, v):
        self.b.drive(SDA, None if v else 0)

    def scl(self, v):
        self.b.drive(SCL, None if v else 0)

    async def start(self):
        self.sda(1)
        self.scl(1)
        await self.b.wait(self.high)
        self.sda(0)
        await self.b.wait(self.high)
        self.scl(0)

    async def restart(self):
        await self.b.wait(self.hold)
        self.sda(1)
        await self.b.wait(self.low - self.hold)
        self.scl(1)
        await self.b.wait(self.high)
        self.sda(0)
        await self.b.wait(self.high)
        self.scl(0)

    async def stop(self):
        await self.b.wait(self.hold)
        self.sda(0)
        await self.b.wait(self.low - self.hold)
        self.scl(1)
        await self.b.wait(self.high)
        self.sda(1)
        await self.b.wait(self.high)

    async def clock(self, bit):
        """One SCL pulse starting with SCL low. Returns SDA sampled at the rise."""
        await self.b.wait(self.hold)
        self.sda(bit)
        await self.b.wait(self.low - self.hold)
        got = self.b.level(SDA)
        self.scl(1)
        await self.b.wait(self.high)
        self.scl(0)
        return got

    async def write(self, byte):
        for i in range(7, -1, -1):
            await self.clock((byte >> i) & 1)
        return await self.clock(1) == 0  # ACK

    async def read(self, ack):
        v = 0
        for _ in range(8):
            v = (v << 1) | await self.clock(1)
        await self.clock(0 if ack else 1)
        return v

    async def write_regs(self, ptr, data, addr=0x42):
        await self.start()
        acks = [await self.write(addr << 1), await self.write(ptr)]
        for d in data:
            acks.append(await self.write(d))
        await self.stop()
        await self.b.wait(100)
        return acks

    async def read_regs(self, ptr, n, addr=0x42):
        await self.start()
        acks = []
        if ptr is not None:
            acks.append(await self.write(addr << 1))
            acks.append(await self.write(ptr))
            await self.restart()
        acks.append(await self.write((addr << 1) | 1))
        out = [await self.read(i < n - 1) for i in range(n)]
        await self.stop()
        await self.b.wait(100)
        return acks, out


async def i2c_setup(dut, defines=None):
    b = Bench(dut)
    await b.start()
    await b.run_program("i2c_target.pe", defines)
    return b


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_rw(dut):
    b = await i2c_setup(dut)
    for name, low, high in (("100k", 250, 230), ("400k", 64, 32)):
        h = I2CHost(b, low, high, hold=8)
        b.gpi(0)
        acks, got = await h.read_regs(0, 4)
        assert all(acks) and got == RESET_REGS, f"{name} reset read {acks} {got}"
        assert all(await h.write_regs(1, [0x11, 0x22]))
        acks, got = await h.read_regs(0, 5)
        assert all(acks) and got == [0xA5, 0x11, 0x22, 0x3C, 0xA5], f"{name} {got}"
        # Current pointer read (no pointer byte): pointer is 1 after 5 reads from 0 -> wraps to 1.
        acks, got = await h.read_regs(None, 2)
        assert all(acks) and got == [0x11, 0x22], f"{name} current read {got}"
        acks = await h.write_regs(2, [0x77], addr=0x33)
        assert not acks[0], "wrong address must not ACK"
        assert all(await h.write_regs(0, RESET_REGS))
        dut._log.info(f"I2C target {name} write/read/pointer/wrong address PASS")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_skew(dut):
    """Each target SDA change moves by exactly N x STEP ticks."""
    b = await i2c_setup(dut)
    log = EdgeLog(dut.p6, dut.uio_oe, bit=SDA)
    h = I2CHost(b, low=320, high=320, hold=8)
    base = {}
    for parity in (0, 1):
        for n in (0, 1, 8, 31):
            b.gpi(n)
            await b.align(parity)
            log.clear()
            assert all(await h.write_regs(0, [0x96, 0x69, 0x0F, 0xF0]))
            acks, got = await h.read_regs(0, 4)
            assert all(acks) and got == [0x96, 0x69, 0x0F, 0xF0], f"N={n}: {got}"
            lat = log.latencies()
            if n == 0:
                base[parity] = lat
                dut._log.info(f"LAT i2c parity={parity} N=0 SCL fall->SDA oe edges: {lat}")
            assert len(lat) == len(base[parity]), f"N={n}: edge count {len(lat)}"
            shifts = {round(a - z, 3) for a, z in zip(lat, base[parity])}
            dut._log.info(f"LAT i2c parity={parity} N={n} shifts {sorted(shifts)} clk ({len(lat)} edges)")
            assert shifts == {n * I2C_STEP * TICK}, f"N={n}: {shifts}"
    allbase = base[0] + base[1]
    dut._log.info(f"LAT i2c N=0 SCL fall->SDA min {min(allbase)} max {max(allbase)} clk")
    assert all(await h.write_regs(0, RESET_REGS))


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_max_speed(dut):
    """Fastest symmetric SCL (N = 0) that still writes and reads correctly."""
    b = await i2c_setup(dut)
    b.gpi(0)
    best = None
    for half in (120, 100, 80, 70, 60, 50, 40, 32, 28, 24):
        h = I2CHost(b, low=half, high=half, hold=2)
        ok = True
        for parity in (0, 1):
            await b.align(parity)
            data = [half, 0xA5 ^ half, 0x5A, parity]
            ok &= all(await h.write_regs(0, data))
            await b.align(parity)
            acks, got = await h.read_regs(0, 4)
            ok &= all(acks) and got == data
            if not ok:
                break
        dut._log.info(f"LAT i2c half={half} clk ({50000 / (2 * half):.0f} kHz) {'pass' if ok else 'FAIL'}")
        if not ok:
            break
        best = half
    dut._log.info(f"LAT i2c max SCL: half {best} clk = {50000 / (2 * best):.0f} kHz")
    assert best is not None and best <= 120


# ------------------------------------------------- KD240 host speeds, N sweep

@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_kd240_sweep(dut):
    """SCK 585.9 kHz (half 853 ns = 42.7 clk at 50 MHz, rounded to 43): read result per N. Writes do not depend on N."""
    b = await spi_setup(dut)
    half = 43
    passed = []
    for n in range(32):
        b.gpi(n)
        data = [0x5A ^ n, 0xA5, 0x0F ^ n, 0xF0]
        await b.align(0)
        await spi_xfer(b, [0x00] + data, half)
        await b.align(0)
        got = (await spi_xfer(b, [0x80, 0, 0, 0, 0], half))[1:]
        b.gpi(0)
        await b.align(0)
        check = (await spi_xfer(b, [0x80, 0, 0, 0, 0], half))[1:]
        dut._log.info(f"LAT spi586k N={n} read {'pass' if got == data else 'FAIL'} "
                      f"(write check at N=0 {'pass' if check == data else 'FAIL'}) got {[hex(x) for x in got]}")
        assert check == data, f"N={n}: write or state broken, {check}"
        if got == data:
            passed.append(n)
    dut._log.info(f"LAT spi586k read pass N = {passed}")
    assert 0 in passed


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_kd240_sweep(dut):
    """AXI IIC 100 kHz shape (SCL low 4.7 us = 235 clk, high 4.0 us = 200 clk at 50 MHz): result per N."""
    b = await i2c_setup(dut)
    h = I2CHost(b, low=235, high=200, hold=15)
    passed = []
    for n in range(32):
        b.gpi(n)
        data = [0x5A ^ n, 0xA5, 0x0F ^ n, 0xF0]
        await b.align(0)
        wacks = await h.write_regs(0, data)
        acks, got = await h.read_regs(0, 4)
        ok = all(wacks) and all(acks) and got == data
        dut._log.info(f"LAT i2c100k N={n} {'pass' if ok else 'FAIL'} wack {wacks} rack {acks} "
                      f"got {[hex(x) for x in got]}")
        if ok:
            passed.append(n)
        if not ok:
            # Return the target to idle: clock out a few bytes, then STOP.
            for _ in range(2):
                await h.read(False)
            await h.stop()
            await b.wait(500)
    dut._log.info(f"LAT i2c100k pass N = {passed}")
    assert 0 in passed
