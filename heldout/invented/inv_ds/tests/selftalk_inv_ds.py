# inv_ds 의 두 모형을 칩 없이 맞붙여 서로의 해석을 맞춰 보고, 일부러 틀리게 한 노드를 판정기가 잡는지 확인하는 시험
"""The two models of inv_ds against each other on tb_wires.v.

First the exchanges that must go well, the wrong frames of the partner and the dropped commands, with a quick node and with
the slowest one that the text allows. Then one node for each statement that breaks just this statement: the partner (or the
computer's side of it, Talk) has to notice it and to name the statement."""
import re

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_ds import ND, NS, PD, Node, now
from partner_inv_ds import PS, Answer, Partner, Step, Talk, error, exchange, frame

SLOWEST = dict(lag=999, slip=lambda k: 100 if k % 2 else -100, think=239, pace=100)
B7 = 0xB7

# section 7, the last column of the tables
EXAMPLE_1 = """SSDDSSSD DSSSDDDD DDSSSSSS SDDSSSSS DSSDDSDD SDDDSSSS DDDDSSSS DSSDDSDD
               SDSSSSSS DSSDDSDD DSSSSSDS DSSSSSDS DSSSSSSS SSSSSSSS SSSSSSSS DSSDSSSD"""
ANSWER_1 = """DDDDSSSD DSSSSDDD SSSDDSDD DSDDDDSS SSSSSSSS SSDSSSDS SSDSSSDS SSSSSSSS
              SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS DSSDDDDD"""
ANSWER_2 = """DDSSSSSS SSSSSSDS SSSDDSDD DSSSSSDD DSSSSSSS DSSSSSSS SSSSSSSS SSSSSSSS
              SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SSSSSSSS SDSSSSDS"""


async def talk_with(dut, make=Node, **how):
    a, b = wires.start(dut)
    await Timer(1, "us")                    # the simulator needs a moment before the wires have a level
    pc = wires.Computer()
    partner = Partner(a)
    make(b, pc, **how)
    await partner.ready()
    return Talk(partner, pc, pc.raw)


def good_steps():
    """Requests and answers of all kinds, at the ends of what the partner may do."""
    return [exchange(0x00),
            exchange(0x7F, [B7], [B7, B7], wait=10, slip=lambda k: 100 if k % 2 else -100),
            exchange(0x01, [1, 1, 2, 2, 2, B7, B7, 3], [9] * 64, wait=50, slip=lambda k: -100 if k % 2 else 100),
            exchange(0x2A, [0x5A] * 64, range(13), wait=50, slip=lambda k: 100),
            exchange(0x55, range(1, 14), [0, 0, 0, 1], wait=10, slip=lambda k: -100, more=2),
            exchange(0x10, [0x7F], data=frame(0x90, [5, 5, 5, B7, 1, 6, B7, 2, B7], fill=[B7, 0, 9]),
                     report=[6, 0x10, 6, 5, 5, 5, 6, B7, B7])]


def wrong_steps():
    """One wrong frame of the partner for each error, and the first one that is right again."""
    right = frame(0xB3, [7])
    return [exchange(0x33, data=None, report=error(4)),
            exchange(0x33, data=right, wait=52.1, report=error(4)),
            exchange(0x33, data=right, wait=0.2, report=error(5)),
            exchange(0x33, data=right, wait=8.9, report=error(5)),
            exchange(0x33, data=right, pulse=[(4, PS, 1), (9.5, PS, 0)], report=error(5)),
            exchange(0x33, data=right, stop=1, report=error(6)),
            exchange(0x33, data=right, stop=127, report=error(6)),
            exchange(0x33, data=right, pause=(127, 4.1), report=error(6)),
            exchange(0x33, data=frame(0x33, [B7], n=14, check=0xFF), report=error(7)),
            exchange(0x33, data=frame(0x33, [B7]), report=error(8)),
            exchange(0x33, data=frame(0xB3, [7], n=14), report=error(8)),
            exchange(0x33, data=frame(0xB3, [B7, 3]), report=error(9)),
            exchange(0x33, data=frame(0xB3, [B7, 0, 7]), report=error(9)),
            exchange(0x33, data=frame(0xB3, [B7, 64, 7, 8]), report=error(9)),
            exchange(0x33, data=frame(0xB3, [B7, 0x81, 7]), report=error(9)),
            exchange(0x33, data=frame(0xB3, [7], n=0x71), report=error(8)),
            exchange(0x33, data=right, pulse=[(2, PD, 1), (8, PD, 0)], wait=25, report=error(5)),
            exchange(0x33, data=right, stop=16, down=19.8, report=error(6)),
            exchange(0x33, data=right, wait=8.9, more=128, report=error(5)),
            Step([0x50], report=error(1)),
            exchange(0x33, [4], [7])]


def dropped_steps():
    """Commands that give no frame, one behind the other, and a good one at the end."""
    return [Step([0x50], report=error(1)),
            Step([0xFF], report=error(1)),
            Step([0x51, 0x80, 0], report=error(2)),
            Step([0x51, 0x00, 0x41] + 65 * [0x51], report=error(2)),
            Step([0x51, 0x00, 14, *range(14)], report=error(3)),
            Step([0x51, 0x00, 8, B7, 1, B7, 2, B7, 3, 4, 5], report=error(3)),
            Step([0x51, 0x80, 14, *range(14)], report=error(2)),
            Step([0x52], report=error(1), hold=300),
            exchange(0x65, [], [6]),
            exchange(0x66, [1, 2, 3], [4, 5], slow={1: 300, 2: 100, 4: 700})]


@cocotb.test()
async def test_examples(dut):
    """Section 7: the bytes, and the wire that changes for each bit."""
    talk = await talk_with(dut)
    await talk.run([
        Step("51 21 0A 01 02 05 05 05 05 05 B7 C0 C0", "21 0A 01 02 B7 05 05 B7 01 B7 C0 C0 00 00 00 E1",
             Answer("A1 05 B7 14 00 3C 3C 00 00 00 00 00 00 00 00 EA", wait=25), "06 21 16" + 20 * " 00" + " 3C 3C"),
        Step("51 00 00", 16 * "00 ", Answer("80 03 B7 40 FF 00 00 00 00 00 00 00 00 00 00 7C", wait=12), "15 07")])
    await talk.end()
    for r, asked, answered in zip(talk.partner.requests, (EXAMPLE_1, 128 * "S"), (ANSWER_1, ANSWER_2)):
        assert r.wires == re.sub(r"\s", "", asked), r.wires
        assert r.answer.wires == re.sub(r"\s", "", answered), r.answer.wires


@cocotb.test()
async def test_good_exchanges(dut):
    talk = await talk_with(dut)
    await talk.run(good_steps())
    await talk.end()


@cocotb.test()
async def test_wrong_answers(dut):
    talk = await talk_with(dut)
    await talk.run(wrong_steps())
    await talk.end()


@cocotb.test()
async def test_dropped_commands(dut):
    talk = await talk_with(dut)
    await talk.run(dropped_steps())
    await talk.end()


@cocotb.test()
async def test_slowest_node(dut):
    """The latest starts, the largest shifts of the bits and the latest reports that the text allows are no fault."""
    talk = await talk_with(dut, **SLOWEST)
    good, wrong, dropped = good_steps(), wrong_steps(), dropped_steps()
    await talk.run([good[1], wrong[0], dropped[0], wrong[2], wrong[6], dropped[2], wrong[9], good[5]])
    await talk.end()


@cocotb.test()
async def test_slow_computer(dut):
    """5.1: a request waits until the computer has the report before it, and no frame waits for the computer."""
    talk = await talk_with(dut)

    async def hold():
        while len(talk.partner.requests) < 1:
            await Timer(1, "us")
        await Timer(80, "us")
        await talk.hold(900)
    cocotb.start_soon(hold())
    await talk.run([exchange(1, [1], [2]), exchange(2, [], range(9))])
    assert talk.partner.requests[1].t0 > talk.free
    await talk.end()


# ---- nodes that do one thing wrong
class OpenDrain(Node):
    """R1: drives low only and lets go for high."""
    async def send(self, bits):
        side, drive = self.side, self.side.drive
        side.drive = lambda pin, level: drive(pin, level or None)
        z = await super().send(bits)
        side.drive = drive
        return z


class LetsGo(Node):
    """R1: lets its wires go after the first frame."""
    async def answer(self, z, code):
        self.side.drive(ND, None)
        return await super().answer(z, code)


class HighFirst(Node):
    """R1: the wires do not rest low after power-up."""
    def start(self):
        self.side.drive(ND, 0)
        self.side.drive(NS, 1)


class Blink(Node):
    """5.1: ND is high for a moment before the first frame."""
    def start(self):
        super().start()
        cocotb.start_soon(self.blink())

    async def blink(self):
        await Timer(300, "ns")
        self.side.drive(ND, 1)
        await Timer(300, "ns")
        self.side.drive(ND, 0)


class LateLow(Node):
    """5.1: drives ND low only 1005 us after its start."""
    def start(self):
        self.side.drive(NS, 0)
        cocotb.start_soon(self.later())

    async def later(self):
        await Timer(1005, "us")
        self.side.drive(ND, 0)


class Trespasser(Node):
    """R1: holds the partner's wire low while it rests."""
    def start(self):
        super().start()
        self.side.drive(PD, 0)


class BothWires(Node):
    """R2: the strobe wire changes for every bit, also when the data wire does."""
    async def send(self, bits):
        t0, level = now(), 0
        for k, bit in enumerate(bits):
            await self.until(t0 + 1600 * k)
            level ^= 1
            self.side.drive(ND, bit)
            self.side.drive(NS, level)
        return now()


class NoReturn(Node):
    """R4: leaves a high pair high."""
    async def close(self, t0):
        pass


class DataFirst(Node):
    """R4: takes the data wire low before the strobe wire."""
    async def close(self, t0):
        await self.until(t0 + 204_800)
        self.side.drive(ND, 0)
        await self.until(t0 + 205_600)
        self.side.drive(NS, 0)


class LongFrame(Node):
    """R5: one byte too many."""
    async def send(self, bits):
        return await super().send(bits + 8 * [0])


class ShortFrame(Node):
    """R5: one bit too few."""
    async def send(self, bits):
        return await super().send(bits[:127])


class HighBitFirst(Node):
    """R6: the field in the order of the other bytes."""
    def bits(self, data):
        return [int(c) for b in data for c in f"{b:08b}"]


class Modulo256(Node):
    """R7."""
    def check(self, data):
        return sum(data) % 256


class PlainLength(Node):
    """R8: H1 is the length of the payload."""
    def frame(self, code, field):
        data = [code, len(self.expand(list(field)))] + field + (13 - len(field)) * [0]
        return data + [self.check(data)]


class OldFill(Node):
    """R8: what is left of the frame before stands behind the field."""
    old = 13 * [0]

    def frame(self, code, field):
        self.old = (field + self.old[len(field):])[:13]
        data = [code, len(field)] + self.old
        return data + [self.check(data)]


class FromFour(Node):
    """R9: a run of three stays as it is."""
    def squeeze(self, payload):
        return payload if payload == [6, 6, 6] else super().squeeze(payload)


class MarkAsItIs(Node):
    """R10: one byte B7 stays as it is."""
    def squeeze(self, payload):
        return payload if payload == [B7] else super().squeeze(payload)


class CutsLong(Node):
    """R11: cuts a coded payload that is too long."""
    def squeeze(self, payload):
        return super().squeeze(payload)[:13]


class AnyCode(Node):
    """R12: sends a request with a CODE of 80 or more."""
    async def report(self, data, c=None):
        await (self.ask(0x80, []) if data == [0x15, 2] else super().report(data, c))


class Forgiving(Node):
    """R13: says nothing about a wrong start byte."""
    async def report(self, data, c=None):
        if data != [0x15, 1]:
            await super().report(data, c)


class NoQuiet(Node):
    """R14: does not look at PD and PS before a request."""
    def last_change(self):
        return -self.QUIET


class OwnDecision(Node):
    """R14: counts the 100 us from its decision that the answer is too short, not from the last change."""
    decided = None

    async def answer(self, z, code):
        got = await super().answer(z, code)
        self.decided = now() if got[0] == [0x15, 6] else None
        return got

    def last_change(self):
        return self.decided or super().last_change()


class AnyCheck(Node):
    """R20: takes every check for right."""
    def judge(self, bits, code):
        data = self.bytes(bits)
        return super().judge(self.bits(data[:15] + [sum(data[:15]) % 255]), code)


class AnyHeader(Node):
    """R21: takes every H0 for right."""
    def judge(self, bits, code):
        return super().judge(bits, self.bytes(bits)[0] - 0x80)


class AnyCount(Node):
    """R22: a triple may be a count of 0."""
    def expand(self, field):
        return [] if field == [B7, 0, 7] else super().expand(field)


class AnswerCode(Node):
    """R23: gives the CODE of the answer."""
    async def report(self, data, c=None):
        await super().report([6, data[1] | 0x80] + data[2:] if data[0] == 6 else data, c)


class TwoReports(Node):
    """6.2: reports a missing answer twice."""
    async def report(self, data, c=None):
        await super().report(data, c)
        if data == [0x15, 4]:
            await super().report(data, c)


class Babbler(Node):
    """6.2: after its first exchange it reports error 01 for ever and takes no byte."""
    async def ask(self, code, field):
        await super().ask(code, field)
        while True:
            await self.pc.give([0x15, 1])


class Stuck(Node):
    """6.1: after its first exchange it takes no byte any more."""
    async def ask(self, code, field):
        await super().ask(code, field)
        await Timer(100, "ms")


class QuietFirst(Node):
    """R24: takes no byte of the next command before PD and PS are quiet again."""
    async def ask(self, code, field):
        await super().ask(code, field)
        while now() < self.last_change() + self.QUIET:
            await Timer(1, "us")


class ForgetsDropped(Node):
    """5.1: does not wait until the computer has the report of a dropped command."""
    async def report(self, data, c=None):
        await super().report(data, c)
        if data == [0x15, 1]:
            self.said -= 2


class SecondTry(Node):
    """5.1: sends a request again that got no answer."""
    async def answer(self, z, code):
        got = await super().answer(z, code)
        if got[0] == [0x15, 4]:
            await self.quiet()
            z = await self.send(self.bits(self.frame(code, [])))
            got = await super().answer(z, code)
        return got


class TooSoon(Node):
    """R24: reports a header that is wrong before the frame has ended."""
    async def answer(self, z, code):
        while len(self.heard) < 40:
            await Timer(1, "us")
        return [0x15, 8], now()


class DoesNotWait(Node):
    """5.1: starts a request although the computer has not yet read the last report."""
    async def quiet(self):
        self.said = 0
        await super().quiet()


RIGHT = frame(0xB3, [7])
X = 0x33
FAULTS = {
    "R1_open_drain": (OpenDrain, {}, "R1", [exchange(X, [1])]),
    "R1_lets_go": (LetsGo, {}, "R1", [exchange(X, [1])]),
    "R1_high_first": (HighFirst, {}, "R1", [exchange(X)]),
    "R1_drives_PD": (Trespasser, {}, "R1", [exchange(X)]),
    "5_1_high_before_the_frame": (Blink, {}, "5.1", [exchange(X)]),
    "5_1_late_low": (LateLow, {}, "5.1", [exchange(X)]),
    "R2_both_wires": (BothWires, {}, "R2", [exchange(X, [1])]),
    "R3_late_bit": (Node, dict(slip=lambda k: 120 if k == 77 else 0), "R3", [exchange(X, [1])]),
    "R3_drift": (Node, dict(slip=lambda k: k), "R3", [exchange(X, [1])]),
    "R4_no_return": (NoReturn, {}, "R4", [exchange(0x21, [], [1])]),
    "R4_data_first": (DataFirst, {}, "R4", [exchange(0x21, [], [1])]),
    "R4_late_return": (Node, dict(slip=lambda k: 200 if k == 128 else 0), "R4", [exchange(0x21, [], [1])]),
    "R5_long_frame": (LongFrame, {}, "R5", [exchange(0x20, [], [1])]),
    "R5_short_frame": (ShortFrame, {}, "R5", [exchange(X, [1])]),
    "R6_high_bit_first": (HighBitFirst, {}, "R6", [exchange(X, [1])]),
    "R7_modulo_256": (Modulo256, {}, "R7", [exchange(X, [0xFF])]),
    "R7_and_a_short_answer": (Modulo256, {}, "R7", [exchange(X, [0xFF], data=RIGHT, stop=1, report=error(6))]),
    "R8_plain_length": (PlainLength, {}, "R8", [exchange(X, [1, 1, 1, 1])]),
    "R8_old_fill": (OldFill, {}, "R8", [exchange(X, [1, 2]), exchange(X, [1])]),
    "R9_from_four": (FromFour, {}, "R9", [exchange(X, [6, 6, 6])]),
    "R10_mark_as_it_is": (MarkAsItIs, {}, "R10", [exchange(X, [B7])]),
    "R11_cuts_long": (CutsLong, {}, "R11", [Step([0x51, X, 14, *range(14)], report=error(3))]),
    "R12_any_code": (AnyCode, {}, "R12", [Step([0x51, 0x80, 0], report=error(2))]),
    "R13_forgiving": (Forgiving, {}, "R13", [Step([0x50], report=error(1))]),
    "R14_no_quiet": (NoQuiet, {}, "R14", [exchange(X), exchange(X)]),
    "R14_own_decision": (OwnDecision, dict(lag=10), "R14", [exchange(X, data=RIGHT, stop=16, down=19.8, report=error(6)),
                                                            exchange(X)]),
    "R15_late_start": (Node, dict(lag=1010), "R15", [exchange(X)]),
    "R16_window_too_small": (Node, dict(MISSING=45_000), "R16", [exchange(X, wait=50, rule="R16")]),
    "R17_window_too_long": (Node, dict(MISSING=60_000), "R17", [exchange(X, data=RIGHT, wait=52.1, report=error(4))]),
    "R18_early_taken": (Node, dict(EARLY=0), "R18", [exchange(X, data=RIGHT, wait=8.9, report=error(5))]),
    "R19_waits_too_long": (Node, dict(GAP=6_000), "R19", [exchange(X, data=frame(0xB3, [7, 4]), stop=127, report=error(6))]),
    "R20_any_check": (AnyCheck, {}, "R20", [exchange(X, data=frame(0xB3, check=0), report=error(7))]),
    "R21_any_header": (AnyHeader, {}, "R21", [exchange(X, data=frame(0xB2), report=error(8))]),
    "R22_count_0": (AnyCount, {}, "R22", [exchange(X, data=frame(0xB3, [B7, 0, 7]), report=error(9))]),
    "R23_answer_code": (AnswerCode, {}, "R23", [exchange(X)]),
    "R24_late_report": (Node, dict(think=400), "R24", [exchange(X)]),
    "R24_slow_bytes": (Node, dict(pace=130), "R24", [exchange(X, [], range(12))]),
    "R24_too_soon": (TooSoon, {}, "R24", [exchange(X, data=frame(0xB2), report=error(8))]),
    "R24_quiet_first": (QuietFirst, {}, "R24", [exchange(X, data=RIGHT, wait=8.9, more=128, report=error(5)),
                                                Step([0x50], report=error(1))]),
    "6_1_stuck": (Stuck, {}, "6.1", [exchange(X), exchange(X, [1, 2, 3])]),
    "6_2_two_reports": (TwoReports, {}, "6.2", [exchange(X, data=None, report=error(4))]),
    "6_2_for_ever": (Babbler, {}, "6.2", [exchange(X), exchange(X, [1, 2, 3])]),
    "5_1_second_try": (SecondTry, {}, "5.1", [exchange(X, data=None, report=error(4))]),
    "5_1_forgets_dropped": (ForgetsDropped, {}, "5.1", [Step([0x50], report=error(1), hold=300), exchange(X)]),
}


def notices(fault, make, how, statement, steps):
    """A test in which the node does one thing wrong: the message has to name the statement."""
    async def test(dut):
        node = type(fault, (make,), {k: v for k, v in how.items() if k.isupper()})
        noticed = None
        try:
            talk = await talk_with(dut, node, **{k: v for k, v in how.items() if not k.isupper()})
            await talk.run(steps)
            await talk.end()
        except AssertionError as e:
            noticed = str(e)
        assert noticed, f"nobody noticed the fault {fault}"
        cocotb.log.info("noticed: %s", noticed)
        assert re.search(rf"{re.escape(statement)}\b", noticed), f"{fault} was taken for something else: {noticed}"
    return cocotb.test(name=f"test_notices_{fault}")(test)


for name, case in FAULTS.items():
    globals()[f"test_notices_{name}"] = notices(name, *case)


@cocotb.test()
async def test_notices_no_wait(dut):
    """5.1: a node that does not wait until the computer has read its last report."""
    talk = await talk_with(dut, DoesNotWait)

    async def hold():
        while len(talk.partner.requests) < 1:
            await Timer(1, "us")
        await Timer(80, "us")
        await talk.hold(900)
    cocotb.start_soon(hold())
    try:
        await talk.run([exchange(1, [1], [2]), exchange(2)])
    except AssertionError as e:
        assert "5.1" in str(e), e
        cocotb.log.info("noticed: %s", e)
        return
    raise AssertionError("nobody noticed the request that came too soon")
