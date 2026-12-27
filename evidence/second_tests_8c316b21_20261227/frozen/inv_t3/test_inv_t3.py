# 지어낸 프로토콜 inv_t3(SlotCall)의 칩 시험: 칩이 노드로 말할 때 본문의 문장을 지키는지 상대 장치 모형으로 확인
"""The tests of protocol inv_t3 (SlotCall) on the chip, which is the node.

Pins, in the order in which the text names the wires:  P0 = CLK   P1 = FRM   P2 = DO (node to partner)   P3 = DI (partner to node)

The partner (partner_inv_t3.py) checks in every test, all the time: the wires at rest (R1), the timing of section 3 (R2, R3),
slots and check (R4, R5), which request must come and when (R6, R7, R9 to R15, section 7 Start), the answer to a call (R8),
the node's signs (R18), 4C (R19) and every report with its order and its time (R12, R16, R17, R19, R20). A test only brings
about the situation; its docstring names the statements that this situation is made for."""
import random

import cocotb
from cocotb.triggers import RisingEdge, Timer

from node import end_node, start_node
from partner_inv_t3 import CLK, DI, DO, FRM, NAME, US, WRONG, Partner, hexs, now, sealed, us

assert (CLK, FRM, DO, DI) == (0, 1, 2, 3)
NOCALL = dict(call=None)


def fault(name, call=5):
    """An answer that is wrong in one thing (see WRONG), after an early call."""
    return dict(wire=WRONG[name][0], call=call)


async def begin(dut, **opt):
    """Resets the chip and starts its program; the partner powers up with it."""
    bench, pc = await start_node(dut)
    t = now()                                               # the program runs for 50 us
    return bench, pc, Partner(bench, pc, power=(t - 53 * US, t - 49 * US), **opt)


async def finish(bench, pc, p, delivered=None):
    """Every command is finished and nothing follows; the application got each payload once and in order (R21)."""
    await p.done()
    await p.wait(60)
    delivered = p.fresh if delivered is None else delivered
    assert p.delivered == delivered, f"R21: handed to the application: {p.delivered}, the computer sent {delivered}\n  {p.story()}"
    await end_node(bench, pc)


# The frames of section 10, slot by slot
RESET_REQUEST = [0x40, 0x00, 0x07, 0x48]
DATA_REQUEST = [0x00, 0x02, 0x48, 0x69, 0x04, 0xA8]
DATA_RESPONSE = [0x00, 0x02, 0x4F, 0x4B, 0x08, 0x08]
REQUEST_2 = [0x80, 0x01, 0xA5, 0x0C, 0xB5]
DAMAGED_2 = [0xA0, 0x01, 0x38, 0x03, 0xAD]
RESPONSE_2 = [0xA0, 0x01, 0x3C, 0x03, 0xAD]


@cocotb.test()
async def examples(dut):
    """Both examples of section 10, byte by byte (R3 to R7, R10, R16, R20)."""
    answers = iter([[0x4F, 0x4B], [0x3C]])
    on_di = []

    def as_in_the_text(wanted, sent):
        def wire(good):
            on_di.append((good, wanted))                    # they differ only after a request that is not the text's
            return sent
        return dict(wire=wire)

    bench, pc, p = await begin(dut, app=lambda payload: next(answers, []), plan=[
        as_in_the_text(RESET_REQUEST, RESET_REQUEST), as_in_the_text(DATA_RESPONSE, DATA_RESPONSE)])
    p.send(0x53, 0x02, 0x48, 0x69)
    await p.done()
    assert [d for _, d in p.requests] == [RESET_REQUEST, DATA_REQUEST], f"example 1, requests\n  {p.story()}"
    assert pc.got == [0x52, 0x02, 0x4F, 0x4B], f"example 1, reports: {hexs(pc.got)}\n  {p.story()}"
    p.missed = True                                         # "The partner has noted that the node's sign was missing."
    p.plan = [as_in_the_text(RESPONSE_2, DAMAGED_2), as_in_the_text(RESPONSE_2, RESPONSE_2)]
    p.send(0x53, 0x01, 0xA5)
    await p.done()
    assert [d for _, d in p.requests[2:]] == [REQUEST_2, REQUEST_2], f"example 2, requests\n  {p.story()}"
    assert pc.got[4:] == [0x4D, 0x52, 0x01, 0x3C], f"example 2, reports: {hexs(pc.got[4:])}\n  {p.story()}"
    assert len(on_di) == 4 and all(good == wanted for good, wanted in on_di), f"not the chip but the partner model is wrong: {on_di}"
    await finish(bench, pc, p, [[0x48, 0x69], [0xA5]])


def dut_line(dut, pin):
    return getattr(dut, f"p{pin}")


def rest(bench):
    """Section 2: CLK, FRM and DO are driven high or low and rest high; DI belongs to the partner. The breaches, as text."""
    names = {None: "nothing", 0: "it low", 1: "it high"}
    return [f"R1 broken at {us(now())}: the text demands that the node drives {NAME[pin]} high at rest; seen: it drives "
            f"{names[bench.other(pin)]}" for pin in (CLK, FRM, DO) if bench.other(pin) != 1] + \
           [f"R1 broken at {us(now())}: the text demands that only the partner drives DI; seen: the node drives {names[bench.other(DI)]}"
            for _ in range(1) if bench.other(DI) is not None]


@cocotb.test()
async def silent_partner(dut):
    """The wires at rest from the reset on (R1), the rhythm of the node's signs (R18), and the timer for the missing sign (R19).
    The timer counts FRM-high time only. A sign of 3.6 us returns it to zero though it falls together with the node's own first
    sign; pulses below 2 and above 8 us and wrong responses do not. The first 4C falls due in the middle of an exchange that
    ends well. Then a sign of 4.4 us counts though a command is incomplete and a report waits for a computer that does not
    read, and 4C is due again. After a failed command the node's sign counts from the last FRM rise, not from the deadline
    (R12, R18)."""
    odd = []

    async def early(pin):                                   # from the reset until the partner takes over
        await RisingEdge(dut.rst_n)
        while True:
            await dut_line(dut, pin).value_change
            odd.append(f"R1 broken at {us(now())}: the text demands CLK, FRM, DO and DI high at rest, also while the program "
                       f"starts; seen: {NAME[pin]} changes")
    watch = [cocotb.start_soon(early(pin)) for pin in (CLK, FRM, DO, DI)]
    bench, pc, p = await begin(dut, app=lambda payload: range(0x60, 0x6C) if payload == [0x33] else payload, signs=False)
    for w in watch:
        w.cancel()
    odd += rest(bench)
    await p.until(lambda: p.level[DO] == 0, "the node's first sign")
    await Timer(500, "ns")
    await p.pulse(3600)                                     # both powered up together, so both signs may come together
    zero = p.high_time(now())
    await p.wait(20)
    odd += rest(bench)
    p.plan = [fault("CTL bit 0 set"), fault("CTL bit 1 set"), fault("S inverted"), NOCALL]
    p.command([0x11, 0x22])                                 # the reset frame fails four times: 46 01, the command is dropped
    await p.done()
    await p.until(lambda: p.high_time(now()) >= zero + 900 * US, "900 us of FRM-high time after the partner's sign")
    for width in (1900, 8200, 500, 20500):                  # none of them is a sign, or 4C would come far too late
        await p.pulse(width)
        await p.wait(20)
    await p.until(lambda: p.high_time(now()) >= zero + 3060 * US, "3060 us of FRM-high time after the partner's sign")
    p.plan = [NOCALL, NOCALL, fault("CTL bit 2 set"), dict(call=5)]
    p.command([0x33])                                       # begins before 3400, and its first good response comes after 3600
    p.send(0x53, 0x02, 0x5A)                                # incomplete until the next 4C has come
    await p.until(lambda: p.want, "the good response to the data frame")
    await p.hold()                                          # its report is longer than the queues on the way
    await p.until(lambda: now() >= p.last_rise + 300 * US, "300 us after the last frame")
    await p.pulse(4400)
    p.release()
    await p.until(lambda: [r for r, _ in p.reports].count([0x4C]) == 2, "the second 4C")
    p.send(0xA5)
    await p.done()
    odd += rest(bench)
    await finish(bench, pc, p, [[0x33], [0x5A, 0xA5]])
    assert not odd, "\n  ".join(odd)


@cocotb.test()
async def slow_computer(dut):
    """The computer stops reading in the middle of a report (section 9): the node's signs go on (R18), its timer goes on, and
    the 4C that falls due meanwhile comes after the whole 52 report (R16, R19). The timer does not return to zero any more, so
    no second 4C comes; a bad command with n = 255 gives one 42 after its last byte and changes neither the signs nor the
    timer (R17)."""
    bench, pc, p = await begin(dut, app=lambda payload: range(0x40, 0x54), signs=False)
    p.command([0x77])
    await p.until(lambda: p.want, "the good response to the data frame")
    zero = p.high_time(p.last_rise)
    await p.hold()
    await p.until(lambda: p.high_time(now()) >= zero + 3650 * US, "the node's timer to reach 3600 us")
    p.release()
    await p.done()
    await p.until(lambda: [0x4C] in [r for r, _ in p.reports], "4C")
    await p.hold()
    await p.push([0x53, 255] + [0x53, 0x01, 0x42] * 85)
    p.release()
    await p.until(lambda: p.high_time(now()) >= zero + 7200 * US, "3600 us more than the 3600 us for 4C")
    await finish(bench, pc, p, [[0x77]])
    assert [r for r, _ in p.reports if r[0] != 0x52] == [[0x4C], [0x42]], p.story()


@cocotb.test()
async def lost_calls(dut):
    """The partner does not call. The deadline and the next sendings (R9), no fifth one (R11), the cause of the fourth attempt
    after others before it (R12, R15), then a reset and S = 0 although the failed frame had S = 1 (R13, R7). A bad command waits
    behind the one that fails: 46 goes before 42 (section 9)."""
    bench, pc, p = await begin(dut)
    p.plan = [{}, {}, NOCALL, fault("CHK low bit 0 flipped"), NOCALL, fault("Z inverted")]
    p.command([0x01])
    p.command([0x02, 0x03])
    p.send(0x52)
    await p.done()
    await p.wait(220)                                       # a fifth sending would begin by now
    p.command([0x04])
    await finish(bench, pc, p, [[0x01], [0x02, 0x03], [0x04]])


@cocotb.test()
async def call_window(dut):
    """The ends of the time for a call (R8, R9): 5, 100 and 118.9 us after the FRM rise are in time and get FRM low 4 to 10 us
    later; a fall 121.1 us or more after it is late, FRM stays high until the next attempt, and that one is called again."""
    bench, pc, p = await begin(dut)
    p.plan = [dict(call=t) for t in (5, 118.9,  121.1, 5,  100,  180, 118.9)]
    for k in range(4):
        p.command([k])
    await finish(bench, pc, p, [[k] for k in range(4)])


@cocotb.test()
async def fourth_attempt(dut):
    """Three failures, then a success, for the reset frame and again for the data frame: attempts count for each frame (R10,
    R11), S moves on once (R7), and only the good reset response with M = 1 gives 4D (R20)."""
    bench, pc, p = await begin(dut)
    p.plan = [NOCALL, fault("CHK high bit 6 set", 100), fault("S inverted"), dict(miss=True, call=5),
              fault("LEN 128"), fault("LEN bit 1 flipped"), fault("CTL bit 5 flipped"), dict(call=100)]
    for data in ([0xC3], [0x3C, 0x00]):
        p.command(data)
    await finish(bench, pc, p, [[0xC3], [0x3C, 0x00]])


@cocotb.test()
async def wrong_responses(dut):
    """Every wrong response of section 7, one thing broken at a time, brings an identical request (R10, R14, R15); the cause in
    the 46 is that of the fourth attempt (R12), a wrong check goes before a wrong S (cause 02), LEN above 64 ends the response
    after two slots, and the next command starts with a reset each time (R13). The partner gives no sign, so only the good
    reset response among them keeps the timer from 4C (R19)."""
    long_reset = dict(wire=lambda good: sealed([good[0], 1, 0x55]), call=5)     # a reset response with LEN = 1 and a right check
    bench, pc, p = await begin(dut, signs=False)
    for names in (("CHK high bit 4 set", "CHK high bit 5 set", "CHK high bit 6 set", "CHK high bit 7 set"),     # 02
                  ("CTL bit 3 set", "Z inverted", "CTL bit 4 set", "LEN 255"),                                  # 03
                  ("S inverted", "Z inverted", "LEN 65", "CTL bit 7 flipped"),                                  # 02
                  ("CHK low bit 0 flipped", "CTL bit 2 set", "LEN 128", None)):                                 # 03
        p.plan += [fault(name) if name else long_reset for name in names]
        p.command([0x5A])                                   # dropped with the reset
    p.plan += [dict(call=5)] + [fault(name) for name in ("CHK high bit 3 flipped", "LEN 65", "CTL bit 4 set", "S inverted")]
    p.command([0x81])                                       # 03 for the data frame
    await p.done()
    await p.until(lambda: p.high_time(now()) >= 3700 * US, "3700 us of FRM-high time since power-up")
    p.command([0x42])
    await finish(bench, pc, p, [[0x81], [0x42]])
    causes = [r[1] for r, _ in p.reports if r[0] == 0x46]
    assert causes == [2, 3, 2, 3, 3], f"R12: causes {causes}"


@cocotb.test()
async def bad_commands(dut):
    """Section 9: a first byte other than 53 is discarded alone, n = 65 with all its bytes, each with one 42 after its last byte
    and after the reports of the command before it; no frame follows (R17), and the good command right behind a bad one is
    taken in full, also when the computer makes a pause in it."""
    bench, pc, p = await begin(dut)
    p.command([0x07])
    p.send(0xAA, 0x00, 0x4C, 0xD3)
    p.command([])
    await p.done()
    await p.hold()
    await p.push([0x53, 65] + [0x53, 0x00] * 32)            # the last of the 65 bytes is missing
    p.release()
    await p.wait(250)                                       # no 42 yet
    p.send(0x53)
    p.send(0x53, 0x02, 0x53)
    await p.wait(250)                                       # no frame yet
    p.send(0x02)
    await finish(bench, pc, p, [[0x07], [], [0x53, 0x02]])
    assert [r for r, _ in p.reports if r[0] == 0x42] == [[0x42]] * 5, p.story()


@cocotb.test()
async def lengths(dut):
    """The ends of LEN, one right after the other, in both directions (R3 to R5, R16): none out and 64 back, one out and nine
    back, 64 out and none back. The long response has a wrong check at first: the node finds that and sends again within the
    same 200 us as after a short one (R10). Every call comes 5 us after the request, also after the long one (R8). The computer
    stops for 500 us at the beginning of the long report, while the next, short command is there already: whether its exchange
    goes on or waits, the report stays whole."""
    rnd = random.Random(64)
    out = [b"", rnd.randbytes(1), rnd.randbytes(64)]
    back = iter([rnd.randbytes(64), rnd.randbytes(9), b""])
    bench, pc, p = await begin(dut, app=lambda payload: next(back, b""))
    p.plan, p.usual = [dict(call=5), fault("CHK low bit 0 flipped")], lambda: dict(call=5)
    for data in out:
        p.command(data)
    await p.until(lambda: p.want, "the first good data response")
    await p.hold()
    await p.wait(500)
    p.release()
    await finish(bench, pc, p, [list(data) for data in out])


@cocotb.test()
async def random_frames(dut):
    """Twenty commands with random contents and answers, random allowed times of the partner, some wrong responses and lost
    calls between them, some commands waiting in line and some after a pause of any length (seed 3)."""
    rnd = random.Random(3)

    def usual():
        call = rnd.choice((5, 5, rnd.uniform(5, 30), rnd.uniform(5, 100)))
        if rnd.random() < 0.9:
            return dict(call=call)
        return NOCALL if rnd.random() < 0.2 else fault(rnd.choice(list(WRONG)), call)
    bench, pc, p = await begin(dut, seed=3, app=lambda payload: rnd.randbytes(rnd.choice((0, 1, 1, 2, 3))))
    p.usual = usual
    for k in range(20):
        p.command(rnd.randbytes(rnd.choice((0, 1, 1, 2, 3))))
        if rnd.random() < 0.25:
            await p.done()
            await p.wait(rnd.choice((0, 20, rnd.randrange(300))))
    await finish(bench, pc, p)
    assert len(p.delivered) == 20, f"only {len(p.delivered)} data frames"


@cocotb.test()
async def signs_meet_frames(dut):
    """A command becomes complete right when a sign is on the wires (section 7 Start, section 8, R18): the first FRM fall keeps
    5 us from the end of the node's sign, and no sign is cut. And a sign of the partner that runs while FRM falls, or a pulse
    in the middle of the request, is neither a call nor a reason to wait: the node ignores DI during the request (section 3)."""
    bench, pc, p = await begin(dut)

    async def last_byte(at, b):
        """The one payload byte of a command arrives at that time (ns); its first two bytes are there already."""
        await p.until(lambda: now() >= at - 5200 - 2000, "the time of the last byte")
        await Timer(max(1, round(at - 5000 - now())), "ns")
        await p.one(b)
        p.release()
        await p.done()

    async def two_bytes():
        await p.done()
        await p.hold()
        await p.push([0x53, 1])

    async def pulse():
        """DI low for 4 us, before or in the request (it takes 82 us). After the request a fall of DI would be a call."""
        if p.sending is None or p.fr is not None and p.fr.kind == "request" and now() - p.fr.fall < 70 * US:
            await p.pulse(4000)

    p.command([0x30])
    await two_bytes()
    await last_byte(now() + 100 * US, 0x31)
    latency = p.latency                                     # of this node, from the last byte to FRM low
    # 1. the partner's sign begins 2 us before the frame, by what this node did the last time, and DI falls again inside the
    # request; the call comes 100 us after the request
    await two_bytes()
    p.signs, p.plan, at = False, [dict(call=100)], p.last_rise + 500 * US
    byte = cocotb.start_soon(last_byte(at + 2 * US - latency, 0x32))
    await Timer(max(1, round(at - now())), "ns")
    await pulse()
    await Timer(30, "us")
    await pulse()
    await byte
    p.signs = True
    # 2. the last byte arrives 5 us after the node's sign began, just after its end
    await two_bytes()
    await p.until(lambda: p.sign_start is not None, "the node's sign")
    every = p.sign_start - p.last_rise
    await last_byte(now(), 0x33)
    # 3. the frame is ready 2 us after the beginning of the node's sign; 4. at the time when the sign is due
    for early, b in ((latency - 2 * US, 0x34), (latency, 0x35)):
        await two_bytes()
        await last_byte(p.last_rise + every - early, b)
    await finish(bench, pc, p, [[b] for b in range(0x30, 0x36)])
