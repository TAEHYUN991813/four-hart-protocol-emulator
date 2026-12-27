# Lamplight(inv_f2) 칩 시험: 본문의 두 예제, 주소, 틀린 틀, LOST, 느린 컴퓨터를 상대 장치 모형으로 확인
"""The tests of Lamplight on the chip.

PINS (section 2)     P0 = DOWN, the partner drives it
                     P1 = UP,   the node (the chip) drives it

The partner model works out from the text what every frame has to cause, and judges UP, the drivers of both wires and the
computer's bytes from the end of the reset to the end of the test: R1 to R4, R9 and R20 are checked in every test.
All frames but those of the examples have random contents from fixed seeds and start at any phase of the clock. What send()
sends has a bit time of 129.74 or 130.26 ns and changes that are 5 ns off (R5); the waveforms of play() have 130 ns and exact
changes.

  example_1            R2 R3 R4 R6 R9 R20         section 12, bit by bit
  example_2            R8 R9 R10 R21              section 13, bit by bit; LOST in a silence
  silence              R14 to R18 R21 R22 R24 R25 R26 R28
                                                  LOST after SETUP, after DATA and after LIFE to a stranger; wrong frames
                                                  neither put it off nor bring it again; several faults in one frame
  addresses            R5 R9 R10 R11 R13 R23      every group address, 0xFF, addresses one bit off
  cut_frames           R6 R14 R19 R26             cut frames, each followed by a good exchange; twenty LOADs at once
  long_frames          R6 R7 R12 R14 R19 R27      frames that are too long, each followed by a good exchange; a LOAD in pieces
  checks_and_kinds     R7 R8 R12 R15 R16 R17 R19  wrong checks and kinds, each followed by a good exchange
  slow_computer        R4 R9 R10 R23 R28          reports taken late, frames as late as the text allows

Simulated time: the 40 ms of the task are meant for the node model of node_inv_f2.py at the pace of the examples, and up to
43 ms are fine; it takes about 42.7 ms. The run that judges the chip has no such limit: a slower node may take longer.
What no test checks is listed at the end of questions.md."""
import cocotb
from cocotb.triggers import RisingEdge

from node import end_node, start_node
from partner_inv_f2 import *
from wires import driven

# The tables of the text: the bytes of the frame, and its border changes in ns
DATA_35 = ("AA AA D8 35 11 2B 01 A1 B2 C3 D4 EC", (
    2145, 2275, 2535, 2925, 3055, 3705, 3965, 4355, 4485, 4875, 5005, 5265, 6045, 6435, 6565, 6695, 6825, 6955,
    7085, 7475, 7605, 7735, 8645, 8905, 9295, 9425, 9685, 9815, 9945, 10205, 10465, 11245, 11505, 11765, 12155,
    12285))
ANSWER_00 = ("AA AA D8 00 33 AD 03 12 34 56 78 15", (
    2145, 2275, 2535, 2925, 3185, 3315, 3445, 3575, 3705, 3835, 3965, 4225, 4485, 4745, 5005, 5525, 6175, 6305,
    6565, 6695, 6825, 6955, 7085, 7215, 7605, 7995, 8125, 8255, 8385, 8905, 9165, 9295, 9555, 10335, 10465,
    10595, 10855, 10985, 11115, 12155, 12285, 12415))
DATA_6C = ("AA AA D8 6C 11 8E 02 F0 0F 80 7F 00", (
    2145, 2275, 2535, 2925, 3185, 3445, 3835, 4355, 4485, 4875, 5005, 5135, 5395, 5525, 5785, 5915, 6565, 6695,
    6825, 6955, 7085, 7215, 7345, 7475, 7605, 7865, 7995, 8125, 8255, 8385, 8515, 8645, 8905, 9035, 9165, 9295,
    9425, 9555, 9685, 9815, 9945, 10075, 10335, 10465, 10595, 10725, 10855, 10985, 11115, 11375, 11505, 11635,
    11765, 11895, 12025, 12155, 12285, 12415))
LIFE_35 = ("AA AA D8 35 22 F5 06 00 00 00 00 00", (
    2145, 2275, 2535, 2925, 3055, 3705, 3965, 4095, 4485, 4615, 5005, 5785, 5915, 6045, 6435, 6695, 6825, 6955,
    7085, 7215, 7345, 7475, 7605, 7735, 7865, 7995, 8125, 8255, 8385, 8515, 8645, 8775, 8905, 9035, 9165, 9295,
    9425, 9555, 9685, 9815, 9945, 10075, 10205, 10335, 10465, 10595, 10725, 10855, 10985, 11115, 11245, 11375,
    11505, 11635, 11765, 11895, 12025, 12155, 12285, 12415))
LIFE_00 = ("AA AA D8 00 22 94 05 00 00 00 00 00", (
    2145, 2275, 2535, 2925, 3185, 3315, 3445, 3575, 3705, 3835, 3965, 4095, 4485, 4615, 5005, 5135, 5265, 5915,
    6175, 6695, 6825, 6955, 7085, 7215, 7345, 7475, 7605, 7735, 7865, 7995, 8125, 8255, 8385, 8515, 8645, 8775,
    8905, 9035, 9165, 9295, 9425, 9555, 9685, 9815, 9945, 10075, 10205, 10335, 10465, 10595, 10725, 10855,
    10985, 11115, 11245, 11375, 11505, 11635, 11765, 11895, 12025, 12155, 12285, 12415))


class FromReset:
    """The wires before start_node() has made the bench."""

    def __init__(self, dut):
        self.dut = dut

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    def other(self, pin):
        return driven(self.dut.uio_oe, self.dut.uio_out, pin)


async def begin(dut, own, group, mask, seed=0, pause=0):
    """The wires are watched from the end of the reset on. SETUP is sent; the first frame may start 400 us after it."""
    watch = Watch(FromReset(dut), (dut.uio_oe, dut.uio_out), RisingEdge(dut.rst_n))
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, watch, seed)
    await p.setup(own, group, mask, pause)
    return p


async def end(p):
    await p.finish()
    cocotb.log.info(f"simulated since the start of the program: {(now() - p.born) / US / 1000 + 0.05:.2f} ms")
    await end_node(p.bench, p.pc)
    p.look()


def same_as_table(table, changes, off, rule):
    """Compares changes (ps after the first one, level) with a table of the text; off: how many ns are allowed."""
    due = sorted([130 * k for k in range(96)] + list(table[1]))
    good = len(changes) == len(due) and all(abs(t / NS - want) <= off and level == i % 2
                                            for i, ((t, level), want) in enumerate(zip(changes, due)))
    if not good:
        raise Broken(f"{rule}: the changes of the frame {table[0]} are not those of the example: "
                     f"{[t / NS for t, _ in changes]} instead of {due}")


def bits_in(table):
    return bits_of(*bytes.fromhex(table[0]))


def then(first, high_ns, second):
    """The changes of first, DOWN high for high_ns, and the changes of second."""
    t = first[-1][0] + round(high_ns * NS)
    return first + [(t + at, level) for at, level in second]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def example_1(dut):
    """Section 12: DATA to the own address, answered with a LOAD."""
    p = await begin(dut, 0x35, 0x64, 0xE7)
    p.load(0x12, 0x34, 0x56, 0x78)
    x = await p.send(bits_in(DATA_35), at=p.zero + 400 * US, style=NORMAL)
    same_as_table(DATA_35, x.changes, 0, "wrong test")
    same_as_table(ANSWER_00, x.answer.changes, 15, "R2, R3, R6")
    await p.rest()
    if p.pc.got != [0xD1, 0x35, 0xA1, 0xB2, 0xC3, 0xD4]:
        raise Broken(f"R9: the computer got {hexa(p.pc.got)} instead of the GOT of the example")
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def example_2(dut):
    """Section 13: DATA to the group, signs of life, then silence."""
    p = await begin(dut, 0x35, 0x64, 0xE7)
    x = await p.send(bits_in(DATA_6C), at=p.zero + 400 * US, style=NORMAL)
    same_as_table(DATA_6C, x.changes, 0, "wrong test")
    x = await p.send(bits_in(LIFE_35), at=p.zero + 1000 * US, style=NORMAL)
    same_as_table(LIFE_35, x.changes, 0, "wrong test")
    same_as_table(LIFE_00, x.answer.changes, 15, "R2, R3, R8")
    await p.lost()
    if p.pc.got != [0xD1, 0x6C, 0xF0, 0x0F, 0x80, 0x7F, 0xD3]:
        raise Broken(f"R8, R9, R21: the computer got {hexa(p.pc.got)} instead of the reports of the example")
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def silence(dut):
    """R22, R24: only wrong frames after SETUP, whose last byte comes late: LOST on time, also with a wrong frame on DOWN at
    2500 us (section 8), while two whole LOADs and an incomplete one wait. R25: then right DATA is answered and starts the
    watch again; its GOT and the next LOST wait for a slow computer (R28). R21, R24: LOST does not come again after a wrong
    frame with any of the four faults. R25: LIFE to a stranger starts the watch again, and wrong frames do not put the third
    LOST off; then DATA gets the second LOAD (R26). R18: the wrong frames have several faults, and addresses of every sort."""
    own, group, other = 0xFE, 0x6F, 0x7E                    # the group value has bits outside the mask
    p = await begin(dut, own, 0x7F, 0xE7, seed=3, pause=220 * US)
    data = p.rng.randbytes
    p.load(*data(4))
    p.load(*data(4))
    p.load(*data(4), only=3)                                # never complete: no effect, also on the watch
    good = frame(own, DATA, data(4))

    async def wrong(fault, bits, what, rule="R18"):
        await p.send(bits, fault, what=f"a frame with {what}", rule=rule)

    await wrong(2, frame(group, DATA, data(4), head=0x0800, pay=0x01), "fill bit 11 and a wrong payload check")
    await wrong(3, frame(other, LIFE, pay=0x40), "a wrong payload check", "R16")
    await wrong(1, frame(other, DATA, data(4))[:61], "another address, cut after bit 60", "R14")
    await wrong(4, frame(other, EMPTY), "kind 44 to another address", "R17")
    await wrong(None, frame(own, LIFE, start=0xD9), "the start word D9")
    low = wave(frame(other, LIFE, head=0x0001)[:62])        # its last bit is a 0: DOWN is low when it is cut
    low[-1] = low[-1][0] + 50 * US, 1
    await p.play(low, 1, at=max(p.free, p.zero + 2495 * US), rule="R18",
                 what="a frame with a wrong header check, cut after bit 61; DOWN stays low for 50 us")
    if p.since:                                             # LOST may come before this frame, or before or after its WRONG
        await p.lost()
    first = p.lost_at - p.zero
    await p.rest()

    async with p.slow_computer():
        x = await p.send(good)
        await p.until(x.end + first + 100 * US)
    await p.lost()

    await wrong(1, frame(other, DATA, data(4), pay=0x40) + bits_of(0xFF), "a wrong payload check and a surplus byte FF")
    await wrong(2, frame(other, 0x10, data(4), head=0x1000, pay=0x08), "fill bit 12, a wrong payload check and kind 10")
    await wrong(4, frame(0xFF, EMPTY), "kind 44 to FF", "R17")
    await wrong(1, frame(0xFF, ANSWER, data(4)) + bits_of(0x00), "kind 33 to FF and a surplus byte 00")
    await wrong(3, frame(other, 0x91, data(4), pay=0x80), "a wrong payload check and kind 91")
    await p.until(p.end + first + 100 * US)                 # if one of these frames had started the watch, LOST came by now

    await p.send(frame(other, LIFE))
    await wrong(2, frame(other, LIFE, head=0x2000), "fill bit 13", "R15")
    await wrong(2, frame(own, DATA, data(4), head=0x4000), "fill bit 14", "R15")
    await wrong(2, frame(own, EMPTY, head=0x8000), "fill bit 15 and kind 44")
    await wrong(1, frame(other, LIFE) + bits_of(0x00), "a surplus byte 00", "R14")
    await wrong(1, frame(own, DATA, data(4), head=0x0010) + good, "a wrong header check and a second frame right behind it")
    await p.lost()
    await p.send(frame(own, DATA, data(4)))
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def addresses(dut):
    """R10, R11: DATA to all four group addresses and to 0xFF, and LIFE. R13: DATA and LIFE to addresses that are off the group
    by one bit of the mask; two of them are off the own address only by a bit that is not in the mask. The LOAD is still
    there afterwards (R10). There is no LOST, though for more than 2800 us only the group, and then only strangers, get
    right frames (R23)."""
    own = 0x65                                              # one bit off the group address 0x64
    p = await begin(dut, own, 0x64, 0xE7, seed=4)
    data = p.rng.randbytes
    p.load(*data(4))
    taken = [frame(a, DATA, data(4)) for a in (0x64, 0x6C, 0x74, 0x7C, 0xFF)] + [frame(a, LIFE) for a in (0x74, 0xFF)]
    strange = [frame(a, DATA, data(4)) for a in (0x75, 0x66, 0x60, 0x44, 0x24, 0xE4)] + [frame(0x6D, LIFE)]
    for part in taken, strange:
        p.rng.shuffle(part)
        for bits in part:
            await p.send(bits)
    await p.send(frame(own, DATA, data(4)))
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def cut_frames(dut):
    """R14: frames that are cut, from every state of the node: in the last bit, in the header, in the start word, after a wrong
    start word and right after a right one (silence has a cut in the data). R19, R26: after each of them right DATA gets the
    next of the LOADs that were given early."""
    own, other = 0x01, 0x81
    p = await begin(dut, own, 0x5A, 0xFF, seed=5)
    data = p.rng.randbytes
    for load in ((0xFF, 0xFF, 0xFF, 0xFF), data(4), (0x00, 0x00, 0x00, 0x00), (LOAD, SETUP, 0xD8, 0xA1), data(4)):
        p.load(*load)                                       # sums 1020, 0 and 764: payload checks 00, 00 and FE
    for _ in range(15):
        p.load(*data(4))                                    # these wait until the end of the test

    async def good():
        await p.send(frame(own, DATA, data(4)))

    await p.send(frame(own, DATA, (0x80, 0x10, 0x20, 0x07))[:95], 1, what="DATA to the own address without its bit 95")
    await good()
    await p.send(frame(other, DATA, data(4))[:45], 1, what="DATA to another address, cut after bit 44")
    await good()
    await p.send(frame(own, DATA, data(4))[:23], None, what="a frame cut one bit before the end of its start word")
    await good()
    await p.send(frame(own, DATA, (0x12, 0x34, 0x56, 0x78), start=0x58)[:61], None,
                 what="a frame with the start word 58, cut after bit 60")
    await good()
    await p.play(then(wave(frame(own, DATA)[:24]), 1900, wave(frame(own, DATA, data(4)))), 1,
                 what="a frame cut after its start word, 1.9 us of high, and right DATA that does not count")
    await good()
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def long_frames(dut):
    """R14: frames that are too long, from every state of the node. The good exchange after each of them (R19) is DATA to an
    own address that fits the group too (R12). After the first one it gets the LOAD that was ready all the time; then one,
    three and four bytes of the next LOAD have come: EMPTY. When its last byte has come, just 200 us before the frame, that
    LOAD is used (R27)."""
    own, other = 0x6C, 0x68
    p = await begin(dut, own, 0x64, 0xE7, seed=2)
    data = p.rng.randbytes
    p.load(*data(4))
    load = data(4)
    p.load(*load, only=1)
    late = wave(frame(other, DATA, (0x7F, 0x01, 0x40, 0x30)))       # payload check F0: its last bit is a 1
    for more, changes, fault, what in (
            ((), wave(frame(own, DATA, data(4)) + bits_of(0x96)), 1, "DATA to the own address with a surplus byte 96"),
            (load[0:2], then(late, 900, wave(bits_of(0x5A))), 1, "DATA to another address and a byte 900 ns after its bit 95"),
            (load[2:3], wave(frame(own, DATA, (0x21, 0x43, 0x65, 0x07), start=0xD0) + bits_of(0x00)), None,
             "a frame with the start word D0 and a surplus byte 00"),
            ((), wave([0, 1] * 65), None, "130 bits 0 1 0 1 ... 0 1 without any start word")):
        await p.play(changes, fault, what=what)
        await p.send(frame(own, DATA, data(4)))
        p.give(*more)
    await p.until(p.free - 215 * US)                        # the last byte comes 200 to 210 us before the frame
    p.give(load[3])
    await p.send(frame(own, DATA, data(4)))
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def checks_and_kinds(dut):
    """R15, R16, R17: one fault at a time, in a frame to the own address while a LOAD is ready. R19: after every kind of them
    right DATA gets that LOAD, or EMPTY when both LOADs are used (R7, R26), and right LIFE gets LIFE, whatever its data are
    (R8), and uses no LOAD. Section 9: after each of the faults 2, 3 and 4 comes right DATA too early, and the node ignores
    it. R12: the own address fits the group."""
    own = 0xD8                                              # it looks like a start word, and it fits the group
    p = await begin(dut, own, 0xDB, 0xF8, seed=18)
    data = p.rng.randbytes
    p.load(*data(4))
    p.load(*data(4))

    async def wrong(fault, what, *args, more=False, **faults):
        """more: DOWN is high for only 1.5 us after the frame, and then comes right DATA, which does not count."""
        bits, what = frame(*args, **faults), f"{NAMES.get(args[1], 'a frame')} to {args[0]:02X} with {what}"
        if more:
            await p.play(then(wave(bits), 1500, wave(frame(own, DATA, data(4)))), fault,
                         what=what + ", 1.5 us of high, and right DATA that does not count")
        else:
            await p.send(bits, fault, what=what)

    await wrong(2, "bit 5 of the header check wrong", own, DATA, data(4), head=0x0020)
    await wrong(3, "bit 7 of the payload check wrong", own, DATA, data(4), pay=0x80, more=True)
    await p.send(frame(own, DATA, data(4)))
    await wrong(3, "the payload check FF in place of 00", own, DATA, (0xF0, 0x0E, 0x01, 0x00), pay=0xFF)
    await p.send(frame(own, LIFE, data(4)))
    await wrong(4, "right checks", own, ANSWER, data(4))
    await wrong(4, "kind 12 and right checks", own, 0x12, data(4), more=True)
    await p.send(frame(own, DATA, data(4)))
    await wrong(2, "bit 9 of the header check wrong", own, LIFE, head=0x0200, more=True)
    await p.send(frame(own, DATA, data(4)))
    await end(p)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def slow_computer(dut):
    """The computer stands still when the first frame comes, 1010 us after SETUP, as late as the text allows. R4: the answer
    does not wait for the computer. R28: it gets all of GOT afterwards. R23: the next right frame, LIFE to another address,
    ends 2398 us after the one before, and there is no LOST. With the mask 0x00 every address is a group address (R9, R10)."""
    own = 0xA7
    p = await begin(dut, own, 0x3C, 0x00, seed=8)
    data = p.rng.randbytes
    p.load(*data(4))
    await p.until(max(p.zero + 900 * US, await p.load_ready()))
    async with p.slow_computer():
        x = await p.send(frame(own, DATA, data(4)), at=max(now(), p.since[0] + 1010 * US))
        await p.until(x.end + 1980 * US)
    await p.send(frame(own ^ 0x80, LIFE), end=x.end + 2398 * US)
    await p.send(frame(own ^ 0x80, DATA, data(4)))
    await end(p)
