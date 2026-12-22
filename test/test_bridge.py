# 두 hart 동시 실행 브리지(i2c_uart_bridge.pe)를 UM10204 controller/monitor 모델과 UART 선로 모델로 함께 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/bridge.md), COCOTB_TEST_MODULES=test_bridge.

Hart 0 is an I2C target and hart 1 a UART transmitter, running at the same time and
sharing only the data memory. The I2C side reuses the UM10204 controller and bus
monitor of test_i2c.py, the UART side the frame decoder of test_uart.py (start bit, 8
data bits LSB first, stop bit, every inner edge on a multiple of the bit time). Neither
model looks at the firmware. A test passes only if both protocols are right while the
other one is busy: every I2C edge meets UM10204 Table 11, every UART frame is exact,
the bytes come out in order with none lost or doubled, and hart 1 is never late.
Results are printed as 'BRIDGE ...' lines.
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
from test import Bench  # noqa: E402
from test_i2c import Bus, Monitor, ctl  # noqa: E402
from test_uart import NONE, LineMonitor  # noqa: E402

FW = os.environ.get("BRIDGE_FW", "i2c_uart_bridge.pe")
SCL, SDA, TX = 6, 7, 0
ADDR = 0x4D
BIT_PS = 50 * 40000  # 50 ticks = 2 us, 500 kbaud
FRAME_PS = 10 * BIT_PS


async def setup(dut):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    uart = LineMonitor(b, TX)
    if os.path.isabs(FW):
        with open(FW, encoding="utf8") as f:
            await b.run_program(text=f.read(), harts=3)
    else:
        await b.run_program(FW, harts=3)
    await ClockCycles(dut.clk, 100)
    return b, bus, mon, uart


async def late1(b):
    return ((await b.status())[3] >> 7) & 1


async def send_all(c, data, gap_ns=2000):
    """Write data in transfers; a NACKed byte is sent again in the next transfer.
    Returns the number of NACKs seen (ring full)."""
    i, nacks = 0, 0
    while i < len(data):
        acks = await c.write(ADDR, data[i:i + 8])
        assert acks[0], "address not acknowledged"
        took = sum(1 for a in acks[1:] if a)
        i += took
        if took < len(acks) - 1:
            nacks += 1
            await Timer(gap_ns * 10, unit="ns")
        else:
            await Timer(gap_ns, unit="ns")
    return nacks


async def drain(b, uart, n, t_from):
    """Wait until n UART frames have ended after t_from."""
    deadline = get_sim_time("ps") + (n + 20) * FRAME_PS * 2
    while True:
        frames = uart.decode(BIT_PS, 8, NONE, 1, t_from)
        if len(frames) >= n or get_sim_time("ps") > deadline:
            return frames
        await Timer(FRAME_PS, unit="ps")


def check_frames(frames, data):
    got = [f["value"] for f in frames]
    bad = [f for f in frames if not (f["start"] and f["stop"] and f["aligned"])]
    return got, bad


async def run_case(dut, mode, n, seed, count_rule):
    b, bus, mon, uart = await setup(dut)
    c = ctl(bus, mode)
    rng = random.Random(seed)
    data = [rng.randrange(256) for _ in range(n)]
    t0 = get_sim_time("ps")
    counts = []
    acks, got = await c.read(ADDR, 2)
    assert acks == [True] and got == [0, 0], (acks, got)
    nacks = await send_all(c, data)
    acks, counts = await c.read(ADDR, 3)
    assert acks == [True] and count_rule(counts), counts
    frames = await drain(b, uart, n, t0)
    got, bad = check_frames(frames, data)
    tokens, mins, errs = mon.check(mode)
    late = await late1(b)
    dut._log.info(f"BRIDGE {mode}: {n} bytes, {nacks} ring-full NACKs, UART frames {len(got)}, "
                  f"inexact frames {len(bad)}, I2C Table 11 errors {len(errs)}, late1 {late}, "
                  f"pending counts read {counts}")
    assert got == data, (len(got), got[:8], data[:8])
    assert not bad, bad[:2]
    assert not errs, errs[:3]
    assert late == 0
    acks, got = await c.read(ADDR, 1)
    assert got == [0], got
    return nacks


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_bridge_fm(dut):
    """400 kHz: the I2C byte (22.5 us) is slower than the UART byte (20 us), so the ring
    never fills: right after the last write at most one byte is waiting."""
    nacks = await run_case(dut, "Fm", 40, 1, lambda v: all(x <= 1 for x in v))
    assert nacks == 0


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_bridge_fmplus_flow_control(dut):
    """1 MHz: I2C fills the ring faster than the UART empties it. Bytes that find the
    ring full are NACKed and sent again; none are lost or doubled. The pending count read
    right after the last write is above 0 and falls as the UART sends."""
    nacks = await run_case(dut, "Fm+", 60, 2,
                           lambda v: v[0] > 0 and all(a >= b for a, b in zip(v, v[1:])))
    assert nacks > 0, "the ring never filled: flow control not exercised"


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_bridge_wrong_address(dut):
    """Another address gets no ACK and nothing reaches the UART."""
    b, bus, mon, uart = await setup(dut)
    c = ctl(bus, "Sm")
    t0 = get_sim_time("ps")
    assert await c.write(0x42, [1, 2, 3]) == [False]
    await Timer(5 * FRAME_PS, unit="ps")
    assert uart.decode(BIT_PS, 8, NONE, 1, t0) == []
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs[:3]
    dut._log.info("BRIDGE wrong address: NACK, UART idle")
