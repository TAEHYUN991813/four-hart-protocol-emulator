# 예제 펌웨어 sr595.pe 를 칩 RTL 에서 돌리고 74HC595 모델이 받은 바이트와 타이밍을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/first_protocol/README.md. FW=<file> runs another firmware (from this folder, or a full path)."""
import os

import cocotb
from cocotb.triggers import First, ReadOnly
from cocotb.utils import get_sim_time
from hc595_model import Hc595
from late_check import no_late_at_end
from test import Bench

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(HERE, os.environ.get("FW", "sr595.pe"))
WIRES = (0, 1, 2)   # the board's wiring: P0 to SER, P1 to SRCLK, P2 to RCLK
SENT = [0x35, 0x80, 0x01, 0xFF, 0x00, 0xC9]


async def watch(b, part):
    """Hand every change of the three lines to the model, with its time."""
    while True:
        await First(*(b.line(p).value_change for p in WIRES))
        await ReadOnly()
        part.inputs(get_sim_time("ns"), *(b.level(p) for p in WIRES))


async def run(dut):
    """Load the firmware, send the bytes, return the model and the firmware's answers."""
    b = Bench(dut)
    await b.start()
    part = Hc595(get_sim_time("ns"), *(b.level(p) for p in WIRES))
    cocotb.start_soon(watch(b, part))
    with open(FW, encoding="utf8") as f:
        await b.run_program(text=f.read())
    await b.send(SENT)
    return part, await b.recv(len(SENT))


@cocotb.test(timeout_time=2, timeout_unit="ms")
@no_late_at_end
async def test_bytes(dut):
    part, answers = await run(dut)
    for i, (sent, (got, clocks)) in enumerate(zip(SENT, part.latched)):
        assert got == sent, f"byte {i}: sent {sent:#04x}, the 595 shows {got:#04x}"
        assert clocks == 8, f"byte {i}: {clocks} shift clocks before the latch"
    assert len(part.latched) == len(SENT), f"{len(part.latched)} latch edges for {len(SENT)} bytes"
    assert answers == SENT, f"answers {answers}"


@cocotb.test(timeout_time=2, timeout_unit="ms")
@no_late_at_end
async def test_timing(dut):
    part, _ = await run(dut)
    for name, (least, limit) in sorted(part.least.items()):
        dut._log.info(f"{name}: least {least:g} ns, limit {limit} ns")
    assert len(part.least) == 7, f"some limits were never measured: {sorted(part.least)}"
    assert not part.errors, f"{len(part.errors)} timing errors, first {part.errors[0]}"
