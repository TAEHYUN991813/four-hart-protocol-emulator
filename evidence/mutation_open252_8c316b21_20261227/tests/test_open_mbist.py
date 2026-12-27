# 다섯 SRAM 의 자가 시험이 문서의 clock 수로 통과하고, 도는 동안 다른 메모리가 읽히며, 끝난 뒤 다섯 모두 다시 쓰이는지 호스트 링크로 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/mbist.md: the result bytes, the clocks of a run ("4 + operations"; 5,124 clocks for March C-
with one background on 512 words, 10,244 on 1,024 words, 51,204 with five backgrounds on 1,024
words), a selected macro only; docs/architecture.md: DATA_R "reads at any time".

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped. Pins and
host link only. Run: make COCOTB_TEST_MODULES=test_open_mbist"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test import Bench, assemble
from test_core1 import load0, load1, run

MBIST, MBIST_R = 0x48, 0x49
DATA_W, DATA_R, DATA_W1, DATA_R1 = 0x12, 0x13, 0x16, 0x17
PROG_W, PROG_R, PROG_W1, PROG_R1, CAP_R, FRAME_W = 0x10, 0x11, 0x14, 0x15, 0x32, 0x40
WORDS = {0: 1024, 1: 512, 2: 512, 3: 1024, 4: 512}


async def result(b):
    return (await b.xfer([MBIST_R] + [0] * 16))[1:]


async def check_macro(b, mac, allbg=0):
    """March C- on one macro; the sixteen result bytes."""
    clocks = 4 + 10 * WORDS[mac] * (5 if allbg else 1)
    await b.xfer([MBIST, allbg << 3 | mac])
    await ClockCycles(b.dut.clk, clocks)
    r = await result(b)
    assert r[0] == 0x40 | allbg << 3 | mac, f"macro {mac}: {r}"             # done, no fail
    assert r[1:8] == [0] * 7, f"macro {mac}: {r}"
    assert r[8] << 16 | r[9] << 8 | r[10] == clocks, f"macro {mac}: {r}"
    assert r[11:] == [0x4D, 0, 0, 0, 0], f"macro {mac}: {r}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_every_macro_passes_and_works_afterwards(dut):
    b = Bench(dut)
    await b.start()
    assert (await result(b))[:8] == [0] * 8, "before the first run"
    for mac in WORDS:
        await check_macro(b, mac)
    # both program memories, both data memories, and the capture memory in deep mode
    w0, _ = assemble("start: ldi r1, 0x5A\n        st r1, 0x11\n        halt\n")
    w1, _ = assemble("start: ldi r1, 0xC3\n        st r1, 0x12\n        halt\n")
    await b.xfer([DATA_W, 0x10, 1, 2, 3])
    await b.xfer([DATA_W1, 0x10, 4, 5, 6])
    await load0(b, w0, 0)
    await load1(b, w1, 0)
    await run(b, 1, 1)
    await ClockCycles(dut.clk, 100)
    assert (await b.xfer([DATA_R, 0x10, 0, 0, 0]))[2:] == [1, 0x5A, 3]
    assert (await b.xfer([DATA_R1, 0x10, 0, 0, 0]))[2:] == [4, 5, 0xC3]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_self_test_of_memories_with_known_contents(dut):
    """Every memory holds eight known words and was read once, so a macro that the run does not
    write, read or enable shows them against the background (in a simulator that starts a memory
    with unknown values these would hide it)."""
    b = Bench(dut)
    await b.start()
    fill = [0x5A, 0xA5] * 8
    for wr, rd in ((PROG_W, PROG_R), (PROG_W1, PROG_R1), (DATA_W, DATA_R), (DATA_W1, DATA_R1), (FRAME_W, CAP_R)):
        await b.xfer([wr, 0] + fill)
        got = (await b.xfer([rd, 0] + [0] * 16))[1:]
        assert got[-14:] == (fill + fill)[-14:] or got[1:] == fill, (hex(rd), [hex(x) for x in got])
    for mac in WORDS:
        await check_macro(b, mac)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_five_backgrounds_while_the_data_memory_is_read(dut):
    """March C- with five backgrounds on the program memory of core 0 (51,204 clocks); the data
    memories of both cores are read meanwhile."""
    b = Bench(dut)
    await b.start()
    d0, d1 = [0x11, 0x22, 0x33, 0x44], [0x99, 0xAA, 0xBB, 0xCC]
    await b.xfer([DATA_W, 0x18] + d0)
    await b.xfer([DATA_W1, 0x18] + d1)
    await b.xfer([MBIST, 0x08])
    for _ in range(4):
        assert (await b.xfer([DATA_R, 0x18] + [0] * 4))[2:] == d0
        assert (await b.xfer([DATA_R1, 0x18] + [0] * 4))[2:] == d1
    assert (await result(b))[0] == 0x88                                    # busy, allbg, macro 0
    await ClockCycles(dut.clk, 51204)
    r = await result(b)
    assert (r[0], r[8] << 16 | r[9] << 8 | r[10], r[11]) == (0x48, 51204, 0x4D), r
    assert (await b.xfer([DATA_R, 0x18] + [0] * 4))[2:] == d0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_self_test_of_the_capture_memory_with_known_contents(dut):
    """The capture memory holds entries of a deep capture and was read once, so a self test that does not
    enable, write or read it (or tests another memory in its place) finds these instead of its own words
    and fails. (More entries are written than read, so the word read ahead is known as well.)"""
    b = Bench(dut)
    await b.start()
    b.drive(4, 0)
    await b.xfer([0x30, 0x10, 0x10])                       # CAP_CFG: pin P4, deep
    await b.xfer([0x31])                                   # CAP_ARM
    for k in range(12):
        b.drive(4, ~k & 1)
        await ClockCycles(dut.clk, 21 + k)
    await b.xfer([0x33])                                   # CAP_STOP
    got = (await b.xfer([CAP_R, 0x80] + [0] * 17))[3:]     # the first word comes one byte later
    assert [x >> 4 & 1 for x in got[::2]] == [1, 0] * 4 and got[3::2] == [20 + k for k in range(7)], [hex(x) for x in got]
    await check_macro(b, 2)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_host_read_after_a_self_test_reads_the_memory(dut):
    """docs/mbist.md: March C- leaves 0x0000, and a data memory drops the word that a host read had read
    ahead, so a DATA_R after the test reads the macro and not a word from before it. Both cores."""
    b = Bench(dut)
    await b.start()
    for mac, wr, rd in ((1, DATA_W, DATA_R), (4, DATA_W1, DATA_R1)):
        await b.xfer([wr, 0xC0] + [0x11, 0x22, 0x33, 0x44, 0x55, 0x66])
        assert (await b.xfer([rd, 0xC0, 0, 0]))[2:] == [0x11, 0x22]       # reads 0xC2 and 0xC3 ahead
        await check_macro(b, mac)
        for a in (0xC2, 0xC3, 0xC0):
            assert (await b.xfer([rd, a, 0]))[2] == 0, (mac, hex(a))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_host_read_during_a_self_test_shows_the_word_before(dut):
    """docs/mbist.md calls host traffic to the memory under test lost, so a host waits for done. What a DATA_R
    then shows while the test only writes: the word that was read last before the test (here the one read ahead),
    because an idle data memory is not read again. Both cores."""
    b = Bench(dut)
    await b.start()
    for mac, wr, rd in ((1, DATA_W, DATA_R), (4, DATA_W1, DATA_R1)):
        await b.xfer([wr, 0x00, 0x77, 0x88])
        await b.xfer([wr, 0xC0, 0x11, 0x22, 0x33, 0x44])
        assert (await b.xfer([rd, 0xC0, 0]))[2] == 0x11                    # reads 0xC2 and 0xC3 ahead
        await ClockCycles(dut.clk, 100)
        await b.xfer([MBIST, mac])
        got = await b.xfer([rd, 0xD0, 0])                                  # 160 clocks later, 512 clocks of writes
        assert got[2] == 0x33, (mac, hex(got[2]))
        await ClockCycles(dut.clk, 12000)
        r = await b.xfer([MBIST_R] + [0] * 16)
        assert r[1] == 0x40 | mac, r
