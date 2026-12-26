# 상대 장치 모형과 노드 모형을 칩 없이 맞붙이는 자가 대화 시험(inv_t3): 본문의 두 예, 시각의 양 끝, 틀린 프레임, 일부러 틀리는 노드
"""The two models talk on tb_wires.v. P0 = CLK, P1 = FRM, P2 = DO, P3 = DI."""
import random

import cocotb
import wires
from cocotb.triggers import First, Timer
from node_inv_t3 import Node
from partner_inv_t3 import CLK, DI, FRM, US, Partner, Plan, check, ctl, flip, frame, length, now, text


def h(words):
    return list(bytes.fromhex(words))


async def quiet(dut):
    a, b = wires.start(dut)
    await Timer(1, "us")                                  # the wires still had the levels of the test before
    return a, b


async def meet(dut, style="middle", faults=(), **options):
    a, b = await quiet(dut)
    pc = wires.Computer()
    return Node(b, pc, style, faults), Partner(a, pc, up=0, **options), pc


# ---- both keep to the text
@cocotb.test()
async def the_check(dut):
    """Section 6 and every check value of section 10, in both models (R5)."""
    _, b = await quiet(dut)
    node = Node(b, wires.Computer(), run=False, faults=())
    for data, value in ("00 02 48 69", 0x4A8), ("40 00", 0x748), ("00 02 4F 4B", 0x808), ("80 01 A5", 0xCB5), \
            ("A0 01 3C", 0x3AD), ("A0 01 38", 0x2B6):
        assert check(h(data)) == node.check(h(data)) == value, data


@cocotb.test()
async def examples(dut):
    """Section 10, byte by byte."""
    _, p, pc = await meet(dut)
    p.answers.append(h("4F 4B"))
    p.say(*h("53 02 48 69"))
    await p.done()
    assert p.log == [("request", h("40 00 07 48")), ("answer", h("40 00 07 48")),
                     ("request", h("00 02 48 69 04 A8")), ("answer", h("00 02 4F 4B 08 08"))], p.log
    assert pc.got == h("52 02 4F 4B") and p.delivered == [h("48 69")]
    p.note = True
    p.answers.append(h("3C"))
    p.plans.append(Plan(wire=flip(2, 0x04)))
    p.say(*h("53 01 A5"))
    await p.done()
    assert p.log[4:] == [("request", h("80 01 A5 0C B5")), ("answer", h("A0 01 38 03 AD")),
                         ("request", h("80 01 A5 0C B5")), ("answer", h("A0 01 3C 03 AD"))], p.log
    assert pc.got[4:] == h("4D 52 01 3C") and p.delivered == [h("48 69"), h("A5")]
    await p.rest(300)


async def a_bit_of_everything(p, seed):
    """Good and wrong responses, calls at both ends, failures, bad commands, idle times, a sign that is due while a command waits."""
    rng = random.Random(seed)
    await p.rest(1100)
    p.plans.extend([Plan(call=None), Plan(call=121.1), Plan(call=5, wire=ctl(0x80)), Plan(call=118.95)])
    p.plans.extend([Plan(call=100, wire=flip(1, 0x40)), Plan(call=None), Plan(wire=length(255)), Plan(di=500, free=1000)])
    p.send(h("01 02 03"))
    p.send([])
    await p.done()
    p.say(0x35)
    await p.done()
    p.plans.extend([Plan(wire=ctl(1), narrow=True, noise=True), Plan(call=None), Plan(bump=True), Plan(call=None)])
    p.send(rng.randbytes(5))                                # fails with 01
    p.send(rng.randbytes(2))                                # a reset comes first
    await p.done()
    p.plans.extend([Plan(wire=ctl(0x40)), Plan(call=None), Plan(call=None), Plan(wire=flip(2, 0x10))])
    p.send(rng.randbytes(3))                                # fails with 02
    await p.done()
    p.say(0x53, 65, *rng.randbytes(65))
    p.send(rng.randbytes(4))
    k = len(p.log)
    await p.until(lambda: len(p.log) > k)
    p.say(0x35)                                             # during the exchange
    p.say(0x53, 66, *rng.randbytes(66))
    await p.done()
    p.say(0x53, 1)
    await p.until(lambda: p.sign1 > p.frm_rose)
    await p.byte_at(rng.randrange(256), p.sign0 + 990 * US)     # the sign that is due now may go first, or the frame
    await p.done()
    await p.rest(1200)
    assert not p.silent, p.silent


@cocotb.test()
@cocotb.parametrize(style=["middle", "early", "late", "swing", 1, 2, 3])
async def keeps_to_the_text(dut, style):
    """A node that takes the shortest, the longest or any times of the text breaks nothing, whatever the partner does."""
    _, p, _ = await meet(dut, style)
    await a_bit_of_everything(p, style)


@cocotb.test()
async def silent_partner(dut):
    """R19: one 4C, and another one only after a good response; pulses of 1.9 and 8.1 do not count, 3.6 and 4.4 do."""
    _, p, pc = await meet(dut, sign=None)
    await p.rest(2500)
    p.pulse(3.6)
    await p.rest(2500)
    p.pulse(4.4)
    await p.rest(1500)
    p.pulse(1.9)
    await p.rest(100)
    p.pulse(8.1)
    await p.rest(2000)
    assert pc.got == [0x4C], text(pc.got)
    p.send([7])
    await p.done()
    await p.rest(3700)
    assert pc.got == [0x4C, 0x52, 1, 0xF8, 0x4C], text(pc.got)


@cocotb.test()
@cocotb.parametrize(style=["early", "middle", "late"])
async def a_long_frame_stops_the_timer(dut, style):
    """R19: the node's timer has nearly run out when a frame of 64 bytes begins. The latest 4C is due that much later."""
    _, p, pc = await meet(dut, style, sign=None)
    p.send([1])
    await p.done()
    zero = p.frm_rose
    p.say(0x53, 64, *range(63))
    p.plans.append(Plan(call=None))
    await p.byte_at(63, zero + 3390 * US)
    await p.done()
    await p.rest(1500)
    assert 0x4C in pc.got, text(pc.got)


@cocotb.test()
async def a_cut_pulse_is_no_call(dut):
    """Plan(bump=True): the next attempt comes about 100 sooner than the one before, so its request is over when the pulse is due."""
    _, p, pc = await meet(dut, "swing")
    p.plans.extend([Plan(call=None), Plan(call=None), Plan(bump=True), Plan(call=None)])
    p.send([1])
    await p.done()
    await p.rest(300)
    assert pc.got == h("46 01"), text(pc.got)


# ---- the partner keeps to the text: a second look at DI, which shares nothing with the partner's own code
async def watch_di(side, seen):
    """Every edge of DI must have one of the reasons that sections 3, 4 and 8 give it."""
    lines = {pin: side.line(pin).value_change for pin in range(4)}
    lv, t_clk, t_frm, fell, frames, calls = [1, 1, 1, 1], None, now(), None, 0, False
    own, sign_end, node_low = None, None, None
    while True:
        await First(*lines.values())
        t = now()
        new = [side.level(pin) for pin in range(4)]
        if new[3] != lv[3]:
            if not new[1]:                                  # inside a frame: only in a response, 200 to 500 ns after a CLK fall
                assert calls, "DI moved during a request"
                assert t_clk and 200 <= t - t_clk <= 500 and not new[0], f"DI moved {t - (t_clk or 0)} ns after the CLK fall"
                seen["bit"] = seen.get("bit", 0) + 1
            elif new[3]:                                    # rises while FRM is high: end of a sign, a call or a response
                if fell is not None and fell > t_frm:
                    assert 3600 <= t - fell <= 4400 or 20000 <= t - fell <= 21000, f"a pulse of {t - fell} ns"
                    seen["pulse"] = seen.get("pulse", 0) + 1
                else:
                    assert 200 <= t - t_frm <= 1000, f"DI released {t - t_frm} ns after the FRM rise"
                    seen["release"] = seen.get("release", 0) + 1
            else:                                           # falls while FRM is high: a call or a sign
                fell = t
                if t - t_frm <= 119 * US and frames:
                    assert 5 * US <= t - t_frm <= 100 * US, f"a call {t - t_frm} ns after the FRM rise"
                    seen["call"] = seen.get("call", 0) + 1
                else:
                    base = max(t_frm, sign_end or 0)
                    if own is not None and own > base or not frames and sign_end is None:
                        ok = 950 * US <= t - (own if own is not None else t_frm) <= 1050 * US
                    else:
                        ok = 450 * US <= t - base <= 550 * US
                    assert ok, f"a sign of the partner {t - base} ns after the last FRM rise or node sign"
                    own, seen["sign"] = t, seen.get("sign", 0) + 1
        if new[1] != lv[1]:
            if not new[1]:
                calls = not new[3] and fell is not None and t - fell <= 10 * US and fell - t_frm <= 100 * US
                t_clk = None
            else:
                frames += 1
            t_frm = t if new[1] else t_frm
        if new[0] != lv[0] and not new[0]:
            t_clk = t
        if new[2] != lv[2] and new[1]:
            if new[2] and node_low is not None:
                sign_end = t
            node_low = t if not new[2] else None
        lv = new


@cocotb.test()
@cocotb.parametrize(seed=[1, 2])
async def the_partner_keeps_to_the_text(dut, seed):
    """Calls, bits, releases and signs of the partner lie in their ranges, at the ends too."""
    rng, seen = random.Random(seed), {}
    _, p, _ = await meet(dut, style=seed)
    start = now()
    cocotb.start_soon(watch_di(p.side, seen))
    p.pick = lambda lo, middle, hi: rng.choice((lo, middle, hi, rng.uniform(lo, hi)))
    p.usual = lambda: Plan(call=rng.choice((5, 100, rng.uniform(5, 100))), di=rng.choice((200, 500, 350)), free=rng.choice((200, 1000)))
    await p.rest(1600)
    for _ in range(8):
        p.send(rng.randbytes(rng.randrange(6)))
        await p.done()
        await p.rest(rng.choice((0, 700)))
    await p.rest(1500)
    assert seen["call"] == 9 and seen["sign"] >= 6 and seen["release"] and seen["bit"] > 100, (seen, now() - start)


# ---- wrong frames
async def ask(node, p, data, **twist):
    """The node's wires by hand: one request; the response, or None if the partner does not call."""
    await Timer(110, "us")
    await node.clock(data, **twist)
    if await node._called(node.rose + 121 * US):
        return await node.clock()


@cocotb.test()
async def wrong_requests(dut):
    """R22: each rule of the partner, one wrong thing at a time: no call, and nothing changes (R21 too)."""
    a, b = await quiet(dut)
    node, p = Node(b, wires.Computer(), run=False, faults=()), Partner(a, sign=None, judge=False)
    good, other = frame(0x00, [1, 2]), frame(0x80, [3])
    assert await ask(node, p, frame(0x40)) == frame(0x40)
    p.answers.append([9, 8, 7])
    first = await ask(node, p, good)
    assert first == frame(0x00, [9, 8, 7]) and p.delivered == [[1, 2]]
    wrong = [("LEN above 64", frame(0x80, [0] * 65), {}), ("LEN above 64", [0x80, 255, 3, *other[3:]], {})]
    wrong += [("wrong check", [b ^ (1 << bit if k == at else 0) for k, b in enumerate(other)], {})
              for at, bit in ((0, 7), (2, 0), (3, 0), (3, 3), (4, 0), (4, 7), (3, 4), (3, 5), (3, 6), (3, 7))]
    wrong += [("bits 5 to 0 of CTL are not zero", frame(0x80 | 1 << bit, [3]), {}) for bit in range(6)]
    wrong += [("a reset frame with S = 1 or a payload", frame(0xC0), {}), ("a reset frame with S = 1 or a payload", frame(0x40, [3]), {})]
    wrong += [("FRM rose before the 8th CLK rise of the last slot", other, {"cut": n}) for n in (0, 7, 15, 16, 32, 39)]
    wrong += [("another CLK fall after the last slot", other, {"extra": 1}), ("another CLK fall after the last slot", other, {"extra": 8}),
              ("FRM was low for more than 10 after the last CLK rise", other, {"late": 9000}),
              ("CLK stayed high for more than 20", other, {"stall": 0}), ("CLK stayed high for more than 20", other, {"stall": 13}),
              ("CLK stayed high for more than 20", other, {"stall": 32})]
    for reason, data, twist in wrong:
        p.silent.clear()
        await node._sign()
        assert await ask(node, p, data, **twist) is None, f"R22: the partner answers {text(data)} {twist}"
        assert p.silent == [reason], (p.silent, reason, text(data), twist)
        assert p.delivered == [[1, 2]] and p.s_known == 0
    assert await ask(node, p, good) == first and p.delivered == [[1, 2]], "R21"
    assert await ask(node, p, other) == frame(0x80, [0xFC]) and p.delivered == [[1, 2], [3]]
    assert await ask(node, p, frame(0x40)) == frame(0x40)
    assert await ask(node, p, other) == frame(0x80, [0xFC]) and p.delivered == [[1, 2], [3], [3]], "S is forgotten after a reset"


@cocotb.test()
async def the_partner_misses_the_node(dut):
    """Section 8: after 3500 without a sign the next new response has M = 1, once; a repeated one keeps it. No CLK: the call ends."""
    a, b = await quiet(dut)
    node, p = Node(b, wires.Computer(), run=False, faults=()), Partner(a, sign=None, judge=False)
    await Timer(3300, "us")
    assert not p.note
    await Timer(210, "us")
    assert p.note
    assert await ask(node, p, frame(0x40)) == frame(0x60)
    assert await ask(node, p, frame(0x40)) == frame(0x40)
    await node._sign()
    await Timer(3450, "us")
    assert not p.note
    await Timer(100, "us")
    first = await ask(node, p, frame(0x00, [5]))
    assert first == frame(0x20, [0xFA])
    assert await ask(node, p, frame(0x00, [5])) == first and p.delivered == [[5]]
    assert await ask(node, p, frame(0x80, [6])) == frame(0x80, [0xF9])
    await Timer(200, "us")
    await node.clock(frame(0x80, [6]))
    await Timer(29, "us")
    assert a.level(DI) == 0, "the partner calls 10 after the FRM rise and waits 20 for a CLK fall"
    await Timer(2, "us")
    assert a.level(DI) == 1, "it lets go of DI by 21"
    assert a.level(CLK) == a.level(FRM) == 1


# ---- the node does something wrong on purpose, and the partner names it
async def two_commands(p):
    p.send(h("48 69"))
    p.send([0xA5])
    await p.done()
    await p.rest(1100)


async def retries(p):
    p.plans.extend([Plan(call=118.95), Plan(call=None), Plan(call=121.1), Plan(wire=flip(2, 1)), Plan()])
    p.send(h("48 69"))
    await p.done()
    p.plans.append(Plan(wire=ctl(0x80)))
    p.send([1])
    await p.done()


async def failures(p):
    p.send([1])
    await p.done()
    p.plans.extend([Plan(wire=flip(0, 0x80)), Plan(wire=length(65)), Plan(call=None), Plan(wire=ctl(0x80))])
    p.send([2])
    await p.done()
    await p.rest(250)
    p.send([3])
    await p.done()


async def noted(p):
    p.plans.append(Plan(note=True))
    p.plans.append(Plan(note=True, wire=flip(2, 1)))
    p.send([1])
    await p.done()
    p.send([2])
    await p.done()


async def idle(p):
    await p.rest(2300)


async def silent(p):
    p.sign = None
    await p.rest(8300)


async def waits(p):
    p.say(0x53)
    await p.rest(1200)
    p.say(1, 2)
    await p.done()


async def in_a_sign(p):
    p.say(0x53, 1)
    await p.until(lambda: p.sign1 > 0)
    await p.byte_at(7, p.sign0 + p.period + US)             # the command is complete 1 after the start of the next sign
    await p.done()


async def bad(p):
    p.say(0x54)
    await p.done()
    p.say(0x53, 65, *range(65))
    await p.done()
    await p.rest(300)


async def bad_meanwhile(p):
    p.send([1])
    await p.until(lambda: p.log)
    p.say(0x54)                                             # during the exchange
    await p.done()
    p.send([2])
    await p.done()


async def behind_a_failure(p):
    p.plans.extend([Plan(call=None)] * 4)
    p.send([1])
    p.send([2])
    await p.done()


async def reset_only(p):
    p.sign = None
    await p.rest(300)
    p.plans.extend([Plan(note=True), *[Plan(wire=length(65))] * 4])
    p.send([1])
    await p.until(p.alarms)


async def wrong_reset(p):
    p.plans.append(Plan(wire=ctl(0x10)))
    p.send([1])
    await p.done()


async def alone(p):
    p.sign = None
    p.send([1])
    await p.until(p.alarms)
    p.send([2])
    await p.done()


async def report_of_7(p):
    p.sign = None
    p.answers.append(h("01 02 03 04 05"))
    p.send([1])
    await p.until(lambda: len(p.log) == 3)                  # the data frame is out


async def sign_while_it_waits(p):
    await report_of_7(p)
    async with p.hold():
        await p.until(lambda: p.run is None and now() > p.frm_rose + 450 * US)
        p.pulse(4.0)
        await p.rest(20)
    await p.until(p.alarms)


async def due_while_it_waits(p):
    await report_of_7(p)
    async with p.hold():
        await p.until(p.overdue)
    await p.done()


async def answer_while_it_waits(p):
    await report_of_7(p)
    p.answers.append(h("11 12 13 14 15"))
    p.send([2])
    await p.until(lambda: not p.pc.out)
    async with p.hold():
        await p.until(lambda: p.run is None and (len(p.log) == 6 or now() > p.frm_rose + 500 * US))
    await p.done()


async def long_commands(p):
    p.plans.extend([Plan(), Plan(wire=flip(2, 1))])
    p.send(range(64))
    p.send(range(64))
    await p.rush()
    await p.done()


async def held(p):
    p.send([1])
    await p.until(lambda: p.log and p.run is None)
    await p.rest(300)
    async with p.hold():
        await p.rest(1000)
    await p.done()


WRONG = {                                                   # fault of the node: what happens, what the partner must name
    "check high bit first": (two_commands, "R5"), "check starts at 0": (two_commands, "R5"), "low bit first": (two_commands, "R3"),
    "slow clock": (two_commands, "R2"), "fast clock": (two_commands, "R2"), "short gap": (two_commands, "R2, R3"),
    "early DO": (two_commands, "R2"), "late DO end": (two_commands, "R2"), "late FRM rise": (two_commands, "R2"),
    "no reset": (two_commands, "R6"), "S stays": (two_commands, "R7"), "hasty": (two_commands, "R8"), "lazy": (two_commands, "R8"),
    "no patience": (retries, "R8"), "patient": (retries, "R9"), "late again": (retries, "R9"), "S turns on a retry": (retries, "R10"),
    "wrong S taken": (retries, "R16"), "five attempts": (failures, "R11"), "three attempts": (failures, "R12"),
    "first cause": (failures, "R12 (R15)"), "no reset after failure": (failures, "R13"), "S survives a reset": (failures, "R7"),
    "LEN 65 read": (failures, "R14"), "short report": (two_commands, "R16"), "65 sent": (bad, "R17"), "42 early": (bad, "R17"),
    "rare signs": (idle, "R18"), "wide signs": (idle, "R18"), "signs wait for bytes": (waits, "R18"),
    "cuts signs": (in_a_sign, "R18"), "no pause after a sign": (in_a_sign, "section 7 (Start)"),
    "4C again": (silent, "R19"), "late 4C": (silent, "R19"),
    "no 4D": (noted, "R20"), "4D last": (noted, "R20"), "4D for wrong": (noted, "R20"),
    "drives DI": (idle, "R1"), "open drain": (idle, "R1"), "DO in responses": (two_commands, "R1, section 3 (Response)"),
    "starts early": (two_commands, "section 7 (Start)"), "starts late": (two_commands, "section 7 (Start)"),
    "late data": (two_commands, "section 7 (Reset)"), "mute": (two_commands, "section 7"),
    "late power-up": (idle, "R18"), "42 in exchange": (bad_meanwhile, "R17"), "42 ends step": (bad_meanwhile, "section 7 (Reset)"),
    "stuck in a bad command": (bad, "section 9"), "failure drops all": (behind_a_failure, "section 7 (Start)"),
    "no wait for the last call": (behind_a_failure, "section 7 (Start)"), "no zero by reset": (reset_only, "R19"),
    "4D waits": (reset_only, "R20"), "reset CTL bits taken": (wrong_reset, "R10"), "stops after a response": (alone, "R19"),
    "4C ends step": (alone, "section 7 (Reset)"), "M ends step": (noted, "section 7 (Reset)"),
    "deaf when full": (sign_while_it_waits, "R19"), "4C cuts in": (due_while_it_waits, "R16"),
    "one buffer": (answer_while_it_waits, "R16"), "buffer of 100": (long_commands, "R10"), "very late report": (held, "R16"),
}


@cocotb.test()
@cocotb.parametrize(style=["middle", "late"], scene=list(dict.fromkeys(scene for scene, _ in WRONG.values())))
async def the_scenes_blame_no_correct_node(dut, style, scene):
    _, p, _ = await meet(dut, style)
    await scene(p)


@cocotb.test()
async def the_1000_wait(dut):
    """Section 9: a report 1300 after its cause is in time when the computer has not read for 1000 of them."""
    _, p, _ = await meet(dut, faults=["late report"])
    await held(p)


@cocotb.test()
@cocotb.parametrize(fault=list(WRONG))
async def the_partner_notices(dut, fault):
    scene, rule = WRONG[fault]
    _, p, _ = await meet(dut, faults=[fault])
    try:
        await scene(p)
    except AssertionError as e:
        dut._log.info("%s -> %s", fault, e)
        assert str(e).startswith(rule), f"{fault}: the partner should name {rule}, it says: {e}"
    else:
        raise AssertionError(f"the partner did not notice: {fault}")
