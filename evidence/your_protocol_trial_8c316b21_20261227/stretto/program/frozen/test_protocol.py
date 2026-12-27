# Stretto 의 시험: 칩의 노드와 상대 장치 모형을 여덟 핀에서 만나게 하고, 컴퓨터가 받은 보고를 확인
"""The tests of Stretto. Pins: S0, S1, S2, S3 on P0, P1, P2, P3 and A0, A1, A2, A3 on P4, P5, P6, P7.

A test says what the computer sends and what the partner does after each call. The partner checks every wire and every report
of every frame, each with its limits (partner.py). Most tests give the computer all commands at once: they wait in the chip,
the next call comes soon, and the simulated time stays short. A right frame follows each wrong one.

In the tests with faults the second subject begins 200 us after its call, as late as it may. Meanwhile the computer sends the
next commands, so that a node that would call too soon can do it."""
import random

import cocotb
from cocotb.triggers import First, Timer
from node import end_node, start_node
from partner import Partner, Subject, check, digits, message, until

# The slowest node that the text allows needs up to 1.9 ms for a frame, so 20 ms are too few for it. Every single wait has its
# own limit: a node that does nothing fails after 2 ms at most.
LIMIT_MS = 100


def some(chance, n):
    return [chance.randrange(256) for _ in range(n)]


def soon(chance):
    """From the call to the subject: the shortest time that the text allows, or a little more."""
    return chance.choice((5000, chance.randrange(5000, 15_000)))


def right(partner, chance, n=None, length=None, **how):
    """A right exchange with random bytes, short if nothing else is said."""
    how.setdefault("delay", soon(chance))
    partner.command(some(chance, n or chance.choice((1, 1, 1, 2))), message(some(chance, length or chance.choice((1, 1, 2))), **how))


def almost(chance, n):
    """The digits of n notes that are a right subject as far as the whole bytes go."""
    data = some(chance, max(n // 4 - 1, 0))
    return digits(data + [check(data)] * (n > 3)) + digits(some(chance, 1))[:n % 4]


async def finish(partner):
    """Every command has had its call and its report, and nothing more comes."""
    await partner.settle()
    await partner.nothing(70)


@cocotb.test()
async def test_examples(dut):
    """R2, R3, R5 to R8, R13: both examples of the text, note by note, with the levels after them. In a third frame the 77 of the
    second command must not come back."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner = Partner(bench, pc)
    for own, subject, places, s_wires, a_wires, report, levels in (
        ([0xC6], message([0xE4, 0x1B], 0xBC, steps=(1, 2, 1, 1, 1, 2, 2, 1)),
         [0, 1, 3, 4, 5, 6, 8, 10, 11, 12, 13, 14], [3, 1, 2, 2, 2, 3, 1, 0, 2, 1, 0, 0], [0, 2, 2, 0, 0, 1, 3, 2, 2, 3, 0, 0],
         [0x4F, 0x02, 0xE4, 0x1B], [0, 0, 1, 1, 1, 0, 1, 1]),
        ([0x5A, 0x77], message([0x2D], 0x33, steps=(2, 1, 1, 1, 1, 1, 1)),
         [0, 2, 3, 4, 5, 6, 7, 8], [0, 2, 1, 2, 2, 1, 1, 0], [1, 0, 1, 0, 1, 3, 1, 3],
         [0x58], [0, 1, 0, 1, 0, 0, 1, 1])):
        assert (subject.places, [wire for _, wire in subject.changes]) == (places, s_wires), "the partner itself is wrong"
        partner.command(own, subject)
        await partner.settle()
        heard = partner.frames[-1].heard
        assert [wire for _, wire in heard] == a_wires, f"R5, R6: the wires of the answer are {heard}"
        assert [round((time - 11250) / 1500) for time, _ in heard] == places, f"R3: the times of the answer are {heard}"
        assert pc.got[-len(report):] == report, f"R7, R8: the computer has got {pc.got}"
        assert [bench.level(pin) for pin in range(8)] == levels, "R13: the levels after the frame are not those of the text"
    partner.command([0x5A], message([0x2D, 0x00, 0xFF]))
    await finish(partner)
    await end_node(bench, pc)


async def high_since_power_up(dut):
    """R1 for the time before start_node returns. There is no bench yet, so this looks at the wires themselves."""
    await Timer(1, "us")                    # the reset
    wires = [getattr(dut, f"p{pin}") for pin in range(8)]
    while True:
        low = [name for name, wire in zip(("S0", "S1", "S2", "S3", "A0", "A1", "A2", "A3"), wires) if str(wire.value) == "0"]
        assert not low, f"R1: {', '.join(low)} low before the first command"
        await First(*[wire.value_change for wire in wires])


@cocotb.test()
async def test_commands(dut):
    """R1, R2, R15: from the reset on all wires stay high until a whole command has come. The computer pauses between any two
    bytes of a command, once for longer than a call may take, and once a part of a command waits while a frame runs."""
    watch = cocotb.start_soon(high_since_power_up(dut))
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(2)
    watch.cancel()
    await partner.nothing(70)
    for pauses in ((100,), (50, 50, 1250)):
        command = partner.plan(some(chance, len(pauses)), message(some(chance, 2), delay=soon(chance)))
        for byte, pause in zip(command, pauses):
            partner.send([byte])
            await partner.nothing(pause)
        partner.send(command[-1:])
        await partner.settle()
    right(partner, chance)
    more = [2] + some(chance, 2)
    partner.send(more[:2])
    await partner.settle()
    await partner.nothing(70)
    partner.plan(more[1:], message(some(chance, 3), delay=soon(chance)))
    partner.send(more[2:])
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_rhythm(dut):
    """R3, R4: steps of one place, of two places and mixed, with every note 100 ns early or late. In half of the frames each byte
    is the check byte of those before it, so that the subject could end after each byte and only the silence tells the end."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(3)
    for steps in ((1,), (2,), (2, 1, 1)):
        for off in ((100,), (-100,), (100, -100), (-100, 100)):
            data = some(chance, 3)
            if len(off) > 1:
                data = data[:1]
                while len(data) < 3:
                    data.append(check(data))
            partner.command(some(chance, 2), message(data, steps=steps, off=off, delay=soon(chance)))
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_lengths(dut):
    """R5 to R7, R14: the shortest and the longest subject, the longest one with the widest steps; as many own bytes, fewer and
    more. No byte of an earlier command may come instead of a missing one. Last, each digit against each own digit."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(4)
    for n, length, steps in ((1, 32, (1,)), (32, 32, (2,)), (1, 7, (1, 2)), (5, 1, (1,)), (1, 5, (1,)), (3, 4, (2, 1)), (1, 1, (2,))):
        right(partner, chance, n, length, steps=steps, off=(100, -100, 0))
    partner.command([0x1B] * 4, message([0x00, 0x55, 0xAA, 0xFF]))
    partner.command([0xFF, 0xFF], message([0x00, 0x00]))
    partner.command([0x00], message([0xFF]))
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_wrong_check(dut):
    """R5, R8, R13, R16: a last byte that has the same remainder as the check byte, and one with a single wrong bit in each digit.
    The answer is complete and the report is 58. The lowest check byte 00 and the highest FA come here in right frames, too, from
    the partner and from the node."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(5)
    for k, own in ((0, 0xFB), (2, 0xF5), (4, 0xE6)):            # the check byte is k, and that of the right answer is 00, 04 and FA
        partner.command(some(chance, 1), message([0xF6 + k], 0xFB + k, delay=soon(chance)))
        partner.command([own], message([0xF6 + k], k, delay=soon(chance) if k else 200_000))
    partner.command(some(chance, 1), message([0xF5], 0xFA, delay=soon(chance)))
    for bit in (0, 3, 4, 7):
        data = some(chance, chance.choice((1, 1, 2)))
        partner.command(some(chance, 1), message(data, check(data) ^ 1 << bit, delay=soon(chance)))
        right(partner, chance)
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_wrong_length(dut):
    """R9, R13, R16: subjects of 1 to 7 notes, and of more that are no whole bytes. Up to the last whole byte each of them is a right
    subject, and the one of 4 notes is the check byte of no data at all."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(6)
    for n in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 131):
        steps = (2, 1) if n < 100 else (1,)
        partner.command(some(chance, chance.choice((1, 1, 2))), Subject(almost(chance, n), steps, (100, -100, 0), delay=soon(chance)))
        right(partner, chance, delay=200_000 if n == 1 else soon(chance))
    await finish(partner)
    await end_node(bench, pc)


CHORDS = (                                  # the notes before the chord, its wires, the wires that change after it, the steps
    (3, (0, 2), [], (1, 2, 1)),             # the example of the text: places 0, 1, 3 and 4
    (0, (0, 1), [], (1,)),                  # the first place, and nothing, notes, chords or both after it
    (0, (2, 3), [(1,), (1,), (3,), (0,), (0,)], (2, 1)),
    (0, (0, 1, 2, 3), [(0, 1, 2, 3), (1, 3)], (1, 2)),
    (0, (0, 1, 3), [(0,), (0, 2), (2,), (1, 2, 3)], (1,)),
    (1, (1, 2), [(0,)], (2,)),
    (4, (1, 3), [(2,), (2,), (1,), (0,)], (1,)),
    (5, (0, 1, 2), [(3,), (1, 2)], (2, 2, 1)),
    (7, (1, 2, 3), [], (1,)),               # in the place of the last of 8 notes
    (8, (0, 3), [], (2, 1)),                # after 8 notes that are a right subject
    (8, (0, 2, 3), [(1,)] * 4, (2,)),
    (12, (0, 1, 2, 3), [], (1,)),
)


@cocotb.test()
async def test_chords(dut):
    """R10, R13, R16: each pair, each three and all four wires on one place, up to 200 ns apart, on the first, a middle and the last
    place, with nothing, notes and chords after them. Then two of the longest subjects: one with wide steps after the chord, where a
    node that takes them for the end shows itself by its report or its call, and one with the chord on the very last place. The seed
    is chosen so that these frames begin from each of the 16 levels of S0 to S3 and each of the 16 levels of A0 to A3."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(455)
    spreads = ((-100, 100), (100, -100), (0, 0), (100, 100), (-100, -100, 100))
    for i, (before, wires, after, steps) in enumerate(CHORDS):
        partner.command(some(chance, 1 + before // 5), Subject(almost(chance, before) + [wires] + after, steps, (100, -100), spreads[i % 5], soon(chance)))
        right(partner, chance, delay=soon(chance) if i else 200_000)
    after = [tuple(chance.sample(range(4), chance.choice((1, 1, 1, 2, 3, 4)))) for _ in range(126)]
    for items, steps in ((almost(chance, 5) + [(0, 3)] + after, [2] * 50 + [1] * 81), (almost(chance, 131) + [(0, 1)], (1,))):
        partner.command(some(chance, 2), Subject(items, steps, (-100, 100), delay=soon(chance)))
        right(partner, chance)
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_no_subject(dut):
    """R11, R12, R16: no subject comes, first after power-up and then after each kind of frame. The right ones after that begin 5 us
    after the call or 200 us after it, as late as they may, and then they last for longer than the node would wait for them."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(8)
    none = Subject([])
    for before, delay in (
            ([], 200_000),                                      # after power-up
            ([none], 5000),                                     # after a right frame, and after a frame without a subject
            ([message([0x2D], 0x33, delay=5000)], 5000),        # after a wrong check byte
            ([Subject(almost(chance, 5), delay=5000)], 200_000),                # after a wrong length
            ([Subject([1, 2, (0, 1, 3), (2,)], delay=5000)], 5000)):            # after a chord
        for subject in before + [none]:
            partner.command(some(chance, 1), subject)
        right(partner, chance, length=4, steps=(2,), delay=delay)
    await finish(partner)
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_computer(dut):
    """R14, R15: the computer stops before the end of a frame. Three reports have to wait, the first one longer than the queue of the
    chip, and the commands of the next frames are there already. Then it looks at the chip only now and then: every byte of a
    command and every part of a report comes late."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(9)
    right(partner, chance, 2, 12, steps=(2,))
    right(partner, chance, 1, 4)
    partner.command(some(chance, 1), Subject([]))
    frame = await partner.called()
    await until(frame.last - 40_000)
    await partner.hold(450)
    right(partner, chance, 2, 9)
    right(partner, chance, 1, 2)
    for _ in range(7):
        await partner.hold(60)
    await finish(partner)
    await end_node(bench, pc)


def anything(chance, wrong):
    """A random subject: a right one, or one with a random fault."""
    how = dict(steps=[chance.choice((1, 2)) for _ in range(140)], off=[chance.randrange(-100, 101) for _ in range(140)],
               spread=[chance.randrange(-100, 101) for _ in range(9)], delay=chance.choice((5000, chance.randrange(5000, 40_000))))
    if wrong == "check":
        data = some(chance, chance.randrange(1, 6))
        return message(data, chance.choice([last for last in range(256) if last != check(data)]), **how)
    if wrong == "length":
        return Subject(digits(some(chance, 6))[:chance.choice([n for n in range(1, 24) if n < 8 or n % 4])], **how)
    if wrong == "chord":
        after = [tuple(chance.sample(range(4), chance.randrange(1, 5))) for _ in range(chance.randrange(8))]
        return Subject(almost(chance, chance.randrange(16)) + [tuple(chance.sample(range(4), chance.randrange(2, 5)))] + after, **how)
    return message(some(chance, chance.choice((1, 2, 3, 4, 6, 12))), **how)


@cocotb.test()
async def test_random(dut):
    """R3 to R10, R13 to R16: 22 frames with random bytes, lengths, rhythms, times and faults, a right one after each wrong one, and a
    computer that stops now and then."""
    bench, pc = await start_node(dut, LIMIT_MS)
    partner, chance = Partner(bench, pc), random.Random(10)
    for i in range(11):
        for wrong in (("check", "length", "chord")[i % 3], None):
            partner.command(some(chance, chance.choice((1, 1, 1, 2, 5))), anything(chance, wrong))
    for _ in range(8):
        await partner.hold(chance.randrange(80))
        await Timer(chance.randrange(150), "us")
    await finish(partner)
    await end_node(bench, pc)
