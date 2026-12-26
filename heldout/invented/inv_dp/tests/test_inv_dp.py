# inv_dp 칩 시험: 글의 문장 R1 ~ R23, 두 예, 허용 범위의 양 끝, 틀린 프레임, 느린 컴퓨터, 고정 씨앗 무작위 프레임
"""The tests of the chip against the text of inv_dp. The partner and the judge of wires and reports are in partner_inv_dp.py;
each complaint names the statement that was broken."""
import random

import cocotb
from cocotb.triggers import Timer
from node import end_node, start_node
from partner_inv_dp import ASK, BIT, DATA, NONE, US, WRITE, Char, Talk, Wave, around_the_looks, as_text, characters, need, now, until
from wires import driven

A, B = 0, 1             # P0 is wire A, P1 is wire B: the order in which the text names them
FAST = 22.1             # us: the shortest and the longest bit time of the partner
LONG = 29.9
SENDS = 650             # us after E: the node's answer has begun by then, and it is not over 365 us later
SEED = 20261226


async def begin(dut):
    bench, pc = await start_node(dut)
    return bench, pc, Talk(bench, pc, (A, B))


async def end(bench, pc, talk, quiet=0.0):
    await talk.finish(quiet)
    await end_node(bench, pc)


def same(what, seen, text):
    need(seen == text, f"{what}: {seen} instead of {text}")


# ------------------------------------------------------------------------------------------------ the examples of the text
@cocotb.test()
async def example_1_write_with_urgent_byte(dut):
    """Section 9, example 1: every level and every byte. R2 to R6, R9, R18, R23."""
    bench, pc, talk = await begin(dut)
    wave, f = await talk.write([0x31, 0xA5], {1: 0x7E}, T=23.0)
    same("the partner's frame of the test", as_text(wave.chars), [
        "--", "1", "01010101", "0 000010000010 1", "0 100011000000 1", "0 011111101111 1", "0 101001010000 1", "0 110000011001 1"])
    same("R9, the node's frame", as_text(f.chars), ["--", "1", "01010101", "0 000110000000 1", "0 101111010110 1"])
    await talk.finish()
    same("R9, the bytes to the computer", bytes(pc.got).hex(" "), "57 02 44 31 55 7e 44 a5 47")
    await end(bench, pc, talk, quiet=800)


@cocotb.test()
async def example_2_ask_with_urgent_byte(dut):
    """Section 9, example 2: every level and every byte. R2 to R6, R11, R19, R23."""
    bench, pc, talk = await begin(dut)
    talk.desk.load([0x10, 0x20, 0x30])
    talk.desk.hurry(0xC4)
    await talk.desk.told()
    wave, f = await talk.ask(T=29.0, wait=1010)
    same("the partner's frame of the test", as_text(wave.chars), ["--", "1", "01010101", "0 000100000000 1", "0 001101100001 1"])
    same("R11, the node's frame", as_text(f.chars), [
        "--", "1", "01010101", "0 001000000011 1", "0 001000111111 1", "0 000010000000 1", "0 000001000000 1", "0 000011000000 1",
        "0 110101011111 1"])
    await talk.finish()
    same("R11, the bytes to the computer", bytes(pc.got).hex(" "), "4b 41 56 53")
    await end(bench, pc, talk, quiet=800)


# ----------------------------------------------------------------------------------------------------------- the good frames
@cocotb.test()
async def released_from_reset_on(dut):
    """R1 from the reset on, at rest and after an answer, which is never repeated (neither are those of the two examples); R10."""
    async def watch():
        while True:
            for pin, name in ((A, "A"), (B, "B")):
                level = driven(dut.uio_oe, dut.uio_out, pin)
                need(level is None, f"R1: the node drives {name} to {level} before any frame has come")
            await Timer(1, "us")

    task = cocotb.start_soon(watch())
    bench, pc, talk = await begin(dut)
    await Timer(400, "us")
    task.cancel()
    await talk.ask(T=26.0)
    await end(bench, pc, talk, quiet=800)


@cocotb.test()
async def ends_of_the_partner_times(dut):
    """R7, R8: both ends of the bit time with both ends of the low gap, pauses of 0 to 3 T, every change 1 us off to the worst
    side, the wires 100 ns apart, the earliest and the latest turns of the partner. R9, R10. Section 7: the node takes commands while
    it sends; a U that has to wait holds back the L behind it, so that the answer is NONE."""
    bench, pc, talk = await begin(dut)
    rng, desk = random.Random(SEED), talk.desk
    late = dict(mark=1.0, edges=(1, -1, 1, -1, 1, -1, 1, -1), inner=-1.0, skew=100)      # M is 1 us long, the characters early
    early = dict(mark=-1.0, edges=(-1, 1, -1, 1, -1, 1, -1, 1), inner=1.0, skew=-100)    # M is 1 us short, the characters late
    await talk.write(rng.sample(range(256), 3), T=FAST, low=42.0, space=(14, 15, 16, 17), hold=26, rule="R7, R8, R9",
                     during=[(SENDS, lambda: desk.junk(0x54))], **late)
    await talk.write(rng.sample(range(256), 2), T=LONG, gap=2.1, space=(17,), hold=100, again=600, rule="R7, R8, R9",
                     during=[(SENDS, lambda: desk.junk(0x4C, 0))], **early)
    desk.hurry(0x2D)
    desk.hurry(0xD2)
    desk.load([0x69])
    await talk.ask(T=FAST, gap=2.1, space=(17,), hold=100, empty="R7, R8, R10", **early)
    await talk.write(rng.sample(range(256), 1), T=LONG, gap=1.9, space=(14,), hold=26, rule="R7, R9", **late)
    await end(bench, pc, talk)


@cocotb.test()
async def longest_frames(dut):
    """R9 with N = 64 at the highest speed, while the computer gives an answer of 64 bytes; R11 with these 64 bytes, while the
    computer gives urgent bytes at all phases of a character (R19, section 5). In both frames commands are complete 3 to 20 us after
    a stop bit has begun: K and E 06 come behind the report of that character, and no report is torn apart (section 7)."""
    bench, pc, talk = await begin(dut)
    rng, desk = random.Random(SEED + 1), talk.desk
    answer = rng.sample(range(256), 64)
    size = (11 + 14 * 66) * FAST

    def wrong_byte():
        desk.junk(0x4D)

    # behind W, D (the last byte of the L), D again and again, G
    exact = [(0, 3, wrong_byte), (20, 3, desk.send_rest)] + [(24 + 2 * k, 3 + k, wrong_byte) for k in range(18)] + [(65, 3, wrong_byte)]
    await talk.write(rng.sample(range(256), 64), T=FAST, during=[(-0.8 * size, lambda: desk.load(answer, keep=1))], exact=exact)

    async def urgent():
        """Every sixth character: an urgent byte whose last byte leaves the computer so many us before the character ends, and
        reaches the node up to 30 us later. Complete 200 us before the end, it has to go next. Then a wrong byte right behind the start
        of the stop bit of the urgent character (V), and of the check (S), the 75th character."""
        count, before = 0, [240, 233, 330, 236, 285, 260, 150, 90, 30]
        async for start in talk.partner.node_starts():
            if count % 6 == 0 and before:
                desk.hurry(rng.randrange(256), keep=1)
                await until(start + 14 * BIT - before.pop(0) * US)
                desk.send_rest()
            elif count % 6 == 1 or count == 74:
                await desk.place(wrong_byte, start + 13 * BIT + 4 * US)
            count += 1

    task = cocotb.start_soon(urgent())
    wave, f = await talk.ask(T=FAST, exact=[(1, 3, wrong_byte)])
    task.cancel()
    need(f.kind == DATA and len(f.payload) == 64, "the test itself: no DATA frame of 64 bytes")
    await end(bench, pc, talk)


@cocotb.test()
async def answer_store(dut):
    """R11, R12, R21: a second L waits for the end of the first DATA frame and holds back everything behind it, a U and a wrong
    command; 4C 00 behind the first L does not wait for the store (R22). Then an L that is complete 209 us before E has to be used."""
    bench, pc, talk = await begin(dut)
    desk = talk.desk
    desk.load([0xC1])
    desk.junk(0x4C, 0)
    desk.load([0x4B, 0x00])
    desk.hurry(0x53)
    desk.junk(0x41)
    await talk.ask(T=24.0)
    await talk.ask(T=24.0)
    _, f = await talk.ask(T=24.0, empty="R12", during=[(SENDS, lambda: desk.junk(0xC4))])
    need(f.kind == NONE, "the test itself: no NONE frame")
    wave, f = await talk.ask(T=24.0, during=[(-430, lambda: desk.load([0xFF], keep=1))], exact=[(-1, 24 - 209, desk.send_rest)])
    need(f.kind == DATA, "the test itself: the answer was not given in time")
    await end(bench, pc, talk)


@cocotb.test()
async def urgent_bytes(dut):
    """R18: urgent bytes at every allowed place of a WRITE. R20: a waiting urgent byte changes no ACK. R19: it goes right behind the
    header of the next DATA frame; one for which no place is left waits for the frame after; two never stand in a row. Section 7: a
    second U waits until the V of the first, a second L until the S, and each holds back the wrong command behind it; the node takes
    an L while it sends."""
    bench, pc, talk = await begin(dut)
    desk = talk.desk
    desk.hurry(0x9E)
    await talk.write([0x00, 0xFF, 0x2C], {0: 0xFF, 1: 0x00, 2: 0x71}, T=22.5, during=[(SENDS, lambda: desk.load([0x56]))])
    desk.hurry(0x01)
    desk.junk(0x56)
    desk.load([0x80, 0xF0])
    desk.junk(0x4C, 0x41)
    desk.hurry(0x3A)
    await talk.ask(T=23.0)
    _, f = await talk.ask(T=23.0)
    same("R19, section 5: the order of the characters", "".join(c.what for c in f.chars), "HUPUPC")
    await end(bench, pc, talk)


# ---------------------------------------------------------------------------------------------------------- the wrong frames
async def refuse(talk, chars, code, rule, i, lo, hi, loose=False, last=False, after=0.0, T=FAST, **how):
    """A frame with a fault in character i that shows lo to hi bit times after its start edge (section 7: from the first wrong bit
    to the latest moment that the text allows). As the last one of a row it is sent to its end and the partner sees that no answer
    comes; otherwise the low gap of the next frame begins right at the end of the bad character, or `after` bit times later."""
    wave = Wave(chars if last else chars[:i + 1], T, **how)
    wave.end = wave.E + round(after * wave.T)
    await talk.wrong(wave, code, wave.at(i, lo), wave.at(i, hi), rule, bad=i, loose=loose, follow=not last)


async def stop_after(talk, chars, count, last=False, T=FAST, **how):
    """A frame that stops after `count` characters. The error must have come before the next low gap begins."""
    wave = Wave(chars[:count], T, **how)
    wave.end = wave.at(-1, 19) + 380 * US
    await talk.wrong(wave, 2, wave.at(-1, 18), wave.at(-1, 19), "R14", broken=True, follow=not last)


async def late_start(talk, chars, i, T=FAST):
    """A frame whose character i, the last one sent, begins 19.5 T after the one before it: the node has given the frame up by then
    and ignores that character."""
    wave = Wave(chars[:i + 1], T, space=[19.5 if k == i - 1 else 14 for k in range(i + 1)])
    await talk.wrong(wave, 2, wave.at(i - 1, 18), wave.at(i - 1, 19), "R14", bad=i, follow=True)


async def cut_in(talk, chars, i, bits, T=FAST, **how):
    """A frame in which the next low gap begins so many bit times after the start edge of character i. The node measures its 35 us
    roughly: 30 to 42 us."""
    wave = Wave(chars, T, **how)
    wave.cut(wave.at(i, bits))
    await talk.wrong(wave, 2, wave.end + 30 * US, wave.end + 42 * US, "R15", bad=i + 1 if bits >= 14 else i, follow=True)


def spoilt(chars, i, bit, level):
    return chars[:i] + [chars[i].spoil(bit, level)] + chars[i + 1:]


def at_equal(bit, level):
    """When the node can see that A and B are equal in this bit, in bit times. After a look at both low it may wait for the 35 us of
    a low gap, 1.6 bit times at the most, before it decides."""
    return bit, bit + (0.7 if level == "+" else 2.3)


def behind_equal(bit, level):
    """So many bit times after such a character the next low gap begins: at once, unless the node may still be waiting then."""
    return 2 if level == "-" and bit > 11 else 0


@cocotb.test()
async def wrong_check_and_missing_end(dut):
    """R13: each of the 12 bits of the check wrong, an urgent character in the place of the check, a wrong check behind an urgent
    byte. R14: a frame that stops after each kind of character, or goes on 19.5 T after a start edge. The stored answer outlives them
    all (R11); in the ASK for it every change inside a character comes too early for a look later than 0.7 T into a bit."""
    bench, pc, talk = await begin(dut)
    talk.desk.load([0xA7])
    await talk.desk.told()
    for bit in range(12):
        chars = characters(ASK if bit % 2 else WRITE)
        chars[1] = Char("C", chars[1].value ^ 1 << bit)
        await refuse(talk, chars, 1, "R13", 1, 0, 14, last=bit > 9)
    chars = characters(WRITE, [0x5A])
    await refuse(talk, chars[:2] + [Char("U", 0x7E)] + chars[2:], 1, "R13", 2, 0, 14)
    chars = characters(WRITE, [0x11], {0: 0xEE})
    await refuse(talk, chars[:3] + [Char("C", chars[3].value ^ 0x801)], 1, "R13", 3, 0, 14)
    await late_start(talk, characters(ASK), 1)
    await late_start(talk, characters(WRITE, [0x1E]), 1)
    await late_start(talk, characters(WRITE, [0xE1]), 2)
    await stop_after(talk, characters(WRITE, [0x21, 0x43]), 1)
    await stop_after(talk, characters(WRITE, [0x65, 0x87]), 2)
    await stop_after(talk, characters(WRITE, [0xA9, 0xCB], {0: 0xED}), 2)
    await stop_after(talk, characters(WRITE, [0x0F]), 2, last=True)
    await stop_after(talk, characters(ASK), 1, last=True)
    _, f = await talk.ask(stored="R11, section 4 (one look 0.3 T to 0.7 T into each bit)", **around_the_looks(23.5, late=False))
    need(f.kind == DATA, "the test itself: no DATA frame")
    await end(bench, pc, talk)


@cocotb.test()
async def low_gap_inside_a_frame(dut):
    """R15: a low gap inside each kind of character, right behind one and later, in the mark and in the preamble; each time the frame
    that it opens is handled normally. Section 6: both wires low for only 30 us are no low gap, and the node ignores what follows.
    In the last frame every change inside a character comes too late for a look earlier than 0.3 T into a bit."""
    bench, pc, talk = await begin(dut)
    await talk.unseen(Wave(characters(ASK), FAST, low=30.0), "section 6 (both wires low for 30 us are no low gap)")
    chars = characters(WRITE, [0x35, 0xCA], {1: 0x66})
    for i, bits in ((0, 5.4), (0, 14.0), (1, 3.3), (1, 14.6), (2, 9.5), (2, 15.1)):
        await cut_in(talk, chars, i, bits, space=(16,))
    await cut_in(talk, characters(WRITE, [0x0F]), 2, 6.4)
    await cut_in(talk, characters(ASK), 1, 13.1)        # in the stop bit of the check, before any look at it
    wave = Wave(chars, FAST)
    wave.cut(wave.e0 - wave.T // 2)                     # in the mark: for the node this may be edge 0
    await talk.wrong(wave, (2, 5), wave.end, wave.end + 270 * US, "R15", bad=0, follow=True)
    wave = Wave(chars, FAST)
    wave.cut(wave.edge[3] + wave.T // 2)
    await talk.wrong(wave, (2, 5), wave.end, wave.e0 + 270 * US, "R15", bad=0, follow=True)
    await talk.write([0xD2], rule="R9, section 4 (one look 0.3 T to 0.7 T into each bit)", **around_the_looks(22.5, late=True))
    await end(bench, pc, talk)


@cocotb.test()
async def bad_characters(dut):
    """R16 and the other causes of code 03: the stop bit 0 in each kind of character; the start bit 1 at its look; A and B equal, both
    high or both low, at the look at each of the 14 bits; bits 11 to 8 of a payload character 1 to 14; two urgent characters in a row.
    A character with a wrong value gives no D and no U."""
    bench, pc, talk = await begin(dut)
    one, urgent, none, ask = characters(WRITE, [0x69]), characters(WRITE, [0x96], {0: 0x5D}), characters(WRITE), characters(ASK)
    for chars, i in ((one, 0), (one, 1), (urgent, 1), (none, 1), (ask, 1)):
        await refuse(talk, spoilt(chars, i, 13, "0"), 3, "R16", i, 13, 13.7, loose=chars[i].what != "C", last=chars is ask)
    for i in (0, 1):
        await refuse(talk, spoilt(one, i, 0, "1"), 3, "section 6, code 03 (the start bit is 1 at its look)", i, 0, 0.7)
    rule = "section 6, code 03 (A and B equal at a look)"
    for bit in range(14):
        level = "-+"[bit % 2]
        await refuse(talk, spoilt(one, 0, bit, level), 3, rule, 0, *at_equal(bit, level), loose=bit == 13, after=behind_equal(bit, level))
    for chars, i, bit, level in ((one, 1, 4, "+"), (urgent, 1, 11, "-"), (none, 1, 13, "-"), (ask, 1, 2, "+")):
        await refuse(talk, spoilt(chars, i, bit, level), 3, rule, i, *at_equal(bit, level), after=behind_equal(bit, level))
    for high in range(1, 15):
        chars = characters(WRITE, [0x3C + high])
        chars[1] = Char("P", high << 8 | chars[1].value)
        await refuse(talk, chars, 3, "section 6, code 03 (bits 11 to 8 of a payload character)", 1, 10, 13.7)
    rule = "section 6, code 03 (two urgent characters in a row)"
    await refuse(talk, urgent[:2] + urgent[1:], 3, rule, 2, 9, 13.7)
    chars = characters(WRITE, [0x11, 0x22], {1: 0x33})
    await refuse(talk, chars[:3] + chars[2:], 3, rule, 3, 9, 13.7, last=True)
    await end(bench, pc, talk)


@cocotb.test()
async def bad_header(dut):
    """R17 and the other causes of code 04: all 30 types that are not 1 or 2, N above 64 (no W), ASK with N not 0."""
    bench, pc, talk = await begin(dut)
    for kind in [0, *range(3, 32)]:
        await refuse(talk, characters(kind), 4, "section 6, code 04 (type not 1 or 2)", 0, 1, 13.7)
    for n in (127, 96, 72, 66, 65):
        await refuse(talk, characters(WRITE, n=n), 4, "R17", 0, 1, 13.7, last=n == 65)
    for n in (64, 16, 2, 1):
        await refuse(talk, characters(ASK, [0x42] * n), 4, "section 6, code 04 (ASK with N not 0)", 0, 1, 13.7, last=n == 1)
    await end(bench, pc, talk)


@cocotb.test()
async def bad_preamble(dut):
    """Code 05: each of the edges 1 to 7 and the header's start edge too early and too late after the change before it; M too short
    and too long although every single distance is allowed; a frame that stops in the preamble; edge 0 never or too late. The partner
    comes back only 2000 us after E, with a frame that is right for the node: edge 0 and the distances just inside the limits."""
    bench, pc, talk = await begin(dut)
    ask = characters(ASK)

    async def refused(wave, first, what):
        wave.cut(wave.at(0, 3.4))                   # the next low gap comes when the header has just begun
        await talk.wrong(wave, 5, first, wave.e0 + 270 * US, f"section 6, code 05 ({what})", bad=0, follow=True)

    for k in range(1, 9):
        name = f"edge {k}" if k < 8 else "the header's start edge"
        wave = Wave(ask, 26.0, steps=[18.0 if j == k else 26.0 for j in range(1, 9)])
        await refused(wave, wave.edge[k], f"{name} 18 us after the change before it")
        wave = Wave(ask, 26.0, steps=[35.0 if j == k else 26.0 for j in range(1, 9)])
        await refused(wave, wave.edge[k - 1] + 33 * US, f"{name} 35 us after the change before it")
    wave = Wave(ask, 26.0, steps=[20.7] * 8)
    await refused(wave, wave.edge[7], "M = 144.9 us")
    wave = Wave(ask, 26.0, steps=[32.0] * 8)
    await refused(wave, wave.e0 + 217 * US, "M = 224 us")
    wave = Wave([], 26.0)
    wave.cut(wave.edge[3] + 1)
    wave.end = wave.e0 + 620 * US
    await talk.wrong(wave, 5, wave.edge[3] + 33 * US, wave.e0 + 270 * US, "section 6, code 05 (no edge after edge 3)", follow=True)
    wave = Wave([], 26.0)
    wave.end = wave.e0 + 650 * US
    await talk.wrong(wave, 5, wave.edge[7] + 33 * US, wave.e0 + 270 * US, "section 6, code 05 (no header)", follow=True)
    wave = Wave([], 26.0)
    wave.cut(wave.up + 1)
    wave.end = wave.up + 510 * US
    await talk.wrong(wave, 5, wave.up + 100 * US, wave.up + 130 * US, "section 6, code 05 (no edge 0 at all)", follow=True)
    wave = Wave(ask, 26.0, high=130.0)
    await talk.wrong(wave, 5, wave.up + 100 * US, wave.up + 130 * US, "section 6, code 05 (edge 0 comes 130 us after the low gap)", bad=0,
                     hold=100, again=2000)
    steps = [20.5, 32.5, 20.5, 32.5, 20.5, 32.5, 26.0, 32.5]
    await talk.write([0x24], T=sum(steps[:7]) / 7, high=98.0, steps=steps,
                     rule="R9, section 6 (edge 0 98 us after the low gap, edges 20.5 and 32.5 us apart are right)")
    await end(bench, pc, talk)


# ------------------------------------------------------------------------------------------------------------- the computer
@cocotb.test()
async def wrong_commands_and_slow_computer(dut):
    """R22 and the other causes of code 06: each first byte that is not 4C or 55, n = 0 and n above 64; what follows is read as new
    commands. Then a slow computer: an answer or an urgent byte of which the last byte is missing (R10, R20), reports that nobody
    fetches; the node answers in time all the same."""
    bench, pc, talk = await begin(dut)
    desk = talk.desk
    for first in range(256):
        if first not in (0x4C, 0x55):
            desk.junk(first)
    for n in (0, 65, 66, 68, 72, 0x4C, 80, 0x55, 96, 127, 128, 129, 192, 255):
        desk.junk(0x4C, n)
    desk.hurry(0x4C)
    desk.load([0x55, 0x4C], keep=1)
    await desk.told()
    _, f = await talk.ask(T=FAST)
    need(f.kind == NONE, "the test itself: no NONE frame")
    desk.send_rest()
    desk.hurry(0x4B, keep=1)
    await desk.told()
    await desk.settle()
    async with pc.lock:                             # A, V and S wait, then W 0 and G: never more than four bytes
        busy = desk.busy()
        _, f = await talk.ask(T=FAST)
        need(f.kind == DATA, "the test itself: no DATA frame")
        busy[1] = now()
    await desk.settle()
    desk.send_rest()
    await desk.told()
    async with pc.lock:
        busy = desk.busy()
        await talk.write([], T=FAST)
        busy[1] = now()
    await end(bench, pc, talk)


# ----------------------------------------------------------------------------------------------------------- random contents
@cocotb.test()
async def random_frames(dut):
    """24 frames with random contents and random times inside the allowed ranges: 4 good writes, 16 frames broken in a random place, 4
    questions with random answers; the computer gives answers and urgent bytes in between. All statements."""
    bench, pc, talk = await begin(dut)
    rng, desk = random.Random(SEED + 2), talk.desk
    plan = ["write"] * 4 + ["ask"] * 3 + ["check", "stop", "gap", "stop bit", "nibble", "equal"] * 2 + ["gap", "too long", "type", "double"]
    rng.shuffle(plan)
    for what in plan + ["ask"]:
        times = dict(T=rng.uniform(FAST, LONG), gap=rng.uniform(1.9, 2.1), mark=rng.uniform(-1, 1), skew=rng.randint(-100, 100),
                     edges=[rng.uniform(-1, 1) for _ in range(8)], inner=lambda k: rng.uniform(-1, 1),
                     space=[rng.choice((14, rng.uniform(14, 17))) for _ in range(9)])
        turn = dict(hold=rng.uniform(26, 100), again=rng.uniform(200, 300), wait=rng.choice((0, 0, rng.uniform(0, 200))))
        waiting = [c.kind for c in desk.todo]
        if not desk.store and "L" not in waiting and rng.random() < 0.8:
            desk.load(rng.randbytes(rng.randint(1, 2)))
        if not desk.urgent and "U" not in waiting and rng.random() < 0.5:
            desk.hurry(rng.randrange(256))
        payload = list(rng.randbytes(rng.randint(1, 2)))
        urgent = {k: rng.randrange(256) for k in range(len(payload)) if rng.random() < 0.3}
        if what == "write":
            await talk.write(payload, urgent, **turn, **times)
            continue
        if what == "ask":
            await talk.ask(**turn, **times)
            continue
        chars = characters(WRITE, payload, urgent)
        i = rng.randrange(len(chars))
        if what == "check":
            chars[-1] = Char("C", chars[-1].value ^ rng.randrange(1, 4096))
            await refuse(talk, chars, 1, "R13", len(chars) - 1, 0, 14, **times)
        elif what == "stop":
            await stop_after(talk, chars, max(i, 1), **times)
        elif what == "gap":
            await cut_in(talk, chars, i, rng.uniform(0.5, 12.2), **times)
        elif what == "stop bit":
            await refuse(talk, spoilt(chars, i, 13, "0"), 3, "R16", i, 13, 13.7, loose=True, **times)
        elif what == "nibble":
            i = next(k for k, c in enumerate(chars) if c.what == "P")
            chars[i] = Char("P", rng.randint(1, 14) << 8 | chars[i].value)
            await refuse(talk, chars, 3, "section 6, code 03", i, 10, 13.7, **times)
        elif what == "equal":
            bit, level = rng.randrange(14), rng.choice("+-")
            if level == "-":
                times["T"] = min(times["T"], 28.0)      # both low for 30 us at the most: this is no low gap
            await refuse(talk, spoilt(chars, i, bit, level), 3, "section 6, code 03", i, *at_equal(bit, level), loose=bit == 13,
                         after=behind_equal(bit, level), **times)
        elif what == "double":
            chars[1:1] = [Char("U", rng.randrange(256)) for _ in range(2)]
            await refuse(talk, chars, 3, "section 6, code 03", 2, 9, 13.7, **times)
        elif what == "too long":
            await refuse(talk, characters(WRITE, payload, n=rng.randint(65, 127)), 4, "R17", 0, 1, 13.7, **times)
        elif what == "type":
            kind = rng.choice([0, *range(3, 32)])
            await refuse(talk, characters(kind, payload), 4, "section 6, code 04", 0, 1, 13.7, **times)
    await end(bench, pc, talk)
