# 상대 장치 모형과 노드 쪽을 칩 없이 tb_wires.v 위에서 맞붙이는 시험
"""First a stub in the place of the node, with the watcher of class Partner and with class Link; then the node model."""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import wires
from node_inv_fs import KINDS, MISTAKES, Node
from partner_inv_fs import CLK, ND, PD, SEL, Link, Partner, Referee, examples, frame, judge, whole_bytes


async def stub(side, delay, taken=None):
    """Answers every exchange with a frame without a payload and ones; ND changes delay ns after the rise of CLK. A stays
    1, unless there is a list taken: then the stub takes every new payload into it and acknowledges it."""
    async def select():
        a = 1
        while True:
            await side.line(SEL).value_change
            low = side.level(SEL) == 0
            pd = judge(len(came), whole_bytes(came))
            if not low and taken is not None and pd.kind == "good" and pd.p and pd.s != a:
                a = pd.s
                taken.append(pd.payload)
            bits[:], came[:] = [(byte >> k) & 1 for byte in frame(None, a, 0) for k in range(8)], []
            await Timer(125, "ns")
            side.drive(ND, 1 if low else None)

    bits, came = [], []
    cocotb.start_soon(select())
    while True:
        await side.line(CLK).value_change
        if side.level(CLK):
            await Timer(delay, "ns")
            side.drive(ND, bits.pop(0) if bits else 1)
        else:
            came.append(side.level(PD))


async def sides(dut):
    a, b = wires.start(dut)
    await Timer(1, "us")                # the simulator settles the wires at time 0
    return a, b


@cocotb.test()
async def stub_that_is_right(dut):
    a, b = await sides(dut)
    partner = Partner(a)
    cocotb.start_soon(stub(b, 125))
    for how in ({}, {"first": 4000, "hold": 400}, {"first": 10000, "hold": 2000}, {"skew": (5, -5, 5)}, {"skew": (-5, 5, -5)},
                {"bits": 0}, {"bits": 15}, {"bits": 17}, {"bits": 160}, {"pd_low": True}):
        await Timer(5, "us")
        got = await partner.exchange(frame(None, 1, 0), **how)
        n = how.get("bits", 16)
        assert len(got.bits) == n and whole_bytes(got.bits) == ([0xB2, 0xF6] + [0xFF] * 18)[:n // 8], (how, got)
        assert abs(got.end - got.start - (how.get("first", 5000) + 340 * n - 170 * (n > 0) + how.get("hold", 1000)) / 1000) < 0.006


@cocotb.test()
async def stub_with_nd_20_ns_late(dut):
    a, b = await sides(dut)
    partner = Partner(a, strict=False)
    cocotb.start_soon(stub(b, 145))
    await Timer(600, "us")
    await partner.exchange(frame(None, 1, 0))
    dut._log.info("the watcher says: %s", partner.faults)
    assert partner.faults and all(f.startswith("R2: ND changes 145.0 ns") for f in partner.faults), partner.faults


@cocotb.test()
async def stub_that_ignores_a_stuck_sel(dut):
    a, b = await sides(dut)
    partner = Partner(a, strict=False)
    cocotb.start_soon(stub(b, 125))
    await Timer(600, "us")
    await partner.exchange(frame(None, 1, 0), low=150_000)
    dut._log.info("the watcher says: %s", partner.faults[:2])
    assert partner.faults and all(f.startswith("R12: ") for f in partner.faults), partner.faults[:3]


def check_starts(link):
    """Compares the times of all exchanges with section 6; the numbers stand here again on purpose."""
    log = link.log
    assert 1000 <= round(log[0].start - link.start, 3) <= 2000 and not log[0].pd[0] & 4, log[0]
    for last, this in zip(log, log[1:]):
        rest, period = round(this.start - last.end, 3), round(this.start - last.start, 3)
        if len(last.bits) > 16:
            assert 600 <= rest <= 700, (last, this)
        else:
            assert rest >= 600 and (1990 <= period <= 2010 or period < 1990 and this.pd[0] & 4), (last, this)


async def until(link, done, limit):
    """Waits until done() is true, at most until the time limit (us after the start)."""
    while not done():
        assert get_sim_time("us") < link.start + limit, link.events
        await Timer(1, "us")


@cocotb.test()
async def payload_that_nobody_acknowledges(dut):
    a, b = await sides(dut)
    link = Link(Partner(a))
    cocotb.start_soon(stub(b, 125))
    link.send([0x3C])
    link.send([0x3D])
    await until(link, lambda: link.log and link.log[-1].pd[2:3] == [0x3D], 13000)
    check_starts(link)
    for e in link.log:
        dut._log.info("exchange %2d at %9.3f to %9.3f, PD %s, %s", e.n, e.start, e.end, bytes(e.pd).hex(" "), e.said)
    sent = [e for e in link.log if e.pd[0] & 4]
    assert [e.pd for e in sent] == [frame([0x3C], 1, 0)] * 4 + [frame([0x3D], 1, 0)]
    for last, this in zip(sent[:3], sent[1:4]):
        assert this.start - last.end > 900 and this.n == last.n + 2, "one exchange with P=0 in the 900 us, then again"
    assert [(round(t - sent[3].end, 3), what) for t, what in link.events] == [(900, "F1")], link.events
    assert sent[4].n == sent[3].n + 3, "one exchange in the 900 us, one that brings the new good header, then the next"


@cocotb.test()
async def payloads_that_are_taken(dut):
    a, b = await sides(dut)
    link, taken, all_of_them = Link(Partner(a), begin=1000, gap=600), [], [[0x3C], [1, 0xFF], list(range(16)), [0xFF] * 16]
    cocotb.start_soon(stub(b, 40, taken))
    for payload in all_of_them:
        link.send(payload)
    link.plan(skip=3, pd=lambda right: right[:-1] + [right[-1] ^ 1])            # the first sending of 01 FF
    await until(link, lambda: len([e for e in link.events if e[1] == "A1"]) == 4, 13000)
    check_starts(link)
    sent = [e for e in link.log if e.pd[0] & 4]
    assert taken == all_of_them and [e.pd[0] & 1 for e in sent] == [0, 1, 1, 0, 1], (taken, sent)
    assert sent[1].pd == [*sent[2].pd[:-1], sent[2].pd[-1] ^ 1] and sent[2].start - sent[1].end > 900
    assert [what for _, what in link.events] == ["A1"] * 4, link.events


@cocotb.test()
async def nobody_there(dut):
    a, _ = await sides(dut)
    partner = Partner(a, strict=False)
    link = Link(partner, begin=2000, idle=1990)
    link.send([0x3C])
    await Timer(8500, "us")
    check_starts(link)
    # the open wire reads as FF FF: P=1, so 19 bytes each, and a wrong header
    assert {(len(e.bits), *e.said, *e.pd) for e in link.log} == {(152, "E1", 0xB2, 0xF6)}, link.log
    assert [(round(t - link.start, 3), what) for t, what in link.events if what != "E1"] == [(5000, "E4")], link.events
    assert {f.split(":")[0] for f in partner.faults} == {"3.1", "3.5"}, partner.faults


# ---- the node model from here on
def reports(got):
    """The bytes that the computer got, as a list of reports."""
    out, k = [], 0
    while k < len(got):
        n = 2 + got[k + 1] if got[k] == 0xD1 else 1
        out.append(list(got[k:k + n]))
        k += n
    return out


@cocotb.test()
@cocotb.parametrize(kind=list(KINDS))
async def both_examples_of_the_text(dut, kind):
    a, b = await sides(dut)
    pc = wires.Computer()
    link = Link(Partner(a))
    Node(b, pc, **KINDS[kind])
    await examples(a, pc, link, Referee(link, pc))


@cocotb.test()
@cocotb.parametrize(kind=list(KINDS))
async def twelve_payloads_each_way(dut, kind):
    a, b = await sides(dut)
    rng, pc = random.Random(20261227), wires.Computer()
    link = Link(Partner(a), begin=1000, gap=600)
    Node(b, pc, **KINDS[kind])
    referee = Referee(link, pc)
    there, back = ([[rng.choice((0x00, 0xFF, rng.randrange(256))) for _ in range(rng.randint(1, 16))] for _ in range(12)]
                   for _ in range(2))
    for payload in there:
        link.send(payload)
    for payload in back:
        referee.command(payload)
    await until(link, lambda: len(link.got) == 12 and pc.got.count(0xA1) >= 12 and len(reports(pc.got)) >= 24, 45000)
    await referee.finish()
    check_starts(link)
    assert link.got == back, link.got
    assert [r[2:] for r in reports(pc.got) if r[0] == 0xD1] == there, pc.got
    assert sorted(r[0] for r in reports(pc.got)) == [0xA1] * 12 + [0xD1] * 12, pc.got
    assert sorted(what for _, what in link.events) == ["A1"] * 12 + ["D1"] * 12, link.events
    dut._log.info("%d exchanges, %.0f us", len(link.log), link.log[-1].end - link.start)


async def a_bit_of_everything(dut, strict=True, **node):
    """Leads the node through the situations in which the mistakes of SHOWN show; gives back the referee."""
    a, b = await sides(dut)
    pc = wires.Computer()
    link = Link(Partner(a), begin=1000, gap=600)
    referee = Referee(link, pc, strict=strict)
    Node(b, pc, **node)

    async def after(n):
        """Waits until exchange n has begun."""
        while link.count < n and not referee.fault:
            await Timer(1, "us")

    def garble(bits):                                   # the partner hears one bit of the payload wrong
        return bits[:20] + [1 - bits[20]] + bits[21:] if len(bits) > 24 else bits

    referee.command([0x80, 0x7F])                       # sum 255; exchange 2 carries it, exchange 3 acknowledges it
    await after(2)
    link.send([0x11, 0xFF])                             # goes out in exchange 3: the node reports A1 and D1
    link.plan(skip=1, nd=lambda bits: [1 - bits[0]] + bits[1:])     # the partner does not hear the acknowledgment
    await after(4)
    referee.command([1, 2, 3, 4, 5])
    for k in range(12):
        link.plan(skip=k, nd=garble)                    # no payload of the node is taken any more: four sendings
    while referee.node.done is None or referee.node.done[1] != "R18":
        if referee.fault or link.count > 40:
            break
        if not link.queue and not link.own:
            link.send([link.count])                     # with a payload to send the partner may start earlier
        await Timer(1, "us")
    if not referee.fault:
        await Timer(3, "ms")
        await referee.finish()
    for e in link.log:
        dut._log.info("exchange %2d at %9.3f: PD %s, ND %s, %s", e.n, e.start - link.start, bytes(e.pd[:7]).hex(" "),
                      bytes(whole_bytes(e.bits)[:9]).hex(" "), e.said)
    dut._log.info("the computer got %s", [bytes(r).hex(" ") for r in reports(pc.got)])
    return referee


@cocotb.test()
@cocotb.parametrize(kind=list(KINDS))
async def right_node_does_a_bit_of_everything(dut, kind):
    referee = await a_bit_of_everything(dut, **KINDS[kind])
    assert 0xF1 in referee.pc.got and referee.node.done == ([1, 2, 3, 4, 5], "R18"), referee.pc.got


SHOWN = ("sum modulo 256", "S always 0", "does not wait", "fifth sending", "reports it again", "0xA1 last")


@cocotb.test()
@cocotb.parametrize(mistake=SHOWN)
async def wrong_node_is_noticed(dut, mistake):
    want = MISTAKES[mistake][0]
    referee = await a_bit_of_everything(dut, strict=False, wrong={mistake})
    dut._log.info("mistake %r: %s", mistake, referee.fault)
    assert referee.fault and referee.fault.startswith(want + ":"), (mistake, want, referee.fault)
