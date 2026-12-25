# Amiga 키보드 링크 펌웨어를 원문이 허용하는 범위의 끝(1 us 펄스, 시간 초과 직전, 비트 유실, 느린 호스트)에서 돌리는 경계 시험
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/amiga_kbd_keyboard.pe and firmware/amiga_kbd_computer.pe, written
after the frozen module test_amiga_kbd.py and on top of its models and checks. Pages are those
of the Amiga Hardware Reference Manual, Third Edition (see amiga_kbd_model.py)."""
import os
import sys

import cocotb
from cocotb.triggers import RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import amiga_kbd_model as m  # noqa: E402
import test_amiga_kbd as t  # noqa: E402
from amiga_kbd_model import ONE, ChipPins, Computer, Hs, Keyboard, Link, wait_us  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FD, FE, F9 = m.INIT_STREAM, m.TERM_STREAM, m.LOST_SYNC


# ------------------------------------------------------------------ the chip is the keyboard

class EdgeComputer(Computer):
    """after="edge": delay_us after KDAT goes high behind the last bit, 0 = in the same instant."""

    async def pulse(self, rise, hs):
        if hs.after != "edge":
            return await super().pulse(rise, hs)
        if not self.link.level("KDAT"):
            await RisingEdge(self.link.wire("KDAT"))
        if hs.delay_us:
            await wait_us(hs.delay_us)
        self.link.pull(self.party, "KDAT", True)
        await wait_us(hs.width_us)
        self.link.pull(self.party, "KDAT", False)


async def k_edge(link, unit, timeout_ms, codes, answers):
    """Each transmission is answered by answers[i] and none may need a resync."""
    cpu = EdgeComputer(link, have=[1] * 7, answer=lambda i: answers[i])
    link.start(cpu.run())
    await unit.start(link, timeout_ms)
    link.start(unit.send([0, *codes]))
    exp = [ONE, FD, FE, *codes]
    clocks = 1 + 8 * (len(exp) - 1)
    await t.until(lambda: cpu.nclk >= clocks, len(exp) * (0.8 + timeout_ms) + 5,
                  lambda: f"{cpu.nclk} of {clocks} clocks, the computer has {t.hx(cpu.codes)}")
    await wait_us(700)
    m.check_keyboard(link, unit.party, exp, timeout_ms)
    m.check_open_collector(link)
    assert cpu.codes == [0xFF, FD, FE, *codes], t.hx(cpu.codes)


# us after KDAT is released behind a last bit that is 1
UP_AT = [0, 0.03, 0.07, 0.13, 0.25, 0.45, 0.71, 0.93, 1.17]
# us after the last rising edge of KCLK, last bit 0: KDAT is high, the computer has all bits
DOWN_AT = [0.01, 0.51, 3.33, 9.77, 15.11, 18.93, 19.55, 19.97, 20.31]


async def k_short_pulses(link, unit, timeout_ms):
    """p. 357: "The keyboard must be able to detect pulses greater than or equal to 1
    microsecond", at every moment at which the computer has the eighth bit and the line is not
    held by the keyboard itself."""
    answers = [Hs(d, m.HS_DETECT, "edge") for d in UP_AT[:3]]  # the 1 of the sync, $FD, $FE
    codes = []
    for i, d in enumerate(UP_AT[3:]):
        codes.append(0x80 | (i * 11 + 1))
        answers.append(Hs(d, m.HS_DETECT, "edge"))
    for i, d in enumerate(DOWN_AT):
        codes.append(i * 13 + 2)
        answers.append(Hs(d, m.HS_DETECT, "clock"))
    await k_edge(link, unit, timeout_ms, codes, answers)


async def k_last_moment(link, unit, timeout_ms):
    """p. 359: a handshake "within 143 ms of the last clock" is in time: pulses of 1 us that
    begin 2, 0.5 and 0.1 us before that, behind a last bit 1 and a last bit 0."""
    before = [2.0, 0.5, 0.1]
    codes = [0xB5, 0x35, 0xC4, 0x44, 0xD9, 0x59]
    late = [Hs(timeout_ms * 1000 - x, m.HS_DETECT, "clock") for x in before for _ in range(2)]
    await k_edge(link, unit, timeout_ms, codes, [Hs()] * 3 + late)


async def k_long_boot(link, unit, timeout_ms):
    """p. 360: "The keyboard must continue clocking out 1s for however long is necessary": the
    computer sees nothing of the first four, so 12 are needed; still no $F9."""
    got = await t.k_run(link, unit, timeout_ms, [0, 0x35], [ONE] * 12 + [FD, FE, 0x35], noise=range(4))
    assert got == [0xFF, FD, FE, 0x35], t.hx(got)


async def k_lost_bits(link, unit, timeout_ms):
    """p. 359: the computer misses 1, 3, 7 or all 8 clocks of a code: as many 1 bits, $F9, the code."""
    exp, noise, want, clocks = [ONE, FD, FE], [], [0xFF, FD, FE], 17
    codes = [0x00, 0x59, 0xE7, 0x35]
    for code, k in zip(codes, (1, 3, 7, 8)):
        noise += range(clocks, clocks + k)
        exp += [code] + [ONE] * k + [F9, code]
        want += [m.code_of(m.wire_bits(code)[k:] + [1] * k), F9, code]
        clocks += 24 + k
    got = await t.k_run(link, unit, timeout_ms, [0, *codes], exp, have=[1] * 7, noise=noise)
    assert got == want, t.hx(got)


async def k_lost_f9(link, unit, timeout_ms):
    """p. 359 for the $F9 itself: it is a code like any other, so when it loses clocks it is
    announced by a $F9 and sent again before the code it stands for (as the frozen model does)."""
    exp = [ONE, FD, FE, 0x35, ONE, F9, ONE, ONE, F9, F9, 0x35, 0xB5]
    got = await t.k_run(link, unit, timeout_ms, [0, 0x35, 0xB5], exp, have=[1] * 7,
                        noise=(17 + 4, 17 + 8 + 1 + 2, 17 + 8 + 1 + 6))
    assert got[:3] == [0xFF, FD, FE] and got[-4:] == [F9, F9, 0x35, 0xB5] and len(got) == 9, t.hx(got)


# ------------------------------------------------------------------ the chip is the computer

def check_visible(link, who, kbd="kbd"):
    """p. 251: "the pulse must be at least 85 microseconds": counted from the moment the
    keyboard has let go of KDAT, so that no part of it hides behind the last bit."""
    holds = link.pulses(kbd, "KDAT")
    for k, (s, e) in enumerate(link.pulses(who, "KDAT")):
        begin = max([s] + [he for hs, he in holds if hs < s < he])
        assert e - begin >= m.ps(m.HS_SOFTWARE) - m.ROUND, \
            f"handshake {k}: only {m.us_of(e - begin):.2f} us after the keyboard's release"


async def c_bit_cells(link, unit, timeout_ms):
    """The computer follows KCLK (p. 251): bit cells of half and one and a half times the 20 us
    of p. 358 and a very slow one, the next code 1 us after the handshake; every handshake is
    visible for 85 us, also behind a hold of 30 us."""
    kb = Keyboard(link, timeout_ms, gap_us=1.0)
    codes = [0x35, 0xCA] * 4

    async def script():
        for kb.setup, kb.low, kb.hold in ((10, 10, 10), (30, 30, 30), (10, 30, 22), (150, 200, 30)):
            for c in codes[:2]:
                await kb.transmit(c)
    await t.c_run(link, unit, kb, script(), codes, codes, 1.2 * len(codes) + 8 + timeout_ms)
    check_visible(link, unit.party)


async def c_extra_bits(link, unit, timeout_ms):
    """p. 359, p. 360: the computer is "somewhere in the middle of receiving": noise has clocked
    1, 2, 4 or 7 bits in before a code. After at most one resync of at most eight 1 bits the
    next codes arrive right; the damaged code is announced by $F9 and repeated, or (one bit too
    many: the keyboard ends inside the handshake and takes it for its own) replaced by garbage."""
    kb = Keyboard(link, timeout_ms)
    await unit.start(link, timeout_ms)
    await wait_us(50)
    for n in (1, 2, 4, 7):
        for _ in range(n):
            link.pull("noise", "KCLK", True)
            await wait_us(20)
            link.pull("noise", "KCLK", False)
            await wait_us(20)
        first = len(kb.sent)

        async def script():
            for c in (0x35, 0xB5, 0x44):
                await kb.transmit(c)
        sending = link.start(script())
        while not sending.done():
            await unit.rest()
            await wait_us(100)
        await wait_us(300)
        got, sent = (await unit.rest())[:], kb.sent[first:]
        cocotb.log.info(f"AMIGA edge {n} bits too many: the keyboard sent {t.hx(sent)}, the host has {t.hx(got)}")
        ones = sent.count(ONE)
        assert ones <= 8, f"{n} bits too many: {ones} resync clocks"
        assert sent == [0x35] + ([ONE] * ones + [F9, 0x35] if ones else []) + [0xB5, 0x44], t.hx(sent)
        want = ([F9, 0x35] if ones else []) + [0xB5, 0x44]
        assert got[-len(want):] == want and len(got) == len(want) + (2 if ones else 1), \
            f"{n} bits too many: the host got {t.hx(got)}, expected garbage, then {t.hx(want)}"
        unit.got.clear()
    m.check_open_collector(link)
    assert not link.pulses(unit.party, "KCLK"), "the computer pulls KCLK low (p. 357)"


async def c_slow_host(link, unit, timeout_ms):
    """p. 251: the keyboard waits for the handshake, which the processor issues. The host leaves
    its FIFO of four bytes full, first for less than the time-out (nothing is lost, no resync),
    then for longer (the code that waited comes again behind a $F9, none is missing, no garbage)."""
    kb = Keyboard(link, timeout_ms)
    await unit.start(link, timeout_ms)
    await wait_us(50)
    codes = [0x01, 0x81, 0x12, 0x92, 0x23, 0xA3, 0x34, 0xB4, 0x45, 0xC5]

    async def script():
        for c in codes:
            await kb.transmit(c)
    done = link.start(script())
    await t.until(lambda: len(kb.sent) == 5, 5, lambda: t.hx(kb.sent))
    await wait_us(480 + 1000 * timeout_ms / 2)  # the fifth code is out and waits for its handshake
    assert len(link.pulses(unit.party, "KDAT")) == 4, "a handshake for a code the host has no room for"
    await unit.read(5, 2)
    await t.until(lambda: len(kb.sent) == 10, 5, lambda: t.hx(kb.sent))
    await wait_us(480 + 2500 * timeout_ms)
    assert not done.done(), "a handshake for a code the host has no room for"
    await unit.read(12, 3 * timeout_ms + 5)
    await wait_us(700)
    got = list(await unit.rest())
    ones = kb.sent.count(ONE)
    assert ones == 2, f"{ones} resync clocks: {t.hx(kb.sent)}"
    assert kb.sent == [*codes, ONE, ONE, F9, codes[9]], t.hx(kb.sent)
    assert got == [*codes, F9, codes[9]], t.hx(got)
    assert not link.errors, link.errors


# ------------------------------------------------------------------ both files on one chip

async def core1_bytes(b):
    """What core 1 has for the host (STATUS2, FIFO_R of core 1)."""
    st = (await b.xfer([0x05, 0, 0, 0, 0]))[1:]
    n = st[3] & 7
    return (await b.xfer([0x23] + [0] * n))[1:] if n else []


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_edge_two_cores(dut):
    """Passes when core 0 as the keyboard and core 1 as the computer, on the same two pins,
    bring every code from the one host FIFO to the other, from the power-up on."""
    b = Bench(dut)
    await b.start()
    link = Link(b, t.KCLK, t.KDAT)
    ChipPins(link)
    await b.xfer([0x01, 0])
    for cmd, path, defines in ((0x10, t.KEYBOARD_FW, {"TOUT_MS": 1}), (0x14, t.COMPUTER_FW, None)):
        with open(path, encoding="utf8") as f:
            words = assemble(f.read(), defines)[0]
        await b.xfer([cmd, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x01, 0x04])
    await b.xfer([0x01, 0x09])  # harts 0 and 2
    feed = [1, 0x60, *t.CODES]
    want, got = [0xFF, FD, 0x60, FE, *t.CODES], []
    end = m.now() + m.ps(25_000)
    while len(got) < len(want):
        assert m.now() < end, f"the host got {t.hx(got)}"
        if feed and ((await b.status())[3] >> 4 & 7) < 4:
            await b.xfer([0x20, feed.pop(0)])
        got += await core1_bytes(b)
        await wait_us(100)
    await wait_us(700)
    got += await core1_bytes(b)
    assert got == want, t.hx(got)
    m.check_open_collector(link)
    link.stop()


# ------------------------------------------------------------------ tests on the chip

def chip_test(name, path, scenario, timeout_ms):
    async def run(dut):
        await t.on_chip(dut, path, scenario, timeout_ms)
    run.__name__ = run.__qualname__ = name
    run.__doc__ = scenario.__doc__
    return cocotb.test(timeout_time=100, timeout_unit="ms")(no_late_at_end(run))


test_amiga_kbd_edge_short_pulses = chip_test("test_amiga_kbd_edge_short_pulses", t.KEYBOARD_FW, k_short_pulses, 2)
test_amiga_kbd_edge_last_moment = chip_test("test_amiga_kbd_edge_last_moment", t.KEYBOARD_FW, k_last_moment, 1)
test_amiga_kbd_edge_long_boot = chip_test("test_amiga_kbd_edge_long_boot", t.KEYBOARD_FW, k_long_boot, 1)
test_amiga_kbd_edge_lost_bits = chip_test("test_amiga_kbd_edge_lost_bits", t.KEYBOARD_FW, k_lost_bits, 1)
test_amiga_kbd_edge_lost_f9 = chip_test("test_amiga_kbd_edge_lost_f9", t.KEYBOARD_FW, k_lost_f9, 1)
test_amiga_kbd_edge_bit_cells = chip_test("test_amiga_kbd_edge_bit_cells", t.COMPUTER_FW, c_bit_cells, 2)
test_amiga_kbd_edge_extra_bits = chip_test("test_amiga_kbd_edge_extra_bits", t.COMPUTER_FW, c_extra_bits, 1)
test_amiga_kbd_edge_slow_host = chip_test("test_amiga_kbd_edge_slow_host", t.COMPUTER_FW, c_slow_host, 1)


# ------------------------------------------------------------------ the scenarios on the models

@cocotb.test(timeout_time=30, timeout_unit="sec")
async def test_amiga_kbd_edge_model(dut):
    """Without the chip. Passes when the frozen models, in the chip's place, pass the scenarios
    that lie inside what the frozen models do (the others go beyond them: the keyboard model
    does not look for a handshake during the last hold, the computer model has no host FIFO and
    counts clocks during its own pulse)."""
    b = await t.no_chip(dut)
    for s in (k_last_moment, k_long_boot, k_lost_bits, k_lost_f9):
        await t.on_models(b, s, t.ModelKeyboardUnit(), 1)
        dut._log.info(f"AMIGA edge model {s.__name__}: pass")
    # the handshake of the model chip: 25 us after the clock, 90 us
    await t.on_models(b, c_bit_cells, t.ModelComputerUnit(hs=(25.0, 90.0, "clock")), 2)
    dut._log.info("AMIGA edge model c_bit_cells: pass")
