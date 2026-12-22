# 예측 발사기(pe_pel)와 plaunch/pelsel 명령, MISO 를 발사기로 내는 SPI device 펌웨어를 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Pins only, so it also runs at gate level.  Run from a copy of this folder:  make COCOTB_TEST_MODULES=test_pel

The device SPI host (P2..P5) runs from Timer() at 585.9 kHz (half period 853.333 ns,
42.67 clocks), so its edges drift through every clock phase.  MISO changes are logged
with picosecond times and compared with 'next SCK fall + off' to within one clock.
"""
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402

CLK_PS = 20000
HOST_HALF = 5
SCK, MOSI, MISO, CS = 2, 3, 4, 5
RESET_REGS = [0xA5, 0x5A, 0xC3, 0x3C]
HALF_PS = 853333  # 585.9 kHz: period 85.33 clocks
PERIOD_CLK = 2 * HALF_PS / CLK_PS


def off_clk(n):
    """Launch offset the firmware derives from GPI N."""
    return (n - 16) * 4


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00000010
        self.oe = 0
        self.out = 0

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
        """Chip host SPI on ui_in[2:0]. Returns the MISO bytes."""
        dut = self.dut
        rx = []

        async def half():
            dut.ui_in.value = self.ui
            await ClockCycles(dut.clk, HOST_HALF)

        self.ui &= ~2
        await half()
        for byte in data:
            v = 0
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                await half()
                v = (v << 1) | (int(dut.uo_out.value) & 1)
                self.ui |= 1
                await half()
                self.ui &= ~1
                await half()
            rx.append(v)
        self.ui |= 2
        await half()
        return rx

    async def load(self, words, hart1=0):
        await self.host_xfer([0x01, 0])
        data = [0x10, 0]
        for w in words:
            data += [w >> 8, w & 0xFF]
        await self.host_xfer(data)
        await self.host_xfer([0x02, hart1])
        await self.host_xfer([0x01, 4])
        await self.host_xfer([0x01, 1])
        await ClockCycles(self.dut.clk, 50)

    async def run_program(self, name):
        with open(os.path.join(HERE, "..", "firmware", name), encoding="utf8") as f:
            words, labels = assemble(f.read())
        await self.load(words, labels.get("hart1", 0))

    async def run_text(self, text):
        words, labels = assemble(text)
        await self.load(words, labels.get("hart1", 0))

    async def status(self):
        """(locked, err, raw status bytes)."""
        s = (await self.host_xfer([0x03, 0, 0, 0, 0, 0, 0]))[1:]
        return (s[0] >> 2) & 1, s[4] >> 7, s

    async def period(self):
        """Launcher period estimate in clocks (8.8 fixed point, integer part mod 256)."""
        hi, lo = (await self.host_xfer([0x34, 0, 0]))[1:]
        return hi + lo / 256.0

    async def wait(self, clocks):
        await ClockCycles(self.dut.clk, clocks, rising=False)


class PinLog:
    """Picosecond times and new values of every change of one bus line."""

    def __init__(self, sig):
        self.events = []
        self.init = int(sig.value)
        cocotb.start_soon(self._run(sig))

    async def _run(self, sig):
        last = int(sig.value)
        while True:
            await Edge(sig)
            await ReadOnly()
            v = int(sig.value)
            if v != last:
                self.events.append((get_sim_time("ps"), v))
            last = v

    def clear(self):
        self.events.clear()

    def value_at(self, t):
        v = self.init if not self.events else None
        for ts, nv in self.events:
            if ts > t:
                break
            v = nv
        if v is None:  # before the first logged change: the value the first change left
            v = 1 - self.events[0][1]
        return v

    def changes_in(self, lo, hi):
        return [(ts, v) for ts, v in self.events if lo <= ts <= hi]


# ---------------------------------------------------------------- device SPI host

async def dev_xfer(b, data, half_ps=HALF_PS):
    """Mode 0 master on P2..P5 driven from Timer(). Returns (MISO bytes sampled at each
    SCK rise, picosecond time of every SCK fall)."""
    b.drive(SCK, 0)
    b.drive(CS, 0)
    await Timer(half_ps, unit="ps")
    rx, falls = [], []
    for byte in data:
        v = 0
        for bit in range(7, -1, -1):
            b.drive(MOSI, (byte >> bit) & 1)
            await Timer(half_ps, unit="ps")
            v = (v << 1) | b.level(MISO)
            b.drive(SCK, 1)
            await Timer(half_ps, unit="ps")
            b.drive(SCK, 0)
            falls.append(get_sim_time("ps"))
        rx.append(v)
    await Timer(half_ps, unit="ps")
    b.drive(CS, 1)
    await b.wait(400)  # longer than TMO (64 ticks)
    return rx, falls


async def dev_setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    await b.run_program("spi_device_pel.pe")
    # One 5-byte transfer gives the launcher the 34 SCK falls it needs to lock.
    b.gpi(16)
    await dev_xfer(b, [0x00] + RESET_REGS)
    return b


def check_read(dut, log, falls, regs, off, tag):
    """Every bit 6..0 of each data byte must appear on MISO at the SCK fall before it
    plus off clocks, within one clock, and no other change may sit in that window."""
    worst = 0.0
    nedge = 0
    for m in range(1, 5):
        byte = regs[m - 1]
        for k in range(6, -1, -1):
            bit = (byte >> k) & 1
            prev = (byte >> (k + 1)) & 1
            t_exp = falls[8 * m + 6 - k] + off * CLK_PS
            win = log.changes_in(t_exp - CLK_PS, t_exp + CLK_PS)
            if bit != prev:
                assert len(win) == 1 and win[0][1] == bit, \
                    f"{tag} byte{m} bit{k}: expected one change to {bit} at {t_exp / 1000:.1f} ns, got {win}"
                e = (win[0][0] - t_exp) / 1000.0
                worst = max(worst, abs(e))
                nedge += 1
            else:
                assert not win, f"{tag} byte{m} bit{k}: unexpected change {win} near {t_exp / 1000:.1f} ns"
            assert log.value_at(t_exp + 30000) == bit, f"{tag} byte{m} bit{k}: MISO != {bit} after the launch"
    dut._log.info(f"PEL {tag}: {nedge} launched edges, worst |error| {worst:.2f} ns")
    return worst


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pel_spi_device_rw(dut):
    """N = 16 (off 0): the host, sampling at SCK rise, reads what it wrote; no launch error."""
    b = await dev_setup(dut)
    b.gpi(16)
    got, _ = await dev_xfer(b, [0x80, 0, 0, 0, 0, 0])
    assert got[1:] == RESET_REGS + [RESET_REGS[0]], f"reset values {got[1:]}"
    for data in ([0x12, 0xFE, 0x70, 0x81], [0x00, 0xFF, 0x55, 0xAA]):
        await dev_xfer(b, [0x00] + data)
        got, _ = await dev_xfer(b, [0x80, 0, 0, 0, 0, 0])
        assert got[1:] == data + [data[0]], f"{got[1:]}"
    await dev_xfer(b, [0x00] + RESET_REGS)
    locked, err, s = await b.status()
    assert err == 0, f"launch error flagged: {s}"
    per = await b.period()
    dut._log.info(f"PEL period estimate {per:.4f} clk (host {PERIOD_CLK:.4f})")
    assert abs(per - PERIOD_CLK) < 0.1, f"period estimate {per}"
    dut._log.info("PEL SPI device write/read PASS at N = 16")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_spi_device_sweep(dut):
    """Every N: MISO bits 6..0 change at the next SCK fall + (N - 16) * 4 clocks, within one clock."""
    b = await dev_setup(dut)
    log = PinLog(dut.p4)
    regs = [0x96, 0x69, 0x0F, 0xF0]
    b.gpi(16)
    await dev_xfer(b, [0x00] + regs)
    host_ok, worst = [], 0.0
    for n in range(32):
        b.gpi(n)
        log.clear()
        got, falls = await dev_xfer(b, [0x80, 0, 0, 0, 0])
        worst = max(worst, check_read(dut, log, falls, regs, off_clk(n), f"N={n} off={off_clk(n):+d}"))
        if got[1:] == regs:
            host_ok.append(n)
        dut._log.info(f"PEL N={n} off={off_clk(n):+d} clk host read {'pass' if got[1:] == regs else 'differs'} {[hex(x) for x in got[1:]]}")
    locked, err, s = await b.status()
    assert err == 0, f"launch error flagged: {s}"
    dut._log.info(f"PEL sweep: host read pass N = {host_ok}; worst launch error {worst:.2f} ns")
    assert 16 in host_ok
    # The valid window is contiguous: a bit launched more than half a period early or late
    # misses the host's sampling edge.
    assert host_ok == list(range(host_ok[0], host_ok[-1] + 1)), host_ok
    assert worst <= 20.0


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pel_spi_device_long_pause(dut):
    """A host pause longer than the 16-bit edge timer (1.3 ms) is a gap: the lock returns at the
    first SCK fall and the read is still right."""
    b = await dev_setup(dut)
    log = PinLog(dut.p4)
    b.gpi(20)
    await Timer(2, unit="ms")
    log.clear()
    got, falls = await dev_xfer(b, [0x80, 0, 0, 0, 0])
    assert got[1:] == RESET_REGS, got
    check_read(dut, log, falls, RESET_REGS, off_clk(20), "after 2 ms pause")
    locked, err, s = await b.status()
    assert err == 0, f"launch error flagged: {s}"
    dut._log.info("PEL long pause PASS")


# ---------------------------------------------------------------- plaunch directly

DIRECT = """
.equ SCK, 2
.equ OUT, 4
        pelsel SCK, 0
        low OUT
        tset 2000               ; 4000 clocks: more than the 34 falls the lock needs
        twait
loop:   plaunch OUT, 1, 0       ; rise on the predicted fall
        plaunch OUT, 0, 20      ; stalls until the rise fired, then that fall + 20
        jmp loop
"""


class SckGen:
    """Free running 585.9 kHz clock on P2 that can be paused with SCK low."""

    def __init__(self, b):
        self.b = b
        self.run = True
        self.falls = []
        cocotb.start_soon(self._go())

    async def _go(self):
        while True:
            if self.run:
                self.b.drive(SCK, 1)
                await Timer(HALF_PS, unit="ps")
                self.b.drive(SCK, 0)
                self.falls.append(get_sim_time("ps"))
                await Timer(HALF_PS, unit="ps")
            else:
                await Timer(HALF_PS, unit="ps")


def match_edges(dut, events, falls, tag):
    """One pulse per SCK fall: the rise on falls[i], the fall on falls[i] + 20 clocks.

    The second plaunch is armed right after the rise fired, before the launcher has seen
    that fall through the synchronizer, so the fall it predicts is still the same one.
    Returns the worst |error| in ns."""
    worst = 0.0
    if events and events[0][1] == 0:
        events = events[1:]  # the log may start between a rise and its fall
    assert events, f"{tag}: no launch logged"
    i0 = min(range(len(falls)), key=lambda i: abs(falls[i] - events[0][0]))
    for j, (t, v) in enumerate(events):
        exp_v = 1 - (j & 1)
        assert v == exp_v, f"{tag}: change {j} is {v}, expected {exp_v}"
        t_exp = falls[i0 + j // 2] + (0 if v else 20) * CLK_PS
        e = (t - t_exp) / 1000.0
        assert abs(e) <= 20.0, f"{tag}: change {j} at {t / 1000:.1f} ns is {e:+.1f} ns from the edge"
        worst = max(worst, abs(e))
    dut._log.info(f"PEL {tag}: {len(events)} launches, worst |error| {worst:.2f} ns")
    return worst


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pel_direct(dut):
    """plaunch pairs: busy stall, lock/err/period in STATUS and PEL_R, host stop, relock, soft reset."""
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(MOSI, 0)
    b.drive(SCK, 0)
    sck = SckGen(b)
    log = PinLog(dut.p4)
    await b.run_text(DIRECT)
    await Timer(60, unit="us")  # lock (34 falls, 58 us) plus the program's 80 us wait
    await Timer(40, unit="us")
    log.clear()
    await Timer(50, unit="us")  # about 29 periods of launches
    locked, err, s = await b.status()
    assert locked == 1 and err == 0, f"status {s}"
    per = await b.period()
    assert abs(per - PERIOD_CLK) < 0.1, f"period estimate {per}"
    dut._log.info(f"PEL direct: locked, err 0, period {per:.4f} clk")
    events = list(log.events)
    assert len(events) >= 40, len(events)
    match_edges(dut, events, sck.falls, "direct running")

    # Host stops: the launches already reserved may fire, then nothing; the next arm sets err.
    sck.run = False
    t_stop = get_sim_time("ps")
    await Timer(5 * 2 * HALF_PS, unit="ps")
    late = [t for t, _ in log.events if t > t_stop + 2 * 2 * HALF_PS]
    assert not late, f"launch after the host stopped: {late}"
    locked, err, s = await b.status()
    assert locked == 0 and err == 1, f"status after stop {s}"
    dut._log.info("PEL direct: host stop -> locked 0, err 1, no late launch")

    # Host resumes: the lock returns at the first fall (period kept), launches resume, err stays.
    sck.run = True
    await Timer(30, unit="us")
    log.clear()
    await Timer(30, unit="us")
    locked, err, s = await b.status()
    assert locked == 1 and err == 1, f"status after resume {s}"
    events = list(log.events)
    assert len(events) >= 20, len(events)
    match_edges(dut, events, sck.falls, "direct resumed")

    # Soft reset clears err; the program relearns and launches again.
    await b.run_text(DIRECT)
    locked, err, s = await b.status()
    assert err == 0, f"err after soft reset {s}"
    await Timer(100, unit="us")
    log.clear()
    await Timer(30, unit="us")
    locked, err, s = await b.status()
    assert locked == 1 and err == 0, f"status after restart {s}"
    assert len(log.events) >= 20
    dut._log.info("PEL direct: soft reset cleared err, launches resumed")
