# 칩에서 도는 SlotCall(inv_t3) 노드의 시험: 본문의 두 예, 휴지와 생존 신호, 부름의 시각, 네 번의 실패, 틀린 응답, 길이, 틀린 명령, 느린 컴퓨터, 무작위 교환
"""The tests of the node on the chip. The pins, in the order in which section 2 names the wires:

    P0 = CLK   node to partner, high or low         P2 = DO    node to partner, high or low
    P1 = FRM   node to partner, high or low         P3 = DI    partner to node, low or released

The partner (partner_inv_t3.py) judges everything that the node does in every test: each edge of CLK, FRM and DO, the bytes
and the number of the frames, the signs, and each report with its time. A test only makes the situation. The statements in
the first line of a test are those that it is there for."""
import random

import cocotb
from cocotb.triggers import First, RisingEdge
from node import end_node, start_node
from partner_inv_t3 import NAME, US, Partner, Plan, body, ctl, flip, length, now, text


def h(words):
    return list(bytes.fromhex(words))


def same(got, want, what):
    assert got == want, f"{what}: {got if got and isinstance(got[0], tuple) else text(got)}, the text wants " \
                        f"{want if want and isinstance(want[0], tuple) else text(want)}"


@cocotb.test()
async def both_examples(dut):
    """R2 to R8, R10, R16, R20: section 10 byte by byte, from power-up on."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    p.answers.append(h("4F 4B"))
    p.say(*h("53 02 48 69"))
    await p.done()
    same(p.log, [("request", h("40 00 07 48")), ("answer", h("40 00 07 48")),
                 ("request", h("00 02 48 69 04 A8")), ("answer", h("00 02 4F 4B 08 08"))], "example 1, the wires")
    same(pc.got, h("52 02 4F 4B"), "example 1, the computer")
    p.note = True                                           # the partner has noted that the node's sign was missing
    p.answers.append(h("3C"))
    p.plans.append(Plan(wire=flip(2, 0x04)))                # noise: 3C arrives as 38
    p.say(*h("53 01 A5"))
    await p.done()
    same(p.log[4:], [("request", h("80 01 A5 0C B5")), ("answer", h("A0 01 38 03 AD")),
                     ("request", h("80 01 A5 0C B5")), ("answer", h("A0 01 3C 03 AD"))], "example 2, the wires")
    same(pc.got[4:], h("4D 52 01 3C"), "example 2, the computer")
    await p.rest(60)
    await end_node(bench, pc)


async def lows(dut, seen):
    """Which wires go low from the reset on."""
    await RisingEdge(dut.rst_n)
    lines = [getattr(dut, f"p{pin}") for pin in range(4)]
    while True:
        await First(*(line.value_change for line in lines))
        seen += [NAME[pin] for pin, line in enumerate(lines) if str(line.value) == "0"]


@cocotb.test()
async def rest_and_signs(dut):
    """R1, R18, R19: no command and no sign of the partner. The wires are high from the reset on, the node signs every 1000,
    and 4C comes once; pulses of 1.9 and 8.1 on DI are not signs and do not put it off."""
    seen = []
    watch = cocotb.start_soon(lows(dut, seen))
    bench, pc = await start_node(dut)
    watch.cancel()
    p = Partner(bench, pc, sign=None)
    start = now() - 50 * US
    assert not seen, f"R1: {seen[0]} went low while the program started; at rest it is high"
    await p.rest(1350)
    p.pulse(1.9)
    await p.rest(400)
    p.pulse(8.1)
    await p.until(lambda: pc.got)
    await p.until(lambda: now() > start + 7300 * US)        # a timer that began again by itself would report until then
    same(pc.got, [0x4C], "R19: the reports without any command")
    await end_node(bench, pc)


@cocotb.test()
async def times_of_the_call(dut):
    """R8, R9, R11, R7: calls 5, 100 and 119 after the FRM rise are in time, one after 121 is not. The reset frame and the data
    frame both succeed at their fourth attempt."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    p.plans.extend([Plan(call=None), Plan(call=121.1), Plan(call=118.95, wire=flip(3, 0x01)), Plan(call=5)])
    p.plans.extend([Plan(call=100, wire=flip(3, 0x80)), Plan(call=121.1), Plan(call=None), Plan(call=118.95)])
    p.answers.extend([[0x81], [0x18]])
    p.send([0x00, 0xFF, 0x53])
    await p.done()
    assert len(p.log) == 12, f"R8, R9: {len(p.log)} frames instead of 8 requests and 4 responses"
    p.plans.append(Plan(call=5))
    p.send([0x01])
    await p.done()
    same([data[0] for kind, data in p.log[11::2]], [0x00, 0x80], "R7: S of the two good responses")
    same(pc.got, h("52 01 81  52 01 18"), "R16: the reports")
    await p.rest(60)
    await end_node(bench, pc)


async def after_a_failure(p, us):
    """A fifth attempt would come by 200 after the last FRM rise, or by 321 if there was no call."""
    await p.done()
    await p.until(lambda: now() > p.frm_rose + us * US)


@cocotb.test()
async def four_failures(dut):
    """R11, R12, R13, R14, R15, R18, R19: five commands fail on the reset frame, for five reasons at the fourth attempt. The
    partner makes one sign, 4.4 wide, after the first of them. Then 4C comes after 3500 of FRM-high time; neither wrong
    responses nor pulses of 4.0 on DI that lie in FRM-low time, or partly in it, return the node's timer to zero."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, sign=None)
    p.plans.extend([Plan(wire=flip(3, 0x04)), Plan(wire=length(255)), Plan(wire=ctl(0x80)), Plan(call=None)])
    p.send([1])
    await after_a_failure(p, 495)
    p.pulse(4.4)
    await p.until(lambda: p.sign1 > p.frm_rose)             # the node's sign counts from the FRM rise, not from the failure
    p.plans.extend([Plan(call=None), Plan(wire=flip(2, 0x80), noise=True), Plan(wire=flip(2, 0x40)), Plan(wire=length(65))])
    p.send([2])
    await after_a_failure(p, 210)
    p.plans.extend([Plan(wire=ctl(0x40)), Plan(bump=True), Plan(wire=body([0xA7])), Plan(wire=flip(0, 0x80))])
    p.send([3])                                             # the last one: check and S are wrong, and the check is judged first
    await p.done()
    tail = Plan(wire=flip(3, 0x04), di=350, free=350)       # DI is low for 4.0, until 0.35 after the FRM rise
    p.plans.extend([tail, Plan(call=None, noise=True), Plan(bump=True), Plan(wire=ctl(0x40))])
    p.send([4])
    await p.done()
    p.plans.extend([Plan(wire=flip(3, 0x10), noise=True), Plan(bump=True), Plan(wire=ctl(0x10)), Plan(wire=body([0x5A]))])
    p.send([5])
    await p.done()
    await p.until(p.alarms)
    same(p.reports(), h("46 01  46 03  46 02  46 03  46 03"), "R12: the reports")
    p.send([6])                                             # a reset frame first, S = 0
    await p.done()
    same(p.reports()[10:], h("52 01 F9"), "R13, R16: the command after the failures")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def wrong_responses(dut):
    """R7, R10, R12, R13, R14, R15, R20: each wrong bit of CTL and of CHK high in responses to data frames, one at a time, is wrong;
    the request comes again as it was. Three of four commands fail; after that S is 0, whatever it was. The commands that wait
    are still there, and the next one starts after the end of the last attempt, also when that got no call. In the first and the
    last of the three the wrong responses have M = 1, which gives nothing, neither then nor later; the good reset response before
    the first has it too, and its 4D does not wait for the data frame."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    p.answers.extend([[0x10], [0x20, 0x21], [0x30], [0x40]])
    p.plans.append(Plan(note=True))
    p.plans.extend([Plan(wire=flip(1, 0x80), note=True), Plan(wire=ctl(0x40)), Plan(wire=ctl(0x10)), Plan(call=None)])
    p.plans.extend([Plan(), Plan()])
    p.plans.extend([Plan(wire=ctl(0x80)), Plan(wire=flip(3, 0x20)), Plan(wire=flip(3, 0x10)), Plan(wire=ctl(0x08))])
    p.plans.extend([Plan(), Plan(wire=ctl(0x01), note=True), Plan(wire=ctl(0x02)), Plan(wire=ctl(0x04)), Plan(wire=ctl(0x80))])
    p.send([1])                                             # fails with S = 0
    p.send([2])                                             # reset, S = 0: good
    p.send([3, 0x53])                                       # fails with S = 1
    p.send([4])                                             # reset, S = 0, and fails again
    await after_a_failure(p, 210)
    same(pc.got, h("4D  46 01  52 02 20 21  46 03  46 03"), "R12, R15, R16, R20: the reports")
    await end_node(bench, pc)


@cocotb.test()
async def shortest_and_longest(dut):
    """R3, R4, R5, R10, R16: 64 bytes in both directions; then 64 bytes and an empty response. The last bit of the first long response
    is wrong: the node still has all of its request, although the next command of 64 bytes comes meanwhile."""
    rng = random.Random(64)
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    ask, answer = h("53 00 FF 52 46 4C 4D 42") + list(rng.randbytes(56)), list(rng.randbytes(56)) + h("4C 4D 42 46 52 FF 00 53")
    more = list(rng.randbytes(64))
    p.answers.extend([answer, []])
    p.plans.extend([Plan(), Plan(wire=flip(67, 0x01))])
    p.send(ask)
    p.send(more)
    await p.rush()
    await p.done()
    same(pc.got, [0x52, 64, *answer, 0x52, 0], "R16: the reports of 64 bytes and of none")
    same(p.log[4][1][2:66], ask, "R10, R4: the payload of the repeated request")
    same(p.delivered[1], more, "section 9: the payload of the second command")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def bad_commands(dut):
    """R17, R14, R19, sections 7 to 9: first bytes other than 53 (all that differ from it in one bit, 00 and FF), n = 65 and n = 255:
    one 42 each and nothing on the wires; the next command is found at once. One more wrong byte and n = 65 come during an exchange,
    so their 42 come after it. The partner makes no signs but one, 3.6 wide, while a report waits for the computer. 4C comes twice,
    3500 after a good reset response and 3500 after that sign, whatever the computer sends. Neither 4C nor 42 brings a reset."""
    rng = random.Random(17)
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, sign=None)

    async def too_long(n):
        p.say(0x53, n, *(rng.choice((0x53, 0x00, 0x01, rng.randrange(256))) for _ in range(n)))
        await p.rush()

    p.answers.extend([[], h("52 42 53 46 4D C3"), [0x3C]])
    p.plans.extend([Plan(), *(Plan(wire=length(n)) for n in (65, 127, 128, 255))])
    p.say(*(0x53 ^ 1 << bit for bit in range(8)), 0x00, 0xFF)
    p.send([])                                              # its reset frame succeeds, its data frame fails
    await p.until(lambda: p.log)
    p.say(0x42)
    await too_long(65)
    await p.until(p.alarms)
    await p.done()                                          # a node that takes the bytes slowly may still owe the last 42
    same(p.reports(), [0x42] * 10 + h("46 03  42 42"), "R17, R14: ten wrong first bytes, a command that fails, a wrong byte, n = 65")
    p.send([0x3C])
    await p.until(lambda: len(p.log) == 13)                 # the data frame is out
    async with p.hold():                                    # the report of 8 bytes has to wait
        await p.until(lambda: p.run is None and now() > p.frm_rose + 450 * US)
        p.pulse(3.6)
        await p.rest(20)
    await too_long(255)
    await p.until(lambda: p.alarms() == 2)
    p.send([0xC3])
    await p.done()
    same(p.reports()[14:], h("52 06 52 42 53 46 4D C3  42  52 01 3C"), "R16, R17: a good command, n = 255, a good command")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def slow_computer(dut):
    """R16, R18, R19, sections 7 and 9: the computer does not take a report of 14 bytes until the 4C that follows a good response
    without signs of the partner is due as well; half of the next command waits all that time. The signs go on, nothing is lost,
    and 4C does not cut the report. Then the last byte of the command comes just when the node makes a sign."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, sign=None)
    answer = list(random.Random(18).randbytes(12))
    p.answers.extend([answer, [0x44]])
    p.send([0x10])
    p.say(0x53, 3, 0x11)
    await p.until(lambda: len(p.log) == 3)                  # the data frame is out
    async with p.hold():
        await p.until(p.overdue)
    p.say(0x22)
    await p.byte_at(0x33, p.sign0 + p.period + 1 * US)      # during the next sign
    await p.done()
    same(p.reports(), [0x52, 12, *answer, 0x52, 1, 0x44], "R16: the report that had to wait and the next one")
    same(p.delivered[1], [0x11, 0x22, 0x33], "section 9: the payload that came byte by byte")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def missed_sign(dut):
    """R20, R16, section 9: M = 1 in the response to a reset frame and in those to data frames gives 4D each, before the 52, and no
    new reset. The computer takes the first reports only after the second exchange, if the node goes on without it."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    p.answers.extend([h("0A 0B 0C 0D"), h("1A 1B 1C 1D 1E")])
    p.plans.extend([Plan(note=True), Plan(note=True), Plan(note=True)])
    p.send([1])
    p.send([])
    await p.until(lambda: len(p.log) == 3)                  # the first data frame is out
    async with p.hold():
        await p.until(lambda: p.run is None and (len(p.log) == 6 or now() > p.frm_rose + 500 * US))
    await p.done()
    same(pc.got, h("4D  4D 52 04 0A 0B 0C 0D  4D 52 05 1A 1B 1C 1D 1E"), "R20: all three responses had M = 1")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def edges_of_di(dut):
    """Section 3, R2: DI changes 200 or 500 ns after the CLK fall and is let go 200 or 1000 ns after the FRM rise; it has the bit
    only around the CLK rise; it moves during the requests. The node reads every byte right."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc)
    p.answers.extend([h("55 AA 00 FF 81"), h("CC 33 01 FE"), h("7F 80 5A")])
    p.plans.extend([Plan(narrow=True, noise=True), Plan(narrow=True, noise=True), Plan(di=200, free=200), Plan(di=500, free=1000)])
    for data in ([0x55], [0xAA, 0x00], [0xFF]):
        p.send(data)
        await p.done()
    same(pc.got, h("52 05 55 AA 00 FF 81  52 04 CC 33 01 FE  52 03 7F 80 5A"), "section 3: what the node read on DI")
    await p.rest(60)
    await end_node(bench, pc)


@cocotb.test()
async def random_commands(dut):
    """All of it: 20 commands with random contents, given at once, to a partner with random times; now and then a call is missing or
    noise changes one bit of a response. What happens to which frame does not depend on the times of the node. R19: the partner
    makes no signs, and the good responses alone keep 4C away."""
    rng, times = random.Random(20261226), random.Random(1)
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, sign=None)

    def plan():
        def noise(data):
            return flip(rng.randrange(len(data)), 1 << rng.randrange(8))(data)
        return Plan(call=rng.uniform(5, 40) if rng.random() > 0.06 else None, wire=noise if rng.random() < 0.12 else None,
                    di=rng.randint(200, 500), free=rng.randint(200, 1000))

    p.usual, p.pick = plan, lambda lo, middle, hi: times.uniform(lo, hi)
    asked, wanted = [], []
    for _ in range(20):
        asked.append(list(rng.randbytes(rng.choice((1, 1, 2, 3, 4)))))
        p.answers.append(list(rng.randbytes(rng.choice((0, 1, 1, 2, 4)))))
        wanted += [0x52, len(p.answers[-1]), *p.answers[-1]]
        p.send(asked[-1])
    await p.done()
    same(p.reports(), wanted, "R16: the reports of 20 commands")
    assert p.delivered == asked, "R7, R10: the partner's application did not get each payload once"
    await p.rest(180)
    await p.until(lambda: p.high() > 3650 * US)             # a timer that ran since power-up would have reported by now
    await end_node(bench, pc)
