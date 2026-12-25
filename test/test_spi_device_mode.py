# SPI device 펌웨어 spi_device_mode.pe 가 데이터 메모리 0xFF 의 level 값 하나로 SPI 네 모드를 모두 받는지, 반대 값이면 실패하는지 보는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""spi_device_mode.pe: the SCK level at which MISO changes is read at the start from data
memory 0xFF (0x00: modes 0 and 3, 0x04: modes 1 and 2). The master model is SpiHost of
test_spi.py, written from the mode definitions. The negative control loads the level of
the other mode pair, which must break reads and writes. Speed lines start with 'LAT'."""
import os
import random
import sys

import cocotb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from late_check import no_late_at_end  # noqa: E402
from cocotb.triggers import ClockCycles  # noqa: E402
from cocotb.utils import get_sim_time  # noqa: E402
from test_spi import D_CS, D_MISO, D_MOSI, D_SCK, RegModel, SpiBench, SpiHost, host_regs  # noqa: E402

FW = os.environ.get("SPI_DEVICE_MODE_FW", "spi_device_mode.pe")  # spi_device_gen.pe: the v2 firmware, as a control
LEVEL = {0: 0x00, 3: 0x00, 1: 0x04, 2: 0x04}


class MisoHalf:
    """Counts MISO changes while CS is low, after the first SCK edge of the frame, by the SCK
    level at the change. A device that
    follows the mode changes MISO only in the half period after its change edge, where
    SCK is at the mode's change level (0 for modes 0 and 3, 1 for modes 1 and 2)."""

    def __init__(self, b):
        self.b, self.n, self.run, self.at = b, {0: 0, 1: 0}, True, {0: [], 1: []}
        cocotb.start_soon(self._w())

    async def _w(self):
        b = self.b
        last, sck0, edged, cs0 = None, None, False, 1
        while self.run:
            await ClockCycles(b.dut.clk, 1)
            m, sck, cs = b.level(D_MISO), b.level(D_SCK), b.level(D_CS)
            if cs:
                edged = False
            elif cs0:
                sck0 = sck  # SCK level at the CS fall (the master sets its idle level with it)
            elif sck != sck0:
                edged = True  # only then can MISO carry data; its drive at the CS fall is not a change
            cs0 = cs
            if edged and last is not None and m != last:
                self.n[sck] += 1
                if len(self.at[sck]) < 4:
                    self.at[sck].append((round(get_sim_time("ns")), m))
            last = m


class StrictHost(SpiHost):
    """SpiHost whose MOSI holds the bit only from `setup` clocks before the sampling edge to
    `hold` clocks after it, and the inverted bit everywhere else, so a device that reads
    MOSI at another time (another edge) reads wrong data. MISO is read as in SpiHost."""

    def __init__(self, b, mode, half, setup=10, hold=10, **kw):
        super().__init__(b, mode, half, **kw)
        assert setup + hold < half
        self.setup, self.hold = setup, hold

    async def xfer(self, data, cut=None, gap=0):
        b, cpol, h, su, ho = self.b, self.cpol, self.half, self.setup, self.hold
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
                if self.cpha == 1:
                    b.drive(D_SCK, 1 - cpol)        # change edge
                b.drive(D_MOSI, 1 - bit)
                await b.wait(h - su)
                b.drive(D_MOSI, bit)
                await b.wait(su)
                v = (v << 1) | b.level(D_MISO)
                b.drive(D_SCK, 1 - cpol if self.cpha == 0 else cpol)   # sampling edge
                await b.wait(ho)
                b.drive(D_MOSI, 1 - bit)
                await b.wait(h - ho)
                if self.cpha == 0:
                    b.drive(D_SCK, cpol)            # change edge
                nbits += 1
            rx.append(v)
            if gap:
                await self._w(gap)
        await self._w()
        b.drive(D_CS, 1)
        await self.b.wait(self.cs_high)
        return rx


async def bench(dut):
    """One bench per test: cocotb ends the clock task of the previous test."""
    b = SpiBench(dut)
    await b.start()
    return b


async def setup(b, level, regs=None):
    """Stop, preset the registers and the mode byte at 0xFF, load and start the firmware."""
    b.drive(D_CS, 1)
    b.drive(D_SCK, 0)
    b.drive(D_MOSI, 0)
    regs = regs or [(i * 29 + 7) & 0xFF for i in range(128)]
    await b.xfer([0x01, 0])
    await b.xfer([0x12, 0] + regs[:32])
    await b.xfer([0x40, 0] + regs[32:])
    await b.xfer([0x12, 0xFF, level])
    await b.run_program(FW)
    await b.wait(100)
    return b, RegModel(regs)


async def regs_round(b, model, mode, half, rng, log=None, host=None):
    h = host or StrictHost(b, mode, half=half)
    for addr, n in ((0x00, 4), (0x1E, 4), (0x7E, 3), (0x25, 8)):
        if log:
            log.info(f"round mode {mode} read {addr:#x}+{n} starts at {round(get_sim_time('ns'))} ns")
        got = await h.read(addr, n)
        assert got == model.read(addr, n), f"mode {mode} read {addr:#x}+{n}: {got}"
        data = [rng.randrange(256) for _ in range(n)]
        await h.write(addr, data)
        model.write(addr, data)
        got = await h.read(addr, n)
        assert got == model.read(addr, n), f"mode {mode} write {addr:#x}: {got}"
    assert await host_regs(b) == model.r, f"mode {mode}: host view"


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_mode_all(dut):
    """Every mode with its level: reads, writes, wrap, host view, a slow master with pauses."""
    b0 = await bench(dut)
    rng = random.Random(3)
    for mode in [int(x) for x in os.environ.get("MODES", "0,1,2,3").split(",")]:
        b, model = await setup(b0, LEVEL[mode])
        b.gpi(0)
        watch = MisoHalf(b)
        await regs_round(b, model, mode, 50, rng, log=dut._log)
        watch.run = False
        c = LEVEL[mode] >> 2
        assert watch.n[1 - c] == 0 and watch.n[c] > 0, f"mode {mode}: MISO changes by SCK level {watch.n}, first at the wrong level {watch.at[1 - c]}"
        slow = SpiHost(b, mode, half=150, jitter=200, seed=mode)
        data = [rng.randrange(256) for _ in range(8)]
        await slow.write(0x30, data)
        model.write(0x30, data)
        got = await slow.read(0x2F, 8)
        assert got == model.read(0x2F, 8), f"mode {mode} slow: {got}"
        assert await b.fifo_out() == [], f"mode {mode}: framing error"
        dut._log.info(f"SPI device mode {mode} (level {LEVEL[mode]:#04x}): reads, writes, wrap, host view, slow master PASS")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_mode_wrong_level(dut):
    """Negative control: the level of the other mode pair. Reads must not match."""
    b0 = await bench(dut)
    rng = random.Random(5)
    for mode in (0, 1, 2, 3):
        b, model = await setup(b0, LEVEL[mode] ^ 0x04)
        b.gpi(0)
        h = StrictHost(b, mode, half=50)
        watch = MisoHalf(b)
        got = await h.read(0x00, 4)
        # a write with the wrong level, read back with the right firmware view (host DATA_R)
        await h.write(0x02, [0x5A])
        model_w = (await b.xfer([0x13, 0x02, 0]))[2]
        watch.run = False
        c = LEVEL[mode] >> 2
        bad_data = got != model.read(0x00, 4) or model_w != 0x5A
        bad_half = watch.n[1 - c] > 0
        dut._log.info(f"NEG spi device mode {mode} with level {LEVEL[mode] ^ 0x04:#04x}: read {got} "
                      f"want {model.read(0x00, 4)}, write 0x5A stored {model_w:#04x}, data {'differs' if bad_data else 'same'}; MISO changes at "
                      f"SCK 0/1 = {watch.n[0]}/{watch.n[1]} (mode wants {c}): {'wrong half' if bad_half else 'right half'}")
        assert bad_data, f"mode {mode}: the wrong level still gives right data (MISO half: {watch.n})"


@cocotb.test(timeout_time=1800, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_mode_max_sck(dut):
    """Smallest symmetric SCK half period (clocks) with correct reads and writes, N = 0,
    both hart phases, all four modes (as test_spi_device_max_sck for modes 0 and 3)."""
    b0 = await bench(dut)
    rng = random.Random(7)
    best = {}
    for mode in (0, 1, 2, 3):
        b, model = await setup(b0, LEVEL[mode])
        b.gpi(0)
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
                        await SpiHost(b, mode, half=40).write(addr, model.read(addr, 4))
                errs = await b.fifo_out()
                ok &= errs == []
                if not ok:
                    break
                best[mode, op] = half
    for k, v in best.items():
        dut._log.info(f"LAT spi device_mode max SCK mode {k[0]} {k[1]}: half {v} clk = {50 / (2 * v):.2f} MHz")
    assert all(v is not None and v <= 16 for v in best.values()), best


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_spi_device_mode_mosi_hold(dut):
    """How long after the sampling edge the device reads MOSI: writes with StrictHost at
    hold 2 to 12 clocks (setup 10, half 50) in every mode; the shortest hold that works is
    printed. A hold of 10 clocks (5 ticks) is the value the four-mode test uses. The bound
    docs/spi.md states is checked too: a hold of 6 clocks works and one of 4 clocks does not,
    so the device reads MOSI 4 to 6 clocks after the sampling edge in every mode."""
    b0 = await bench(dut)
    rng = random.Random(11)
    for mode in (0, 1, 2, 3):
        b, model = await setup(b0, LEVEL[mode])
        b.gpi(0)
        res = {}
        for hold in (12, 10, 8, 6, 4, 2):
            h = StrictHost(b, mode, half=50, hold=hold)
            data = [rng.randrange(256) for _ in range(4)]
            await h.write(0x08, data)
            got = (await b.xfer([0x13, 0x08] + [0] * 4))[2:]
            res[hold] = got == data
            if not res[hold]:
                await StrictHost(b, mode, half=50).write(0x08, got)  # keep the map in step
        ok = [k for k, v in res.items() if v]
        dut._log.info(f"LAT spi device_mode mode {mode} MOSI hold after the sampling edge: "
                      f"{res}; shortest that works {min(ok) if ok else None} clk")
        assert res[10], f"mode {mode}: hold 10 clk fails"
        assert res[6], f"mode {mode}: hold 6 clk fails (docs/spi.md says it works)"
        assert not res[4], f"mode {mode}: hold 4 clk works (docs/spi.md says the device reads MOSI after 4 clk)"
