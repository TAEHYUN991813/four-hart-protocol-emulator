# 창 레지스터 되읽기, FLAG 비트별 지움, 반복 압축과 tail word, 반 clock edge 뒤의 패드 순서, 전원 직후의 복귀 주소를 보는 새 시험
"""New tests for undecided mutants (docs/pblock.md: registers behind XIDX/XDAT, FLAG "write 1 to
clear", SMP `rpt`, LMOD `rtail`, RXN/SNL/SNH; docs/dual_role.md: pad rule; docs/architecture.md:
`ret` and the return address). Pins and host link only."""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

from test import Bench, assemble  # noqa: E402
from test_open_edge import FEND, FLEV, H, LANE, PHASES, begin, frames_fw, lsb, nrz, play, wr  # noqa: E402
from test_open_line import pin_rows  # noqa: E402
from test_su_chip import PadWatch, mem, start_fw, wait_halt  # noqa: E402
from test_su_edge import page1  # noqa: E402

# XIDX: (first register, bits kept by it and the ones after it)
WINDOW = [(0x00, [0xFF, 0xFF, 0x0F, 0xFF, 0xFF, 0xFF, 0x1F])]                        # pulse sub-module
WINDOW += [(0x40, [0xFF] * 16)] + [(0x50 + 4 * r, [0x3F, 0x07, 0xFF]) for r in range(4)] + [(0x60, [0x7F, 0xFF])]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pulse_and_frame_rule_registers_read_back(dut):
    """Every register of the pulse sub-module and of the frame rules reads back what was written, in all
    its bits, with two patterns that differ in every bit and from register to register."""
    b = Bench(dut)
    await b.start()
    keep = [m for _, ms in WINDOW for m in ms]
    for flip in (0x00, 0xFF):
        val = [(0x35 + 0x4B * k & 0xFF) ^ flip for k in range(len(keep))]
        w = r = "        ldi r0, 0x08\n        pbwrite LEN, r0\n"
        r += "        ldi r4, 0xA0\n"
        k = 0
        for at, ms in WINDOW:
            w += f"        ldi r0, {at}\n        pbwrite 24, r0\n"
            r += f"        ldi r0, {at}\n        pbwrite 24, r0\n"
            for _ in ms:
                w += f"        ldi r0, {val[k]}\n        pbwrite 25, r0\n"
                r += "        pbread r0, 25\n        st r0, [r4]\n        addi r4, 1\n"
                k += 1
        await start_fw(b, w + r + "        halt\n")
        await wait_halt(b)
        got = await mem(b, 0xA0, len(keep))
        want = [v & m for v, m in zip(val, keep)]
        assert got == want, (hex(flip), [(k, hex(g), hex(x)) for k, (g, x) in enumerate(zip(got, want)) if g != x])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_flags_clear_one_at_a_time(dut):
    """FLAG "write 1 to clear": after a frame with a lane event both `flev` (bit 6) and `fend` (bit 5) are
    set; a write of one bit clears that one and keeps the other, in both orders."""
    b = Bench(dut)
    await b.start()
    rule, bit = LANE + 1, 8 * H
    clear = "        ldi r1, 0xFF\n        pbwrite FLAG, r1\n"
    base = (wr("DIVI", 8) + wr("LEN", 0x08) + wr(24, 0x60) + wr(25, 0x4A) + wr(24, 0x61) + wr(25, 3) + wr(26, 0)
            + page1(edge=0xD0, ecnt=5, endgap=255, rxp=LANE) + frames_fw(1))
    assert base.count(clear) == 1
    for first, second in ((FEND, FLEV), (FLEV, FEND)):
        seq = "".join(f"        ldi r1, {v}\n        pbwrite FLAG, r1\n        pbread r1, FLAG\n        st r1, [r2]\n        addi r2, 1\n"
                      for v in (first, second))
        await begin(b, base.replace(clear, seq), (LANE, rule), (1, 0))
        t = cocotb.start_soon(play(b, LANE, 1, nrz([0] + [1, 0] * 7 + [1, 1] + lsb([0x35, 0xCA, 0x5A]) + [1], bit), PHASES[0]))
        await Timer(33 * bit, "ps")                            # in the second data byte
        b.drive(rule, 1)
        await Timer(2 * bit, "ps")
        b.drive(rule, 0)
        await t
        await wait_halt(b)
        rec = await mem(b, 0xA0, 6)
        assert rec[1] == FEND | FLEV and rec[4:6] == [second, 0], (hex(first), [hex(x) for x in rec])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_tail_word_is_no_repeat(dut):
    """SMP `rpt` counts a word equal to the last unread one as a repeat of it. A tail word (LMOD `rtail`,
    marked in the entry's bit 8) of the same value is another entry: five frames of 0x7D and the bits 1, 0
    and five times 1 (the last four from the idle line, until ENDGAP ends the frame) give ten entries."""
    b = Bench(dut)
    await b.start()
    n, bit = 5, 8 * H
    fw = (wr("DIVI", 8) + wr("SMP", 0x20) + wr("LEN", 0x08) + wr(26, 0x08) + page1(edge=0xC0, ecnt=5, endgap=40, rxp=LANE)
          + f"        rxb r1\n        ldi r1, 0x08\n        pbwrite LEN, r1\n        ldi r4, 0xA0\n        ldi r3, {2 * n + 1}\n"
          + "rd:\n" + "".join(f"        pbread r1, {s}\n        st r1, [r4]\n        addi r4, 1\n" for s in (29, 30, 31))
          + "        djnz r3, rd\n        halt\n")
    await begin(b, fw)
    for _ in range(n):
        await play(b, LANE, 1, nrz([0] + [1, 0] * 7 + [1, 1] + lsb([0x7D]) + [1, 0, 1], bit), PHASES[0])
        b.drive(LANE, 1)
        await Timer(60 * bit, "ps")
    await b.xfer([0x20, 0])                                    # FIFO_W: read them
    await wait_halt(b)
    got = await mem(b, 0xA0, 3 * (2 * n + 1))
    got = [tuple(got[k:k + 3]) for k in range(0, len(got), 3)]
    assert got == [(0x00, 0x7D, 0x80), (0x70, 0x7D, 0x81)] * n + [(0x80, 0x7D, 0x01)], [tuple(map(hex, x)) for x in got]


HALF_FW = """
        ldi r0, 0x00
        pbwrite PINS, r0        ; data out on P0
        ldi r0, 8
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite DIVK, r0
        ldi r0, 3
        pbwrite DIVM, r0
        ldi r0, 2
        pbwrite 29, r0          ; units of 9, 8, 8 half clocks
        pbwrite CLKC, r0        ; bit 1: half-clock units
        ldi r5, 0x35
        ldi r6, 10
word:   ldi r0, 0x84
        pbwrite CTRL, r0
        pbwrite TXD, r5
        pbread r1, SYNC         ; the word is out
        ldi r0, 0
        pbwrite CTRL, r0        ; unit off, P0 released
        nop
        nop
        nop
        high 0
        nop
        rel 0
        nop
        low 0
        nop
        rel 0
        nop
        high 0
        nop
        low 0
        nop
        rel 0
        nop
        addi r5, 0x4B
        djnz r6, word
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pad_rule_after_half_clock_edges(dut):
    """The Protocol Block changes P0 at falling clock edges too (units of 25/3 half clocks). After each of
    ten words a hart drives the released pin high and low and releases it: no pad changes its value and its
    enable in one clock except from released 1 to driven 0, and the pin shows what the hart asks for."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, HALF_FW)
    await wait_halt(b)
    dut._log.info(f"OPEN PAD moves {pads.moves}, against the rule {pads.bad[:4]}, zero width {pads.pulses[:4]}")
    assert pads.moves["up"] >= 20 and pads.moves["down"] >= 10 and pads.bad == [] and pads.pulses == [], (pads.moves, pads.bad[:4], pads.pulses[:4])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_return_address_after_power_on(dut):
    """`ret` without a `call` before it goes to word 0, after rst_n alone and after a soft reset: the loop
    `high 0`, `low 0`, `ret` takes three ticks. The program memory holds zeros (`nop`) in all other
    words (the self test leaves them), so a return to another word takes more ticks."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x48, 0x00])                                 # MBIST: March C- on the program memory of core 0
    await ClockCycles(dut.clk, 10_300)
    assert (await b.xfer([0x49, 0]))[1] == 0x40, "self test of the program memory"
    w, _ = assemble("        high 0\n        low 0\n        ret\n")
    await b.load(w)
    for soft in (False, True):
        if soft:
            await b.xfer([0x01, 0])
            await b.xfer([0x01, 4])
        t = cocotb.start_soon(pin_rows(b, (0,), 400))
        await b.xfer([0x01, 1])
        await t
        await Timer(1, "ns")
        rows = await pin_rows(b, (0,), 60)
        await Timer(1, "ns")
        v = [x[1][0] for x in rows]
        up = [k for k in range(1, len(v)) if v[k] > v[k - 1]]
        assert len(up) >= 9 and {n - k for k, n in zip(up, up[1:])} == {6}, (soft, up)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_push_right_after_a_soft_reset_is_kept(dut):
    """Hart 0's first instruction after a soft reset pushes a word: the FIFO holds it, also when the reset
    came in the clock after a FIFO flush (CMD bit 0). The program flushes in every tick, and the reset
    comes at both places inside a tick."""
    b = Bench(dut)
    await b.start()
    text = """
        pbwrite TXD, r0         ; the first instruction after the reset
        pbread r1, STAT
        ldi r4, 0xA0
        st r1, [r4]
        ldi r2, 0x01
loop:
""" + "        pbwrite CMD, r2\n" * 24 + "        jmp loop\n"
    await start_fw(b, text)
    for shift in range(4):
        await ClockCycles(dut.clk, 200 + shift)
        await b.xfer([0x12, 0xA0, 0xEE])
        await b.xfer([0x01, 0x05])
        await ClockCycles(dut.clk, 60)
        st = (await mem(b, 0xA0, 1))[0]
        assert st & 0x30 == 0, (shift, hex(st))   # neither full nor empty: one word
