# 칩 host SPI 의 MISO 여유를 clk/8, clk/6, clk/5 에서 SCK 위상과 MISO 추가 지연을 훑어 재는 cocotb 측정 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory, COCOTB_TEST_MODULES=test_miso_margin (docs/bringup.md,
"MISO timing margin").

The host port shifts MISO on the falling edge of SCK as the chip sees it: SCK goes through
two flip-flops (src/pe_hostif.v sck_s), the fall is taken when sck_s[2:1] is 10, and
tx_sr shifts at the next clock, so MISO changes at the pin 2 to 3 clocks after SCK falls at
the pin, depending on where the fall lands in the clock period. A mode 0 host samples MISO at
its next rising edge of SCK, one half period after the fall. What is left of the half period
must cover the delays the RTL does not have: the TT input path of SCK, the output path of
MISO and the host's own set-up.

This test is its own SPI host with edges in picoseconds (the bench's Bench.xfer runs on
whole clocks). For a half period H, a phase P of the first SCK edge after a rising clock edge
and a delay D, it reads a known pattern with DATA_R and takes each MISO bit as the pin's
level D before the rising SCK edge: a host that sees MISO D late, or needs D of set-up. The
margin at H is the largest D (1 ns steps) for which every phase (1 ns steps over a clock)
reads the pattern right. MOSI and CS_N are driven as Bench.xfer does (MOSI right after the
fall). Results are printed as 'MISO ...' lines.
"""
import bisect
import os
import sys

import cocotb
from cocotb.triggers import Edge, RisingEdge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test import CLK_PS, Bench  # noqa: E402

PATTERN = [0x00, 0xFF, 0x55, 0xAA, 0x0F, 0xF0, 0x33, 0xCC, 0x96, 0x69, 0x01, 0x80]
ADDR = 0x02  # data memory address of the pattern (0x00..0x1F is data memory)


class MisoLog:
    """Every change of uo_out[0] (MISO at the pin) with its time in ps."""

    def __init__(self, dut):
        self.sig = dut.uo_out
        self.t = [get_sim_time("ps")]
        self.v = [int(self.sig.value) & 1]
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.sig)
            v = int(self.sig.value) & 1
            if v != self.v[-1]:
                self.t.append(get_sim_time("ps"))
                self.v.append(v)

    def at(self, t):
        """Level just before time t (a change at exactly t is not yet seen)."""
        return self.v[max(bisect.bisect_left(self.t, t) - 1, 0)]


async def fast_xfer(b, log, half_ps, phase_ps, delay_ps, data, falls=None):
    """One CS_N-low transaction with SCK half period half_ps, the first edge phase_ps after a
    rising clock edge. Returns the bytes read with MISO taken delay_ps before each rise;
    appends (time, byte index, rises so far in the byte) of every SCK fall to `falls`."""
    dut = b.dut
    await RisingEdge(dut.clk)
    if phase_ps:
        await Timer(phase_ps, unit="ps")
    b.ui &= ~2
    dut.ui_in.value = b.ui
    await Timer(5 * CLK_PS, unit="ps")  # CS_N set-up: two synchronizer clocks and more
    rx = []
    for byte in data:
        value = 0
        for bit in range(7, -1, -1):
            b.ui = (b.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
            dut.ui_in.value = b.ui
            await Timer(half_ps, unit="ps")
            value = (value << 1) | log.at(get_sim_time("ps") - delay_ps)
            b.ui |= 1
            dut.ui_in.value = b.ui
            await Timer(half_ps, unit="ps")
            b.ui &= ~1
            dut.ui_in.value = b.ui
            if falls is not None:
                falls.append((get_sim_time("ps"), len(rx), 8 - bit))
        rx.append(value)
    await Timer(half_ps, unit="ps")
    b.ui |= 2
    dut.ui_in.value = b.ui
    await Timer(10 * CLK_PS, unit="ps")  # CS_N high for four clocks ends the transaction
    return rx


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_miso_margin(dut):
    """MISO margin at SCK = clk/8, clk/6 and clk/5 (half periods 80, 60 and 50 ns at
    50 MHz): for each, the largest extra MISO delay D (0 to 40 ns, 1 ns steps) at which a
    DATA_R of 12 pattern bytes reads right at every SCK phase (0 to 19 ns after a rising
    clock edge, 1 ns steps); and the time from SCK fall to MISO change at the pins. clk/8,
    the documented maximum, must read right with D = 0 at every phase; the margins are
    reported (docs/bringup.md)."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    await b.xfer([0x12, ADDR] + PATTERN)
    assert (await b.xfer([0x13, ADDR] + [0] * len(PATTERN)))[2:] == PATTERN
    log = MisoLog(dut)
    cmd = [0x13, ADDR] + [0] * len(PATTERN)
    clk_ns = CLK_PS // 1000
    out = {}
    for name, div in (("clk/8", 8), ("clk/6", 6), ("clk/5", 5)):
        half = div * CLK_PS // 2
        # SCK fall to MISO change at the pins, every phase, D = 0. The pattern bytes 0x55 and
        # 0xAA change MISO at every shift: the falls after the 1st to 7th rise of a reply
        # byte (the 8th fall loads the next byte instead). Each is paired with the first
        # change after it.
        lat = []
        for ph in range(0, CLK_PS, 1000):
            falls = []
            await fast_xfer(b, log, half, ph, 0, [0x13, ADDR + 2, 0, 0], falls)
            for t, nb, k in falls:
                if nb >= 2 and 1 <= k <= 7:
                    i = bisect.bisect_right(log.t, t)
                    assert i < len(log.t), "no MISO change after a shift"
                    lat.append(log.t[i] - t)
        # margin: largest D with every phase right
        best = None
        first_fail = None
        for d in range(0, 41):
            ok = True
            for ph in range(0, CLK_PS, 1000):
                got = await fast_xfer(b, log, half, ph, d * 1000, cmd)
                if got[2:] != PATTERN:
                    ok = False
                    first_fail = (d, ph, got[2:])
                    break
            if not ok:
                break
            best = d
        out[name] = best
        why = "" if first_fail is None else (f"; first wrong at D {first_fail[0]} ns, phase "
                                             f"{first_fail[1] // 1000} ns: {first_fail[2][:4]}...")
        lat_s = (f"{min(lat) / 1000:g}..{max(lat) / 1000:g} ns over {len(lat)} changes" if lat
                 else "none within the half period")
        dut._log.info(f"MISO {name}: half period {half / 1000:g} ns, SCK fall to MISO change "
                      f"{lat_s}, margin {'none (D = 0 fails)' if best is None else f'{best} ns'}{why}")
    dut._log.info(f"MISO margins at {1e6 / CLK_PS:g} MHz (clock {clk_ns} ns): " +
                  ", ".join(f"{k} {v if v is not None else 'none'}" for k, v in out.items()))
    assert out["clk/8"] is not None, "clk/8 must read right with no extra delay"
