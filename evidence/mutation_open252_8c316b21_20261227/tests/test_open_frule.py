# 프레임 규칙의 줄별 상태가 soft reset, 프레임 끝, 전원 인가 뒤에 처음 값인지, 프레임 시작이 없는 edge 간격 모드로 보는 새 시험
"""New tests for undecided mutants of the frame rules (src/pe_frule.v, docs/pblock.md "Frame rules").
A line of the rules keeps three bits: the last byte of its window was seen, all bytes were equal so
far, all bits of the mask were ones so far. A frame start sets them to their first values. Bytes
that come without a frame start (EDGE emode 1, two bytes per measured interval) see what a soft
reset, the end of the frame before, or power on left in them.
Every interval here is 200 half clocks, so the received bytes are C8 00 C8 00 ..; a line with
`drop` that fires at its byte lets that byte through and nothing after it.
Run: make COCOTB_TEST_MODULES=test_open_frule"""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench, assemble
from test_su_chip import mem, start_fw
from test_su_edge import HALF_BIT_PS, SYNC_BITS, drive_edges, manchester_edges, page1

LANE = 4
H = 10_000                                     # a half clock in ps
SUMS = 8
EMPTY = 0xEE                                   # what the data memory holds where no byte was stored
FIRST = [0xC8, 0x11, 0xA2]                     # a frame: starts with a byte of the intervals, ends with the level 1
DROP, ONES = 0x10, 0x08


def rules(lines):
    """Firmware: page 2 window: line r of the rules = (pos, value, mask, cfg), with slot r."""
    t = "        ldi r0, 0x08\n        pbwrite LEN, r0\n"
    for r, (pos, val, msk, cfg) in lines.items():
        for at, v in ((0x40 + r, val), (0x48 + r, msk), (0x50 + 4 * r, pos), (0x51 + 4 * r, r), (0x52 + 4 * r, cfg)):
            t += f"        ldi r0, {at}\n        pbwrite 24, r0\n        ldi r0, {v}\n        pbwrite 25, r0\n"
    return t


# After these lines have seen one byte C8: line 0 matched, line 1 did not match, line 2 saw a zero under its mask.
USED = {0: (0, 0xC8, 0xFF, 1), 1: (0, 0x37, 0xFF, 1), 2: (0, 0x00, 0x37, 1)}


def after(kind, at):
    """The rules of the second run, `at` = place of its first byte, and the number of bytes it must let through."""
    if kind == "equal":                        # line 0 never matches; line 1 matches the fifth byte
        return {0: (at + 2, 0x37, 0xFF, DROP | 1), 1: (at + 4, 0xC8, 0xFF, DROP | 1)}, 5
    # line 2 differs from its value at the seventh byte, but all bits under the mask are ones
    return {2: (at + 6, 0x00, 0xC8, DROP | ONES | 1)}, 7


STORE = f"""
        ldi r4, 0xC0
        ldi r5, {2 * SUMS}
rd:     pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rd
        halt
"""
SUM_MODE = page1(edge=0x40, ecnt=1, rxp=LANE)


async def intervals(b, n):
    """n pairs of edges, 200 half clocks apart."""
    await RisingEdge(b.dut.clk)
    await Timer(2, "ns")
    for _ in range(n):
        for level, wait in ((0, 200), (1, 400)):
            b.drive(LANE, level)
            await Timer(wait * H, "ps")


async def check(b, want):
    await intervals(b, SUMS)
    await ClockCycles(b.dut.clk, 100)
    got = [x for x in await mem(b, 0xC0, 2 * SUMS) if x != EMPTY]
    assert got == ([0xC8, 0x00] * SUMS)[:want], (want, [hex(x) for x in got])


BLANK = [(0xC0, [EMPTY] * (2 * SUMS))]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rules_after_a_soft_reset(dut):
    """A soft reset in the middle of the bytes: the lines start anew."""
    b = Bench(dut)
    await b.start()
    b.drive(LANE, 1)
    for kind in ("equal", "ones"):
        await start_fw(b, rules(USED) + SUM_MODE + STORE)
        await ClockCycles(dut.clk, 700)
        await intervals(b, 2)
        lines, want = after(kind, 0)
        await start_fw(b, rules(lines) + SUM_MODE + STORE, BLANK)
        await ClockCycles(dut.clk, 700)
        await check(b, want)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rules_after_the_end_of_a_frame(dut):
    """A frame of three bytes ends (FLAG.fend), then the firmware goes over to the interval mode without
    a reset: the lines start anew, the place in the frame counts on."""
    b = Bench(dut)
    await b.start()
    bits = SYNC_BITS + [x >> i & 1 for x in FIRST for i in range(8)]
    _, rel = manchester_edges(bits, HALF_BIT_PS)
    for kind in ("equal", "ones"):
        lines, want = after(kind, len(FIRST))
        b.drive(LANE, 1)
        await start_fw(b, rules(USED) + page1(edge=0x80 | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=LANE) + f"""
        ldi r5, {len(FIRST)}
fr:     pbread r1, RXD
        djnz r5, fr
        ldi r6, 0x20
fe:     pbread r1, FLAG
        and r1, r6
        jz fe
""" + SUM_MODE + rules(lines) + "        ldi r0, 0x80\n        pbwrite LEN, r0\n        high 2\n" + STORE, BLANK)
        await ClockCycles(dut.clk, 900)
        await RisingEdge(dut.clk)
        await drive_edges(b, LANE, 1, [100_000 + t for t in rel])
        while not int(dut.uio_out.value) >> 2 & 1:
            await ClockCycles(dut.clk, 1)
        await ClockCycles(dut.clk, 20)
        await check(b, want)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rules_after_power_on(dut):
    """The first run after rst_n, no soft reset given: the lines have their first values and nothing is dropped
    before a line fires."""
    b = Bench(dut)
    for kind in ("equal", "ones"):
        await b.start()
        b.drive(LANE, 1)
        lines, want = after(kind, 0)
        w, _ = assemble(rules(lines) + SUM_MODE + STORE)
        await b.xfer([0x12, 0xC0] + [EMPTY] * (2 * SUMS))
        await b.load(w)
        await b.xfer([0x01, 1])
        await ClockCycles(dut.clk, 700)
        await check(b, want)
