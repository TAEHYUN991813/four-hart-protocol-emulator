# 두 코어가 나누어 쓰는 것(발사기의 주기와 지연선 레지스터 읽기, 호스트 FIFO 의 가득 참, 캡처와 프레임 버퍼의 겹침, 지연선의 fine 비트)을 코어마다 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""What the two cores and the host share, read from both sides. Pins and host link only.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources: docs/architecture.md (pelper, FIFO_W, Host SPI), docs/capture.md "Default capture in the
SRAM" (an entry is shown at word w while frame buffer word w has not been written after it),
docs/dly.md (registers: {enable, 0, tap}, bit 6 kept in register 0 only; 0 after reset).
Run: make COCOTB_TEST_MODULES=test_open_chip"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test import Bench, assemble
from test_core1 import load0, load1, run

DATA_R, DATA_R1, PEL_R = 0x13, 0x17, 0x34
FIFO_W, FIFO_R, FIFO_W1, FIFO_R1 = 0x20, 0x21, 0x22, 0x23
CAP_CFG, CAP_ARM, CAP_R, CAP_STOP, FRAME_W = 0x30, 0x31, 0x32, 0x33, 0x40


async def ready(dut):
    b = Bench(dut)
    await b.start()
    return b


async def both(b, text, harts=1):
    """The same program on both cores."""
    w, labels = assemble(text)
    await b.xfer([0x01, 0])
    await load0(b, w, labels.get("hart1", 0))
    await load1(b, w, labels.get("hart1", 0))
    await run(b, harts, harts)


READS = """
start:  pelsel 6, 1
        rxb r0
        pelper r1, int
        pelper r2, hi
        pelper r3, frac
        st r1, 0x10
        st r2, 0x11
        st r3, 0x12
        dlyr.cal r4
        st r4, 0x13
        ldi r5, {v}
        dlyw {sel}, r5
        rxb r0
        dlyr r6, 0
        st r6, 0x14
        dlyr r6, 1
        st r6, 0x15
        dlyr r6, 5
        st r6, 0x16
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_both_cores_read_the_period_and_the_lines(dut):
    """pelper int, hi, frac and dlyr.cal on both cores, then the delay line registers written by
    one core and read by both; bit 6 in register 0 only."""
    b = await ready(dut)
    b.drive(6, 0)
    await b.xfer([0x01, 0])
    w0, _ = assemble(READS.format(sel=0, v=0x4A))
    w1, _ = assemble(READS.format(sel=5, v=0x55))
    await load0(b, w0, 0)
    await load1(b, w1, 0)
    await run(b, 1, 1)
    for _ in range(6):
        b.drive(6, 1)
        await ClockCycles(dut.clk, 150)
        b.drive(6, 0)
        await ClockCycles(dut.clk, 150)
    pel = (await b.xfer([PEL_R, 0, 0]))[1:]
    for _ in range(2):
        await b.xfer([FIFO_W, 0])
        await b.xfer([FIFO_W1, 0])
    await ClockCycles(dut.clk, 60)
    for cmd in (DATA_R, DATA_R1):
        r = (await b.xfer([cmd, 0x10] + [0] * 7))[2:]
        assert r[0] == pel[0] == 300 & 0xFF and r[1] == 300 >> 8 and r[2] == pel[1], (cmd, r, pel)
        assert r[3] & 0xC0 == 0x80 and r[3] & 0x3F in (25, 26), (cmd, r)    # in range, 770 ps a tap
        assert r[4:] == [0x4A, 0x00, 0x15], (cmd, r)


FINE = """
start:  ldi r1, {a}
        dlyw 0, r1
        dlyr r2, 0
        st r2, 0x10
        dlyr r2, 1
        st r2, 0x11
        ldi r1, {b}
        dlyw 0, r1
        dlyr r2, 0
        st r2, 0x12
        ldi r1, 0x40
        dlyw 1, r1              ; not register 0: the fine bit stays as it is
        dlyr r2, 0
        st r2, 0x13
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fine_bit_written_by_each_core(dut):
    b = await ready(dut)
    for cores in ((1, 0), (0, 1)):
        w, _ = assemble(FINE.format(a=0x4A, b=0x05))
        await b.xfer([0x01, 0])
        await load0(b, w, 0)
        await load1(b, w, 0)
        await run(b, *cores)
        await ClockCycles(dut.clk, 100)
        r = (await b.xfer([DATA_R if cores[0] else DATA_R1, 0x10] + [0] * 4))[2:]
        assert r == [0x4A, 0x00, 0x05, 0x05], (cores, r)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fifo_full_flag_of_each_core(dut):
    """Four bytes fill the FIFO of one core; the other core still takes its bytes."""
    b = await ready(dut)
    echo = "start:  nop\n        halt\nhart1:  rxb r1\n        txb r1\n        jmp hart1\n"
    for full, other in (((FIFO_W, FIFO_R, 2, 0), (FIFO_W1, FIFO_R1, 0, 2)), ((FIFO_W1, FIFO_R1, 0, 2), (FIFO_W, FIFO_R, 2, 0))):
        await both(b, echo, 0)                                              # soft reset, nobody runs
        await b.xfer([full[0], 1, 2, 3, 4, 5])                              # the fifth byte finds it full
        await b.xfer([0x01, other[2] | other[3] << 3])
        got = []
        for v in (0x61, 0x62, 0x63):
            await b.xfer([other[0], v])
            await ClockCycles(dut.clk, 20)
            got += (await b.xfer([other[1], 0]))[1:]
        assert got == [0x61, 0x62, 0x63], (full, got)
        await b.xfer([0x01, 2 | 2 << 3])
        await ClockCycles(dut.clk, 60)
        assert (await b.xfer([full[1]] + [0] * 5))[1:] == [1, 2, 3, 4, 0], full


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_frame_words_and_capture_entries(dut):
    """Default capture: 24 entries in words 0 to 23. FRAME_W to words 5 and 40 afterwards hides entry
    5 only; word 40 is above the entries."""
    b = await ready(dut)
    for p in range(8):
        b.drive(p, 0)
    await b.xfer([FRAME_W, 0] + [0xEE, 0xEE] * 64)
    await b.xfer([CAP_CFG, 0xFF, 0])
    await b.xfer([CAP_ARM])
    for i in range(24):
        b.drive(i % 8, 1 if i // 8 % 2 == 0 else 0)
        await ClockCycles(dut.clk, 6)
    await b.xfer([CAP_STOP])
    before = (await b.xfer([CAP_R, 0] + [0] * 128))[2:]
    await b.xfer([FRAME_W, 5, 0x12, 0x34])
    await b.xfer([FRAME_W, 40, 0x56, 0x78])
    after = (await b.xfer([CAP_R, 0] + [0] * 128))[2:]
    want = []
    v = 0
    for i in range(24):
        v = v | 1 << i % 8 if i // 8 % 2 == 0 else v & ~(1 << i % 8)
        want += [v, 5 if i else before[1]]
    assert before[:48] == want, before[:48]
    want[10:12] = [0x12, 0x34]
    assert after[:48] == want, after[:48]
    assert after[80:82] == [0x56, 0x78] and after[48:80] == [0xEE] * 32 == before[48:80], after[48:]
