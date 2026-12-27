# inv_fs 칩 시험: 상대 장치 모형이 칩(노드)과 이야기하고, 선 감시와 심판이 본문의 모든 문장을 판정
"""The tests of the chip as the node of inv_fs (spec.md). The pins in the order in which section 2 names the wires:
P0 = SEL, P1 = CLK, P2 = PD (all three driven by the test), P3 = ND (driven by the chip).

In every test class Partner watches all drivers and every change of ND (sections 2 and 3, R1, R2, R12), and class Referee
judges every frame and every report of the node, with their times, after each exchange. A test only chooses what happens.
What each of them adds:

examples_of_the_text  both examples bit by bit; R1 to R6, R8, R13, R14, R16
payloads_both_ways    R9 and R21; 1, 2 and 16 bytes; the ends of the times of section 3; P=0 with S=1 and with bits behind it
wrong_headers         R10 with bit 3, PD stuck low, 15 bits, a wrong check; R13 and R14 right behind a wrong header; R15; R16
                      beside the repeated payload; R17
wrong_payloads        R11 with one byte left, a wrong check, 160 and 41 bits, the last with S equal to A; R22 with four
                      commands at once
missing_end           R12 after two whole payloads; R13 right behind a missing end; R13 and R17 at 600 and 1000 us
given_up              R18, also with a missing end as one of the four; R19; R14 after a failure; R15 at 899 us, also after a
                      missing end; R20 after the header of a wrong payload; R10 with bits 4 to 7 and two wrong checks
partner_missing       R20 from the start and while SEL is low; R19 after the start; R12 in three places; R10 with 0 and 8 bits
slow_computer         R22 with a late computer; R7, and R5 after it; R13 with a pause inside a command; R11 with no byte left

All 22 numbered statements are tested. These parts are not. Each of them takes 4 ms or more of simulated time, or the only
place of a check that is there now:
R13, R20  a new payload after 0xE4: it does not have to wait for a good header
R14, R19  the payload after a failure if the partner has taken the failed one, so that S has to be the other one
R16       an acknowledgment after the fourth sending; given_up only shows that the node waits until 899 us after it
R18       after the fourth sending: SEL stuck low while the 900 us run out; an exchange that has begun when they are over,
          whose header is too late to acknowledge; a good header long before that, which does not end them
R20       a second 0xE4, after a good header in between or 5 ms after the first one without any
Every length of a payload from 1 to 16 occurs, but not in both directions: 8, 11 and 14 bytes only from the node, 4, 7, 9 and
15 only from the partner.
"""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from node import end_node, start_node
from partner_inv_fs import Link, Partner, Referee, examples, frame, header_check, until


async def rest(dut):
    """At the start all wires are at rest (section 1), so they have to be there before the program runs. The node drives none
    of them before the first exchange (section 2). Class Partner looks at that only when start_node() has come back."""
    await Timer(1, "us")                                # start_node() has let go of them by now
    dut.ext_oe.value, dut.ext_out.value = 0b0111, 0b0101
    while True:
        assert "1" not in str(dut.uio_oe.value)[-4:], "section 2: the node drives a wire before the first exchange"
        await dut.uio_oe.value_change


async def begin(dut, first=1000):
    """Starts the node; the partner begins its first exchange first us after that."""
    first_look = cocotb.start_soon(rest(dut))
    bench, pc = await start_node(dut)                   # comes back 50 us after the start of the program
    link = Link(Partner(bench), start=get_sim_time("us") - 50, begin=first, gap=600)
    first_look.cancel()
    return bench, pc, link, Referee(link, pc)


async def play(bench, pc, link, referee, exchanges):
    """Waits for the end of so many exchanges, then for the last reports, and ends the test. The partner goes on whatever
    the node does, so this takes a bounded time; the first fault that the watcher or the referee finds ends it earlier."""
    while len(link.log) < exchanges:
        await Timer(1, "us")
    await referee.finish()
    for e in link.log:
        link.partner.side.dut._log.info("%2d at %8.2f us: PD %s | ND %s", e.n, e.start - link.start,
                                        bytes(e.pd).hex(" "), "".join(map(str, e.bits)))
    await end_node(bench, pc)


def content(rng, *lengths):
    """Payloads with random bytes, one of each length."""
    return [[rng.randrange(256) for _ in range(n)] for n in lengths]


def instead(payload, s):
    """For Link.plan: a frame with this payload and S in the place of one without; A stays right."""
    return lambda right: frame(payload, (right[0] >> 1) & 1, s)


LONG = dict(bits=256, first=10000, hold=2000)          # SEL is low for 98.87 us, and this is no missing end
EMPTY = frame([1], 1, 0)[:2]                            # B6 C1: a good header with P=1, A=1 and S=0, and no payload


def wrong(flags, check=0):
    """For Link.plan: the right frame with these bits of its flags wrong; the check belongs to the wrong flags, except for
    the bits in check. The bits 02 are A: without the other fault such a header acknowledges what the right one does not."""
    return lambda right: [right[0] ^ flags, header_check(right[0] ^ flags) ^ check, *right[2:]]


@cocotb.test()
async def examples_of_the_text(dut):
    bench, pc, link, referee = await begin(dut, first=1500)
    link.gap = 650
    await examples(bench, pc, link, referee)
    await end_node(bench, pc)


@cocotb.test()
async def payloads_both_ways(dut):
    """Both sides send at the same time, twice, at the ends of the times that section 3 leaves free. Sums 255 and 510 in both
    directions, 1, 2 and 16 bytes, FF at the end. With P=0 comes what has to be ignored: 13 bits behind the header of
    exchange 1, and S=1 in exchange 3, which acknowledges."""
    bench, pc, link, referee = await begin(dut)
    link.plan(0, pd=lambda right: right + [0x00, 0x55], bits=29, first=4000, hold=400)
    link.plan(1, first=10000, hold=2000, skew=(5, -5, 5))
    link.plan(2, pd=wrong(0x01), period=340 * 0.998, skew=(-4, 4, -4))
    link.plan(3, period=340 * 1.002, first=4000, hold=400)
    for payload in ([0x11] * 15 + [0xFF], [0xFF]):
        link.send(payload)
    for payload in ([*range(1, 16), 0x87], [0xFF, 0xFF]):
        referee.command(payload)
    await play(bench, pc, link, referee, 4)


@cocotb.test()
async def wrong_headers(dut):
    """Wrong headers in the exchanges 1, 3, 4 and 6; a good one follows PD stuck low, 15 bits and the wrong check. In 3 and 4 a
    payload of the node is under way that both would acknowledge if they counted. The partner takes it in 3, the
    acknowledgment is lost in 4 and comes in 5, which carries the payload again. The last byte of the second command comes
    when exchange 6 has begun. So exchange 7 has to carry its payload, with the opposite of the A in 5, not of that in 6."""
    bench, pc, link, referee = await begin(dut)
    rng = random.Random(3)
    first, *others = content(rng, 3, 15, 4)
    link.send(first)
    for payload, keep in zip(content(rng, 5, 14), (0, 1)):
        referee.command(payload, keep)
    link.plan(0, pd_low=True)                                       # 00 00, the check is right
    link.plan(2, pd=wrong(0x0A))                                    # bit 3 of the flags is wrong, the check is right
    link.plan(3, bits=15)                                           # the last bit is missing
    link.plan(5, pd=wrong(0x02, 0x80), first=4000)                  # the last bit of the check is wrong
    link.plan(6, gap=650)                                           # 600 us or more after the last byte of the command
    while link.count < 4:
        await Timer(1, "us")
    for payload in others:                                          # they go out in the exchanges 5 and 7
        link.send(payload)
    while link.count < 6:
        await Timer(1, "us")
    referee.go_on()
    await play(bench, pc, link, referee, 7)


@cocotb.test()
async def wrong_payloads(dut):
    """Every kind of wrong payload, a right one after each. S is new in the first three and equal to the A of the node in the
    last. From the second on the header acknowledges a payload of the node: 0xA1, then 0xE2."""
    bench, pc, link, referee = await begin(dut)
    rng = random.Random(4)
    for payload in content(rng, 6, 9, 12, 7):
        link.send(payload)
    for payload in content(rng, 8, 10, 11, 13):
        referee.command(payload)
    check, long, odd = content(rng, 4, 16, 2)
    link.plan(0, pd=lambda right: EMPTY + [0x00])                   # one byte stays: the check of an empty payload
    link.plan(2, pd=lambda right: [a ^ b for a, b in zip(instead(check, 1)(right), [0, 0, 0, 0, 0, 0, 1])])
    link.plan(4, pd=instead(long, 0), bits=160)                     # only the number of bits is wrong
    link.plan(6, pd=instead(odd, 0), bits=41)                       # the same
    await play(bench, pc, link, referee, 8)


@cocotb.test()
async def missing_end(dut):
    """SEL is low for 98.9 us in the first exchange, which is an end like any other. The second one has a missing end and no
    payload. The last byte of the command comes so that the third is the first one that starts 600 us or more after it, with
    12 to 40 us to spare: it has to carry the payload, the missing end changes nothing. There both payloads have gone over
    the wires when SEL stays low for 500 us: neither counts, and the 900 us of both sides begin 100 us after the fall. The
    fourth starts 1000 us after that moment, so both payloads have to be in it."""
    bench, pc, link, referee = await begin(dut)
    there, back = content(random.Random(5), 5, 12)
    referee.command(back, keep=1)
    link.plan(0, **LONG)
    link.plan(1, low=111_000)
    link.plan(2, low=500_100)
    await until(round((link.start + 1766) * 1e6))                   # exchange 2 has begun, exchange 3 starts at 2409.9
    link.send(there)
    referee.go_on()
    await play(bench, pc, link, referee, 4)


@cocotb.test()
async def given_up(dut):
    """Four sendings that nobody acknowledges, in the exchanges 2, 4, 6 and 8. The payload of exchange 1 is wrong, but its header
    is the last one that counts before 0xE4; a node that counts the 5 ms from the fall of SEL would be 99 us early. No header
    in 2 to 8 counts, and each has an A that would acknowledge; in 4 only the end is missing. Exchange 3 starts 899 us after
    the first sending, exchange 5 899 us after the second, whose 900 us begin 100 us after the fall. Exchange 9 ends 899 us
    after the fourth, with a good header: a node that has given up by then would take it for the new one that the next
    command has to wait for, and send that in exchange 10 and not in 11. In 10 the header counts, with P=1 and nothing behind
    it."""
    bench, pc, link, referee = await begin(dut)
    rng = random.Random(6)
    for payload in content(rng, 3, 13):
        link.send(payload)
    for payload in content(rng, 16, 1):
        referee.command(payload)
    plans = (dict(LONG, pd=lambda right: EMPTY), dict(gap=600, bits=16, pd=wrong(0x22)), dict(gap=899, pd=wrong(0x12)),
             dict(gap=600, low=399_000, pd=wrong(0x02)), dict(gap=600, pd=wrong(0x42)),
             dict(gap=600, bits=48, pd=wrong(0x82)), dict(gap=600, pd=wrong(0x02, header_check(0x02))),
             dict(gap=600, bits=16, pd=wrong(0x02, 0x01)), dict(gap=887.7),
             dict(gap=600, pd=lambda right: EMPTY), dict(gap=600))
    for k, plan in enumerate(plans):
        link.plan(k, **plan)
    await play(bench, pc, link, referee, 11)


@cocotb.test()
async def partner_missing(dut):
    """No good header for 5 ms from the start: 8 bits; PD stuck high; SEL stuck low after a whole right frame with a payload,
    then without any CLK; no bit at all; SEL stuck low behind 00 00 and 5 more bits, until the last moment for 0xE4 is over.
    The command of the node has to wait all the time. Exchange 7 is right: a node that has kept the 5 bits misreads it."""
    bench, pc, link, referee = await begin(dut)
    there, back = content(random.Random(7), 10, 2)
    link.send(there)
    referee.command(back)
    plans = (dict(bits=8), dict(gap=600, pd=lambda right: [0xFF, 0xFF]), dict(gap=600, low=111_000),
             dict(gap=600, bits=0, low=111_000), dict(gap=600, bits=0),
             dict(gap=600, bits=21, pd_low=True, low=1_215_000))
    for k, plan in enumerate(plans):
        link.plan(k, **plan)
    await play(bench, pc, link, referee, 7)


@cocotb.test()
async def slow_computer(dut):
    """The last byte of the command comes when exchange 2 has begun, so the payload has to wait for exchange 3. Right after
    that byte the computer goes away for 400 us, and the longest report has to wait for it. The next exchange starts so much
    later, 1000 us after the last one, so the partner sends its payload again. Exchange 4 shows the A of the node after that.
    In exchange 1 no byte stays of a payload when the 0xFF are dropped."""
    bench, pc, link, referee = await begin(dut)
    there, back = content(random.Random(8), 16, 6)
    link.send(there)
    referee.command(back, keep=1)
    link.plan(0, pd=lambda right: EMPTY + [0xFF, 0xFF])
    link.plan(1, first=4000)
    while link.count < 2:
        await Timer(1, "us")
    referee.go_on()
    while pc.out and link.count < 3:
        await Timer(1, "us")
    await referee.hold(400)
    await play(bench, pc, link, referee, 4)
