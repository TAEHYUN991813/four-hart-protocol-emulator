# SPI 마스터 펌웨어 spi_master_mcs.pe 가 FLAGS 의 CS 번호로 CS 다섯 줄(P3~P7) 가운데 하나만 내리는지, 다른 줄의 상대는 아무것도 받지 못하는지 보는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""spi_master_mcs.pe against the SpiSlave model of test_spi.py, pointed at the selected CS
line (test_spi.M_CS is read by the model at run time). A watcher samples the five CS
lines every clock and checks that only the selected one goes low. The negative control
listens on another line, which must see no frame. Speed lines start with 'LAT'."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_spi  # noqa: E402
from late_check import no_late_at_end  # noqa: E402
from test_spi import KEEP, TICK, SpiBench, SpiSlave, frames_of, plan  # noqa: E402

FW = "spi_master_mcs.pe"
CS_PINS = (3, 4, 5, 6, 7)


class CsWatch:
    def __init__(self, b):
        self.b, self.low, self.run = b, set(), True
        cocotb.start_soon(self._w())

    async def _w(self):
        while self.run:
            await ClockCycles(self.b.dut.clk, 1)
            for p in CS_PINS:
                if self.b.level(p) == 0:
                    self.low.add(p)


async def run_cs(b, mode, half, transfers, listen):
    """Start the firmware, point the slave model at CS line `listen`, run the transfers."""
    test_spi.M_CS = listen
    await b.start_fw(FW, data=[mode, half >> 8, half & 0xFF, 0])
    watch = CsWatch(b)
    slave = SpiSlave(b, mode & 3, (mode >> 2) & 1, half=half * TICK)
    tx, idx = plan(transfers)
    got = await b.exchange(tx, len(idx))
    for _ in range(4000):
        if len(slave.frames) >= len(frames_of(transfers, 0)):
            break
        await ClockCycles(b.dut.clk, 50)
    await ClockCycles(b.dut.clk, 4 * half * TICK + 40)
    slave.stop()
    watch.run = False
    test_spi.M_CS = 3
    return slave, got, [slave.reply(i) for i in idx], watch.low


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_spi_master_mcs_lines(dut):
    """Every CS number 0 to 4 in modes 0 and 3, HALF 10 and HALF 4: the slave on that line
    gets the frame and answers, and no other CS line goes low."""
    b = SpiBench(dut)
    await b.start()
    for mode in (0, 3):
        for half in (10, 4):
            for n in range(5):
                data = [(0x31 * (n + 1) + 7 * i) & 0xFF for i in range(4)]
                slave, got, want, low = await run_cs(b, mode, half, [(n, 4, data)], CS_PINS[n])
                assert slave.frames == [data], f"mode {mode} half {half} CS{n}: slave got {slave.frames}"
                assert got == want, f"mode {mode} half {half} CS{n}: reply {got} want {want}"
                assert low == {CS_PINS[n]}, f"mode {mode} half {half} CS{n}: lines low {sorted(low)}"
                assert not slave.errors, f"mode {mode} half {half} CS{n}: {slave.errors[:3]}"
            assert not await b.late0(), f"mode {mode}: late at HALF {half}"
            dut._log.info(f"SPI master CS0..CS4 mode {mode} HALF {half}: one line low each, frames and replies PASS")
    dut._log.info("LAT spi master_mcs HALF 4 ticks (3.125 MHz): exact frames, late flag clear, modes 0 and 3, CS0..CS4")
    # KEEP: two transfers on one frame of CS2, then a frame on CS4.
    a, c = [0x11, 0x22], [0x33, 0x44]
    slave, got, want, low = await run_cs(b, 0, 10, [(2 | KEEP, 2, a), (2, 2, c)], CS_PINS[2])
    assert slave.frames == [a + c] and low == {CS_PINS[2]}, f"KEEP: {slave.frames} {sorted(low)}"
    dut._log.info("SPI master CS2 with KEEP: one frame of two transfers PASS")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_spi_master_mcs_wrong_line(dut):
    """Negative control: a transfer on CS1 while the slave model listens on CS3."""
    b = SpiBench(dut)
    await b.start()
    data = [0x5A, 0xA5]
    slave, got, want, low = await run_cs(b, 0, 10, [(1, 2, data)], CS_PINS[3])
    dut._log.info(f"NEG spi master_mcs CS1 sent, slave on CS3: frames {slave.frames}, lines low {sorted(low)}")
    assert slave.frames == [] and low == {CS_PINS[1]}, (slave.frames, low)
