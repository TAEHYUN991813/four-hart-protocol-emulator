# 전원을 켠 직후(soft reset 없이)와 soft reset 뒤에 모든 레지스터가 문서의 처음 값을 갖는지 두 코어에서 읽어 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""Values right after rst_n without a soft reset, and after a soft reset. Pins and host link only.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources: docs/pblock.md "Register map" (column Reset; "clear": every register to its reset value),
the tables of the sub-modules behind the page 2 window, "Line mode in the chip" and its settings,
docs/dly.md (the eight registers are 0 after reset; a soft reset clears them), docs/architecture.md
(STATUS byte 3, the FIFO counts).
Run: make COCOTB_TEST_MODULES=test_open_poweron"""
import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench, assemble
from test_core1 import load0, load1, run
from test_su_linemode import FRAME_TX, FRAME_W, LINE_W
from test_su_linemode import TX_FW as LINE_TX_FW

DATA_R, DATA_R1, FIFO_W, FIFO_R, FIFO_W1, FIFO_R1 = 0x13, 0x17, 0x20, 0x21, 0x22, 0x23
IDLE = 0x54         # STAT: idle, TX FIFO empty, RX FIFO empty
# sel 19 (RXD) waits for a word and is left out; XIDX (24, page 2) is read before XDAT steps it
READS = ([(0, s) for s in range(32) if s != 19] + [(1, s) for s in range(24, 29)]
         + [(2, s) for s in range(24, 32)] + [(3, s) for s in range(24, 29)])
# RXN (page 2 sel 29) of an empty FIFO reads 0x80; the unit of core 1 has no page 2
WANT = {DATA_R: [{20: IDLE, 22: IDLE}.get(s, 0x80 if (p, s) == (2, 29) else 0) for p, s in READS],
        DATA_R1: [IDLE if s in (20, 22) else 0 for p, s in READS]}


def reads():
    """Firmware: every register of the Protocol Block into data memory from 0xA0."""
    t, page = "        ldi r4, 0xA0\n", 0
    for p, s in READS:
        if p != page:
            t += f"        ldi r1, {(p & 1) << 7 | (p >> 1) << 3}\n        pbwrite LEN, r1\n"
            page = p
        t += f"        pbread r1, {s}\n        st r1, [r4]\n        addi r4, 1\n"
    return t


async def halted2(b):
    for _ in range(100):
        a = [(await b.xfer([c, 0]))[1] >> 6 & 1 for c in (0x03, 0x05)]
        if a == [1, 1]:
            return
        await ClockCycles(b.dut.clk, 100)
    raise AssertionError(f"not halted: {a}")


async def check_reads(b):
    for cmd, want in WANT.items():
        got = (await b.xfer([cmd, 0xA0] + [0] * len(READS)))[2:]
        assert got == want, (cmd, [(p, s, hex(g), hex(w)) for (p, s), g, w in zip(READS, got, want) if g != w])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_protocol_block_registers_after_power_on(dut):
    """Both units read their reset values when no soft reset has ever been given."""
    b = Bench(dut)
    await b.start()
    w, _ = assemble("start:\n" + reads() + "        halt\n")
    await load0(b, w)
    await load1(b, w)
    await b.xfer([0x01, 0x09])                       # run harts 0 and 2, CTRL bit 2 stays 0
    await halted2(b)
    await check_reads(b)


FILL = """
start:  ldi r2, 0xA5
        pbwrite 29, r2
        pbwrite 30, r2
        pbwrite W00, r2
        pbwrite W01, r2
        pbwrite W10, r2
        pbwrite W11, r2
        pbwrite LVL, r2
        pbwrite STUF, r2
        pbwrite SMP, r2
        pbwrite DIVI, r2
        pbwrite DIVK, r2
        pbwrite DIVM, r2
        pbwrite DIVH, r2
        pbwrite PIN2, r2
        pbwrite CLKC, r2
        pbwrite 24, r2
        pbwrite 25, r2
        pbwrite 26, r2
        pbwrite 27, r2
        ldi r1, 0x80
        pbwrite LEN, r1
        pbwrite 25, r2
        pbwrite 26, r2
        pbwrite 27, r2
        pbwrite 28, r2
        pbwrite 24, r2
        ldi r1, 0x88
        pbwrite LEN, r1
        pbwrite 24, r2
        pbwrite 25, r2
        pbwrite 26, r2
        pbwrite 27, r2
        pbwrite 28, r2
        ldi r1, 0x08
        pbwrite LEN, r1
        pbwrite 26, r2
        ldi r1, 0x2F
        pbwrite 27, r1
        ldi r1, 0x35
        pbwrite 24, r1
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_protocol_block_registers_after_soft_reset(dut):
    """Settings of all four pages are written, then a soft reset: the reset values are back."""
    b = Bench(dut)
    await b.start()
    for text in (FILL, "start:\n" + reads() + "        halt\n"):
        w, _ = assemble(text)
        await b.xfer([0x01, 0])
        await load0(b, w)
        await load1(b, w)
        await run(b, 1, 1)
        await halted2(b)
    await check_reads(b)


WINDOWS = """
start:  ldi r1, 0x08
        pbwrite LEN, r1
        ldi r4, 0x10
        ldi r3, {first}
        pbwrite 24, r3
        ldi r5, {n}
rd:     pbread r1, 25
        st r1, [r4]
        addi r4, 1
        djnz r5, rd
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_window_registers_after_power_on(dut):
    """Pulse (XIDX 0x00), frame rules (0x40) and symbol layer (0x80): every register reads 0."""
    b = Bench(dut)
    await b.start()
    for first, n in ((0x00, 7), (0x40, 0x22), (0x80, 0x16)):
        w, _ = assemble(WINDOWS.format(first=first, n=n))
        await b.xfer([0x01, 0])
        await load0(b, w)
        await b.xfer([0x01, 1])
        await ClockCycles(dut.clk, 600)
        got = (await b.xfer([DATA_R, 0x10] + [0] * n))[2:]
        assert got == [0] * n, (hex(first), [hex(x) for x in got])
        # The program counter goes back to 0 only with rst_n or a soft reset.
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)


LINES = """
start:  ldi r4, 0x10
""" + "".join(f"        dlyr r1, {k}\n        st r1, [r4]\n        addi r4, 1\n" for k in range(8)) + """
        rxb r2
        txb r2
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_delay_lines_and_fifos_after_power_on(dut):
    """The delay line registers read 0 on both cores; the FIFO counts are 0 and the first byte of
    the host goes through each core and back, with no soft reset."""
    b = Bench(dut)
    await b.start()
    w, _ = assemble(LINES)
    await load0(b, w)
    await load1(b, w)
    for cmd in (0x03, 0x05):
        assert (await b.xfer([cmd, 0, 0, 0, 0]))[4] & 0x77 == 0, hex(cmd)        # both FIFO counts
    await b.xfer([0x01, 0x09])
    await ClockCycles(dut.clk, 200)
    for cmd in (DATA_R, DATA_R1):
        assert (await b.xfer([cmd, 0x10] + [0] * 8))[2:] == [0] * 8, hex(cmd)
    for wr, rd, v in ((FIFO_W, FIFO_R, 0x3C), (FIFO_W1, FIFO_R1, 0xC5)):
        await b.xfer([wr, v])
        await ClockCycles(dut.clk, 40)
        assert (await b.xfer([rd, 0]))[1] == v, hex(wr)


FULL = """
start:  ldi r1, 0x65            ; register 0 of the delay lines: fine edges, tap 37, the line off
        dlyw 0, r1
        dlyr r2, 0
        st r2, 0x10
""" + "        txb r1\n        txp r1\n" * 4 + """        halt
"""

AFTER = """
start:  dlyr r1, 0
        st r1, 0x10
        ldi r3, 0
        rxp.nb r2               ; Z=1: nothing from the other core
        jz none
        ldi r3, 1
none:   st r3, 0x11
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fine_bit_and_full_fifos_after_soft_reset(dut):
    """The fine bit of the delay lines is set and all six FIFOs are full (four bytes each: host to
    core, core to host, core to core). A soft reset clears the bit (docs/dly.md) and empties the FIFOs
    (docs/architecture.md, Flags and state)."""
    b = Bench(dut)
    await b.start()

    async def go(text):
        w, _ = assemble(text)
        await b.xfer([0x01, 0])
        await load0(b, w)
        await load1(b, w)
        await run(b, 1, 1)
        await halted2(b)

    async def counts():
        return [(await b.xfer([cmd, 0, 0, 0, 0]))[4] & 0x77 for cmd in (0x03, 0x05)]

    await go(FULL)
    for cmd in (FIFO_W, FIFO_W1):
        await b.xfer([cmd, 1, 2, 3, 4])
    assert await counts() == [0x44, 0x44]
    assert (await b.xfer([DATA_R, 0x10, 0]))[2] == 0x65
    await go(AFTER)
    assert await counts() == [0, 0]
    for cmd in (DATA_R, DATA_R1):
        assert (await b.xfer([cmd, 0x10, 0, 0]))[2:] == [0, 0], hex(cmd)


async def frame_bits(dut, pin, clocks=1200):
    """The bits (4 clocks each) of one frame on a pin the unit drives only inside the frame."""
    rows = []
    for _ in range(clocks):
        await RisingEdge(dut.clk)
        await ReadOnly()
        rows.append((int(dut.uio_oe.value) >> pin & 1, int(dut.uio_out.value) >> pin & 1))
    await Timer(1, "ns")
    on = [i for i, r in enumerate(rows) if r[0]]
    assert on and on[-1] - on[0] == len(on) - 1, "the pin must be driven in one piece"
    return len(on), [rows[i][1] for i in range(on[0] + 2, on[-1] + 1, 4)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_line_settings_after_soft_reset(dut):
    """Line setting 1 (CRC width - 1) is 0 after a soft reset, so a frame with crc_tx on carries
    one CRC bit. A width of 8 bits set before the soft reset is gone after it."""
    b = Bench(dut)
    await b.start()
    text = LINE_TX_FW.format(pins=0xC6)
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 200)
    await b.xfer([LINE_W, 1, 7])
    await b.run_program(text=text)                      # its soft reset clears the line settings
    await ClockCycles(dut.clk, 200)
    await b.xfer([FRAME_W, 0, 0x3C, 0x00])
    await b.xfer([LINE_W, 0, 0x80 | 0x20])              # fb_tx, crc_tx; generator, init and inversion 0
    t = cocotb.start_soon(frame_bits(dut, 4))
    await b.xfer([FRAME_TX, 1])
    n, bits = await t
    data = [0x3C >> i & 1 for i in range(8)]
    assert n == 36 and bits == data + [0], (n, bits)    # eight data bits and one CRC bit


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_host_clock_high_at_the_end_of_reset(dut):
    """The host clock line counts as low during the reset. A host that already holds select low and the
    clock high when the reset ends has given the first rising edge with it: with the data line low then and
    the other seven bits of 0x03 after it, the chip answers with STATUS (byte 5 is 0x50). With select high the
    level of the clock line does nothing."""
    b = Bench(dut)
    sck, cs = 1, 2                                             # bits of ui_in, the data line is bit 2
    for select in (1, 0):
        await b.start()
        idle = b.ui
        assert idle & cs and not idle & sck
        b.ui = (idle | sck) & ~4 if select else (idle | sck) & ~(cs | 4)
        dut.ui_in.value = b.ui
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 10)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 10)
        if select:                                             # ends the edge and selects: a whole command follows
            b.ui = idle
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, 20)
            assert (await b.xfer([0x03] + [0] * 6))[6] == 0x50
            continue
        got = 0
        for k in range(1, 8 * 7):
            bit = 0x03 >> 7 - k & 1 if k < 8 else 0
            b.ui = b.ui & ~(sck | 4) | bit << 2
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, 10)
            got = got << 1 | int(dut.uo_out.value) & 1
            b.ui |= sck
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, 5)
        b.ui = idle
        dut.ui_in.value = b.ui
        await ClockCycles(dut.clk, 20)
        assert got & 0xFF == 0x50, hex(got)
