# Lamplight(inv_f2) 노드 펌웨어 시험: 글의 R1 ~ R28 을 상대 장치 모형으로 확인 (P0 = DOWN, P1 = UP)
"""Tests of the node of Lamplight on the chip, from spec.md alone. This is a second set: it looks for what a hurried program misses.

Pins, in the order in which section 2 names the wires: P0 = DOWN (the partner drives it), P1 = UP (the node drives it).

In every test the partner (partner_inv_f2.py) watches the whole time: UP and its driver from the start of the program on (R1), that the node
never drives DOWN, every bit and every change of every node frame (R2, R3), the 10 to 50 us of every answer (R4), and every byte of the
reports with its order and time (R20, R28). A test goes on after a breach; the message at the end lists all of them, each with its
statement, its time, what the text demands and what was seen. Unless a test says otherwise a frame starts 400 us after the end of the last
one, the shortest distance that the text allows, and at any phase of the chip's clock. Contents that are not given come from random
numbers with a fixed seed. In "+400 us" the time counts from the last byte of SETUP."""
import random

import cocotb
from cocotb.triggers import First, ReadOnly, RisingEdge

from node import end_node, start_node
from partner_inv_f2 import (ANSWER, DATA, DOWN, EMPTY, LIFE, NS, US, Frame, Partner, bits_of, bytes_of, frame_bits, header_check, hexs, now,
                            payload_check, read_up, show, us)


async def power_up(dut, seen):
    """R1 and section 2 from the reset on, while the program is loaded: UP is high without a change, and nobody drives DOWN."""
    await RisingEdge(dut.rst_n)
    while True:
        await ReadOnly()
        if str(dut.p1.value) != "1":
            seen.append(f"R1 broken at {us(now())}: UP (P1) reads {dut.p1.value} between the reset and 50 us after the start of the program; it is high there")
        if str(dut.uio_oe.value[DOWN]) != "0":
            seen.append(f"R1 / section 2 broken at {us(now())}: the node drives DOWN (P0); it never may")
        await First(dut.p1.value_change, dut.uio_oe.value_change)


async def begin(dut, own, group, mask, loads=(), seed=1):
    """Resets the chip, starts the node, gives SETUP and at once the LOADs after it. Returns the bench and the partner."""
    seen = []
    watch = cocotb.start_soon(power_up(dut, seen))
    bench, pc = await start_node(dut)
    watch.cancel()
    p = Partner(bench, pc, wake=[dut.uio_oe], seed=seed)
    p.breaches += seen[:2]
    p.bench = bench
    if own is not None:
        await p.setup(own, group, mask, loads)
    return p


async def end(p):
    await p.finish()
    await end_node(p.bench, p.pc)


def same_wire(p, start, text):
    """The bytes that UP carried in the frame that began after start are those that the text prints. No frame at all is told by the partner."""
    ch = [c for c in p.up if start < c[0] < start + 80 * US]
    bits = read_up(ch) if ch else None
    if ch and (isinstance(bits, str) or bytes_of(bits) != list(bytes.fromhex(text))):
        p.breach("R2 / example", ch[0][0], f"UP carries {show(ch)}, the text prints {text}")


def same_reports(p, text):
    if list(p.pc.got) != list(bytes.fromhex(text)):
        p.breach("R9, R21 / example", now(), f"the computer got the bytes {hexs(p.pc.got) or '(none)'}, the text prints {text}")


@cocotb.test()
async def test_01_example_1(dut):
    """Section 12 byte by byte: SETUP, a LOAD, DATA at +400 us, ANSWER, GOT (R1 to R4, R6, R9, R20). Only if the node leaves the LOAD waiting in
    its queue, for at most the 1000 us of section 10, does DATA come later, 200 us after the last byte of the LOAD."""
    p = await begin(dut, 0x35, 0x64, 0xE7, loads=[(0x12, 0x34, 0x56, 0x78)])
    f = Frame(0x35, DATA, [0xA1, 0xB2, 0xC3, 0xD4])
    assert bytes_of(frame_bits(0x35, DATA, f.data)) == list(bytes.fromhex("AAAAD835112B01A1B2C3D4EC"))
    await p.ready(p.loads[0])
    await p.send(f)
    same_wire(p, f.t_end, "AAAAD80033AD031234567815")
    await p.quiet(p.free)
    same_reports(p, "D135A1B2C3D4")
    await end(p)


def four(rng):
    return [rng.randrange(256) for _ in range(4)]


def several(rng, address, faults, cut=None, bit=None):
    """DATA with several faults of section 9 at once: 1 a surplus byte or a cut, 2 one wrong bit in the header check (bit; from 11 on the fill
    bits), 3 the payload check, 4 another kind. The lowest number counts, whatever the address (R18)."""
    data, kind = four(rng), rng.choice([0x33, 0x44, 0x10, 0x23, 0x91]) if 4 in faults else DATA
    bit = rng.randrange(11) if bit is None else bit
    header = header_check(address, kind) ^ 1 << bit if 2 in faults else None
    check = (payload_check(data) + rng.randrange(1, 255)) % 255 if 3 in faults else None
    names = {1: f"a cut after bit {cut}" if cut else "a surplus byte", 2: f"bit {bit} of the header check wrong" if bit < 11 else f"fill bit {bit - 10} set",
             3: "a wrong payload check", 4: f"the kind {kind:02X}"}
    return Frame(address, kind, data, min(faults), f"a frame to {address:02X} with {' and '.join(names[n] for n in faults)}", "R18", header=header,
                 check=check, cut=cut, more=bits_of([rng.randrange(256)]) if 1 in faults and not cut else ())


@cocotb.test()
async def test_02_example_2_then_after_lost(dut):
    """Section 13 byte by byte: DATA to the group, LIFE, silence, LOST. Then six frames with several faults, one of each combination, to the own,
    a group, a foreign address and to all: they give one WRONG with the lowest number (R18) and no second LOST (R21). Then right DATA with a LOAD
    given after LOST is served as usual (R25)."""
    rng = random.Random(2)
    p = await begin(dut, 0x35, 0x64, 0xE7, seed=2)
    assert bytes_of(frame_bits(0x6C, DATA, [0xF0, 0x0F, 0x80, 0x7F])) == list(bytes.fromhex("AAAAD86C118E02F00F807F00"))
    assert bytes_of(frame_bits(0x35, LIFE, [0] * 4)) == list(bytes.fromhex("AAAAD83522F5060000000000"))
    await p.send(Frame(0x6C, DATA, [0xF0, 0x0F, 0x80, 0x7F]))
    f = await p.send(Frame(0x35, LIFE), at=p.now_us(1000))
    same_wire(p, f.t_end, "AAAAD8002294050000000000")
    await p.lost()
    same_reports(p, "D16CF00F807FD3")
    again = 2 * now() - f.t_end + 100 * US                         # here a watch that runs on would have told LOST again
    p.load(*four(rng))
    for address, faults in [(0xC3, (3, 4)), (0x35, (1, 2, 3)), (0x35, (1, 2, 4)), (0xFF, (1, 3, 4)), (0x7C, (2, 3, 4)), (0x34, (1, 2, 3, 4))]:
        await p.send(several(rng, address, faults, bit=11 if faults[0] == 2 else None))
    await p.quiet(again)
    await p.send(Frame(0x35, DATA, four(rng), what="the first right frame after LOST"))
    await end(p)


@cocotb.test()
async def test_03_no_right_frame_then_a_standing_computer(dut):
    """The last byte of SETUP comes 400 us after the others: nothing before it, and LOST 2400 to 2800 us after it (R22), although six wrong
    frames come (R24): the other five pairs of faults (R18), and a cut one that ends about 2465 us after SETUP, so that its WRONG and LOST meet;
    both have to come, whole and in any order (section 8). Then the computer stands still, from before DATA to the own address on until LOST has
    to wait too: the answer comes in time all the same; when the computer goes on it gets the whole GOT and then the LOST of the watch that
    DATA started again (R25, R28). The mask is 0x00, so every address is in the group: DATA to any other address is told and not answered (R9, R10)."""
    rng = random.Random(3)
    p = await begin(dut, None, 0, 0, seed=3)
    await p.setup(0xFE, 0xA7, 0x00, pause=(3, 400))
    p.load(*four(rng))
    for address, faults, cut, bit in [(0xFE, (1, 2), 60, 5), (0x13, (1, 3), None, None), (0xFE, (1, 4), 87, None), (0xFF, (2, 3), None, 12),
                                      (0xFE, (2, 4), None, 14)]:
        await p.send(several(rng, address, faults, cut, bit))
    await p.not_lost_yet()
    await p.send(Frame(0xFE, DATA, four(rng), 1, "DATA to FE cut after bit 47, in the middle of the header check", cut=47))
    await p.lost()
    lost = now() - p.t0
    await p.quiet(p.free)
    await p.hold()
    f = await p.send(Frame(0xFE, DATA, four(rng), what="while the computer stands still"))
    await p.quiet(f.t_end + lost + 100 * US)
    p.go_on()
    await p.lost()
    await p.send(Frame(0x01, DATA, four(rng), what="an address of the group, as the mask is 00"))
    await end(p)


def silent_bits(rng, bits_or_start):
    """A frame to 01 whose start word is wrong in one bit, and in whose bits 0xD8 appears nowhere, or a given string of bits without it."""
    if isinstance(bits_or_start, list):
        return Frame(bits=bits_or_start, want=None, what=f"{len(bits_or_start)} bits without a start word")
    while True:
        data = four(rng)
        try:
            return Frame(0x01, DATA, data, None, f"a frame to 01 with the start word {bits_or_start:02X}", start=bits_or_start)
        except AssertionError:
            continue


def ones_missing(rng, address):
    """DATA whose bit 95 is a 1: when it is cut, the wire rests high just as in the second half of that 1."""
    while True:
        data = four(rng)
        if payload_check(data) >= 0x80:
            return Frame(address, DATA, data, 1, f"DATA to {address:02X} cut after bit 94 (bit 95 would be a 1)", cut=94)


@cocotb.test()
async def test_04_cut_frames(dut):
    """Frames that end too early, each followed by a right one 400 us later (R14, R19): cut right after the start word, before bit 95, in a low
    half with DOWN low for 5 us, and bits without a start word: cut one bit before its end, and one wrong bit in it (section 9: no answer,
    no report). In between LOADs come in pieces, C2 alone first, then C2 and one byte: with only a part of a LOAD, DATA gets EMPTY and
    everything else goes on; once complete, the LOAD serves the next DATA (R7, R27)."""
    rng = random.Random(4)
    p = await begin(dut, 0x01, 0x80, 0xFF, seed=4)
    part = p.load(*four(rng), upto=1)
    await p.send(Frame(0x01, DATA, four(rng), 1, "DATA to 01 cut after bit 23, the last of the start word", cut=23))
    await p.send(Frame(0x01, DATA, four(rng), what="after a cut frame, with only C2 of a LOAD"))
    p.more(part)
    await p.send(Frame(0x01, DATA, four(rng), None, "bits cut after bit 22, one before the end of the start word", cut=22))
    await p.send(Frame(0x01, DATA, four(rng), what="after bits without a start word"))
    part = p.load(*four(rng), upto=2)
    await p.send(silent_bits(rng, 0x58))
    await p.send(Frame(0x01, DATA, four(rng), what="after a wrong start word, with only C2 and one byte of a LOAD"))
    p.more(part)
    await p.send(ones_missing(rng, 0x01))
    await p.send(Frame(0x01, DATA, four(rng), what="after a frame cut before bit 95"))
    while True:                                                    # a frame to a foreign address, cut in a low half in the middle of the data
        data = four(rng)
        if not data[1] & 1:
            break
    await p.send(Frame(0x77, DATA, data, 1, "DATA to 77, cut in the low half of bit 64, DOWN stays low for 5 us", cut=64, low=5000))
    await p.send(Frame(0x01, LIFE, four(rng), what="any data, after DOWN was low for 5 us"))
    await end(p)


@cocotb.test()
async def test_05_long_frames_and_the_rest_after_them(dut):
    """Frames that are too long, each followed by a right one 400 us later (R14, R19): a surplus byte; a whole right frame to the own address
    right behind a foreign one; a low from 900 to 965 ns after bit 95; an endless run of 300 bits without a start word. And a right frame that
    starts when DOWN was high for only 1.8 us after a wrong one: it is ignored (section 9). The own address is 0xD8, the start word: only the
    first 0xD8 counts, also where the start word itself is wrong (section 3). LOADs come in pieces: C2 and two bytes, then C2 and three, whose last
    byte enters the queue in the middle of a DATA frame, where ANSWER and EMPTY are both right; after EMPTY the LOAD serves the next DATA (R27,
    section 10)."""
    rng = random.Random(5)
    p = await begin(dut, 0xD8, 0xAA, 0xF0, seed=5)
    part = p.load(*four(rng), upto=3)
    await p.send(Frame(0xD8, DATA, four(rng), 1, "DATA to D8 and a surplus byte", more=bits_of([rng.randrange(256)])))
    await p.send(Frame(0xD8, DATA, [0xD8, 0xAA, 0xD8, 0xD8], what="after a surplus byte, with only C2 and two bytes of a LOAD"))
    p.more(part)
    await p.send(Frame(0x35, DATA, four(rng), 1, "DATA to 35 and right behind it a whole right DATA to D8", "R14 / section 9", more=frame_bits(0xD8, DATA, four(rng))))
    await p.send(Frame(0xD8, DATA, four(rng), what="after two frames in one"))
    part = p.load(*four(rng), upto=4)
    await p.send(Frame(0xD8, DATA, four(rng), 1, "DATA to D8 with a low from 900 to 965 ns after the middle of bit 95", "R14 / section 9", lows=[(900, 965)]))
    await p.send(Frame(0xD8, DATA, four(rng), what="after a late low, with only C2 and three bytes of a LOAD"))
    data = four(rng)
    await p.send(Frame(0xD8, DATA, data, 3, "DATA to D8 with a wrong payload check, and 1.8 us later a right LIFE to D8", check=(payload_check(data) + 1) % 255,
                       then=(1800, Frame(0xD8, LIFE, four(rng)))))
    start = p.free + 40 * US
    late = cocotb.start_soon(p.last_byte_at(part, start + 6 * US))
    await p.send(Frame(0xD8, DATA, four(rng), what="the last byte of a LOAD comes in the middle of it"), at=start)
    await late
    await p.send(silent_bits(rng, [0, 1] * 150))
    await p.send(Frame(0xD8, DATA, four(rng), 1, "DATA to D8 with the start word 58: the first D8 is the address, so 64 bits follow the start word and not 72",
                       "R14 / section 3", start=0x58))
    await p.send(Frame(0xD8, DATA, four(rng), what="after a frame whose address was the start word"))
    await end(p)


@cocotb.test()
async def test_06_checks_kinds_and_the_group(dut):
    """One wrong thing in a frame, and 400 us after each kind of fault a right frame (R15 to R17, R19): a bit of the header check in its low and
    in its high byte, the last fill bit (others are in tests 2 and 3), the payload check, 0xFF in its place for 0x00, the kinds ANSWER and
    EMPTY; in DATA and LIFE, to the own address and to a foreign one, for the node tests every frame (section 9). WRONG is not handed over
    before the end of the frame (R20), looked at in the first one. The right ones go to all addresses of the group 0x64 with the mask 0xE7
    and to 0xFF: told if they are DATA, not answered, no LOAD used (R9 to R11). The own address 0x74 fits the group too and is answered (R12),
    with the LOAD that was ready all the time (R19)."""
    rng = random.Random(6)
    p = await begin(dut, 0x74, 0x64, 0xE7, loads=[four(rng)], seed=6)

    def wrong(address, kind, what, want, flip=0, **more):
        header = header_check(address, kind) ^ flip if flip else None
        return Frame(address, kind, four(rng), want, f"{'DATA' if kind == DATA else 'LIFE'} to {address:02X} with {what}", header=header, **more)

    async def group(address, kind=DATA):
        await p.send(Frame(address, kind, four(rng), what=f"after {p.last.what}"))

    f, start = wrong(0x74, DATA, "bit 3 of the header check wrong", 2, 1 << 3), p.free + 40 * US
    look = cocotb.start_soon(p.look_before(start + f.end, f.what))
    await p.send(f, at=start)
    await look
    await group(0x64)
    await p.send(wrong(0x12, DATA, "bit 10 of the header check wrong", 2, 1 << 10))
    await p.send(wrong(0x74, LIFE, "the last fill bit 1", 2, 1 << 15))
    x = four(rng)
    await p.send(Frame(0x74, LIFE, x, 3, "LIFE to 74 with a payload check that is too large by 1", check=(payload_check(x) + 1) % 255))
    await group(0x7C)
    await p.send(Frame(0x74, DATA, [0x7F, 0x80, 0xFE, 0x01], 3, "DATA to 74 with the payload check FF in place of 00", check=0xFF))
    await group(0xFF)
    await p.send(Frame(0x74, ANSWER, four(rng), 4, "a frame of the kind ANSWER to 74"))
    await group(0x6C, LIFE)
    await p.send(Frame(0x12, EMPTY, [0] * 4, 4, "a frame of the kind EMPTY to the foreign address 12"))
    await p.send(Frame(0x74, DATA, [0x01, 0x02, 0xFC, 0x00], what="the own address, which is in the group; the payload check is FF modulo 255 = 00"))
    await end(p)


def wave(n, rng):
    """The n-th wave at the limits of R5: (bit time, shift of every change after the first, words)."""
    shifts = [(lambda k, w: -5 * NS, "5 ns early"), (lambda k, w: 5 * NS, "5 ns late"),
              (lambda k, w: 5 * NS if k % 2 else -5 * NS, "5 ns late and early in turn"), (lambda k, w: -5 * NS if k % 2 else 5 * NS, "5 ns early and late in turn"),
              (lambda k, w: 5 * NS if w == "m" else -5 * NS, "5 ns late in the middle and early at the border of a bit"),
              (lambda k, w: -5 * NS if w == "m" else 5 * NS, "5 ns early in the middle and late at the border of a bit"),
              (lambda k, w: rng.choice([-5, 5]) * NS, "5 ns early or late at random")]
    shift, words = shifts[n % len(shifts)]
    bit = (129740, 130260)[n % 2]
    return dict(bit=bit, shift=shift, what=f"bit time {bit / 1000} ns, changes {words}")


@cocotb.test()
async def test_07_foreign_addresses_and_waves_at_the_limits(dut):
    """Right frames whose bit time is 129.74 and 130.26 ns in turn and whose changes are all 5 ns off (R5). The group is given as 0x7C with the mask
    0xE7, the same group as 0x64. Between two frames to the own address come DATA to six foreign ones, each of which differs from the group in
    another one of the six bits of the mask, 0x34 from the own address too, and LIFE to 0x00 and to all. They get no answer and no report (R10,
    R11, R13), but each starts the watch again, so LOST never comes, although the first LIFE comes only 3300 us after SETUP and the frames to the
    own address are 3700 us apart (R23). Last DATA to 0x74, the group address that test 6 has as the own one (R11)."""
    rng = random.Random(7)
    p = await begin(dut, 0x35, 0x7C, 0xE7, loads=[(0x55, 0xAA, 0x00, 0xFF)], seed=7)
    await p.send(Frame(0x35, DATA, [0x00, 0xFF, 0xFF, 0x00], **wave(0, rng)))
    for n, address in enumerate([0x6D, 0x7E, 0x70, 0x4C, 0x34, 0xE4, 0x00, 0xFF], 1):
        await p.send(Frame(address, DATA if n < 7 else LIFE, four(rng), **wave(n, rng)))
    await p.send(Frame(0x35, LIFE, [0xFF, 0xFF, 0x00, 0xFF], **wave(1, rng)))
    await p.send(Frame(0x74, DATA, [0x00, 0x00, 0x00, 0x01], **wave(4, rng)))
    await end(p)


@cocotb.test()
async def test_08_loads(dut):
    """Three LOADs right behind SETUP, the first with a payload check that is 0x00 and not 0xFF, the second full of command bytes: used in order,
    each once, by DATA 400 us apart (R6, R26); LIFE in between uses none (R8); then EMPTY (R7). Then a LOAD whose last byte is in the
    queue 201 us before DATA: ANSWER. Last a LOAD whose last byte comes while the node answers: both answers are right, and
    after EMPTY it serves the next DATA (section 10)."""
    rng = random.Random(8)
    p = await begin(dut, 0x64, 0x00, 0xFF, loads=[(0xFF, 0xFF, 0xFF, 0xFF), (0xC2, 0xC1, 0xC2, 0xC2), (0x00, 0x00, 0xFE, 0x00)], seed=8)
    for kind in (DATA, DATA, LIFE, DATA, DATA):
        await p.send(Frame(0x64, kind, four(rng)))
    for before, words in ((201 * US, "201 us before it"), (-30 * US, "30 us after its first change")):
        load = p.load(*four(rng), upto=4)
        start = p.free + max(0, before - 101 * US)                 # after the report of the frame before
        late = cocotb.start_soon(p.last_byte_at(load, start - before))
        await p.send(Frame(0x64, DATA, four(rng), what=f"the last byte of a LOAD comes {words}"), at=start)
        await late
    await p.send(Frame(0x64, DATA, four(rng)))
    await end(p)
