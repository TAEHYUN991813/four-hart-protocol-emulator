# v2 C2(핀 경합 sticky 플래그, 호스트 CONT_R 0x35): 칩이 1 을 내는 핀을 바깥에서 0 으로 끌 때만 플래그가 서고, 칩이 0 을 내거나 놓은 핀과 구동 전환에는 서지 않으며, 읽으면 지워지는지 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from this folder: make WAND=1 COCOTB_TEST_MODULES=test_v2_c2

WAND=1 builds the wired-AND line of tb.v with the line reaching the chip WAND_DLY (25) ns
late. The host reads the flags with CONT_R (0x35, one byte per flag read, each read clears).
Pins: P0 released, P1 and P2 driven high, P3 driven low, P4 toggled high/low by hart 1.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_pel import Bench  # noqa: E402

SETUP = """
        rel 0
        high 1
        high 2
        low 3
idle:   jmp idle
"""
HART1 = """
hart1:
t:      high 4
        nop
        low 4
        nop
        jmp t
"""
PROG = SETUP + HART1


async def flags(b):
    """CONT_R: one flag byte (the read clears the flags)."""
    return (await b.host_xfer([0x35, 0]))[1]


async def count_edges(sig, box):
    while True:
        await Edge(sig)
        box[0] += 1


async def setup(dut, text):
    b = Bench(dut)
    await b.start()
    await b.run_text(text)
    await b.host_xfer([0x01, 3])   # Bench.load runs hart 0 only; hart 1 toggles P4
    p4 = [0]
    cocotb.start_soon(count_edges(dut.p4, p4))
    await ClockCycles(dut.clk, 300)
    dut._log.info("P4 edges in 300 clocks: %d", p4[0])
    assert p4[0] >= 50, f"hart 1 does not toggle P4: {p4[0]} edges"
    return b


@cocotb.test()
async def test_flag_only_on_real_contention(dut):
    b = await setup(dut, PROG)
    f0 = await flags(b)
    dut._log.info("no contention, P4 toggling: flags %s", bin(f0))
    assert f0 == 0, f"flag without contention (drive changes or idle): {bin(f0)}"
    b.drive(0, 0)      # released by the chip: not a contention
    b.drive(3, 0)      # the chip drives 0 too: not a contention
    await ClockCycles(dut.clk, 60)
    f1 = await flags(b)
    dut._log.info("bench 0 on P0 (released) and P3 (chip 0): flags %s", bin(f1))
    assert f1 == 0, f"flag on a released pin or on a pin the chip drives low: {bin(f1)}"
    b.drive(1, 0)      # the chip drives 1: contention
    await ClockCycles(dut.clk, 40)
    b.drive(1, None)
    await ClockCycles(dut.clk, 60)
    f2 = await flags(b)
    dut._log.info("bench 0 on P1 (chip 1) for 40 clocks: flags %s", bin(f2))
    assert f2 == 0b10, f"expected only P1 flagged: {bin(f2)}"


@cocotb.test()
async def test_read_clears(dut):
    b = await setup(dut, PROG)
    await flags(b)     # clear what the setup left (nothing expected)
    b.drive(2, 0)
    await ClockCycles(dut.clk, 40)
    b.drive(2, None)
    await ClockCycles(dut.clk, 60)
    seen = await flags(b)    # the contention on P2 above
    after = await flags(b)   # the read above cleared it, nothing new since
    dut._log.info("first read after contention on P2 %s, second read %s", bin(seen), bin(after))
    assert seen == 0b100, f"P2 flag not read during contention: {bin(seen)}"
    assert after == 0, f"flag not cleared by the read: {bin(after)}"
