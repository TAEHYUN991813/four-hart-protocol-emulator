# Tessel-4 칩 시험(두 번째 벌): 본문의 문장마다 그 문장을 모르고 어길 수 있는 경우를 골라 칩의 노드에 물어봄
"""The tests of a Tessel-4 node on the chip, written from spec.md alone.

Pins, in the order in which section 1 names the wires: P0 = CK, P1 = D0, P2 = D1, P3 = D2, P4 = D3.

Every test ends with book.judge(), which compares all commands, attempts and reports of the test with the text. Each fault
is one line: the statement, the time, what the text demands and what was seen."""
import os
import random

import cocotb
from cocotb.triggers import Timer

from node import end_node, start_node
from partner_inv_n4 import CK, D, OK, SILENT, US, Book, Partner, Say, now, right, table_order, us
from wires import driven


async def until(t):
    if t > now():
        await Timer(t - now(), "ns")


async def begin(dut, plan=(), fine=False):
    """The node 50 us after power-up, with the partner and the computer's book. Section 1: from here on the rest levels hold."""
    bench, pc = await start_node(dut)
    power_up = now() - 50 * US
    await Timer(500, "ns")
    seen = [bench.other(p) for p in (CK, *D)]
    assert seen == [0, None, None, None, None], \
        f"R1 broken at {us(now())}: from 50 us after power-up CK is driven low and D0..D3 are released; the node drives {seen} on [CK, D0, D1, " \
        "D2, D3] (None: released), 50.5 us after the start of its program"
    partner = Partner(bench, plan, fine=fine)
    return bench, pc, partner, Book(pc, bench.xfer, partner, power_up)


def compare(book, *more):
    """Compares everything that happened with the text; if a statement is broken, the log tells the whole story of the test."""
    book.judge()
    for fault in more:
        book.faults.add(*fault)
    if book.faults or os.environ.get("STORY"):
        cocotb.log.info("what happened in this test:\n%s", book.story())
    assert not book.faults, str(book.faults)


async def finish(bench, pc, book, *more, linger_us=120):
    """The end of every test: waits for the last report, then compares."""
    await book.done(linger_us)
    compare(book, *more)
    await end_node(bench, pc)


# ---- 1
@cocotb.test()
async def power_up(dut):
    """R1, R18, R21, R22, R23 from the reset on: CK, once low, does not rise and D0..D3 are not driven low before 50 us; a bad command
    sent at once is reported within 500 us, although no attempt may start yet; a block sent at once starts 1000 to 1500 us
    after power-up, with SEQ 0."""
    wrong, state = [], {"low": False, "on": True}

    async def watch(pin):
        line = getattr(dut, f"p{pin}")
        while state["on"]:
            await line.value_change
            level = str(line.value)
            if state["on"] and pin == CK:
                if state["low"] and level == "1":
                    wrong.append(("R1", "after power-up CK, once low, does not rise before the first attempt (section 1); it rose", now()))
                state["low"] |= level == "0"
            elif state["on"] and driven(dut.uio_oe, dut.uio_out, pin) == 0:
                wrong.append(("R1", f"D0..D3 are not driven low between power-up and the first attempt (section 1); D{pin - 1} was", now()))

    for pin in (CK, *D):
        cocotb.start_soon(watch(pin))
    bench, pc, partner, book = await begin(dut, [right(1)])
    state["on"] = False
    book.send([0x00])
    book.block([0x3C, 0x5A])
    await finish(bench, pc, book, *wrong)


# ---- 2
EXAMPLES = (
    ("01 13 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D 1E 1F 20 21 22",
     "0011 0001 0000 0000 0111 0000 0000 0001 1000 0001 0000 0010 0001 0001 1001 0001 0001 0010 0010 0001 1010 0001 0010 0010 "
     "0011 0001 1011 0001 0100 0001 1100 0001 0101 0001 1101 0001 0110 0001 1110 0001 0111 0001 1111 0001 1100 1101"),
    ("01 03 FF 80 7F", "0011 0000 0001 0000 1001 0001 1111 1111 0000 1000 1111 0111 0000 0000"))


@cocotb.test()
async def both_examples(dut):
    """Section 9 slot by slot, with the tables of the text; the node's drive of D0..D3 is looked at every 20 ns (R1 to R8, R12 to R14)."""
    plan = [Say({3: 0x6}), SILENT, Say({1: 0x9})]
    bench, pc, partner, book = await begin(dut, plan, fine=True)
    for command, _ in EXAMPLES:
        book.send(bytes.fromhex(command))
    await book.done()
    slots, faults = [[int(x, 2) for x in table.split()] for _, table in EXAMPLES], []
    seen = [(a.nibbles, a.window, a.slots) for a in partner.attempts]
    want = [(slots[0], [15, 15, 6], 51), (slots[1], [15] * 20, 35), (slots[1], [9], 17)]
    for i, (x, y) in enumerate(zip(seen, want)):
        if x != y:
            faults.append(("section 9", f"attempt {i + 1} of the examples: the text demands the frame nibbles, the window and the number of slots {y}, "
                           f"seen {x}", partner.attempts[i].start))
    if pc.got != [0x10, 0x01, 0x10, 0x02]:
        faults.append(("R16", f"the examples end with the reports 10 01 and 10 02; the computer got {bytes(pc.got).hex(' ')}"))
    await finish(bench, pc, book, *faults)


# ---- 3
SUMS = ([0x00], [0xFF], [0xFE], [0xFE, 0x01], [0xFF, 0xFE], [0x01, 0xFF], [0xFF, 0xFF, 0xFF], [0x55, 0x56, 0x55], [0xFF] * 4, [0xFF] * 4 + [0x02])


@cocotb.test()
async def every_window_slot(dut):
    """R9, R10, R12, R16: the right answer in each of W1 to W20. The partner changes its data as early (0.3 us) and as late (1.5 us) after the
    rising edge as section 2 allows, the four wires up to 60 ns apart. R7: the payloads have sums of 0, 255, 254, 509, 510, 765 and
    1020 and just above, so that SUM is 00 (never FF), FE, 01 or 02. R22: the commands wait in the queue, so each frame starts 30 to 530 us
    after the last falling edge of the one before."""
    slots = [k for pair in zip(range(1, 11), range(20, 10, -1)) for k in pair]
    times = [dict(on=300, off=300), dict(on=1500, off=1500, spread=60, order=(3, 2, 1, 0)), dict(on=1500, off=300, spread=60),
             dict(on=300, off=1500, spread=40, order=(1, 3, 0, 2))]
    plan = [right(k, **times[(i + i // 4) % 4]) for i, k in enumerate(slots)]
    bench, pc, partner, book = await begin(dut, plan)
    for block in SUMS + SUMS[1:] + SUMS[:1]:            # each of them once with SEQ 0 and once with SEQ 1
        book.block(block)
    await finish(bench, pc, book)


# ---- 4
@cocotb.test()
async def every_wrong_nibble(dut):
    """R10, R11, R12, R14, R16: for each value of SEQ all 14 nibbles that are neither 0xF nor the right answer; each of them fails its attempt
    with one closing slot, then the same frame comes again, until the right answer comes in the third or fourth attempt, once in W20 of
    the fourth."""
    left = [[x for x in range(15) if x != good] for good in (0x6, 0x9)]
    left[0].insert(0, left[0].pop(left[0].index(0x9)))      # the right answer of the other SEQ first
    left[1].insert(0, left[1].pop(left[1].index(0x6)))
    plan, blocks = [], []
    for j in range(10):
        mine = left[j % 2]
        for i in range(min(3, len(mine))):
            plan.append(Say({1 + (i + j) % 2: mine.pop(0)}, on=(300, 900, 1500)[i], off=(1500, 900, 300)[i]))
        plan.append(right(20 if j == 3 else 1 + j % 2))
        blocks.append([0xA0 + j])
    assert left == [[], []]
    bench, pc, partner, book = await begin(dut, plan)
    for b in blocks:
        book.block(b)
    await finish(bench, pc, book)


# ---- 5
@cocotb.test()
async def giving_up(dut):
    """R13, R14, R15, R17, R18, R19: four attempts without an answer, and four with wrong nibbles, the last of them in W20. After each of the two
    the bad commands that wait in the queue are reported within 500 us each (R20, R21, R23), although no attempt may start for
    1000 us, and they change neither this time nor the sequence bit; the next block starts 1000 to 1500 us after the last
    falling edge with the other SEQ, and gets its own four attempts."""
    plan = [SILENT] * 4 + [right(1)] + [Say({1: 0x0}), Say({2: 0x9}), Say({1: 0xE}), Say({20: 0x7})] + [Say({1: 0x6}), right(2), right(1)]
    bench, pc, partner, book = await begin(dut, plan)
    book.block([0x81])
    book.send([0x33], [0x01, 0x00])
    book.block([0x42, 0x24])
    book.block([0x99])
    book.send([0xFF], [0x01, 0x80])
    book.block([0x18])
    book.block([0xE7])
    await finish(bench, pc, book)


# ---- 6
@cocotb.test()
async def faulty_partner(dut):
    """Section 4: "If a partner breaks these rules, the node still ignores the turn slot, everything after the first window value other than
    0xF, and everything after W20"; and it reads D0..D3 at each falling edge, so that what a partner drives only between two falling
    edges, at least 1.4 us before and 2 us after them, is no window value (R9, R11, R12, R13, R16)."""
    late = dict(on=1500, off=1500)                      # the node has released the wires by 1.2 us, so nobody fights
    plan = [Say({0: OK}, **late),                       # SEQ 0: the right nibble in the turn slot only, then 20 times 0xF: failed
            Say({0: 0x3, 1: OK}, **late),               # a wrong nibble in the turn slot, the right one in W1: attempt 2 succeeds
            Say({0: OK, 1: 0x6}, **late),               # SEQ 1: right in the turn slot, wrong in W1: failed
            Say({2: 0x5, 3: OK, 4: OK}),                # wrong in W2, right in the closing slot and after it: failed
            Say({20: 0x0, 21: OK}),                     # wrong in W20, right in the closing slot: failed
            Say({2: OK, 3: 0x6, 4: 0x6}),               # right in W2, wrong in the closing slot and after it: attempt 4 succeeds
            Say({21: OK}),                              # SEQ 0: right where W21 would be, CK is low by then: failed
            Say({20: OK, 21: 0x9}),                     # right in W20, wrong in the closing slot: attempt 2 succeeds
            Say({0: 0x0, 21: OK, 22: OK}, **late),      # SEQ 1: turn slot and after W20: failed
            Say({1: 0x9, 2: 0x9, 3: 0x9}),              # the right answer held for three slots: attempt 2 succeeds, one closing slot
            Say({5: OK}, pokes=[(1, 1500, 3500, 0x1), (2, 7000, 9000, 0x8), (3, 1500, 3500, OK), (4, 7000, 9000, OK)])]
    #                                                     SEQ 0: wrong and right nibbles between the falling edges, the right one in W5
    bench, pc, partner, book = await begin(dut, plan)
    for b in ([0x11], [0x22, 0x33], [0x44], [0x55], [0x66]):
        book.block(b)
    await finish(bench, pc, book)


# ---- 7
@cocotb.test()
async def block_lengths(dut):
    """R4, R5, R6, R7, R8, R22: the ends of the range of N one after the other, and tables whose last row is full, one byte long or one byte short
    of full. All bytes of a block are different, so that every byte in a wrong place shows. The bytes come as fast as the node takes
    them; a block of 64 must start within 500 us after its last byte like any other. R11, R14: its first attempt gets a wrong nibble,
    and also a frame of 64 bytes must come again unchanged and within 30 to 100 us."""
    rng = random.Random(0x7E55E1)
    bench, pc, partner, book = await begin(dut, [Say({1: 0x9})])
    for n in (64, 1, 47, 8, 9):                         # 47 = 2F: the wires do not move in slot 1
        await book.quick(rng.sample(range(256), n))
    await finish(bench, pc, book)


# ---- 8
@cocotb.test()
async def bad_commands(dut):
    """R18, R20, R21, R23: first bytes that differ from 0x01 in one bit, report codes and the ends of the range; N = 0, 65 and above up to 255. Each is
    reported with the offending byte, only that byte (or 01 and N) is consumed, nothing moves on the wires, and the blocks between
    them keep the order of the reports and the sequence bit."""
    first = [0x00, 0x03, 0x05, 0x09, 0x11, 0x21, 0x41, 0x81, 0x02, 0x10, 0x1F, 0x7F, 0x80, 0xFE, 0xFF]
    number = [0, 65, 66, 72, 96, 127, 128, 129, 160, 192, 193, 254, 255]
    bench, pc, partner, book = await begin(dut)
    book.send(first[:8], *([1, n] for n in number[:7]))
    book.block([0x01])                                  # SEQ 0; its payload looks like a command
    book.send(*([1, n] for n in number[7:]))
    book.block([0x01, 0x41])                            # SEQ 1
    book.send(first[8:])
    book.block([0x00])                                  # SEQ 0
    await finish(bench, pc, book)


# ---- 9
async def over(partner, number, limit_us):
    """Waits for the last falling edge of attempt `number` of the test, at most limit_us."""
    end = now() + limit_us * US
    while now() < end and not (len(partner.attempts) >= number and partner.attempts[number - 1].over):
        await Timer(1, "us")


@cocotb.test()
async def slow_computer(dut):
    """Section 7, R1, R17, R22, R23: the node waits for missing bytes without limit, starts nothing before the last one, and sends the report of
    the command before in the meantime; a complete command starts in time although the computer has stopped; no report is lost or
    reordered when more of them wait than the node's queue holds."""
    bench, pc, partner, book = await begin(dut, [Say({1: x}) for x in (0x9, 0x0, 0xE, 0x7)])
    book.block([0xD2])                                  # SEQ 0: fails four times
    book.send([0x01, 0x02, 0xC3])                       # a block of two (SEQ 1) without its last byte, which comes 1400 us after the
    await over(partner, 4, 4000)                        # last falling edge, when G is over for long: must start within 505 us
    await Timer(1400, "us")
    book.send([0x3C])
    await book.done(linger_us=5)
    for part, pause in (([0x01], 1100), ([0x00], 0)):   # a bad N that comes late
        book.send(part)
        await Timer(pause + 1, "us")
    await book.done(linger_us=5)
    async with book.hold():                             # the computer stops, and no report waits for it
        await book.feed([0x01, 0x01, 0x77])             # SEQ 0: must start within 505 us
        await over(partner, len(partner.attempts) + 1, 800)
        await Timer(20, "us")
        await book.feed([0x5E, 0x01, 0x00, 0xA5])       # with the report of the block four reports, twice as many as the queue holds
        book.send([0x01, 0x01, 0x88])                   # SEQ 1: these follow when the computer goes on
        await Timer(700, "us")
    await finish(bench, pc, book)


# ---- 10
async def peek(partner, book, number, window_slot):
    """In attempt `number`, whose answer comes in `window_slot`: looks into the node's output queue with a transfer that ends 0.5 us before the falling
    edge of the closing slot. Returns the number of bytes there and the time."""
    while len(partner.attempts) < number:
        if book.idle():
            return 0, now()
        await Timer(1, "us")
    a = partner.attempts[-1]
    async with book.hold():
        t = now()
        await book.counts()                             # how long this transfer takes
        t = now() - t
        while a.last_fall is None or len(a.window) < window_slot - 1 or partner.rise < partner.fall:
            if partner.kind in ("rest", "ignored") or now() - partner.last_change > 100 * US:
                return 0, now()                         # the attempt went on otherwise: the judge says how
            await Timer(100, "ns")
        await until(partner.rise + 14_500 - t)
        waiting = (await book.counts())[1]
    return waiting, now()


@cocotb.test()
async def start_and_report_times(dut):
    """R19, R22, R23 and section 7: a report is sent after its cause, the falling edge of the closing slot, not as soon as the answer is known; and E is the
    later of its two times also when the last byte comes just before the 30 us or the 1000 us are over, or long after them."""
    plan = [right(4)] + [Say({1: 0x8})] * 3 + [Say({4: 0x8})]
    bench, pc, partner, book = await begin(dut, plan)
    book.block([0x5C])
    early = [await peek(partner, book, 1, 4)]
    book.block([0xA3])
    early.append(await peek(partner, book, 5, 4))
    for number, after in ((5, 997), (6, 28), (7, 400)):
        book.send([0x01, 0x01])                         # all but the last byte, while attempt `number` is on the wires
        while len(partner.attempts) < number and not book.idle():
            await Timer(1, "us")
        if after > 100:
            await over(partner, number, 1000)
            await until(partner.fall + (after - 60) * US)
        async with book.hold(brief=after > 100):        # the last byte arrives `after` us after the last falling edge
            room = (await book.counts())[0] < 4         # else the node has not taken the command before: the judge says it
            await over(partner, number, 1000)
            await until(partner.fall + after * US - book.link)
            if room:
                await book.put(after & 0xFF)
    faults = [("R23", f"the node sends both bytes of a report after its cause, the last falling edge of CK of the deciding attempt (section 7); {waiting} "
               f"byte(s) of {what} were in its output queue before the falling edge of the closing slot", t)
              for (waiting, t), what in zip(early, ("10 01 (right answer in W4)", "11 04 (fourth attempt, wrong nibble in W4)")) if waiting]
    await finish(bench, pc, book, *faults)


# ---- 11
@cocotb.test()
async def random_talk(dut):
    """All statements together: 20 blocks with random contents (fixed seed), some of them with failed attempts of every kind, sent early, late or
    in one go, with bad commands between them; random answer slots and random times of the partner inside its limits."""
    rng = random.Random(20261227)
    lengths = [1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 4, 4, 5, 6, 7, 10, 11, 12, 13]
    rng.shuffle(lengths)
    fails = [1, 2, 3] + [0] * (len(lengths) - 3)
    rng.shuffle(fails)

    def times():
        return dict(on=rng.randrange(300, 1501, 20), off=rng.randrange(300, 1501, 20), spread=rng.choice((0, 20, 60)), order=rng.sample(range(4), 4))

    plan, seq = [], 0
    for f in fails:
        for _ in range(f):
            bad = rng.choice([x for x in range(15) if x != (0x9 if seq else 0x6)])
            plan.append(SILENT if rng.randrange(4) == 0 else Say({rng.randint(1, 5): bad}, **times()))
        plan.append(right(rng.choice((1, 1, 1, 2, 2, 3, 5)), **times()))
        seq ^= 1
    bench, pc, partner, book = await begin(dut, plan)
    for n in lengths:
        payload = [rng.randrange(256) for _ in range(n)]
        way = rng.randrange(6)
        if way == 0:                                    # after a pause
            await book.done(linger_us=rng.randrange(20, 120))
        if way in (1, 2):
            book.send(rng.choice(([rng.randrange(2, 256)], [1, rng.randrange(65, 256)], [1, 0])))
        if way == 3 or n > 4:
            while pc.out and not book.idle():
                await Timer(5, "us")
            await Timer(6, "us")                        # the last byte of pc.out is on its way
            await book.quick(payload)
        else:
            book.block(payload)
    await finish(bench, pc, book)
