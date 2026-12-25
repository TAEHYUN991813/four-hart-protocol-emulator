# SeaTalk 1 talker 펌웨어를 Knauf 기술 참고문 1·2 부로 쓴 모형(seatalk1_model.py)으로 판정하는 cocotb 시험: 문자 형식과 4800 baud 시각, 10 bit idle 대기, 충돌 시 포기·재송신, 명령 오류
# SPDX-License-Identifier: Apache-2.0
"""Tests of the SeaTalk 1 talker of the seatalk1 firmware (blind round 3, pick 3). Run from
a private run directory with COCOTB_TEST_MODULES=test_seatalk1_tx; SEATALK1_FW selects
another firmware file (controls). The listener is judged by test_seatalk1_rx.py.

The judge is seatalk1_model.py, written from Thomas Knauf's SeaTalk Technical Reference,
Rev. 3.23, Parts 1 and 2 (cited there), not from the firmware.

Line P0 is the SeaTalk data line: it floats high (the pull-up); the chip pulls it low for
a 0 and releases it for a 1 (wired OR, Part 1), never drives it high, and reads it back
while it talks. The test's other devices do the same.

Host contract (bytes through the host FIFO of Bench.send and Bench.recv):

  SEND    02 W L D1 .. DL   send the datagram D1..DL: 4800 baud, 11-bit characters (start,
                            8 data bits LSB first, the command bit set on D1 only, stop),
                            starting once the line has been high for at least 10 + W bit
                            times (W = 0..255 extra bit times for a low priority message,
                            Part 1). While talking the chip reads the line back; if a
                            character is garbled by another talker it abandons the remaining
                            characters, waits for the line to be idle again (10 + W bit
                            times) and sends the whole datagram again. Answer A0 R when the
                            datagram went out whole, R the number of collisions before (0..255).
                            Answer E1 and send nothing when L is not 3 + (D2 & 0x0F) or not
                            3..18 (Part 1, composition of messages); the chip reads all L
                            bytes first.
  LISTEN  03 C              the listener, see test_seatalk1_rx.py.
  other first byte          answer E0.

Timing judged here (the source gives 4800 baud and the 10-bit idle rule; the tolerances
are the tests'): every edge inside a character within 3 % of a bit of a bit boundary counted
from its start edge; between the characters of one datagram less than 10 bit times of idle
(otherwise another device may take the line); the first start bit at least 10 + W bit
times after the line was last released, and at most 10 + W + 2 bit times after that or
after the end of the SEND command, whichever is later.
"""
import os
import sys

import cocotb
from cocotb.triggers import FallingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, load, now_clk  # noqa: E402
from test import Bench  # noqa: E402
import seatalk1_model as st  # noqa: E402

FW = os.environ.get("SEATALK1_FW", os.path.join(HERE, "..", "firmware", "seatalk1.pe"))
BUS = 0
OK, E_CMD, E_ARG = 0xA0, 0xE0, 0xE1
EDGE_TOL = 0.03


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def send_cmd(d, w=0):
    return [0x02, w, len(d)] + list(d)


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(BUS, None)
    await load(b, fw(), 1)
    await Timer(1, unit="ms")
    return b


def ms(chars):
    return chars * 11 * st.BIT_PS / 1e9


def last_release(ev, before):
    """Clock of the last rising edge of the line before `before` (0 if none)."""
    t = 0
    for c, v in ev:
        if c >= before:
            break
        if v == 1:
            t = c
    return t


def judge_datagram(chars, d, label):
    """chars (from read_chars) are exactly the datagram d, one start each, inter-character
    idle under 10 bit times."""
    got = [(c[0], c[1]) for c in chars]
    want = [(x, 1 if i == 0 else 0) for i, x in enumerate(d)]
    assert got == want, f"{label}: line carried {[(hex(a), c) for a, c in got]}, expected {[(hex(a), c) for a, c in want]}"
    assert all(c[3] for c in chars), f"{label}: a stop bit is low"
    for a, z in zip(chars, chars[1:]):
        idle = (z[2] - a[2]) / st.BIT_CLK - 11
        assert -0.05 <= idle < st.IDLE_BITS, f"{label}: {idle:.2f} bit times of idle inside the datagram"


async def send(b, d, w=0, collide=None):
    """SEND the datagram; collide = a coroutine function started at the chip's first start
    bit (the other talker). Returns (answer, chars on the line, edge list, clock of the end
    of the command)."""
    e = Edges(b, BUS)
    other = None
    if collide is not None:
        async def at_start():
            await FallingEdge(b.line(BUS))
            return await collide()
        other = cocotb.start_soon(at_start())
    await b.send(send_cmd(d, w))
    t_cmd = now_clk()
    r = await b.recv(2, timeout_ms=ms(3 * len(d) + 40) + 3)
    sent_other = await other if other is not None else None
    chars = st.read_chars(e.ev, e.init)
    return r, chars, e, t_cmd, sent_other


def check_start(ev, first_start, t_cmd, w, label):
    """10 + W bit times of idle before the start bit, and not much more."""
    rel = last_release(ev, first_start)
    idle = (first_start - rel) / st.BIT_CLK
    assert idle >= st.IDLE_BITS + w - EDGE_TOL, f"{label}: started after {idle:.2f} bit times of idle, less than {st.IDLE_BITS + w}"
    late = (first_start - max(rel, t_cmd)) / st.BIT_CLK
    assert late <= st.IDLE_BITS + w + 2, f"{label}: started {late:.2f} bit times after the line was free and the command in"
    return idle


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_tx_datagrams(dut):
    """Datagrams of Part 2 on an idle line: lamp intensity (3 characters), depth (5),
    equipment ID of an ST60 Tridata (8) and a keystroke with its inverted byte (4): the
    command bit on the first character only, 8 data bits LSB first, the stop bit, 4800 baud
    edges, no collision (A0 00)."""
    b = await setup(dut)
    rows = []
    for d in (st.LAMP, st.DEPTH, st.EQUIP, st.KEY):
        r, chars, e, t_cmd, _ = await send(b, d)
        assert r == [OK, 0], (d, r)
        st.read_chars(e.ev, e.init, edge_tol=EDGE_TOL)
        judge_datagram(chars, d, f"{d[0]:02X}")
        rows.append((f"{d[0]:02X}", len(chars), round(check_start(e.ev, chars[0][2], t_cmd, 0, "start"), 1)))
    dut._log.info(f"SeaTalk tx (command, characters, idle bits before): {rows}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_tx_wait_idle(dut):
    """Boundary of the 10-bit idle rule, both sides. Another device sends the speed datagram
    with the line high for 9.5 bit times between its 2nd and 3rd characters (the stop bit and
    8.5 bit times after it); the SEND arrives during its first character. The chip must not
    start in that 9.5-bit idle and must start 10 to 12
    bit times after the other datagram ends (W = 0); with W = 5, 15 to 17."""
    b = await setup(dut)
    rows = []
    for w in (0, 5):
        e = Edges(b, BUS)
        other = cocotb.start_soon(st.talk(b, BUS, st.datagram_chars(st.SPEED), gaps={2: 8.5}, arbitrate=False))
        await Timer(round(st.BIT_PS * 3), unit="ps")
        await b.send(send_cmd(st.LAMP, w))
        t_cmd = now_clk()
        await other
        r = await b.recv(2, timeout_ms=ms(12) + 3)
        assert r == [OK, 0], (w, r)
        chars = st.read_chars(e.ev, e.init, edge_tol=EDGE_TOL)
        assert len(chars) == 7, [hex(c[0]) for c in chars]
        judge_datagram(chars[:4], st.SPEED, "other device")
        judge_datagram(chars[4:], st.LAMP, f"chip W={w}")
        idle = check_start(e.ev, chars[4][2], t_cmd, w, f"W={w}")
        rows.append((w, round(idle, 2)))
    dut._log.info(f"SeaTalk tx idle wait (W, idle bits before the start): {rows}")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_tx_collision(dut):
    """Two talkers start at the same moment (the other device starts at the chip's start
    edge). (a) Query A4 02 00 00 00 against display units 24 02 00 00 00: the chip's data
    bit 7 of the first character is a 1 where the other sends a 0. (b) Trip 21 02 .. against
    speed 20 01 ..: data bit 0. In both the chip sees the garbled bit, abandons the remaining
    characters (the other datagram goes through whole), waits for the idle line and sends its
    datagram again: A0 01. (c) Depth 00 02 .. against speed 20 01 ..: the other device loses
    at data bit 5 and stops; the chip's datagram goes through: A0 00."""
    b = await setup(dut)
    rows = []
    for mine, theirs, collisions in ((st.QUERY, st.UNITS, 1), (st.TRIP, st.SPEED, 1), (st.DEPTH, st.SPEED, 0)):
        async def other(theirs=theirs):
            return await st.talk(b, BUS, st.datagram_chars(theirs))
        r, chars, e, t_cmd, n_other = await send(b, mine, collide=other)
        assert r == [OK, collisions], (hex(mine[0]), r)
        if collisions:
            assert n_other == len(theirs), f"the other device was cut after {n_other} characters"
            judge_datagram(chars[:len(theirs)], theirs, "other device")
            judge_datagram(chars[len(theirs):], mine, "chip, sent again")
            st.read_chars(e.ev, e.init, t_from=chars[len(theirs)][2], edge_tol=EDGE_TOL)
            idle = (chars[len(theirs)][2] - last_release(e.ev, chars[len(theirs)][2])) / st.BIT_CLK
            assert idle >= st.IDLE_BITS - EDGE_TOL, f"sent again after {idle:.2f} bit times of idle"
        else:
            assert n_other == 0, n_other
            judge_datagram(chars, mine, "chip")
        rows.append((f"{mine[0]:02X} vs {theirs[0]:02X}", r))
    dut._log.info(f"SeaTalk tx collisions: {rows}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_tx_errors(dut):
    """E1 and an idle line for: L = 2, L = 19, L not 3 + (attribute & 0x0F) (the lamp
    datagram with attribute 01, and the depth datagram one byte short); E0 for an unknown
    command; then the lamp datagram goes out (the parser kept its place)."""
    b = await setup(dut)
    e = Edges(b, BUS)
    for cmd in (send_cmd([0x30, 0x00]), send_cmd(st.LONGEST + [0x40]),
                send_cmd([0x30, 0x01, 0x08]), send_cmd(st.DEPTH[:4])):
        await b.send(cmd)
        assert await b.recv(1, timeout_ms=2) == [E_ARG], cmd[:5]
    await b.send([0x7F])
    assert await b.recv(1, timeout_ms=2) == [E_CMD]
    assert e.ev == [], f"the line moved during refused commands: {e.ev[:4]}"
    r, chars, _, _, _ = await send(b, st.LAMP)
    assert r == [OK, 0], r
    judge_datagram(chars, st.LAMP, "lamp")
    dut._log.info("SeaTalk tx errors: four E1, one E0, then the lamp datagram")
