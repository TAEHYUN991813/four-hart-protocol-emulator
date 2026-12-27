# 장치 모드(외부 clock)에서 select 가 짧게 풀렸다 다시 걸릴 때 다음 단어의 첫 비트와 남은 받기 단어의 수를 보는 새 시험
"""New tests for undecided mutants (docs/pblock.md "External clock mode (device)": "deselected, the lanes
are released and the bit counters restart; at select the first bit of the first entry is shown at once").
Pins and host link only. P0 data in, P1 data out, P2 the other side's clock, P3 its select."""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402

DEVICE = """
        ldi r0, 0x00
        pbwrite CTRL, r0
        pbwrite LEN, r0         ; eight bits
        ldi r0, {clkc}
        pbwrite CLKC, r0        ; bit 6: CPHA
        ldi r0, 0x10
        pbwrite PINS, r0        ; out P1, in P0, idle level driven while selected
        ldi r0, 0xB2
        pbwrite PIN2, r0        ; select P3, clock P2
        ldi r0, 0xC0
        pbwrite CTRL, r0        ; on, external clock
"""


async def device(dut, words, after="        halt\n", clkc=0x00):
    """A chip with the unit in device mode and these entries in its FIFO, not selected."""
    b = Bench(dut)
    b.drive(3, 1)
    b.drive(2, 0)
    b.drive(0, 0)
    await b.start()
    await start_fw(b, DEVICE.replace("{clkc}", str(clkc)) + "".join(f"        ldi r0, {v}\n        pbwrite {r}, r0\n" for r, v in words) + after)
    await ClockCycles(dut.clk, 400)
    return b


async def bits(b, n):
    """n clocks of the other side; the level of P1 before each rising edge (None: not driven)."""
    got = []
    for _ in range(n):
        await ClockCycles(b.dut.clk, 10)
        got.append((b.level(1) if int(b.dut.uio_oe.value) >> 1 & 1 else None))
        b.drive(2, 1)
        await ClockCycles(b.dut.clk, 10)
        b.drive(2, 0)
    return got


async def cut(dut, width_ps, phase_ps, sent=3):
    """Two words, 0x00 and 0xFF: the first is cut after `sent` bits by a select pulse of this width that
    starts this long after a clock edge of the chip. The ten bits after the pulse."""
    b = await device(dut, [("TXD", 0x00), ("TXD", 0xFF)])
    b.drive(3, 0)
    assert await bits(b, sent) == [0] * sent
    await ClockCycles(dut.clk, 10)
    await Timer(phase_ps, "ps")
    b.drive(3, 1)
    await Timer(width_ps, "ps")
    b.drive(3, 0)
    await ClockCycles(dut.clk, 1)
    return await bits(b, 10)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_select_high_for_two_clocks_starts_the_next_word(dut):
    """A select pulse of a little more than two clocks (41 ns), at four places inside a clock, ends the word
    that was going out; the next word is then sent whole, with its first bit at once."""
    for phase in (1, 6, 11, 16):
        got = await cut(dut, 41_000, phase * 1000)
        assert got == [1] * 8 + [0] * 2, (phase, got)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_select_high_for_one_clock_shows_a_bit_of_the_cut_word(dut):
    """A limit of the circuit, not a promise: a select pulse that the chip samples high at one clock edge only
    (possible for every pulse shorter than 40 ns) ends the word, but the first bit shown after it is
    still the next bit of the word that was cut (0), and only then come the last seven bits of the next word.
    The bit is made one clock ahead (pe_pblock.v nb_cur, nb_ok) and the clock of the deselect still sees
    the old word. A circuit that handles such a pulse fails this test."""
    for phase in (1, 11):
        got = await cut(dut, 20_000, phase * 1000)
        assert got == [0] + [1] * 7 + [0] * 2, (phase, got)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_select_pulse_after_a_whole_word(dut):
    """Three words wait (0x0F, 0xA5, 0xC3), the other side takes the eight bits of the first and lifts the
    select for two clocks or for one. CPHA 1: the second word follows, both ways. CPHA 0: the clock's
    fall after the eighth bit has already taken the second word out of the FIFO, so the pulse ends that
    one and the third word follows; after a pulse of one clock its first bit is wrong (the second bit of 0xA5)."""
    for clkc, high, word in ((0x40, 2, 0xA5), (0x40, 1, 0xA5), (0x00, 2, 0xC3), (0x00, 1, 0x43)):
        b = await device(dut, [("TXD", 0x0F), ("TXD", 0xA5)], "        ldi r0, 0xC3\n        pbwrite TXD, r0\n        halt\n", clkc)
        b.drive(3, 0)
        await bits(b, 8)
        await ClockCycles(dut.clk, 10)
        b.drive(3, 1)
        await ClockCycles(dut.clk, high)
        b.drive(3, 0)
        got = await bits(b, 9)
        assert got[clkc >> 6:][:8] == [word >> i & 1 for i in range(7, -1, -1)], (hex(clkc), high, hex(word), got)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_receive_entry_after_a_select_pulse(dut):
    """A receive-only entry of four words is loaded and seven of its 32 bits have gone. A select pulse of two
    clocks ends it. After a pulse of one clock (the same limit as above) it goes on as if nothing had
    happened, for the 25 bits that are left: the unit is still busy after 20 more, and not after 30."""
    loop = "        ldi r4, 0xA0\nloop:   pbread r1, STAT\n        st r1, [r4]\n        jmp loop\n"
    for high, want in ((2, [0, 0]), (1, [1, 0])):
        b = await device(dut, [("RXW", 3)], loop)
        b.drive(3, 0)
        await bits(b, 7)
        await ClockCycles(dut.clk, 10)
        b.drive(3, 1)
        await ClockCycles(dut.clk, high)
        b.drive(3, 0)
        busy = []
        for n in (20, 10):
            await bits(b, n)
            await ClockCycles(dut.clk, 20)
            busy.append((await mem(b, 0xA0, 1))[0] >> 7)
        assert busy == want, (high, busy)
