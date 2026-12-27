# 코어 1 의 작은 Protocol Block 이 half clock 단위로 내는 데이터의 모든 edge 가 비트 경계(2.5 clock 의 배수)에 있는지 핀에서 재는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/pblock.md, "Second Protocol Block (core 1, ADV 0)": the unit of core 1 has the half-clock
units (CLKC bit 1), "each half clock on its own: a pin is low in the first half when either unit
drives it low there (pb_low1), and in the second half when either unit drives it low after its
falling-edge flip (pb_low2)", and "its edges come on the half-clock grid".

Firmware on core 1 (owner hart 2, then hart 3) sends random bytes from data memory in table mode,
one segment a bit, NRZ, with a unit of 5 half clocks (2.5 clocks, 50 ns), so every second bit
boundary lies on a falling clock edge. The bytes give rising and falling changes on both clock
edges. The unit of core 0 sends other bytes with the same settings on another pin at the same
time. Expected, from the bytes alone: the times of all changes of each pin, exact to the
picosecond (RTL without delays), as multiples of 50 ns from the first one.
Run: make COCOTB_TEST_MODULES=test_sv_core1_half_clock"""
import random

import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run, status
from test_su_chip import GL, PadWatch

SU_OWN = 0x46
UNIT_PS = 5 * CLK_PS // 2
NBYTES = 12

FW = """
start:  ldi r0, {pins}
        pbwrite PINS, r0        ; one lane out
        ldi r0, 5
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        ldi r0, 0x10
        pbwrite LVL, r0         ; bit 0 low, bit 1 high
        ldi r0, 0x12
        pbwrite CLKC, r0        ; idle 1, half-clock units (bit 1)
        ldi r0, 0xA4
        pbwrite CTRL, r0        ; on, table mode, one lane, LSB first
        ldi r4, 0xC0
        ldi r5, {n}
next:   ld r1, [r4]
        addi r4, 1
        pbwrite TXD, r1         ; waits for room
        djnz r5, next
        pbread r1, SYNC         ; waits until the unit is idle
        halt
other:  halt
"""


def expected(data):
    """(unit boundary, level) of every change, the line high before the first bit."""
    bits = [x >> i & 1 for x in data for i in range(8)]
    out, level = [], 1
    for k, v in enumerate(bits):
        if v != level:
            out.append((k, v))
            level = v
    return out


def pick(seed):
    """Random bytes that start with bit 0 = 0 and end with a 1 (the idle level), with at least 8
    changes of each direction on each clock edge."""
    r = random.Random(seed)
    while True:
        d = [r.randrange(256) for _ in range(NBYTES)]
        e = expected(d)
        n = {(k & 1, v): sum(1 for q, w in e if (q & 1, w) == (k & 1, v)) for k in (0, 1) for v in (0, 1)}
        if d[0] & 1 == 0 and d[-1] >> 7 == 1 and min(n.values()) >= 8:
            return d, n


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_core1_half_clock_edges(dut):
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    res = []
    await b.xfer([0x01, 0])
    w0, l0 = assemble(FW.format(pins=0x40, n=NBYTES))     # core 0 sends on P4
    w1, _ = assemble(FW.format(pins=0x50, n=NBYTES))      # core 1 sends on P5
    await load0(b, w0, l0["other"])
    await load1(b, w1, 0)                                 # harts 2 and 3 run the same program:
    for hart, seed in ((2, 1), (3, 2)):                   # the one that is not the owner does nothing
        d0, _ = pick(100 + seed)
        d1, dirs = pick(200 + seed)
        await b.xfer([0x01, 0])
        await b.xfer([0x12, 0xC0] + d0)                   # DATA_W core 0
        await b.xfer([0x16, 0xC0] + d1)                   # DATA_W core 1
        await b.xfer([SU_OWN, 0 if hart == 2 else 2])
        log = {4: [], 5: []}

        async def watch(p):
            while True:
                await Edge(b.line(p))
                log[p].append((get_sim_time("ps"), b.level(p)))
        tasks = [cocotb.start_soon(watch(p)) for p in log]
        await run(b, 3, 3)
        await ClockCycles(dut.clk, 200 + NBYTES * 8 * 5 // 2)
        assert (await status(b))[0] >> 6 == 3 and (await status(b, True))[0] >> 6 == 3, "harts not halted"
        for t in tasks:
            t.cancel()
        for pin, data in ((4, d0), (5, d1)):
            want = expected(data)
            t0 = log[pin][0][0] if log[pin] else 0
            got = [((t - t0) / UNIT_PS, v) for t, v in log[pin]]
            bad = [(i, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w]
            res.append((hart, pin, len(got), len(want), bad))
            dut._log.info(f"SV HALF: core {pin - 4}'s unit{f' (hart {hart})' if pin == 5 else ''} on P{pin}: {len(got)} changes "
                          f"(expected {len(want)}), not at their bit boundary {len(bad)}; first (index, measured "
                          f"(bit, level), expected) {bad[:3]}")
        dut._log.info(f"SV HALF: core 1's changes (on a falling clock edge, level after it): {dirs}")
    pads.check(dut._log.info, "half clock, both units")
    for hart, pin, n, m, bad in res:
        assert not bad and n == m, f"P{pin} (core 1's owner hart {hart}): {n} changes of {m}, wrong {bad[:3]}"
