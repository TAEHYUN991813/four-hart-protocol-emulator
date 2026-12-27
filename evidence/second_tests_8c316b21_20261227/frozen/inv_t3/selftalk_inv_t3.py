# 칩 없이 상대 장치 모형과 노드 모형을 맞붙여, 바른 대화는 통과하고 일부러 틀린 노드·프레임은 문장 번호와 함께 잡히는지 보는 시험
"""The two models of protocol inv_t3 talk on tb_wires.v, without the chip."""
import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_t3 import DI, DO, US, Node, check
from partner_inv_t3 import RESET, WRONG, Partner, frame, judge_response, now, sealed


async def pair(dut, node=Node, seed=1, plan=(), app=None, signs=True, **opt):
    a, b = wires.start(dut)
    await Timer(100, "ns")
    pc = wires.Computer()
    n = node(b, pc, **opt)
    return Partner(a, pc, seed=seed, plan=plan, app=app, signs=signs, power=(now(), now())), n


@cocotb.test()
async def example_1(dut):
    p, n = await pair(dut, app=lambda payload: [0x4F, 0x4B])
    await Timer(50, "us")
    p.command([0x48, 0x69])
    await p.done()
    dut._log.info("\n" + "\n".join(p.log))
    assert p.delivered == [[0x48, 0x69]] and p.pc.got == [0x52, 2, 0x4F, 0x4B], p.story()


@cocotb.test()
async def example_2(dut):
    """The damaged response, the repeated request and the M bit; the node sends the bytes of the text, slot by slot."""
    answers = iter([[0x4F, 0x4B], [0x3C]])
    p, n = await pair(dut, app=lambda payload: next(answers))
    p.command([0x48, 0x69])
    await p.done()
    p.missed = True                                         # "The partner has noted that the node's sign was missing."
    p.plan = [dict(wire=lambda good: good[:2] + [0x38] + good[3:])]
    p.command([0xA5])
    await p.done()
    assert [r for _, r in p.requests[-2:]] == [[0x80, 1, 0xA5, 0x0C, 0xB5]] * 2, p.story()
    assert p.pc.got == [0x52, 2, 0x4F, 0x4B, 0x4D, 0x52, 1, 0x3C] and p.delivered == [[0x48, 0x69], [0xA5]], p.story()


@cocotb.test()
async def signs_and_missing_sign(dut):
    """Both sides alive, then a silent partner: 4C."""
    p, n = await pair(dut)
    await p.wait(1100)
    p.signs = False
    await p.wait(3700)
    assert [r for r, _ in p.reports] == [[0x4C]], p.story()


@cocotb.test()
async def no_call(dut):
    """Four attempts without a call, 46 01, then a reset before the next data frame."""
    p, n = await pair(dut, plan=[{}, {}] + [dict(call=None)] * 4)
    p.command([1])
    p.command([2, 3])
    p.command([4])
    await p.done()
    assert p.pc.got == [0x52, 1, 1, 0x46, 1, 0x52, 1, 4], p.story()
    assert [r[0] for _, r in p.requests] == [0x40, 0] + [0x80] * 4 + [0x40, 0], p.story()


@cocotb.test()
async def wrong_responses(dut):
    """Both models judge every wrong response of the list alike; on the wires each comes once, the last of four gives the cause."""
    p, n = await pair(dut)
    for request in (frame(0x40), frame(0x80, [1, 2]), frame(0, range(64))):
        for m in (0, 0x20):
            good = frame(request[0] | m, [] if request[0] & 0x40 else [7, 8, 9])
            assert judge_response(request, good) == n.judge(request, good) == 0
            for name, (wire, cause) in WRONG.items():
                assert judge_response(request, wire(good)) == n.judge(request, wire(good)) == cause, (name, request, good)
    names, want = list(WRONG), []
    for four in (names[i:i + 4] for i in range(0, len(names), 4)):
        p.plan += [dict(wire=WRONG[x][0]) for x in four] + [NOCALL] * (4 - len(four))
        p.command([1])
        want += [0x46, WRONG[four[-1]][1] if len(four) == 4 else 1]
    p.command([9])
    want += [0x52, 1, 9]
    await p.done()
    assert [b for r, _ in p.reports if r != [0x4C] for b in r] == want, p.story()


@cocotb.test()
async def wrong_requests(dut):
    """The partner's own rules, on requests that the node model sends by hand. No call after a wrong one (R22). A repeated data
    frame is handed on once and answered with the same bytes, M included, and a reset frame makes the partner forget S (R21)."""
    p, n = await pair(dut, app=lambda payload: [0xEE, *payload], signs=False)
    n.busy, p.payload = True, []                            # no signs; what the judge says about these frames does not matter

    async def send(data, bits=None, **times):
        await Timer(10, "us")
        n.times = times
        await n.request(data, bits)
        n.times = {}
        return await n.response() if await n.called() else None
    good = frame(0x00, [1, 2])
    for why, data, opt in (
            ("LEN above 64", sealed([0x00, 65, 1, 2]), {}),
            ("check", [*good[:-1], good[-1] ^ 1], {}), ("check", [*good[:3], good[3] ^ 0x80, *good[4:]], {}),
            ("check", [*good[:-2], good[-2] | 0x10, good[-1]], {}), ("check", [*good[:-2], good[-2] | 0x80, good[-1]], {}),
            ("CTL bits", sealed([0x20, 1, 5]), {}), ("CTL bits", sealed([0x01, 1, 5]), {}), ("CTL bits", sealed([0x50, 0]), {}),
            ("reset frame", sealed([0xC0, 0]), {}), ("reset frame", sealed([0x40, 1, 5]), {}),
            ("FRM rose before", good, dict(bits=47)), ("FRM rose before", good, dict(bits=9)),
            ("another CLK fall", [*good, 0xFF], dict(bits=49)),
            ("FRM still low", good, dict(clk_to_frm=10200)), ("CLK high over 20", good, dict(byte_gap=20200))):
        n.di_fell = -1
        assert await send(data, **opt) is None and n.di_fell == -1, f"a call after a wrong request: {why}"
        assert p.refused[-1].startswith(why), (why, p.refused[-1])
    assert p.delivered == [] and p.known is None
    first = await send(good)
    assert first == frame(0x00, [0xEE, 1, 2]) and p.delivered == [[1, 2]], p.story()
    p.missed = True
    assert await send(good) == first and p.delivered == [[1, 2]], p.story()
    assert await send(frame(0x80, [3])) == frame(0xA0, [0xEE, 3]), p.story()
    assert await send(RESET) == RESET, p.story()
    assert await send(frame(0x80, [3])) == frame(0x80, [0xEE, 3]) and p.delivered == [[1, 2], [3], [3]], p.story()


# ---- nodes that are wrong on purpose. Each breaks one thing; the partner has to name the statement.
class MsbCheck(Node):
    def frame(self, ctl, payload):
        turned = [int(f"{b:08b}"[::-1], 2) for b in (ctl, len(payload), *payload)]
        c = check(turned)
        return [ctl, len(payload), *payload, c >> 8, c & 0xFF]


class NoReset(Node):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.in_step = True


class FiveTries(Node):
    async def exchange(self, request, tries=5):
        return await super().exchange(request, tries)


class ThreeTries(Node):
    async def exchange(self, request, tries=3):
        return await super().exchange(request, tries)


class KeepsS(Node):
    async def command(self, payload):
        await super().command(payload)
        self.s = 0


class StaysInStep(Node):
    async def command(self, payload):
        await super().command(payload)
        self.in_step = True


class FirstCause(Node):
    def judge(self, request, got):
        self.first = getattr(self, "first", 0) or super().judge(request, got)
        return self.first if super().judge(request, got) else 0


class ReadsOn(Node):
    def slots(self, n):
        return 6 if n > 64 else n + 4


class AnyS(Node):
    def judge(self, request, got):
        cause = super().judge(request, got)
        return 0 if cause == 3 and got[1] <= 64 and (got[0] ^ request[0]) & 0xC0 else cause


class HighNibble(Node):
    def judge(self, request, got):
        return super().judge(request, [*got[:-2], got[-2] & 15, got[-1]])


class NoMask(Node):
    def judge(self, request, got):
        return super().judge(request, got) or (3 if got[0] & 0x20 else 0)


class LateM(Node):
    def report(self, data):
        super().report(data)
        if data[0] == 0x52 and len(self.queue) > 1 and self.queue[-2][1] == [0x4D]:
            self.queue[-2][1], self.queue[-1][1] = data, [0x4D]


class WallClock(Node):
    async def missing(self):
        limit = 3500 * US
        while True:
            await Timer(2, "us")
            self.timer += 2 * US
            if self.timer >= limit and not self.reported:
                self.reported = True
                self.report([0x4C])


class Again(Node):
    """4C a second time, 500 us later."""

    def report(self, data):
        super().report(data)
        if data == [0x4C] and self.timer < 3900 * US:
            self.timer, self.reported = 3000 * US, False


class Accepts65(Node):
    LIMIT = 65


class HastyBad(Node):
    """42 as soon as n is known, before the n bytes have arrived."""

    async def discard(self, n):
        self.report([0x42])
        for _ in range(n):
            await self.pc.take()


class HastyStart(Node):
    """Takes n as enough: the frame starts before the payload has arrived."""

    async def payload_bytes(self, n):
        if n > 2:
            await self.command([0] * n)
        return await super().payload_bytes(n)


class Streams(Node):
    """Hands the payload over while the response still runs, before its check is known."""

    async def response(self):
        self.report([0x52])
        return await super().response()


class DrivesDi(Node):
    async def response(self):
        got = await super().response()
        await Timer(2, "us")                        # the partner has released DI by now
        self.side.drive(DI, 1)
        return got


class FullDuplex(Node):
    async def clocks(self, k, act=None):
        if self.called_now and k == 5:
            self.side.drive(DO, 0)
        return await super().clocks(k, act)


class DeafInCommand(Node):
    """No signs while a command is incomplete."""

    async def payload_bytes(self, n):
        self.busy = True
        got = await super().payload_bytes(n)
        self.busy = False
        return got


class BlockedByReport(Node):
    """No signs while the computer does not take a report."""

    async def hand_over(self, data):
        self.busy = True
        await super().hand_over(data)
        self.busy = False


class SignFromEnd(Node):
    """Counts the 1000 us from the end of the exchange, which is the deadline when no call came."""

    async def command(self, payload):
        await super().command(payload)
        self.last_sign = self.now()


class SplitReport(Node):
    async def hand_over(self, data):
        await super().hand_over(data[:3])
        if len(data) > 6:
            await super().hand_over([0x4C])
        await super().hand_over(data[3:])


# ---- what the two talk about in the search for one wrong thing
NOCALL = dict(call=None)


def fault(name):
    return dict(wire=WRONG[name][0])


async def two(p):
    p.command([1, 2])
    p.command([3])
    await p.done()


async def lost(p):
    """The data frame fails four times, then a further command."""
    p.plan = [{}] + [NOCALL] * 4
    p.command([1])
    p.command([2])
    await p.done()


async def lost_alone(p):
    p.plan = [{}] + [NOCALL] * 4
    p.command([1])
    await p.done()
    await p.wait(1100)


async def causes(p):
    p.plan = [NOCALL, fault("CHK low bit 0 flipped"), NOCALL, fault("S inverted")]
    p.command([1])
    await p.done()


def one_fault(name):
    async def scene(p):
        p.plan = [{}, fault(name)]
        p.command([1])
        await p.done()
    return scene


async def late_call(p):
    p.plan = [dict(call=122)]
    await two(p)


async def call_at_119(p):
    p.plan = [dict(call=118.9)]
    await two(p)


async def missed_sign(p):
    """The second data response has M = 1, and no command follows it."""
    p.command([1])
    await p.done()
    p.missed = True
    p.command([2])
    await p.done()
    await p.wait(250)


async def silent(p):
    p.signs = False
    await p.wait(8000)


async def long_lost(p):
    p.plan = [{}] + [NOCALL] * 4
    p.command(range(64))
    await p.done()


async def slow_reader(p):
    p.app = lambda payload: range(20)
    p.command([1])
    await p.until(lambda: p.want, "the good data response")
    await p.hold()
    await p.wait(1300)
    p.release()
    await p.done()


def bytes_then_pause(*data):
    async def scene(p):
        p.send(data)
        await p.wait(1300)
    return scene


async def bad_65(p):
    p.send([0x53, 65], [0x53, 0] * 32 + [0])
    await p.done()
    await p.wait(300)


async def long_answer(p):
    p.app = lambda payload: range(1, 12)
    await two(p)


def slow(**times):
    return Node, dict(times={k: v for k, v in times.items()})


# name: (class and options, the statement that the partner must name, scene)
WRONG_NODES = {
    "clk_low_1us": (*slow(clk_low=1000), "R2", two), "clk_high_600ns": (*slow(clk_high=600), "R2", two),
    "byte_gap_5us": (*slow(byte_gap=5000), "R2/R3", two), "frm_to_clk_1us": (*slow(frm_to_clk=1000), "R2", two),
    "clk_to_frm_2us": (*slow(clk_to_frm=2000), "R2", two), "do_set_500ns": (*slow(do_set=500), "R2", two),
    "do_end_1us": (*slow(do_end=1100), "R2", two), "frm_12us_after_call": (*slow(call_to_frm=12000), "R8", two),
    "frm_2us_after_call": (*slow(call_to_frm=2000), "R8", two), "deadline_110": (*slow(deadline=110000), "R8", call_at_119),
    "deadline_130": (*slow(deadline=130000), "R9", late_call), "retry_230": (*slow(retry=230000), "R9", lost),
    "retry_80": (*slow(retry=80000), "R9", lost), "after_reset_350": (*slow(after_reset=350000), "R6", two),
    "start_230": (*slow(start=230000), "section 7 (Start)", two), "sign_1100": (*slow(sign_every=1100000), "R18", silent),
    "sign_5us_long": (*slow(sign_low=5000), "R18", silent), "msb_check": (MsbCheck, {}, "R5", two),
    "no_reset": (NoReset, {}, "R6", two), "five_tries": (FiveTries, {}, "R11", lost_alone),
    "three_tries": (ThreeTries, {}, "R12", lost_alone), "keeps_s": (KeepsS, {}, "R7", two),
    "stays_in_step": (StaysInStep, {}, "R13", lost), "first_cause": (FirstCause, {}, "R12", causes),
    "reads_on": (ReadsOn, {}, "R14", one_fault("LEN 65")), "any_s": (AnyS, {}, "R15", one_fault("S inverted")),
    "high_nibble": (HighNibble, {}, "R10", one_fault("CHK high bit 4 set")),
    "no_mask": (NoMask, {}, "section 7 (Success)", missed_sign), "late_m": (LateM, {}, "R20", missed_sign),
    "wall_clock": (WallClock, {}, "R19", long_lost), "again": (Again, {}, "R19", silent),
    "accepts_65": (Accepts65, {}, "R17", bad_65), "hasty_bad": (HastyBad, {}, "R17", bytes_then_pause(0x53, 65, 1)),
    "hasty_start": (HastyStart, {}, "section 7 (Start)", bytes_then_pause(0x53, 5, 1)), "streams": (Streams, {}, "R16", two),
    "drives_di": (DrivesDi, {}, "R1", two), "full_duplex": (FullDuplex, {}, "R2", two),
    "deaf_in_command": (DeafInCommand, {}, "R18", bytes_then_pause(0x53, 5, 1)),
    "blocked_by_report": (BlockedByReport, {}, "R18", slow_reader), "sign_from_end": (SignFromEnd, {}, "R18", lost_alone),
    "split_report": (SplitReport, {}, "R16", long_answer),
}


def wrong_node(name, node, opt, rule, scene):
    @cocotb.test(name=f"wrong_node_{name}")
    async def run(dut):
        p, n = await pair(dut, node=node, **opt)
        try:
            await scene(p)
        except AssertionError:
            pass
        assert p.errors and p.errors[0].startswith(rule), f"the partner should name {rule}\n  {p.story()}"
        dut._log.info("noticed: " + p.errors[0])
    return run


for _name, _args in WRONG_NODES.items():
    globals()[f"wrong_node_{_name}"] = wrong_node(_name, *_args)
