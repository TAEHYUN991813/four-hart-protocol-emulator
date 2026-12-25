# 일반화 SPI 마스터(spi_master_gen.pe)와 SPI device(spi_device_gen.pe)를 모드 정의로 쓴 상대 모델에 물려 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Runs at RTL and at gate level: the device timing tests align to the hart slot from the
clock (hart_slot.py), checked against u_core.slot on the RTL only.

The partner models are written from the SPI mode definitions, not from the firmware:
CPOL is the SCK level while CS is high; with CPHA = 0 a side puts its first bit out when
CS falls and the next bit on every trailing edge, and both sides sample on the leading
edges; with CPHA = 1 data change on leading edges and are sampled on trailing edges.
Speed results are printed as 'LAT ...' lines.

Environment variables SPI_MASTER_FW and SPI_DEVICE_FW select other firmware files.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from hart_slot import align as slot_align  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
from test_device import EdgeLog  # noqa: E402

MASTER_FW = os.environ.get("SPI_MASTER_FW", "spi_master_gen.pe")
DEVICE_FW = os.environ.get("SPI_DEVICE_FW", "spi_device_gen.pe")
TICK = 2  # clocks per tick

# Master pins and settings (firmware/spi_master_gen.pe)
M_SCK, M_MOSI, M_MISO, M_CS = 0, 1, 2, 3
FILL, NORX, KEEP = 0x80, 0x40, 0x20

# Device pins (firmware/spi_device_gen.pe)
D_SCK, D_MOSI, D_MISO, D_CS = 2, 3, 4, 5
D_TMO = 64  # ticks


def now():
    return get_sim_time("ps") / CLK_PS


def since(t0):
    """Clocks from t0 to now, rounded to 1/1000 clock: late in a long run the float time
    carries noise of about 1e-10 clock, and the waveform checks compare exact values."""
    return round(now() - t0, 3)


class SpiBench(Bench):
    def gpi(self, n):
        self.ui = (self.ui & 0x07) | ((n & 0x1F) << 3)
        self.dut.ui_in.value = self.ui

    async def wait(self, clocks):
        await ClockCycles(self.dut.clk, clocks, rising=False)

    async def align(self, parity=0):
        """Return just after a falling clock edge whose next rising edge runs hart `parity`."""
        await slot_align(self, parity, CLK_PS)

    async def start_fw(self, name, data=None, frame=None):
        """Stop, preset the data memory (DATA_W) and the frame buffer (FRAME_W), then load
        and start the firmware. Soft reset keeps both memories."""
        await self.xfer([0x01, 0])
        if data is not None:
            await self.xfer([0x12, 0] + list(data))
        if frame is not None:
            await self.xfer([0x40, 0] + list(frame))
        await self.run_program(name)

    async def late0(self):
        return bool((await self.status())[3] & 0x08)

    async def fifo_out(self):
        """Every byte waiting in the core-to-host FIFO."""
        n = (await self.status())[3] & 7
        return (await self.xfer([0x21] + [0] * n))[1:] if n else []

    async def exchange(self, tx, nrx, timeout_us=20000):
        """Push tx into the core FIFO and pull nrx bytes, interleaved (4-byte FIFOs)."""
        got, i = [], 0
        deadline = now() + timeout_us * 50
        while i < len(tx) or len(got) < nrx:
            assert now() < deadline, f"exchange timeout: sent {i}/{len(tx)}, got {len(got)}/{nrx}"
            st = (await self.status())[3]
            room, ready = 4 - (st >> 4 & 7), st & 7
            moved = False
            if i < len(tx) and room:
                k = min(room, len(tx) - i)
                await self.xfer([0x20] + tx[i:i + k])
                i += k
                moved = True
            k = min(ready, nrx - len(got))
            if k:
                got += (await self.xfer([0x21] + [0] * k))[1:]
                moved = True
            if not moved:
                await ClockCycles(self.dut.clk, 40)
        return got


# ------------------------------------------------------------------ G2: SPI master

class SpiSlave:
    """SPI slave on P0..P3 written from the mode definitions. Sends reply byte k for the
    k-th byte clocked since it started (a partly clocked byte is dropped at the CS rise).
    Records each CS frame as its MOSI bytes. When `half` (clocks) is given it also checks
    the master's waveform: SCK at the CPOL level whenever CS changes; consecutive edges
    inside a byte exactly `half` apart; at least `half` from the CS fall to the first edge,
    between bytes, and from the last edge to the CS rise; MOSI stable at least half - 2
    clocks before and half clocks after each sampling edge. `delay` (clocks): MISO changes
    that long after the drive edge."""

    def __init__(self, b, mode, lsb, half=None, reply=None, delay=0):
        self.b = b
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.lsb, self.half, self.delay = lsb, half, delay
        self.reply = reply or (lambda k: (k * 37 + 0x5B) & 0xFF)
        self.frames, self.errors, self.gaps = [], [], []
        self.bytes_done = 0
        self.mosi_t = -1e9
        self.last_sample = None
        self.bits_out = []
        self.out_index = 0
        self.frame_times = []
        self.tasks = [cocotb.start_soon(self._run()), cocotb.start_soon(self._watch_mosi())]

    def stop(self):
        for t in self.tasks:
            t.cancel()

    def err(self, msg):
        if len(self.errors) < 20:
            self.errors.append(f"t={now():.0f} clk: {msg}")

    def _order(self, byte):
        return [(byte >> i) & 1 for i in (range(8) if self.lsb else range(7, -1, -1))]

    async def _put(self, bit):
        if self.delay:
            await Timer(self.delay * CLK_PS, unit="ps")
        self.b.drive(M_MISO, bit)

    def _drive_next(self):
        if not self.bits_out:
            self.bits_out = self._order(self.reply(self.out_index))
            self.out_index += 1
        bit = self.bits_out.pop(0)
        if self.delay:
            cocotb.start_soon(self._put(bit))
        else:
            self.b.drive(M_MISO, bit)

    async def _watch_mosi(self):
        line = self.b.line(M_MOSI)
        while True:
            await Edge(line)
            t = now()
            if self.b.level(M_CS) == 0 and self.half and self.last_sample is not None:
                if since(self.last_sample) < self.half:
                    self.err(f"MOSI hold {since(self.last_sample)} clk after the sampling edge")
            self.mosi_t = t

    async def _run(self):
        b, h = self.b, self.half
        sck, cs = b.line(M_SCK), b.line(M_CS)
        while True:
            while b.level(M_CS):
                await FallingEdge(cs)
            t0 = now()
            if h and b.level(M_SCK) != self.cpol:
                self.err("SCK not at the idle level when CS fell")
            self.last_sample = None
            self.bits_out = []
            self.out_index = self.bytes_done
            if self.cpha == 0:
                self._drive_next()
            level, last, nedge, bits = self.cpol, t0, 0, []
            while True:
                await First(Edge(sck), RisingEdge(cs))
                t = now()
                if b.level(M_CS):
                    if h and b.level(M_SCK) != self.cpol:
                        self.err("SCK not at the idle level when CS rose")
                    if h and since(last) < h:
                        self.err(f"CS rose {since(last)} clk after the last edge")
                    break
                v = b.level(M_SCK)
                if v == level:
                    continue
                level = v
                nedge += 1
                dt = since(last)
                if h:
                    if nedge % 16 == 1:
                        if dt < h:
                            self.err(f"edge {nedge}: {dt} clk after CS fall or the previous byte")
                        if nedge > 1:
                            self.gaps.append(dt)
                    elif dt != h:
                        self.err(f"edge {nedge}: {dt} clk after the previous edge, want {h}")
                last = t
                leading = v != self.cpol
                if leading == (self.cpha == 0):
                    if h and since(self.mosi_t) < h - 2:
                        self.err(f"MOSI setup {since(self.mosi_t)} clk before the sampling edge")
                    bits.append(b.level(M_MOSI))
                    self.last_sample = t
                else:
                    self._drive_next()
            if len(bits) % 8:
                self.err(f"frame of {len(bits)} bits")
            data = []
            for i in range(0, len(bits) - 7, 8):
                chunk = bits[i:i + 8]
                if self.lsb:
                    chunk = chunk[::-1]
                data.append(int("".join(map(str, chunk)), 2))
            self.frames.append(data)
            self.frame_times.append((t0, now()))
            self.bytes_done += len(bits) // 8


def plan(transfers):
    """Host bytes and the expected reply indices for a list of (flags, length, data)."""
    tx, idx, k = [], [], 0
    for flags, length, data in transfers:
        n = length or 256
        tx += [flags, length & 0xFF] + ([] if flags & FILL else list(data))
        if not flags & NORX:
            idx += list(range(k, k + n))
        k += n
    return tx, idx


async def master_run(b, mode, half, transfers, fill=0, lsb_reply=None, delay=0, check=True):
    """Start spi_master_gen.pe with MODE/HALF/FILL, run the transfers against a slave
    model, return (slave, reply bytes)."""
    lsb = (mode >> 2) & 1
    await b.start_fw(MASTER_FW, data=[mode, half >> 8, half & 0xFF, fill])
    slave = SpiSlave(b, mode & 3, lsb, half=(half or 10) * TICK if check else None, delay=delay)
    tx, idx = plan(transfers)
    got = await b.exchange(tx, len(idx))
    nframes = len(frames_of([(f, n or 256, d) for f, n, d in transfers], fill))
    for _ in range(20000):
        if len(slave.frames) >= nframes:
            break
        await ClockCycles(b.dut.clk, 50)
    await ClockCycles(b.dut.clk, 4 * (half or 10) * TICK + 40)
    slave.stop()
    want = [slave.reply(i) for i in idx]
    return slave, got, want


def frames_of(transfers, fill):
    """Expected CS frames: KEEP joins a transfer with the next one."""
    frames, cur = [], []
    for flags, length, data in transfers:
        cur += [fill] * length if flags & FILL else list(data)
        if not flags & KEEP:
            frames.append(cur)
            cur = []
    return frames


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spi_master_modes(dut):
    """Modes 0 to 3, MSB and LSB first, several speeds and lengths, full duplex."""
    b = SpiBench(dut)
    await b.start()
    rng = random.Random(2)
    for mode in range(8):
        for half in ((4, 7) if mode < 4 else (5, 12)):
            transfers = [(0, n, [rng.randrange(256) for _ in range(n)]) for n in (1, 3, 9)]
            slave, got, want = await master_run(b, mode, half, transfers)
            late = await b.late0()
            dut._log.info(f"mode {mode & 3} {'LSB' if mode & 4 else 'MSB'} half {half} ticks: "
                          f"frames {len(slave.frames)}, late {late}")
            assert not slave.errors, slave.errors
            assert slave.frames == frames_of(transfers, 0), (slave.frames, frames_of(transfers, 0))
            assert got == want, (got, want)
            assert not late, "late flag"
            assert b.level(M_CS) == 1, "CS released"


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spi_master_frames(dut):
    """KEEP joins transfers into one CS frame (command, then a read), FILL sends the FILL
    setting without host data, NORX returns nothing, LEN 0 is 256 bytes."""
    b = SpiBench(dut)
    await b.start()
    page = [0x10 + i for i in range(5)]
    for mode, fill in ((0, 0xA5), (3, 0x3C)):
        transfers = [
            (NORX, 1, [0x06]),                          # one-byte command
            (NORX | KEEP, 4, [0x02, 0x00, 0x10, 0x00]),  # command + address ...
            (NORX, 5, page),                            # ... + data, one frame
            (NORX | KEEP, 1, [0x05]),                   # command ...
            (FILL, 2, None),                            # ... then read two bytes
            (KEEP, 2, [0x9F, 0x00]),                    # full duplex, CS kept low
            (FILL | KEEP, 3, None),
            (FILL | NORX, 1, None),                     # clocks one more byte, ends the frame
            (FILL, 0, None),                            # 256 bytes
        ]
        transfers = [(f, n, d) for f, n, d in transfers]
        expanded = [(f, n or 256, d) for f, n, d in transfers]
        slave, got, want = await master_run(b, mode, 4, transfers, fill=fill)
        assert not slave.errors, slave.errors
        assert slave.frames == frames_of(expanded, fill), slave.frames
        assert got == want, (got, want)
        assert await b.fifo_out() == [], "nothing more from NORX transfers"
        assert not await b.late0()
        dut._log.info(f"mode {mode}: frames {[len(f) for f in slave.frames]} bytes, "
                      f"{len(got)} reply bytes")


@cocotb.test(timeout_time=400, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_spi_master_speed(dut):
    """HALF = 4 ticks (3.125 MHz) keeps exact half periods in every mode with the late
    flag clear; HALF = 3 sets the late flag. Also the default HALF, a 16-bit HALF and
    the throughput of FILL | NORX bursts and of FIFO transfers."""
    b = SpiBench(dut)
    await b.start()
    rng = random.Random(3)
    for mode in range(4):
        data = [rng.randrange(256) for _ in range(8)]
        slave, got, want = await master_run(b, mode, 4, [(0, 8, data)])
        assert not slave.errors and got == want and slave.frames == [data], slave.errors
        assert not await b.late0(), f"mode {mode}: late at HALF 4"
    dut._log.info("LAT spi master HALF 4 ticks (half 8 clk, 3.125 MHz): exact, late flag clear, modes 0-3")

    data = [rng.randrange(256) for _ in range(8)]
    slave, got, want = await master_run(b, 0, 3, [(0, 8, data)], check=False)
    late = await b.late0()
    dut._log.info(f"LAT spi master HALF 3: late flag {late}, data {'ok' if got == want else 'bad'}")
    assert late, "HALF 3 must set the late flag"

    # Default: HALF 0x0000 becomes 10 and is written back.
    slave, got, want = await master_run(b, 1, 0, [(0, 2, [0x81, 0x7E])])
    assert not slave.errors and got == want, slave.errors
    assert (await b.xfer([0x13, 1, 0, 0]))[2:] == [0, 10], "default HALF written back"

    # 16-bit HALF: 0x0123 = 291 ticks (85.9 kHz).
    slave, got, want = await master_run(b, 2, 0x123, [(0, 2, [0xC3, 0x18])])
    assert not slave.errors and got == want, slave.errors
    dut._log.info("LAT spi master HALF 0x0123 (291 ticks, 85.9 kHz): exact")

    # Throughput without host traffic inside the transfer: one FILL | NORX burst.
    for half in (4, 10):
        slave, got, want = await master_run(b, 0, half, [(FILL | NORX, 64, None)])
        assert not slave.errors, slave.errors
        # one CS frame of 64 FILL bytes (00h) on MOSI
        assert slave.frames == frames_of([(FILL | NORX, 64, None)], 0), [len(f) for f in slave.frames]
        t0, t1 = slave.frame_times[0]
        gap = sorted(set(slave.gaps))
        rate = 64 / ((t1 - t0) * CLK_PS * 1e-12)
        dut._log.info(f"LAT spi master burst HALF {half}: 64 bytes in {t1 - t0:.0f} clk, "
                      f"{rate / 1e3:.0f} kB/s, SCK idle between bytes {gap} clk")
    # Full duplex through the FIFOs with this bench's host SPI (clk/10, STATUS polled).
    data = [rng.randrange(256) for _ in range(32)]
    slave, got, want = await master_run(b, 0, 4, [(0, 32, data)])
    t0, t1 = slave.frame_times[0]
    assert got == want and not slave.errors
    dut._log.info(f"LAT spi master FIFO full duplex HALF 4: 32 bytes in {t1 - t0:.0f} clk, "
                  f"{32 / ((t1 - t0) * CLK_PS * 1e-12) / 1e3:.0f} kB/s (host SPI bound)")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spi_master_miso_delay(dut):
    """Largest slave MISO delay after the drive edge that the master still reads right."""
    b = SpiBench(dut)
    await b.start()
    rng = random.Random(4)
    for half in (4, 10):
        best = None
        for delay in [0] + list(range(2 * half - 4, 2 * half + 1)):
            ok = True
            for mode in (0, 1):
                data = [rng.randrange(256) for _ in range(4)]
                slave, got, want = await master_run(b, mode, half, [(0, 4, data)], delay=delay)
                ok &= got == want and not slave.errors
            if not ok:
                break
            best = delay
        dut._log.info(f"LAT spi master HALF {half} (half {2 * half} clk): MISO may change up to "
                      f"{best} clk after the drive edge")
        assert best is not None and best >= 2 * half - 4
        assert best == 2 * half - 1, (half, best)   # docs/spi.md: up to 7 clocks at HALF 4, 19 at HALF 10


# ------------------------------------------------------------------ G3: SPI device

class SpiHost:
    """SPI master on P2..P5 written from the mode definitions. MISO is read at the very
    end of the half period before the sampling edge. `jitter` adds 0..jitter-1 random
    clocks to every half period."""

    def __init__(self, b, mode, half, cs_high=200, jitter=0, seed=0):
        self.b, self.half, self.cs_high, self.jitter = b, half, cs_high, jitter
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.rng = random.Random(seed)
        self.log = None  # EdgeLog: ignore MISO changes after the CS rise

    async def _w(self, n=None):
        n = self.half if n is None else n
        if self.jitter:
            n += self.rng.randrange(self.jitter)
        await self.b.wait(n)

    async def xfer(self, data, cut=None, gap=0):
        """Returns the MISO bytes. cut: raise CS after that many bits."""
        b, cpol = self.b, self.cpol
        b.drive(D_SCK, cpol)
        b.drive(D_CS, 0)
        await self._w()
        rx, nbits = [], 0
        for byte in data:
            v = 0
            for i in range(7, -1, -1):
                if cut is not None and nbits == cut:
                    break
                bit = (byte >> i) & 1
                if self.cpha == 0:
                    b.drive(D_MOSI, bit)
                    await self._w()
                    v = (v << 1) | b.level(D_MISO)
                    b.drive(D_SCK, 1 - cpol)
                    await self._w()
                    b.drive(D_SCK, cpol)
                else:
                    b.drive(D_SCK, 1 - cpol)
                    b.drive(D_MOSI, bit)
                    await self._w()
                    v = (v << 1) | b.level(D_MISO)
                    b.drive(D_SCK, cpol)
                    await self._w()
                nbits += 1
            rx.append(v)
            if gap:
                await self._w(gap)
        await self._w()
        if self.log is not None:
            self.log.cut = now()
        b.drive(D_CS, 1)
        await self.b.wait(self.cs_high)
        return rx

    async def read(self, addr, n, **kw):
        return (await self.xfer([0x80 | addr] + [0] * n, **kw))[1:]

    async def write(self, addr, data, **kw):
        await self.xfer([addr & 0x7F] + list(data), **kw)


class RegModel:
    """The register map from the device spec: 128 bytes, address wraps 0x7F -> 0x00."""

    def __init__(self, regs):
        self.r = list(regs)

    def read(self, a, n):
        return [self.r[(a + i) & 0x7F] for i in range(n)]

    def write(self, a, data):
        for i, d in enumerate(data):
            self.r[(a + i) & 0x7F] = d


async def device_setup(dut, regs=None):
    b = SpiBench(dut)
    await b.start()
    b.drive(D_CS, 1)
    b.drive(D_SCK, 0)
    b.drive(D_MOSI, 0)
    regs = regs or [(i * 29 + 7) & 0xFF for i in range(128)]
    await b.start_fw(DEVICE_FW, data=regs[:32], frame=regs[32:])
    await b.wait(100)
    return b, RegModel(regs)


async def host_regs(b):
    """Registers 0x00-0x7F as the host sees them (DATA_R and CAP_R)."""
    dm = (await b.xfer([0x13, 0] + [0] * 32))[2:]
    fb = (await b.xfer([0x32, 0] + [0] * 96))[2:]
    return dm + fb


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_regs(dut):
    """Modes 0 and 3: reads of the preset registers, writes with auto increment, the wrap
    from 0x7F to 0x00, the frame buffer part of the map; the host sees the same bytes."""
    b, model = await device_setup(dut)
    rng = random.Random(5)
    assert await host_regs(b) == model.r, "preset"
    for mode in (0, 3):
        h = SpiHost(b, mode, half=50)
        for addr, n in ((0x00, 4), (0x1E, 5), (0x7D, 6), (0x40, 1), (0x23, 0)):
            got = await h.read(addr, n)
            assert got == model.read(addr, n), f"mode {mode} read {addr:#x}+{n}: {got}"
        for addr, n in ((0x05, 3), (0x1C, 8), (0x7E, 4), (0x50, 1), (0x11, 0)):
            data = [rng.randrange(256) for _ in range(n)]
            await h.write(addr, data)
            model.write(addr, data)
            got = await h.read(addr, n)
            assert got == model.read(addr, n), f"mode {mode} write {addr:#x}: {got}"
        assert await host_regs(b) == model.r, f"mode {mode}: host view"
        assert await b.fifo_out() == [], "no framing error"
        dut._log.info(f"SPI device mode {mode}: reads, writes, wrap, frame buffer part PASS")
    # The host presets new values while the harts are stopped and reads them back by SPI.
    await b.xfer([0x01, 0])
    new = [rng.randrange(256) for _ in range(32)]
    await b.xfer([0x12, 0] + new)
    await b.xfer([0x01, 1])
    model.write(0, new)
    assert await SpiHost(b, 3, half=30).read(0, 32) == new


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_skew(dut):
    """Each MISO data change moves by exactly N ticks (N = GPI), modes 0 and 3."""
    b, model = await device_setup(dut)
    log = EdgeLog(dut.p2, dut.p4)
    regs = [0xA5, 0x5A, 0xC3, 0x3C]
    await SpiHost(b, 0, half=100).write(0x08, regs)
    for mode in (0, 3):
        h = SpiHost(b, mode, half=100)
        h.log = log
        base = {}
        for parity in (0, 1):
            for n in (0, 1, 7, 16, 31):
                b.gpi(n)
                await b.align(parity)
                log.clear()
                got = await h.read(0x08, 4)
                lat = log.latencies()
                assert got == regs, f"mode {mode} N={n}: {got}"
                assert len(set(lat)) == 1, f"mode {mode} N={n} parity={parity}: {lat}"
                if n == 0:
                    base[parity] = lat[0]
                shift = lat[0] - base[parity]
                dut._log.info(f"LAT spi device mode {mode} parity={parity} N={n} fall->MISO "
                              f"{lat[0]} clk (shift {shift}, {len(lat)} edges)")
                assert shift == n * TICK, f"N={n}: shift {shift}"
        dut._log.info(f"LAT spi device mode {mode} N=0 fall->MISO {min(base.values())} to "
                      f"{max(base.values())} clk")
    b.gpi(0)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_errors_and_pauses(dut):
    """A byte cut short by CS is reported as 0xE0 + rises seen; clean ends and CS pulses
    without clocks are not. A slow master with random pauses (longer than TMO, inside and
    between bytes) still reads and writes right."""
    b, model = await device_setup(dut)
    rng = random.Random(6)
    for mode in (0, 3):
        h = SpiHost(b, mode, half=40)
        await h.xfer([], cut=0)  # CS pulse without clocks
        assert await b.fifo_out() == [], "CS pulse"
        for cut, code in ((3, 0xE3), (8 + 5, 0xE5), (8 + 8 + 1, 0xE1), (16 + 7, 0xE7)):
            await h.xfer([0x00, 0x11, 0x22], cut=cut)  # write at 0x00
            assert await b.fifo_out() == [code], f"mode {mode} cut {cut}"
        await h.xfer([0x80, 0, 0], cut=8 + 4)  # read cut short
        assert await b.fifo_out() == [0xE4]
        # Bytes completed before the cut were written.
        model.write(0, [0x11])
        assert await h.read(0, 2) == model.read(0, 2)
        assert await b.fifo_out() == []
        slow = SpiHost(b, mode, half=150, jitter=200, seed=mode)
        data = [rng.randrange(256) for _ in range(6)]
        await slow.write(0x30, data, gap=700)
        model.write(0x30, data)
        got = await slow.read(0x2F, 8, gap=700)
        assert got == model.read(0x2F, 8), f"mode {mode} slow: {got}"
        assert await b.fifo_out() == []
        dut._log.info(f"SPI device mode {mode}: framing errors, slow master with pauses PASS")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_max_sck(dut):
    """Smallest symmetric SCK half period (clocks) with correct reads and writes, N = 0,
    both hart phases, modes 0 and 3; then the shortest CS high time."""
    b, model = await device_setup(dut)
    b.gpi(0)
    rng = random.Random(7)
    best = {}
    for mode in (0, 3):
        for op in ("write", "read"):
            best[mode, op] = None
            for half in range(16, 4, -1):
                ok = True
                for parity in (0, 1):
                    h = SpiHost(b, mode, half=half)
                    addr = rng.randrange(0x20)
                    data = [rng.randrange(256) for _ in range(4)]
                    if op == "write":
                        await b.align(parity)
                        await h.write(addr, data)
                        model.write(addr, data)
                        got = await SpiHost(b, mode, half=40).read(addr, 4)
                    else:
                        await SpiHost(b, mode, half=40).write(addr, data)
                        model.write(addr, data)
                        await b.align(parity)
                        got = await h.read(addr, 4)
                    ok &= got == model.read(addr, 4)
                    if got != model.read(addr, 4):
                        # repair the map after a broken fast write
                        await SpiHost(b, mode, half=40).write(addr, model.read(addr, 4))
                errs = await b.fifo_out()
                ok &= errs == []
                dut._log.info(f"LAT spi device mode {mode} {op} half={half} clk "
                              f"({50 / (2 * half):.2f} MHz) {'pass' if ok else 'FAIL'} {errs}")
                if not ok:
                    break
                best[mode, op] = half
    for k, v in best.items():
        dut._log.info(f"LAT spi device max SCK mode {k[0]} {k[1]}: half {v} clk = {50 / (2 * v):.2f} MHz")
    assert all(v is not None and v <= 16 for v in best.values()), best
    # CS high time: back-to-back reads with shorter and shorter CS high.
    shortest = None
    for cs_high in (200, 170, 150, 140, 135, 130, 120, 100):
        h = SpiHost(b, 0, half=20, cs_high=cs_high)
        ok = True
        for _ in range(3):
            ok &= await h.read(0x10, 2) == model.read(0x10, 2)
        if not ok:
            break
        shortest = cs_high
    dut._log.info(f"LAT spi device shortest CS high that works: {shortest} clk (TMO {D_TMO} ticks)")
    assert shortest is not None
