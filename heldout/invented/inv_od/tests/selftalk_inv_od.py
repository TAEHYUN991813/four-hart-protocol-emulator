# 칩 없이 상대 장치 모형과 노드 모형을 tb_wires.v 위에서 맞붙이는 시험: 바른 대화, 틀린 프레임, 일부러 틀린 노드
"""The partner and the node talk on tb_wires.v, without the chip.

The first tests let them talk as the text wants it, with the earliest and the latest times too, and with wrong frames, long
holds and bad commands. In the last tests the node has one bug each time, and the partner must notice it and must name the
statement that was broken."""
import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_od import US, Node
from partner_inv_od import FASTEST, LATE_DATA, MARK, SLOWEST, Talk, frame, now, to_bits


async def meet(dut, kind=Node, **how):
    side, other = wires.start(dut)
    await Timer(1, "us")
    pc = wires.Computer()
    return kind(other, pc, **how), Talk(side, pc, now())


async def part(node, talk):
    node.stop()
    talk.stop()
    await talk.desk.pc.stop()


# ---------------------------------------------------------------- as the text wants it
@cocotb.test()
async def test_examples(dut):
    """Both examples of section 9, with the bytes and the bits that the text prints."""
    node, talk = await meet(dut)
    await talk.power_on()
    for command, request, answer, wire, fault, report in (
            ("01 08 10 20 20 20 20 7D 55 55", "03 01 42 42 00 00 00 00 00 00 00 00 00 00 00 88", "89 10 7D 04 20 7D 01 7D 55 55 00 00 00 00 00 E1",
             "10001001 00001000 10111110 00100000 00000100 10111110 10000000 10111110 10101010 10101010 " + "00000000 " * 5 + "11100001", 0,
             "81 03 01 42 42 82 00"),
            ("02 01 06 7D 7D 00 00 00 FF", "04 7D 06 A5 3C 00 00 00 00 00 00 00 00 00 00 69", "87 7D 02 7D 7D 03 00 FF 00 00 00 00 00 00 00 06",
             "10000111 10111110 01000000 10111110 10111110 11000000 00000000 11111111 " + "00000000 " * 7 + "00000110", 1,
             "81 07 A5 A5 A5 A5 A5 A5 3C 82 01")):
        command, request, answer, report = (list(bytes.fromhex(x)) for x in (command, request, answer, report))
        assert to_bits(answer) == [int(b) for b in wire if b != " "]
        await talk.partner.ready(talk.desk.send(command))
        await talk.partner.request(request)
        end = await talk.partner.answer(answer, fault)
        talk.desk.expect(report, "R23", lambda: end, lambda: end + 500 * US)
        await talk.desk.settle()
    await talk.done()


@cocotb.test()
async def test_ends_of_the_times(dut):
    """The slowest node, the fastest one and one with random times; the partner sends as slowly and as fast as it may."""
    for pace, own in (("slow", SLOWEST), ("fast", FASTEST), ("any", LATE_DATA)):
        node, talk = await meet(dut, pace=pace)
        await talk.power_on()
        load = talk.load([MARK, MARK, 0x11, 0x11, 0x11])
        await talk.ready(load)
        load = talk.load([0x4B, 0xD2], fault=3)
        await talk.partner.disturb()
        await talk.exchange([0x5A, 0xA5, 0xA5, 0xA5], pace=own, holds={1: (200, 90 * US), 60: (600, 2000), 128: (400, 90 * US)})
        await talk.ready(load)
        await talk.refuse(frame(1, [0x77], check=0x79), 2, "R13", pace=own)
        await talk.exchange(coded=[MARK, 64, 0x99], pad=[0xFF, MARK], pace=own, holds={12: (300, 5000)}, gaps={64: ("shake", 8000)})
        await talk.done()
        await part(node, talk)


@cocotb.test()
async def test_wrong_frames(dut):
    """Each kind of wrong request; the loaded answer survives them all."""
    node, talk = await meet(dut)
    await talk.power_on()
    await talk.ready(talk.load([0x3C] * 5))
    good = [0x12, 0x34, 0x56]
    await talk.refuse(frame(3, good, check=0x9E), 2, "R13", pace=FASTEST)
    await talk.refuse(frame(0x23, good), 3, "R15", pace=FASTEST)
    await talk.refuse(frame(3, [MARK, 2, 0x34]), 4, "R15", pace=FASTEST)
    for stop, keep in (((0, "high"), True), ((1, "low"), False), ((30, "high"), False), ((31, "low"), True), ((120, "high"), False)):
        await talk.refuse(frame(3, good), 1, "R14", stop=stop, keep=keep, pace=FASTEST)
    await talk.refuse(frame(3, good), 1, "R14", gaps={128: ("high", 16100)}, pace=FASTEST)
    await talk.exchange(good, pace=FASTEST)
    await talk.done()


@cocotb.test()
async def test_abort_and_bad_commands(dut):
    """An answer that the partner holds for too long, then bad commands, then a good one."""
    node, talk = await meet(dut)
    await talk.power_on()
    await talk.ready(talk.load([0x0D, 0xB0], fault=1))
    await talk.exchange([0x01], pace=FASTEST, abort=(20, 300, 125 * US))
    for data, code in (([0x04], 1), ([0x01, 65] + [0x01] * 65, 2), ([0x02, 0x00, 1, 0x01], 3), ([0x01, 15] + list(range(15)), 4)):
        talk.bad(data, code)
    await talk.ready(talk.load([0xB0, 0x0D]))
    await talk.exchange([0x02], pace=FASTEST)
    await talk.done()


# ---------------------------------------------------------------- nodes that are wrong on purpose
class SumBy256(Node):
    def frame(self, coded, fault):
        body = super().frame(coded, fault)[:15]
        return body + [sum(body) % 256]


class NoRunCode(Node):
    def code(self, payload):
        return list(payload)


class AllMsbFirst(Node):
    def wire_bits(self, data):
        return [byte >> n & 1 for byte in data for n in range(7, -1, -1)]


class PaddingFF(Node):
    def frame(self, coded, fault):
        body = [0x80 + len(coded)] + coded + [0xFF] * (14 - len(coded))
        return body + [self.check(body)]


class DrivesHigh(Node):
    """Drives DATA high for a bit 1 instead of releasing it."""
    async def send(self, last):
        side = self.side

        class Strong:
            line, level = side.line, side.level

            def drive(_, pin, level):
                side.drive(pin, 1 if level is None and pin == self.dat else level)
        self.side = Strong()
        return await super().send(last)


class ChecksNothing(Node):
    def judge(self, data):
        return super().judge(data[:15] + [self.check(data[:15])])


class ForgetsTheAnswer(Node):
    """Uses the loaded answer up when it rejects a request."""
    async def reject(self, error, last):
        await super().reject(error, last)
        self.answer = [0x00], 0


class FaultStays(Node):
    """Repeats the last fault in every answer."""
    old = 0

    async def command(self):
        got = await super().command()
        self.old = self.answer[1] or self.old
        self.answer = self.answer[0], self.old
        return got


class TakesBadFaults(Node):
    def wrong(self, first, fault, n, payload):
        return super().wrong(1, fault, n, payload)


class CountsFromLateRise(Node):
    """Pulls CLK 20 to 25 us after a rise that came too late, instead of after the one before the gap."""
    async def reject(self, error, last):
        await super().reject(error, await self.rise(last + 18 * US) or last)


class ReadsAhead(Node):
    """Takes the bytes of the next command while an answer is loaded."""
    async def serve(self, start):
        store = []

        async def ahead():
            while True:
                store.append(await self.pc.take())
        task = cocotb.start_soon(ahead())
        await super().serve(start)
        task.cancel()


class LateE1(Node):
    """Reports a bad command 0.7 ms after the pull of CLK."""
    def report(self, data, cause):
        super().report(data, max(cause, self.pulled + 700 * US) if data[0] == 0xE1 else cause)


class ReadyTooSoon(Node):
    """Releases CLK 3 us after the pull of an abort instead of 10 us or more."""
    async def send(self, last):
        end, how = await super().send(last)
        if how == 4:
            await self.until(end + 3 * US)
            self.side.drive(self.clk, None)
        return end, how


class EndFirst(Node):
    """Sends report 82 before report 81."""
    def report(self, data, cause):
        super().report(data[-2:] + data[:-2] if data[0] == 0x81 else data, cause)


async def one(talk, payload=(0xF1, 0x42, 0x42, 0x42, 0x81), fault=0, **how):
    await talk.ready(talk.load(payload, fault))
    await talk.exchange([0x5A, 0xA5], pace=FASTEST, **how)


async def wrong_then_good(talk, data=None, code=2, rule="R13", **how):
    await talk.ready(talk.load([0xF1, 0x42]))
    await talk.refuse(data or frame(1, [0x77], check=0x79), code, rule, pace=FASTEST, **how)
    await talk.exchange([0x5A], pace=FASTEST, about="(R16)")


async def fault_then_none(talk):
    await one(talk, fault=1)
    await one(talk)


async def bad_then_good(talk):
    talk.bad([0x02, 0x04, 1, 0x55], 3)
    await talk.ready(talk.load([0x66], pauses={2: 320 * US}))


async def one_behind(talk, behind=None, **how):
    """The next command, or first the bad command `behind`, waits while the answer is loaded."""
    await talk.ready(talk.load([0xF1, 0x42]))
    if behind:
        talk.bad(behind, 1)
    load = talk.load([0x24, 0x18] if how else [0x24] * 2 + [0x18] * 2 + [0x81] * 2)
    await talk.exchange([0x5A], pace=FASTEST, **how)
    await talk.ready(load)


async def noticed(dut, rule, play, kind=Node, **times):
    """The partner must stop with a message that begins with this statement."""
    node, talk = await meet(dut, kind, times={name: (t, t) for name, t in times.items()})
    text = "nothing"
    try:
        await talk.power_on()
        await play(talk)
        await talk.done()
    except AssertionError as error:
        text = str(error)
    await part(node, talk)
    assert text.startswith(rule), f"{kind.__name__} {times}: the partner should have named {rule}, but it noticed: {text}"
    cocotb.log.info(f"{kind.__name__} {times or ''} was noticed. {text}")


@cocotb.test()
async def test_partner_notices_wrong_times(dut):
    await noticed(dut, "R2", one, power=1010 * US)
    await noticed(dut, "R3", one, load=310 * US)
    await noticed(dut, "R5", one, data=780)
    await noticed(dut, "R11", one, mark=10100)
    await noticed(dut, "R12", one, pull=25100)
    await noticed(dut, "R14", lambda talk: wrong_then_good(talk, None, 1, "R14", stop=(9, "high")), gap=10**8)
    await noticed(dut, "R17", lambda talk: one(talk, holds={5: (300, 90 * US)}), abort=85 * US)
    await noticed(dut, "R18", lambda talk: one(talk, abort=(5, 300, 130 * US)), abort=125 * US)
    await noticed(dut, "R21", lambda talk: one(talk, fault=3), f3=1250)


@cocotb.test()
async def test_partner_notices_wrong_answers(dut):
    await noticed(dut, "R1", one, DrivesHigh)
    await noticed(dut, "R6", one, AllMsbFirst)
    await noticed(dut, "R7", one, SumBy256)
    await noticed(dut, "R8", one, NoRunCode)
    await noticed(dut, "R10", one, PaddingFF)
    await noticed(dut, "R22", fault_then_none, FaultStays)


@cocotb.test()
async def test_partner_notices_wrong_reactions(dut):
    await noticed(dut, "R13", wrong_then_good, ChecksNothing)
    await noticed(dut, "R8, R9", wrong_then_good, ForgetsTheAnswer)          # the message ends with (R16)
    await noticed(dut, "R2, R3", bad_then_good, TakesBadFaults)              # CLK is released after the bad command: R24
    await noticed(dut, "R14", lambda talk: wrong_then_good(talk, frame(1, [0x77]), 1, "R14", gaps={128: ("low", 16100)}), CountsFromLateRise)
    await noticed(dut, "R3 (5.2, 7.1)", one_behind, ReadsAhead)
    await noticed(dut, "R24", lambda talk: one_behind(talk, [0x00]), LateE1)
    await noticed(dut, "R3", lambda talk: one_behind(talk, abort=(5, 300, 130 * US)), ReadyTooSoon)
    await noticed(dut, "R23", one, EndFirst)
