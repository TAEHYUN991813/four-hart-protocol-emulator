# 칩(FourDrop 노드) 시험: 예제 두 개, 시간과 길이의 끝, 잘못된 프레임, 선 고장, 재전송과 포기, 컴퓨터 쪽, 고정 시드 무작위 프레임
"""The tests of the FourDrop node on the chip. The partner (partner_inv_q1.py) checks every step of the node with its time
limits in all of them, so R1 to R4, R6 and R7 are in every test; each test says what it adds. Each frame breaks one thing.
While the computer loads a reply payload and for 1 ms after that, the wires are free for bad frames, so some of them stand in
tests with another subject."""
import random

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from node import end_node, start_node
from partner_inv_q1 import Partner, example_1, example_2, frame, now, pulses_of
from wires import driven

D0, D1, D2, D3, A = 0, 1, 2, 3, 4       # P0 to P4, in the order in which the text names the wires
WIRES = (D0, D1, D2, D3, A)


async def never_high(dut):
    """R1 at every change of the drivers of the node, also for a moment and on a wire that is high anyway."""
    await Timer(300, "ns")                              # the reset of start_node() is over
    while True:
        await First(dut.uio_oe.value_change, dut.uio_out.value_change)
        await ReadOnly()
        for name, pin in zip(("D0", "D1", "D2", "D3", "A"), WIRES):
            assert driven(dut.uio_oe, dut.uio_out, pin) != 1, f"R1: the node drives {name} high [at {now():.2f} us]"


async def start(dut):
    cocotb.start_soon(never_high(dut))
    bench, pc = await start_node(dut)
    return bench, pc, Partner(bench, pc, WIRES)


async def end(bench, pc, p):
    await p.finish()
    await end_node(bench, pc)


def change(pulses, i, k):
    """The same pulses, but number i (from 0) on the wire Dk."""
    return [*pulses[:i], k, *pulses[i + 1:]]


async def say_after_81(p, data):
    """The computer sends these bytes as soon as it has the report of the request: the node has accepted the request by then."""
    n = p.checked
    while len(p.pc.got) == n:
        await Timer(1, "us")
    return await p.say(data)


async def a_low(p, t0):
    """R14: A is low from before the earliest time of the reply to the request with this t0, so the node cannot begin it."""
    await p.silent(t0 + 135)
    p.side.drive(A, 0)
    p.seen = (t0 + 135, t0 + 600)
    p.why = "R14: while A is low the node cannot begin its reply"


async def a_high(p):
    """The report of that fault. Then A is released, which is the t0 of a reply that could not begin (section 4)."""
    await p.fault("A low when the reply is due")
    p.side.drive(A, None)
    p.t0 = now()


async def low_together(p, wires, before=(), noise=()):
    """R14: after the pulses `before` these D wires go low together. Then the wires `noise`, each for a moment and too early."""
    await p.send([*before, wires])
    p.why = "R14: after a fault the node ignores the wires until all five have been high for 100 us"
    for pin in noise:
        await p.noise(pin)
    await p.fault(f"D{', D'.join(map(str, wires))} low together")


@cocotb.test()
async def test_example_1(dut):
    """Section 8: D0 is low from the reset on, and the node ignores the wires until all five have been high for 100 us; no
    exchange is open, so it ignores two acknowledges (R18). In this time the computer loads the payload of example 1. Then
    the example, pulse by pulse and byte by byte: R1 to R4, R6 to R10, R18."""
    drives = []

    async def from_reset():
        await Timer(300, "ns")                          # start_node() has put the wires in order by then
        dut.ext_out.value = 0
        dut.ext_oe.value = 1 << D0
        while True:
            drives.extend(pin for pin in WIRES if driven(dut.uio_oe, dut.uio_out, pin) is not None)
            await First(dut.uio_oe.value_change, Timer(5, "us"))

    early = cocotb.start_soon(from_reset())
    bench, pc, p = await start(dut)
    early.cancel()
    assert not drives, f"section 8: D0 is low since the reset, and the node drives P{drives[0]}, though it has to ignore the wires"
    load = p.load([0x10, 0x20, 0x30, 0x40, 0x50, 0x60])
    p.why = "section 8: after power-up the node ignores the wires until all five have been high for 100 us"
    bench.drive(D0, 0)                                  # it is low already
    await p.silent(now() + 30)
    bench.drive(D0, None)
    p.t0 = now()
    await p.noise(A)
    await p.noise(D1)
    for s in (0, 1):
        await p.acknowledge(s)
    await p.loaded(load)
    p.no_report("R18: an acknowledge with no open exchange gives no report")
    await example_1(p, load)
    await end(bench, pc, p)


@cocotb.test()
async def test_example_2(dut):
    """While the computer loads the payload of example 2: two parts of a frame, 150 us apart, are two frames (R5), and three or
    four D wires low together (R14). Then the example, pulse by pulse and byte by byte: also R11, R16, and R18 with two sends."""
    bench, pc, p = await start(dut)
    load = p.load([0x5A])
    whole = pulses_of([0x00, 0x41, 0x45, 0x42, 0x43, 0x44, 0x41])
    t1 = await p.send(whole[:15])
    t2 = await p.send(whole[15:])
    await p.report([0x84, 2], t1, 90, 500, "R5 (a pause over 110 us ends a frame)")
    await p.report([0x84, 3], t2, 90, 500, "R5 (a pause over 110 us ends a frame)")
    for wires in ((0, 2, 3), (1, 2, 3), (0, 1, 2, 3)):
        await low_together(p, wires)
    await example_2(p, load)
    await end(bench, pc, p)


@cocotb.test()
async def test_doubled_wires(dut):
    """R14: any two D wires low together, as the first pulse of a frame or later. After such a fault the node ignores the wires
    until all five have been high for 100 us. Three or four D wires low together are in the tests of example 2 and of wrong
    shapes."""
    bench, pc, p = await start(dut)
    good = pulses_of(frame(0, [0x5A]))
    for n, wires in enumerate(((0, 1), (0, 2), (0, 3), (1, 2), (1, 3))):
        await low_together(p, wires, good[:n % 4])
    await low_together(p, (2, 3), noise=(A, D3))
    await end(bench, pc, p)


@cocotb.test()
async def test_wrong_shape_and_longest_frames(dut):
    """While the computer loads 64 bytes: R13, the conditions of code 03 (but the wrong headers are in the test of the slow
    computer, and the frame of 67 bytes in that of the stuck wires), and three D wires low together (R14). Then a request and
    a reply with 64 bytes: R8, R9."""
    bench, pc, p = await start(dut)
    answer = [(37 * i + 11) & 0xFF for i in range(64)]
    ask = [(91 * i + 200) & 0xFF for i in range(64)]
    load = p.load(answer)
    good, odd = pulses_of(frame(0, [0x5A])), pulses_of(frame(1, [0x5B]))
    for n in (14, 13, 12, 11):
        await p.wrong(good[:n], f"{n} pulses")
    await p.wrong(good[:5], "one byte")
    await p.wrong(good[:1], "one pulse")
    await p.wrong(change(good, 9, 2), "parity pulse on D2")
    await p.wrong(change(odd, 9, 3), "parity pulse on D3")
    await p.wrong(change(good, 2, 1), "header 10 with a wrong parity, and 03 is the first code that applies")
    for header in (0x04, 0x05):
        await p.wrong(pulses_of(frame(header, [0x5A])), f"acknowledge {header:02X} with payload")
    for wires in ((0, 1, 2), (0, 1, 3)):
        await low_together(p, wires)
    await p.loaded(load)
    await p.exchange(1, ask, answer)
    await end(bench, pc, p)


@cocotb.test()
async def test_wrong_parity_and_check(dut):
    """R11 and R12 with nothing open; then bad frames of all four codes in an open exchange, which get no answer and change
    nothing. A bad command (R22) comes in the same exchange, and the node takes it only when the exchange is over. R21: the
    loaded payload is in the next reply and in no other."""
    bench, pc, p = await start(dut)
    load = p.load([0xC5, 0x3A, 0x0F])
    even, odd = pulses_of(frame(0, [0x35, 0x80])), pulses_of(frame(1, [0x35, 0x80]))
    await p.wrong(change(even, 4, 1), "parity of the header 00")
    await p.wrong(change(odd, 4, 0), "parity of the header 01")
    await p.wrong(change(even, 9, 1), "parity of a payload byte")
    await p.wrong(change(even, 19, 1 - even[19]), "parity of the check byte")
    await p.wrong(change(even, 6, even[6] ^ 1), "one bit of a payload byte")
    await p.wrong(change(even, 7, even[7] ^ 3), "two bits of a payload byte")
    await p.wrong(pulses_of([0x01, 0x35, 0x80, 0x35 ^ 0x80]), "check byte without the header")
    await p.loaded(load)
    t0 = await p.request(0, [0x35, 0x80])
    cocotb.start_soon(say_after_81(p, [0x02]))
    await p.reply(0, [0xC5, 0x3A, 0x0F])
    await p.asked([0x35, 0x80], t0, p.first)
    p.no_report("section 7: the node takes no command while an exchange is open")
    await p.wrong(change(odd, 14, 0), "parity of a new request")
    await p.wrong(change(pulses_of([4, 4]), 9, 0), "parity of an acknowledge")
    await p.wrong(pulses_of([4, 5]), "check byte of an acknowledge")
    await p.wrong(pulses_of([4, 4])[:9], "9 pulses of an acknowledge")
    await p.send([0, 1, (0, 1)])
    await p.fault("D0, D1 low together in an open exchange")
    await p.wrong(pulses_of([0x00, 0x35, 0x80, 0x35 ^ 0x80 ^ 0x40]), "check byte of a repeat")
    await p.silent(p.t0 + 610)
    await p.acknowledge(0)
    over = await p.report([0x82, 1], p.t0, 90, 500, "R18 (after bad frames of every code, which change nothing)")
    await p.report([0x85], over, 0, 500, "R22, 02 (the exchange in which it came is over)")
    await p.exchange(0, [0x35], [], rule="R21")
    await end(bench, pc, p)


@cocotb.test()
async def test_ends_of_the_time_ranges(dut):
    """R2 to R5 with a partner at the ends of its ranges: its slowest and its fastest steps, pauses of 89 us in a frame, steps
    after 44.5 us. No faults: a second D wire low after step 2, and A low for a moment before the reply is due, which then begins
    150 us later. R19 and R20 with every request that closes the exchange before."""
    bench, pc, p = await start(dut)
    # the slowest steps
    p.hold, p.gap, p.answer, p.free = 10, 20, 10, 10
    t0 = await p.request(0, [0xE4])
    await p.reply(0)
    await p.asked([0xE4], t0, p.first)
    # the fastest steps, with a few late ones
    p.hold = p.gap = p.answer = p.free = 0.5
    t0 = await p.request(1, [0xE4, 0x1B], hold={i: 44.5 for i in (4, 5, 6, 7, 8)}, gap={i: 89 for i in (1, 5, 12, 19)})
    await p.reply(1, why="R5 (pauses under 90 us are inside a frame), R10", answer={0: 44.5}, free={5: 44.5})
    await p.report([0x82, 1], t0, 90, 500, "R19")
    await p.asked([0xE4, 0x1B], t0, p.first, why="R5 (pauses under 90 us are inside a frame), R9")
    t0 = await p.request(0, [0x27], late={0: 3, 5: 1, 8: 2})
    await p.silent(t0 + 115)
    bench.drive(A, 0)
    await p.silent(t0 + 145)
    bench.drive(A, None)
    await p.reply(0, lo=295, why="R10, section 3 (all five wires are high for 150 us before a frame)",
                  answer={0: 44.5, 1: 44.5, 4: 44.5}, free={2: 44.5, 5: 44.5, 9: 44.5})
    await p.report([0x82, 1], t0, 90, 500, "R19")
    await p.asked([0x27], t0, p.first)
    p.no_report("section 4: A was low only before the reply was due, and that is no fault")
    await p.acknowledge(0)
    await p.report([0x82, 1], p.t0, 90, 500, "R18")
    await end(bench, pc, p)


@cocotb.test()
async def test_stuck_wires_and_giving_up(dut):
    """R14 for every wait: each D wire stuck, A never released, A never low. R16: the timer runs from the last frame, be it a bad
    one, a faulty one (from the moment when all five wires are high) or a reply, and a D wire that goes low stops it: the bad
    frame is on the wires when the time would be over. It has 67 bytes (R13). R17: the same reply four times, two of them cut
    off, then 83. R21: then the payload is gone."""
    bench, pc, p = await start(dut)
    answer = [0xA7, 0x3C, 0x5E, 0x81, 0x18]
    load = p.load(answer)
    for k in range(4):
        await p.send([*[1] * k, k], stuck=k)            # in the first pulse of a frame, or later
        await p.fault(f"D{k} never released")
    await p.loaded(load)
    t0 = await p.request(1, [0x11, 0x22])
    await p.reply(1, answer)
    await p.asked([0x11, 0x22], t0, p.first)
    p.why = "R16: the next send comes 2800 us after t0 of the reply at the earliest"
    long = pulses_of(frame(0, [(91 * i + 200) & 0xFF for i in range(65)]))
    await p.wrong(long, "67 bytes", at=2300, pace=3.05)     # it ends more than 3300 us after t0 of the reply
    await p.broken_reply(1, answer, (30, "free"), 2800, 3300, "R16 (from t0 of a bad frame)", stay=560)
    await p.broken_reply(1, answer, (0, "answer"), 2800, 3300, "R16 (after a fault, from the moment when all wires are high)")
    await p.request(1, [0x33])                          # the payload of a repeat does not count
    await p.reply(1, answer, why="R15", rule="R15 (the same reply)")
    p.why = "R17: after four sends the node sends no reply"
    await p.report([0x83], p.t0, 2800, 3800, "R17 (from t0 of the fourth reply; no report of the repeat)")
    await p.exchange(1, [0x44], [], rule="R21 (the payload is discarded with 83)")
    await end(bench, pc, p)


@cocotb.test()
async def test_acknowledges_repeats_and_new_requests(dut):
    """R18: only the right acknowledge closes an exchange. R10: with none open the same s is a new request. R15, R17: a repeat
    gets the reply and no report, but no fifth reply. R19: a request with the other s closes the exchange, after four sends, and
    after none: when A was low at the time of the reply (R14), and when another frame came before it (section 5)."""
    bench, pc, p = await start(dut)
    t0 = await p.request(1, [0x01, 0x02, 0x03])
    await p.reply(1)
    await p.asked([0x01, 0x02, 0x03], t0, p.first)
    await p.acknowledge(0)
    p.why = "R18: an acknowledge with the wrong s gets no answer"
    await p.acknowledge(1)
    await p.report([0x82, 1], p.t0, 90, 500, "R18 (and no report of the acknowledge with the wrong s)")
    t0 = await p.request(1, [0x04])
    await p.reply(1)
    await p.asked([0x04], t0, p.first, "R9 (with no open exchange every request is new)")
    for payload in ([0x04], [], [0x05, 0x06]):
        await p.request(1, payload)
        await p.reply(1, why="R15")
        p.no_report("R15: a repeat gives no 81")
    await p.request(1, [0x04])
    await p.silent(p.t0 + 610, "R17: after four sends a repeat gets no reply")
    # the next request, and A is low when the reply is due
    t0 = await p.request(0)
    await a_low(p, t0)
    await p.report([0x82, 4], t0, 90, 500, "R19 (and R15: no report of a repeat)")
    await p.asked([], t0)
    await a_high(p)
    # one more, then a bad frame before the reply to it has begun, a repeat, and the next request, again before the reply; a node
    # that is too fast for that is asked for the reply that it has begun
    t1 = await p.request(1, [0x07])
    bad = await p.send(pulses_of([0x01, 0x07, 0x07]), race=True)
    if bad is not None:
        await p.request(1, [0x07])
    t2 = await p.request(0, [0x08], race=True)
    await p.reply(1 if t2 is None else 0)
    await p.report([0x82, 0], t1, 90, 500, "R19 (the reply could not begin)")
    await p.asked([0x07], t1)
    if bad is not None:
        await p.report([0x84, 2], bad, 90, 500, "R12, check byte of a frame before the reply")
    if t2 is not None:
        await p.report([0x82, 0], t2, 90, 500, "R19 (both replies were cancelled)")
        await p.asked([0x08], t2, p.first)
    await p.acknowledge(1 if t2 is None else 0)
    await p.report([0x82, 1], p.t0, 90, 500, "R18 (a cancelled reply does not count)")
    await end(bench, pc, p)


@cocotb.test()
async def test_commands_of_a_slow_computer(dut):
    """The computer stops in a command. A request comes, and A is low when the reply to it is due (R14). The rest of the command
    comes when the node has accepted this request. So the reply to the repeat is empty (R15, R20), and it is the first send.
    When the exchange is over, the node has 1 ms, with bad frames on the wires (R13, the wrong headers); then the payload is
    in the next exchange (R21).
    In this exchange the computer takes nothing: the wires do not wait, and the 16 report bytes come later in their order.
    R18: after its acknowledge no reply comes for more than 3.3 ms. In this time R22: every kind of bad command, and the wires
    stay at rest. Then R21 with the payload that was loaded after the bad commands."""
    bench, pc, p = await start(dut)
    await p.say([0x01, 0x04, 0xA1, 0xB2])
    t0 = await p.request(1)
    load = cocotb.start_soon(say_after_81(p, [0xC3, 0xD4]))     # the node may take them now or after the exchange
    await a_low(p, t0)
    await p.asked([], t0)
    await a_high(p)
    await p.request(1)
    await p.reply(1, why="R15", rule="R20 (the payload was not complete at the first request, which fixes the reply)")
    await p.acknowledge(1)
    over = await p.report([0x82, 1], p.t0, 90, 500, "R18 (a reply that could not begin does not count)")
    for header in (0x02, 0x03, 0x07, 0x08, 0x11):
        await p.wrong(pulses_of([header, header]), f"header {header:02X}")
    await p.loaded(load, over)

    ask = [0xF0, 0xE1, 0xD2, 0xC3, 0xB4, 0xA5, 0x96, 0x87, 0x78, 0x69, 0x5A, 0x4B]
    async with pc.lock:
        await p.request(0, ask)
        await p.reply(0, [0xA1, 0xB2, 0xC3, 0xD4], rule="R21 (the command took long)")
        quiet = await p.acknowledge(0) + 3350
        await p.silent(p.t0 + 200)
    free = now()
    await p.report([0x81, 12, *ask], free, 0, 500, "R9 (the computer was slow)")
    await p.report([0x82, 1], free, 0, 500, "R18 (the computer was slow)")

    for data in ([0x00], [0x02], [0x81], [0xFF], [0x01, 0x00], [0x01, 0x41]):
        t = now()
        last = await p.say(data)
        await p.report([0x85], t, 0, last - t + 500, f"R22, {' '.join(f'{b:02X}' for b in data)}")
    await p.say([0x01, 0x02, 0x77] * 21 + [0x01, 0x02], "R22 (the 65 bytes after 01 41 are discarded)")
    await p.loaded(p.load([0x0D, 0x0E, 0x0F]))
    p.no_report("R22")
    await p.silent(quiet, "R18: after an acknowledge the node sends nothing")
    await p.exchange(1, [0x98], [0x0D, 0x0E, 0x0F], rule="R22 (what is discarded after a wrong N)")
    t = now()
    last = await p.say([0x01, 0xFF])
    await p.report([0x85], t, 0, last - t + 500, "R22, 01 FF")
    late = await p.say([0x03, 0x04, 0x05]) + 500        # a wrong 85 comes up to then
    for header in (0x24, 0x45, 0x80):
        await p.wrong(pulses_of([header, header]), f"header {header:02X} (after 01 FF, and 03 04 05 are discarded: R22)")
    await p.silent(late)
    await end(bench, pc, p)


def damage(rng, pulses):
    """One mistake in a good frame."""
    i, kind = rng.randrange(len(pulses)), rng.randrange(4)
    if kind == 0:
        return pulses[:-rng.randrange(1, 5)], "pulses missing at the end"
    if kind == 1:
        return pulses + [rng.randrange(4) for _ in range(rng.randrange(1, 5))], "pulses too many"
    if kind == 2:
        return change(pulses, i - i % 5 + 4, 1 - pulses[i - i % 5 + 4]), f"parity of byte {i // 5 + 1}"
    return change(pulses, i, (pulses[i] + rng.randrange(1, 4)) % 4), f"pulse {i + 1} on another wire"


@cocotb.test()
async def test_random_frames(dut):
    """Requests and replies with random contents, lengths and times of the partner, and damaged frames between them: all of R1
    to R13, R18 to R21. The computer sends its two commands at once, the node takes each when the exchange before is over. The
    second payload is in one exchange, though a new request and not an acknowledge closes it."""
    bench, pc, p = await start(dut)
    rng = random.Random(20261226)
    p.hold = p.gap = p.answer = p.free = lambda: rng.choice((0.5, 0.5, 0.5, 0.6, 0.8, 2.3))

    def some(least, most):
        return [rng.randrange(256) for _ in range(rng.randint(least, most))]

    first, second = some(1, 6), some(7, 11)
    pc.out += [0x01, len(first), *first, 0x01, len(second), *second]
    for left in (2 + len(second), 0):
        load = cocotb.start_soon(p.sent(left))
        for _ in range(5):
            header = rng.choice((0x00, 0x01, 0x00, 0x01, 0x04, 0x05))
            await p.wrong(*damage(rng, pulses_of(frame(header, [] if header & 4 else some(0, 6)))))
        await p.loaded(load)
        if left:
            await p.exchange(rng.randrange(2), some(0, 11), first, rule="R21")
    s, before = rng.randrange(2), None
    for answer in (second, [], [], [], [], [], []):
        ask = some(0, 11)
        t0 = await p.request(s, ask)
        await p.reply(s, answer, rule="R21")
        if before is not None:
            await p.report([0x82, 1], t0, 90, 500, "R19")
        await p.asked(ask, t0, p.first)
        s, before = 1 - s, s
    await p.acknowledge(before)
    await p.report([0x82, 1], p.t0, 90, 500, "R18")
    await end(bench, pc, p)
