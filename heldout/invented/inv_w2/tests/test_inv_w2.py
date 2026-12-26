# Slowtail 노드 칩 시험: spec.md 의 R1 ~ R22, 두 예제, 허용 범위의 양 끝, 틀린 프레임, 느린 컴퓨터, 무작위 프레임
"""Pins, in the order in which the text names the wires:

    P0 = P2N   partner to node, driven by the test
    P1 = N2P   node to partner, driven by the chip

Every answer in every test is held against R1, R2, R4, R5, R6 and R7, and every report against its order and its times, by
partner_inv_w2.py. The partner keeps the pauses of section 5: 10 ms before the first request, 5 ms between requests. They are
nearly all of the simulated time of about 295 ms (questions.md, 1)."""
import random

import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from node import end_node, start_node
from partner_inv_w2 import Partner, bits_of, check, framed, text

P2N, N2P = 0, 1


async def lows(dut, seen):
    """Notes the times (us) at which N2P is low, from the reset on."""
    line = getattr(dut, f"p{N2P}")
    await RisingEdge(dut.rst_n)
    while True:
        if str(line.value) == "0":
            seen.append(get_sim_time("us"))
        await line.value_change


@cocotb.test()
async def test_examples(dut):
    """Both examples of section 9 byte by byte: R5 (return), R7, R8, R10, R11, R12."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    x = bytes.fromhex

    await p.desk.load(x("5A C3"))
    answer = await p.request(0x01, x("10 20 30"), held=x("5A C3"))
    assert answer == x("81 FF FF 5A C3 6F"), f"R7, R8, R10, example 1: the answer is {text(answer)}"
    assert len(p.heard) == 82, f"R5, R6, example 1: N2P has {len(p.heard)} changes, wanted 82"
    assert bytes(pc.got) == x("81 02 90 01 FF FF FF FF 01 03 10 20 30"), f"R20, example 1: the computer got {text(pc.got)}"

    await p.desk.load(b"")
    answer = await p.request(0x00, x("A7"), held=b"", start=p.zero + 12_340_000)
    # The node's count may be one step off (section 4), and then its check is another one.
    counts = {framed(x("81 7A 00")): 0x7A, x("81 7B 00 77"): 0x7B, framed(x("81 7C 00")): 0x7C}
    assert answer in counts, f"R7, R8, R11, example 2: the answer is {text(answer)}"
    want = x("81 00 90 00 7B 00") + bytes([counts[answer]]) + x("00 01 01 A7")
    assert bytes(pc.got[13:]) == want, f"R20, example 2: the computer got {text(pc.got[13:])}, wanted {text(want)}"
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_loads_and_wrong_commands(dut):
    """R1 from the reset on; every load length 0 to 24; R21 and the other wrong commands; R8 and R20 with 24 bytes each way;
    R10 without any request of kind 0x01."""
    seen = []
    watch = cocotb.start_soon(lows(dut, seen))
    bench, pc = await start_node(dut)
    watch.cancel()
    assert not seen, f"R1: N2P is low at {seen[0]:.2f} us, before any request"
    assert bench.other(N2P) == 1, "R1, section 1: the node does not drive N2P high 50 us after its start"
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(2)

    # An early computer: it sends all commands at once. Every load takes the place of the one before it.
    loads = [rng.randbytes(n) for n in range(25)]
    await p.desk.commands([([0x01, len(d), *d], [0x81, len(d)], "R8") for d in loads])
    # Each byte after a wrong command is a new command, and the 24 bytes stay held.
    await p.desk.commands([([0x01, n], [0xE1, n], "R21") for n in (25, 26, 32, 64, 128, 0x99, 255)]
                          + [([b], [0xE0, b], "section 7") for b in (0x00, 0x02, 0x03, 0x05, 0x09, 0x11, 0x21, 0x41, 0x81, 0xFF)]
                          + [([0x01, 25], [0xE1, 25], "R21")])
    await p.request(0x00, rng.randbytes(24), held=loads[24], data_rule="R21 or R8")
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_counts_and_shifted_changes(dut):
    """R3 with every change at an end of its 60 ns, all four combinations; R10, R11, R12;
    R9 at the node's start and after the loaded data is used."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(3)
    # The long requests last 3.5 steps, the short ones less than one: so a count from or to the wrong end of one shows.
    await p.request(0x01, rng.randbytes(24), held=None, shape="late")
    await p.desk.load(one := rng.randbytes(1))
    await p.request(0x00, b"", held=one, shape="early")
    await p.desk.load(many := rng.randbytes(23))
    # The partner loses this answer and keeps its zero point: from here on the two counts are not the same.
    await p.request(0x01, b"", held=many, shape="wide", lose=True)
    # Between a border change 60 ns late and a middle change 60 ns early there are 280 ns, after the header 680 ns.
    await p.request(0x00, rng.randbytes(23), held=None, shape="narrow")
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_wrong_check_and_kind(dut):
    """R13, R19 and another wrong kind, 0x03 before 0x04; then R14 and R15."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(4)
    await p.desk.load(held := rng.randbytes(5))
    good = framed([0x01, *rng.randbytes(6)])
    await p.wrong(bits_of(good[:-1] + bytes([good[-1] ^ 0x10])), 0x03, "R13: a request of kind 01, one bit of its check is wrong")
    # Kind 81 is one of the answers'.
    for kind in (0x02, 0x81):
        await p.wrong(bits_of(framed([kind, *rng.randbytes(5)])), 0x04,
                      f"R19, section 6: a request of kind {kind:02X} with a right check")
    good = framed([0xFF, *rng.randbytes(4)])
    await p.wrong(bits_of(good[:-1] + bytes([good[-1] ^ 0x01])), 0x03,
                  "section 6: a request of kind FF with a wrong check, 0x03 comes before 0x04")
    await p.request(0x00, rng.randbytes(2), held=held)
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_wrong_length_and_low_end(dut):
    """Fewer than 32 data bits, R18 (the other remainders are in test_random), R16, and each fault that comes after another one
    in the order 0x05, 0x01, 0x03, 0x04; R14 and R15 without a zero point and with one; R22; R11 at the step from 255 to 256."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(5)
    await p.desk.load(one := rng.randbytes(3))
    await p.wrong([], 0x01, "section 6: a start bit without data")
    await p.wrong(bits_of(framed([0x01, *rng.randbytes(1)])), 0x01, "section 6: 24 data bits, the third byte is a right check")
    whole = bits_of(framed([0x01, *rng.randbytes(2)]))
    await p.wrong(whole[:31], 0x01, "R18: 31 data bits, a good request without its last bit")
    # The check is wrong and ends in 0. So the 33rd bit is a single rise, 1600 ns after a middle change and not 800.
    await p.wrong(bits_of([0x02, 0x55, 0x00, 0x00]) + [1], 0x01,
                  "R18: 33 data bits, a kind and a check that are wrong, 0x01 comes before 0x03 and 0x04")
    await p.wrong(whole + [1, 1, 0], 0x05, "R16: 35 data bits and a low end, 0x05 comes before 0x01", back=False, low=400_000)

    two = rng.randbytes(5)
    await p.request(0x01, rng.randbytes(1), held=one, during=(20_000, [0x01, len(two), *two]))
    await p.held_back([0x81, len(two)], "R22: a load sent during a request")

    await p.wrong([], 0x05, "R16: a start bit after which the wire stays low, 0x05 comes before 0x01", back=False, low=100_000)
    await p.wrong(bits_of([0x02, 0x00, 0x00, 0x00]), 0x05, "R16: a kind and a check that are wrong, 0x05 comes before 0x03 and 0x04",
                  back=False, low=100_000)
    while check(low := bytes([0x01, *rng.randbytes(5)])) > 0x7F:
        pass
    await p.wrong(bits_of(framed(low)), 0x05, "R16: a good request of kind 01 without its return", back=False, low=100_000)
    await p.wrong(whole[:13], 0x01, "section 6: 13 data bits, the frame ends inside the header")
    # 256 steps after the zero point to the nanosecond, if the node's reports leave the time for it: both bytes of the count change.
    await p.request(0x00, rng.randbytes(5), held=two, start=max(p.earliest(), p.zero + 25_600_000))
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_too_long(dut):
    """R17, the 225th data bit alone, 0x02 as the only report although the wire stays low, a report before the end of the frame,
    a command during a bad frame and one during a request (R22); R14 and R15 without a zero point and with one."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(6)
    await p.desk.load(one := rng.randbytes(7))
    longest = framed([0x01, *rng.randbytes(26)])
    await p.wrong(bits_of(longest) + [0], 0x02, "section 6: 225 data bits and a low end, 0x02 is the only report",
                  back=False, low=100_000)

    # These four bytes find room in the node's queue during the request, and still 0x90 comes first.
    two = rng.randbytes(2)
    await p.request(0x01, rng.randbytes(16), held=one, during=(20_000, [0x01, len(two), *two]))
    await p.held_back([0x81, len(two)], "R22: a load that is in the node's queue before the end of a request")

    await p.wrong(bits_of(framed([0x01, *rng.randbytes(27)])), 0x02, "R17: a request with 25 payload bytes")
    # 480 data bits: 408 us follow the 225th, which comes 340.4 us after the start change. The report cannot wait for the end,
    # and the command that the computer sends in the meantime has to.
    await p.wrong(bits_of(framed([0x01, *rng.randbytes(58)])), 0x02, "R17: a request with 56 payload bytes",
                  during=(370_000, [0x01, 25]))
    await p.held_back([0xE1, 25], "R22: a command sent during a frame that is too long")
    await p.request(0x00, rng.randbytes(6), held=two)
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_and_early_computer(dut):
    """A computer that sends a load byte by byte; one that takes the longest report (R20) as slowly as it may, while the node's
    clock goes on (R11); a request that starts while reports wait for that computer (R6); a load that is interrupted by a request,
    and one sent during a request (R22, R8)."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(7)

    first = rng.randbytes(5)
    for b in [0x01, len(first), *first[:-1]]:
        p.desk.send([b])
        await Timer(800, "us")
    p.desk.nothing("section 7: a load that lacks its last byte")
    since = await p.desk.gone(p.desk.send(first[-1:]))
    await p.desk.expect([0x81, len(first)], since, "R8: a load sent slowly", after=since - 6)

    # Six wrong commands make twelve bytes of reports, and the queue holds four: when the request starts, the node waits for room.
    calls = rng.sample(range(2, 256), 6)
    await p.ready(before=600_000)
    slow = cocotb.start_soon(p.desk.slowly(bench.xfer, 12 + 32))
    p.desk.send(calls)
    await p.request(0x01, rng.randbytes(24), held=first, early=[[0xE0, b] for b in calls])
    await slow

    old, new, last = rng.randbytes(4), rng.randbytes(8), rng.randbytes(3)
    await p.desk.load(old)
    p.desk.send([0x01, len(new), *new[:3]])
    await p.desk.gone()
    # The load lacks five bytes when the request starts: the answer has the old data or none. The five come during the request.
    await p.request(0x00, rng.randbytes(20), held=(old, None), during=(60_000, new[3:]),
                    data_rule="R22, section 7 (never a part)")
    await p.held_back([0x81, len(new)], "R22: a load that ends during a request")

    await p.request(0x00, rng.randbytes(22), held=new, during=(60_000, [0x01, len(last), *last]))
    await p.held_back([0x81, len(last)], "R22: a load sent during a request")
    await p.finish()
    await end_node(bench, pc)


@cocotb.test()
async def test_random(dut):
    """8 good requests with their answers and 7 wrong frames in turns, with random contents, lengths, loads, pauses and changes
    anywhere within 60 ns (R3), from a fixed seed. Four of the requests start 0 to 3 us after a command byte: three in the middle of
    a load, one after its end (R6, section 7). R18 with 2 to 6 bits too many; R13, and a wrong kind that differs from 01 in one of the
    bits 2 to 6; R14 for codes 0x01, 0x03 and 0x04 with a zero point; R12 with a count above 511."""
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, P2N, N2P, dut.uio_oe)
    rng = random.Random(20261226)
    sizes, more = rng.sample(range(25), 8), rng.sample(range(2, 7), 5)
    delays = [1_000 * i + rng.randrange(1_000) for i in (0, 2, 0, 1)]       # ns, the last one is the first in use

    def shape():
        return rng.randint(-60, 60), rng.randint(-60, 60)

    async def good(kind, held, start=None, **how):
        count = rng.choice((None, rng.randrange(0x10000)))      # the partner's own, or any other: the node only reports it
        start = start or p.earliest() + rng.randrange(100_000)
        return await p.request(kind, rng.randbytes(sizes.pop()), held, count, shape, start, **how)

    async def within(load, number, kind, held, **how):
        """The computer sends a load, and the request starts 0 to 3 us after byte `number` of it has reached the node."""
        await p.ready()
        there = await p.desk.gone(p.desk.send(load) - len(load) + number, every=1)
        return await good(kind, held, round(there * 1_000) - 1_000 + delays.pop(), **how)

    async def part(kind, old, head=(0x01,)):
        """A request in the middle of a load, and the new data."""
        new = rng.randbytes(rng.randint(12, 24))
        await within([*head, len(new), *new], rng.randint(2, len(new) - 6), kind, (old, None),
                     data_rule="section 7, never a part of a load")
        await p.held_back([0x81, len(new)], "R22: a load that a request interrupts")
        return new

    async def too_many():
        bits = bits_of(framed([rng.randrange(2), *rng.randbytes(2 + rng.randrange(24))])) + rng.choices((0, 1), k=more.pop())
        await p.wrong(bits, 0x01, f"R18: {len(bits)} data bits, a good request with {len(bits) % 8} bits more", shape)

    p.desk.send([0x01])                         # a command waits without limit: the second byte comes 20 ms later
    await good(0x00, None)
    await too_many()
    held = await part(0x01, None, head=())
    bad = framed([0x01, *rng.randbytes(10)])
    await p.wrong(bits_of(bad[:-1] + bytes([bad[-1] ^ 1 << rng.randrange(8)])), 0x03,
                  "R13: a request of kind 01, one bit of its check is wrong", shape)
    await good(0x01, held, lose=True)           # from here on the partner's count is another one than the node's
    await p.desk.load(held := rng.randbytes(rng.randrange(25)))
    await too_many()
    held = await part(0x00, held)
    await too_many()
    await good(0x00, held)
    await p.desk.load(held := rng.randbytes(rng.randrange(25)))
    kind = 0x01 | 1 << rng.randrange(2, 7)
    await p.wrong(bits_of(framed([kind, *rng.randbytes(10)])), 0x04,
                  f"section 6: a request of kind {kind:02X} with a right check", shape)
    held = await part(0x00, held)
    await too_many()
    # All of the load has reached the node: the old data, the new data or none. Only a node that took all of it can have the new data.
    new = rng.randbytes(rng.randint(1, 24))
    answer = await within([0x01, len(new), *new], len(new) + 2, 0x00, (held, new, None), early=[[0x81, len(new)]])
    used = answer[0] == 0x81 and answer[3:-1] == new
    assert p.before or not used, "section 7: an answer has the new data, but the report 0x81 of that data comes after 0x90"
    await too_many()
    await good(0x01, None if used else new)
    await p.finish()
    await end_node(bench, pc)
