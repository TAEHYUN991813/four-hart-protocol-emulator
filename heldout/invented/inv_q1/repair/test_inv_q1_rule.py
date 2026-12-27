# FourDrop 노드의 규칙 하나(요청 뒤와 재전송 앞에 늦게 놓이는 A)를 본문대로 끝 시각까지 확인하는 시험 두 개
"""The rule that the program of the round breaks (spec.md, section 4, the third wire fault):

    "the node cannot begin its reply in time because a wire is low. A low on A after the request is no fault if all five
    wires are high again early enough for the reply to begin 150 us or more after that and at most 600 us after t0 of the
    request."

So A may be low up to 450 us after t0 of the request. For a reply that is sent again, "in time" is 2.8 to 3.3 ms after t0 of the
last frame (section 5, Resend), so there A may be low up to 3150 us. Each test goes to both sides of this moment: a little
before it the node has to reply in time and must not report a fault, a little after it the node has to report the fault. The
0.1 us to the moment itself are for the flip-flops at the pins and the steps of 0.04 us in which a program runs."""
import cocotb
from partner_inv_q1 import now
from test_inv_q1 import A, end, start


async def a_low(p, lo, hi):
    """A is low from lo to hi us after t0 of the last frame, and the node pulls nothing in this time. Returns when A is high."""
    since = p.t0
    await p.silent(since + lo, "section 5: it is too early for the reply")
    p.side.drive(A, 0)
    await p.silent(since + hi, "section 4: while A is low the node cannot begin its reply")
    p.side.drive(A, None)
    return now()


async def in_time(p, s, up, latest):
    """A is high again `up` us after t0. The reply begins 150 us or more after that, at most `latest` us after t0."""
    why = f"section 4: A is high again {up} us after t0, early enough for a reply"
    await p.reply(s, lo=up + 150, hi=latest, why=why)
    p.no_report(why)


async def too_late(p, s, high, seen, up):
    """A is high again too late: a fault. Its report, and the reply 2.8 to 3.3 ms after the moment when A was high."""
    p.why = f"section 4: A is high again {up} us after t0, too late for a reply"
    p.seen, p.t0 = seen, high
    await p.fault(f"A is high again {up} us after t0, too late for a reply")
    await p.reply(s, lo=2800, hi=3300, why="R16 (after a fault, from the moment when all wires are high)")


@cocotb.test()
async def test_a_released_late_before_the_reply(dut):
    """A is low from 120 us after t0 of the request up to 446, 449.9 and 450.1 us after it."""
    bench, pc, p = await start(dut)
    s = 0
    for up in (446, 449.9):
        t0 = await p.request(s, [0x11, s])
        await a_low(p, 120, up)
        await p.asked([0x11, s], t0)
        await in_time(p, s, up, 600)
        await p.acknowledge(s)
        await p.report([0x82, 1], p.t0, 90, 500, "R18")
        s ^= 1
    t0 = await p.request(s, [0x12])
    high = await a_low(p, 120, 450.1)
    await p.asked([0x12], t0)
    await too_late(p, s, high, (t0 + 120, t0 + 600), 450.1)
    await p.acknowledge(s)
    await p.report([0x82, 1], p.t0, 90, 500, "R18 (the reply that could not begin does not count)")
    await end(bench, pc, p)


@cocotb.test()
async def test_a_released_late_before_a_resend(dut):
    """No acknowledge comes. A is low from 2700 us after t0 of the reply up to 3149.9 us, and after the next up to 3150.1 us."""
    bench, pc, p = await start(dut)
    t0 = await p.request(1, [0x21])
    await p.reply(1)
    await p.asked([0x21], t0, p.first)
    await a_low(p, 2700, 3149.9)
    await in_time(p, 1, 3149.9, 3300)
    t0 = p.t0
    high = await a_low(p, 2700, 3150.1)
    await too_late(p, 1, high, (t0 + 2700, t0 + 3300), 3150.1)
    await p.acknowledge(1)
    await p.report([0x82, 3], p.t0, 90, 500, "R18 (the reply that could not begin does not count)")
    await end(bench, pc, p)
