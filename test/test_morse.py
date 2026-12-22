# 국제 Morse 부호 송신/수신 펌웨어(morse.pe)를 ITU-R M.1677-1 로 쓴 부호 모델로 판정하는 cocotb 시험: 단위 시간의 정수배 key 길이, 흔들린 입력의 해독, loopback
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/morse.pe (docs/morse.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_morse; MORSE_FW selects another firmware file (controls).

The model is written from Recommendation ITU-R M.1677-1 (10/2009), not from the
firmware: 1.1.1 letters, 1.1.2 figures; 2.1 a dash is three dots; 2.2 one dot between
the signals of a letter; 2.3 three dots between letters; 2.4 seven dots between words.
The key line is decoded from its edges with those lengths exactly (in clocks), and the
receiver is fed by a model sender whose every mark and space is stretched or shrunk at
random by up to 25 %.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("MORSE_FW", os.path.join(HERE, "..", "firmware", "morse.pe"))
KEY, RXP = 0, 1
CLK_NS = 20

ITU = {"A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.",
       "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.",
       "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-",
       "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..", "1": ".----",
       "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
       "8": "---..", "9": "----.", "0": "-----"}
REV = {v: k for k, v in ITU.items()}


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def runs(text):
    """(level, units) of the key for text: ITU-R M.1677-1 section 2."""
    out = []
    words = text.split(" ")
    for wi, w in enumerate(words):
        for li, ch in enumerate(w):
            for si, sig in enumerate(ITU[ch]):
                out.append((1, 3 if sig == "-" else 1))
                if si < len(ITU[ch]) - 1:
                    out.append((0, 1))
            if li < len(w) - 1:
                out.append((0, 3))
        if wi < len(words) - 1:
            out.append((0, 7))
    return out


def decode_key(ev, unit_clk):
    """Text from the key edges, every length an exact number of units."""
    marks = []
    for (c0, v0), (c1, _) in zip(ev, ev[1:]):
        d = c1 - c0
        assert d % unit_clk == 0, f"length {d} clocks is not a whole number of units"
        marks.append((v0, d // unit_clk))
    text, letter = "", ""
    for lv, u in marks:
        if lv == 1:
            assert u in (1, 3), u
            letter += "-" if u == 3 else "."
        else:
            assert u in (1, 3, 7), u
            if u >= 3:
                text += REV[letter]
                letter = ""
            if u == 7:
                text += " "
    if letter:
        text += REV[letter]
    return text, marks


async def start(dut, unit, k, harts, defines=None):
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    await load(b, fw(), harts, defines=defines, data={0x00: unit >> 8, 0x01: unit & 0xFF, 0x02: k})
    await ClockCycles(dut.clk, 100)
    return b


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_morse_send(dut):
    """Hart 0 alone: 'paris PARIS 0123456789 sos' (lower case taken as upper, '#' ignored)
    at UNIT 2000 ticks, K 1, then 'TEST 73' at UNIT 1000, K 3: every mark and space an exact
    number of units (dot 1, dash 3, inside 1, letters 3, words 7) and the text decoded by
    the ITU model; late flag 0."""
    rows = []
    for unit, k, sent, want in ((2000, 1, "paris PARIS 0123#456789 sos", "PARIS PARIS 0123456789 SOS"),
                                (1000, 3, "TEST 73", "TEST 73")):
        b = await start(dut, unit, k, 1)
        key = Edges(b, KEY)
        host = Host(b)
        host.out += list(sent.encode())
        await host.wait_sent(timeout_us=50_000)
        n_units = sum(u for _, u in runs(want)) + 10
        await Timer(n_units * unit * k * 40, unit="ns")
        await host.stop()
        unit_clk = unit * k * 2
        ev = key.ev
        first = next(i for i, (c, v) in enumerate(ev) if v == 1)   # the first mark (ev: changes only)
        text, marks = decode_key(ev[first:], unit_clk)
        assert text == want, (text, want)
        assert marks == runs(want), "lengths differ from ITU-R M.1677-1"
        assert (await late(b))[0] == 0
        rows.append((unit, k, unit_clk, want, len(marks)))
    dut._log.info(f"Morse send (UNIT ticks, K, unit clocks, text, runs): {rows}")


async def key_sender(b, text, unit_ns, rng, jitter):
    """Drive the receive pin with text, each run stretched by up to +-jitter."""
    for lv, u in runs(text):
        b.drive(RXP, lv)
        await Timer(round(u * unit_ns * (1 + rng.uniform(-jitter, jitter))), unit="ns")
    b.drive(RXP, 0)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_morse_receive(dut):
    """Hart 1 fed by the model sender at UNIT 2000 ticks (80 us), every run off by up to 25 %
    at random (hart 0 runs too: it writes the code table, then waits for host bytes): the
    text back with a space after each word (also after the last, when the line stays low
    for 5 units); a 6-signal sign that is not a letter or figure (full stop .-.-.-) gives
    '?'."""
    b = await start(dut, 2000, 1, 3)
    host = Host(b)
    rng = random.Random(1677)
    text = "CQ CQ DE PE1ASIC K 5NN 73 THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG"
    await key_sender(b, text, 80_000, rng, 0.25)
    await Timer(8 * 80, unit="us")
    # the full stop: 6 signals with no letter
    b.drive(RXP, 0)
    for i, sig in enumerate(".-.-.-"):
        b.drive(RXP, 1)
        await Timer((3 if sig == "-" else 1) * 80, unit="us")
        b.drive(RXP, 0)
        await Timer(80, unit="us")
    await Timer(8 * 80, unit="us")
    await host.stop()
    got = bytes(host.got).decode()
    assert got == text + " ? ", repr(got)
    dut._log.info(f"Morse receive at +-25 % timing: {got!r}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_morse_loopback(dut):
    """Both harts, assembled with RXP = 0: hart 1 decodes hart 0's own key line."""
    b = Bench(dut)
    await b.start()
    await load(b, fw(), 3, defines={"RXP": 0}, data={0x00: 0x07, 0x01: 0xD0, 0x02: 1})
    host = Host(b)
    text = "SOS 0189 HELLO"
    host.out += list(text.encode())
    await host.wait_sent(timeout_us=50_000)
    await Timer((sum(u for _, u in runs(text)) + 12) * 2000 * 40, unit="ns")
    await host.stop()
    got = bytes(host.got).decode()
    assert got == text + " ", repr(got)
    dut._log.info(f"Morse loopback: {got!r}")
