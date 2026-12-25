# SeaTalk 1 listener 펌웨어를 Knauf 기술 참고문 1·2 부로 쓴 송신 모형으로 판정하는 cocotb 시험: datagram 보고, 짧게 끊긴 datagram 취소, command 없는 문자 무시, 보율 차이
# SPDX-License-Identifier: Apache-2.0
"""Tests of the SeaTalk 1 listener of the seatalk1 firmware (blind round 3, pick 3). Run
from a private run directory with COCOTB_TEST_MODULES=test_seatalk1_rx; SEATALK1_FW selects
another firmware file. The line and SEND are described in test_seatalk1_tx.py; the
characters here are sent by seatalk1_model.talk from Thomas Knauf's SeaTalk Technical
Reference, Rev. 3.23, Parts 1 and 2.

Host contract of the listener:

  LISTEN  03 C          the chip listens on P0 (it does not drive the line) and sends one
                        report for every datagram that arrives whole; after C reports
                        (C = 1..255) it answers A0 and takes the next command.
  report  A1 L D1 .. DL a datagram: the character with the command bit, then the characters
                        up to the length its attribute gives (3 + (D2 & 0x0F)). A datagram
                        cut short by the next character with the command bit is cancelled
                        and not reported (Part 1: "messages which are shorter than expected
                        are invalid and have to be cancelled totally"); characters without
                        the command bit outside a datagram are ignored.

The sender runs at 4800 baud; test_seatalk1_rx_rate at 2 % slower and faster (the
tolerance is the tests' choice, not the source's).
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, load  # noqa: E402
from test import Bench  # noqa: E402
import seatalk1_model as st  # noqa: E402

FW = os.environ.get("SEATALK1_FW", os.path.join(HERE, "..", "firmware", "seatalk1.pe"))
BUS = 0
OK, REP = 0xA0, 0xA1
GAP = 12          # idle bit times between the test's datagrams


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(BUS, None)
    await load(b, fw(), 1)
    await Timer(1, unit="ms")
    return b, Host(b)


async def listen(h, count):
    h.out += [0x03, count]
    await h.wait_sent(2000)
    await Timer(round(st.BIT_PS * 2), unit="ps")


async def reports(h, count, timeout_us=40000):
    out, pos = [], 0
    for _ in range(count):
        await h.wait_got(pos + 2, timeout_us)
        s, n = h.got[pos:pos + 2]
        await h.wait_got(pos + 2 + n, timeout_us)
        out.append((s, h.got[pos + 2:pos + 2 + n]))
        pos += 2 + n
    await h.wait_got(pos + 1, timeout_us)
    assert h.got[pos] == OK, f"after {count} reports: {h.got[pos:]}"
    del h.got[:pos + 1]
    return out


def stream(*parts):
    """Characters of several datagrams and stray characters, with GAP idle bits before each
    datagram after the first. Returns (chars, gaps)."""
    chars, gaps = [], {}
    for part in parts:
        if chars:
            gaps[len(chars)] = GAP
        chars += part
    return chars, gaps


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_rx_datagrams(dut):
    """Depth (5 characters), keystroke with its inverted byte (4), lamp intensity (3) and a
    datagram of the longest length the attribute allows (18), each sent whole with no idle
    between its characters: four reports in order."""
    b, h = await setup(dut)
    ds = [st.DEPTH, st.KEY, st.LAMP, st.LONGEST]
    chars, gaps = stream(*[st.datagram_chars(d) for d in ds])
    await listen(h, len(ds))
    await st.talk(b, BUS, chars, gaps=gaps, arbitrate=False)
    got = await reports(h, len(ds))
    assert got == [(REP, d) for d in ds], got
    await h.stop()
    dut._log.info(f"SeaTalk rx: {[bytes(d).hex() for _, d in got]}")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_rx_cancel(dut):
    """Part 1, collision management: the depth datagram cut after 3 of its 5 characters (its
    talker gave up), then after 1 bit time the speed datagram whole: only the speed is
    reported. A character without the command bit on an idle line, then the lamp datagram:
    the lamp is reported. The first character of the display units datagram alone, then
    after 10 bit times the whole datagram (a talker that sends again): reported once."""
    b, h = await setup(dut)
    dc = st.datagram_chars
    chars, gaps = stream(dc(st.DEPTH)[:3], dc(st.SPEED), [(0x55, False)], dc(st.LAMP),
                         dc(st.UNITS)[:1], dc(st.UNITS))
    gaps[3] = 1
    gaps[len(chars) - 5] = 10
    await listen(h, 3)
    await st.talk(b, BUS, chars, gaps=gaps, arbitrate=False)
    got = await reports(h, 3)
    assert got == [(REP, st.SPEED), (REP, st.LAMP), (REP, st.UNITS)], got
    await h.stop()
    dut._log.info(f"SeaTalk rx cancel: {[bytes(d).hex() for _, d in got]}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_seatalk1_rx_rate(dut):
    """The sender 2 % slower and 2 % faster than 4800 baud (the tests' tolerance): the lamp
    and keystroke datagrams are reported each time."""
    b, h = await setup(dut)
    rows = []
    for rate in (1.02, 0.98):
        chars, gaps = stream(st.datagram_chars(st.LAMP), st.datagram_chars(st.KEY))
        await listen(h, 2)
        await st.talk(b, BUS, chars, gaps=gaps, rate=rate, arbitrate=False)
        got = await reports(h, 2)
        assert got == [(REP, st.LAMP), (REP, st.KEY)], (rate, got)
        rows.append(rate)
    await h.stop()
    dut._log.info(f"SeaTalk rx at baud rate factors {rows}")
