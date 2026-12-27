# TWINSTROKE 노드(칩)의 시험: 상대 장치 모형과 컴퓨터가 본문의 R1~R27 을 전 구간에서 판정
"""The tests of the node of TWINSTROKE (spec.md).

Pins, in the order in which section 2 names the wires:   P0 = SEL   P1 = CK   P2 = DN   P3 = DP   (P4 to P7 are unused)

The partner of partner_inv_fm.py watches the wires from the reset to the end of every test: every change of SEL, CK and DN
with its time, who drives which wire, the contents of every frame of the node, the time of every start, and every report byte.
So each test below checks R1 to R8 and the times of R14, R15 and R17 all the time; its own text says what it adds.
The computer uses the link of the bench itself (bench.xfer), so that it knows exactly when a byte has come or was taken."""
import itertools
import random

import cocotb
from cocotb.triggers import Timer
from node import end_node, start_node
from partner_inv_fm import (US, Answer, Judge, Partner, as_seen, cut, flip, frame, hexa, is_right, late, mix, now, silent, us,
                            zeros)
from wires import driven


class Pins:
    """drive, line, level and other before start_node() has returned the bench: the wires are watched from the reset on."""

    def __init__(self, dut):
        self.dut, self.bench = dut, None

    def drive(self, pin, level):
        if self.bench:
            self.bench.drive(pin, level)

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    def other(self, pin):
        return driven(self.dut.uio_oe, self.dut.uio_out, pin)


class Talk:
    """The node on its bench, the partner on its wires and the computer behind it."""

    @classmethod
    async def begin(cls, dut, seed, born=None):
        """born: us before the start of the node at which the partner was switched on."""
        self = cls()
        self.rng = random.Random(seed)
        pins, started = Pins(dut), cocotb.start_soon(start_node(dut))
        await Timer(70, "ns")                             # the reset is on: nothing is left of the test before
        self.p = Partner(pins, wake=dut.uio_oe, seed=seed, log=dut._log)
        self.bench, self.pc = await started
        start = now() - 50 * US                           # start_node lets the program run for 50 us
        self.p.heard = start - round((born or 0) * US)
        pins.bench = self.bench
        await self.pc.stop()
        self.j = Judge(self.p, self.bench.xfer, seed)
        for b, at in zip(self.pc.got, self.pc.got.at):    # what the computer of the bench has taken before it stopped
            self.j._report_byte(b, round(at * US))
        await self.p.rest(start)                          # R1
        return self

    async def end(self, extra=90):
        await self.j.finish(extra)
        await end_node(self.bench, self.pc)

    # ---- contents
    def bytes(self, n):
        return [self.rng.randrange(256) for _ in range(n)]

    def right(self, n, start=None, payload=None, loss=None, **more):
        """A right partner frame with contents of this test."""
        return Answer(self.rng.randrange(0x8000) if start is None else start, payload or self.bytes(n), loss, **more)

    def wrong(self, n, make, *args, loss=0, **more):
        """A wrong partner frame: make is one of silent, flip, zeros, late, cut. The contents are drawn again if the damaged
        frame should have a right check by chance."""
        while True:
            a = make(*args, start=self.rng.randrange(0x8000), payload=self.bytes(n), loss=loss, **more)
            if not is_right(as_seen(a, n)):
                return a

    def command(self, n, answer=None, note="", ready=None):
        return self.j.command(self.bytes(n), self.rng.randrange(0x8000), answer or self.right(n), note, ready)

    def reports(self):
        return hexa(b for b, _ in self.j.all_reports)


@cocotb.test()
async def example_1_data_exchange(dut):
    """Section 11 byte by byte. The exchange starts at most 260 us after the last byte, the report is complete 240 us after its
    end. (R1 to R8, R11, R14, R15)"""
    t = await Talk.begin(dut, 1)
    c = t.j.command([0x48, 0x69, 0x21], 0x2A5C, Answer(0x51C3, [0x52, 0x75, 0x6E], 0), "example 1 of the text")
    await t.end()
    assert hexa(c.x.node) == "2A 5C 1C D0 BB 7F", f"R6 to R8 broken: the node sent {hexa(c.x.node)}, section 11 has 2A 5C 1C D0 BB 7F"
    assert hexa(c.x.partner) == "51 C3 F1 F2 DF 9C", f"the partner of this test sent {hexa(c.x.partner)}, not example 1"
    assert t.reports() == "03 52 75 6E", f"R11 broken: the computer got {t.reports()}, section 11 has 03 52 75 6E"


@cocotb.test()
async def example_2_sign_of_life(dut):
    """Section 12 byte by byte: the first sign of life after the start, to a partner that has been on for 10000 us. (R1 to R4,
    R17, R18, R25)"""
    t = await Talk.begin(dut, 2, born=10000)
    t.j.signs(Answer(0x1234))                             # the loss flag follows from section 7: 1
    await t.j.signs_made(1)
    x = t.j.last_x
    await t.end()
    assert hexa(x.node) == "00 00 3C", f"R18 broken: the node sent {hexa(x.node)}, section 12 has 00 00 3C"
    assert hexa(x.partner) == "92 34 3F", f"the partner of this test sent {hexa(x.partner)}, not example 2"
    assert t.reports() == "E3", f"R25 broken: the computer got {t.reports()}, section 12 has E3"


@cocotb.test()
async def every_n_with_random_contents(dut):
    """R9, R11, R16: n from 1 to 24, the long and the short ones in turn, 25 commands given at once, with random contents,
    start values and delays of DP (each bit another one) from a fixed seed."""
    t = await Talk.begin(dut, 3)
    sizes = [n for i in range(1, 13) for n in (25 - i, i)] + [1]
    for n in sizes:
        t.command(n, note=f"R9 with n = {n}")
    await t.end()
    assert sorted(set(sizes)) == list(range(1, 25)) and len(t.p.log_of) >= 25


@cocotb.test()
async def start_values(dut):
    """R6, R7, R9, R11: the ends 0 and 0x7FFF next to each other and every single bit of the start value, in the frame of the
    node and, in the other order, in that of the partner. With n = 3 every bit has gone through the feedback of the register. The
    last value comes twice in a row: the register starts anew in every frame."""
    t = await Talk.begin(dut, 4)
    values = [0, 0x7FFF, 0] + [1 << i for i in range(15)] + [0x7FFF, 0x7FFF]
    for mine, theirs in zip(values, reversed(values)):
        t.j.command(t.bytes(3), mine, t.right(3, theirs), f"R9 with start value {mine:04X}, partner {theirs:04X}")
    await t.end()


@cocotb.test()
async def delays_of_dp(dut):
    """R10: every delay of DP from 5 to 25 ns, the short and the long ones in turn, then both ends from bit to bit. The payload
    changes at nearly every bit; the last bit is low and DP is released 75 or 85 ns after the last fall of CK, so that a node
    that takes a bit outside of the steady time gets a wrong frame."""
    t = await Talk.begin(dut, 5)
    delays = [d for i in range(5, 15) for d in (i, 30 - i)] + [15]
    for i, d in enumerate(delays + [lambda k: 5 + 20 * (k % 2), lambda k: 25 - 20 * (k % 2)]):
        wire = [0x55, 0xAA] if i % 2 else [0xAA, 0x55]
        start = t.rng.randrange(0x8000)
        while frame(0, start, mix(start, wire))[-1] & 1:
            start = t.rng.randrange(0x8000)
        release = 75 if i % 4 < 2 else 85
        what = f"{d} ns" if isinstance(d, int) else "5 and 25 ns in turn"
        t.command(2, t.right(2, start, mix(start, wire), delay=d, release=release),
                  f"R10: DP comes {what} after the rise of CK and is released {release} ns after the last fall")
    assert sorted(delays) == list(range(5, 26))
    await t.end()


@cocotb.test()
async def one_wrong_bit(dut):
    """R12, R13, R26: one wrong bit at each of the 32 places of a frame with n = 1, the loss flag 0 and 1 in turn, and at the
    last payload bit of a frame with n = 24. A right frame follows after each field."""
    t = await Talk.begin(dut, 6)
    fields = (("loss flag", range(0, 1)), ("start value", range(1, 16)), ("payload", range(16, 24)), ("check", range(24, 32)))
    for name, places in fields:
        for k in places:
            t.command(1, t.wrong(1, flip, k, loss=k % 2), f"R12: wrong bit {k}, in the {name}")
        t.command(1, note=f"R13: the first command after a wrong {name}")
    t.command(24, t.wrong(24, flip, 207), "R12: wrong bit 207, the last one of 24 payload bytes")
    t.command(1, note="R13: the first command after a long wrong frame")
    await t.end()
    bad = [c for c in t.j.commands if "R12" in c.note]
    assert len(bad) == 33 and not any(c.x.right for c in bad)


@cocotb.test()
async def no_answer_or_a_late_one(dut):
    """R12, R13, R14: a silent partner, a frame of zeros, frames that come some bits late or stop before their end. After each a
    command that comes in pieces, with pauses between its bytes, gets a right frame."""
    t = await Talk.begin(dut, 7)
    kinds = [(1, silent), (24, silent), (2, zeros), (1, late, 1), (3, late, 8), (2, late, 13), (2, cut, 1), (1, cut, 16),
             (2, cut, 21), (3, cut, 44)]
    for n, make, *args in kinds:
        a = t.wrong(n, make, *args)
        t.command(n, a, f"R12: {a.name}")
        m = t.rng.randrange(1, 4)
        t.command(m, note=f"R13: the first command after a {a.name}; it comes in pieces",
                  ready={i: t.j.later(t.rng.uniform(5, 45)) for i in t.rng.sample(range(m + 3), 2)})
    await t.end()
    assert not any(c.x.right for c in t.j.commands[::2])


@cocotb.test()
async def loss_flag_in_data_exchanges(dut):
    """R25, R26, R11: loss flag 1 in right frames, also twice in a row and for the ends of n and of the start value, gives 0xE3
    before the data report each time; in wrong frames it gives 0xE1 only."""
    t = await Talk.begin(dut, 8)
    for n, start in ((1, 0), (24, 0x7FFF), (1, 0x7FFF), (3, 0)):
        t.command(n, t.right(n, start, loss=1), "R25: loss flag 1")
    t.command(2, t.right(2, loss=0), "R11: loss flag 0 after loss flag 1")
    for k in (0, 12, 30, 39):
        t.command(2, t.wrong(2, flip, k, loss=int(k > 0)), f"R26: wrong bit {k}; the loss flag comes as 1")
        t.command(1, t.right(1, loss=k % 24 // 12), "R25, R13: the first command after a wrong frame with loss flag 1")
    await t.end()


@cocotb.test()
async def shortest_gap(dut):
    """R5: the last byte of a command comes 1 to 19 us after the end of the exchange before, when a node that is quick with a
    command but does not wait would start too early. The exchange before ends with 0xE1 or with a data report."""
    t = await Talk.begin(dut, 9)
    for i, gap in enumerate((1, 6, 11, 15, 19)):
        t.command(8, t.right(8) if i % 2 else t.wrong(8, silent), "R12, R11", ready={10: t.j.when_empty()})
        t.command(1, note=f"R5: its last byte comes {gap} us after the end of the exchange before", ready={3: t.j.behind(gap)})
    await t.end()
    seen = [(c.came[-1] - b.x.end) / US for b, c in zip(t.j.commands[::2], t.j.commands[1::2])]
    dut._log.info("last bytes came after the end before (us): " + ", ".join(f"{s:.1f}" for s in seen))


@cocotb.test()
async def missing_signs_of_life(dut):
    """R17, R18, R20 to R26 in one row of 14 signs of life. From the start of the node on three are missing, with a wrong data
    exchange between the second and the third: 0xE2 now and only now. Three more give nothing. A right one with loss flag 1
    gives 0xE3, the next three missing ones 0xE2 again. A right one with loss flag 0 gives nothing. After two missing ones a
    right data exchange, and the next missing one is not yet the third.
    The computer takes the first 0xE2 late. The three commands come at the worst moments for R5 and R19: just after the start
    of a sign of life, shortly before the end of the one that gives 0xE2, and 22 us before the next one is expected."""
    t = await Talk.begin(dut, 10)
    j, p = t.j, t.p
    kinds = itertools.cycle([(late, 1), (silent,), (zeros,), (flip, 23), (cut, 12), (flip, 9), (silent,), (cut, 16), (flip, 2)])
    flags = itertools.cycle((1, 0))
    j.signs(t.wrong(0, silent), t.wrong(0, flip, 0))      # the second one comes with loss flag 1: R26
    j.other_signs = lambda: t.wrong(0, *next(kinds), loss=next(flags))
    await j.signs_made(1)
    t.command(1, t.wrong(1, flip, 20), "R5, R23: its first byte comes just after the start of a sign of life",
              ready={0: j.over_at(p.end + j.interval + US)})
    await j.served()
    await j.until(lambda: j.missing == 3 or now() > p.end + j.interval - 40 * US)
    await j.hold(440)                                     # R17: after a report the 1100 us count from its last byte
    await j.until(lambda: j.missing == 3 and not (j.items or j.skip or p.x))
    await j.signs_made(3)
    j.signs(t.right(0, loss=1))
    await j.signs_made(3)
    t.command(1, t.wrong(1, silent), "R5, R12: its first byte comes shortly before the end of the sign of life that gives 0xE2",
              ready={0: j.over_at(p.end + j.interval + 2.5 * US)})
    await j.served()
    await j.until(lambda: j.missing == 3 and not (j.items or j.skip or p.x))
    j.signs(t.right(0, 0, loss=0))                        # the same three bytes as the node's own sign of life
    await j.signs_made(3)
    t.command(24, t.right(24, loss=1), "R19: its first byte comes 22 us before the next sign of life is expected; it stops after its "
              "first and its third byte and before the last one",
              ready={0: j.over_at(p.end + j.interval - 22 * US), 1: j.later(50), 3: j.later(30), 26: j.later(60)})
    await j.served()
    await j.signs_made(1)
    await t.end()


@cocotb.test()
async def command_stops_after_its_first_byte(dut):
    """R19: 5000 us between the first and the second byte of a command without a sign of life, then its exchange. The partner has
    not heard the node for more than 3000 us and sends loss flag 1 (section 7), so 0xE3 comes before the data report."""
    t = await Talk.begin(dut, 11)
    c = t.command(2, note="R19: it stops for 5000 us after its first byte", ready={1: t.j.later(5000)})
    await t.end()
    want = hexa([0xE3, 2] + c.answer.payload)
    assert len(t.p.log_of) == 1 and t.reports() == want, f"R19, R25 broken: {len(t.p.log_of)} exchanges, reports {t.reports()}, not {want}"


@cocotb.test()
async def slow_computer(dut):
    """R27, R16: the computer takes no report byte for about 1900 us. First the 26 bytes of one exchange wait so long that a sign
    of life with a report of its own may come. Then four more commands come as fast as the node takes them. The node may wait
    or go on, with signs of life too, but every report byte must come later, in order. At last 4 report bytes fill the queue
    of the chip, and 0xE1 or 0xE3 of the next exchange finds no room there."""
    t = await Talk.begin(dut, 12)
    j = t.j
    j.deaf, j.other_signs = True, lambda: t.right(0, 0x7FFF, loss=1)       # a right header of ones: not a silent partner
    first = t.command(24, t.right(24, loss=1), "R27: 26 report bytes wait")
    await j.until(lambda: first.x is not None)
    await j.pause(1150)
    t.command(24, note="R27: 25 more")
    t.command(24, note="R27: and 25 more")
    t.command(1, t.wrong(1, silent), "R27: and 0xE1")
    t.command(5, note="R27, R16: the last of four early commands")
    await j.pause(620)
    j.deaf = False
    for code, answer in (("0xE1", t.wrong(1, silent)), ("0xE3", t.right(1, loss=1))):
        await j.served()
        j.deaf, t1 = True, now()
        t.command(3, note="R27: its 4 report bytes fill the queue of the chip")
        last = t.command(1, answer, f"R27: {code} finds no room in the queue of the chip")
        await j.until(lambda: last.x is not None or now() > t1 + 300 * US)     # the node may wait for the computer
        await j.pause(40)
        j.deaf = False
    await t.end()
