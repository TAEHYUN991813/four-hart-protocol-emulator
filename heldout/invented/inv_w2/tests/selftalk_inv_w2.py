# Slowtail 두 모형의 대화 시험(칩 없음): 예제, 허용 범위 끝의 노드, 틀린 프레임과 명령, 문장마다 하나씩 어긴 노드를 상대가 알아채는지
"""The partner and the node of Slowtail talk on tb_wires.v. A node that keeps to the text must pass, also at the ends of what
is allowed; a node that breaks one statement must be caught, and the message must name that statement."""
import random

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_w2 import Node, octets
from node_inv_w2 import check as node_check
from partner_inv_w2 import SHAPES, Partner, bits_of, changes, check, framed, text

X = bytes.fromhex


def now_after(ns):
    return round(cocotb.utils.get_sim_time("ns")) + ns


def talk(dut, make=Node, **ends):
    """A node made by `make`, and its partner."""
    a, b = wires.start(dut)
    pc = wires.Computer()
    make(b, pc, **ends)
    return Partner(a, pc, enable=dut.b_oe)


@cocotb.test()
async def numbers_of_the_text(dut):
    """The partner's frames and both checks against every number of sections 3 and 9."""
    assert check(X("01FFFF10")) == node_check(X("01FFFF10")) == 0x81
    a = [(0, 0), (800, 1), (1600, 0), (2000, 1), (2400, 0)]
    b = [(0, 0), (400, 1), (800, 0), (1200, 1), (1600, 0)]
    for data, count, last, back, five in (("01 FF FF 10 20 30 85", 98, 70_000, False, a), ("81 FF FF 5A C3 6F", 82, 58_000, True, a),
                                          ("00 7B 00 A7 CB", 68, 44_400, False, b), ("81 7B 00 77", 56, 32_400, True, a)):
        data = X(data)
        assert framed(data[:-1]) == data and node_check(data[:-1]) == data[-1]
        wave = changes(bits_of(data))
        assert (len(wave), wave[-1][0], wave[-1][2] == 0) == (count, last, back), text(data)
        assert [w[:2] for w in wave[:5]] == five
    await Timer(1, "ns")


@cocotb.test()
async def both_examples(dut):
    p = talk(dut)
    got = p.desk.pc.got
    await p.desk.load(X("5A C3"))
    assert await p.request(1, X("10 20 30"), X("5A C3")) == X("81 FF FF 5A C3 6F")
    await p.desk.load(b"")
    assert await p.request(0, X("A7"), b"", start=p.zero + 12_340_000) == X("81 7B 00 77")
    await p.finish()
    assert bytes(got) == X("81 02  90 01 FF FF FF FF 01 03 10 20 30  81 00  90 00 7B 00 7B 00 01 01 A7"), text(got)


@cocotb.test()
@cocotb.parametrize(ends=[
    {"reply": 8_000, "shift": (-60, -60), "off": -1},
    {"reply": 20_000, "shift": (60, 60), "off": 1, "lag": (240_000, 4_940_000)},
    {"reply": 20_000, "shift": (-60, 60), "off": 1, "lag": (240_000, 240_000)},
    {"reply": 8_000, "shift": (60, -60), "off": -1, "lag": (0, 4_940_000)}])
async def nodes_at_the_ends(dut, ends):
    """The slowest and the fastest node that the text allows, and requests of every shape."""
    p = talk(dut, **ends)
    rng = random.Random(1)
    held = None
    for kind, shape in zip((1, 0, 1, 0, 0), SHAPES):
        await p.request(kind, rng.randbytes(24 if shape == "late" else 0), held, shape=shape)
        await p.desk.load(held := rng.randbytes(rng.choice((0, 1, 24))))
    await p.finish()


@cocotb.test()
async def wrong_frames(dut):
    """Every code of section 6 and their order; the loaded data and the zero point stay."""
    p = talk(dut)
    await p.request(1, b"")
    await p.desk.load(X("11 22"))
    good, late = framed(X("01 00 00 33")), framed(X("01 00 00 01"))         # their checks end in bit 1 and in bit 0
    await p.wrong(bits_of(framed(bytes(28)) + b"\0"), 2, "R17: 240 data bits")
    await p.wrong(bits_of(late), 5, "R16: low at the end", back=False)
    await p.wrong(bits_of(framed(X("02 00 00")))[:-1], 5, "R16: low at the end, 31 bits", back=False, low=100_000)
    await p.wrong(bits_of(framed(bytes(28))) + [0], 2, "section 6: 257 data bits and low at the end", back=False, low=100_000)
    await p.wrong([], 1, "section 6: a start bit alone")
    for n in (1, 8, 23, 24, 25, 31, 33, 39):
        await p.wrong(bits_of(good)[:n], 1, f"R18: {n} data bits")
    await p.wrong(bits_of(good[:-1] + b"\0"), 3, "R13: wrong check")
    await p.wrong(bits_of(framed(X("02 00 00"))), 4, "R19: kind 02")
    await p.wrong(bits_of(X("02 00 00 00")), 3, "section 6: kind 02 and a wrong check")
    await p.request(0, b"", X("11 22"))
    await p.finish()


@cocotb.test()
async def commands(dut):
    """Loads, wrong commands, a load that an exchange interrupts, commands during an exchange."""
    p = talk(dut)
    await p.desk.load(X("01 02"))
    await p.desk.commands([([1, 25], [0xE1, 25], "R21"), ([7], [0xE0, 7], "section 7"), ([1, 255], [0xE1, 255], "R21")])
    p.desk.send(X("01 05 A1 A2"))
    await p.request(1, bytes(9), held=(X("01 02"), None), during=(50_000, X("A3 A4 A5")))
    await p.held_back([0x81, 5], "R22: the rest of a load")
    await p.request(0, bytes(24), held=X("A1 A2 A3 A4 A5"), during=(50_000, X("01 03 B1 B2 B3")))
    await p.held_back([0x81, 3], "R22: a load")
    await p.request(0, bytes(24), held=X("B1 B2 B3"), during=(20_000, X("01 02 C1 C2")))
    await p.held_back([0x81, 2], "R22: a load of four bytes, all of them in the node's queue")
    await p.request(0, b"", held=X("C1 C2"))
    await p.finish()


@cocotb.test()
async def overlaps(dut):
    """Requests that start while command bytes or report bytes are on their way."""
    p = talk(dut)
    await within_load(p)
    await p.request(1, b"", bytes(8))
    # The last byte of a load has just reached the node: its report comes before 0x90 or after it, as the node took the byte.
    await p.ready()
    there = await p.desk.gone(p.desk.send(X("01 02 D1 D2")), every=1)
    answer = await p.request(0, b"", (X("D1 D2"), None), start=round(there * 1_000), early=[[0x81, 2]])
    assert p.before == (answer[0] == 0x81)
    await slow_computer(p)
    await p.finish()


# ---- Nodes that do one thing wrong, and the talk in which the partner has to notice it

class Glitch(Node):
    async def wires(self):
        await Timer(3, "ms")
        self.side.drive(self.n2p, 0)
        await Timer(100, "ns")
        self.side.drive(self.n2p, 1)
        await super().wires()


class StartsLow(Node):
    def __init__(self, side, pc):
        super().__init__(side, pc)
        side.drive(self.n2p, 0)

    async def wires(self):
        await Timer(2, "us")
        self.side.drive(self.n2p, 1)
        await super().wires()


class Releases(Node):
    async def answer(self, data, start):
        drive = self.side.drive
        self.side.drive = lambda pin, level: drive(pin, None if level else 0)
        await super().answer(data, start)


class LetsGo(Node):
    """Lets N2P go for 100 ns after every exchange."""
    async def exchange(self, start):
        await super().exchange(start)
        self.side.drive(self.n2p, None)
        await Timer(100, "ns")
        self.side.drive(self.n2p, 1)


class DrivesP2N(Node):
    async def answer(self, data, start):
        await super().answer(data, start)
        self.side.drive(self.p2n, 1)


class LateEdge(Node):
    EDGES = 780, 800, 1_200


class LateFirstEdge(Node):
    EDGES = 600, 1_160, 1_200


class OneSpeed(Node):
    def halves(self, bits):
        return [(min(width, 400), level) for width, level in super().halves(bits)]


class NoReturn(Node):
    def wave(self, bits):
        out = super().wave(bits)
        return out if bits[-1] else out[:-1]


class LowAfterOne(Node):
    def halves(self, bits):
        return super().halves(bits)[:-1] + ([(5_000, 0), (0, 1)] if bits[-1] else [(0, 1)])


class Twice(Node):
    async def answer(self, data, start):
        await super().answer(data, start)
        await super().answer(data, now_after(50_000))


class PlainCheck(Node):
    def contents(self, held, count):
        data = super().contents(held, count)[:-1]
        out = 0
        for b in data:
            out ^= b
        return data + [out]


class LosesAByte(Node):
    def contents(self, held, count):
        return super().contents(held and held[:-1], count)


class EmptyIsNone(Node):
    def contents(self, held, count):
        return super().contents(held or None, count)


class KeepsData(Node):
    def contents(self, held, count):
        self.data = held
        return super().contents(held, count)


class ZeroAtStart(Node):
    def count(self, start, data):
        return 0 if self.zero is None else super().count(start, data)


class ZeroAtEnd(Node):
    async def answer(self, data, start):
        if self.zero is not None and start - self.zero < 400_000:           # this is the answer to a reset
            self.zero = start - self.reply
        await super().answer(data, start)


class CountsAtEnd(Node):
    def count(self, start, data):
        return super().count(now_after(0), data)


class CopiesCount(Node):
    def count(self, start, data):
        return data[1] | data[2] << 8


class SwapsCount(Node):
    def count(self, start, data):
        count = super().count(start, data)
        return count >> 8 | (count & 0xFF) << 8


class LowByteOnly(Node):
    def count(self, start, data):
        count = super().count(start, data)
        return count if self.zero is None else count & 0xFF


class NineBits(Node):
    def count(self, start, data):
        count = super().count(start, data)
        return count if self.zero is None else count & 0x1FF


class OtherCount(Node):
    """Its report has another count than its answer."""
    def report(self, data):
        super().report([b ^ (i == 4 and data[0] == 0x90) for i, b in enumerate(data)])


class ClockStands(Node):
    """Its clock stands while four bytes of a report wait for the computer."""
    async def tell(self):
        cocotb.start_soon(self.stand())
        await super().tell()

    async def stand(self):
        while True:
            await Timer(10, "us")
            if self.zero is not None and len(self.pc._back) > 3:
                self.zero += 10_000


class FastClock(Node):
    """Its step is one per cent short."""
    def count(self, start, data):
        return super().count(start if self.zero is None else start + (start - self.zero) // 100, data)


class NewZeroFirst(Node):
    def count(self, start, data):
        return 0 if data[0] == 1 and self.zero is not None else super().count(start, data)


class NoCheck(Node):
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 0 if code == 3 else code


class BadMovesZero(Node):
    def bad(self, code, bits, start):
        super().bad(code, bits, start)
        if bits[:8] == [1, 0, 0, 0, 0, 0, 0, 0]:
            self.zero = start


class MovesZero(Node):
    """A frame with this code and with bit 0 in its kind moves the zero point, but only if there is one."""
    def __init__(self, side, pc, code):
        super().__init__(side, pc)
        self.code = code

    def bad(self, code, bits, start):
        super().bad(code, bits, start)
        self.moved(code, bits, start)

    async def receive(self, start):
        bits, last = await super().receive(start)
        if len(bits) > 224:
            self.moved(2, bits, start)
        return bits, last

    def moved(self, code, bits, start):
        if code == self.code and bits[:1] == [1] and self.zero is not None:
            self.zero = start


class BadUsesData(Node):
    def bad(self, code, bits, start):
        super().bad(code, bits, start)
        self.data = None


class LowIsGood(Node):
    def judge(self, bits, high):
        return super().judge(bits, 1)


class ReportsTwice(Node):
    async def receive(self, start):
        bits, last = await super().receive(start)
        if len(bits) > 224:
            self.report([0xE2, 0x01])
        return bits, last


class LowAfterTooLong(Node):
    """Reports 0x05 too when a frame that is too long leaves the wire low."""
    async def receive(self, start):
        bits, last = await super().receive(start)
        if len(bits) > 224 and not self.side.level(self.p2n):
            self.report([0xE2, 0x05])
        return bits, last


class ReportsAtEnd(Node):
    async def receive(self, start):
        report, late = self.report, []
        self.report = late.append
        bits, last = await super().receive(start)
        self.report = report
        for data in late:
            self.report(data)
        return bits, last


class DropsRest(Node):
    async def receive(self, start):
        bits, last = await super().receive(start)
        return bits[:len(bits) // 8 * 8], last


class AnyKind(Node):
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 0 if code == 4 else code


class LowKindBits(Node):
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 0 if code == 4 and not bits[1] else code


class MiddleKindBits(Node):
    """Does not look at bits 2 to 6 of the kind."""
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 0 if code == 4 and not bits[1] and not bits[7] else code


class Order(Node):
    """Reports the code `first` in the place of `second` if a frame has both faults (0x01: only bits that are no whole bytes)."""
    def __init__(self, side, pc, first, second):
        super().__init__(side, pc)
        self.first, self.second = first, second

    def judge(self, bits, high):
        code = super().judge(bits, high)
        *data, last = octets(bits[:len(bits) // 8 * 8]) or [0]
        found = {1: len(bits) % 8, 3: node_check(data) != last, 4: (data or [0])[0] > 1}
        return self.first if code == self.second and found[self.first] else code


class ShortIsNoise(Node):
    """Reports nothing for a frame that ends inside the header."""
    def bad(self, code, bits, start):
        if not 0 < len(bits) < 24:
            super().bad(code, bits, start)


class LengthFirst(Node):
    def judge(self, bits, high):
        return 1 if len(bits) < 32 or len(bits) % 8 else super().judge(bits, high)


class KindFirst(Node):
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 4 if code == 3 and any(bits[1:8]) else code


class ShortIsGood(Node):
    def judge(self, bits, high):
        code = super().judge(bits, high)
        return 3 if code == 1 and len(bits) % 8 == 0 else code


class Backwards(Node):
    def report(self, data):
        super().report(data[:8] + data[:7:-1])


class TakesMore(Node):
    MOST = 31


class WrongLoadDrops(Node):
    def report(self, data):
        super().report(data)
        if data[0] == 0xE1:
            self.data = None


class Hasty(Node):
    """Takes command bytes during the whole exchange."""
    def pause(self):
        pass


class HastyInAnswer(Node):
    async def answer(self, data, start):
        self.busy = False
        await super().answer(data, start)


class Forgets(Node):
    """Loses the command bytes that come during an exchange."""
    async def answer(self, data, start):
        await super().answer(data, start)
        self.pc._in.clear()


class LosesLoad(Node):
    """Reports a load that came during an exchange, but does not hold it."""
    late = False

    async def exchange(self, start):
        await super().exchange(start)
        self.late = bool(self.pc._in)

    def report(self, data):
        super().report(data)
        if data[0] == 0x81 and self.late:
            self.data, self.late = None, False


class Deaf(Node):
    """Does not look at P2N for 3 us after every command byte."""
    until = 0

    def take(self, byte):
        self.until = now_after(3_000)
        super().take(byte)

    async def exchange(self, start):
        await (super().exchange if start >= self.until else self.receive)(start)


class Busy(Node):
    """Does not look at P2N while a report waits for room in the queue."""
    async def exchange(self, start):
        await (super().exchange if len(self.pc._back) < 4 else self.receive)(start)


class HalfALoad(Node):
    """Answers with what it has of a load that is under way."""
    def contents(self, held, count):
        return super().contents(self.command[2:] or held, count)


class GivesUp(Node):
    """Forgets a command that is not complete after 10 ms."""
    last = 0

    def take(self, byte):
        if now_after(0) > self.last + 10_000_000:
            self.command = []
        self.last = now_after(0)
        super().take(byte)


class TakesLate(Node):
    """Lets a command byte wait so many ns, as long as the last byte of its command cannot be in the queue."""
    def __init__(self, side, pc, wait):
        super().__init__(side, pc)
        take = pc.take

        async def late():
            if len(self.command) > 1 and self.command[1] + 2 - len(self.command) > 4:
                await Timer(wait, "ns")
            return await take()
        pc.take = late


class OverwritesHeld(Node):
    """Counts the old data as held until a load is complete, but writes the new bytes over it."""
    def take(self, byte):
        held = self.data
        super().take(byte)
        if self.command[1:] and held is not None:
            self.data = held
            if self.command[2:]:
                held[len(self.command) - 3] = byte


class LastFirst(Node):
    """Waits a moment, and then hands the newest report over first."""
    async def tell(self):
        while True:
            await Timer(1, "us")
            if self.reports:
                await Timer(200, "us")
            while self.reports:
                await self.pc.give(self.reports.pop()[1])


async def one(p):
    await p.request(0, X("12 34"))
    await p.finish()


async def loaded_twice(p):
    await p.desk.load(X("11 22 33"))
    await p.request(0, X("12 34"), X("11 22 33"))
    await p.request(0, b"")
    await p.finish()


async def resets(p):
    await p.request(1, bytes(24))
    await p.request(0, b"", lose=True)
    await p.request(1, b"", lose=True)
    await p.request(0, bytes(24))


async def after_30ms(p):
    await p.request(1)
    await p.request(0, start=p.zero + 30_000_000)


async def empty(p):
    await p.desk.load(b"")
    await p.request(0, b"", b"")


def bad(bits, code, what, **how):
    """A load, a bad frame, a good request."""
    async def run(p):
        await p.desk.load(X("11 22 33"))
        await p.wrong(bits, code, what, **how)
        await p.request(0, b"", X("11 22 33"))
    return run


async def early(p):
    await p.request(0, b"", shape="early")


async def wrong_load(p):
    await p.desk.load(X("11 22 33"))
    await p.desk.commands([([1, 25], [0xE1, 25], "R21")])
    await p.request(0, b"", X("11 22 33"), data_rule="R21")


async def load_during(p):
    await p.desk.load(X("11 22 33"))
    await p.request(0, bytes(24), X("11 22 33"), during=(50_000, X("01 03 44 55 66")))
    await p.held_back([0x81, 3], "R22: a load during a request")
    await p.request(0, b"", X("44 55 66"))


async def within_load(p):
    """A request 1 us after byte 5 of a load of 8 bytes."""
    await p.desk.load(X("11 22 33"))
    await p.ready()
    there = await p.desk.gone(p.desk.send(X("01 08") + bytes(8)) - 5, every=1)
    await p.request(0, b"", (X("11 22 33"), None), start=round(there * 1_000), data_rule="section 7, never a part")
    await p.held_back([0x81, 8], "R22: a load that a request interrupts")


async def slow_computer(p):
    """Six wrong commands of a slow computer, a request while their reports wait for room, and a second request."""
    calls = X("10 20 30 40 50 60")
    await p.ready(before=600_000)
    cocotb.start_soon(p.desk.slowly(p.desk.pc.raw, 44))
    p.desk.send(calls)
    await p.request(1, bytes(24), early=[[0xE0, b] for b in calls])
    await p.request(0, b"")


async def long_load(p):
    await p.desk.load(bytes(8))


async def late_rest(p):
    """12 ms between the first two bytes of a command."""
    p.desk.send([1])
    await Timer(12, "ms")
    p.desk.send([1, 0x77])
    await p.desk.expect([0x81, 1], await p.desk.gone(), "section 7: a command waits without limit")


async def after_60ms(p):
    await p.request(1)
    await p.request(0, start=p.zero + 60_000_000)


def zero_kept(bits, code, **how):
    """A reset, a bad frame, a good request."""
    async def run(p):
        await p.request(1)
        await p.wrong(bits, code, f"code {code:02X}", **how)
        await p.request(0)
    return run


async def part(p):
    await p.desk.load(X("11 22 33"))
    p.desk.send(X("01 05 44 55"))
    await p.request(0, b"", (X("11 22 33"), None), data_rule="section 7, never a part")


CHECKED = framed(X("01 00 00 77"))
WRONG = bits_of(CHECKED[:-1] + bytes([CHECKED[-1] ^ 1]))
wrong_check = bad(WRONG, 3, "R13: wrong check")
FAULTS = {                                  # name: (the beginning of the message, the node, its further arguments, the talk)
    "glitch": ("R1:", Glitch, {}, one),
    "starts_low": ("R1:", StartsLow, {}, one),
    "releases": ("R1, section 1", Releases, {}, one),
    "lets_go": ("R1, section 1", LetsGo, {}, loaded_twice),
    "drives_p2n": ("section 1", DrivesP2N, {}, loaded_twice),
    "change_80ns_late": ("R2", Node, {"shift": (0, 80)}, one),
    "border_80ns_early": ("R2", Node, {"shift": (-80, 0)}, one),
    "threshold": ("R3", LateEdge, {}, early),
    "first_threshold": ("R3", LateFirstEdge, {}, early),
    "one_speed": ("R4", OneSpeed, {}, one),
    "no_return": ("R5", NoReturn, {}, loaded_twice),
    "low_after_one": ("R5", LowAfterOne, {}, one),
    "too_early": ("R6", Node, {"reply": 7_900}, one),
    "too_late": ("R6", Node, {"reply": 20_100}, one),
    "twice": ("R6", Twice, {}, one),
    "deaf": ("R6", Deaf, {}, within_load),
    "busy": ("R6", Busy, {}, slow_computer),
    "plain_check": ("R7", PlainCheck, {}, loaded_twice),
    "loses_a_byte": ("R8", LosesAByte, {}, loaded_twice),
    "empty_is_none": ("R8", EmptyIsNone, {}, empty),
    "keeps_data": ("R9", KeepsData, {}, loaded_twice),
    "zero_at_start": ("R10", ZeroAtStart, {}, one),
    "zero_at_end": ("R11", ZeroAtEnd, {}, resets),
    "counts_at_end": ("R11", CountsAtEnd, {}, resets),
    "copies_count": ("R11", CopiesCount, {}, resets),
    "swaps_count": ("R11", SwapsCount, {}, resets),
    "low_byte_only": ("R11", LowByteOnly, {}, after_30ms),
    "fast_clock": ("R11", FastClock, {}, after_30ms),
    "two_steps_off": ("R11", Node, {"off": 2}, resets),
    "nine_bits": ("R11", NineBits, {}, after_60ms),
    "clock_stands": ("R11", ClockStands, {}, slow_computer),
    "other_count": ("R20", OtherCount, {}, one),
    "new_zero_first": ("R12", NewZeroFirst, {}, resets),
    "no_check": ("R13", NoCheck, {}, wrong_check),
    "bad_moves_zero": ("R14", BadMovesZero, {}, wrong_check),
    "moves_zero_1": ("R14", MovesZero, {"code": 1}, zero_kept(WRONG[:-1], 1)),
    "moves_zero_2": ("R14", MovesZero, {"code": 2}, zero_kept(bits_of(framed(b"\1" + bytes(27))), 2)),
    "moves_zero_3": ("R14", MovesZero, {"code": 3}, zero_kept(WRONG, 3)),
    "moves_zero_4": ("R14", MovesZero, {"code": 4}, zero_kept(bits_of(framed(X("21 00 00"))), 4)),
    "moves_zero_5": ("R14", MovesZero, {"code": 5}, zero_kept(bits_of(framed(X("01 00 00 01"))), 5, back=False)),
    "bad_uses_data": ("R15", BadUsesData, {}, wrong_check),
    "low_is_good": ("R16", LowIsGood, {}, bad(bits_of(framed(X("01 00 00 01"))), 5, "R16: low", back=False)),
    "length_first": ("section 6", LengthFirst, {}, bad([], 5, "section 6: 05 before 01", back=False)),
    "rest_before_low": ("R16", Order, {"first": 1, "second": 5}, bad(WRONG[:35], 5, "R16: 35 bits", back=False)),
    "check_before_low": ("R16", Order, {"first": 3, "second": 5}, bad(bits_of(X("02 00 00 00")), 5, "R16: low", back=False)),
    "kind_before_low": ("R16", Order, {"first": 4, "second": 5}, bad(bits_of(X("02 00 00 00")), 5, "R16: low", back=False)),
    "check_before_length": ("R18", Order, {"first": 3, "second": 1}, bad(bits_of(X("02 55 00 00")) + [1], 1, "R18: 33 bits")),
    "kind_before_length": ("R18", Order, {"first": 4, "second": 1}, bad(bits_of(X("02 55 00 00")) + [1], 1, "R18: 33 bits")),
    "low_after_too_long": ("section 6", LowAfterTooLong, {},
                           bad(bits_of(framed(bytes(27))) + [0], 2, "section 6: 225 bits", back=False)),
    "reports_twice": ("R17", ReportsTwice, {}, bad(bits_of(framed(bytes(28))), 2, "R17: 25 bytes")),
    "reports_at_end": ("R17", ReportsAtEnd, {}, bad(bits_of(framed(bytes(59))), 2, "R17: 56 bytes")),
    "drops_rest": ("R18", DropsRest, {}, bad(bits_of(CHECKED) + [1], 1, "R18: 41 bits")),
    "short_is_good": ("section 6", ShortIsGood, {}, bad(bits_of(framed(X("01 05"))), 1, "section 6: 24 bits")),
    "short_is_noise": ("section 6", ShortIsNoise, {}, bad(WRONG[:13], 1, "section 6: 13 bits")),
    "any_kind": ("R19", AnyKind, {}, bad(bits_of(framed(X("02 00 00"))), 4, "R19: kind 02")),
    "low_kind_bits": ("R19", LowKindBits, {}, bad(bits_of(framed(X("81 00 00"))), 4, "R19: kind 81")),
    "middle_kind_bits": ("R19", MiddleKindBits, {}, bad(bits_of(framed(X("41 00 00"))), 4, "R19: kind 41")),
    "kind_first": ("section 6", KindFirst, {}, bad(bits_of(X("02 00 00 00")), 3, "section 6: 03 before 04")),
    "backwards": ("R20", Backwards, {}, one),
    "takes_more": ("R21", TakesMore, {}, wrong_load),
    "wrong_load_drops": ("R21", WrongLoadDrops, {}, wrong_load),
    "hasty": ("R8", Hasty, {}, load_during),
    "hasty_in_answer": ("R20, R22", HastyInAnswer, {}, load_during),
    "forgets": ("R22", Forgets, {}, load_during),
    "loses_load": ("R8", LosesLoad, {}, load_during),
    "half_a_load": ("section 7", HalfALoad, {}, within_load),
    "gives_up": ("section 7", GivesUp, {}, late_rest),
    "takes_late": ("section 7", TakesLate, {"wait": 5_300_000}, long_load),
    "overwrites_held": ("section 7", OverwritesHeld, {}, part),
    "last_first": ("R20, R22", LastFirst, {}, load_during),
    # The way to the computer takes at least 5 us, and these reports come later than 300 us or 5 ms because of it.
    "late_report": ("R8", Node, {"lag": (296_000, 297_000)}, loaded_twice),
    "slow_report": ("R20", Node, {"lag": (0, 4_996_000)}, one),
}


@cocotb.test()
async def a_node_that_takes_its_time(dut):
    """Almost 5 ms for every command byte that may wait so long."""
    p = talk(dut, TakesLate, wait=4_900_000)
    await p.desk.load(bytes(8))
    await p.request(0, b"", bytes(8))
    await p.finish()


@cocotb.test()
@cocotb.parametrize(fault=list(FAULTS))
async def the_partner_notices(dut, fault):
    begin, make, ends, run = FAULTS[fault]
    try:
        await run(talk(dut, make, **ends))
    except AssertionError as e:
        dut._log.info(f"NOTICED {fault}: {e}")
        assert str(e).startswith(begin), f"wanted {begin}: {e}"
    else:
        raise AssertionError(f"the partner does not notice {fault}")
