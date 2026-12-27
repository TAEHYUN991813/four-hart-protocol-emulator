# 코어 명령 하나하나의 약속(타이머 단위의 시작, 호출과 복귀, .nb 의 Z, .h 의 enable, 코어 1 의 pelsel)을 핀과 호스트 링크로 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""One documented behaviour of the harts per test, short, pins and host link only.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources of the expected values: docs/architecture.md (Instructions, Flags and state, Timer,
Shared SRAM, Predictive launcher), docs/tickgen.md, docs/pblock.md "In the chip".
Run: make COCOTB_TEST_MODULES=test_open_core"""
import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run
from test_dbg import inject, state

DATA_R, DATA_R1, STATUS, PEL_R = 0x13, 0x17, 0x03, 0x34


async def ready(dut):
    b = Bench(dut)
    await b.start()
    return b


async def halted(b, mask, clocks=20000):
    """Wait until the harts of mask (bit h: hart h) have halted."""
    for _ in range(clocks // 100):
        st = (await b.xfer([STATUS, 0]))[1] >> 6 & 3 | ((await b.xfer([0x05, 0]))[1] >> 6 & 3) << 2
        if st & mask == mask:
            return
        await ClockCycles(b.dut.clk, 100)
    raise AssertionError(f"harts {mask:#x} not halted: {st:#x}")


async def mem(b, addr, n, core=0):
    return (await b.xfer([DATA_R1 if core else DATA_R, addr] + [0] * n))[2:]


def watch(dut, pin, box):
    """(clock, level) of every change of a line."""
    async def f():
        while True:
            await Edge(getattr(dut, f"p{pin}"))
            box.append((round(get_sim_time("ps") / CLK_PS), int(getattr(dut, f"p{pin}").value)))
    return cocotb.start_soon(f())


UNITS = """
start:  high 0
        tpre 3                  ; units of 8 ticks
        ldi r0, 0
        ldi r1, 5
        low 0                   ; A
        tsetr r0, r1            ; five units
        twait
        high 0                  ; B = A + 2 + 5 units
        twait
        low 0                   ; C = B + 5 units
        tset 5
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        tpre 3                  ; tick 11 after the tset: one unit is over, the next starts again
        twait
        high 0                  ; D = C + 1 + 11 + 4 units + 1
        tpre 0
        tset 3000               ; a period above 2047 ticks
        twait
        low 0
        twait
        high 0                  ; 3000 ticks after the low
        waitp.frz 3, 1          ; P3 is high: the timer stops
        tset 20                 ; and runs again
        twait
        low 0
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_timer_units_and_periods(dut):
    """tset, tsetr and tpre restart the timer's unit; every twait ends one period after the last;
    tset takes 12 bits and starts a frozen timer again. Times in ticks of two clocks."""
    b = await ready(dut)
    ch = []
    w = watch(dut, 0, ch)
    b.drive(3, 1)
    await b.run_program(text=UNITS)
    await halted(b, 1)
    w.cancel()
    assert [v for _, v in ch[-7:]] == [0, 1, 0, 1, 0, 1, 0], ch
    t = [c for c, _ in ch[-7:]]
    d = [(y - x) / 2 for x, y in zip(t, t[1:])]
    # a write follows the end of its twait by one tick; the ticks before the count starts are added
    assert d == [1 + 40 + 1, 40, 1 + 11 + 32 + 1, 2 + 3000 + 1, 3000, 2 + 20 + 1], d


CALLS = """
start:  ldi r1, 0
        lcall first
        st r1, 0x10             ; 3: both parts of the call ran, and ret came back here
        ldi r2, 0x43
        ldi r3, 0x9C
        stx r3, 1:[r2]          ; page 1: only ldx and stx reach it
        ldi r4, 0
        ldx r4, 1:[r2]
        nop
        st r4, 0x11
        ldi r5, 0
fill:   addi r5, 1
        txb.nb r5
        jnz fill                ; Z = 1: the FIFO was full, the byte not taken
        st r5, 0x12
        halt
first:  addi r1, 1
        ljmp second             ; keeps the return address
        halt
second: addi r1, 2
        ret
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_calls_far_memory_and_full_fifo(dut):
    """lcall keeps the return address and ljmp leaves it; stx and ldx reach page 1 of the shared
    SRAM; txb.nb sets Z = 1 on the byte the full FIFO (four bytes) does not take."""
    b = await ready(dut)
    await b.run_program(text=CALLS)
    await halted(b, 1)
    assert await mem(b, 0x10, 3) == [3, 0x9C, 5]
    assert await b.recv(4) == [1, 2, 3, 4]


OWNER = """
start:  ldi r1, 0x35
        pbwrite W00, r1
        cmpi r1, 0x35           ; Z = 1
        pbread.nb r2, W00       ; the owner's access completes: Z = 0
        jz bad
        st r2, 0x10
        halt
bad:    ldi r2, 0xEE
        st r2, 0x10
        halt
hart1:  ldi r3, 0x77
        cmpi r3, 0              ; Z = 0
        pbread r3, W00          ; not the owner: reads 0, no wait
        st r3, 0x11
        ldi r4, 1
        pbread.nb r4, W00       ; and .nb sets Z = 1
        jz sets
        halt
sets:   st r4, 0x12
        ldi r4, 0x5A
        st r4, 0x13
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_protocol_block_access_of_both_harts(dut):
    """pbread.nb of the owner gives the register and Z = 0; the other hart reads 0 and gets Z = 1."""
    b = await ready(dut)
    await b.run_program(text=OWNER, harts=3)
    await halted(b, 3)
    assert await mem(b, 0x10, 4) == [0x35, 0, 0, 0x5A]


HALF = """
start:  nop
        low.h 1                 ; the enable bit lands one clock later than a plain low would
        low 2
        nop
        rel.h 1
        rel 2
        nop
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_half_tick_write_of_a_released_pin(dut):
    """low.h on a pin that nothing drives pulls the line, and rel.h lets it go, each one clock
    after the hart's own clock: the plain writes of the next tick follow one clock later."""
    b = await ready(dut)
    c1, c2 = [], []
    w = watch(dut, 1, c1), watch(dut, 2, c2)
    await b.run_program(text=HALF)
    await halted(b, 1)
    [x.cancel() for x in w]
    assert [v for _, v in c1] == [0, 1] and [v for _, v in c2] == [0, 1], (c1, c2)
    assert [y - x for (x, _), (y, _) in zip(c1, c2)] == [1, 1], (c1, c2)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_open_drain_low_word(dut):
    """The pin word with o = 1, v = 0 (open drain, value 0) pulls its pin and touches no other."""
    b = await ready(dut)
    await b.xfer([0x01, 4])
    await inject(b, 0, 0x7000 | 5 << 6)                      # low 5
    await inject(b, 0, 0x7002 | 2 << 6)
    await ClockCycles(dut.clk, 4)
    assert (int(dut.uio_oe.value), int(dut.uio_out.value)) == (0x24, 0)
    await inject(b, 0, 0x7003 | 2 << 6)                      # rel 2
    await ClockCycles(dut.clk, 4)
    assert int(dut.uio_oe.value) == 0x20
    # An injected jmp moves the PC; an ldi r0 (whose bits 11 to 9 are those of jmp) does not.
    await inject(b, 0, 0x1000)
    assert (await state(b))["pc"][0] == 0
    await inject(b, 0, 0x5000 | 0x2A)
    assert (await state(b))["pc"][0] == 0x2A


TICKS = """
{name}: ldi r2, 0
        ldi r3, 1
        tfk r2, r3
        ldi r3, 4
        tfm r2, r3              ; k / M = 1 / 4
        ldi r3, 30
        low {pin}
        ldi r1, 9
        tfn r2, r3              ; a tick every 30.25 clocks
{name}l: twait.f
        high {pin}
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop                     ; the next tick comes while the hart is busy
        nop
        twait.f                 ; and is taken here at once
        low {pin}
        djnz r1, {name}l
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_ticks_of_both_generators(dut):
    """twait.f takes a tick that came while the hart was busy; both harts of core 0, each with its
    own generator: rises on the ticks 1, 3, 5 ... of a grid of 30 + 1/4 clocks."""
    b = await ready(dut)
    ch = [], []
    w = watch(dut, 1, ch[0]), watch(dut, 2, ch[1])
    words, labels = assemble(TICKS.format(name="start", pin=1) + TICKS.format(name="hart1", pin=2))
    await b.xfer([0x01, 0])
    await load0(b, words, labels["hart1"])
    await run(b, 3, 0)
    await ClockCycles(dut.clk, 1200)
    [x.cancel() for x in w]
    for h, c in enumerate(ch):
        rise = [t for t, v in c if v][-9:]
        assert len([1 for _, v in c if v]) >= 9, (h, c)
        off = [t - rise[0] - 60.5 * k for k, t in enumerate(rise)]
        assert max(off) - min(off) <= 2, f"hart {h}: {off}"


SEL1 = """
start:  pelsel{oe} {ref}, 1
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_core1_selects_the_reference(dut):
    """pelsel on core 1 reaches the shared launcher with all its bits: with the clock on P6 the
    launcher reads its period of 300 clocks (PEL_R: 300 mod 256 and the fraction / 256; for a whole
    number of clocks the estimate stays within 8/256)."""
    b = await ready(dut)
    b.drive(6, 0)
    await b.xfer([0x01, 0])
    w1, _ = assemble(SEL1.format(oe="", ref=6))
    await load1(b, w1, 0)
    await run(b, 0, 1)
    for _ in range(8):
        b.drive(6, 1)
        await ClockCycles(dut.clk, 150)
        b.drive(6, 0)
        await ClockCycles(dut.clk, 150)
    r = (await b.xfer([PEL_R, 0, 0]))[1:]
    assert abs(r[0] * 256 + r[1] - (300 & 0xFF) * 256) <= 8, r


LAUNCH = """
start:  {sel}
        low 3
        {idle}
        rxb r0                  ; the host says when the launcher knows the period
        plaunch 3, 1, 20
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launch_mode_of_reset_and_of_core1(dut):
    """After power-on, with no pelsel and no soft reset, a launch changes the output bit (P3 low,
    then high, enable on). After pelsel.oe on core 1 a launch of core 0 changes the enable bit
    (P3 pulled at the launch, the output bit 0)."""
    b = await ready(dut)

    async def beat(n):
        for _ in range(n):
            b.drive(0, 1)
            await ClockCycles(dut.clk, 50)
            b.drive(0, 0)
            await ClockCycles(dut.clk, 50)
    b.drive(0, 0)
    w0, _ = assemble(LAUNCH.format(sel="nop", idle="nop"))
    await load0(b, w0, 0)
    await b.xfer([0x01, 1])                                  # run, no soft reset since power-on
    beats = cocotb.start_soon(beat(60))
    await ClockCycles(dut.clk, 4000)                         # the launcher locks after 34 rises
    assert (int(dut.uio_oe.value) >> 3 & 1, int(dut.uio_out.value) >> 3 & 1) == (1, 0)
    await b.xfer([0x20, 0])
    await ClockCycles(dut.clk, 400)
    assert (int(dut.uio_oe.value) >> 3 & 1, int(dut.uio_out.value) >> 3 & 1) == (1, 1), "output launch"
    await beats
    await b.xfer([0x01, 0])
    w0, _ = assemble(LAUNCH.format(sel="nop", idle="rel 3"))
    w1, _ = assemble(SEL1.format(oe=".oe", ref=0))
    await load0(b, w0, 0)
    await load1(b, w1, 0)
    await run(b, 1, 1)
    beats = cocotb.start_soon(beat(60))
    await ClockCycles(dut.clk, 4000)
    assert int(dut.uio_oe.value) >> 3 & 1 == 0
    await b.xfer([0x20, 0])
    await ClockCycles(dut.clk, 400)
    assert (int(dut.uio_oe.value) >> 3 & 1, int(dut.uio_out.value) >> 3 & 1) == (1, 0), "enable launch"
    await beats


CORE1_RX = """
        ldi r0, 0x55
        rxwait
        jz idle
        ldi r0, 0xEE            ; a good frame: never on core 1
        txb r0
idle:   rxbytes r0
        txb r0
        ldi r1, 0x77
        txb r1
        halt
"""


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_core1_finds_an_idle_empty_receiver(dut):
    """The receiver of the frame buffer belongs to core 0. On core 1 `rxwait` goes on at once with
    Z = 1 and `rxbytes` reads 0 (architecture.md "Two cores"), for the owner of its unit (hart 2)
    and for the other hart."""
    b = await ready(dut)
    w, _ = assemble(CORE1_RX)
    await load1(b, w, 0)
    for hart in (1, 2):
        await run(b, 0, hart)
        await ClockCycles(dut.clk, 400)
        assert (await b.xfer([0x23] + [0] * 3))[1:] == [0x00, 0x77, 0x00], hart
