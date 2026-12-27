# Quadrille(inv_f4) 상대 장치 모형과 노드 모형이 칩 없이 맞붙는 시험. 일부러 틀린 노드들도 여기 있음
"""The two models of protocol inv_f4 talk on tb_wires.v, without the chip.

The first tests let a right node talk, at every speed that the text allows, with every kind of answer. Each class of the
second part is a node that breaks one statement on purpose; the partner has to notice it and to name the statement."""
import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_f4 import CK, DATA, FR, SPEEDS, Node, crc
from node_inv_f4 import now as now_ns
from partner_inv_f4 import (Desk, Partner, broken_off, flipped, good, late, now, other_kind, other_s, raw_answer, silent)


def table(dut, node=Node, **options):
    """The partner, the computer and a node on the same wires."""
    side, other = wires.start(dut)
    pc = wires.Computer()
    partner = Partner(side, moved=dut.b_oe, begun=now())
    Desk(pc.raw, pc.lock, partner)
    node(other, pc, **options)
    return partner


def wrong_answers():
    """At least one of every kind of section 6."""
    return [silent(), late(1, 0x1111), late(9, 0x1111), flipped(3, 0x2222), flipped(39, 0x2222), broken_off(1, 0x3333), broken_off(9, 0x3333),
            other_s(0x4444), other_kind(0x30, 0x5555), other_kind(0x60, 0x5555), raw_answer("all data wires low", lambda s: [0] * 5)]


async def talk(p):
    """Commands of both kinds and lengths from 1 to 32, every kind of wrong answer, give-ups and a slow computer."""
    p.ask([1, 0xA5], good(0xFFFF))
    p.ask([0], silent(), good(0x001E))
    p.ask([3, 1, 2, 3], good(0xA5A5))
    p.ask([2, 0, 255], other_kind(0x30, 0x5555), flipped(17, 0x2222), late(1, 0x1111), silent())
    p.ask([1, 0], good(0x0100))
    p.ask([0], silent(), silent(), silent(), silent())
    p.ask([32, *range(32)], other_s(0x4444), flipped(20, 0x2222), flipped(35, 0x2222), good(0x5A5A))
    last = p.ask([4, 9, 8, 7, 6], good(0x8000), pauses=[0, 300, 0, 0, 150])
    await p.until(lambda: last.last)
    p.desk.taking, p.lost = False, "R24"            # from here on the node may stand still, or go on with the next commands
    for i in range(3):
        p.ask([1, i], good(0x0700 + i))
    await Timer(1200, "us")
    p.desk.taking = True
    p.ask([0], good(0x0001))
    await p.finish()


@cocotb.test()
@cocotb.parametrize(speed=list(SPEEDS))
async def right_node(dut, speed):
    p = table(dut, speed=speed)
    await talk(p)


@cocotb.test()
async def every_wrong_answer(dut):
    """After every kind of wrong answer the node repeats, and one good exchange follows."""
    p = table(dut)
    for i, bad in enumerate(wrong_answers()):
        p.ask([0] if i % 3 else [2, i, 0x33], bad, good(0x0A00 + i))
    for bad in wrong_answers()[::3]:
        p.ask([2, 7, 7], bad, bad, bad, bad)
        p.ask([1, 5], good(0x0B0B))
    await p.finish()


# ---------------------------------------------------------------- nodes that are wrong on purpose
def shift(edges, pins, ns, first=0):
    """The same frame with some of its changes ns later; first: only those from this time on."""
    return [(t + ns if p in pins and t >= first else t, p, v) for t, p, v in edges]


def slower(**changed):
    """A node whose times differ from those of the usual one."""
    class Slower(Node):
        def __init__(self, side, pc):
            super().__init__(side, pc)
            self.o = {**self.o, **changed}
    return Slower


class ClockLate(Node):
    def _edges(self, data):
        return shift(super()._edges(data), [CK], 20)


class ClockLateInAnswer(Node):
    def _edges(self, data):
        return super()._edges(data) if data else shift(super()._edges(data), [CK], 20)


class OneClockMore(Node):
    def _edges(self, data):
        edges = super()._edges(data)
        return edges if data is None else edges + [(90 + 280 * len(data), CK, 1), (120 + 280 * len(data), CK, 0)]


class FrameLong(Node):
    def _edges(self, data):
        return shift(super()._edges(data), [FR], 20, 1)


class DataLate(Node):
    def _edges(self, data):
        return shift(super()._edges(data), DATA, 20)


class DataKept(Node):
    def _edges(self, data):
        return shift(super()._edges(data), DATA, 40, 140 + 280 * len(data)) if data else super()._edges(data)


class DrivesBeforeFrame(Node):
    """It switches its data outputs on, all high, 1 us before the frame."""
    async def _frame(self, edges):
        if (140, DATA[0]) in [(t, p) for t, p, v in edges]:
            for p in DATA:
                self.side.drive(p, 1)
            await Timer(1, "us")
        return await super()._frame(edges)


class DrivesHighInAnswer(Node):
    """It drives the data wires high until the clock runs in the answer frame."""
    def _edges(self, data):
        return super()._edges(data) + ([] if data else [(1, DATA[2], 1), (100, DATA[2], None)])


class DrivesHighAfterAnswer(Node):
    def _edges(self, data):
        return super()._edges(data) + ([] if data else [(1600, DATA[0], 1), (3000, DATA[0], None)])


class FrameLowAtStart(Node):
    async def _ready(self):
        await Timer(5, "us")
        self.side.drive(FR, 0)
        await Timer(40, "ns")
        await super()._ready()


class DataAtStart(Node):
    async def _ready(self):
        self.side.drive(DATA[3], 1)
        await Timer(1, "us")
        self.side.drive(DATA[3], None)
        await super()._ready()


class LetsFrameGo(Node):
    """It releases FR after every frame: the wire stays high, but nobody drives it."""
    async def _frame(self, edges):
        out = await super()._frame(edges)
        self.side.drive(FR, None)
        return out


class ClockHighAfterFrame(Node):
    async def _frame(self, edges):
        out = await super()._frame(edges)
        await Timer(2, "us")
        self.side.drive(CK, 1)
        await Timer(1, "us")
        self.side.drive(CK, 0)
        return out


class TwoAnswerFrames(Node):
    async def _frame(self, edges):
        out = await super()._frame(edges)
        if out and out[0] == 255:
            await Timer(25, "us")
            out = await super()._frame(edges)
        return out


class SequenceKept(Node):
    """S changes with every DATA command, but ZERO does not set it back."""
    toggle = 0

    def _sequence(self, n):
        self.toggle ^= 1 if n else 0
        return self.toggle if n else 0


class SequenceStaysAfterGiveUp(Node):
    lost = False

    def _sequence(self, n):
        s = super()._sequence(n)
        return self.s if n and self.lost else s

    def _report(self, repeats, answer):
        self.lost = repeats is None
        return super()._report(repeats, answer)


class CountKeptInRepeat(Node):
    def _count(self):
        self.old = super()._count() if self.old is None else self.old
        return self.old

    async def _exchange(self, command):
        self.old = None
        return await super()._exchange(command)


class CountFromAnswer(Node):
    """T is set to 0 at the end of the answer frame, not of the ZERO frame."""
    async def _exchange(self, command):
        report = await super()._exchange(command)
        self.zero = self.end if command[0] == 0 else self.zero
        return report


class CountNeedsAnswer(Node):
    """T is set to 0 only by a ZERO frame that was answered well."""
    async def _exchange(self, command):
        self.before = self.zero
        report = await super()._exchange(command)
        self.zero = self.before if report[0] == 0xEE else self.zero
        return report

    def _count(self):
        self.zero, last = self.before, self.zero
        count = super()._count()
        self.zero = last
        return count


class CountFromZero(Node):
    """T starts with 0 at power-on."""
    def _count(self):
        return super()._count() if self.zero is not None else int(now_ns() // 1000)


class CountStops(Node):
    """T stands still while the node waits for the bytes of the computer."""
    async def _command(self):
        start = now_ns()
        command = await super()._command()
        if self.zero is not None:
            self.zero += now_ns() - start
        return command


class CheckHighFirst(Node):
    def _edges(self, data):
        return super()._edges(data[:-2] + data[:-3:-1] if data else None)


class NoCheckOfAnswer(Node):
    def _good(self, answer, s):
        return answer[0] == 0x50 + s


class HalfCheckOfAnswer(Node):
    def _good(self, answer, s):
        return answer[0] == 0x50 + s and crc(answer[:3])[0] == answer[3]


class AnySequence(Node):
    def _good(self, answer, s):
        return answer[0] in (0x50, 0x51) and crc(answer[:3]) == answer[3:]


class AnyKind(Node):
    def _good(self, answer, s):
        return answer[0] & 1 == s and crc(answer[:3]) == answer[3:]


class FiveTries(Node):
    tries = 5


class ThreeTries(Node):
    tries = 3


class RepeatsAddUp(Node):
    """The number of repeats is not set back for the next command."""
    total = 0

    def _report(self, repeats, answer):
        self.total += repeats or 0
        return super()._report(None if repeats is None else self.total, answer)


class CountOfBadAnswer(Node):
    """It reports the Count of the first answer that came, also of a bad one."""
    seen = None

    def _good(self, answer, s):
        self.seen = self.seen or answer
        return super()._good(answer, s)

    def _report(self, repeats, answer):
        seen, self.seen = self.seen, None
        return super()._report(repeats, seen)


class GivesUpWithCount(Node):
    def _report(self, repeats, answer):
        return [0xEE, answer[1], answer[2]] if repeats is None else super()._report(repeats, answer)


class TakesTooLate(Node):
    look = 290                          # 10 ns after the next rise of CK


class TakesTooEarly(Node):
    look = 160                          # 20 ns after the rise of CK


class DoesNotWaitForPayload(Node):
    """It starts with the frame as soon as the first payload byte is there."""
    async def _command(self):
        n = await self.pc.take()
        command = [n] + ([await self.pc.take()] if n else []) + [0] * (n - 1)
        if n > 1:
            cocotb.start_soon(self._rest(command))
        return command

    async def _rest(self, command):
        for i in range(2, len(command)):
            command[i] = await self.pc.take()


class LosesReportBytes(Node):
    """It writes into the output queue without a look whether there is room."""
    async def _reporter(self):
        while True:
            end, report = await self.reports.get()
            self.given.set()
            await self._until(end + 15000)
            self.pc._back += report[:4 - len(self.pc._back)]


class LosesLastByte(Node):
    """Its memory holds 31 payload bytes."""
    async def _exchange(self, command):
        return await super()._exchange(command[:32])


class PayloadBackwards(Node):
    async def _exchange(self, command):
        return await super()._exchange(command[:1] + command[:0:-1])


class RepeatsWithNextPayload(Node):
    """A repeat has the payload of the next command, whose bytes are there already."""
    async def _exchange(self, command):
        self.mine, self.tried = command, 0
        return await super()._exchange(command)

    def _count(self):
        self.tried += 1
        if self.tried > 1 and len(self.mine) > 1 and self.pc._in:
            self.mine[1] = self.pc._in[0]
        return super()._count()


class ForgetsCommands(Node):
    """After a give-up it throws away what waits in the input queue."""
    def _report(self, repeats, answer):
        if repeats is None:
            self.pc._in.clear()
        return super()._report(repeats, answer)


class ReportsTooEarly(Node):
    """After four tries it reports at the end of the last node frame, without a look at the answer."""
    async def _frame(self, edges):
        frame = await super()._frame(edges)
        if not frame:
            self.sent = getattr(self, "sent", 0) + 1
            if self.sent == 4:
                await self.pc.give([0xEE, 0, 0])
        return frame

    async def _exchange(self, command):
        self.sent = 0
        return await super()._exchange(command)


class ZeroCarriesSequence(Node):
    """Its ZERO frames carry the S of the command before in bit 0 of Kind."""
    def _sequence(self, n):
        self.before = self.s
        return super()._sequence(n)

    def _edges(self, data):
        if data and data[0] == 0x60 and self.before:
            data = [0x61] + data[1:-2]
            data = data + crc(data)
        return super()._edges(data)


class TakesLateAnswer(Node):
    """It waits for the start of the answer and takes it, although its end is missing."""
    def _good(self, answer, s):
        nibbles = [x for b in answer for x in (b & 15, b >> 4)]
        while nibbles and nibbles[0] == 15:
            nibbles.pop(0)
        return super()._good(answer, s) or len(nibbles) < 10 and nibbles[:2] == [s, 5]


class ByteTooMany(Node):
    """The report of a give-up has four bytes."""
    def _report(self, repeats, answer):
        return super()._report(repeats, answer) + ([0] if repeats is None else [])


ReadyTooLate = slower(ready=130)
StartsTooLate = slower(start=lambda b: 230 + 10 * b)
AnswerTooEarly = slower(answer=15)
AnswerTooLate = slower(answer=45)
RepeatTooEarly = slower(again=12)
RepeatTooLate = slower(again=110)
ReportTooLate = slower(report=260)

# Which statement the partner has to name for each of them
WRONG = dict(
    ReadyTooLate="R1", FrameLowAtStart="R1", LetsFrameGo="R1", ClockHighAfterFrame="R1", AnswerTooEarly="R1", RepeatTooEarly="R1",
    ClockLate="R2", ClockLateInAnswer="R2", OneClockMore="R2", FrameLong="R2", DataLate="R3", DataKept="R3",
    DataAtStart="R4", DrivesBeforeFrame="R4", DrivesHighInAnswer="R4", DrivesHighAfterAnswer="R4",
    ZeroCarriesSequence="R5", LosesLastByte="R6", PayloadBackwards="R6", ForgetsCommands="R6", CheckHighFirst="R7",
    StartsTooLate="R8", DoesNotWaitForPayload="R8", AnswerTooLate="R9", TwoAnswerFrames="R9",
    RepeatsAddUp="R10", CountOfBadAnswer="R10", TakesTooLate="R10", TakesTooEarly="R10", RepeatTooLate="R11",
    TakesLateAnswer="R12", ThreeTries="R12", NoCheckOfAnswer="R13", HalfCheckOfAnswer="R13", AnySequence="R14", AnyKind="R14",
    RepeatsWithNextPayload="R15", FiveTries="R16", GivesUpWithCount="R16", SequenceKept="R17", SequenceStaysAfterGiveUp="R17",
    CountFromZero="R18", CountFromAnswer="R19", CountStops="R19", CountKeptInRepeat="R20", CountNeedsAnswer="R20",
    ReportsTooEarly="R22", ReportTooLate="R22", ByteTooMany="R23", LosesReportBytes="R24")


def notices(name, why):
    async def test(dut):
        p = table(dut, globals()[name])
        try:
            await talk(p)
        except AssertionError as e:
            dut._log.info(f"{name}: {e}")
            assert str(e).startswith(why + " "), f"the partner should name {why}, but says: {e}"
        else:
            assert False, f"the partner did not notice {name}, which breaks {why}"
    test.__doc__ = globals()[name].__doc__ if globals()[name].__doc__ != Node.__doc__ else None
    return cocotb.test(name="notices_" + name)(test)


for _name, _why in WRONG.items():
    globals()["notices_" + _name] = notices(_name, _why)
