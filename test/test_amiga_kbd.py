# Amiga 키보드 링크 펌웨어를 키보드 역할과 컴퓨터 역할 양쪽에서 상대 장치 모형과 선 판정으로 시험하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests of the Amiga keyboard link (KCLK, KDAT, handshake, resynchronisation), the chip as
the keyboard and the chip as the computer. The other side and the checks of the wires are in
amiga_kbd_model.py, whose head lists the source (Amiga Hardware Reference Manual, Third
Edition, Appendix G and p. 251) with a page for every value.

What the firmware must provide (chosen here, not in the source)
- Two files: firmware/amiga_kbd_keyboard.pe (the chip is the keyboard) and
  firmware/amiga_kbd_computer.pe (the chip is the computer). AMIGA_KBD_KEYBOARD_FW and
  AMIGA_KBD_COMPUTER_FW select other files (controls). Core 0; hart 1 runs too if the file
  has a label hart1.
- Pins: P0 = KCLK, P1 = KDAT, in both roles. Open-collector: pull low or release, never drive
  high (p. 357).
- Codes on the host FIFOs are the source's 8-bit codes, bit 7 the up/down flag ($35 = B down,
  $B5 = B up, p. 358); the rotation and the active-low levels are done by the chip.
- Keyboard role, host to chip: the first byte is the number n of keys held at power-up, then
  their n codes, then the codes to send. The chip starts at once with the power-up sequence of
  p. 360 (sync by 1 bits, then $FD, the n codes, $FE), whether or not the host has written yet,
  then sends the codes in order, each with its handshake, and does the time-out, the 1 bits,
  $F9 and the retransmission of p. 359 by itself. Nothing is sent to the host.
- Keyboard role, handshake time-out: a line ".equ TOUT_MS, 143", whole milliseconds from the
  last clock (p. 359). The tests override it with 1 or 2 to keep the simulation short;
  test_amiga_kbd_keyboard_real_timeout runs the file's own value.
- Computer role, chip to host: every 8 bits received are one byte, garbage characters of a
  resynchronisation and special codes included, and every one is answered with a handshake.
- As in every module here, the late flag must be clear at the end (test/README.md).

Not tested, because the source calls it optional or it is not on the two wires: Reset Warning
and Hard Reset (p. 361, "You cannot rely on this feature for all Amigas"; the task row does not
name them), the self-test and its $FC (p. 360), the Caps Lock LED (p. 359), the key matrix
(p. 362) and the 10-code type-ahead buffer (p. 251).

Each scenario (k_... for the keyboard, c_... for the computer) is a function that takes the
unit under test, so the same code runs on the chip and, in the test_amiga_kbd_model... tests,
on the model of that side: keyboard model and computer model then talk to each other without
the chip, and planted faults in either model must fail the scenario named for them.

Time: the chip needs about 14 s of CPU time per simulated millisecond (Icarus 11). The two
..._real_... tests simulate 150 ms each; run them on their own.
"""
import os
import re
import sys

import cocotb
from cocotb.triggers import First, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import amiga_kbd_model as m  # noqa: E402
from amiga_kbd_model import ONE, ChipPins, Computer, Hs, Keyboard, KeyboardUnit, Link, wait_us  # noqa: E402
from fw_host import load  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench, start_clock  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
KEYBOARD_FW = os.environ.get("AMIGA_KBD_KEYBOARD_FW", os.path.join(FW_DIR, "amiga_kbd_keyboard.pe"))
COMPUTER_FW = os.environ.get("AMIGA_KBD_COMPUTER_FW", os.path.join(FW_DIR, "amiga_kbd_computer.pe"))
KCLK, KDAT = 0, 1

# B down and up (the examples of p. 358), Caps Lock on and off (p. 359, $62 of p. 362), "~"
# down and up, Return, F10, right Amiga up and the reset warning code (p. 364) as plain data.
# With $FD and $FE no two bit positions carry the same values, so a wrong order cannot pass.
CODES = [0x35, 0xB5, 0x62, 0xE2, 0x00, 0x80, 0x44, 0x59, 0xE7, 0x78]


# ------------------------------------------------------------------ units under test

class ChipUnit:
    """The chip with one of the two firmware files."""
    party = "chip"

    def __init__(self, b, path):
        self.b, self.path = b, path
        self.got = []

    async def start(self, link, timeout_ms):
        with open(self.path, encoding="utf8") as f:
            text = f.read()
        defines = None
        if self.path == KEYBOARD_FW:
            assert re.search(r"^\s*\.equ\s+TOUT_MS\s*,", text, re.M), "no .equ TOUT_MS in the keyboard firmware"
            if timeout_ms != m.TIMEOUT_MS:
                defines = {"TOUT_MS": timeout_ms}
        harts = 3 if "hart1" in assemble(text, defines)[1] else 1
        ChipPins(link)
        await load(self.b, text, harts, defines=defines)
        self.link = link

    async def send(self, data):
        await self.b.send(data)

    async def read(self, n, limit_ms):
        """n bytes from the host FIFO; the SPI link is used only while uo[1] says there is data."""
        dut, end = self.b.dut, m.now() + m.ps(limit_ms * 1000)
        while len(self.got) < n:
            if (int(dut.uo_out.value) >> 1) & 1:
                self.got += await self.b.recv(1)
            else:
                assert m.now() < end, f"the host got {hx(self.got)} and no more, {n} bytes expected"
                await First(dut.uo_out.value_change, Timer(100, unit="us"))
        return self.got

    async def rest(self):
        """Everything the host got, with what is still in the FIFO."""
        while (int(self.b.dut.uo_out.value) >> 1) & 1:
            self.got += await self.b.recv(1)
        return self.got


class ModelKeyboardUnit:
    """The keyboard model in the chip's place."""
    party = "kbd"

    def __init__(self, cls=KeyboardUnit, **kw):
        self.cls, self.kw = cls, kw

    async def start(self, link, timeout_ms):
        self.k = self.cls(link, **{"timeout_ms": timeout_ms, **self.kw})
        link.start(self.k.run())

    async def send(self, data):
        for v in data:
            self.k.host.put_nowait(v)


class ModelComputerUnit:
    """The computer model in the chip's place: handshake 5 us after the eighth bit, 85 us."""
    party = "cpu"

    def __init__(self, cls=Computer, hs=(5.0, m.HS_SOFTWARE, "clock"), **kw):
        self.cls, self.hs, self.kw = cls, hs, kw

    async def start(self, link, timeout_ms):
        self.c = self.cls(link, answer=lambda i: Hs(*self.hs), **self.kw)
        link.start(self.c.run())

    async def read(self, n, limit_ms):
        await until(lambda: len(self.c.codes) >= n, limit_ms, lambda: f"the host got {hx(self.c.codes)}")
        return self.c.codes

    async def rest(self):
        return self.c.codes


# ------------------------------------------------------------------ scenarios, keyboard side

async def until(cond, limit_ms, what):
    end = m.now() + m.ps(limit_ms * 1000)
    while not cond():
        assert m.now() < end, f"nothing more within {limit_ms:.1f} ms: {what()}"
        await wait_us(20)


def hx(codes):
    return [c if c == ONE else f"{c:02X}" for c in codes]


async def k_run(link, unit, timeout_ms, host, expect, **computer):
    """The unit under test is the keyboard, the computer is the model. host: bytes the host
    writes; expect: codes and ONE in the order in which they must appear on the wires."""
    cpu = Computer(link, **computer)
    link.start(cpu.run())
    await unit.start(link, timeout_ms)
    feed = link.start(unit.send(host))
    clocks = sum(len(m.wire_bits(t)) for t in expect)
    # every code, every time-out with its allowance, 5 ms for handshakes held longer
    limit = 0.7 * len(expect) + expect.count(ONE) * (m.time_limit(timeout_ms) + 0.2) + 2 * timeout_ms + 5
    await until(lambda: cpu.nclk >= clocks, limit,
                lambda: f"{cpu.nclk} of {clocks} clocks, the computer has {hx(cpu.codes)}, expected on the wires {hx(expect)}")
    await wait_us(700)  # the last handshake, and time in which nothing more may come
    assert feed.done(), "the chip did not take all bytes of the host"
    m.check_keyboard(link, unit.party, expect, timeout_ms)
    m.check_open_collector(link)
    assert not link.errors, link.errors
    return cpu.codes


async def k_codes(link, unit, timeout_ms):
    codes = [m.INIT_STREAM, m.TERM_STREAM, *CODES]
    got = await k_run(link, unit, timeout_ms, [0, *CODES], [ONE, *codes], have=[1] * 7)
    assert got == [0xFF, *codes], hx(got)


async def k_handshake(link, unit, timeout_ms):
    """Handshakes at the ends of what p. 357 allows. The computer is one bit short at first."""
    after = {
        0: Hs(1.0, 1.0),                               # the 1 of the sync; 1 us, the shortest pulse
        1: Hs(1.0, 1.0),                               # $FD
        2: Hs(2.0, 85.0, "clock"),                     # $FE, last bit low: begins before KDAT is released
        3: Hs(2.0, 85.0, "clock"),                     # $35, last bit high
        4: Hs(3.01, 1.0), 5: Hs(7.03, 1.0), 6: Hs(33.37, 1.0), 7: Hs(100.13, 1.0),
        8: Hs(30.0, timeout_ms * 1000 + 1000.0),       # held longer than the time-out
        9: Hs(515.71, 1.0), 10: Hs(30.0, 85.0),
    }
    codes = [0x35, 0xB5, 0x44, 0xC4, 0x59, 0xD9, 0x01, 0x81]
    exp = [m.INIT_STREAM, m.TERM_STREAM, *codes]
    got = await k_run(link, unit, timeout_ms, [0, *codes], [ONE, *exp], have=[1] * 7, answer=lambda i: after[i])
    assert got == [0xFF, *exp], hx(got)


async def k_late(link, unit, timeout_ms):
    """A handshake 0.1 ms before the end of the time-out is still in time (p. 359)."""
    late = Hs(timeout_ms * 1000 - 100.0, m.HS_SOFTWARE, "clock")
    codes = [0x44, 0xC4, 0x35]
    exp = [m.INIT_STREAM, m.TERM_STREAM, *codes]
    got = await k_run(link, unit, timeout_ms, [0, *codes], [ONE, *exp], have=[1] * 7,
                      answer=lambda i: late if i in (3, 4) else Hs())
    assert got == [0xFF, *exp], hx(got)


async def k_resync(link, unit, timeout_ms):
    """The computer misses clocks 2 and 5 of $35: two 1 bits, $F9, $35 again (p. 359)."""
    first = 1 + 8 * 3  # clocks before the $35
    exp = [ONE, m.INIT_STREAM, m.TERM_STREAM, 0x59, 0x35, ONE, ONE, m.LOST_SYNC, 0x35, 0xB5]
    got = await k_run(link, unit, timeout_ms, [0, 0x59, 0x35, 0xB5], exp, have=[1] * 7,
                      noise=(first + 2, first + 5))
    garbage = m.code_of([b for i, b in enumerate(m.wire_bits(0x35)) if i not in (2, 5)] + [1, 1])
    assert garbage & 0x80, "p. 359: the garbage character appears as a key release"
    assert got == [0xFF, m.INIT_STREAM, m.TERM_STREAM, 0x59, garbage, m.LOST_SYNC, 0x35, 0xB5], hx(got)


async def k_power_up(link, unit, timeout_ms):
    """Both sides start together: eight 1 bits (p. 360: no more than eight clocks), no $F9, then
    $FD, left Shift and Ctrl held, $FE, and a code the host wrote long before."""
    codes = [m.INIT_STREAM, 0x60, 0x63, m.TERM_STREAM, 0x35]
    got = await k_run(link, unit, timeout_ms, [2, 0x60, 0x63, 0x35], [ONE] * 8 + codes)
    assert got == [0xFF, *codes], hx(got)


async def k_timeout(link, unit, timeout_ms):
    """One lost clock: one time-out, one 1 bit."""
    exp = [ONE, m.INIT_STREAM, m.TERM_STREAM, 0x35, ONE, m.LOST_SYNC, 0x35]
    got = await k_run(link, unit, timeout_ms, [0, 0x35], exp, have=[1] * 7, noise=(1 + 8 * 2 + 4,))
    assert got[-2:] == [m.LOST_SYNC, 0x35], hx(got)


# ------------------------------------------------------------------ scenarios, computer side

async def c_run(link, unit, kb, script, expect_out, expect_sent, limit_ms):
    """The unit under test is the computer, the keyboard is the model. script: what the
    keyboard does; expect_out: bytes for the host; expect_sent: what the keyboard had to send."""
    await unit.start(link, kb.timeout_ms)
    await wait_us(50)
    link.start(script)
    got = await unit.read(len(expect_out), limit_ms)
    assert got[:len(expect_out)] == expect_out, f"the host got {hx(got)}, expected {hx(expect_out)}"
    await wait_us(700)  # the last handshake, and time in which nothing more may come
    got = await unit.rest()
    assert len(got) == len(expect_out), f"more bytes than expected: {hx(got)}"
    assert kb.sent == expect_sent, f"the keyboard had to send {hx(kb.sent)}, expected {hx(expect_sent)}"
    m.check_computer(link, unit.party)
    m.check_open_collector(link)
    assert not link.errors, link.errors


async def c_codes(link, unit, timeout_ms):
    kb = Keyboard(link, timeout_ms)

    async def script():
        for c in CODES:
            await kb.transmit(c)
    await c_run(link, unit, kb, script(), CODES, CODES, 0.8 * len(CODES) + timeout_ms)


async def c_timing(link, unit, timeout_ms):
    """Every part of the bit cell 10 % short or long ("about" 20 us, p. 358), and the next code
    1 us after the end of the handshake (p. 357: it may start once both lines are high)."""
    kb = Keyboard(link, timeout_ms, gap_us=1.0)
    codes = [0x35, 0xD9] * 4

    async def script():
        for kb.setup, kb.low, kb.hold in ((18, 18, 18), (22, 22, 22), (18, 22, 18), (22, 18, 22)):
            for c in codes[:2]:
                await kb.transmit(c)
    await c_run(link, unit, kb, script(), codes, codes, 0.8 * len(codes) + timeout_ms)


async def c_resync(link, unit, timeout_ms):
    """Clocks 2 and 5 of $35 are lost: the chip is two bits short and gets two 1 bits, each a
    time-out later, then $F9 and $35 again (p. 359)."""
    kb = Keyboard(link, timeout_ms, noise=(8 + 2, 8 + 5))

    async def script():
        for c in (0x59, 0x35, 0xB5):
            await kb.transmit(c)
    garbage = m.code_of([b for i, b in enumerate(m.wire_bits(0x35)) if i not in (2, 5)] + [1, 1])
    await c_run(link, unit, kb, script(), [0x59, garbage, m.LOST_SYNC, 0x35, 0xB5],
                [0x59, 0x35, ONE, ONE, m.LOST_SYNC, 0x35, 0xB5], 3 * m.time_limit(timeout_ms) + 6)


async def c_power_up(link, unit, timeout_ms):
    """p. 360, both cases: <1> both start together: eight 1 bits, $FF, $FD, $FE. Then the
    keyboard is unplugged after 5 bits of $B5 and <2> plugged into the running computer: three
    1 bits end a garbage character, then $FD, a held key, $FE and a code."""
    kb = Keyboard(link, timeout_ms)

    async def script():
        await kb.power_up()
        await kb.send_bits(m.wire_bits(0xB5)[:5])
        await wait_us(500)
        await kb.power_up([0x60])
        await kb.transmit(0x35)
    garbage = m.code_of(m.wire_bits(0xB5)[:5] + [1, 1, 1])
    assert garbage & 0x80, "p. 360: the garbage is a key release"
    await c_run(link, unit, kb, script(),
                [0xFF, m.INIT_STREAM, m.TERM_STREAM, garbage, m.INIT_STREAM, 0x60, m.TERM_STREAM, 0x35],
                [ONE] * 8 + [m.INIT_STREAM, m.TERM_STREAM] + [ONE] * 3 + [m.INIT_STREAM, 0x60, m.TERM_STREAM, 0x35],
                12 * m.time_limit(timeout_ms) + 10)


async def c_timeout(link, unit, timeout_ms):
    """One lost clock: the chip keeps its 7 bits over the whole time-out."""
    kb = Keyboard(link, timeout_ms, noise=(4,))
    garbage = m.code_of([b for i, b in enumerate(m.wire_bits(0x35)) if i != 4] + [1])
    await c_run(link, unit, kb, kb.transmit(0x35), [garbage, m.LOST_SYNC, 0x35],
                [0x35, ONE, m.LOST_SYNC, 0x35], m.time_limit(timeout_ms) + 5)


# ------------------------------------------------------------------ the chip

async def on_chip(dut, path, scenario, timeout_ms):
    b = Bench(dut)
    await b.start()
    link = Link(b, KCLK, KDAT)
    await scenario(link, ChipUnit(b, path), timeout_ms)
    link.stop()


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_codes(dut):
    """Passes when the chip puts every code on KDAT in the order 6-5-4-3-2-1-0-7, 1 as low, with
    KDAT set 20 us before a 20 us KCLK pulse and held 20 us after it, and releases KDAT at the end."""
    await on_chip(dut, KEYBOARD_FW, k_codes, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_handshake(dut):
    """Passes when the chip notices a 1 us handshake at any moment after it has released KDAT
    behind its last bit, one of 85 us that begins while the last bit is still on the line, and
    starts the next code only when the computer has let KDAT go high again, however long that takes."""
    await on_chip(dut, KEYBOARD_FW, k_handshake, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_late_handshake(dut):
    """Passes when the chip sends nothing while it waits and still takes a handshake that comes
    0.1 ms before the time-out ends, without going into resync."""
    await on_chip(dut, KEYBOARD_FW, k_late, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_resync(dut):
    """Passes when the chip, without a handshake, clocks out single 1 bits one time-out apart
    until the handshake comes, then sends $F9, the same code again, and goes on with the next."""
    await on_chip(dut, KEYBOARD_FW, k_resync, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_power_up(dut):
    """Passes when the chip after its start sends only 1 bits until the first handshake, then $FD,
    the held keys, $FE and the waiting code, with no $F9."""
    await on_chip(dut, KEYBOARD_FW, k_power_up, 1)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_keyboard_real_timeout(dut):
    """Passes when the chip, with the time-out constant of its own file, waits 143 ms (not less,
    at most 5 % more) after the last clock before the 1 bit of the resync."""
    await on_chip(dut, KEYBOARD_FW, k_timeout, m.TIMEOUT_MS)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_computer_codes(dut):
    """Passes when the chip takes a bit at each KCLK pulse, low as 1, gives the host the code with
    its bits back in place, and pulls KDAT low for at least 85 us after every eighth bit only."""
    await on_chip(dut, COMPUTER_FW, c_codes, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_computer_timing(dut):
    """Passes when the chip follows KCLK itself and not a fixed bit time, and is ready for the next
    code as soon as its handshake is over."""
    await on_chip(dut, COMPUTER_FW, c_timing, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_computer_resync(dut):
    """Passes when the chip gives no handshake for an incomplete character, keeps its bits, ends
    the character with the keyboard's 1 bits, and then receives $F9 and the repeated code."""
    await on_chip(dut, COMPUTER_FW, c_resync, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_computer_power_up(dut):
    """Passes when the chip handshakes the eighth clock it sees, whether these are eight 1 bits or
    the rest of a broken-off character, and then receives $FD, the held key, $FE and a code."""
    await on_chip(dut, COMPUTER_FW, c_power_up, 1)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_amiga_kbd_computer_real_timeout(dut):
    """Passes when the chip still holds the 7 bits of an incomplete character after the keyboard's
    real time-out of 143 ms and ends the character with the 1 bit that comes then."""
    await on_chip(dut, COMPUTER_FW, c_timeout, m.TIMEOUT_MS)


# ------------------------------------------------------------------ the models without the chip

K_SCENARIOS = (k_codes, k_handshake, k_late, k_resync, k_power_up, k_timeout)
C_SCENARIOS = (c_codes, c_timing, c_resync, c_power_up, c_timeout)


async def no_chip(dut):
    """The chip stays in reset with all pins released and its clock stopped."""
    b = Bench(dut)
    dut.ena.value, dut.ui_in.value, dut.rst_n.value = 1, b.ui, 0
    dut.ext_oe.value = dut.ext_out.value = 0
    clock = start_clock(dut)
    await Timer(200, unit="ns")
    clock.cancel()
    assert int(dut.uio_oe.value) == 0
    return b


async def on_models(b, scenario, unit, timeout_ms):
    link = Link(b, KCLK, KDAT)
    try:
        await wait_us(100)
        await scenario(link, unit, timeout_ms)
    finally:
        link.stop()


@cocotb.test(timeout_time=30, timeout_unit="sec")
async def test_amiga_kbd_model_examples(dut):
    """Without the chip. Passes when the keyboard model puts the two printed examples of p. 358
    on the wires bit for bit, and the code set tells all eight bit positions apart."""
    assert "".join(map(str, m.wire_bits(0x35))) == "01101010"  # p. 358: B down
    assert "".join(map(str, m.wire_bits(0xB5))) == "01101011"  # p. 358: B up
    seen = {tuple((c >> i) & 1 for c in [*CODES, 0xFD, 0xFE]) for i in range(8)}
    assert len(seen) == 8
    b = await no_chip(dut)
    # KDAT at the rising edges of KCLK in the two diagrams of p. 358 (H high, L low)
    for code, levels in ((0x35, "HLLHLHLH"), (0xB5, "HLLHLHLL")):
        link = Link(b, KCLK, KDAT)
        kb = Keyboard(link)
        got = []

        async def look():
            while True:
                await m.RisingEdge(link.wire("KCLK"))
                got.append("H" if link.level("KDAT") else "L")
        link.start(look())
        t0 = m.now()
        await kb.send_bits(m.wire_bits(code))
        assert "".join(got) == levels, (hex(code), got)
        assert m.us_of(m.now() - t0) < 8 * 60 + 51  # p. 358: about 60 us per bit
        link.stop()
        await wait_us(100)


@cocotb.test(timeout_time=60, timeout_unit="sec")
async def test_amiga_kbd_model_pair(dut):
    """Without the chip. Passes when the keyboard model and the computer model, each in the chip's
    place, pass every scenario, with the shortened time-outs and with 143 ms."""
    b = await no_chip(dut)
    for t in (1, 2, m.TIMEOUT_MS):
        for s in K_SCENARIOS:
            await on_models(b, s, ModelKeyboardUnit(), t)
            dut._log.info(f"AMIGA model pair {s.__name__} time-out {t} ms: pass")
        for s in C_SCENARIOS:
            await on_models(b, s, ModelComputerUnit(), t)
            dut._log.info(f"AMIGA model pair {s.__name__} time-out {t} ms: pass")


# Planted faults: each class breaks one rule of the source.

class NoLostSync(KeyboardUnit):
    async def transmit(self, code):
        await self.send_code(code)
        while not await self.handshake():
            await self.resync()
            await self.send_code(code)


class NoRepeat(KeyboardUnit):
    async def transmit(self, code):
        await self.send_code(code)
        if not await self.handshake():
            await self.resync()
            await self.transmit(m.LOST_SYNC)


class OneResyncClock(KeyboardUnit):
    async def resync(self):
        if self.sent:
            self.sent.append(ONE)
            await self.send_bits([1])
            await self.handshake()
        else:
            await super().resync()


class ResyncZeros(KeyboardUnit):
    async def resync(self):
        while True:
            await self.send_bits([0 if self.sent else 1])
            if await self.handshake():
                return


class LostSyncAtPowerUp(KeyboardUnit):
    async def resync(self):
        first = not self.sent
        await super().resync()
        if first:
            await self.transmit(m.LOST_SYNC)


class NoStream(KeyboardUnit):
    async def transmit(self, code):
        if code not in (m.INIT_STREAM, m.TERM_STREAM):
            await super().transmit(code)


class SkipsHandshake(KeyboardUnit):
    async def handshake(self):
        await wait_us(150)
        return True


class IgnoresLongPulse(KeyboardUnit):
    """Goes on at the falling edge of the handshake, without waiting for KDAT high."""

    async def handshake(self):
        await Timer(1, unit="ns")
        if self.link.level("KDAT"):
            timer = Timer(m.ps(self.timeout_ms * 1000), unit="ps")
            return await First(m.FallingEdge(self.link.wire("KDAT")), timer) is not timer
        return True

    async def send_bits(self, bits):
        await wait_us(self.gap_us)
        for b in bits:
            await self.clock_bit(b)
        self.link.pull(self.party, "KDAT", False)


class SlowLatch(KeyboardUnit):
    """Looks at KDAT every 5 us."""

    async def handshake(self):
        while m.now() < self.last_clock + m.ps(self.timeout_ms * 1000):
            await wait_us(5)
            if not self.link.level("KDAT"):
                await self.link.both_high()
                return True
        return False


class EdgeOnly(KeyboardUnit):
    """Wants a falling edge of KDAT after its own release."""

    async def handshake(self):
        left = self.last_clock + m.ps(self.timeout_ms * 1000) - m.now()
        timer = Timer(max(1, left), unit="ps")
        await Timer(1, unit="ns")
        if await First(m.FallingEdge(self.link.wire("KDAT")), timer) is timer:
            return False
        await self.link.both_high()
        return True


class WrongOrder(KeyboardUnit):
    def __init__(self, link, **kw):
        super().__init__(link, **kw)
        self.order = (7, 6, 5, 4, 3, 2, 1, 0)


class ActiveHigh(KeyboardUnit):
    async def clock_bit(self, bit):
        await super().clock_bit(1 - bit)


class ComputerForgets(Computer):
    """Clears an incomplete character after 10 ms without a clock."""

    async def run(self):
        self.link.start(super().run())
        while True:
            n = self.nclk
            await wait_us(10000)
            if n == self.nclk:
                self.bits = []


class ComputerSevenBits(Computer):
    async def run(self):
        while True:
            await m.RisingEdge(self.link.wire("KCLK"))
            self.bits.append(0 if self.link.level("KDAT") else 1)
            if len(self.bits) == 7:
                self.link.start(self.pulse(m.now(), self.answer(0)))
            if len(self.bits) == 8:
                self.codes.append(m.code_of(self.bits))
                self.bits = []


class ComputerFixedBitTime(Computer):
    """Samples every 60 us after the first clock of a character instead of following KCLK."""

    async def run(self):
        while True:
            await m.RisingEdge(self.link.wire("KCLK"))
            for i in range(8):
                self.bits.append(0 if self.link.level("KDAT") else 1)
                if i < 7:
                    await wait_us(60)
            self.codes.append(m.code_of(self.bits))
            self.bits = []
            await self.pulse(m.now(), self.answer(0))


class ComputerHoldsClock(Computer):
    """Pulls KCLK low for 5 us while the keyboard pulls it too."""

    async def run(self):
        self.link.start(super().run())
        while True:
            await m.FallingEdge(self.link.wire("KCLK"))
            await wait_us(5)
            self.link.pull(self.party, "KCLK", True)
            await wait_us(5)
            self.link.pull(self.party, "KCLK", False)


class ComputerTwice(Computer):
    """Gives the host the last character of the run a second time."""

    async def run(self):
        self.link.start(super().run())
        await until(lambda: len(self.codes) == len(CODES), 1000, lambda: "")
        await wait_us(300)
        self.codes.append(self.codes[-1])


class ComputerLsbFirst(Computer):
    async def run(self):
        self.link.start(super().run())
        done = 0
        while True:
            await wait_us(5)
            while done < len(self.codes):
                self.codes[done] = int(f"{self.codes[done]:08b}"[::-1], 2)
                done += 1


class ComputerSlowAgain(Computer):
    """Deaf for 60 us after its handshake."""

    async def pulse(self, rise, hs):
        await super().pulse(rise, hs)
        n = self.nclk
        self.noise |= {n}
        await wait_us(60)
        if self.nclk == n:
            self.noise -= {n}


def kbd(cls=KeyboardUnit, **kw):
    return ModelKeyboardUnit(cls, **kw)


def cpu(cls=Computer, hs=(5.0, m.HS_SOFTWARE, "clock"), **kw):
    return ModelComputerUnit(cls, hs, **kw)


# (what is broken, unit, scenario, time-out in ms, text the failure must contain)
FAULTS = [
    ("bit order 7 to 0", lambda: kbd(WrongOrder), k_codes, 2, ""),
    ("1 sent as high", lambda: kbd(ActiveHigh), k_codes, 2, ""),
    ("KCLK low for 30 us", lambda: kbd(low=30.0), k_codes, 2, "KCLK low"),
    ("KDAT changed 5 us after the clock", lambda: kbd(hold=5.0, setup=35.0), k_codes, 2, "about 20 us"),
    ("KDAT set 5 us before the clock", lambda: kbd(setup=5.0), k_codes, 2, "about 20 us"),
    ("no $FD and $FE", lambda: kbd(NoStream), k_power_up, 1, ""),
    ("$F9 after the power-up sync", lambda: kbd(LostSyncAtPowerUp), k_power_up, 1, ""),
    ("does not wait for the handshake", lambda: kbd(SkipsHandshake), k_late, 2, "without a handshake"),
    ("does not wait for KDAT high", lambda: kbd(IgnoresLongPulse), k_handshake, 2, ""),
    ("misses pulses of 1 us", lambda: kbd(SlowLatch), k_handshake, 2, ""),
    ("misses a pulse that began early", lambda: kbd(EdgeOnly), k_handshake, 2, ""),
    ("time-out 1.8 ms for 2 ms", lambda: kbd(timeout_ms=1.8), k_late, 2, ""),
    ("time-out 1.8 ms for 2 ms", lambda: kbd(timeout_ms=1.8), k_resync, 2, "before 2 ms"),
    ("time-out 140 ms", lambda: kbd(timeout_ms=140), k_timeout, 143, "before 143 ms"),
    ("time-out 155 ms", lambda: kbd(timeout_ms=155), k_timeout, 143, "only 15"),
    ("no $F9", lambda: kbd(NoLostSync), k_resync, 2, ""),
    ("code not sent again", lambda: kbd(NoRepeat), k_resync, 2, ""),
    ("only one resync clock", lambda: kbd(OneResyncClock), k_resync, 2, ""),
    ("resync with 0 bits", lambda: kbd(ResyncZeros), k_resync, 2, ""),
    ("bits in the wrong place", lambda: cpu(ComputerLsbFirst), c_codes, 2, "the host got"),
    ("handshake of 50 us", lambda: cpu(hs=(5.0, 50.0, "clock")), c_codes, 2, "under 85 us"),
    ("handshake of 84.9 us", lambda: cpu(hs=(5.0, 84.9, "clock")), c_codes, 2, "under 85 us"),
    ("handshake after seven bits", lambda: cpu(ComputerSevenBits), c_codes, 2, ""),
    ("no handshake in time", lambda: cpu(hs=(2500.0, 85.0, "clock")), c_codes, 2, ""),
    ("KCLK pulled by the computer", lambda: cpu(ComputerHoldsClock), c_codes, 2, "the computer pulls KCLK"),
    ("a character given twice", lambda: cpu(ComputerTwice), c_codes, 2, "more bytes than expected"),
    ("fixed bit time of 60 us", lambda: cpu(ComputerFixedBitTime), c_timing, 2, ""),
    ("deaf after the handshake", lambda: cpu(ComputerSlowAgain), c_timing, 2, ""),
    ("fixed bit time of 60 us", lambda: cpu(ComputerFixedBitTime), c_resync, 2, ""),
    ("incomplete character dropped after 10 ms", lambda: cpu(ComputerForgets), c_timeout, 143, ""),
    ("incomplete character dropped after 10 ms", lambda: cpu(ComputerForgets), c_power_up, 143, ""),
]


@cocotb.test(timeout_time=60, timeout_unit="sec")
async def test_amiga_kbd_model_faults(dut):
    """Without the chip. Passes when every planted fault of a model makes the scenario named for
    it fail, so a chip with that fault does not pass the test that runs the scenario."""
    b = await no_chip(dut)
    missed = []
    for what, unit, scenario, t, text in FAULTS:
        try:
            await on_models(b, scenario, unit(), t)
        except AssertionError as e:
            said = str(e).splitlines()[0]
            dut._log.info(f"AMIGA fault '{what}' in {scenario.__name__}: {said[:230]}")
            if text not in said:
                missed.append((what, scenario.__name__, said))
        else:
            missed.append((what, scenario.__name__, "passed"))
    assert not missed, missed
