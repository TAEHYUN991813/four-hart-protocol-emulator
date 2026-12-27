# 칩 없이 Tiltpair(inv_fp)의 요청 쪽 모형과 노드 모형을 맞붙이는 시험: 옳은 노드의 양 끝과 일부러 틀린 노드들
"""The partner and the node of Tiltpair talk on tb_wires.v, without the chip.

right_node: nodes that keep to the text, from the fastest to the slowest one, must get through every script.
wrong_node: each of these nodes breaks one statement, and the partner has to notice it and to name that statement."""
import cocotb
import wires
from cocotb.triggers import Timer

from node_inv_fp import HIGH, LOW, NS, START, US, Node, now, slowest, until
from partner_inv_fp import RUN, Frame, Partner, Source, crc11, put

LOAD_1 = bytes.fromhex("5A FF 00 FF 00 00 00 00 80")        # example 1


async def talk(dut, script, node=Node, **habits):
    a, b = wires.start(dut)
    await Timer(1, "us")                    # the wires of tb_wires.v have no level at time 0
    pc = wires.Computer()
    n = node(b, pc, **habits)
    p = Partner(a, pc, xfer=pc.raw, wake=(dut.b_oe, dut.b_out))
    try:
        await script(p, Source(0x7117))
        await p.finish()
    finally:
        pc.task.cancel()
        n.stop()
        p.stop()
        a.drive(0, None)
        a.drive(1, None)
        await Timer(1, "us")


# ---- scripts

async def examples(p, source):
    """Examples 1 and 2 of the text, and a third request that gets the longest answer: a stuffed bit after each six bits."""
    load = p.give(LOAD_1)
    await p.new(Frame(0xF0, 0x3C, bytes.fromhex("0123456789ABCDEF")), load)
    lost = Frame(0xF1, 0x3D, bytes.fromhex("10203040500F0000"))
    await p.new(lost)
    await p.repeat(lost, more=100)
    load = p.give(bytes.fromhex("30 18 0F C0 FC 0F C0 FC 0F"))
    await p.new(Frame(0xF0, 0xFF, b"\xFF" * 8), load, **source.way())


async def loads(p, source):
    """Two loads in the queue, four copies of a request, a restart, and a load whose last byte comes too late."""
    first, second = p.give(source.load()), p.give(source.load(total=255))
    request = source.request(0)
    await p.new(request, first)
    await p.low(5)
    for _ in range(3):
        await p.repeat(request, **source.way())
        await p.low(0.3)
    await p.restart(20)
    await p.new(source.request(0), second, **source.way())
    third = source.load()
    part = p.give(third[:8])
    await p.new(source.request(1), last=third[8])
    await p.repeat(source.request(1), **source.way())
    await p.new(source.request(0), part, **source.way())


async def slow_computer(p, source):
    load = p.give(source.load())
    await p.new(source.request(1), load, hold=320)
    await p.restart(100)
    await p.new(source.request(1), hold=60)


async def pieces(p, source):
    """Two loads in two pieces each, with wrong frames, a repeat and a restart between the pieces, and a request after a long
    rest. The wrong frames are new requests, which the node may not take for good ones before it has judged both checks."""
    first, second, third = p.give(source.load()), source.load(), source.load()
    p.give(second[:3])                              # waits behind the first load until that is used
    good = source.request(0)
    await p.new(good, first, **source.way())
    frame = source.request(1)
    await p.wrong(Frame(frame.kind, frame.tag, frame.payload, total=frame.total ^ 1).bits, 0xE3, "R18", "a wrong payload check",
                  **source.way())
    await p.repeat(good, **source.way())
    frame = source.request(1)
    await p.wrong(Frame(frame.kind, frame.tag, frame.payload, header=frame.header ^ 1).bits, 0xE2, "R16", "a wrong header check",
                  **source.way())
    await p.new(source.request(1), p.give(second[3:]), **source.way())
    p.give(third[:6])
    await p.restart(20)
    await p.new(source.request(0), p.give(third[6:]), more=2000, **source.way())


async def wrong_frames(p, source):
    """Each kind of wrong frame once, with good requests between them."""
    s, load = 0, p.give(source.load())
    last = None
    for bits, byte, statement in wrong_ones(source):
        await p.wrong(bits, byte, statement, "a wrong frame", **source.way())
        if last and byte != 0xE2:
            await p.repeat(last, **source.way())
        else:
            last = source.request(s)
            await p.new(last, load, **source.way())
            s, load = 1 - s, p.give(source.load())
    for bits in no_frames(source):
        await p.silent(bits, "R24", "a wrong start word", **source.way())
        last = source.request(s)
        await p.new(last, load, **source.way())
        s, load = 1 - s, p.give(source.load())


def wrong_ones(source):
    def ends_stuffed(frame):
        return frame.stuffed[-1] == len(frame.bits) - 1

    frame = source.request(0)
    yield Frame(0xF0, 1, frame.payload, header=crc11((0xF0, 1)) ^ 0x8000).bits, 0xE2, "R16"
    yield Frame(0xF0, 1, frame.payload, header=crc11((0xF0, 1)) ^ 0x0001).bits, 0xE2, "R16"
    yield Frame(0xF4, 1, frame.payload).bits, 0xE2, "R17"
    yield Frame(0xF1, 1, bytes(8), total=0xFF).bits, 0xE3, "R18"
    yield Frame(0xF1, 1, frame.payload, header=0, total=0xFF).bits, 0xE2, "R22"
    frame = source.request(1, like=ends_stuffed)
    for place in (frame.stuffed[0], frame.stuffed[-1]):
        yield put(frame.bits, place, frame.bits[place - 1]), 0xE1, "R19"
    yield frame.bits[:-1], 0xE1, "R20"
    yield frame.bits[:32], 0xE1, "R20"
    yield put(frame.bits, frame.bits.index("1", 60), "H"), 0xE1, "R20"
    yield put(frame.bits, frame.bits.index("1", 60), "L"), 0xE1, "R20"
    yield frame.bits[:90] + "-" * 10 + frame.bits, 0xE1, "R20"
    yield frame.bits + "0", 0xE1, "R21"
    yield frame.bits + "1", 0xE1, "R21"
    yield frame.bits * 5, 0xE1, "R21"
    yield Frame(0xF0, 1, frame.payload, header=0).bits + "0", 0xE1, "R22"
    yield Frame(0xF0, 1, frame.payload, total=frame.total ^ 8).bits + "0", 0xE1, "R22"


def no_frames(source):
    frame = source.request(0)
    yield RUN
    yield RUN * 30
    yield frame.bits[:31]
    yield Frame(0xF1, 1, b"\x55\x55\x55\x27\x01\x02\x03\x04", start=0x26).bits
    yield RUN + "1100111" + frame.bits[32:]
    yield put(frame.bits, 26, "H")
    yield put(frame.bits, 29, "L")


SCRIPTS = dict(examples=examples, loads=loads, slow_computer=slow_computer, pieces=pieces, wrong_frames=wrong_frames)


# ---- nodes that keep to the text

def swing(k, pin):
    """Changes that are as far off as they may be, to both sides, and different on the two wires."""
    return 15 * NS if (k + pin) % 2 else -15 * NS


class TakesLate(Node):
    """It leaves bytes in the queue for almost 500 us, although it holds no load."""

    async def _take_loads(self):
        while True:
            while self.load:
                await Timer(1, "us")
            load = []
            while len(load) < 9:
                while not self.pc._in:
                    await Timer(1, "us")
                await Timer(498, "us")
                while self.pc._in and len(load) < 9:
                    load.append(self.pc._in.pop(0))
            self.load = load


@cocotb.test()
@cocotb.parametrize(script=list(SCRIPTS), habits=[
    {}, dict(answer=10, tell=lambda i, n: 0, shift=swing), dict(answer=20, tell=slowest, shift=lambda k, pin: 15 * NS),
    dict(node=TakesLate, answer=20, tell=slowest)])
async def right_node(dut, script, habits):
    await talk(dut, SCRIPTS[script], **habits)


# ---- nodes that do one thing wrong

class Wrong(Node):
    """The statement that a wrong node breaks and the script that shows it."""
    breaks, script = "", "examples"


class KeepsDriving(Wrong):
    breaks = "R5"

    async def send(self, bits, begin):
        await super().send(bits, begin)
        self.side.drive(0, 1)


class DrivesBeforeItsAnswer(Wrong):
    breaks = "R1"

    async def send(self, bits, begin):
        await until(begin - 40 * NS)
        self.side.drive(1, 1)
        await super().send(bits, begin)


class PullsUpInRest(Wrong):
    breaks = "R1"

    async def send(self, bits, begin):
        await super().send(bits, begin)
        await Timer(90, "us")
        self.side.drive(1, 1)
        await Timer(3, "us")
        self.release()


class DrivesDuringARequest(Wrong):
    """It holds N up while the partner sends, wherever the partner holds it up, too."""
    breaks = "R1"

    async def bit(self):
        bit = await super().bit()
        if bit == 0:
            self.side.drive(1, 1)
            await Timer(20, "ns")
            self.release()
        return bit


class AnswersWrongRequests(Wrong):
    breaks, script = "R18", "wrong_frames"

    def fault(self, data):
        fault = super().fault(data)
        return None if fault == 0xE3 else fault


class TooEarly(Wrong):
    breaks = "R2"

    def __init__(self, side, pc):
        super().__init__(side, pc, answer=9.98)


class TooLate(Wrong):
    breaks = "R2"

    def __init__(self, side, pc):
        super().__init__(side, pc, answer=20.02)


class ReportsBeforeItAnswers(Wrong):
    """It waits until the computer has taken its report."""
    breaks, script = "R2", "slow_computer"

    async def send(self, bits, begin):
        while self.reports or self.pc._back:
            await Timer(1, "us")
        await super().send(bits, max(begin, now()))


class SlowBits(Wrong):
    breaks = "R3"

    def __init__(self, side, pc):
        super().__init__(side, pc, shift=lambda k, pin: k * 150)


class OneLateChange(Wrong):
    breaks = "R3"

    def __init__(self, side, pc):
        super().__init__(side, pc, shift=lambda k, pin: 20 * NS if k == 33 and pin == 1 else 0)


class OpenDrain(Wrong):
    """It pulls low and leaves the high level to the pull-up."""
    breaks = "section 2"

    async def send(self, bits, begin):
        side, drive = self.side, self.side.drive
        side.drive = lambda pin, level: drive(pin, 0 if level == 0 else None)
        await super().send(bits, begin)
        side.drive = drive


class ShortRun(Wrong):
    breaks = "R4"

    def pack(self, data):
        return super().pack(data)[2:]


class WrongStartWord(Wrong):
    breaks = "R4"

    def pack(self, data):
        bits = super().pack(data)
        return bits[:31] + [0] + bits[32:]


class OneByteMore(Wrong):
    breaks = "R5"

    def pack(self, data):
        return super().pack([*data, 0x55])


class NoStuffedBitAtTheEnd(Wrong):
    breaks = "R6"

    def pack(self, data):
        bits = super().pack(data)
        return bits[:-1] if len(set(bits[-8:-1])) == 1 else bits


class ForgetsTheStuffedBit(Wrong):
    """It begins to count again after a stuffed bit instead of with it."""
    breaks = "R7"

    def pack(self, data):
        bits, last, count, out = [byte >> i & 1 for byte in data for i in range(7, -1, -1)], 1, 3, []
        for bit in bits:
            last, count = bit, count + 1 if bit == last else 1
            out.append(bit)
            if count == 7:
                out.append(1 - bit)
                last, count = None, 0
        return [0, 1] * 12 + START + out


class HeaderCheckOnTheLeft(Wrong):
    breaks = "R8"

    def build(self, s, load):
        check = Node.header_check
        self.header_check = lambda kind, tag: check(self, kind, tag) << 5
        bits = super().build(s, load)
        del self.header_check
        return bits


class SumModulo256(Wrong):
    breaks = "R9"

    def build(self, s, load):
        self.payload_check = lambda payload: sum(payload) % 256
        bits = super().build(s, load)
        del self.payload_check
        return bits


class SumOf255IsFF(Wrong):
    breaks, script = "R9", "loads"

    def build(self, s, load):
        self.payload_check = lambda payload: sum(payload) % 255 or 255 * any(payload)
        bits = super().build(s, load)
        del self.payload_check
        return bits


class SequenceBitZero(Wrong):
    breaks = "R10"

    def build(self, s, load):
        return super().build(0, load)


class LoadUsedTwice(Wrong):
    breaks = "R12"

    async def good(self, *request):
        load = self.load
        await super().good(*request)
        self.load = load


class NeverUsesALoad(Wrong):
    breaks = "R11"

    def build(self, s, load):
        return super().build(s, None)


class PartOfALoad(Wrong):
    """It fills up a load of which it has got a part."""
    breaks, script = "R12", "loads"

    async def _take_loads(self):
        while True:
            while self.load:
                await Timer(1, "us")
            part = [await self.pc.take() for _ in range(8)]
            self.load = [*part, 0]
            self.load = [*part, await self.pc.take()]


class LateLoad(Wrong):
    """It looks for a load when it starts to answer, not at the end of the request."""
    breaks, script = "R12", "loads"

    async def good(self, kind, tag, payload, end):
        await until(end + 9 * US)
        await super().good(kind, tag, payload, end)


class ReportsTwice(Wrong):
    breaks = "R13"

    def tell_later(self, data, end):
        super().tell_later(data * 2, end)


class ReportsRepeats(Wrong):
    breaks = "R14"

    async def good(self, kind, tag, payload, end):
        if self.memory and self.memory[0] == kind & 1:
            self.tell_later([0x60, tag, *payload], end)
        await super().good(kind, tag, payload, end)


class ComparesContents(Wrong):
    """For it, a request with the same sequence bit is a repeat only if the rest is the same, too."""
    breaks, script = "R15", "loads"

    def is_new(self, s, data):
        new = super().is_new(s, data) or data != self.request
        self.request = data
        return new


class NewAnswerForARepeat(Wrong):
    breaks, script = "R15", "loads"

    async def good(self, kind, tag, payload, end):
        if self.memory and self.memory[0] == kind & 1 and self.load:
            self.memory = kind & 1, self.build(kind & 1, self.load)
        await super().good(kind, tag, payload, end)


class SkipsTheFiveZeros(Wrong):
    breaks, script = "R16", "wrong_frames"

    def is_header(self, kind, tag, check):
        return super().is_header(kind, tag, check & 0x7FF)


class SkipsTheHeaderCheck(Wrong):
    breaks, script = "R16", "wrong_frames"

    def is_header(self, kind, tag, check):
        return check < 0x800


class LooksAtHalfTheKind(Wrong):
    breaks, script = "R17", "wrong_frames"

    def is_kind(self, kind):
        return kind & 0xF0 == 0xF0


class TakesFFForZero(Wrong):
    breaks, script = "R18", "wrong_frames"

    def is_payload(self, payload, check):
        return super().is_payload(payload, 0 if check == 255 else check)


class DropsStuffedBitsUnseen(Wrong):
    breaks, script = "R19", "wrong_frames"

    def is_stuffed(self, bit, last, place):
        return bit in (0, 1)


class DropsTheLastStuffedBitUnseen(Wrong):
    breaks, script = "R19", "wrong_frames"

    def is_stuffed(self, bit, last, place):
        return place == 104 or super().is_stuffed(bit, last, place)


class ReadsOnlyP(Wrong):
    breaks, script = "R20", "wrong_frames"

    async def body(self):
        read, self.read = self.read, lambda: self.side.level(0)
        self.is_end = lambda after: after == 1
        try:
            return await super().body()
        finally:
            self.read = read


class IgnoresTheEnd(Wrong):
    breaks, script = "R21", "wrong_frames"

    def is_end(self, after):
        return True


class TellsEveryFault(Wrong):
    breaks, script = "R22", "wrong_frames"

    def wrong(self, data):
        if data and data[12] != self.payload_check(data[4:12]) and self.fault(data) == 0xE2:
            self.tell_later([0xE3], now())


class TellsThePayloadCheckFirst(Wrong):
    """It tells of a wrong payload check, whatever the bit after it says."""
    breaks, script = "R22", "wrong_frames"

    def is_end(self, after):
        self.ended = super().is_end(after)
        return True

    def fault(self, data):
        fault = super().fault(data)
        return 0xE1 if data and not self.ended and fault != 0xE3 else fault


class RemembersAWrongFrame(Wrong):
    """It takes the sequence bit from a frame whose payload check is wrong."""
    breaks, script = "R23", "wrong_frames"

    def wrong(self, data):
        if data and self.memory:
            self.memory = data[0] & 1, self.memory[1]


class BuildsTheAnswerTooEarly(Wrong):
    """The new answer is in its memory before it has judged the two checks."""
    breaks, script = "R23", "pieces"

    def wrong(self, data):
        if data and self.memory and self.is_new(data[0] & 1, None):
            self.memory = self.memory[0], self.build(data[0] & 1, self.load)


class LosesTheLoad(Wrong):
    breaks, script = "R23", "wrong_frames"

    def wrong(self, data):
        self.load = None


class LosesAPart(Wrong):
    """A wrong frame overwrites the part of a load that it has got."""
    breaks, script = "R23", "pieces"

    async def _take_loads(self):
        self.part = []
        while True:
            while self.load:
                await Timer(1, "us")
            while len(self.part) < 9:
                self.part.append(await self.pc.take())
            self.load, self.part = self.part, []

    def wrong(self, data):
        self.part.clear()


class ReportsAWrongStartWord(Wrong):
    breaks, script = "R24", "wrong_frames"

    def is_start(self, word):
        if word != START:
            self.tell_later([0xE1], now())
        return super().is_start(word)


class ForgivesTheStartWord(Wrong):
    breaks, script = "R24", "wrong_frames"

    def is_start(self, word):
        return word[:7] == START[:7]


class TakesAnyTwoEqualBits(Wrong):
    """Two equal bits begin the start word, and it compares only the six bits after them."""
    breaks, script = "R24", "wrong_frames"

    def is_start(self, word):
        return word[2:] == START[2:]


class SearchesOn(Wrong):
    """It looks for the end of a run and the start word anywhere on the wires, not only after a rest."""
    breaks, script = "R24", "wrong_frames"

    async def start_word(self):
        word = []
        while word[-10:] != [0, 1, *START]:
            word.append(await self.bit())
            if word[-1] in (HIGH, LOW):
                return False
        return True


class NoRestAfterAFault(Wrong):
    """After a broken frame it takes the next fall of P for a new one."""
    breaks, script = "R20", "wrong_frames"

    async def rest(self, us=2):
        return await super().rest(0.2 if us else 0)


class NoReportOfARestart(Wrong):
    breaks, script = "R25", "loads"

    def tell_later(self, data, end):
        if data != [0xB0]:
            super().tell_later(data, end)


class RemembersOverARestart(Wrong):
    breaks, script = "R25", "loads"

    def is_restart(self, us):
        if super().is_restart(us):
            self.tell_later([0xB0], now())
        return False


class RestartTakesTheLoad(Wrong):
    breaks, script = "R26", "loads"

    def is_restart(self, us):
        if super().is_restart(us):
            self.load = None
        return super().is_restart(us)


class RestartTakesAPart(Wrong):
    """A restart clears the part of a load that it has got."""
    breaks, script = "R26", "pieces"
    _take_loads = LosesAPart._take_loads

    def is_restart(self, us):
        if super().is_restart(us):
            self.part.clear()
        return super().is_restart(us)


class StopsAfterALongRest(Wrong):
    """It does not listen any more when the wires have been at rest for 2 ms."""
    breaks, script = "R2", "pieces"

    async def frame(self):
        if self.waited > 2000 * US:
            await until(now() + 1_000_000 * US)
        await super().frame()

    async def change(self):
        begin = now()
        await super().change()
        self.waited = now() - begin


class ShortRestart(Wrong):
    breaks, script = "R27", "loads"

    def is_restart(self, us):
        return us > 4.9


class ReportsDuringARestart(Wrong):
    """It tells of a restart as soon as both wires have been low for 10 us."""
    breaks, script = "R28", "slow_computer"

    async def both_low(self, fall):
        await until(fall + 10 * US)
        if self.read() == LOW:
            self.tell_later([0xB0], now())
            self.memory = None
        await self.rest(0)


class LateReport(Wrong):
    breaks = "R28"

    def __init__(self, side, pc):
        super().__init__(side, pc, tell=lambda i, n: 365)


class DropsReportBytes(Wrong):
    """What does not fit into the queue of the chip is lost."""
    breaks, script = "R13", "slow_computer"

    async def _report(self):
        while True:
            while not self.reports:
                await Timer(500, "ns")
            for byte in self.reports.pop(0)[0]:
                if len(self.pc._back) < 4:
                    self.pc._back.append(byte)
                    await Timer(8, "us")


WRONG = {node.__name__: node for node in Wrong.__subclasses__()}


@cocotb.test()
@cocotb.parametrize(node=list(WRONG))
async def wrong_node(dut, node):
    node = WRONG[node]
    try:
        await talk(dut, SCRIPTS[node.script], node)
    except AssertionError as error:
        cocotb.log.info("%s: %s", node.__name__, error)
        assert str(error).startswith(node.breaks + ":"), f"{node.breaks} is broken, but the partner says: {error}"
    else:
        raise AssertionError(f"the partner has not noticed {node.__name__}, which breaks {node.breaks}")
