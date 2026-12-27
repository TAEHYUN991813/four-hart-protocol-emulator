# Quadrille(inv_f4) 노드 프로그램을 실은 칩의 시험. 본문의 R1 ~ R24 를 상대 장치 모형과 컴퓨터 쪽에서 판정
"""The tests of protocol inv_f4 on the chip.

Pins: P0 CK, P1 FR, P2 D0, P3 D1, P4 D2, P5 D3; P6 and P7 do not matter.

Partner (partner_inv_f4.py) looks at every change of the wires and of the chip's drivers from the reset to the end of each
test. So R1 to R9, R15, R17 to R20, R22 and R23 are judged in every test, with the limits of section 5; the tests differ in
what the partner answers and in what the computer does. R21 needs 65.5 ms and is not tested, see questions.md."""
import random

import cocotb
from cocotb.triggers import RisingEdge, Timer

from node import end_node, start_node
from partner_inv_f4 import (US, Desk, Partner, ack, broken_off, flipped, good, hexa, kind_flipped, late, now, other_kind, other_s,
                            raw_answer, silent, to_nibbles, with_check)
from wires import driven


class Side:
    """drive, line, level and other for the partner before start_node has returned the bench, which has the same four."""
    bench = None

    def __init__(self, dut):
        self.dut = dut

    def drive(self, pin, level):
        self.bench.drive(pin, level)

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    def other(self, pin):
        return driven(self.dut.uio_oe, self.dut.uio_out, pin)


async def begin(dut):
    side = Side(dut)

    async def partner():
        await RisingEdge(dut.rst_n)                 # the end of the reset: from here on the partner looks at the wires
        return Partner(side, moved=dut.uio_oe)
    early = cocotb.start_soon(partner())
    side.bench, pc = await start_node(dut)
    p = await early
    p.begun = now() - 50 * US                       # start_node lets the program run for 50 us
    Desk(side.bench.xfer, pc.lock, p)
    p.bench, p.pc = side.bench, pc
    return p


async def end(p):
    """Every command has its report, then no frame and no byte follows for more than 100 us."""
    await p.finish()
    await p.desk.stop()
    await end_node(p.bench, p.pc)


def payload(rnd, n):
    return [n] + [rnd.randrange(256) for _ in range(n)]


@cocotb.test()
async def examples(dut):
    """Section 12, both examples byte by byte. R5, R7, R10, R11, R15, R18, R22."""
    # First the tests themselves: they calculate the Check of section 4 and of all five frames of section 12 as the text prints it.
    for text in ("31 02 01 A7 1D 5B", "60 FF FF E2 89", "50 1E 00 71 15", "31 E8 03 12 34 56 51 E5", "31 3C 04 12 34 56 8C 4B", "51 5D 04 78 34"):
        assert hexa(with_check(bytes.fromhex(text)[:-2])) == text, f"the test itself is wrong: {text}"
    assert hexa(ack(0, 0x001E)) == "50 1E 00 71 15" and hexa(ack(1, 0x045D)) == "51 5D 04 78 34", "the test itself is wrong: ACK"
    p = await begin(dut)
    one = p.ask([0x00], good(0x001E))
    await p.until(lambda: one.last)
    two = p.ask([0x03, 0x12, 0x34, 0x56], silent(), good(0x045D), pauses=975)       # the last byte is sent after 1000 us
    await end(p)
    assert hexa(one.frames[0].data) == "60 FF FF E2 89", f"R5, example 1: the node frame is {hexa(one.frames[0].data)}"
    assert "".join(f"{x:X}" for x in to_nibbles(one.frames[0].data)) == "06FFFF2E98", "R5, example 1: the nibbles"
    for f in two.frames:
        want = with_check([0x31, f.data[1], f.data[2], 0x12, 0x34, 0x56])           # the text: other Counts are right too
        assert f.data == want, f"R6, R7, example 2: the node frame is {hexa(f.data)}, with this Count the text demands {hexa(want)}"
    assert hexa(p.got) == "00 1E 00 01 5D 04", f"R10, examples: the reports are {hexa(p.got)}"


@cocotb.test()
async def first_commands(dut):
    """R17 and R18 before the first ZERO frame, R6 with the shortest payload right after the longest; all sent early (R23)."""
    p = await begin(dut)
    p.ask([1, 0x00], good(0xFFFF))                  # S = 1
    p.ask([32] + [0xFF] * 32, good(0x0000))         # S = 0
    p.ask([1, 0xFF], silent(), good(0xFFFF))        # S = 1
    p.ask([0], good(0x00FF))                        # its Count is still 65535
    p.ask([32] + [0x00] * 32, good(0xFF00))         # S = 1 again, though the DATA command before had S = 1
    p.ask([1, 0x20], good(0xEEEE))                  # S = 0
    await end(p)


@cocotb.test()
async def zero_sets_time(dut):
    """R19, R20: every ZERO frame sets T to 0 at its end, a repeat and one without a good answer too; every frame has its own Count."""
    rnd = random.Random(20)
    p = await begin(dut)
    p.ask([0], silent(), other_s(0x0001), flipped(30, 0x0002), good(0x0003))
    p.ask(payload(rnd, 11), good(0x0004))
    p.ask([0], silent(), silent(), silent(), silent())              # the first try carries the time from before it
    p.ask(payload(rnd, 1), good(0x0005))            # S = 1 and T from the fourth ZERO frame
    p.ask(payload(rnd, 32), silent(), silent(), silent(), good(0x0006))
    await end(p)


@cocotb.test()
async def random_frames(dut):
    """R13 with each of the 40 bits of an answer inverted once, in 20 commands with random contents: R6, R7, R10, R15, R16, R19."""
    rnd = random.Random(0xF4)
    p = await begin(dut)
    bits, repeats, lengths = list(range(40)), [0, 1, 2, 3, 4] * 4, [1, 1, 2, 2, 3, 3, 4, 5, 6, 7, 8, 9, 13, 15, 16, 17]
    for x in (bits, repeats, lengths):
        rnd.shuffle(x)
    for i, bad in enumerate(repeats):
        n = 0 if i in (0, 11, 12, 16) else lengths.pop()            # ten commands in a row without a ZERO
        replies = [flipped(bits.pop(), rnd.randrange(65536)) for _ in range(bad)]
        c = p.ask(payload(rnd, n), *replies, *([good(rnd.randrange(65536))] if bad < 4 else []))
        if rnd.random() < 0.5:                      # else the next command waits already
            await p.until(lambda: c.over)
            await Timer(1 + rnd.randrange(60), "us")
    assert not bits and not lengths
    await end(p)


@cocotb.test()
async def late_answers(dut):
    """R12 with every start from 1 to 9 nibbles late, R16 after four of them; a good exchange follows each time."""
    rnd = random.Random(12)
    p = await begin(dut)
    x = lambda k: late(k, rnd.randrange(65536))
    p.ask(payload(rnd, 1), x(1), x(2), x(3), good(0x1201))          # S = 1
    p.ask([0], x(4), x(5), good(0x1202))
    p.ask(payload(rnd, 3), x(6), x(7), x(8), x(9))                  # S = 1, given up
    p.ask(payload(rnd, 2), good(0x1203))                            # S = 0, no repeat
    await end(p)


@cocotb.test()
async def broken_off_answers(dut):
    """R13 with an answer that breaks off after 1 to 9 nibbles, and answers whose Check is wrong in many bits; R16."""
    rnd = random.Random(13)
    p = await begin(dut)
    x = lambda k: broken_off(k, 0x1300 + k)
    p.ask([0], x(9), x(8), x(7), good(0x1311))
    p.ask(payload(rnd, 2), x(6), x(5), x(4), x(3))                  # S = 1, given up
    p.ask(payload(rnd, 4), x(2), x(1), good(0x1312))                # S = 0
    p.ask([0], raw_answer("all data wires low", lambda s: [0] * 5),
          raw_answer("an ACK with its Check high byte first", lambda s: ack(s, 0x1314)[:3] + ack(s, 0x1314)[:2:-1]),
          raw_answer("an ACK whose Check was not inverted", lambda s: ack(s, 0x1315)[:3] + bytes(b ^ 255 for b in ack(s, 0x1315)[3:])),
          good(0x1316))
    await end(p)


@cocotb.test()
async def right_check_wrong_kind(dut):
    """R14: the other S for all three kinds of node frames, each other bit of Kind inverted, and Kinds that are near at hand; R16."""
    rnd = random.Random(14)
    p = await begin(dut)
    c = lambda: rnd.randrange(65536)
    p.ask([0], kind_flipped(1, c()), other_s(c()), other_kind(0x60, c()), good(0x1401))
    p.ask(payload(rnd, 2), kind_flipped(2, c()), other_kind(0x31, c()), other_s(c()), good(0x1402))                   # S = 1
    p.ask(payload(rnd, 1), other_s(c()), other_kind(0x30, c()), kind_flipped(3, c()), kind_flipped(4, c()))           # S = 0, given up
    p.ask(payload(rnd, 1), kind_flipped(5, c()), kind_flipped(6, c()), kind_flipped(7, c()), good(0x1403))            # S = 1
    p.ask([0], other_kind(0x05, c()), other_kind(0x00, c()), other_kind(0xFF, c()), good(0x1404))
    await end(p)


@cocotb.test()
async def no_answer(dut):
    """R11 and R16: the wires stay released once, twice and four times; a give-up out of four different bad answers; R15, R17."""
    rnd = random.Random(11)
    p = await begin(dut)
    p.ask(payload(rnd, 2), silent(), good(0x1101))                  # S = 1
    lost = p.ask(payload(rnd, 1), silent(), silent(), silent(), silent())       # S = 0
    await p.until(lambda: lost.taken)
    await Timer(150, "us")                                          # no command waits: nothing may come
    p.ask(payload(rnd, 1), good(0x1102))                            # S = 1, no repeat
    long = p.ask(payload(rnd, 32), silent(), late(3, 0x1103), broken_off(5, 0x1104), flipped(9, 0x1105))        # S = 0
    await p.until(lambda: long.frames)
    p.ask(payload(rnd, 9), silent(), silent(), good(0x1106))        # S = 1; its bytes come while the one before is repeated
    await end(p)


@cocotb.test()
async def slow_commands(dut):
    """R8 with pauses inside the commands, one of them right after a give-up; R19: T runs on while the node waits for bytes."""
    rnd = random.Random(8)
    p = await begin(dut)
    p.ask([0], good(0x0801))
    p.ask(payload(rnd, 4), good(0x0802), pauses=[0, 250, 0, 0, 200])            # S = 1; long after n, long before the last byte
    p.ask(payload(rnd, 1), silent(), silent(), silent(), silent())              # S = 0
    p.ask(payload(rnd, 6), good(0x0803), pauses=[0, 0, 0, 1400, 0, 0, 90])      # S = 1; the first bytes wait since the give-up
    p.ask(payload(rnd, 1), good(0x0804), pauses=[0, 150])                       # S = 0
    await end(p)


@cocotb.test()
async def late_reports(dut):
    """R24, R23: for 1.6 ms the computer takes no report, while nine commands of together 84 bytes wait. A node that goes on
    has to keep up to 27 report bytes, one that stands still has to keep the commands; R19: T runs on all the time."""
    rnd = random.Random(24)
    p = await begin(dut)
    first = p.ask([0], good(0x2401))
    await p.until(lambda: first.taken)
    p.desk.taking, p.lost = False, "R24"            # from here on the node may stand still or go on, as it likes
    p.ask(payload(rnd, 1), good(0x02EE))            # S = 1
    p.ask(payload(rnd, 2), silent(), silent(), silent(), silent())              # S = 0
    p.ask([0], flipped(38, 0x2402), good(0xFF00))
    for i in range(3):
        p.ask([0], good(0x2403 + i))
    p.ask(payload(rnd, 32), good(0x0000))           # S = 1
    p.ask(payload(rnd, 32), good(0x2406))           # S = 0
    p.ask(payload(rnd, 8), good(0x2407))            # S = 1
    await Timer(1600, "us")
    p.desk.taking = True
    await end(p)


@cocotb.test()
async def long_time(dut):
    """R19 up to 5 ms after the last ZERO frame. Twelve node frames begin just after the low byte of T went from 255 to 0: a Count
    whose two bytes are not of one moment is 256 wrong there. Then 1.5 ms without a frame and without a byte: a T that is too
    fast, too slow or too narrow (4096 us), or that stands still while nobody looks at it, shows."""
    p = await begin(dut)
    zero = p.ask([0], good(0x1900))
    await p.until(lambda: zero.taken)
    start = zero.frames[0].end                      # here T becomes 0
    c = p.ask([1, 0x19], good(0x1901))
    for i in range(12):
        await p.until(lambda: c.over)
        lag = c.frames[0].start - c.begun           # what the node took last time from the first byte to its frame
        k = (now() + 60 * US + lag - start) // (256 * US) + 1       # 60 us for the report
        c = p.ask([1, i], good(0x1902 + i), at=start + (256 * k + i) * US + US // 2 - lag)
    await p.until(lambda: c.taken)
    await Timer(1500, "us")
    p.ask([2, 0x19, 0x91], silent(), good(0x19FF))
    await end(p)


@cocotb.test()
async def next_command_and_answer_times(dut):
    """R1, R8: from when on the node takes the next command, sent before, at and shortly after the end of the last frame.
    R10: an answer is good at both ends of the times of section 2, 5 and 25 ns after CK rises, and when the wires differ."""
    p = await begin(dut)
    answers = [good(count, pace) for pace, count in (("early", 0x5A5A), ("late", 0xA5A5), ("skew", 0x5AA5), ("swing", 0xF0F0),
                                                     ("early", 0xFFFF), ("late", 0x0000), ("skew", 0xA55A), ("swing", 0x0F0F))]
    for i in range(3):
        c = p.ask([0], answers.pop(0))              # these wait already
    for i, pause in enumerate((1, 6, 13, 40)):
        await p.until(lambda: c.over)
        await Timer(pause, "us")
        c = p.ask([1, i] if i % 2 else [0], answers.pop(0))
    await p.until(lambda: c.frames)                 # the next one arrives between the node frame and the answer frame
    p.ask([1, 0x44], answers.pop(0))
    await end(p)
