# 지어낸 버스 Quadrille(inv_f4)의 칩 시험: 노드 프로그램이 글(spec.md)의 문장 R1 ~ R24 를 지키는지 상대 모형으로 판정함
"""The tests of the node of Quadrille (inv_f4) on the chip.

Pins, in the order in which the text names the wires:  P0 CK, P1 FR, P2 D0, P3 D1, P4 D2, P5 D3.  P6 and P7 are free.

In every test class Partner (partner_inv_f4.py) looks at the levels and at the drivers of all six wires from the start of
the program to the end of the test, and judges every frame, every pause and every report byte: R1 to R10, R15, R17 to
R19 (Counts up to about 5 ms), R22 and R23 are checked in all of them, and that nothing follows the last report. What a
test adds:

  power_on            R1, R17, R18, R20   a command that waits when the node is ready, DATA before the first ZERO
  both_examples       the examples of section 12, byte by byte
  lengths             R5, R6, R7, R10     1 to 32 bytes; answers at both ends of their time windows, Counts 0 to 65535
  no_answer           R11, R15, R16, R17  released data wires, one to four times, for ZERO and both S
  answer_breaks_off   R13, R16, R17       a right Kind and then nothing, another Kind and then nothing
  late_answer         R12, R16, R17       one to nine nibbles late
  other_s_or_kind     R14, R16, R17       a right Check, but the other S or another Kind
  random_frames       R6, R10, R13, R16, R17, R23   20 random DATA commands sent early, each of the 40 bits of an answer
                                          inverted once, no to four bad answers for a command
  count_of_time       R16, R17, R19, R20  more than 4 ms after a ZERO frame, a ZERO frame with four different bad answers
  count_carries       R19                 node frames where both bytes of T change, 256, 512 ... us after a ZERO frame
  report_times        R16, R22            when the bytes of a report are in the queue of the chip
  slow_computer       R8, R19, R24        a command with pauses between its bytes, reports that are taken late, also that of
                                          a give-up
  count_stops         R19, R21            Counts 9 to 65.6 ms after a ZERO frame; only with R21=1, see below

All tests together take less than 40 ms with our own model at the pace of the examples. The run that judges the chip has
no such limit, so a slow program that keeps to the text cannot fail because of it.
R21, and R19 more than about 5 ms after a ZERO frame, need 65.6 ms. Their test, count_stops, exists only if the
environment variable R21 is set:  R21=1 ./run sim test_inv_f4 count_stops
The coordinator runs it once for the program that is handed in, and its result is published beside the others."""
import os
import random

import cocotb
import node
from node import end_node, start_node
from partner_inv_f4 import (US, Partner, broken_off, frame, good, inverted, late, now, other_kind, other_s, silent)
from wires import driven


class Chip:
    """The partner's side of the wires from the reset on; start_node returns the bench when the program has run for 50 us."""

    def __init__(self, dut):
        self.dut, self.bench = dut, None

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    def other(self, pin):
        return driven(self.dut.uio_oe, self.dut.uio_out, pin)

    def drive(self, pin, level):
        self.bench.drive(pin, level)


async def begin(dut, early=False):
    """early: the computer is there as soon as the program runs. start_node lets it wait 50 us, with node.ClockCycles."""
    chip = Chip(dut)
    p = Partner(chip, wake=(dut.uio_oe, dut.uio_out))
    cycles = node.ClockCycles
    if early:
        node.ClockCycles = lambda clk, n: cycles(clk, 1)
    try:
        chip.bench, pc = await start_node(dut)
    finally:
        node.ClockCycles = cycles
    p.begin(pc, now() - (0 if early else 50 * US), chip.bench.xfer)
    return p


async def finish(p):
    await p.quiet()
    await end_node(p.side.bench, p.pc)


@cocotb.test()
async def power_on(dut):
    """The first command is there 10 us after the program has started: it may have to wait until the node is ready, and then
    20 us more. S is 1 in the first DATA command and changes with each further one, and is 1 again after ZERO. Count is
    65535 in every frame until the first ZERO frame has ended, in that one too; its repeat already counts from its end."""
    p = await begin(dut, early=True)
    await p.hold(0, p.expect([1, 0x00]))
    await p.done()
    p.send([2, 0xFF, 0x60], silent())
    p.send([1, 0x31])
    p.send([0], silent())
    p.send([1, 0x80])
    await finish(p)


def bytes_of(line):
    return list(bytes.fromhex(line.replace("|", "")))


@cocotb.test()
async def both_examples(dut):
    """Section 12. The Counts of the second example depend on the times of the node; the partner checks them."""
    p = await begin(dut)
    p.send(bytes_of("00"), good(0x001E))
    await p.done()
    await p.rest(1000 - (now() - p.pc.out.at[0]) / US)
    p.send(bytes_of("03 12 34 56"), silent(), good(0x045D))
    await finish(p)
    zero, ack, first, nothing, repeat, ack2 = [f.data for f in p.frames]
    assert zero == bytes_of("60 | FF FF | E2 89"), f"example 1, node frame: {zero}"
    assert p.frames[0].nibbles == [0, 6, 15, 15, 15, 15, 2, 14, 9, 8], f"example 1, nibbles: {p.frames[0].nibbles}"
    assert ack == bytes_of("50 | 1E 00 | 71 15"), f"example 1, answer frame: {ack}"
    for what, data in (("node frame", first), ("repeat 1", repeat)):
        count = data[1] | data[2] << 8
        assert data == frame(0x31, count, bytes_of("12 34 56")), f"example 2, {what}: {data}"
    assert nothing == bytes_of("FF | FF FF | FF FF"), f"example 2, answer frame with released wires: {nothing}"
    assert ack2 == bytes_of("51 | 5D 04 | 78 34"), f"example 2, answer frame: {ack2}"
    assert list(p.pc.got) == bytes_of("00 1E 00  01 5D 04"), f"reports: {list(p.pc.got)}"


@cocotb.test()
async def lengths(dut):
    """Payloads of 1 to 32 bytes. The partner puts and releases its nibbles 5 or 25 ns after the edge, on all wires or
    different on each; its Count is 0, 65535 or changes every wire with every nibble, and is reported as it came."""
    p = await begin(dut)
    p.send([1, 0x00], good(0x0000, put=5, release=5))
    p.send([2, 0xFF, 0xFF], good(0xFFFF, put=25, release=25))
    p.send([4, 0xA5, 0x5A, 0x0F, 0xF0], good(0x5A5A, put=(5, 25, 5, 25), release=(25, 5, 25, 5)))
    p.send([0], good(0x5A5A, put=(25, 5, 25, 5), release=5))
    p.send([16] + [(59 * i + 3) & 255 for i in range(16)], good(0x0100, put=5, release=25))
    p.send([31] + [(91 * i + 7) & 255 for i in range(31)], good(0xFE00, put=25, release=25))
    p.send([32] + [(37 * i + 11) & 255 for i in range(32)], silent(), good(0x00FF, put=25, release=5))
    await finish(p)


@cocotb.test()
async def no_answer(dut):
    """The data wires stay released. After the fourth time the node gives up, whatever it had sent, and goes on; a good
    answer to the last try still counts. After ZERO S is 1, also if that ZERO was given up."""
    p = await begin(dut)
    p.send([1, 0x6E])                                                           # S = 1
    p.send([0], silent(), silent(), silent(), silent())
    p.send([2, 0x13, 0x57])                                                     # S = 1
    p.send([1, 0xEE], silent(), silent(), silent(), silent())                   # S = 0
    p.send([1, 0x9C], silent(), silent(), silent(), good(0x0102, put=25, release=25))       # S = 1, a late last answer
    await finish(p)


@cocotb.test()
async def answer_breaks_off(dut):
    """The answer begins and does not go on: a right Kind and then nothing, another Kind and then nothing."""
    p = await begin(dut)
    p.send([2, 0x46, 0x8A], *[broken_off(2) for _ in range(4)])                 # S = 1
    p.send([1, 0x21])                                                           # S = 0
    p.send([1, 0x7E], *[broken_off(2, 0x60) for _ in range(4)])                 # S = 1
    p.send([1, 0xD3])                                                           # S = 0
    p.send([0], broken_off(1), broken_off(9, count=0x1234), good(0x0506))
    await finish(p)


@cocotb.test()
async def late_answer(dut):
    """The answer starts one to nine nibbles late and is cut off by the end of the frame."""
    p = await begin(dut)
    p.send([1, 0x3D], late(1), late(2), late(3), good(0x0708))                  # S = 1
    p.send([1, 0xC2], late(4), late(5), late(6), late(7))                       # S = 0
    p.send([1, 0x1E])                                                           # S = 1
    p.send([0], late(8), late(9), good(0x090A))
    await finish(p)


@cocotb.test()
async def other_s_or_kind(dut):
    """The Check is right, but not the Kind: the other S; every other single bit; the Kinds of the node; all ones; the
    nibbles exchanged."""
    p = await begin(dut)
    p.send([1, 0x6B], other_kind(0x53), other_kind(0x55), other_s(), good(0x0B0C))                      # S = 1
    p.send([2, 0x94, 0x05], other_s(), other_kind(0x58), other_kind(0x40), other_kind(0x70))            # S = 0
    p.send([1, 0xF7])                                                                                   # S = 1
    p.send([1, 0x2D], other_kind(0x10), other_kind(0xD0), other_kind(0x30), good(0x0D0E))               # S = 0
    p.send([0], other_kind(0x60), other_kind(0x31), other_s(), good(0x0F10))
    p.send([1, 0x08], other_kind(0xFF), other_kind(0x15), other_kind(0x60), good(0x1112))               # S = 1
    await finish(p)


@cocotb.test()
async def random_frames(dut):
    """The computer sends 22 commands at once, 20 of them DATA with random contents. With this seed two of the four
    commands that are given up are followed by one that is acknowledged at once."""
    dice = random.Random(20261231)
    p = await begin(dut)
    bits, bad = list(range(40)), [0, 1, 2, 3, 4] * 4
    sizes = [1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 7, 8, 9, 11, 17]
    for x in (bits, bad, sizes):
        dice.shuffle(x)

    def how():
        ends = (5, 25, tuple(dice.choice((5, 25)) for _ in range(4)), tuple(dice.uniform(5, 25) for _ in range(4)))
        return dict(count=dice.randrange(65536), put=dice.choice(ends), release=dice.choice(ends))

    for i in range(20):
        if i in (0, 11):
            p.send([0], good(**how()))
        p.send([sizes[i]] + [dice.randrange(256) for _ in range(sizes[i])],
               *[inverted(bits.pop(), **how()) for _ in range(bad[i])], good(**how()))
    assert not bits
    await finish(p)


@cocotb.test()
async def count_of_time(dut):
    """T runs on for more than 4 ms and through repeats; every ZERO frame sets it to 0, acknowledged or not. The four bad
    answers count together, whatever is wrong with each."""
    p = await begin(dut)
    p.send([0])
    await p.done()
    await p.rest(4200)
    p.send([2, 0x00, 0xFF], silent())                                           # S = 1
    p.send([1, 0x5A])                                                           # S = 0
    p.send([0], silent(), inverted(13), late(3), other_s())
    p.send([0])                                                                 # section 7: ZERO until one is acknowledged
    p.send([1, 0xA5])                                                           # S = 1 again
    await finish(p)


@cocotb.test()
async def count_carries(dut):
    """Six node frames that begin a little before or a little after a multiple of 256 us after the ZERO frame, where both
    bytes of T change. A node with a pace of its own may miss that moment, which is no fault."""
    p = await begin(dut)
    p.send([0])
    await p.done()
    starts = await p.carry(0x6C, 0x93, 0x00, 0xFF, 0x55, 0xAA)
    dut._log.info("node frames began %s us after a multiple of 256 us", starts)
    await finish(p)


@cocotb.test()
async def report_times(dut):
    """No byte of a report before the end of the last answer frame, all three at most 230 us after it: for a good answer and
    for the fourth bad one. The other tests see a report only when the computer gets it, up to 60 us later."""
    p = await begin(dut)
    p.send([0], good(0x1314))
    await p.time_report()
    p.send([1, 0xB6], silent(), silent(), silent(), silent())
    await p.time_report()
    p.send([1, 0x49])
    await finish(p)


@cocotb.test()
async def slow_computer(dut):
    """The node waits for the last byte of a command. Reports are kept until the computer takes them: the first one fills
    three of the four places in the queue of the chip, the next one, of a good answer or of a give-up, is held up. T runs
    on in both waits, which are long enough for a clock counter of 16 bits (1.3 ms) to wrap."""
    p = await begin(dut)
    p.send([0])
    await p.done()
    c = p.expect([3, 0x0F, 0xF0, 0x3C])
    for part, pause in ((c.data[:1], 150), (c.data[1:3], 1500), (c.data[3:], 0)):
        p.pc.out += part
        await p.rest(pause)
    await p.done()
    p.send([1, 0x11], good(0x4011))
    p.send([1, 0x22], silent(), good(0x4022))
    p.send([1, 0x33], good(0x4033))
    await p.hold(3000)
    await p.done()
    await p.hold(2000, p.expect([1, 0x44], good(0x4044)), p.expect([1, 0x55], silent(), silent(), silent(), silent()))
    p.send([1, 0x66], good(0x4066))
    await finish(p)


if os.environ.get("R21"):
    @cocotb.test()
    async def count_stops(dut):
        """R19 and R21. Count runs on 9, 17, 33, 49 and 65.2 ms after a ZERO frame, is 65535 from 65.545 ms on, also in a
        repeat, and is set to 0 by the next ZERO frame."""
        p = await begin(dut)
        p.send([0])
        await p.done()
        zero = p.zero
        for ms, answers in ((9, ()), (17, ()), (33, ()), (49, ()), (65.2, ()), (65.6, (silent(),))):
            await p.rest((zero + ms * 1000 * US - now()) / US)
            p.send([1, 0x3A], *answers)
            await p.done()
        p.send([0])
        p.send([1, 0xC5])
        await finish(p)
