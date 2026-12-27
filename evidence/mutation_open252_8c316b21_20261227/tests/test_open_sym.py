# Protocol Block 의 심볼 층(대기열, 급별 심볼, 채움 표시, parity 오류)을 칩 핀과 레지스터에서 보는 새 시험
"""New tests for undecided mutants of the symbol layer (docs/pblock.md, "Symbol layer"; the register list is
in the head of src/pe_sym.v). The symbols are 10 bits long without parity unless a test says so; the
line is read as a data-strobe pair on P4/P5 and driven on P6/P7."""
import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, Timer
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402
from test_su_sym import PINS, RXP, TABLE, drive_pair, ps, sym_setup, watch_pair, xu, xw  # noqa: E402

DROP, SENT, REFUSED, PERR, HELD, STOP = 0x80, 0x40, 0x20, 0x10, 8, 4
TEN = 0x0A                                    # LENA: every symbol 10 bits


def rd(addr):
    """Firmware: register addr of the layer into the next byte at r4."""
    return f"        ldi r0, {0x80 | addr}\n        pbwrite 24, r0\n        pbread r1, 25\n        st r1, [r4]\n        addi r4, 1\n"


def pause(n, tag):
    return f"        ldi r7, {n}\n{tag}:    djnz r7, {tag}\n"


def setup(slow, slnk, regs, at=0xC0):
    return (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE.replace("ldi r0, 4\n", f"ldi r0, {slow}\n", 1)
            + "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + "".join(xw(a, v) for a, v in regs)
            + f"        ldi r0, {slnk}\n        pbwrite 27, r0          ; SLNK\n"
            + f"        ldi r0, 0xA4\n        pbwrite CTRL, r0        ; on, table, LSB first\n        ldi r4, {at}\n")


async def tx_run(b, fw, clocks, size=10):
    """Run fw; the symbols of size bits that leave on the pair, and the bits left over."""
    bits, stats = [], {"both": 0, "undriven": 0}
    await start_fw(b, fw)
    w = cocotb.start_soon(watch_pair(b.dut, bits, stats))
    await wait_halt(b, timeout_us=400)
    await ClockCycles(b.dut.clk, clocks)
    w.cancel()
    await Timer(1, "ns")
    assert stats == {"both": 0, "undriven": 0}, stats
    n = len(bits) // size
    return [sum(v << i for i, v in enumerate(bits[size * k:size * k + size])) for k in range(n)], bits[size * n:]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_layer_registers_read_back(dut):
    """Every register of the layer that the list calls "rw" reads what was written."""
    b = Bench(dut)
    await b.start()
    regs = [(a, 0x5A ^ 0x11 * (a % 7)) for a in range(1, 0x16) if a not in (ps.A_TQH, ps.A_STAT, ps.A_TUH, ps.A_TUS)]
    fw = setup(4, 0, regs) + "".join(rd(a) for a, _ in regs) + "        halt\n"
    await start_fw(b, fw)
    await wait_halt(b)
    got = await mem(b, 0xC0, len(regs))
    width = {ps.A_MARK: 0x1F, ps.A_CLS: 0x3F, **{a: 3 for a in (ps.A_FAH, ps.A_FBH, ps.A_DAH, ps.A_DBH, ps.A_DMH)}}
    assert got == [v & width.get(a, 0xFF) for a, v in regs], [(hex(a), hex(v), hex(g)) for (a, v), g in zip(regs, got)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_class_units_are_no_fill(dut):
    """A class H unit of two symbols and a class M symbol leave with all ten bits, and STAT bit 6 ("fill
    sent") stays 0, also when fill_two is set (fill_on 0: no fill symbols)."""
    b = Bench(dut)
    await b.start()
    for ctrl in (0x01, 0x21):
        fw = (setup(4, 0x05, [(ps.A_LENA, TEN), (ps.A_CTRL, ctrl)]) + xu(1, 0x2A5, more=1) + xu(1, 0x3C3) + xu(2, 0x31E)
              + pause(200, "p") + rd(ps.A_STAT) + rd(ps.A_TUS) + "        halt\n")
        syms, rest = await tx_run(b, fw, 100)
        stat, tus = await mem(b, 0xC0, 2)
        assert syms == [0x2A5, 0x3C3, 0x31E] and rest == [] and (stat, tus) == (0, 0), (hex(ctrl), syms, rest, hex(stat), hex(tus))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_transmitter_off_empties_the_classes(dut):
    """"tx_on low and clear empty H, M": a class M and a class H unit that wait behind the symbol on the
    line are gone after tx_on 0, and nothing leaves when tx_on is 1 again."""
    b = Bench(dut)
    await b.start()
    fw = (setup(40, 0x05, [(ps.A_LENA, TEN), (ps.A_CTRL, 1)]) + xu(2, 0x155) + xu(2, 0x31E) + xu(1, 0x2A5)
          + rd(ps.A_TUS) + xw(ps.A_CTRL, 0) + rd(ps.A_TUS) + xw(ps.A_CTRL, 1) + rd(ps.A_TUS) + rd(ps.A_STAT) + "        halt\n")
    syms, rest = await tx_run(b, fw, 1500)
    got = await mem(b, 0xC0, 4)
    assert got == [0x28, 0, 0, 0] and syms == [] and len(rest) < 10, ([hex(x) for x in got], syms, rest)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_queue_write_in_the_clock_of_a_load(dut):
    """A symbol written into the full queue is refused (STAT bit 5) or sent after the two before it,
    whatever the clock of the write is; the sweep has a write in the clock in which the head leaves."""
    b = Bench(dut)
    await b.start()
    v = [0x155, 0x2C3, 0x31E, 0x2A5]
    n = 20
    for slow, size in ((9, 9), (9, 10)):                       # 81 and 90 clocks a symbol: both phases of the hart
        v = [x & (1 << size) - 1 for x in v]
        fw = setup(slow, 0x05, [(ps.A_LENA, size), (ps.A_CTRL, 1)]) + f"        ldi r6, {n}\nstep:\n"
        for x in v[:3]:
            fw += xw(ps.A_TQL, x & 0xFF) + xw(ps.A_TQH, x >> 8)
        fw += (f"        ldi r0, {0x80 | ps.A_TQL}\n        pbwrite 24, r0\n        ldi r0, {v[3] & 0xFF}\n        pbwrite 25, r0\n"
               + f"        ldi r0, {v[3] >> 8}\n        jtab r6                 ; skips r6 of the nops\n" + "        nop\n" * (n + 1)
               + "        pbwrite 25, r0\n" + rd(ps.A_STAT) + xw(ps.A_STAT, REFUSED) + pause(170, "p") + "        djnz r6, step\n        halt\n")
        syms, rest = await tx_run(b, fw, 100, size)
        stat = await mem(b, 0xC0, n)
        want = [x for s in stat for x in (v[:3] if s & REFUSED else v)]
        dut._log.info(f"OPEN SYM queue: {slow} clocks a bit, STAT after the write, one clock pair later each time: {[hex(s) for s in stat]}")
        assert syms == want and rest == [], (slow, [hex(s) for s in stat], [hex(s) for s in syms], rest)
        assert {s & REFUSED for s in stat} == {0, REFUSED}, (slow, stat)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_parity_error_drops_the_held_symbol(dut):
    """With parity over the next symbol the receiver holds a symbol until the next one is in. When that one
    has a wrong parity bit, both are dropped: STAT = parity error, receiver stopped, nothing held."""
    b = Bench(dut)
    await b.start()
    c = ps.Cfg(ctrl=0x0E, pf=1, pc=1, lens=(9, 9, 9, 9))       # rx_on, par_on, par_odd
    bits = ps.encode([0x0A5, 0x13C, 0x05A], c)
    for bad in (False, True):
        b.drive(RXP, 0)
        b.drive(RXP + 1, 0)
        fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n        ldi r0, 0x08\n        pbwrite LEN, r0\n" + sym_setup(c)
              + "        ldi r0, 0x0A\n        pbwrite 27, r0          ; SLNK pair_rx, sym_rx\n        ldi r0, 0x84\n        pbwrite CTRL, r0\n"
              + xw(ps.A_CTRL, c.ctrl) + "        ldi r4, 0xC0\n        pbread r1, RXD\n        st r1, [r4]\n        addi r4, 1\n"
              + pause(255, "p") + pause(255, "q") + rd(ps.A_STAT) + "        pbread r1, STAT\n        st r1, [r4]\n        halt\n")
        await start_fw(b, fw)
        await ClockCycles(dut.clk, 800)
        s = list(bits)
        s[20] ^= bad                                           # the parity bit of the third symbol
        await drive_pair(b, s, 80_000)
        await wait_halt(b, timeout_us=400)
        first, stat, fifo = await mem(b, 0xC0, 3)
        # good: two symbols are out (one read, one in the FIFO), the third is held
        assert first == 0xA5 and stat == (PERR | STOP if bad else HELD) and (fifo >> 2 & 1) == bad, (bad, hex(first), hex(stat), hex(fifo))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_receiver_off_right_after_a_symbol(dut):
    """rx_on goes to 0 in one of the clocks around the end of a received symbol: the RX FIFO gets that
    symbol or nothing, and nothing arrives later."""
    b = Bench(dut)
    await b.start()
    c = ps.Cfg(ctrl=0x02, lens=(10, 10, 10, 10))
    bits = ps.encode([0x0A5], c)                               # ten bits, the last one 0: both lanes end low
    n = 14
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    count = "        pbread r1, 23\n        st r1, [r4]\n        addi r4, 1\n"
    fw = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n        ldi r0, 0x08\n        pbwrite LEN, r0\n" + sym_setup(c)
          + "        ldi r0, 0x0A\n        pbwrite 27, r0          ; SLNK pair_rx, sym_rx\n        ldi r0, 0x84\n        pbwrite CTRL, r0\n"
          + f"        ldi r4, 0xC0\n        ldi r6, {n}\nstep:\n" + xw(ps.A_CTRL, c.ctrl) + pause(50, "p")
          + f"        ldi r0, {0x80 | ps.A_CTRL}\n        pbwrite 24, r0\n        ldi r1, 0\n        high 0\n" + "        nop\n" * 20
          + "        pbwrite 25, r1          ; rx_on 0\n        low 0\n" + pause(12, "q") + count
          + xw(ps.A_CTRL, c.ctrl) + pause(12, "r") + count + "        ldi r0, 2\n        pbwrite CMD, r0         ; empty the RX FIFO\n"
          + "        djnz r6, step\n        halt\n")
    await start_fw(b, fw)
    for k in range(n):
        while not int(dut.uio_out.value) & 1:                  # P0 high: rx_on goes to 0 in 21 ticks
            await ClockCycles(dut.clk, 1)
            await ReadOnly()
        await Timer(2, "ns")
        await ClockCycles(dut.clk, 10 + k)                     # ten bits of two clocks
        await Timer(2, "ns")
        assert await drive_pair(b, bits, 40_000) == (0, 0)
        while int(dut.uio_out.value) & 1:
            await ClockCycles(dut.clk, 1)
            await ReadOnly()
    await Timer(2, "ns")
    await wait_halt(b, timeout_us=100)
    got = await mem(b, 0xC0, 2 * n)
    dut._log.info(f"OPEN SYM rx off: words in the FIFO, the symbol one clock later each time: {got[::2]}, a little later {got[1::2]}")
    assert got[::2] == got[1::2] and got[0] == 1 and got[-2] == 0 and set(got) == {0, 1}, got
