# 전원 리셋 직후(soft reset 없이)와 soft reset 직후의 hart 상태, FIFO 순서, 리셋 중 핀, 명령 바이트 동안 MISO 를 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Reset values that only show without a soft reset, or during the reset itself.

Every other test sends a soft reset (CTRL bit 2) before it runs a program, so a wrong
power-on value of a register that the soft reset also clears never showed. Found by
mutation testing (docs/mutation.md, second campaign). Pins and host link only, so it also
runs at gate level.

- A program started right after power-on with CTRL = 1 (run, no soft reset) sees the
  state that docs/architecture.md lists as the soft reset state: Z = 0, C = 0, timer 0,
  CRC register 0, polynomial 0, both FIFOs empty and in order. The same program after a
  soft reset (with Z, C and the timer left non-zero before it) sees the same values.
- While rst_n is low, every output pin is 0 and no protocol pin is enabled.
- MISO is 0 for the whole command byte of every command: the chip has nothing to send
  before it knows the command (pe_hostif.v clears its shift register while CS_N is high).
- The timer period is 0 after power-on, as after a soft reset: a twait first thing is late
  and reloads 0.
- With the launcher's reference pin low through the reset (SCK of SPI mode 0 idles low),
  the first falling edge after power-on is the first edge the launcher records.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

from test import CLK_PS, Bench, assemble
from test_status_ext import RTL_REV  # the one expected value, raised with each revision

# Records Z, C, the timer, the CRC register before and after one byte with the reset
# polynomial, and one byte from the input FIFO; the first run (data byte 0x10 = 0, its
# power-on value) then leaves Z = 0, C = 1 and a running timer for the soft reset.
STATE_PROG = """
start:  jz   zset           ; nothing has set Z yet: it must be 0
        ldi  r3, 0
        jmp  cflag
zset:   ldi  r3, 1
cflag:  jc   cset           ; nothing has set C yet: it must be 0
        ldi  r4, 0
        jmp  timer
cset:   ldi  r4, 1
timer:  tgeth r0
        tgetl r1
        crcgh r5
        crcgl r6
        txb  r3
        txb  r4
        txb  r0
        txb  r1
        txb  r5
        txb  r6
        ldi  r7, 0xA5
        crc  r7, 8          ; polynomial 0: the register stays 0
        crcgh r5
        crcgl r6
        txb  r5
        txb  r6
        rxb  r2             ; the byte the host queued before the run
        txb  r2
        ld   r2, 0x10
        cmpi r2, 0
        jnz  second
        ldi  r2, 1
        st   r2, 0x10
        ldi  r7, 0xFF
        addi r7, 2          ; Z = 0, C = 1 when the soft reset comes
        tset 4000           ; and a timer counting down from 4000
spin:   jmp  spin
second: halt
"""
# Z, C, timer hi, lo, CRC hi, lo, CRC after 0xA5 hi, lo, the queued byte
EXPECT = [0, 0, 0, 0, 0, 0, 0, 0]


async def power_on(dut):
    b = Bench(dut)
    await b.start()
    return b


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_program_without_soft_reset(dut):
    """A program run straight after power-on (CTRL = 1, no soft reset) and again after a
    soft reset reads the cleared flags, timer, CRC and polynomial, and the FIFOs pass
    bytes in order."""
    b = await power_on(dut)
    words, _ = assemble(STATE_PROG)
    await b.load(words)                    # PROG_W only: harts stopped since power-on
    await b.xfer([0x20, 0x3C])             # FIFO_W before any soft reset
    await b.xfer([0x01, 1])                # run hart 0, no soft reset
    got = await b.recv(9)
    dut._log.info(f"power-on run: {got}")
    assert got == EXPECT + [0x3C], f"after power-on, no soft reset: {got}"

    await ClockCycles(dut.clk, 200)        # the timer runs, Z = 0 and C = 1 now
    await b.xfer([0x01, 4])                # soft reset, harts stopped
    await b.xfer([0x20, 0xC3])
    await b.xfer([0x01, 1])
    got = await b.recv(9)
    dut._log.info(f"after soft reset: {got}")
    assert got == EXPECT + [0xC3], f"after a soft reset: {got}"


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_outputs_during_reset(dut):
    """While rst_n is low every output is 0 and no protocol pin is driven."""
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 0b00000010
    dut.ext_oe.value = 0
    dut.ext_out.value = 0
    dut.rst_n.value = 0
    for _ in range(4):
        await ClockCycles(dut.clk, 1, rising=False)
        uo, uio, oe = int(dut.uo_out.value), int(dut.uio_out.value), int(dut.uio_oe.value)
        assert (uo, uio, oe) == (0, 0, 0), f"in reset: uo_out {uo:#x} uio_out {uio:#x} uio_oe {oe:#x}"
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 3)
    uo, uio, oe = int(dut.uo_out.value), int(dut.uio_out.value), int(dut.uio_oe.value)
    assert (uo, uio, oe) == (0, 0, 0), f"after reset: uo_out {uo:#x} uio_out {uio:#x} uio_oe {oe:#x}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_miso_low_during_command_byte(dut):
    """The byte the host clocks in while it sends the command is 0x00 for every command
    that answers, before and after the answer bytes were read."""
    b = await power_on(dut)
    await b.xfer([0x10, 0, 0x12, 0x34])    # PROG_R would read unknown SRAM words otherwise
    await b.xfer([0x20, 0x55])
    cmds = [[0x03] + [0] * 4, [0x11, 0, 0, 0], [0x13, 0, 0], [0x21, 0], [0x32, 0, 0, 0],
            [0x34, 0, 0], [0x44, 0, 0], [0x01, 0], [0x20, 0x77]]
    for _ in range(2):
        for c in cmds:
            rx = await b.xfer(c)
            assert rx[0] == 0, f"MISO during command {c[0]:#04x}: {rx[0]:#04x}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_power_on_status_and_reads_outside_memory(dut):
    """After power-on all 16 STATUS bytes read their reset values (test_outputs reads the
    first 7): flags, PCs, counts 0, ID 0x50, no trigger, not deep, trigger index 0, the
    RTL revision, then 0x50; and DATA_R reads 0 at the frame buffer addresses 0x20 to
    0x9F, as docs/architecture.md says."""
    b = await power_on(dut)
    st = (await b.xfer([0x03] + [0] * 16))[1:]
    assert st == [0, 0, 0, 0, 0, 0x50, 0, 0, 0, 0, 0, RTL_REV] + [0x50] * 4, f"STATUS {st}"
    await b.xfer([0x40, 0] + [0xA5, 0x5A] * 64)    # the frame buffer is not data memory
    got = (await b.xfer([0x13, 0x20] + [0] * 128))[2:]
    assert got == [0] * 128, f"DATA_R 0x20..0x9F {got[:8]}"


# twait as the first instruction: the count is 0, so the period is over and the twait is
# late; it reloads the count from the period, which tgetl reads in the next tick (the
# count would drop by one in that tick, so tgetl comes before tgeth).
PERIOD_PROG = """
        twait
        tgetl r1
        tgeth r0
        txb  r0
        txb  r1
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
# the test is about the late flag being set
@late_on_purpose
async def test_timer_period_after_power_on(dut):
    """The period register is 0 after power-on, as a soft reset leaves it
    (docs/architecture.md: soft reset clears the timer and the period): a twait run first
    thing after power-on, and again after a soft reset, reloads a count of 0 and sets the
    late flag (STATUS byte 3 bit 3 for hart 0)."""
    b = await power_on(dut)
    words, _ = assemble(PERIOD_PROG)
    await b.load(words)
    for what in ("after power-on", "after a soft reset"):
        await b.xfer([0x01, 1])
        got = await b.recv(2)
        st = (await b.xfer([0x03] + [0] * 4))[1:]
        dut._log.info(f"{what}: timer {got}, STATUS byte 3 {st[3]:#04x}")
        assert got == [0, 0], f"{what}: timer after the first twait {got}"
        assert (st[3] >> 3) & 1 == 1, f"{what}: late flag not set, STATUS {st}"
        await b.xfer([0x01, 4])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launcher_first_edge_after_power_on(dut):
    """The launcher records edges of its reference pin only (P0, falling edges, the reset
    choice): with P0 held low from before the reset on, as SCK of SPI mode 0 idles, the
    first falling edge after power-on is its first edge, so PEL_R still reads 0 after it,
    and the second sets the period to the interval between the two (src/pe_pel.v: a
    second edge sets per to the interval; docs/architecture.md, Predictive launcher)."""
    b = Bench(dut)
    b.oe, b.out = 1, 0                     # P0 driven low before and through the reset
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = b.ui
    dut.ext_oe.value = b.oe
    dut.ext_out.value = b.out
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 20)
    T = 1000
    want = [(0, 0), (T & 0xFF, 0)]
    t_fall = None
    for n in range(2):
        if t_fall is not None:             # the next fall exactly T clocks after the last
            await ClockCycles(dut.clk, T - 300 - (int(get_sim_time("ps")) - t_fall) // CLK_PS)
        b.drive(0, 1)
        await ClockCycles(dut.clk, 300)
        b.drive(0, 0)                      # falling edge n + 1
        t_fall = int(get_sim_time("ps"))
        r = await b.xfer([0x34, 0, 0])
        got = (r[1], r[2])
        dut._log.info(f"PEL_R after falling edge {n + 1}: {got}")
        assert got == want[n], f"PEL_R after falling edge {n + 1}: {got}, want {want[n]}"
