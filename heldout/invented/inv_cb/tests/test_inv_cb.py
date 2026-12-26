# 지어낸 규약 Longburst 의 칩 시험: 본문(spec.md)의 문장 R1 ~ R22 와 예 1 을 상대 장치 모형으로 확인 (시험 셋, 합계 900 ms 이하)
"""The tests of the bus "Longburst" on the chip.

Wires, in the order in which the text names them:
  REQ = P0   the partner sends its requests, the node only reads it
  ANS = P1   the node sends its answers, the partner only reads it

Every request, answer and report is checked by partner_inv_cb.py, with its times. Except in example 1 the contents of the
frames are random, from the fixed seed below; any count may stand in T of a request, because the node reports it without a
check. Where the text allows a range, the tests accept all of it.

The simulated time is limited to 900 ms for all tests and to 400 ms for the longest one. So the commands go into the times in
which the partner has to wait, after power on and after a wrong request; the bursts of long requests and of most wrong ones are
short and close together; and T and the data of long requests have few ones, which last longer than zeros. What only the
self-talk checks is listed in questions.md."""
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge

from node import end_node, start_node
from partner_inv_cb import ANSWER_1, EXAMPLE_1, Partner, bursts, check, frame, table

SEED = 20261226
SHORT = 10, 22                            # the shortest bits that a receiver accepts
# Section 1: a good request may have 110 us from the last falling edge of a burst to the first one of the next, and 40 us from one
# falling edge to the next inside a burst, although no correct sender does it.
CLOSE = dict(period=27.5, low=13.4, gap=96.6)
WIDE = dict(period=40, low=14)


def rand(n, r):
    return [r.randrange(256) for _ in range(n)]


def bit(r):
    return 1 << r.randrange(8)


def few(r, bits=16):
    """A time count, or a byte, with one or two ones."""
    return 1 << r.randrange(bits) | 1 << r.randrange(bits)


def sparse(n, r):
    """n data bytes with a one in every fifth of them."""
    return [0 if i % 5 else bit(r) for i in range(n)]


async def fall_after_reset(dut):
    await RisingEdge(dut.rst_n)
    await FallingEdge(dut.p1)


async def begin(dut, number):
    bench, pc = await start_node(dut)
    return bench, pc, Partner(bench, pc), random.Random(SEED + number)


@cocotb.test()
async def example_1(dut):
    """Example 1 byte by byte (R1 to R4, R12 to R15). Then the longest bursts (R5) in a request that finds the answer used up
    (R17, R18), and wrong bursts (R6)."""
    early = cocotb.start_soon(fall_after_reset(dut))
    bench, pc, p, r = await begin(dut, 1)
    assert not early.done(), "R1: ANS falls between the reset and the start of the node"
    early.cancel()
    request, row = table(EXAMPLE_1)
    assert frame(0x80, 0xFFFF, [1, 2]) == request and bursts(request) == row, "the partner is wrong"
    await p.command([0x46, 3])
    await p.command([0x46, 0])                              # disarms
    await p.command([0x41, 0x02, 0xA5, 0x3C])
    await p.request(0x80, [1, 2])
    answer, row = table(ANSWER_1)
    sent = [b[2] for b in p.got]
    assert sent == row, f"R14: the answer of example 1 has the bursts {sent} instead of {row}"
    want = [0x66, 3, 0x66, 0, 0x61, 2, 0x52, 0x80, 0xFF, 0xFF, 2, 1, 2, 0x53, 0, 0, 1]
    assert pc.got == want, f"the reports of example 1 are {pc.got}"
    # The longest bits from the slowest sender, and once 950 us from one falling edge to the next (error 2 is 1.0 ms).
    await p.request(0, [], t=few(r), periods=(14, 26, 50), period=28.1, low=14.4, gap=[370] * 19 + [935.6], noise=True, rule="R5",
                    note="with 14, 26 and 50 periods")
    await p.command([0x41, 0])                              # a node that takes one of the next requests for good has an answer
    # With a gap of 930 us the second burst comes before 1.0 ms of quiet are over, so it still belongs to the wrong request.
    for row, gap, note, x in (([15, 48], 930, "", 0x40), ([12, 45], 350, "", 0x42),
                              ([256 + 12], 350, "a burst of 268 periods", 0x45)):
        await p.wrong(row, 1, "R6", note=note, gap=gap)
        await p.command([x])
    await p.wrong([1], 1, "section 7", note="REQ stays low", stays_low=1600)
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def longest_request(dut):
    """R9 with 64 and 3 bytes, R10, R11, R16, R22; fault 2 (R19), then the same data for a computer that does not read (R13,
    R20); commands before, in and after the longest request (R21)."""
    bench, pc, p, r = await begin(dut, 2)
    await p.command([0x46, 3])
    await p.wrong([48], 4, "R9", note="an end mark alone", **WIDE)
    await p.command([0x41, 60, *rand(60, r)])
    await p.command([0x41, 61] + [0x41, 0x46, 0x00] * 20 + [0x01])      # refused, and the answer before it is gone
    await p.part([0x46])                                    # the request comes in the middle of this command

    def commands():
        p.queue([0x46, 2], sent=1)                          # replaces fault 3
        p.queue([0x41, 1, few(r, 8)])
    await p.request(0, sparse(60, r), t=few(r), periods=(*SHORT, 46), during=commands, rule="R5, R9",
                    note="of 64 bytes, with 10, 22 and 46 periods", **CLOSE)
    # These wrong requests leave the loaded answer, the armed fault and T = FFFF as they are.
    sent = [0x80, bit(r)]
    sent.append(check(sent) ^ bit(r))
    await p.wrong(bursts(sent, *SHORT, 46), 4, "R9", note="a request of 3 bytes", **CLOSE)
    await p.command([0x46, 4], pause=1500)                  # a slow computer; refused, fault 2 stays armed
    sent = frame(0x81, few(r), [])
    sent[-1] ^= bit(r)
    await p.wrong(bursts(sent, *SHORT, 46), 5, "R10", note="a request with C = 81 and a wrong K", **CLOSE)
    await p.wrong(bursts(frame(0x01, few(r), []), *SHORT, 46), 6, "R11", note="a request with C = 01 and a right K", **CLOSE)
    await p.request(0, [], t=few(r), periods=((11, 13), (23, 25), 47), rule="R5", note="with 11, 13, 23, 25 and 47 periods",
                    period=27.5, low=14.4, gap=95.6)        # fault 2, T = FFFF
    await p.request(0x80, [], t=few(r), periods=(*SHORT, 48), slow=True, note="while the computer does not read", **CLOSE)
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def too_long_request(dut):
    """The first request 10 ms after power on. Requests in the middle of a load (R21), a reference event without an answer,
    and fault 1. Then the rest of R6, R7, R8 and R9 with 65 bytes: such requests leave the loaded answer, the armed fault and
    the time count as they are, which fault 3 shows at the end (R19)."""
    bench, pc, p, r = await begin(dut, 3)
    await p.wrong([21], 1, "R6", note="10 ms after power on")
    load = [0x41, 255, *rand(255, r)]                       # refused
    await p.part(load[:128])
    await p.wrong([9], 1, "R6", note="a request in the middle of a load", during=lambda: p.queue(load, sent=128))
    await p.wrong([51], 1, "R6")
    await p.command([0x41, 1, *rand(1, r)])
    await p.command([0x46, 1])
    await p.part([0x41])                                    # removes this answer, so the request gets none, and fault 1 stays armed
    await p.request(0x80, [], t=few(r), periods=(*SHORT, 46), during=lambda: p.queue([0x41, 1, few(r, 8)], sent=1),
                    note="in the middle of a load", **CLOSE)
    await p.request(0, [], t=few(r), periods=(12, 24, 49), noise=True, during=lambda: p.queue([0x46, 3]), rule="R5",
                    note="with an end mark of 49", **CLOSE)  # fault 1; REQ is not quiet during the answer
    # Three of these have C = 80. The first one needs no end mark: its 513th bit is one too many already.
    await p.wrong(bursts(frame(0x80, few(r), sparse(61, r)), *SHORT, None), 4, "R9", note="65 bytes without end mark", **CLOSE)
    for x in (0x00, 0x47, 0x61, 0xFF):
        await p.command([x])
    await p.wrong([27], 1, "R6")
    await p.command([0x46, 0xFF])                           # refused, fault 3 stays armed
    await p.wrong(bursts(frame(0x80, few(r), []), *SHORT, None), 2, "R7", note="a request without end mark", **CLOSE)
    sent = frame(0x80, few(r), [])
    sent[-1] ^= bit(r)
    await p.command([0x3F])
    await p.wrong(bursts(sent, *SHORT, None) + [10, 46], 3, "R8", note="an end mark after 33 bits", **CLOSE)
    await p.request(0, [], t=few(r), note="after wrong requests", **CLOSE)      # fault 3
    await p.finish()
    await end_node(bench, pc)
