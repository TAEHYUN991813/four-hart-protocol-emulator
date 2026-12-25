# 칩 SU 를 SPI device 로 둔 시연 펌웨어(su_spi_slave.pe)를 G474 SPI1 master 꼴의 bench master(mode 3, 9 MHz 와 18 MHz)로 판정하는 cocotb 시험
"""The chip as SPI device for the ZCU104 demonstration with an STM32G474 as master.

The bench is the chip bench of test/ (test/tb.v, test.Bench): chip P0 MOSI in, P1 MISO out,
P2 SCK in, P3 CS in, which is what the FPGA wrapper gives with PADS bit 18 (spi_slave): pad 7
to P2 and pad 4 to P3. The firmware is su_spi_slave.pe of this folder. The master models
SPI1 of the G474 as master in mode 3 (CPOL 1, CPHA 1): SCK idle high, MOSI changed at the
falling (leading) edge, MISO sampled at the rising edge with SETUP_NS before it, SCK 144 MHz
/ 16 = 9 MHz or / 8 = 18 MHz (RM0440, SPI_CR1 BR), not locked to the chip clock; CS (a GPIO
of the G474) falls CS_LEAD_NS before the first edge. The bytes follow back to back, which is
harder for the chip than the gaps the G474 firmware leaves.

Results are printed as 'SU SPI SLAVE ...' lines: the bytes on each side, and the time from
the last SCK rising edge to each MISO change (with `early` the device shows the next
bit at its sample edge, so the master reads it one period later).
Run with run_sim.sh of this folder (the Makefile of test/, build and results outside test/).
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, "..", "..", "..", "test")
sys.path.insert(0, os.path.join(TEST, "..", "tools"))
sys.path.insert(0, TEST)
from test import Bench  # noqa: E402

SU_OWN, DATA_W, DATA_R = 0x46, 0x12, 0x13
MOSI, MISO, SCK, CS = 0, 1, 2, 3
SETUP_NS = 5          # MISO setup of the master before its sampling edge (taken generously)
MISO_MAX_NS = float(os.environ.get("SU_SPI_MISO_MAX_NS", "100"))   # chip-pin bound of SCK rise to MISO change (9 MHz test)
PHASE_PS = int(os.environ.get("SU_SPI_PHASE_PS", "0"))   # master start offset against the chip clock (phase sweep)
CS_LEAD_NS = 1000     # CS low to the first SCK edge (a GPIO write and the SPI start)
CLKC = 0xF0           # mode 3, early, data idle 1
FROM_G474 = list(b"G474 SPI1 master to the PE chip.")
FROM_CHIP = list(b"SU SPI device: PE chip to G474..")
assert len(FROM_G474) == 32 and len(FROM_CHIP) == 32


class G474Master:
    def __init__(self, b, half_ps):
        self.b, self.h = b, half_ps
        self.rise_ps = []

    async def xfer(self, data):
        b, h = self.b, self.h
        su = SETUP_NS * 1000
        b.drive(SCK, 1)
        b.drive(CS, 0)
        self.cs_ps = get_sim_time("ps")
        await Timer(CS_LEAD_NS, unit="ns")
        got = []
        for byte in data:
            v = 0
            for k in range(7, -1, -1):
                b.drive(SCK, 0)                 # leading edge: the master changes MOSI
                b.drive(MOSI, (byte >> k) & 1)
                await Timer(h - su, unit="ps")
                v = (v << 1) | b.level(MISO)    # MISO read SETUP_NS before the rising edge
                await Timer(su, unit="ps")
                b.drive(SCK, 1)                 # trailing edge: both sides sample
                self.rise_ps.append(get_sim_time("ps"))
                await Timer(h, unit="ps")
            got.append(v)
        await Timer(h, unit="ps")
        b.drive(CS, 1)
        return got


async def changes(b, pin, store):
    while True:
        await Edge(b.line(pin))
        store.append(get_sim_time("ps"))


async def run_frame(dut, mhz_name, half_ps):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 1)
    b.drive(MOSI, 1)
    with open(os.path.join(HERE, "su_spi_slave.pe"), encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    await b.xfer([DATA_W, 0x00, CLKC, 0, 0, 32])
    await b.xfer([DATA_W, 0xA0] + FROM_CHIP)
    await b.xfer([SU_OWN, 0])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 200)          # the firmware has pushed its first two bytes
    miso_t = []
    mon = cocotb.start_soon(changes(b, MISO, miso_t))
    if PHASE_PS:
        await Timer(PHASE_PS, unit="ps")
    m = G474Master(b, half_ps)
    got = await m.xfer(FROM_G474)
    mon.cancel()
    await ClockCycles(dut.clk, 200)
    st = await b.status()
    rx = (await b.xfer([DATA_R, 0xC0] + [0] * 32))[2:]
    # for each MISO change inside the frame, the time since the last SCK rising edge before it
    lat = []
    for x in miso_t:
        before = [t for t in m.rise_ps if t < x]
        if before and x < m.rise_ps[-1]:
            lat.append((x - before[-1]) / 1000)
    # the first bit: shown at select (early), so its last change after CS falls is reported apart
    first = [(x - m.cs_ps) / 1000 for x in miso_t if m.cs_ps <= x < m.rise_ps[0]]
    dut._log.info(f"SU SPI SLAVE {mhz_name} phase {PHASE_PS} ps: first bit settled "
                  f"{max(first):.1f} ns after CS fell" if first else
                  f"SU SPI SLAVE {mhz_name} phase {PHASE_PS} ps: first bit unchanged after CS fell")
    period_ns = 2 * half_ps / 1000
    span = f"{min(lat):.1f} to {max(lat):.1f} ns" if lat else "no change"
    halted = bool(st[0] & 0x40)
    dut._log.info(f"SU SPI SLAVE {mhz_name}: MISO at the G474 {'right' if got == FROM_CHIP else 'WRONG'} "
                  f"({bytes(got)!r}), MOSI in the chip {'right' if rx == FROM_G474 else 'WRONG'} "
                  f"({bytes(rx)!r}), hart halted {halted}; last SCK rise to MISO change {span}, period "
                  f"{period_ns:.1f} ns, setup {SETUP_NS} ns")
    return got, rx, halted, lat, period_ns


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_spi_slave_9mhz(dut):
    """SCK 9 MHz (144 MHz / 16): 32 bytes each way right, the hart halted after the frame."""
    got, rx, halted, lat, period = await run_frame(dut, "9 MHz", 55556)
    assert got == FROM_CHIP, f"MISO {got}"
    assert rx == FROM_G474, f"MOSI {rx}"
    assert halted
    assert max(lat) < period - SETUP_NS
    # Chip-pin bound (added 2026-11-30 after the fact): 2 synchronizer + 1 retiming clocks
    # (21645a1d) and the output stages give at most 5 clocks, 100 ns at 50 MHz; a further
    # clock on this path fails here (SU_SPI_MISO_MAX_NS overrides it for the control run).
    assert max(lat) <= MISO_MAX_NS, f"SCK rise to MISO change {max(lat):.1f} ns > {MISO_MAX_NS} ns"


def one_bit_late(data):
    """The bit stream the master reads when each MISO bit arrives one SCK period late: the
    first bit (out at select) read twice, the last one lost."""
    bits = [(x >> k) & 1 for x in data for k in range(7, -1, -1)]
    bits = bits[:1] + bits[:-1]
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_spi_slave_18mhz(dut):
    """SCK 18 MHz (144 MHz / 8): MOSI into the chip right; MISO at the master is not: the
    device shows the next bit 3 to 4 chip clocks after its sample edge, more than the 55.6 ns
    period, so the master reads every bit one period late. Asserted as measured: MOSI right,
    MISO equal to the one-bit-late stream."""
    got, rx, halted, lat, period = await run_frame(dut, "18 MHz", 27778)
    late = one_bit_late(FROM_CHIP)
    dut._log.info(f"SU SPI SLAVE 18 MHz: MISO bytes right {sum(a == b for a, b in zip(got, FROM_CHIP))} of 32, "
                  f"equal to the one-bit-late stream {got == late}; MOSI bytes right "
                  f"{sum(a == b for a, b in zip(rx, FROM_G474))} of 32")
    assert rx == FROM_G474, f"MOSI {rx}"
    assert halted
    assert got == late, f"MISO {got}"
