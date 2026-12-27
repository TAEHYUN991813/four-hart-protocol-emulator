# 접촉 깃발이 다른 호스트 명령으로는 지워지지 않는지 핀에서 확인하는 시험 (wand 빌드)
# SPDX-License-Identifier: Apache-2.0
"""docs/architecture.md, CONT_R: the flags are cleared when the chip takes them for the next byte
of a CONT_R. No other command takes them: a contention seen on P2 is still reported after STATUS,
DATA_R and PEL_R have been read. (bench: wand)

Written for a mutant of the fifth campaign (v4) that no test had caught when it stopped.
Run: make WAND=1 COCOTB_TEST_MODULES=test_open_wand"""
import cocotb
from cocotb.triggers import ClockCycles

from test_pel import Bench
from test_v2_c2 import flags


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_other_commands_keep_the_flags(dut):
    b = Bench(dut)
    await b.start()
    await b.run_text("        high 2\nidle:   jmp idle\n")
    await flags(b)
    b.drive(2, 0)
    await ClockCycles(dut.clk, 40)
    b.drive(2, None)
    await ClockCycles(dut.clk, 60)
    await b.host_xfer([0x03] + [0] * 12)
    await b.host_xfer([0x13, 0x10, 0, 0])
    await b.host_xfer([0x34, 0, 0])
    assert await flags(b) == 0b100
    assert await flags(b) == 0
