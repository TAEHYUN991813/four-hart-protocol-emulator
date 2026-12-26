# 지어낸 버스 inv_cd 를 말하는 칩(노드)의 시험: 상대 장치 모형이 칩과 말하며 본문의 문장 R1 ~ R24 를 판정
"""Pins, in the order in which the text names the wires: CLK = P0, DATA = P1.

The partner (partner_inv_cd.py) judges every frame of every test: R2 to R8 for each request, the clock of each answer, the
quiet of the wires in between, the start of each request and the time of each report. R1 and R2 are judged at every change of
the chip's outputs, also when the wire does not show it. The tests bring about the cases."""
import random

import cocotb
from cocotb.triggers import First, Timer

from node import end_node, start_node
from partner_inv_cd import LINK, US, Partner, Talk, bits, frame, now
from wires import driven

CLK, DATA = 0, 1                                            # P0, P1


async def begin(dut, poll=500):
    """The chip with its program, the partner on the wires, and the talk with the computer behind the chip."""
    bench, pc = await start_node(dut)
    # start_node returns 50 us after the program has started; 1 us more, because its start is not seen to the clock
    p = Partner(bench, CLK, DATA, up=now() - 51 * US, poll=poll, outputs=(dut.uio_oe, dut.uio_out))
    return bench, pc, p, Talk(p, pc)


@cocotb.test()
async def power_up(dut):
    """R1, R2: from the reset on both wires stay high, then the node drives CLK high, leaves DATA alone and changes nothing for
    200 us, although its first command is complete long before. Its first request comes at the latest 500 us later."""
    seen = []

    async def watch():
        await Timer(300, "ns")                              # the reset
        held = False
        while not seen:
            await First(*(h.value_change for h in (dut.p0, dut.p1, dut.uio_oe, dut.uio_out)), Timer(500, "ns"))
            await Timer(1, "step")
            clk, data = driven(dut.uio_oe, dut.uio_out, CLK), driven(dut.uio_oe, dut.uio_out, DATA)
            when = f"while the program starts (at {now() / US:.3f} us)"
            if int(dut.p0.value) == 0 or clk == 0:
                seen.append(f"R1: CLK is low {when}")
            if int(dut.p1.value) == 0 or data is not None:
                seen.append(f"{'R2' if data else 'R1'}: the node drives DATA {when}")
            if held and clk is None:
                seen.append(f"R1: the node lets go of CLK {when}")
            held = clk is not None

    start = cocotb.start_soon(watch())
    bench, pc, p, talk = await begin(dut)
    start.cancel()
    assert not seen, seen[0]
    talk.send([1, 0x2C, 0])
    await talk.good(0x35, [0x6E])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def example_1(dut):
    """Section 12, example 1, with the bits as they stand there: R2 to R9, R11, R12. The watch looks at every clock."""
    bench, pc, p, talk = await begin(dut, poll=20)
    talk.send([0x01, 0x5A, 0x02, 0x48, 0x69])
    await talk.request([int(b) for b in "010110100" "010000001" "101001100" "101111001" "000000000"])
    S = await p.answer([int(b) for b in "110010010" "100000001" "100000111" "110010100"], ready=40)
    await talk.report([0x00, 0x01, 0xA5], S + 10 * US, S + 300 * US, "R12")
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def example_2(dut):
    """Section 12, example 2, with the bits as they stand there: R18, R21. The watch looks at every clock."""
    bench, pc, p, talk = await begin(dut, poll=20)
    talk.send([0x02, 0x01, 0x7F, 0x01, 0x00])
    await talk.request([int(b) for b in "111111101" "100000001" "111111101" "000000000"])
    R = p.last
    await talk.report([0x07], R + 100 * US, R + 400 * US, "R21")
    await talk.finish(400)
    await end_node(bench, pc)


@cocotb.test()
async def ends_of_the_ranges(dut):
    """R3 to R9, R11, R12 at the ends: SEED and start value 00 and 7F, LEN 0 and 64 both ways, ready 15 and 100 us after R,
    answer bits set 300 and 700 ns after the rise."""
    bench, pc, p, talk = await begin(dut)
    rng = random.Random(64)
    talk.send([1, 0x00, 0], [1, 0x7F, 1, 0x00], [1, 0x00, 2, 0xFF, 0x00])
    await talk.good(0x00, [], ready=15, delay=300)
    await talk.good(0x7F, [0x00, 0xFF], ready=100, delay=300)
    await talk.good(0x00, [0x00, 0xFF, 0x01], ready=100, delay=700)
    talk.send([1, 0x7F, 64, *rng.randbytes(64)])
    await talk.good(0x7F, list(rng.randbytes(64)), ready=15, delay=700)
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def no_answer(dut):
    """R10: no ready, and a ready after R + 120 us: no clock, report 01. The next exchange is a good one again."""
    bench, pc, p, talk = await begin(dut)
    talk.send([1, 0x15, 1, 0x2A], [1, 0x16, 0])
    await talk.unanswered()
    await talk.unanswered(late=121)
    talk.send([1, 0x17, 0], [1, 0x18, 1, 0xC3])
    await talk.unanswered(late=190)
    await talk.good(0x19, [0x3C])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def faulty_requests(dut):
    """R18 to R21: each fault without ready (07) and with a ready of a wrong partner at both ends of its range (08), with a
    first and a last bit of 0 and of 1, and a ready that is too late (07)."""
    bench, pc, p, talk = await begin(dut)
    for fault, seed, data, ready in (
            (1, 0x2A, [], None), (1, 0x55, [0x0F], 15), (1, 0x01, [], 100),
            (2, 0x01, [], None), (2, 0x03, [0x99], 15), (2, 0x06, [], None), (2, 0x7F, [], 100),
            (3, 0x02, [], None), (3, 0x7D, [0x5A], 15), (3, 0x40, [], 100)):
        talk.send([2, fault, seed, len(data), *data])
        await (talk.refused(ready, 50 if ready == 15 else 60) if ready else talk.unanswered())
    talk.send([2, 2, 0x11, 0], [1, 0x12, 1, 0x34])
    await talk.unanswered(late=121)
    await talk.good(0x56, [0x78])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def one_error_in_the_answer(dut):
    """R13 to R17, one thing wrong at a time: LEN above 64; the parity bit of each byte; CHK, or two bits of the payload; bit 7
    of HDR; the end. All other bits are right, and the node has to clock the whole answer."""
    bench, pc, p, talk = await begin(dut)
    right = frame(0x93, [0x5C, 0xE1])
    two_bits = bits(right)
    two_bits[18] ^= 1
    two_bits[25] ^= 1
    cases = [(2, "R13", bits(frame(0x93, [], length=n)), None) for n in (65, 128, 255)]
    cases += [(3, "R14", bits(right, flip={n}), None) for n in range(len(right))]
    cases += [(4, "R15", bits(frame(0x93, [0x5C, 0xE1], check=0x80)), None), (4, "R15", two_bits, None),
              (5, "R16", bits(frame(0x13, [0x5C, 0xE1])), None), (6, "R17", bits(right), [(0.5, 0), (15, None)])]
    for k, (status, rule, sent, end) in enumerate(cases):
        talk.send([1, 0x20 + k, 0])
        await talk.wrong(status, rule, sent, end)
    talk.send([1, 0x3F, 0])
    await talk.good(0x13, [0x5C, 0xE1])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def several_errors_in_the_answer(dut):
    """Section 7: of several errors the first one in the order of the text is reported (R13 to R17). Each error stands once
    against each one that follows it, 02 only against 03; then all of them come together."""
    bench, pc, p, talk = await begin(dut)
    bent = bits(frame(0x93, [0x5C]))
    bent[20] ^= 1                                           # its parity bit and CHK are both wrong now
    missing = [(0.5, 0), (15, None)]
    for k, (status, rule, sent, end) in enumerate((
            (2, "R13", bits(frame(0x93, [], length=65), flip={1}), None),
            (3, "R14", bent, None),
            (3, "R14", bits(frame(0x13, [0x5C]), flip={0}), None),
            (3, "R14", bits(frame(0x93, [0x5C]), flip={3}), missing),
            (4, "R15", bits(frame(0x13, [0x5C], check=0x10)), None),
            (4, "R15", bits(frame(0x93, [0x5C], check=0x01)), missing),
            (5, "R16", bits(frame(0x13, [0x5C])), missing),
            (2, "R13", bits(frame(0x13, [], length=0xC0, check=0x04), flip={0, 1, 2}), missing))):
        talk.send([1, 0x40 + k, 0])
        await talk.wrong(status, rule, sent, end)
    talk.send([1, 0x4F, 0])
    await talk.good(0x13, [0x5C])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def end_of_the_answer(dut):
    """R17: only DATA between S + 5 and S + 9.5 us counts. DATA that is low right before or right after this time is no missing
    end; DATA that was high at first and is low in it is one."""
    bench, pc, p, talk = await begin(dut)
    for seed, start, reply, status, end in (
            (0x51, 0x21, [0x0F], 0, [(0.7, None)]),                         # CHK ends with a 0, released at the last moment
            (0x52, 0x22, [0x1E], 0, [(0.3, 0), (4.9, None)]),
            (0x53, 0x23, [0x2D], 6, [(0.3, None), (4.9, 0), (9.6, None)]),
            (0x54, 0x24, [0x3C], 0, [(0.5, None), (10, 0), (170, None)])):  # a partner that is right, but busy
        talk.send([1, seed, 0])
        if status:
            await talk.wrong(status, "R17", bits(frame(0x80 | start, reply)), end)
        else:
            await talk.good(start, reply, end=end, rule="R17")
    talk.send([1, 0x55, 0])
    await talk.good(0x25, [0x4B])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def bad_commands(dut):
    """R22: a wrong first byte is taken alone; behind a right one a wrong FAULT, SEED or LEN, or two of them, do not stop the node
    from taking the whole command. Report 09 after its last byte, no change of the wires. A 03 that is left over would give one
    more 09."""
    bench, pc, p, talk = await begin(dut)
    for command in ([0x00], [0x03], [0x05], [0x0A], [0x11], [0x22], [0x41], [0x82], [0x80], [0xFF],
                    [1, 0x80, 0], [1, 0xFF, 2, 3, 3], [2, 1, 0x80, 1, 3], [2, 0, 0x11, 1, 3], [2, 4, 0x11, 0],
                    [2, 0x83, 0x11, 1, 3], [2, 0xFF, 0x11, 0], [1, 0x11, 65] + [3] * 65, [2, 3, 0x11, 255] + [3] * 255,
                    [2, 9, 0x91, 2, 3, 3], [2, 0, 0x11, 66] + [3] * 66):
        talk.send(command)
        await talk.bad()
    talk.send([1, 0x5E, 2, 0x01, 0x02])
    await talk.good(0x6D, [0x09])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def line_not_free(dut):
    """R23, R1: a complete command waits as long as DATA is low, without a report; then until DATA has been high for 50 us
    without a break; and in any case for 200 us after the last rise. R22: a bad command does not wait for the line."""
    bench, pc, p, talk = await begin(dut)
    p.drive(0)                                              # low at the end of the 200 us after power-up
    talk.send([7], [1, 0x71, 1, 0xF0])
    await talk.bad()
    await talk.nothing(400, "R23", "DATA is low")
    p.drive(None)
    await talk.good(0x31, [0x07], end=[(0.5, None), (10, 0)])
    talk.send([1, 0x72, 0], [1, 0x73, 0])
    await talk.nothing(1500, "R23", "DATA is low")          # more than 2^16 clocks of the chip after the 200 us
    p.drive(None)
    await talk.request()
    S = await p.answer(bits(frame(0xB2, [0x70])))
    await p.quiet(S + 170 * US)
    for _ in range(4):                                      # low for 5 us, high for 45 us, over and over
        p.drive(0)
        await p.quiet(now() + 5 * US)
        p.drive(None)
        await p.quiet(now() + 45 * US)
    p.drive(0)
    await p.quiet(now() + 5 * US)
    p.drive(None)
    await talk.report([0, 1, 0x70], S + 10 * US, S + 300 * US, "R12")
    await talk.good(0x33, [])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def early_commands(dut):
    """R24: ten commands of all kinds that the computer sends at once are carried out in order, each with its one report. R19, R20:
    faults 02 and 03 with more than one data byte."""
    bench, pc, p, talk = await begin(dut)
    talk.early = "R24 or "
    talk.send([1, 0x01, 3, 0x11, 0x22, 0x33], [3], [2, 1, 0x02, 1, 0x44], [1, 0x04, 0], [2, 3, 0x08, 2, 0xB0, 0x4C],
              [1, 0x90, 1, 3], [2, 2, 0x10, 3, 0x51, 0x00, 0xE2], [1, 0x20, 2, 0x55, 0x66], [0xFE], [1, 0x40, 1, 0x77])
    await talk.good(0x0A, [0xA1, 0xA2, 0xA3, 0xA4, 0xA5])
    await talk.bad()
    await talk.unanswered()
    await talk.good(0x0B, [])
    await talk.refused(ready=60)
    await talk.bad()
    await talk.unanswered()
    await talk.unanswered()
    await talk.bad()
    await talk.good(0x0C, [0xB1])
    await talk.finish(400)
    await end_node(bench, pc)


@cocotb.test()
async def slow_computer(dut):
    """Sections 9 and 10, R12, R24: the node waits for missing command bytes without limit and before the frame; no byte of a
    report is lost when the computer does not fetch it for a while, and the next command waits for it."""
    bench, pc, p, talk = await begin(dut)
    command = [1, 0x35, 4, 0xC4, 0x00, 0x7E, 0x99]
    talk.expect(command)
    for byte, us in zip(command, (250, 100, 100, 100, 100, 1400)):
        pc.out.append(byte)
        await talk.nothing(us, "R24", "bytes of the command are missing")
    pc.out.append(command[-1])
    talk.send([1, 0x36, 0])
    await talk.request()
    await talk.taken()                                      # the second command waits in the chip
    reply = [0x10 + k for k in range(12)]
    async with pc.lock:
        S = await p.answer(bits(frame(0xAB, reply)), ready=80)
        p.turn = "R24", "the report of the command before is not out yet"
        await p.quiet(S + 600 * US)
        fetched = now()
    await talk.report([0, 12, *reply], S + 10 * US, fetched + LINK, "R12")
    await talk.good(0x2C, [0x42])
    await talk.finish()
    await end_node(bench, pc)


@cocotb.test()
async def random_frames(dut):
    """R3 to R12 with random contents and times: 21 requests, 16 of them with a good answer, five that go wrong in one way each.
    The last one, a good one, has lengths from the middle of the range, the others are short."""
    bench, pc, p, talk = await begin(dut)
    rng = random.Random(0xCD)
    for k, kind in enumerate(rng.sample(["good"] * 16 + ["silent", "parity", "check", "fault", "ready to fault"], 21)):
        seed, data = rng.randrange(128), list(rng.randbytes(rng.choice((0, 1, 1, 2, 2, 3, 5))))
        start, reply = rng.randrange(128), list(rng.randbytes(rng.choice((0, 1, 1, 2, 2, 3, 5))))
        ready, delay = rng.randint(15, 60), lambda: rng.randint(300, 700)
        if k == 20:
            data, reply = list(rng.randbytes(17)), list(rng.randbytes(33))
        talk.send(([2, rng.randint(1, 3)] if "fault" in kind else [1]) + [seed, len(data), *data])
        if kind == "good":
            await talk.good(start, reply, ready, delay)
        elif kind == "parity":
            wrong = bits(frame(0x80 | start, reply), flip={rng.randrange(len(reply) + 3)})
            await talk.wrong(3, "R14", wrong, None, ready, delay)
        elif kind == "check":
            await talk.wrong(4, "R15", bits(frame(0x80 | start, reply, check=rng.randint(1, 255))), None, ready, delay)
        elif kind == "ready to fault":
            await talk.refused(ready)
        else:
            await talk.unanswered()
    await talk.finish()
    await end_node(bench, pc)
