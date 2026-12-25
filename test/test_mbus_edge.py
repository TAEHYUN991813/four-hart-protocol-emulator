# M-Bus slave 펌웨어(mbus.pe)의 경계 시험: 가장 긴 telegram, 나머지 Baud, 주소의 끝, 쉼 없는 telegram, 글자마다의 오류, 도중 시작, break, master 의 Baud 오차
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/mbus.pe, with the master model and the checks of the frozen
test_mbus.py (Master.receive: answer time, start, parity and stop bit, no pauses, edges on the
bit grid). "p." is a page of MBDOC48.PDF. MBUS_FW and MBUS_SIDE=model work as there; the
cases that load the chip in their own way, and the choices of this firmware where the source is
open (test_mbus_edge_choices), have no model side. MBUS_EDGE_BAUD runs the 9600 Baud cases at another rate (a quick
look at 96000 Baud with a copy of the firmware that has a line for it; not a result).
"""
import os
import re

import cocotb
from cocotb.triggers import First, Timer
from late_check import no_late_at_end
from mbus_model import (BROADCAST, CHAR_BITS, E5, RSP_UD, RX, SND_UD, TEST_ADDR, Char, Master, long_frame, now,
                        short_frame, until)
from test import Bench  # puts ../tools into sys.path
from test_mbus import FW, SIDE, nke, req, run
from peasm import assemble

FAST = int(os.environ.get("MBUS_EDGE_BAUD", "9600"))
ANSWER_WAIT_BITS = 14   # the shortest gap used after a telegram that must get no answer
BREAK_PS = 50 * 10**9 * 9600 // FAST   # p.56, 6.7.2: break = 50 ms space


def decode(edges, bit):
    """The characters of one answer from the edges of a line that was at mark before them."""
    def level(t):
        return (sum(e <= t for e in edges) + 1) % 2
    chars, s = [], edges[0]
    while s is not None:
        v = [level(s + (i + 0.5) * bit) for i in range(CHAR_BITS)]
        assert v[0] == 0 and sum(v[1:10]) % 2 == 0 and v[10] == 1, f"character {len(chars)}: bits {v}"
        chars.append(sum(x << i for i, x in enumerate(v[1:9])))
        s = next((e for e in edges if e > s + (CHAR_BITS - 0.5) * bit), None)
    return chars


async def answer_starts(m, what):
    """Wait for the start edge of the answer; its time."""
    t = Timer(round(m.limit), unit="ps")
    assert await First(m.b.line(0).value_change, t) is not t, f"{what}: no answer"
    return now()


class Loaded:
    """The chip with the firmware loaded and its harts stopped, only with the host commands of
    docs/architecture.md; go() starts hart 0."""

    async def open(self, dut, baud, addr, ci, data, place=None):
        with open(FW, encoding="utf8") as f:
            text = f.read()
        names = dict(re.findall(r"^\s*\.equ\s+(\w+)\s*,\s*(\w+)", text, re.M))
        place = {**{k: int(names[k], 0) for k in ("MB_ADDR", "MB_CI", "MB_N", "MB_DATA")}, **(place or {})}
        rate = re.search(rf"^; MBUS_BAUD {baud} (.*)$", text, re.M).group(1)
        defines = {**{k: int(v, 0) for k, v in re.findall(r"(\w+)=(\w+)", rate)}, **place}
        self.b = b = Bench(dut)
        await b.start()
        b.drive(RX, 1)
        await b.xfer([0x01, 0])
        await b.load(assemble(text, defines)[0])
        mem = {place["MB_ADDR"]: addr, place["MB_CI"]: ci, place["MB_N"]: len(data)}
        for i, x in enumerate(data):
            a = (place["MB_DATA"] + i) % 256
            assert a not in mem
            mem[a] = x
        for a, x in mem.items():
            if not 0x20 <= a < 0xA0:
                await b.xfer([0x12, a, x])                      # DATA_W
        frame = [mem.get(a, 0) for a in range(0x20, 0xA0)]
        if place["MB_DATA"] < 0xA0:
            await b.xfer([0x40, 0, *frame])                     # FRAME_W, byte 2k is the high byte
        await b.xfer([0x01, 4])
        self.master = Master(b, baud, dut._log)
        return self.master

    async def go(self):
        await self.b.xfer([0x01, 1])


# ---------------------------------------------------------------- cases for the chip and the model
async def gaps(side):
    m = await side.open(FAST, 5, 0x72, [0x2F])
    data = long_frame(RSP_UD, 5, 0x72, [0x2F])
    # a telegram in the bit time after the last stop bit of the answer
    await m.send(nke(5), "SND_NKE to 5")
    s = await answer_starts(m, "SND_NKE to 5")
    m.end = s + CHAR_BITS * m.bit
    await until(m.end)
    assert decode(m.edges[m.seen:], m.bit) == [E5]
    m.seen = len(m.edges)
    await m.ask(req(5), data, "REQ_UD2 straight after the E5h of the answer before")
    # straight after telegrams that no slave or another slave answers
    await m.ask(nke(9) + nke(5), [E5], "SND_NKE to 9 and at once one to 5")
    await m.ask(nke(BROADCAST) + req(5), data, "SND_NKE to 255 and at once REQ_UD2 to 5")
    await m.ask(long_frame(SND_UD, 9, 0x51, [0x0F]) + nke(5), [E5], "SND_UD to 9 and at once SND_NKE to 5")
    # cut off after each character, repeated 12 bit times after the end of the last one
    for n in range(1, 5):
        await m.ignored(nke(5)[:n], f"SND_NKE cut off after {n} characters", bits=12)
    await m.ask(nke(5), [E5], "SND_NKE after the telegrams cut off")


async def addresses_low(side):
    m = await side.open(FAST, 0, 0x72, [])
    for a in (1, 251, 252, BROADCAST):
        await m.ignored(nke(a), f"slave 0, SND_NKE to {a}", bits=ANSWER_WAIT_BITS)
    await m.ask(nke(0), [E5], "slave 0 (unconfigured, p.24), SND_NKE to 0")
    await m.ask(req(TEST_ADDR), long_frame(RSP_UD, 0, 0x72), "slave 0, REQ_UD2 to 254")


async def every_fault(side):
    """p.26: start, parity and stop bit of each of the five characters, and a bit of each one
    inverted together with its parity bit (start character, C, A, check sum, stop character)."""
    m = await side.open(FAST, 5, 0x72, [])
    good = nke(5)
    for k, x in enumerate(good):
        for what, bad in (("start bit a mark after 0.4 of it", Char(x, start=0.4)),
                          ("parity bit inverted", Char(x, flip_parity=True)),
                          ("stop bit a space", Char(x, stop=0)),
                          ("bit 0 inverted", Char(x ^ 0x01)),
                          ("bit 7 inverted", Char(x ^ 0x80))):
            await m.ignored(good[:k] + [bad] + good[k + 1:], f"character {k}: {what}", bits=ANSWER_WAIT_BITS)
    await m.ask(good, [E5], "SND_NKE after the faults")


def ends_in_nke(a, ci=0x51):
    """SND_UD to slave a whose last five characters are a SND_NKE to slave 5: user data 10 40 05,
    check sum 45h, stop character 16h. An FEh comes before them, whose nine ones in a row are the
    longest mark inside a telegram."""
    fill = 0x45 - (SND_UD + a + ci + 0xFE + 0x10 + 0x40 + 0x05) & 0xFF
    frame = long_frame(SND_UD, a, ci, [fill, 0xFE, 0x10, 0x40, 0x05])
    assert frame[-5:] == nke(5)
    return frame


async def long_faults(side):
    """A long frame that ends in the characters of a SND_NKE to this slave gets no answer,
    neither whole (to slave 9) nor with a fault in its frame (to this slave)."""
    m = await side.open(FAST, 5, 0x72, [])
    await m.ignored(ends_in_nke(9), "long frame to 9 that ends in 10 40 05 45 16", bits=ANSWER_WAIT_BITS)
    good = ends_in_nke(5)
    for what, k, x in (("first L field one more", 1, good[1] + 1), ("second L field one less", 2, good[2] - 1),
                       ("second start character 10h", 3, 0x10), ("check sum one more", -2, good[-2] + 1),
                       ("stop character 17h", -1, 0x17)):
        bad = list(good)
        bad[k] = x
        await m.ignored(bad, f"long frame, {what}", bits=ANSWER_WAIT_BITS)
    await m.ignored([0x68, 2, 2, 0x68, SND_UD, 5, SND_UD + 5, 0x16, *nke(5)],
                    "long frame with L = 2 and SND_NKE after it", bits=ANSWER_WAIT_BITS)
    await m.ask(nke(5), [E5], "SND_NKE after the long frames")


async def break_in_answer(side):
    """p.56, 6.7.2: a master that detects a collision sends a break, a space of 50 ms."""
    m = await side.open(FAST, 5, 0x72, [])
    await m.send(nke(5), "SND_NKE to 5")
    await answer_starts(m, "SND_NKE to 5")
    await until(now() + 3.5 * m.bit)
    m.conv.master(0)
    await until(now() + BREAK_PS)
    m.conv.master(1)
    assert decode(m.edges[m.seen:], m.bit) == [E5], "the answer under the break"
    m.seen, m.end = len(m.edges), now()
    await m.idle(what="after the break")
    await m.ask(nke(5), [E5], "SND_NKE after the break")


async def baud_error(side):
    """Own figure, the source gives none (p.21 points to another document): the master's bit is
    4 % short or long. A receiver that reads the stop bit in its middle bears 0.5 / 10.5 = 4.8 %."""
    m = await side.open(FAST, 0xAA, 0x72, [])   # address with many edges
    for k in (0.96, 1.04):
        for telegram, what in ((nke(0xAA), "SND_NKE"), (nke(9) + nke(0xAA), "SND_NKE to 9 and at once one to AAh")):
            bit = m.bit
            m.bit = bit * k
            await m.send(telegram, f"{what}, bits of {k}")
            m.bit = bit
            got = await m.receive(f"{what}, bits of {k}")
            assert got == [E5]
            await m.idle()


async def rate(side, baud):
    m = await side.open(baud, 5, 0x72, [])
    await m.ask(nke(5), [E5], f"SND_NKE at {baud} Baud", last=True)


# ---------------------------------------------------------------- cases for the chip alone
async def longest_answer(dut):
    """L = 255: 252 user data bytes (p.22, Fig. 13) from 0x20 on, over 0xFF to 0x1B."""
    data = [0x00, 0xFF, 0x10, 0x68, 0x16, 0xE5, 0xFE, 0x01] + [(i * 73 + 41) & 0xFF for i in range(244)]
    side = Loaded()
    m = await side.open(dut, FAST, 250, 0x72, data, {"MB_DATA": 0x20, "MB_ADDR": 0x1D, "MB_CI": 0x1E, "MB_N": 0x1F})
    await side.go()
    m.end = now()
    await m.idle(CHAR_BITS)
    await m.ask(req(250), long_frame(RSP_UD, 250, 0x72, data), "REQ_UD2, 252 user data bytes")


async def start_inside(dut):
    """The harts start in the bit time before a SND_NKE to this slave that is user data of a
    telegram to slave 9: no answer to it. The next telegram, 11 bit times after that one, gets its answer."""
    side = Loaded()
    m = await side.open(dut, FAST, 5, 0x72, [])
    foreign = long_frame(SND_UD, 9, 0x51, [0x55, 0xFE, *nke(5), 0xFF])
    m.end = now()
    sent = cocotb.start_soon(m.send(foreign, "SND_UD to 9"))
    await until(now() + (9 * CHAR_BITS - 0.7) * m.bit)
    await side.go()
    await sent
    await m.idle(CHAR_BITS, what="after the telegram in which the harts started")
    await m.ask(nke(5), [E5], "SND_NKE to 5")


async def choices(side):
    m = await side.open(FAST, 5, 0x72, [])
    for c in (0x4B, 0x6B):
        await m.ask(short_frame(c, 5), long_frame(RSP_UD, 5, 0x72), f"REQ_UD2 with FCV 0, C = {c:02X}h")
    for extra in (0x16, 0x00, 0xFF):
        await m.ignored(nke(5) + [extra], f"SND_NKE and a character {extra:02X}h more", bits=ANSWER_WAIT_BITS)
    await m.ask(nke(5), [E5], "SND_NKE after the telegrams with a character more")


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_gaps(dut):
    """No pause between an answer or a telegram to others and the next telegram; telegrams cut
    off after 1 to 4 characters and repeated 12 bit times later."""
    await run(dut, gaps)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_addresses(dut):
    """Slave 0 (unconfigured): silent on 1, 251, 252 and 255, answers 0 and 254 with A = 0."""
    await run(dut, addresses_low)


@cocotb.test(timeout_time=800, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_every_fault(dut):
    """Five faults in each of the five characters of a SND_NKE, 14 bit times apart: no answer."""
    await run(dut, every_fault)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_long_faults(dut):
    """Long frames that end in the characters of a SND_NKE to this slave, one whole and to
    another slave, five with a fault, and one with an L field too small: silent."""
    await run(dut, long_faults)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_break(dut):
    """A break of 50 ms that begins in the answer: the next SND_NKE is answered."""
    await run(dut, break_in_answer)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_baud_error(dut):
    """The master's bits 4 % short and 4 % long, also over two telegrams without a pause."""
    await run(dut, baud_error)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_4800(dut):
    """SND_NKE and E5h at 4800 Baud (Fig. 24), a rate between those of the frozen tests."""
    await run(dut, rate, 4800)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_1200(dut):
    """SND_NKE and E5h at 1200 Baud (Fig. 24), a rate between those of the frozen tests."""
    await run(dut, rate, 1200)


@cocotb.test(timeout_time=500, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_600(dut):
    """SND_NKE and E5h at 600 Baud (Fig. 24), a rate between those of the frozen tests."""
    await run(dut, rate, 600)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_mbus_edge_longest_foreign(dut):
    """A long frame to slave 9 with L = 255 that holds SND_NKE to this slave over and over, and
    at once after it a real one: exactly one answer."""
    async def case(side):
        m = await side.open(FAST, 5, 0x72, [])
        await m.ask(long_frame(SND_UD, 9, 0x51, (nke(5) * 51)[:252]) + nke(5), [E5], "SND_UD to 9, L = 255, and SND_NKE")
    await run(dut, case)


@cocotb.test(timeout_time=600, timeout_unit="ms", skip=SIDE == "model")
@no_late_at_end
async def test_mbus_edge_longest_answer(dut):
    """RSP_UD with 252 user data bytes, L = 255: 261 characters without a pause."""
    await longest_answer(dut)


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=SIDE == "model")
@no_late_at_end
async def test_mbus_edge_start_inside(dut):
    """The harts start inside a telegram to slave 9, right before a SND_NKE in its user data."""
    await start_inside(dut)


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=SIDE == "model")
@no_late_at_end
async def test_mbus_edge_choices(dut):
    """Two choices of this firmware where the source is open. REQ_UD2 with FCV = 0 (p.23: the
    slave ignores the FCB; p.27 and 29: it gets the next telegram; not in Table 1) gets the
    RSP_UD. A character straight after a SND_NKE cancels the answer (p.26 lists the number of
    characters for long and control frames only; the slave model answers here)."""
    await run(dut, choices)
