# inv_od 버스의 칩 시험: 상대 장치 모형이 칩에 요청을 보내고, 답과 보고를 글(spec.md)의 문장별로 검사
"""The tests of an inv_od node on the chip. The pins, in the order in which the text names the wires:

    P0 = CLK
    P1 = DATA

partner_inv_od.py makes the checks. Each of them names the statement (R1 to R24) in its message; the wires, their times, the
reports and the times of the reports are checked in every exchange of every test, not only where a docstring names them."""
import random

import cocotb

from node import end_node, start_node
from partner_inv_od import FASTEST, LATE_DATA, MARK, SLOWEST, US, Talk, frame, now, run_code, to_bits

CLK, DATA = 0, 1


async def begin(dut):
    bench, pc = await start_node(dut)              # the program has been running for 50 us now
    talk = Talk(bench, pc, now() - 50 * US, CLK, DATA)
    await talk.power_on()
    return bench, pc, talk


async def finish(bench, pc, talk):
    await talk.done()
    await end_node(bench, pc)


# ---------------------------------------------------------------- the examples of section 9, copied from the text
EXAMPLE_1 = dict(
    command="01 08 10 20 20 20 20 7D 55 55",
    request="03 01 42 42 00 00 00 00 00 00 00 00 00 00 00 88",
    request_wire="00000011 10000000 01000010 01000010 00000000 00000000 00000000 00000000 "
                 "00000000 00000000 00000000 00000000 00000000 00000000 00000000 10001000",
    answer="89 10 7D 04 20 7D 01 7D 55 55 00 00 00 00 00 E1",
    answer_wire="10001001 00001000 10111110 00100000 00000100 10111110 10000000 10111110 "
                "10101010 10101010 00000000 00000000 00000000 00000000 00000000 11100001",
    fault=0,
    report="81 03 01 42 42 82 00")
EXAMPLE_2 = dict(
    command="02 01 06 7D 7D 00 00 00 FF",
    request="04 7D 06 A5 3C 00 00 00 00 00 00 00 00 00 00 69",
    request_wire="00000100 10111110 01100000 10100101 00111100 00000000 00000000 00000000 "
                 "00000000 00000000 00000000 00000000 00000000 00000000 00000000 01101001",
    answer="87 7D 02 7D 7D 03 00 FF 00 00 00 00 00 00 00 06",
    answer_wire="10000111 10111110 01000000 10111110 10111110 11000000 00000000 11111111 "
                "00000000 00000000 00000000 00000000 00000000 00000000 00000000 00000110",
    fault=1,
    report="81 07 A5 A5 A5 A5 A5 A5 3C 82 01")


async def example(dut, text):
    request, answer = (list(bytes.fromhex(text[name])) for name in ("request", "answer"))
    for data, name in ((request, "request_wire"), (answer, "answer_wire")):
        assert to_bits(data) == [int(b) for b in text[name].replace(" ", "")], f"the test itself is wrong: {name}"
    bench, pc, talk = await begin(dut)
    await talk.ready(talk.desk.send(bytes.fromhex(text["command"])))
    await talk.partner.request(request)
    end = await talk.partner.answer(answer, text["fault"])
    talk.desk.expect(list(bytes.fromhex(text["report"])), "R23", lambda: end, lambda: end + 500 * US)
    await finish(bench, pc, talk)


@cocotb.test()
async def test_example_1(dut):
    """Example 1 of the text byte by byte: R1 to R12 and R23."""
    await example(dut, EXAMPLE_1)


@cocotb.test()
async def test_example_2(dut):
    """Example 2 of the text byte by byte, an answer with a wrong check: R19, and R1 to R12 and R23 again."""
    await example(dut, EXAMPLE_2)


# ---------------------------------------------------------------- the computer
@cocotb.test()
async def test_slow_computer(dut):
    """R2, R3, R23 with a computer that is slow in both directions.

    CLK stays low until the last byte of a slow command. The node waits for it without limit (5.2): one pause has 1.4 ms, more
    than 16 bits can count of the chip's clocks. The wires keep their times while the computer does not look: a rejection
    (R13, R16), an answer and the pull after it. Then both reports come, complete and in the order of their causes. At the end
    the partner is slow too: it starts 0.4 ms after the rise of CLK (test_holds has a longer wait)."""
    bench, pc, talk = await begin(dut)
    load = talk.load([0x31, 0x32, 0x32, 0x33], pauses={0: 50 * US, 2: 1400 * US, 5: 320 * US})
    await talk.ready(load)
    away = cocotb.start_soon(talk.desk.away(1300 * US))
    await talk.refuse(frame(2, [0x5A, 0xA5], check=0x03), 2, "R13", pace=FASTEST)
    await talk.exchange(range(0x40, 0x4C), pace=FASTEST, about="(R16: after a rejection the loaded answer is sent)")
    await away
    await talk.desk.settle()
    # the first bytes of the next command wait in the queue, the others come late
    load = talk.load([0x0F, 0xF0, 0x3C], pauses={3: 350 * US})
    await talk.ready(load)
    await talk.exchange([0xC3], pace=FASTEST, wait=400 * US)
    await finish(bench, pc, talk)


@cocotb.test()
async def test_bad_commands(dut):
    """R24, R2, R3: each kind of bad command gives its own E1, in order, and CLK stays low until a valid command is there.

    The payload bytes of a bad command look like commands where they can: a node that does not read all N bytes takes them."""
    bench, pc, talk = await begin(dut)
    other = list(range(0x10, 0x1F))                # 15 different bytes: 15 coded bytes
    for data, code in (([0x00], 1), ([0x03], 1), ([0x81], 1), ([0xFF], 1),
                       ([0x02, 0x00, 2, 0x01, 0x00], 3), ([0x02, 0x04, 2, 0x01, 0x00], 3), ([0x02, 0xFF, 0], 3)):
        talk.bad(data, code)
    for data, code in (([0x01, 15] + other, 4), ([0x02, 0x01, 13] + other[:12] + [MARK], 4),
                       ([0x01, 64] + [k * 5 & 0xFF for k in range(64)], 4),               # 66 coded bytes
                       ([0x01, 65] + [0x01] * 33 + [0x00] * 32, 2),
                       ([0x02, 0x00, 15] + other, 3),                  # two things are wrong: the lower code
                       ([0x02, 0x07, 255] + [k * 7 & 0xFF for k in range(255)], 2)):       # all three are wrong
        await talk.bad_and_long(data, code)
    load = talk.load([0xD2, 0x4B], pauses={3: 320 * US})
    await talk.ready(load)                         # a bad command that was taken would have released CLK by now
    await talk.exchange([0x99, 0x66], pace=FASTEST, about="(R24: a bad command loads nothing)")
    await finish(bench, pc, talk)


# ---------------------------------------------------------------- good frames
@cocotb.test()
async def test_run_codes(dut):
    """R6 to R10 and R23: the ends and the special cases of the run code, in the answers and in the requests.

    Answers: 0 and 64 bytes, LEN 0 and 14, runs of 1, 2, 3, 4 and 64, one, two and three bytes 7D, a check of 00.
    Requests: the same, and what a receiver has to take as it stands: values in the padding, neighbouring triples of one
    value, long runs that are not coded, 7D as a value, a check of 00 after a sum far above 255. In one frame of each side the
    sum (06FE, 05FE) has a carry left when its two bytes are added.
    A short command waits behind the second request with 64 bytes, so CLK may rise while the long report is on its way (5.2).
    The report E0 01 of a request that stops at once comes after it, not in the middle of it (7.3, R14), and the next request
    does not spoil it."""
    bench, pc, talk = await begin(dut)
    zero = [0x5C, 0xA6, 0xA6, 0x00, 0x00, 0x00, 0xE4, 0xE4, 0xE4, 0xE4, 0x00, 0x91, 0x91, 0x91, 0xCE]
    assert frame(0x8E, run_code(zero))[15] == 0x00, "the test itself is wrong: the check of this answer must be 00"
    load = await talk.load_fast([0xB1] * 64)
    pairs = (
        # next answer                                         coded request, its padding, pace
        ([0x01, 0x80, 0x0B, 0xD0, 0x35, 0xCA, 0x17, 0xE8, 0x2F, 0xF1, 0x4E, 0x72, 0x9C, 0x9A],
         [], [0xFF] * 14, FASTEST),
        (zero,                                                [MARK, 64, MARK], [MARK, 3], LATE_DATA),
        ([MARK, 0x11, MARK, MARK, 0x22, MARK, MARK, MARK],
         [0x80, 0x01, 0xD0, 0x0B, 0xCA, 0x35, 0xE8, 0x17, 0xF1, 0x2F, 0x72, 0x4E, 0x63, 0x53], [], SLOWEST),
        ([0x99, 0x66],                                        # these four bytes wait behind a report of 68 bytes
         [MARK, 16, 0x1C, MARK, 15, 0xC1, MARK, 16, 0x1C, MARK, 15, 0x83, 0x38, 0x07], [], SLOWEST),
        ([],                                                  [0xE7, MARK, 2, MARK], [], FASTEST),
        (None, [MARK, 3, 0xAA, MARK, 4, 0xAA, 0xBB, 0xBB, 0xBB, 0xBB, MARK, 1, MARK, 0x00], [], FASTEST))
    for payload, coded, pad, pace in pairs:
        await talk.ready(load)
        about = ""
        if coded[:1] == [0xE7]:                    # the report of 68 bytes may still be on its way
            await talk.refuse(frame(0, []), 1, "R14", stop=(0, "high"))
            about = "(R16: after a rejection the loaded answer is sent)"
        if payload is not None:
            load = talk.load(payload)              # it waits in the queue while the node answers
        await talk.exchange(coded=coded, pad=pad, pace=pace, about=about)
    await finish(bench, pc, talk)


@cocotb.test()
async def test_random_frames(dut):
    """Ten requests and ten answers with random contents, times and holds from a fixed seed: R1 to R12, R17, R23. Three of
    the answers have a fault, each another one, and a normal answer follows each of them: R19 to R22."""
    rnd = random.Random(0x1D0D)
    bench, pc, talk = await begin(dut)

    def payload(least, most):
        while True:
            data = []
            for _ in range(rnd.randint(1, 6)):
                data += [rnd.choice((MARK, 0x00, 0xFF, *rnd.sample(range(256), 5)))] * rnd.choice((1, 1, 1, 2, 2, 3, 4, rnd.randint(5, 30)))
            if least <= len(data) <= most and len(run_code(data)) <= 14:
                return data

    load = talk.load(payload(3, 40))
    for k in range(10):
        await talk.ready(load)
        if k < 9:
            load = talk.load(payload(3, 12), fault={1: 2, 4: 3, 7: 1}.get(k, 0))
        holds = {n: (rnd.randint(200, 600), rnd.randint(2000, 12000)) for n in rnd.sample(range(1, 129), rnd.randint(0, 5))}
        coded = run_code(payload(0, 24))           # the computer has fetched this report before CLK must be released again
        pad = [rnd.randrange(256) for _ in range(14 - len(coded))] if k % 2 else []
        await talk.exchange(coded=coded, pad=pad, pace=rnd, wait=rnd.randint(5000, 20000), holds=holds,
                            about=f"(random frames, exchange {k + 1}, R22: a fault applies to one answer only)")
    await finish(bench, pc, talk)


# ---------------------------------------------------------------- wrong frames
@cocotb.test()
async def test_wrong_frames(dut):
    """R13, R15, R16: a wrong check, header or run code gives no answer and the right code, one wrong thing at a time.

    Then two things at a time: the first failure in the order check, header, run code counts. The loaded answer survives all
    of them, and the commands that wait in the queue, a bad one and a good one, are not taken before that answer is used up:
    only then E1 comes (R24, 7.3)."""
    rnd = random.Random(0x0BAD)
    bench, pc, talk = await begin(dut)
    await talk.ready(talk.load([0xA1, 0x1A, 0x1A, 0x1A, 0x05]))
    talk.bad([0x02, 0x05, 0], 3)
    second = talk.load([0x77])
    some = [b for b in rnd.sample(range(256), 40) if b != MARK]
    fill = lambda n: [some.pop() for _ in range(n)]
    good = [MARK, 5, 0x33] + fill(4)
    wrong_code = (
        [MARK],                                    # no byte after the mark within LEN
        fill(12) + [MARK, 5],                      # one byte after it; the next one on the wire is the check
        [MARK, 0, 0x21] + fill(2),                 # count 0
        [MARK, 65, 0x21],                          # count above 64
        [MARK, MARK, MARK],                        # the same: the count is read by position, so 7D is 125
        [MARK, 0x83, MARK], [MARK, 0xFF, 0x21],    # the same: 131 is 3 in seven bits, 255 is -1
        [MARK, 1, 0x7C], [MARK, 2, 0x7C],          # count 1 or 2 with another value than 7D
        [MARK, 64, 0x21, 0x22],                    # 65 bytes
        [MARK, 64, 1, MARK, 64, 2, MARK, 64, 3, MARK, 64, 4])         # 256 bytes
    cases = [(frame(7, good, check=(sum([7] + good) + 1) % 255), 2, "R13"),
             (frame(0, [], [0xFF] * 14, check=0xFF), 2, "R13")]       # the right check is 00, FF is always wrong
    cases += [(frame(header, good), 3, "R15") for header in (0x87, 0x47, 0x27, 0x17)]
    cases += [(frame(0x0F, fill(14)), 3, "R15")]
    # the padding goes on so that a node that reads beyond LEN finds a good code
    cases += [(frame(len(c), c, [3, 0x55] if c == [MARK] else []), 4, "R15") for c in wrong_code]
    cases += [(frame(0x87, good, check=(sum([0x87] + good) + 9) % 255), 2, "R13"),
              (frame(3, [MARK, 0, 1], check=0x80), 2, "R13"),
              (frame(0x43, [MARK, 0, 1]), 3, "R15")]
    for data, code, rule in cases:
        await talk.refuse(data, code, rule, pace=FASTEST)
    await talk.exchange([0x12, 0x34], about="(R16: after a rejection the loaded answer is sent, and no command is taken)")
    await talk.ready(second)
    await talk.exchange([], pace=FASTEST)
    await finish(bench, pc, talk)


@cocotb.test()
async def test_gaps_and_missing_end(dut):
    """R14, R16, and 5.2 and 6: a gap of 8 us between two rises is accepted, a request that stops is rejected.

    First changes in ready state that are no start. Then a good request with long low halves, long high halves and moves of
    DATA while CLK is high. Then requests that stop after the start mark, in both halves of a bit, before the last byte and
    before the last bit, and two with rises after a gap of just over 16 us, in one of them the last rise of the frame: they do
    not count, so CLK falls 20 to 25 us after the rise before the gap. The loaded answer survives with its fault."""
    bench, pc, talk = await begin(dut)
    load = talk.load([0x4D, 0xB2, 0xB2])
    await talk.ready(load)
    load = talk.load([0x2E, 0x74, 0x47], fault=3)
    await talk.partner.disturb()
    gap = 8000
    await talk.exchange([0xC5, 0x3A, 0x5C, 0x00, 0xFF], gaps={1: ("low", gap), 2: ("high", gap), 9: ("shake", gap), 30: ("low", gap),
                                                 31: ("shake", gap), 127: ("high", gap), 128: ("low", gap)})
    await talk.ready(load)
    data = frame(4, [0x96, 0x69, 0x0F, 0xF0])
    for stop, keep in (((0, "high"), False), ((0, "high"), True), ((1, "low"), True), ((1, "high"), False), ((2, "low"), False),
                       ((67, "high"), True), ((70, "low"), True), ((120, "high"), True), ((128, "low"), False)):
        await talk.refuse(data, 1, "R14", stop=stop, keep=keep, pace=FASTEST)
    await talk.refuse(data, 1, "R14", gaps={2: ("high", 16100)}, stop=(3, "high"), pace=FASTEST)
    await talk.refuse(data, 1, "R14", gaps={128: ("low", 16100)}, pace=FASTEST)
    await talk.exchange([0x0A], about="(R16: after a rejection the loaded answer is sent, with the fault it was loaded with)")
    await finish(bench, pc, talk)


# ---------------------------------------------------------------- holds
@cocotb.test()
async def test_holds(dut):
    """R17: the partner holds every bit of an answer, six of them for 90 us and the others for the shortest time, 2 us. The
    bits stay the same, and the times after each rise are those of the text: DATA is low in the last bit, so its release shows.
    The request starts 1.4 ms after the rise of CLK, because there is no upper limit for that (5.2, R1)."""
    bench, pc, talk = await begin(dut)
    data = [0x8C, 0x72, 0xE1, 0x1E, 0x1E, 0x1E]
    assert frame(0x86, run_code(data))[15] & 1 == 0, "the test itself is wrong: bit 128 of this answer must be 0"
    await talk.ready(talk.load(data))
    holds = {n: ((200, 600)[n % 2], 2000) for n in range(1, 129)}
    holds.update({n: ((600, 200)[n % 2], 90 * US) for n in (1, 2, 12, 65, 127, 128)})
    await talk.exchange([0x21, 0x43], pace=FASTEST, wait=1400 * US, holds=holds)
    await finish(bench, pc, talk)


@cocotb.test()
async def test_aborts(dut):
    """R18, R22, R3: a hold over 120 us ends the answer, also a faulty one; the report is 82 04, and the node waits for a command.

    After two of the aborts the command is there already: the node takes it and releases CLK, perhaps before the partner does.
    The answer after each abort shows that neither the old answer nor its fault comes back."""
    bench, pc, talk = await begin(dut)
    steps = (                                      # answer, fault, the hold, request, does the next command wait already?
        ([0x18, 0x81, 0x3E], 0, (1, 600, 121 * US), range(0x81, 0x88), False),
        ([0x07, 0x70, 0x55], 3, (12, 200, 170 * US), range(0x70, 0x7A), True),
        ([0x6A], 1, (128, 400, 121 * US), range(0xA9, 0xB4), False),
        ([0x4C, 0xC4, 0x55], 2, (120, 400, 121 * US), range(0xC4, 0xD1), True))
    after = [answer[:2] for answer in steps[1:]] + [([0x29, 0x92], 0)]
    load = talk.load(*steps[0][:2])
    for (_, fault, abort, request, waits), following in zip(steps, after):
        await talk.ready(load)
        if waits:
            load = talk.load(*following)
        await talk.exchange(request, pace=FASTEST, abort=abort)
        if not fault:
            await talk.partner.stays_busy(130 * US, "R18")
        if not waits:
            load = talk.load(*following)
    await talk.ready(load)
    await talk.exchange([0x65], pace=FASTEST, about="(R22: the fault of an aborted answer is not repeated)")
    await finish(bench, pc, talk)


# ---------------------------------------------------------------- faulty answers
@cocotb.test()
async def test_faults(dut):
    """R19 to R22: each fault alone, with its limits: F = 01 turns the check FE into 00, F = 02 with DATA low and a hold in bit
    120, its last one (test_random_frames has it without the hold), F = 03 without and with a hold on bit 12. Then a normal answer.
    The first command comes 1.35 ms after the first fall of CLK: the node waits for it without limit (5.2, R2)."""
    bench, pc, talk = await begin(dut)
    wrap = [0x30, 0x1F, 0x2C]                      # 83 + 30 + 1F + 2C = FE
    assert sum(frame(0x83, wrap)[:15]) == 0xFE
    normal, late = [0x95, 0x59, 0xAE], [0xC2, 0x2C, 0x2C, 0xD8]
    steps = ((wrap, 1, None), (list(range(0x51, 0x5E)), 2, {120: (500, 40 * US)}), (late, 3, None), (late, 3, {12: (300, 30 * US)}),
             (normal, 0, None))
    load = talk.load(*steps[0][:2], pauses={0: 1350 * US})
    for k, (payload, fault, holds) in enumerate(steps):
        await talk.ready(load)
        if k + 1 < len(steps):
            load = talk.load(*steps[k + 1][:2])
        await talk.exchange([0x80 + k], pace=FASTEST, holds=holds, about="" if fault else "(R22: a fault applies to one answer only)")
    await finish(bench, pc, talk)
