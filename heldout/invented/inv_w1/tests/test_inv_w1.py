# inv_w1 버스의 칩 시험: 칩(노드)이 본문의 R1~R24 를 지키는지 상대 장치 모형 partner_inv_w1.py 로 판정함
"""The tests of the node of the bus inv_w1 (spec.md, Section 11).

Pins, in the order in which the text names the wires:
  P0 = W, the only wire

Each case below is written against the partner p and the desk (the computer's side), so that selftalk_inv_w1.py can run
the same cases between the two models. The tests at the end put them on the chip."""
import random

import cocotb
from cocotb.triggers import Timer
from wires import driven

from partner_inv_w1 import (CHAR, END_MARK, RUN_MARK, Char, Desk, Pace, Partner, but, chars_of, check_of, closing, from_text,
                            look, now, run_of, singles, until)

try:
    from node import end_node, start_node
except ImportError:             # without the chip there is no node.py; the talk of the two models only borrows the cases
    start_node = end_node = None

W = 0                           # P0
SEED = 20261226
S = 0x20                        # the sender bit of a header: 1 for the partner


def head(p, t, s=0):
    return p << 6 | s | t


def good(header, payload):
    return [0x10, header, len(payload)] + list(payload)


def heard(header, payload):
    return [0x11, header, len(payload)] + list(payload)


def found(s, cause):
    """When the node finds the error of a frame whose characters began at the moments s. cause = (character, "start", "stop" or
    "silence"), or (character, a later one) if the look at the stop bit of either may find it."""
    n, kind = cause
    if kind == "silence":
        return s[n] + 400, s[n] + 405
    if kind == "start":
        return look(s[n], 0)
    return look(s[n])[0], look(s[n if kind == "stop" else kind])[1]


def different(rng, n):
    """n different bytes, F0 and 0F among them: nothing can be packed, and without K these two are no marks."""
    data = [0xF0, 0x0F] + rng.sample([byte for byte in range(256) if byte not in (0xF0, 0x0F)], n - 2)
    rng.shuffle(data)
    return data


def contents(rng, room):
    """A random payload whose groups need at most `room` characters: single bytes, pairs, runs of 3 to 20."""
    out, used = [], 0
    while used < room:
        size = rng.choice([n for n in (1, 2, 3) if n <= room - used])
        value = rng.choice([0x00, 0xFF, 0x0F, 0xF0, 0x01, 0x80] + [rng.randrange(256) for _ in range(10)])
        if out and value == out[-1]:
            continue
        out += [value] * (size if size < 3 else rng.choice([3, 4, 5, 8, 11, 20]))
        used += size
    return out


# ---------------------------------------------------------------- the two examples of the text
NODE_1 = """
 1  header   0x85  0 0 10000101 1
 2  payload  0x11  0 0 10001000 1
 3  RUN mark 0xF0  0 1 00001111 1
 4  count    0x04  0 0 00100000 1
 5  value    0x42  0 0 01000010 1
 6  check    0xD0  0 0 00001011 1
 7  END mark 0x0F  0 1 11110000 1"""
ANSWER_1 = """
 1  header   0xA5  0 0 10100101 1
 2  payload  0x07  0 0 11100000 1
 3  check    0xAB  0 0 11010101 1
 4  END mark 0x0F  0 1 11110000 1"""
PARTNER_2 = """
 1  header   0x62  0 0 01100010 1
 2  RUN mark 0xF0  0 1 00001111 1
 3  count    0x03  0 0 11000000 1
 4  value    0x5A  0 0 01011010 1
 5  check    0x6D  0 0 10110110 1
 6  END mark 0x0F  0 1 11110000 1"""
NODE_2 = """
 1  header   0xC1  0 0 11000001 1
 2  payload  0x80  0 0 00000001 1
 3  payload  0x80  0 0 00000001 1
 4  check    0xC2  0 0 01000011 1
 5  END mark 0x0F  0 1 11110000 1"""
ANSWER_2 = """
 1  header   0xE1  0 0 11100001 1
 2  check    0xE1  0 0 10000111 1
 3  END mark 0x0F  0 1 11110000 1"""


async def example_1(p, desk):
    """Example 1 byte by byte; the answer comes 100 after E, the earliest moment."""
    frame, answer = from_text(NODE_1), from_text(ANSWER_1)
    assert frame == chars_of(0x85, [0x11, 0x42, 0x42, 0x42, 0x42]) and answer == chars_of(0xA5, [0x07])
    cmd = desk.give([0x01, 0x85, 0x05, 0x11, 0x42, 0x42, 0x42, 0x42])
    e = await p.read(await desk.start(cmd), frame)
    s = await p.send(answer, at=e + 100)
    await desk.report([0x10, 0xA5, 0x01, 0x07], look(s[-1]), "R16")
    await desk.close()


async def example_2(p, desk):
    """Example 2 byte by byte; the answer comes 1000 after E, the latest moment."""
    first, frame, answer = from_text(PARTNER_2), from_text(NODE_2), from_text(ANSWER_2)
    assert first == chars_of(0x62, [0x5A] * 3) and frame == chars_of(0xC1, [0x80, 0x80]) and answer == chars_of(0xE1, [])
    cmd = desk.give([0x01, 0xC1, 0x02, 0x80, 0x80])
    t0 = await desk.start(cmd)
    s = await p.win(t0, 0xC1, first)
    joint = "".join(str(p.at(p.wire, t0 + 26 * k + 13)) for k in range(11))
    p.need(joint == "00011000101", "R11", f"the joint header is {joint} on the wire")
    await desk.report([0x11, 0x62, 0x03, 0x5A, 0x5A, 0x5A], look(s[-1]), "R12")
    e = await p.read(await desk.start(cmd, again=True), frame, again=True)
    s = await p.send(answer, at=e + 1000)
    await desk.report([0x10, 0xE1, 0x00], look(s[-1]), "R16")
    await desk.close()


# ---------------------------------------------------------------- when the node starts, and the computer
async def starts(p, desk):
    """R9, R10: 1500 of high wire without a break; R17: nobody answers; R7, R8: a check like the bytes before it."""
    p.what = "a break of 10 us after 1495 us of high wire"
    rise = await p.pull(now() + 1, now() + 27)
    cmd = desk.command(head(1, 0x1F), [])
    await p.pull(rise + 1495, rise + 1505)
    e = await p.read(await desk.start(cmd), chars_of(head(1, 0x1F), []))
    p.what = "no answer"
    await desk.report([0x20, 0x05], (e + 1100, e + 1105), "R17")
    p.what = "the start after a command without an answer; the check equals the two bytes before it and is not packed with them"
    assert check_of(0x83, [0x80, 0x80]) == 0x80
    await p.read(await desk.start(desk.command(0x83, [0x80, 0x80])), chars_of(0x83, [0x80, 0x80]))
    await desk.close(0.5)


async def slow_computer(p, desk):
    """R9, R10, R16, R24 with a computer that sends its bytes one by one and later does not come for the report."""
    p.what = "the bytes of the command come 130 us apart, W is high long enough before the second one"
    rise = await p.pull(now() + 1, now() + 27)
    header, payload = head(2, 0x0A), [0x0F, 0x01]
    desk.give([0x01])
    await until(rise + 1500 + 120)
    for byte in [header, 2, payload[0]]:
        desk.give([byte])
        await Timer(130, "us")
    cmd = desk.give([payload[1]])
    e = await p.read(await desk.start(cmd), chars_of(header, payload))
    p.what = "the computer is away while the answer comes and until 250 us after W was high long enough"
    waiting = desk.command(head(3, 0x15), [])           # three bytes; they wait in the chip
    await desk.taken(waiting, "R9")
    answer = [0xC3, 0xC3, 0x00, 0x3C]
    async with desk.pc.lock:
        s = await p.send(chars_of(head(1, 0x11, S), answer), at=e + 200)
        await until(p.last_rise(now()) + 1500 + 250)
        back = now()
    await desk.report(good(head(1, 0x11, S), answer), look(s[-1]), "R16", back=back)
    p.what = "the command that waited for the last report to be sent"
    e = await p.read(await desk.start(waiting), chars_of(head(3, 0x15), []))
    s = await p.send(chars_of(head(0, 0x1F, S), []), at=e + 100)
    await desk.report(good(head(0, 0x1F, S), []), look(s[-1]), "R16")
    await desk.close()


async def bad_commands(p, desk):
    """R23, R24: 20 09 once for each bad command, nothing on W, and no byte too many or too few is dropped, whether the next
    command waits behind them or comes later. R10: the start does not depend on how long W has been high before."""
    rise = await p.pull(now() + 1, now() + 27)
    trap = [0x01, 0x85, 0x00]                           # the dropped bytes look like commands
    for what, data in (("first byte 00", [0x00]), ("first byte 02", [0x02]), ("first byte FF", [0xFF]),
                       ("S = 1, N = 2", [0x01, head(1, 3, S), 2, 0x01, 0x00]), ("S = 1, N = 0", [0x01, head(0, 0, S), 0]),
                       ("N = 63", [0x01, head(2, 5), 63] + trap * 21), ("S = 1, N = 63", [0x01, head(2, 5, S), 63] + trap * 21)):
        p.what = "bad command: " + what
        await desk.refused(desk.give(data))
    await until(rise + 4096 * ((now() - rise) // 4096 + 1) + 104)       # a node that counts to 4096 has begun again
    p.quiet("R23", "the node drives W after a bad command")
    p.what = "a good command right behind a bad byte 00, W has been high for more than 4096 us"
    header, payload = head(2, 5), [0x20, 0x09]
    bad, cmd, waiting = desk.give([0x00]), desk.command(header, payload), desk.give([0x02])
    large, following = desk.give([0x01, head(2, 5), 255] + trap * 85), desk.command(head(0, 0x1B), [])
    await desk.refused(bad)
    e = await p.read(await desk.start(cmd), chars_of(header, payload))
    assert check_of(0xE0, [0x20, 0x20]) == 0x20         # the last of three equal bytes is the check
    s = await p.send(chars_of(0xE0, [0x20, 0x20]), at=e + 100)
    await desk.report(good(0xE0, [0x20, 0x20]), look(s[-1]), "R16")
    p.what = "bad command: a byte 02 that waited for the end of the command before it"
    await desk.refused(waiting)
    p.what = "bad command: N = 255, it waited behind the byte 02"
    await desk.refused(large)
    p.what = "a good command right behind the 255 dropped bytes"
    await p.read(await desk.start(following), chars_of(head(0, 0x1B), []), upto=1)


# ---------------------------------------------------------------- good frames with random contents
def loose(header, a, b):
    """b, then seven times a as two runs and a single byte, then three times b byte by byte: a receiver does not test how runs
    were packed. The first b is held when a RUN mark follows; the second RUN mark follows a run."""
    data = [b] + [a] * 7 + [b] * 3
    return data, [Char("header", header)] + singles([b]) + run_of(a, 3) * 2 + singles([a] + [b] * 3) + closing(header, data)


async def random_frames(p, desk):
    """R2 to R8, R16: ten exchanges with random contents. In each the partner joins with a header that loses (every pair of
    priorities) and uses another end of what the text allows it, or of what the node must still take."""
    rng = random.Random(SEED)
    swing = lambda k: 0.5 if k % 2 else -0.5  # noqa: E731
    any_edge, any_gap = (lambda k: rng.uniform(-0.5, 0.5)), (lambda: rng.uniform(286.2, 300))
    ways = [("changes 0.5 early, start edges 286.2 apart, joins after 0.2", Pace(-0.5, 286.2, 0.2), 100),
            ("changes 0.5 late, start edges 300 apart, joins after 0.8", Pace(0.5, 300.0, 0.8), 100),
            ("changes 0.5 early and late in turn", Pace(swing, 286.2, 0.2), 100),
            ("everything random", Pace(any_edge, any_gap, rng.uniform(0.2, 0.8)), rng.uniform(100, 400)),
            ("everything random", Pace(any_edge, any_gap, rng.uniform(0.2, 0.8)), rng.uniform(100, 400)),
            ("a gap of 399 between two start edges", Pace(0.0, 290.0), 100),
            ("runs that are not packed as a sender should", Pace(), 100),
            ("each bit is right only from 11.4 on", Pace(0.0, 288.0), 100),
            ("each bit is right only until 14.6", Pace(0.0, 288.0), 100),
            ("the answer starts 10 after E", Pace(), 10),
            ]
    pairs = [(a, b) for a in range(4) for b in range(a, 4)]
    rng.shuffle(pairs)
    await p.pull(now() + 1, now() + 27)
    waiting = []
    for n, ((mine, his), (way, pace, delay)) in enumerate(zip(pairs, ways)):
        if not waiting:                                 # two commands at a time: the second one waits in the computer
            for a, _ in pairs[n:n + 2]:
                header, payload = head(a, rng.randrange(32)), contents(rng, rng.choice([0, 1, 1, 2, 3]))
                waiting.append((header, payload, desk.command(header, payload)))
        header, payload, cmd = waiting.pop(0)
        own, back, data = head(his, rng.randrange(32), S), head(rng.randrange(4), rng.randrange(32), S), contents(rng, rng.choice([0, 1, 2, 3]))
        p.what = f"exchange {n + 1}: {way}"
        t0 = await desk.start(cmd)
        await p.lose(t0, header, own, pace)
        e = await p.read(t0, chars_of(header, payload), joint=True)
        answer = chars_of(back, data)
        if "gap of 399" in way:
            answer[1] = but(answer[1], gap=399.0)
        if "not packed" in way:
            data, answer = loose(back, rng.randrange(128), rng.randrange(128, 256))
        if "only" in way:
            shift = 11.4 if "from" in way else -11.4
            pace = Pace(shift, 288.0)
        s = await p.send(answer, at=e + delay, pace=pace)
        await desk.report(good(back, data), look(s[-1]), "R16")
    await desk.close()


async def longest(p, desk):
    """R3, R5 to R10, R12, R13, R16 at the ends of the lengths. First character by character: 62 different bytes lose the start to
    64 different bytes and are sent again, while the next command waits; the repeat also waits for a computer that does not
    come for the 11. Then 62 bytes in groups of 2, 1, 3, 4 and 52, and 64 equal bytes from the partner."""
    rng = random.Random(SEED + 1)
    payload = []
    for length in (2, 1, 3, 4, 52):
        value = rng.randrange(256)
        while payload and payload[-1] == value:
            value = rng.randrange(256)
        payload += [value] * length
    assert len(payload) == 62
    await p.pull(now() + 1, now() + 27)
    p.what = "62 different bytes lose the start to 64; the computer is away until 250 us after W was high long enough"
    first, header, own = head(3, 0x14), head(1, 0x0B), head(0, 0x0A, S)
    mine, his = different(rng, 62), different(rng, 64)
    cmd, following = desk.command(first, mine), desk.command(header, payload)
    frame = cocotb.start_soon(p.win(await desk.start(cmd), first, chars_of(own, his)))
    async with desk.pc.lock:
        s = await frame
        await until(p.last_rise(now()) + 1500 + 250)
        back = now()
    await desk.report(heard(own, his), look(s[-1]), "R12", back=back)
    p.what = "the 62 different bytes are sent again, after the computer has taken the 11"
    e = await p.read(await desk.start(cmd, again=True), chars_of(first, mine), again=True)
    s = await p.send(chars_of(head(3, 0, S), []), at=e + 100)
    await desk.report(good(head(3, 0, S), []), look(s[-1]), "R16")
    p.what = "62 bytes in groups from the node, 64 equal ones from the partner"
    e = await p.read(await desk.start(following), chars_of(header, payload))
    s = await p.send(chars_of(head(2, 0x1E, S), [0xA7] * 64), at=e + 100)
    await desk.report(good(head(2, 0x1E, S), [0xA7] * 64), look(s[-1]), "R16")
    await desk.close()


# ---------------------------------------------------------------- the partner wins, with good and with wrong frames
async def lost(p, desk, cmd, header, chars, again, want, rule, cause=None, final=False, pace=None):
    """One start that the node loses. cause: where it finds the error, see found(); None for a good frame."""
    t0 = await desk.start(cmd, again=again)
    s = await p.win(t0, header, chars, pace)
    when = found(s, cause or (len(chars) - 1, "stop"))
    await desk.report(want, when, rule)
    if final:
        await desk.report([0x20, 0x06], when, "R14", more=len(want))


async def lost_starts(p, desk):
    """R11 to R14: the node with P = 3 loses to 0, 1 and 2 and once more, repeats three times and gives up."""
    rng = random.Random(SEED + 2)
    await p.pull(now() + 1, now() + 27)
    header, payload = head(3, 0x1F), [0x5A]
    cmd = desk.command(header, payload)
    paces = [Pace(-0.5, 286.2, 0.8), Pace(0.5, 300.0, 0.2), Pace(lambda k: rng.uniform(-0.5, 0.5), lambda: rng.uniform(286.2, 300), 0.5), Pace()]
    for n, his in enumerate([0, 1, 2, 0]):
        own, data = head(his, rng.randrange(32), S), [0x3C] * 64 if n == 2 else contents(rng, 2)
        p.what = f"start {n + 1}, the partner has P = {his}"
        await lost(p, desk, cmd, header, chars_of(own, data), n > 0, heard(own, data), "R12", final=n == 3, pace=paces[n])
    await desk.close()


async def wrong_partner_frames(p, desk):
    """R18 to R20 in the partner's own frames, R13: after 21 cc the node repeats, and the fourth start may still go through; R14."""
    rng = random.Random(SEED + 3)
    await p.pull(now() + 1, now() + 27)
    for mine, cases in ((2, ("wrong check", "no END", "low stop bit")),
                        (1, ("start bit low for 11.4 only", "unknown mark with a low stop bit", "nothing after the header",
                             "low stop bit of the header"))):
        header, payload = head(mine, rng.randrange(32)), contents(rng, 1)
        cmd = desk.command(header, payload)
        for n, case in enumerate(cases):
            own = head(n % mine, rng.randrange(32), S)
            a, b = rng.randrange(256), rng.randrange(1, 256)
            start, (check, end) = [Char("header", own), Char("payload", a)], closing(own, [a])
            chars, code, cause = {
                "wrong check": (start + [but(check, byte=check.byte ^ 1 << rng.randrange(8)), end], 1, (3, "stop")),
                "no END": (start + [check], 2, (2, "silence")),
                "low stop bit": ([start[0], but(start[1], stop=0, gap=290.0), but(check, gap=300.0), end], 3, (1, "stop")),
                "start bit low for 11.4 only": (start + [Char("payload", b, spike=11.4)], 3, (2, "start")),
                "unknown mark with a low stop bit": ([start[0], Char("mark", 0x3C, 1, stop=0)], 3, (1, "stop")),
                "nothing after the header": (start[:1], 2, (0, "silence")),
                "low stop bit of the header": ([but(start[0], stop=0)], 3, (0, "stop")),
            }[case]
            p.what = f"partner frame, {case}"
            await lost(p, desk, cmd, header, chars, n > 0, [0x21, code], {1: "R18", 2: "R19", 3: "R20"}[code], cause, final=n == 3)
        if mine == 2:
            p.what = "the fourth start, after three wrong partner frames"
            e = await p.read(await desk.start(cmd, again=True), chars_of(header, payload), again=True)
            s = await p.send(chars_of(head(2, 1, S), []), at=e + 100)
            await desk.report(good(head(2, 1, S), []), look(s[-1]), "R16")
    await desk.close()


async def bad_formats(p, desk):
    """R21: every bad format of Section 9 that a partner frame can have, R14 again."""
    rng = random.Random(SEED + 4)
    v, w, x = 0x6B, 0x00, 0xE1
    own = Char("header", head(0, 0x0D, S))
    cases = [("header with S = 0", chars_of(head(0, 0x0D), [w]), (0, "stop")),
             ("unknown mark 8F in the place of END", [own, Char("check", own.byte), Char("mark", 0x8F, 1)], (2, "stop")),
             ("unknown mark 70 in the place of RUN", [own, Char("mark", 0x70, 1)], (1, "stop")),
             ("mark in the place of a count", [own, RUN_MARK, END_MARK], (2, "stop")),
             ("mark in the place of a value", [own] + run_of(v, 5)[:2] + [END_MARK], (3, "stop")),
             ("count 2", [own] + run_of(v, 2)[:2], (2, "stop")),
             ("count 65", [own] + run_of(v, 65)[:2], (2, "stop")),
             ("65 bytes, the last ones in a run", [own] + run_of(v, 62) + run_of(w, 3), (5, 6)),     # at the count or at the value
             ("65 bytes, two single ones after a run of 64", [own] + run_of(v, 64) + singles([w, x]), (5, "stop")),
             ("65 bytes, RUN after the last single one", [own] + run_of(v, 64) + singles([w]) + [RUN_MARK], (5, "stop")),
             ("END right after the header", [own, END_MARK], (1, "stop")),
             ("END after a run, without a check", [own] + run_of(v, 3) + [END_MARK], (4, "stop")),
             ("count 1", [own] + run_of(v, 1)[:2], (2, "stop")),
             ("count 255", [own] + run_of(v, 255)[:2], (2, "stop")),
             ]
    await p.pull(now() + 1, now() + 27)
    for n, (what, chars, cause) in enumerate(cases):
        if n % 4 == 0:
            header = head(rng.choice([1, 2, 3]), rng.randrange(32))
            cmd = desk.command(header, [])
        p.what = "partner frame, " + what
        await lost(p, desk, cmd, header, chars, n % 4 > 0, [0x21, 0x04], "R21", cause, final=n % 4 == 3)
    await desk.close()


# ---------------------------------------------------------------- wrong answers, late answers, conflicts
async def wrong_answers(p, desk):
    """R18 to R21 in answers: 20 cc, and the node goes on with the next command instead of a repeat."""
    a = Char("header", head(3, 0x12, S))
    check, end = closing(a.byte, [])
    cases = [("wrong check", [a, but(check, byte=check.byte ^ 0x80), end], 1, (2, "stop")),
             ("406 between two start edges", [a, but(check, gap=406.0), end], 2, (0, "silence")),
             ("the stop bit of END is low", [a, check, but(end, stop=0)], 3, (2, "stop")),
             ("the header is a mark", [but(a, k=1), check, end], 4, (0, "stop")),
             ("S = 0", chars_of(a.byte & ~S, []), 4, (0, "stop")),
             ("count 0", [a, RUN_MARK, Char("count", 0)], 4, (2, "stop")),
             ("nothing after a RUN mark", [a, RUN_MARK], 2, (1, "silence")),
             ("the first start bit is low for 11.4 only", [but(a, spike=11.4)], 3, (0, "start")),
             ]
    await p.pull(now() + 1, now() + 27)
    for n, (what, chars, code, cause) in enumerate(cases):
        header = head(n % 4, 0x10 + n)
        p.what = "answer, " + what
        e = await p.read(await desk.start(desk.command(header, [])), chars_of(header, []))
        s = await p.send(chars, at=e + 100)
        await desk.report([0x20, code], found(s, cause), {1: "R18", 2: "R19", 3: "R20", 4: "R21"}[code])
    await desk.close()


async def late_answers(p, desk):
    """R17: an answer that starts after E + 1100 is ignored and never reported, W is timed all the same; an earlier one counts."""
    await p.pull(now() + 1, now() + 27)
    back = chars_of(head(1, 0x07, S), [])
    header = head(2, 0x03)
    p.what = "the answer starts 1106 after E"
    e = await p.read(await desk.start(desk.command(header, [])), chars_of(header, []))
    s = await p.send(back, at=e + 1106)
    await desk.report([0x20, 0x05], (e + 1100, e + 1105), "R17")
    await until(s[-1] + 1000)
    desk.silent("R17", "after an answer that was too late")
    p.what = "after an answer that was too late the next one starts 1099 after E"
    header = head(0, 0x1C)
    e = await p.read(await desk.start(desk.command(header, [])), chars_of(header, []))
    s = await p.send(back, at=e + 1099)
    await desk.report(good(back[0].byte, []), look(s[-1]), "R16")
    await desk.close()


async def conflicts(p, desk):
    """R15 in every kind of character and of bit; a low outside of the look (12 to 14 after a bit begins) is no conflict. In the
    stop bit of the header it is a lost start with code 03 (R11, R20). R9: a break also counts after 1500 of high wire."""
    await p.pull(now() + 1, now() + 27)
    cases = [("payload", 1, 5, [0x5A], (0.5, 25.5)), ("RUN", 1, 1, [0x11] * 3, (11.4, 14.6)), ("count", 2, 3, [0x22] * 7, (0.5, 25.5)),
             ("value", 3, 9, [0xF7] * 4, (11.4, 14.6)), ("check", 1, 10, [], (0.5, 25.5)), ("END", 2, 5, [], (0.5, 25.5))]
    for n, (what, char, k, payload, (a, b)) in enumerate(cases):
        header = head(n % 4, 0x0C + n)
        want = chars_of(header, payload)
        assert want[char].name == what
        p.what = f"W is pulled low in bit {k} of {what}"
        t0 = await desk.start(desk.command(header, payload))
        if what == "END":                               # first two pulls that the node must not see
            bit = want[1].bits().index(1)
            at = t0 + CHAR + 26 * bit
            p.what = f"W is pulled low in bit {bit} of the check, but not between 11.4 and 14.6 after it begins"
            cocotb.start_soon(p.pull(at + 1, at + 11.4))
            cocotb.start_soon(p.pull(at + 14.6, at + 25))
            await p.read(t0, want, upto=2)
            p.what = f"W is pulled low in bit {k} of {what}"
        when = await p.clash(t0, want, char, k, a, b)
        await desk.report([0x20, 0x08], when, "R15")
    p.what = "a break of 10 us after 1700 us of high wire, while the last byte of the command is missing"
    header, rise = head(2, 0x13), p.last_rise(now())
    want = chars_of(header, [])
    desk.give([0x01, header])
    await p.pull(rise + 1700, rise + 1710)
    cmd = desk.give([0x00])
    t0 = await desk.start(cmd)
    p.what = "W is pulled low in the stop bit of the node's header"
    await desk.report([0x21, 0x03], await p.clash(t0, want, 0, 10), "R20")
    t0 = await desk.start(cmd, again=True)
    p.what = "W is pulled low in the stop bit of END, in a repeated frame"
    await desk.report([0x20, 0x08], await p.clash(t0, want, 2, 10), "R15")
    await desk.close()


async def stuck_wire(p, desk):
    """R22: after a lost start W is never high for 1500: 20 07 comes 100 ms after the end of receiving, not of the command."""
    await p.pull(now() + 1, now() + 27)
    header, own = head(3, 0x09), head(1, 0x16, S)
    cmd = desk.command(header, [0x77])
    p.what = "the lost start before W is stuck"
    s = await p.win(await desk.start(cmd), header, chars_of(own, []))
    base = look(s[-1])
    await desk.report(heard(own, []), base, "R12")
    p.what = "W is low for 30 ms and then never high for more than 1490 us"
    rise = await p.pull(base[1] + 1000, base[1] + 30000)
    while rise + 1490 < base[0] + 99900:
        rise = await p.pull(rise + 1490, rise + 1500)
    p.quiet("R9", "the node starts although W was not high for 1500 us")
    await p.pull(rise + 1490, base[1] + 100600)
    await desk.report([0x20, 0x07], (base[0] + 100000, base[1] + 100000), "R22")
    p.what = "the next command after code 07"
    header = head(0, 0x0E)
    await p.read(await desk.start(desk.command(header, [])), chars_of(header, []), upto=1)


# ---------------------------------------------------------------- the tests on the chip
async def on_chip(dut, case):
    early = []                                          # what the chip drives on W from the reset on

    async def watch():
        while True:
            await dut.uio_oe.value_change
            if driven(dut.uio_oe, dut.uio_out, W) is not None:
                early.append(now())
    task = cocotb.start_soon(watch())
    bench, pc = await start_node(dut)
    task.cancel()
    p = Partner(bench, W)
    desk = Desk(p, pc)
    p.need(not early, "R1", "the chip drives W before it has a command")
    await case(p, desk)
    p.stop()
    desk.stop()
    await end_node(bench, pc)


def limit(ms):
    return {"timeout_time": ms, "timeout_unit": "ms"}


@cocotb.test(**limit(60))
async def t01_example_1(dut):
    await on_chip(dut, example_1)


@cocotb.test(**limit(60))
async def t02_example_2(dut):
    await on_chip(dut, example_2)


@cocotb.test(**limit(60))
async def t03_starts(dut):
    await on_chip(dut, starts)


@cocotb.test(**limit(60))
async def t04_slow_computer(dut):
    await on_chip(dut, slow_computer)


@cocotb.test(**limit(60))
async def t05_bad_commands(dut):
    await on_chip(dut, bad_commands)


@cocotb.test(**limit(120))
async def t06_random_frames(dut):
    await on_chip(dut, random_frames)


@cocotb.test(**limit(100))
async def t07_longest(dut):
    await on_chip(dut, longest)


@cocotb.test(**limit(60))
async def t08_lost_starts(dut):
    await on_chip(dut, lost_starts)


@cocotb.test(**limit(60))
async def t09_wrong_partner_frames(dut):
    await on_chip(dut, wrong_partner_frames)


@cocotb.test(**limit(80))
async def t10_bad_formats(dut):
    await on_chip(dut, bad_formats)


@cocotb.test(**limit(60))
async def t11_wrong_answers(dut):
    await on_chip(dut, wrong_answers)


@cocotb.test(**limit(60))
async def t12_late_answers(dut):
    await on_chip(dut, late_answers)


@cocotb.test(**limit(60))
async def t13_conflicts(dut):
    await on_chip(dut, conflicts)


@cocotb.test(**limit(200))
async def t14_stuck_wire(dut):
    await on_chip(dut, stuck_wire)
