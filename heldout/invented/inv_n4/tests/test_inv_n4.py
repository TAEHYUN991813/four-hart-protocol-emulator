# Tessel-4 노드(칩)의 시험: 본문 8절의 R1 ~ R23 을 선과 컴퓨터 쪽에서 판정
"""The pins, in the order in which section 1 names the wires: P0 = CK, P1 = D0, P2 = D1, P3 = D2, P4 = D3.

In every test the partner (partner_inv_n4.py) checks each slot of each attempt: levels at rest (R1), the times of CK (R2) and
of the data (R3), who drives D0..D3 (R1, R8), the frame (R4 to R7, R14, R18), the end of the attempt (R12, R13), and the pause
before it (R14, R15, R19, R22). The desk checks every report and its time (R16, R17, R20, R21, R23) and the first edge of
every command against the moment when its last byte came into the queue of the chip (R22). The tests below only choose what
the computer sends and what the partner answers.

A limit never counts from the start of a wait alone: the desk gives up when neither a wire nor a byte has moved for 2.5 ms."""
import random

import cocotb
from cocotb.triggers import First, RisingEdge, Timer
from node import end_node, start_node
from partner_inv_n4 import RIGHT, US, Answer, Desk, Partner, now

CK, D0, D1, D2, D3 = range(5)
SILENT = Answer({})                                                      # the answer got lost
CORNERS = [dict(drive=a, release=b, spread=60, down=down)                # the partner's earliest and latest changes
           for a, b, down in ((300, 300, False), (1440, 300, True), (300, 1440, True), (1440, 1440, False))]


async def from_reset_on(dut):
    """Before start_node() returns: D0..D3 stay released, and CK does not rise once the program has pulled it low."""
    await RisingEdge(dut.rst_n)
    lines, low = [getattr(dut, f"p{pin}") for pin in (CK, D0, D1, D2, D3)], False
    while True:
        await First(*[x.value_change for x in lines])
        ck, *data = [str(x.value) for x in lines]
        assert "0" not in data, f"R1: a data wire goes low while the program starts (D0..D3 = {data})"
        assert not (low and ck == "1"), "R1: CK rises while the program starts"
        low = low or ck == "0"


async def begin(dut):
    watch = cocotb.start_soon(from_reset_on(dut))
    bench, pc = await start_node(dut)
    watch.cancel()
    partner = Partner(bench, now() - 50 * US)                            # the program has been running for 50 us
    return bench, pc, partner, Desk(pc, partner, bench)


# ---- section 9, copied from the text: the bytes of the computer, the slots (D3 D2 D1 D0), the reports

EX1_IN = "01 13 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D 1E 1F 20 21 22"
EX1_SLOTS = """0011 0001 0000 0000 0111 0000 0000 0001 1000 0001 0000 0010 0001 0001 1001 0001 0001 0010 0010 0001 1010 0001 0010 0010
               0011 0001 1011 0001 0100 0001 1100 0001 0101 0001 1101 0001 0110 0001 1110 0001 0111 0001 1111 0001 1100 1101"""
EX2_IN = "01 03 FF 80 7F"
EX2_SLOTS = "0011 0000 0001 0000 1001 0001 1111 1111 0000 1000 1111 0111 0000 0000"


@cocotb.test()
async def test_both_examples(dut):
    """R4 to R7, R9, R10, R12, R13, R14, R16, R18: slot by slot and byte by byte as in section 9."""
    bench, pc, partner, desk = await begin(dut)
    for text, answers in ((EX1_IN, [Answer({3: RIGHT})]), (EX2_IN, [SILENT, Answer({1: RIGHT})])):
        data = list(bytes.fromhex(text))
        assert desk.order(data[2:], *answers) == data
        pc.out += data
    await desk.finish()
    seen = [" ".join(f"{x:04b}" for x in a.nibbles) for a in partner.log]
    assert seen == [" ".join(t.split()) for t in (EX1_SLOTS, EX2_SLOTS, EX2_SLOTS)], f"R4 to R7: the slots differ from the examples: {seen}"
    assert [a.slots for a in partner.log] == [51, 35, 17], f"R12, R13: the attempts have {[a.slots for a in partner.log]} slots, not 51, 35, 17"
    assert bytes(pc.got) == bytes.fromhex("10 01 10 02"), f"R16: the reports are {bytes(pc.got).hex(' ')}, not 10 01 10 02"
    await end_node(bench, pc)


@cocotb.test()
async def test_random_frames_answered_in_every_window_slot(dut):
    """R9, and R4 to R7 with random contents: 20 commands from a fast computer that keeps the queue full, answered in W1 to W20
    in a mixed order, with the partner's changes at the ends of 0.3 to 1.5 us and between them. The lengths give the last row of
    the table every width, and the table up to 8 rows."""
    bench, pc, partner, desk = await begin(dut)
    dice = random.Random(4)
    lengths = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21, 24, 25, 33]
    slots = list(range(1, 21))
    dice.shuffle(lengths)
    lengths.insert(0, 63)                                # its bytes come while the node waits after power-up
    dice.shuffle(slots)
    data = []
    for i, (n, k) in enumerate(zip(lengths, slots)):
        times = CORNERS[i // 2 % 4] if i % 2 else dict(drive=dice.randrange(300, 1460, 20), release=dice.randrange(300, 1460, 20), spread=40)
        data += desk.order(dice.choices(range(256), k=n), Answer({k: RIGHT}, **times))
    await desk.pour(data)
    await desk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_longest_frame_and_sums(dut):
    """R5, R6, R7, R14: 64 bytes, sent twice because the first answer is wrong, then short frames whose sums lie at the turn of
    modulo 255 (0xFF is never right)."""
    bench, pc, partner, desk = await begin(dut)
    longest = list(range(0xC0, 0x100))
    random.Random(64).shuffle(longest)
    sums = [(longest, 0x18), ([0xFF], 0x00), ([0xFE], 0xFE), ([0x00], 0x00), ([0xFF, 0x01], 0x01), ([0x80, 0x7F], 0x00), ([0xFF, 0xFF], 0x00),
            ([0x7F, 0x80, 0xFE], 0xFE)]
    await desk.pour(desk.order(longest, Answer({1: 0x9}), Answer({1: RIGHT})))
    for i, (payload, _) in enumerate(sums[1:]):
        desk.send(payload, Answer({1 + i % 3: RIGHT}, **CORNERS[i % 4]))
    await desk.finish()
    for a, (payload, want) in zip([a for a in partner.log if a.ok], sums):
        assert a.nibbles[-2:] == [want & 15, want >> 4], f"R7: SUM of {bytes(payload).hex(' ')} is {a.nibbles[-1]:x}{a.nibbles[-2]:x}, it must be {want:02x}"
    await end_node(bench, pc)


@cocotb.test()
async def test_every_wrong_nibble(dut):
    """R9 to R12, R14, R16: each of the 14 wrong nibbles for SEQ 0 and for SEQ 1 fails one attempt, and there is one in each of
    W1 to W19 (W20 is in the next test). The right answer comes in attempt 4 or 3, up to W20; example 2 has it in attempt 2."""
    bench, pc, partner, desk = await begin(dut)
    wrong = [[x for x in range(15) if x != good] for good in (0x6, 0x9)]
    places, last = [*range(4, 20), *(1, 2, 3) * 4], [4, 1, 8, 2, 12, 3, 16, 1, 20, 2]
    for i, k in enumerate(last):
        some, wrong[i % 2] = wrong[i % 2][:3], wrong[i % 2][3:]
        answers = [Answer({places.pop(0): x}, **CORNERS[(i + j) % 4]) for j, x in enumerate(some)]
        desk.send([0x35 + 23 * i & 0xFF], *answers, Answer({k: RIGHT}, **CORNERS[i % 4]))
    assert wrong == [[], []] and not places
    await desk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_gives_up_after_four_attempts(dut):
    """R13, R15, R17, R18, R19, R22, R23: four lost answers, then four wrong ones, the last of them in W20, then four wrong ones
    in W1. The second command waits in the queue, so the node is free to start too early. The third one comes inside the
    1000 us after the failure, the fourth when they are over, and must not wait for them again. The bad commands after
    power-up and after the first failure change nothing, and their reports do not wait for the end of the pause (section 7)."""
    bench, pc, partner, desk = await begin(dut)
    desk.bad(0x01, 0xFF)
    desk.send([0x12, 0x34], SILENT, SILENT, SILENT, SILENT)
    desk.bad(0x00)
    desk.send([0xA5], Answer({1: 0x6}), Answer({2: 0x0}), Answer({1: 0x8}), Answer({20: 0xE}))
    await desk.finish()
    desk.send([0x96], *[Answer({1: x}) for x in (0x9, 0x1, 0x7, 0xD)])
    await desk.finish()
    await Timer(max(1, 1000 - (now() - partner.last_fall) // US), "us")
    desk.send([0x5A], Answer({1: RIGHT}))
    desk.send([0xC3], Answer({2: RIGHT}))
    await desk.finish()
    await end_node(bench, pc)


async def bad_then_good(desk, commands, one):
    """All the bad commands (an odd number, so that a sequence bit that they turn is seen), then a bad one between two good ones."""
    assert len(commands) % 2
    await desk.pour([b for c in commands for b in desk.bad_order(*c)])
    await desk.finish()
    desk.send([0x3C], Answer({1: RIGHT}))
    desk.bad(*one)
    desk.send([0x69], Answer({1: RIGHT}))
    await desk.finish()


@cocotb.test()
async def test_every_bad_length(dut):
    """R20: N = 0 and N = 65 to 255, each of them once (0 twice); R18, R19, R22: they change neither SEQ nor G."""
    bench, pc, partner, desk = await begin(dut)
    await bad_then_good(desk, [(0x01, n) for n in (0, *range(65, 256), 0)], (0x01, 0x41))
    await end_node(bench, pc)


@cocotb.test()
async def test_every_unknown_command(dut):
    """R21: every first byte other than 0x01, each of them once; R18, R19, R22: they change neither SEQ nor G."""
    bench, pc, partner, desk = await begin(dut)
    await bad_then_good(desk, [(b,) for b in range(256) if b != 1], (0x02,))
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_computer(dut):
    """R1, R16, R21 to R23: the bytes of a command come with long pauses, during which nothing may happen on the wires. Then the
    computer does not fetch its reports (section 7): the next frame starts in time although one report waits in the chip. The
    third report has no room there, and a complete command waits behind it: no report is lost, the order stays, and this
    command starts at most 500 us after the third report has reached the computer."""
    bench, pc, partner, desk = await begin(dut)
    data = desk.order([0x01, 0x02, 0x81], Answer({4: RIGHT}))
    for part, pause in ((data[:1], 1100), (data[1:2], 1100), (data[2:4], 2100)):
        pc.out += part
        await Timer(pause, "us")
    pc.out += data[4:]
    await desk.finish()
    async with pc.lock:
        await desk.push(desk.bad_order(0x03) + desk.order([0x77], Answer({5: RIGHT})) + desk.bad_order(0x80), fetch=False)
        start = now()
        while partner.busy and ((await desk.look())[1] == 2 or now() - start < 600 * US):
            assert now() - desk.moved() < 2500 * US, "R22: no frame on the wires while the computer leaves one report in the chip"
        while (await desk.look())[1] < 4 and now() - desk.moved() < 600 * US:
            pass                                         # the chip is full now, or the node keeps the second report back
        rest = await desk.fill(desk.order([0x2E], Answer({1: RIGHT})))
        await Timer(600, "us")
    pc.out += rest
    desk.free_at = now()
    await desk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_answers_outside_the_window(dut):
    """R9 to R13 with a wrong partner: nobody reads the turn slot, the first value of the window decides and not a later one,
    and a nibble after W20 comes too late."""
    bench, pc, partner, desk = await begin(dut)
    turn = dict(drive=1440, release=300, spread=60)
    desk.send([0x0F], Answer({0: RIGHT}, **turn), Answer({}, late=0x6), Answer({2: 0x0, 3: RIGHT}), Answer({1: RIGHT, 2: 0x9}))
    desk.send([0xF0], Answer({0: 0x6, 1: RIGHT}, **turn))
    desk.send([0x3C], Answer({0: RIGHT, 1: 0x9}, **turn), Answer({3: RIGHT, 4: RIGHT}))
    await desk.finish()
    await end_node(bench, pc)
