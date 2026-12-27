# 정오표 시험: 장치 모드의 Protocol Block 에서 select 가 clock 한 번에서만 High 로 보이면 다음 전송의 첫 비트가 앞 단어의 것으로 나가는 결함을 보이고, 40 ns 넘게 풀면 맞음을 보임
# SPDX-License-Identifier: Apache-2.0
"""Erratum of src/pe_pblock.v (since RTL_REV 0x07): the Protocol Block as a device with a select pin.
If the select goes high for so short a time that the chip sees it high at one clock edge only, the first
bit of the next transfer still belongs to the word that was loaded before; the other seven are right.

- test_erratum_is_present: PASSES WHILE THE ERRATUM IS PRESENT, FAILS ON A CORRECTED CIRCUIT. It
  records what the chip does, not what it should do.
- test_workaround: the select is high for a little more than two clocks (41 ns), at four places inside
  a clock, and every word after it is right. It passes on both circuits.

The bench is the host: P0 data in, P1 data out, P2 its clock, P3 its select. Judged by the level of P1
before each rising edge of the clock.

Run from the root of the repository, with this file in the folder E (it need not be test/):
  E=$PWD/<folder>; (cd test && PYTHONPATH=$E make -B NODUMP=1 COCOTB_TEST_MODULES=test_erratum_select)"""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_su_chip import start_fw  # noqa: E402

DEVICE = """
        ldi r0, 0x00
        pbwrite CTRL, r0
        ldi r0, {clkc}
        pbwrite CLKC, r0        ; mode 0, or 0x40: mode 1
        ldi r0, 0x00
        pbwrite LEN, r0         ; eight bits
        ldi r0, 0x10
        pbwrite PINS, r0        ; out P1, in P0
        ldi r0, 0xB2
        pbwrite PIN2, r0        ; select P3, clock P2
        ldi r0, 0xC0
        pbwrite CTRL, r0        ; on, the clock comes from the host
"""


async def device(dut, words, clkc=0):
    """A chip whose Protocol Block is a device with these words waiting, not selected."""
    b = Bench(dut)
    b.drive(3, 1)
    b.drive(2, 0)
    b.drive(0, 0)
    await b.start()
    more = "".join(f"        ldi r0, {w}\n        pbwrite TXD, r0\n" for w in words)
    await start_fw(b, DEVICE.format(clkc=clkc) + more + "        halt\n")
    await ClockCycles(dut.clk, 400)
    return b


async def bits(b, n):
    """n clocks of the host; the level of P1 before each rising edge."""
    got = []
    for _ in range(n):
        await ClockCycles(b.dut.clk, 10)
        got.append(b.level(1))
        b.drive(2, 1)
        await ClockCycles(b.dut.clk, 10)
        b.drive(2, 0)
    return got


async def cut(dut, high_ns, phase_ns, sent=3):
    """Two words, 0x00 and 0xFF. The host lifts the select after `sent` bits of the first for this time,
    beginning this long after a clock edge of the chip. The ten bits after it."""
    b = await device(dut, [0x00, 0xFF])
    b.drive(3, 0)
    assert await bits(b, sent) == [0] * sent
    await ClockCycles(dut.clk, 10)
    await Timer(phase_ns, "ns")
    b.drive(3, 1)
    await Timer(high_ns, "ns")
    b.drive(3, 0)
    await ClockCycles(dut.clk, 1)
    return await bits(b, 10)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_erratum_is_present(dut):
    """PASS = the erratum is present: after a select pulse of 20 ns in the middle of 0x00 the next word,
    0xFF, begins with a 0, at each of four places inside a clock; its other seven bits are right."""
    seen = []
    for phase in (1, 6, 11, 16):
        got = await cut(dut, 20, phase)
        seen.append("".join(map(str, got[:8])))
        assert got[1:] == [1] * 7 + [0] * 2, (phase, got)
    dut._log.info(f"ERRATUM SELECT: 0x00 cut after 3 bits by 20 ns of select high, then 0xFF comes as {seen}")
    assert any(s[0] == "0" for s in seen), "every first bit was right: the erratum is not present in this circuit"
    assert seen == ["01111111"] * 4, f"not the erratum described here: {seen}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_workaround(dut):
    """41 ns of select high: the next word is right from its first bit on, at four places inside a clock.
    After a whole word in mode 1 the next word follows, and in mode 0 the one after it, because the last
    edge of the clock has already taken a word out of the FIFO (docs/pblock.md)."""
    for phase in (1, 6, 11, 16):
        got = await cut(dut, 41, phase)
        assert got == [1] * 8 + [0] * 2, (phase, got)
    after = {}
    for clkc, want in ((0x40, 0xA5), (0x00, 0xC3)):
        b = await device(dut, [0x0F, 0xA5, 0xC3], clkc)
        b.drive(3, 0)
        await bits(b, 8)
        await ClockCycles(dut.clk, 10)
        b.drive(3, 1)
        await Timer(41, "ns")
        b.drive(3, 0)
        got = (await bits(b, 9))[clkc >> 6:][:8]
        after[clkc >> 6] = f"{int(''.join(map(str, got)), 2):#04x}"
        assert got == [want >> i & 1 for i in range(7, -1, -1)], (hex(clkc), hex(want), got)
    dut._log.info(f"ERRATUM SELECT: 41 ns of select high, 0xFF right at four places; 0x0F, 0xA5, 0xC3 waiting, after the first word comes {after} (by CPHA)")
