# TWINSTROKE 노드 프로그램을 칩에서 판정하는 시험: 본문 10장의 문장 R1 ~ R27 을 덮음
"""The tests of TWINSTROKE (inv_fm) on the chip.

Pin  Wire  Driven by
P0   SEL   the node (the chip)
P1   CK    the node (the chip)
P2   DN    the node (the chip)
P3   DP    the partner (the test); the chip never drives it
P4 to P7 are unused, and no test looks at them.

The partner of partner_inv_fm.py judges everything all the time, in every test: the drivers and all changes of the four
wires from the reset on (R1 to R5, section 2), every frame of the node (R6 to R8, R18), the start of every exchange (R5,
R14, R17, R19), every report byte and its time (R11, R12, R15, R20 to R27). The tests bring the node into the situations of
the text; each names the statements that it is there for.

A node may use all the time that the text gives it: no test counts on a quick one. The bench needs time of its own, which the
tests add to the limits of the text:
  - a command byte counts as come 6 us after the computer began to send it,
  - the first byte of a report of r bytes may come 200+10r+60 us after the end of its exchange, every further byte 45 us
    later than the one before; if the computer was away, this counts from its return,
  - a command byte may wait 3000+60 us in the chip.

Simulated time of all tests: 38 ms with the plain node model, which answers at the pace of the examples. The aim was
40 ms, up to 43 are fine. A slower node takes longer, and the run that judges the chip has no such limit.
What no test checks, or only in part, stands in questions.md, one line for each statement."""
import random

import cocotb
from cocotb.triggers import RisingEdge

from node import end_node, start_node       # first: it puts tools/ on the path
from partner_inv_fm import NS, US, Answer, Partner, command, hexa, now  # noqa: E402
from wires import driven  # noqa: E402

SEL, CK, DN, DP = 0, 1, 2, 3


class Pins:
    """The partner's side of the wires from the reset on; start_node() hands out its bench only 50 us after the start."""

    def __init__(self, dut):
        self.dut, self.bench = dut, None

    def drive(self, pin, level):
        if self.bench is not None:              # without it an exchange comes far too early, and the partner says so
            self.bench.drive(pin, level)

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    def other(self, pin):
        return driven(self.dut.uio_oe, self.dut.uio_out, pin)


async def begin(dut, on_for=0):
    """Starts the node under the eyes of the partner. on_for: for so many us the partner has been on when the node starts."""
    pins = Pins(dut)
    p = Partner(pins, seed=1, pins=(SEL, CK, DN, DP), enables=dut.uio_oe)

    async def watch():
        await RisingEdge(dut.rst_n)
        p.watch()

    cocotb.start_soon(watch())
    pins.bench, pc = await start_node(dut)
    p.attach(pc, pins.bench.xfer, now() - 50 * US, on_for)
    return p


async def end(p):
    await p.finish()
    await end_node(p.side.bench, p.pc)


async def sign(p, **answer):
    """Waits for the next exchange, a sign of life, which the partner answers like this."""
    p.sign_answers.append(Answer(**answer))
    return await p.exchanges(len(p.log) + 1)


def order(p, rng, n, payload=None, **answer):
    """A command with random contents, and what the partner is to do in its exchange."""
    mine = list(rng.randbytes(24)) if payload is None else payload
    p.data_answers.append(Answer(**{"start": rng.randrange(0x8000), "payload": mine, **answer}))
    return command(n, rng.randrange(0x8000), rng.randbytes(n))


@cocotb.test()
async def example_1_data_exchange(dut):
    """Section 11 byte by byte: R2, R3, R4, R6, R7, R8, R11, R14, R15; the command comes at the usual pace."""
    p = await begin(dut)
    p.data_answers.append(Answer(loss=0, start=0x51C3, payload=[0x52, 0x75, 0x6E]))
    p.pc.out += [0x03, 0x2A, 0x5C, 0x48, 0x69, 0x21]
    x = await p.exchanges(1)
    table = [(240, 0, "00101010", "01010001"), (1200, 0, "01011100", "11000011"), (2160, 0, "00011100", "11110001"),
             (3120, 0, "11010000", "11110010"), (4080, 0, "10111011", "11011111"), (5040, 1, "01111111", "10011100")]
    for i, (rise, sel, dn, dp) in enumerate(table):
        saw = "".join(map(str, x.node_bits[8 * i:8 * i + 8])), "".join(map(str, x.partner_bits[8 * i:8 * i + 8]))
        assert saw == (dn, dp), f"R6 to R8 broken: byte {i + 1} of example 1 is {saw} on DN and DP, wanted {(dn, dp)}"
        assert abs(x.ck[16 * i][0] - rise * NS) <= 15 * NS and (x.up < x.ck[16 * i][0]) == sel, f"R2, R4 broken: byte {i + 1}"
    assert abs(x.up - 4980 * NS) <= 15 * NS and abs(x.ck[-1][0] - 5940 * NS) <= 15 * NS, "R4 broken: the times of example 1"
    await end(p)
    assert p.pc.got == [0x03, 0x52, 0x75, 0x6E], f"R11 broken: example 1 reports {hexa(p.pc.got)}, wanted 03 52 75 6E"


@cocotb.test()
async def example_2_sign_of_life(dut):
    """Section 12 bit by bit: R1, R2, R3, R4, R15, R17, R18, R25; the partner was on 10000 us before the node."""
    p = await begin(dut, on_for=10000)
    x = await sign(p, start=0x1234)
    assert "".join(map(str, x.node_bits)) == "0000000000000000" "00111100", f"R18 broken: the node sends {hexa(x.node)}"
    assert "".join(map(str, x.partner_bits)) == "1001001000110100" "00111111", f"the partner sends {hexa(x.partner)}, not 92 34 3F"
    assert abs(x.up - 2100 * NS) <= 15 * NS and abs(x.ck[-1][0] - 3060 * NS) <= 15 * NS, "R4 broken: the times of example 2"
    await end(p)
    assert p.pc.got == [0xE3], f"R25 broken: example 2 reports {hexa(p.pc.got)}, wanted E3"


@cocotb.test()
async def every_length_and_every_delay(dut):
    """24 random commands that come early, one for every n; every delay of DP from 5 to 25 ns, the release of DP at 75, 80
    and 85 ns; start values 0, 7FFF, every single bit and random ones on both sides: R6 to R11, R14, R15, R16."""
    p, rng = await begin(dut), random.Random(0x7157)
    starts = [0, 0x7FFF] + [1 << i for i in range(15)] + [rng.randrange(0x8000) for _ in range(7)]
    lengths, node_starts, partner_starts = (rng.sample(v, 24) for v in (range(1, 25), starts, starts))
    delays = rng.sample([*range(5, 26), 5, 25, 25], 24)
    data = []
    for i, n in enumerate(lengths):
        p.data_answers.append(Answer(start=partner_starts[i], payload=list(rng.randbytes(24)), delay=delays[i], release=75 + i % 3 * 5))
        data += command(n, node_starts[i], rng.randbytes(n))
    await p.burst(data)
    await end(p)
    assert [x.n for x in p.log if x.n] == lengths, "R16 broken: not one exchange for each command, in their order"


@cocotb.test()
async def one_wrong_bit_anywhere(dut):
    """Each of the 32 bits of a frame with n = 1 is wrong once, the loss flag in both directions, half of the frames with loss
    flag 1; a right exchange follows every time: R12, R13, R16, R26."""
    p, rng, data = await begin(dut), random.Random(0xB17), []
    for bit in [0, *range(32)]:
        field = ("header", bit) if bit < 16 else ("payload", bit - 16) if bit < 24 else ("check", bit - 24)
        data += order(p, rng, 1, loss=len(data) // 8 % 2, flip=(field,)) + order(p, rng, 1)
    await p.burst(data)
    await end(p)
    assert [x.right for x in p.log if x.n] == [False, True] * 33, "test error: a partner frame is not what it should be"


@cocotb.test()
async def every_kind_of_wrong_frame(dut):
    """No answer, half an answer after a right and after a wrong header, a late one, a dead wire, a wrong bit in a long frame.
    The command of the right exchange that follows waits already when the wrong one ends: R5, R12, R13, R14, R16, R25, R26.
    The first exchange of the node is one without an answer; later that comes after a right and after a wrong exchange."""
    p, rng, data = await begin(dut), random.Random(0xBAD), []
    kinds = [(24, dict(quiet=0)), (1, dict(quiet=0)), (3, dict(quiet=40)), (20, dict(quiet=75, flip=(("header", 3),))), (3, dict(stuck=0)),
             (2, dict(late=1)), (2, dict(late=8)), (4, dict(loss=1, flip=(("payload", 13),))),
             (24, dict(flip=(("payload", 191),))), (1, dict(flip=tuple(("check", i) for i in range(8))))]
    good = [(1, [0xE1]), (1, [0xE2]), (3, [0xE3, 0x00, 0xFF]), (1, [0x01]), (2, [0xE1, 0xE1])] * 2
    for i, ((n, wrong), (m, payload)) in enumerate(zip(kinds, good)):
        data += order(p, rng, n, **wrong) + order(p, rng, m, payload, loss=int(i in (2, 3, 4)))
    data += order(p, rng, 1, quiet=0) + order(p, rng, 1, quiet=0) + order(p, rng, 2)
    await p.burst(data)
    await end(p)
    assert [x.right for x in p.log if x.n] == [False, True] * 10 + [False, False, True], "test error: a partner frame is not what it should be"


@cocotb.test()
async def missing_partner(dut):
    """Wrong signs of life of every kind, from the first exchange on: only the third in a row is told, right frames in both
    kinds of exchanges and with both loss flags start the count anew, below 3 and at 3, wrong data exchanges leave it alone:
    R17, R18, R20 to R26. One command begins just before a sign of life is due (R19), another just when one begins (R5, R16)."""
    p, rng = await begin(dut), random.Random(0xE2)
    one = await sign(p, quiet=0)
    two = await sign(p, loss=1, flip=(("check", 3),))
    period = two.t0 - one.end                                           # from a sign without a report to the next one
    await sign(p, late=1)                                               # the third since the start: told
    await sign(p, loss=0)                                               # right, without news (R20): the count starts anew
    await sign(p, stuck=0)                                              # count 1
    await p.burst(order(p, rng, 1, flip=(("header", 7),)))              # wrong data exchange: the count stays 1
    await p.all_served()
    last = await sign(p, flip=(("header", 0),))                         # count 2
    wrong = order(p, rng, 2, quiet=0)                                   # its first byte comes 25 us before a sign would begin
    async with p.hold():
        await p.pause((last.end + period - 30 * US - now()) / US)
        await p.feed(wrong[:1], room=4)
    await p.pause(80)
    await p.burst(wrong[1:])                                            # wrong data exchange: the count stays 2
    await p.all_served()
    await sign(p, quiet=0)                                              # the third one: told
    await p.burst(order(p, rng, 1, quiet=0))                            # wrong data exchange: the count stays 3
    await p.all_served()
    for answer in (dict(late=1), dict(loss=1, flip=(("header", 12),))):
        last = await sign(p, **answer)                                  # these tell nothing
    p.sign_answers.append(Answer(quiet=16))                             # nor does this one
    data = order(p, rng, 1, quiet=0) + order(p, rng, 3, loss=1)         # wrong: tells E1 only; right, with news: the count starts anew
    async with p.hold():                                                # the first byte comes just when that sign begins
        await p.pause((last.end + period - 4 * US - now()) / US)
        await p.feed(data[:4], room=4)
    await p.burst(data[4:])
    await p.all_served()
    await sign(p, stuck=0)                                              # count 1
    await p.burst(order(p, rng, 2, loss=0))                             # right data exchange: the count starts anew
    await p.all_served()
    for answer in (dict(quiet=0), dict(stuck=0), dict(late=1)):
        await sign(p, **answer)                                         # the third one is told again
    await p.burst(order(p, rng, 2, loss=1))
    await end(p)


@cocotb.test()
async def command_that_stops(dut):
    """A command stops for 5000 us after its first byte, then for a while after every other one. The node takes this byte
    within 3000 us (section 9), but no sign of life may begin, so the partner misses the node, and its loss flag is 1 in this
    exchange only: R19, R25, R14."""
    p, rng = await begin(dut), random.Random(0x5000)
    await p.burst(order(p, rng, 1))
    await p.all_served()
    slow = order(p, rng, 3)
    await p.burst(slow[:1])
    await p.pause(5000)
    await p.all_taken()
    for byte in slow[1:]:
        await p.burst([byte])
        await p.pause(130)
    await p.all_served()
    assert p.log[-1].loss == 1, "test error: the partner should have missed the node"
    await p.burst(order(p, rng, 2))
    await end(p)


@cocotb.test()
async def slow_computer(dut):
    """The computer takes no report for 1200 us after an exchange with 26 report bytes; the signs of life go on afterwards. The
    first one has news, and this report must not get lost either if it comes while the computer takes nothing. Then commands
    with two long reports go on while the computer takes no report, and after that it takes single bytes: R27, R15, R16, R17,
    R25."""
    p, rng = await begin(dut), random.Random(0x510)
    p.sign_answers.append(Answer(loss=1))
    async with p.hold():
        await p.feed(order(p, rng, 24, loss=1), take=False)
        await p.exchanges(1)
        await p.pause(1200)
    await p.all_served()
    await p.until(lambda: len(p.log) > 1)                               # a sign of life, during the hold or after it
    async with p.hold():
        left = await p.feed(order(p, rng, 24, loss=1) + order(p, rng, 1, quiet=0) + order(p, rng, 24), take=False, us=450)
        for _ in range(4):
            await p.take_one()
            await p.pause(50)
    await p.burst(left)
    await end(p)


@cocotb.test()
async def random_traffic(dut):
    """12 random commands at a random pace, right and wrong partner frames, both loss flags, a computer that is away now and
    then, all from a fixed seed: the statements about data exchanges once more, mixed."""
    p, rng = await begin(dut), random.Random(20261227)
    for _ in range(12):
        n = rng.randint(1, 10)
        fields = [("header", i) for i in range(16)] + [("payload", i) for i in range(8 * n)] + [("check", i) for i in range(8)]
        answer = rng.choice([{}, {}, {}, {}, dict(flip=(rng.choice(fields),)), dict(flip=(rng.choice(fields),)), dict(quiet=rng.randrange(8 * n + 16))])
        data = order(p, rng, n, loss=rng.randrange(2), **answer)
        cut = rng.randrange(len(data))
        await p.burst(data[:cut])
        if rng.randrange(3) == 0:
            await p.pause(rng.randrange(150))
        p.pc.out += data[cut:]
        await p.until(lambda: not p.pc.out)
        if rng.randrange(4) == 0:
            async with p.hold():
                await p.pause(rng.randrange(50, 300))
    await end(p)
