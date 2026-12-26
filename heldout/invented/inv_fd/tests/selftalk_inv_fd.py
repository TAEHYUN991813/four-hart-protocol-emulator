# inv_fd 상대 장치 모형과 노드 모형을 칩 없이 맞붙이는 시험: 바른 노드는 모두 통과, 일부러 틀린 노드는 상대가 알아채야 함
"""The partner and the node of inv_fd talk on tb_wires.v, without the chip.

Right nodes (times in the middle, at the lower and at the upper ends of the text) must pass every scene; the wrong nodes of
FAULTS must each be caught by the partner, with the statement that they break in the message."""
import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_fd import FASTEST, SLOWEST, Node
from partner_inv_fd import LONGEST, SHORTEST, US, Partner, frame, now, wire_bits

DATA = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02]
OWN, IDLE = frame(0x23, DATA), [0] * 8
SETUP, ANSWER = (0x01, 0x23, 0x4F, 0xF0), (0x02, 0x10, 0x32, 0x54, 0x76, 0x98, 0x3A)     # check of the answer: 03


def bad(data, byte, mask):
    """The frame with some bits of one byte turned round."""
    return [b ^ mask if i == byte else b for i, b in enumerate(data)]


# ---------------------------------------------------------------------------------------------------- scenes
async def ask(p):
    """An own request and its answer, twice in a row, then an idle frame without an answer."""
    await p.command(*SETUP, *ANSWER)
    await p.transfer(OWN)
    await p.transfer(OWN)
    await p.transfer(IDLE)
    await p.transfer(IDLE)


async def every_time(p):
    """Each time of the node once: requests with their answers, a missing end, an answer that nobody fetches."""
    await p.command(*SETUP, *ANSWER)
    await p.transfer(OWN)
    await p.transfer(OWN)
    await p.missing_end()
    await p.transfer(OWN)
    await p.leave_answer()
    await p.transfer(IDLE)


async def classes(p):
    """Every line of section 3 but the third."""
    await p.command(*SETUP)
    for x in (0x00, 0xFF, 0x4A, 0x40, 0x5A, 0x22, 0xA3):
        await p.transfer(frame(x, DATA))


async def overlaps(p):
    """An own address inside the group; M = 00, which is no group."""
    await p.command(0x01, 0x4A, 0x4F, 0xF0)
    await p.transfer(frame(0x4A, DATA))
    await p.transfer(IDLE)
    await p.command(0x01, 0x23, 0x40, 0x00)
    await p.transfer(frame(0x40, DATA))


async def power_up(p):
    """No SETUP yet: only broadcast is accepted; then the answer bytes are 00."""
    for x in (0x00, 0x23, 0xFF):
        await p.transfer(frame(x, DATA))
    await p.command(*SETUP)
    await p.transfer(OWN)
    await p.transfer(IDLE)


async def wrong_check(p):
    await p.command(*SETUP)
    await p.transfer(bad(OWN, 3, 0x10))
    await p.transfer([0x23, 0xDC, 0, 0, 0, 0, 0, 0xFF])          # the right check is 00
    await p.transfer([0xFF] * 8)
    await p.transfer(OWN)
    await p.transfer(bad(OWN, 7, 0x80))                          # inside an answer transfer: A0, then E1
    await p.transfer(IDLE)


async def wrong_count(p):
    await p.command(*SETUP, *ANSWER)
    for n in (65, 0, 63, 128):
        await p.transfer(OWN)
        await p.transfer(OWN + OWN, clocks=n, times=SHORTEST)
        await p.transfer(IDLE)


async def missing_end(p):
    await p.command(*SETUP, *ANSWER)
    await p.transfer(OWN)
    await p.missing_end(late=OWN)                                # the mark is still there
    await p.transfer(OWN)
    await p.missing_end(OWN, 64, send=[0x77])                    # the answer has been clocked, its last bit is 0
    await p.transfer(IDLE)


async def not_fetched(p):
    await p.command(*SETUP, *ANSWER)
    await p.transfer(OWN)
    await p.leave_answer(send=[0x77])                            # the command does not move the end of the mark
    await p.transfer(OWN)
    await p.transfer(IDLE, gap=900)


async def values(p):
    """Commands between a request and its answer, and during a transfer."""
    await p.command(*SETUP, *ANSWER)
    await p.transfer(OWN)
    if await p.command_before_fetch(0x01, 0x24, 0, 0):
        await p.transfer(frame(0x24, DATA))
        if await p.command_before_fetch(0x02, 1, 2, 3, 4, 5, 6):
            await p.transfer(IDLE)
    await p.transfer(IDLE, send=[0x03])
    await p.transfer(frame(0x25, DATA), send=[0x01, 0x25, 0, 0], times=LONGEST)
    await p.reports()
    await p.transfer(IDLE)


async def commands(p):
    await p.command(*SETUP)
    for a in (0x00, 0xFF):
        await p.command(0x01, a, 0x77, 0x0F)
        await p.transfer(frame(0x44, DATA))                      # still the group
        await p.transfer(frame(0x57, DATA))                      # not the group that was refused
        await p.reports()
    await p.command(0x55, 0x00, *ANSWER)


async def slow_computer(p):
    await p.trickle(SETUP, (100, 700, 30))
    await p.doze(500)
    await p.transfer(OWN)
    await p.transfer(IDLE)
    await p.reports()


async def sel_low(p):
    """For a partner that starts with SEL low."""
    await p.wait(60)
    await p.low_from_power_up(late=frame(0xFF, DATA), send=[0x77])
    await p.transfer(frame(0xFF, DATA))


async def other_node(p):
    """Node 35 has its mark and its answer on ND while this node gets a request; then this one answers."""
    await p.command(*SETUP)
    await p.transfer(frame(0x35, DATA))
    nd = await p.transfer(OWN, other=frame(0x35, DATA))
    assert nd == frame(0x35, DATA)
    await p.transfer(IDLE)


SCENES = (ask, classes, overlaps, power_up, wrong_check, wrong_count, missing_end, not_fetched, values, commands,
          slow_computer, sel_low, other_node)


# ---------------------------------------------------------------------------------------------------- wrong nodes
class DrivesHigh(Node):
    def set_nd(self, bit):
        self.side.drive(self.ND, bit)


class HighBeforeLow(Node):
    def set_nd(self, bit):                                       # 20 ns of high before each low; the wire does not show it
        self.side.drive(self.ND, None if bit else 1)
        if not bit:
            cocotb.start_soon(self.pull())

    async def pull(self):
        await Timer(20, "ns")
        super().set_nd(0)


class DrivesP5(Node):
    def set_nd(self, bit):
        super().set_nd(bit)
        self.side.drive(5, bit)


class MsbAnswer(Node):
    def bit_of(self, data, i):
        return data[i // 8] >> 7 - i % 8 & 1


class MsbRequest(Node):
    def whole(self, bits):
        return [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, 64, 8)]


class LooksAtRise(Node):
    async def ck_falls(self):
        while True:
            await self.level(self.CK, 0)
            await self.level(self.CK, 1)
            if self.open:
                self.bits.append(self.side.level(self.PD))


class MarkEndsEarly(Node):
    def note(self):                                              # at the SEL fall
        self.set_nd(1)
        return super().note()


class MarkFlickers(Node):
    async def end(self, noted):                                  # no mark from 25 to 30 us after the SEL rise
        await super().end(noted)
        for t, bit in ((25, 1), (30, 0)) if self.ready else ():
            await self.until(self.rise + t * US)
            self.set_nd(bit)


class ReadsNdBack(Node):
    def note(self):                                              # takes any low ND at the SEL fall for its own mark
        if self.side.level(self.ND) == 0:
            self.ready = self.ready or self.frame((self.values, self.answer))
        return super().note()


class Mod256(Node):
    def frame(self, noted):
        body = [noted[0][0], *noted[1]]
        return body + [sum(body) % 256]


class NoA0(Node):
    def judge(self, count, bits, answered, noted):
        return super().judge(count, bits, False, noted)


class A0Last(Node):
    def judge(self, count, bits, answered, noted):
        report, own = super().judge(count, bits, False, noted)
        return report + ([0xA0] if answered and count == 64 else []), own


class AnswersBroadcast(Node):
    def judge(self, *a):
        report, own = super().judge(*a)
        return report, own or report[-9:-7] == [0x90, 3]


class AnswersGroup(Node):
    def judge(self, *a):
        report, own = super().judge(*a)
        return report, own or report[-9:-7] == [0x90, 2]


class MaskZeroFitsAll(Node):
    def kind(self, x, own, group, mask):
        return super().kind(x, own, group, mask) or (2 if x and x & mask == group & mask else 0)


class GroupFirst(Node):
    def kind(self, x, own, group, mask):
        return 2 if mask and x not in (0, 255) and x & mask == group & mask else super().kind(x, own, group, mask)


class GroupNotMasked(Node):
    def kind(self, x, own, group, mask):
        kind = super().kind(x, own, group, mask)
        return 0 if kind == 2 and x & mask != group else kind


class ZeroIsOwn(Node):
    def kind(self, x, own, group, mask):
        return 1 if x == own else super().kind(x, own, group, mask)


class ReportsOthers(Node):
    def judge(self, count, bits, answered, noted):
        report, own = super().judge(count, bits, answered, noted)
        return report or [0x90, 0, *self.whole(bits)[:7]], own


class CheckFF(Node):
    def judge(self, count, bits, answered, noted):               # an end-around carry: FF passes for 00
        if count == 64 and self.whole(bits)[7] == 0xFF and self.check(self.whole(bits)[:7]) == 0:
            bits = bits[:56] + [0] * 8
        return super().judge(count, bits, answered, noted)


class SixBitCount(Node):
    def judge(self, count, bits, answered, noted):
        return super().judge(count if count % 64 else 64, bits, answered, noted)


class CountStops(Node):
    def judge(self, count, bits, answered, noted):               # the clocks behind the 64th are not seen
        return super().judge(min(count, 64), bits, answered, noted)


class RepeatsLostAnswer(Node):
    async def end(self, noted):
        lost = self.sending if len(self.bits) != 64 else None
        await super().end(noted)
        self.ready = self.ready or lost


class Keeps65(Node):
    async def ck_rises(self):
        self.t_bit, wait = 0, self.t_bit
        while True:
            await self.level(self.CK, 0)
            await self.level(self.CK, 1)
            i, self.rises = self.rises, self.rises + 1
            await Timer(wait, "ps")
            if self.open and self.sending:
                self.set_nd(self.bit_of(self.sending, i % 64))


class ReportsLateRise(Node):
    async def missing_end(self, fall):
        await super().missing_end(fall)
        self.tell([0xE2, len(self.bits)], now(), 500)


class NoE3(Node):
    async def missing_end(self, fall):
        self.set_nd(1)
        await self.level(self.SEL, 1)


class NoMarkInAnswer(Node):
    def judge(self, count, bits, answered, noted):
        report, own = super().judge(count, bits, answered, noted)
        return report, own and not answered


class OldBytes(Node):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.answer = [0xFF] * 6


class ForgetsBytes(Node):
    def frame(self, noted):
        self.answer = [0] * 6                                    # the bytes serve only once
        return super().frame(noted)


class NewValues(Node):
    def note(self):
        if self.ready:
            self.ready = self.frame((self.values, self.answer))  # the values of the fetch
        return super().note()


class NotNoted(Node):
    async def end(self, noted):
        await Timer(1, "us")                                     # a command that waited is done first
        await super().end((self.values, self.answer))


class Hasty(Node):
    async def commands(self):
        while True:
            c = await self.pc.take()
            rest = [await self.pc.take() for _ in range({0x01: 3, 0x02: 6}.get(c, 0))]
            self.tell(self.do(c, rest), now(), 500)


class KeepsNewGroup(Node):
    def do(self, c, rest):
        if c == 1 and rest[0] in (0, 255):
            self.values = self.values[0], *rest[1:]
        return super().do(c, rest)


class DropsOneByte(Node):
    def do(self, c, rest):
        report = super().do(c, rest)
        return report + [b for r in rest for b in (0xE5, r)] if report[0] == 0xE5 else report


class NoWait(Node):
    async def level(self, pin, level, end=None):                 # power-up with SEL low is taken for a transfer
        if pin == self.SEL and level == 1 and not hasattr(self, "began"):
            self.began = True
            return True
        return await super().level(pin, level, end)


class Blocked(Node):
    async def end(self, noted):                                  # hands its report over before it does the mark
        report, _ = self.judge(len(self.bits), self.bits, self.sending is not None, noted)
        await self.pc.give(report)
        self.tell = lambda *a: None
        await super().end(noted)
        del self.tell


# name: the statement that the message must name before its first colon, the scene, the class, its times
FAULTS = {
    "drives high": ("R1", ask, DrivesHigh, {}), "20 ns of high": ("R1", ask, HighBeforeLow, {}),
    "drives P5": ("section 1", ask, DrivesP5, {}), "bit early": ("R4", ask, Node, dict(bit=199)),
    "bit late": ("R4", ask, Node, dict(bit=501)), "MSB first out": ("R7", ask, MsbAnswer, {}),
    "MSB first in": ("R3", ask, MsbRequest, {}), "looks at CK rise": ("R3", ask, LooksAtRise, {}),
    "mark early": ("R5", ask, Node, dict(mark=5.9)), "mark late": ("R5", ask, Node, dict(mark=40.1)),
    "mark ends early": ("R6", ask, MarkEndsEarly, {}), "mark flickers": ("R6", ask, MarkFlickers, {}),
    "takes another mark for its own": ("R13", other_node, ReadsNdBack, {}), "release early": ("R7", ask, Node, dict(release=2.9)),
    "release late": ("R7", ask, Node, dict(release=4.6)), "check mod 256": ("R7", ask, Mod256, {}),
    "no A0": ("R8", ask, NoA0, {}), "A0 last": ("R8", ask, A0Last, {}),
    "answers broadcast": ("R9", classes, AnswersBroadcast, {}), "answers group": ("R10", classes, AnswersGroup, {}),
    "group not masked": ("R10", classes, GroupNotMasked, {}), "mask 00 fits all": ("R11", overlaps, MaskZeroFitsAll, {}),
    "group before own": ("R12", overlaps, GroupFirst, {}), "00 is own": ("R2", power_up, ZeroIsOwn, {}),
    "reports others": ("R13", classes, ReportsOthers, {}), "check FF for 00": ("R14", wrong_check, CheckFF, {}),
    "six-bit count": ("R15", wrong_count, SixBitCount, {}), "count stops at 64": ("R15", wrong_count, CountStops, {}),
    "repeats lost answer": ("R15", wrong_count, RepeatsLostAnswer, {}),
    "65th clock ignored": ("section 4.2", wrong_count, Keeps65, {}), "gives up early": ("R16", missing_end, Node, dict(lost=299)),
    "gives up late": ("R16", missing_end, Node, dict(lost=401)), "no E3": ("R16", missing_end, NoE3, {}),
    "reports the late rise": ("R16", missing_end, ReportsLateRise, {}), "drops early": ("R17", not_fetched, Node, dict(drop=999)),
    "drops late": ("R17", not_fetched, Node, dict(drop=1101)), "no mark in an answer": ("R18", ask, NoMarkInAnswer, {}),
    "bytes not 00 at first": ("R19", power_up, OldBytes, {}), "bytes serve once": ("R19", ask, ForgetsBytes, {}),
    "values of the fetch": ("R20", values, NewValues, {}), "values after a command": ("R13", values, NotNoted, {}),
    "command at once": ("R21", values, Hasty, {}), "SETUP 00 taken": ("R22", commands, KeepsNewGroup, {}),
    "drops one byte": ("R22", commands, DropsOneByte, {}), "SEL low is a transfer": ("section", sel_low, NoWait, {}),
    "computer holds up the wires": ("R5", slow_computer, Blocked, {}),
}


# ---------------------------------------------------------------------------------------------------- tests
async def meet(dut, scene, make=Node, **times):
    """One scene between a new partner and a new node; ends both."""
    a, b = wires.start(dut)
    await Timer(1, "us")
    pc = wires.Computer()
    p = Partner(a, pc, (dut.b_oe, dut.b_out), sel=int(scene is not sel_low))
    await Timer(1, "us")
    node = make(b, pc, **times)
    try:
        await scene(p)
        await p.finish(quiet=100)
    finally:
        p.stop()
        node.stop()
        await pc.stop()
    return p


@cocotb.test()
async def test_example_1(dut):
    """The first example of the text, bit by bit on both wires."""
    async def scene(p):
        await p.command(0x01, 0x23, 0x40, 0xF0)
        await p.command(0x02, 0x10, 0x32, 0x54, 0x76, 0x98, 0xBA)
        nd = await p.transfer("11000100 01111011 10110101 01111101 11110111 10000000 01000000 10000110")
        assert nd == [0xFF] * 8 and p.request == wire_bits([0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02, 0x61])
        nd = await p.transfer([0] * 8)
        assert p.nd == wire_bits("11000100 00001000 01001100 00101010 01101110 00011001 01011101 11000001")
        assert nd == [0x23, 0x10, 0x32, 0x54, 0x76, 0x98, 0xBA, 0x83]
        await p.reports()
        assert list(p.pc.got) == [0x81, 0x82, 0x90, 0x01, 0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02, 0xA0]
    await meet(dut, scene)


@cocotb.test()
async def test_example_2(dut):
    """The second example of the text: a group request, no answer."""
    async def scene(p):
        await p.command(0x01, 0x23, 0x40, 0xF0)
        nd = await p.transfer("01010010 00000000 11111111 00000001 10000000 10101010 01010101 11010011")
        assert nd == [0xFF] * 8 and p.request == wire_bits([0x4A, 0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA, 0xCB])
        await p.reports()
        assert list(p.pc.got) == [0x81, 0x90, 0x02, 0x4A, 0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA]
    await meet(dut, scene)


@cocotb.test()
async def test_right_node(dut):
    """Every scene, the wrong frames of the partner included, with a node in the middle of its times."""
    for scene in SCENES:
        await meet(dut, scene)


@cocotb.test()
async def test_fastest_and_slowest_node(dut):
    """Every time of the node at one end of what the text allows, then at the other."""
    for times in (FASTEST, SLOWEST):
        await meet(dut, every_time, **times)


@cocotb.test()
async def test_ends_of_the_partner(dut):
    """The partner at both ends of its times, against the fastest and the slowest node."""
    async def scene(p):
        await p.command(*SETUP, *ANSWER)
        for times in (SHORTEST, LONGEST, {**SHORTEST, "low": 860}, {**LONGEST, "low": 740}, SHORTEST):
            await p.transfer(OWN, times=times)
        await p.transfer(IDLE)
    for node in (FASTEST, SLOWEST):
        await meet(dut, scene, **node)


@cocotb.test()
async def test_wrong_nodes_are_caught(dut):
    """Each node of FAULTS breaks one thing; the partner must notice it and name the statement."""
    missed = []
    for name, (rule, scene, make, times) in FAULTS.items():
        try:
            await meet(dut, scene, make, **times)
            missed.append(f"{name}: not noticed")
        except AssertionError as e:
            said = str(e)
            dut._log.info(f"{name}: {said}")
            if rule not in said.split(":")[0]:
                missed.append(f"{name}: {rule} expected, the partner said: {said}")
    assert not missed, "; ".join(missed)
    dut._log.info(f"{len(FAULTS)} wrong nodes caught, {now() / US:.0f} us of simulation so far")
