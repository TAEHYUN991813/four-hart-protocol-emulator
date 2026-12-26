# 정오표 시험: 호스트가 CONT_R 로 핀 충돌 깃발을 읽는 동안 생긴 짧은 충돌이 어느 읽기에도 나오지 않는 결함을 보이고, 핀이 조용할 때 읽으면 빠지지 않음을 보임
# SPDX-License-Identifier: Apache-2.0
"""Erratum of src/pe_hostif.v (RTL_REV 0x0E to 0x10): a contention flag that is set while the last
byte of a CONT_R (0x35) is on its way to the host is lost, and a CONT_R command alone clears all
flags. After each byte the chip already copies the flags into the send register and clears them.

- test_erratum_is_present: PASSES WHILE THE ERRATUM IS PRESENT, FAILS ON A CORRECTED CIRCUIT. It
  records what the chip does, not what it should do.
- test_workaround: contentions that end before the read, and one that outlasts it, are all
  reported. It passes on both circuits.

The chip drives P2 high, and the bench holds the line low for 8 clocks (test_v2_c2.py has the same
bench). Everything is judged by the flag bytes that the host reads.

Run from the root of the repository, with this file in the folder E (it need not be test/):
  E=$PWD/<folder>; (cd test && PYTHONPATH=$E make -B WAND=1 NODUMP=1 COCOTB_TEST_MODULES=test_erratum_cont_r)"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test_pel import Bench

P2 = 1 << 2
FIRST_BYTE = (120, 240)     # clocks after CS low in which the one flag byte of a read is on its way


async def read(b, n=1):
    """CONT_R and n flag bytes; n = 0: the command alone."""
    return (await b.host_xfer([0x35] + [0] * n))[1:]


async def start(dut):
    b = Bench(dut)
    await b.start()
    await b.run_text("        high 2\nidle:   jmp idle\n")
    await read(b, 2)        # drop what the setup left
    return b


async def pull(dut, b, at, clocks=8):
    await ClockCycles(dut.clk, at)
    b.drive(2, 0)
    await ClockCycles(dut.clk, clocks)
    b.drive(2, None)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_erratum_is_present(dut):
    """PASS = the erratum is present: the contentions that begin and end while the flag byte is on its
    way are in neither read, all others are in one of the two; and the command alone clears a flag."""
    b = await start(dut)
    lost = []
    moments = list(range(0, 300, 12))
    for at in moments:
        t = cocotb.start_soon(pull(dut, b, at))
        first = (await read(b))[0]
        await t
        await ClockCycles(dut.clk, 40)
        second = (await read(b))[0]
        assert first | second in (0, P2) and (await read(b))[0] == 0
        if not first | second:
            lost.append(at)
    await pull(dut, b, 0)
    await ClockCycles(dut.clk, 40)
    await read(b, 0)
    alone = (await read(b))[0]
    dut._log.info(f"ERRATUM CONT_R: a contention of 8 clocks begins {moments[0]} to {moments[-1]} clocks after CS low, a read of one byte, "
                  f"then a second read; in neither read: {lost}; flags after a contention and the command alone: {alone:#04x}")
    assert lost or alone == 0, "every contention was reported: the erratum is not present in this circuit"
    assert lost == [m for m in moments if FIRST_BYTE[0] <= m < FIRST_BYTE[1]] and alone == 0, f"not the erratum described here: {lost}, {alone:#04x}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_workaround(dut):
    """The host reads while the pins are quiet: each of 25 contentions is in the next read, whenever it
    came; and a contention that is still there after a read is in the next one."""
    b = await start(dut)
    for gap in range(0, 300, 12):
        await pull(dut, b, gap)
        await ClockCycles(dut.clk, 40)
        got = [(await read(b))[0], (await read(b))[0]]
        assert got == [P2, 0], f"gap {gap}: flags of two reads {got}"
    t = cocotb.start_soon(pull(dut, b, 130, 400))
    first = (await read(b))[0]
    await ClockCycles(dut.clk, 60)
    second = (await read(b))[0]
    await t
    dut._log.info(f"ERRATUM CONT_R: 25 contentions before a read, each reported; one from clock 130 to 530, over the end of a read: {first:#04x}, {second:#04x}")
    assert second == P2, f"a contention that outlasts the read was not reported: {first:#04x}, {second:#04x}"
