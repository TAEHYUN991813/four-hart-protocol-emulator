# inv_fs 칩 시험 둘째 벌: spec.md 의 R1~R22 를 칩(또는 노드 모형)에 묻는 시험 모음
"""Tests of inv_fs on the chip, written from the text alone. The wires in the order in which the text names them:

    P0 SEL, P1 CLK, P2 PD (the partner drives them), P3 ND (the node drives it)

Partner (partner_inv_fs.py) compares every bit, every change on the wires and every report byte with the text during the
whole test; the tests below only make the situations. The partner keeps to section 6 with the start of its exchanges. It
always has a further payload to send, so after 16 bits or fewer it may start as early as 600 us after the end. Some of its
frames are such as sections 6 and 7 do not allow; they are judged like others (section 13, question 10)."""
import random

import cocotb
from cocotb.triggers import Timer
from node import end_node, start_node
from partner_inv_fs import CLK, ND, PD, SEL, US, Partner, hexa, now, to_bits, to_bytes
from wires import driven

assert (SEL, CLK, PD, ND) == (0, 1, 2, 3)       # P0 to P3


async def rest(dut, seen):
    """All wires are at rest when the node's program begins to run (section 1). The bench clears its side in the first
    microsecond of start_node and loads the program after that. Until the partner takes over nobody else may drive."""
    await Timer(1, "us")
    dut.ext_oe.value, dut.ext_out.value = 1 << SEL | 1 << CLK | 1 << PD, 1 << SEL | 1 << PD
    while True:
        await Timer(470300, "ps")
        seen += [pin for pin in (SEL, CLK, PD, ND) if driven(dut.uio_oe, dut.uio_out, pin) is not None and pin not in seen]


async def begin(dut):
    seen = []
    early = cocotb.start_soon(rest(dut, seen))
    bench, pc = await start_node(dut)
    p = Partner(bench, pc, now() - 50 * US)     # the program has run for 50 us
    early.cancel()
    assert not seen, f"section 2 (wires) broken in the first 50 us: the node drives {['P%d' % s for s in seen]} outside of an exchange"
    return bench, pc, p


# The examples of section 12: SEL falls at (in the text), bytes of the partner, bytes of the node, bytes to the computer
# after it, payload of the command that the computer sends after it.
EXAMPLES = [(1500.000, "B2 F6", "B2 F6", "", ""),
            (2200.000, "B6 C1 3C 3C", "B2 F6 FF FF", "D1 01 3C", ""),
            (2866.710, "B2 F6", "B0 29", "", "10 F7"),
            (4866.710, "B2 F6" + " FF" * 17, "B4 1E 10 F7 08" + " FF" * 14, "", ""),
            (5574.220, "B0 29", "B0 29", "A1", "5A A5 FF"),
            (7000.000, "B5 B5 01 FF 01" + " FF" * 14, "B5 B5 5A A5 FF 00" + " FF" * 13, "D1 02 01 FF", ""),
            (7707.510, "B2 F6", "B2 F6", "A1", "")]


@cocotb.test()
async def test_examples(dut):
    """Both examples of section 12, byte by byte. R1 to R9, R13, R14, R16, R21. The partner waits as short as section 6 allows,
    and after a command until the text demands its payload, not as long as in the text of the examples; what goes over the
    wires and to the computer must be the same."""
    bench, pc, p = await begin(dut)
    when = dict(at=1000)
    for i, (at, ours, theirs, to_pc, command) in enumerate(EXAMPLES):
        had = len(pc.got)
        x = await p.exchange(to_bits(bytes.fromhex(ours)), tail=1.0, **when)
        when = dict(gap=600)
        if command:
            when = dict(at=await p.demanded(p.command(list(bytes.fromhex(command)))))
        assert to_bytes(x.nd) == list(bytes.fromhex(theirs)), \
            f"section 12, exchange {i + 1} (there at {at} us, here at {p.us(x.fall)}): ND must be {theirs}, seen {hexa(to_bytes(x.nd))}"
        await p.reports()
        await p.sleep(50)
        assert hexa(pc.got[had:]) == (to_pc or "nothing"), \
            f"section 12, after exchange {i + 1} the computer must get {to_pc or 'nothing'}, seen {hexa(pc.got[had:])}"
    await end_node(bench, pc)


# The ends of the ranges of section 3: period within 0.2 percent, edges within 5 ns, first clock after 4 to 10 us, SEL
# rises 0.4 to 2 us after the last falling edge. With 4.8 ns PD is still steady from 155 ns before the falling edge on.
QUICK = dict(period=339.33, jitter=4.8, lead=4.0, tail=0.4)
LAZY = dict(period=340.67, jitter=4.8, lead=10.0, tail=2.0)
MIXED = dict(period=340.67, jitter=4.8, lead=4.0, tail=2.0)
LONG = dict(period=340.0, jitter=4.8, lead=4.0, tail=0.4)       # with 276 bits SEL is low for 98.1 us


def some(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def noise(rng, n):
    return [rng.getrandbits(1) for _ in range(n)]


@cocotb.test()
async def test_partner_missing_twice(dut):
    """R10 to R12, R15 to R17, R19, R20, section 8.
    First 5 ms with nothing but wrong headers and missing ends, SEL as long low as it may be. Each gives only 0xE1 or 0xE3,
    the command is not sent, and 0xE4 comes 5.0 to 5.4 ms after the start. Each byte of the command comes to the chip just
    before SEL falls.
    Then one good header (in a frame with a wrong payload, 0xE2), and again 5 ms with wrong headers, though these carry the A
    of an acknowledgment. Bit P of the node reaches the partner as 0, so it clocks 2 bytes and every sending breaks off. An
    exchange 899 us after a sending has P=0, one after 1000 us the payload again. 0xE4 comes a second time, and the payload
    stays under way. The acknowledgment ends 897 us after the fourth sending: it still counts, and 0xF1 does not come."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20261227)
    c = p.command(some(rng, 3), hold=4)
    # PD stuck low: 00 is even the right check of the flags 00
    await p.exchange([0] * 276, at=1000, byte=(c, -0.5), **LONG)
    # the last bit of the header check is wrong, a right new payload follows; SEL rises 99.5 us after its fall: not missing
    await p.exchange(p.frame(some(rng, 4), hcheck_xor=0x80), gap=600, clocks=276, lead=4.2, tail=1.6, byte=(c, -2))
    # SEL stays low and CLK never comes
    await p.exchange([], gap=600, clocks=0, stuck=110.6, byte=(c, -5))
    # bit 3 of the flags is wrong, then the first bit of the header check
    await p.exchange(p.frame(flags_xor=0x08) + noise(rng, 260), gap=600, byte=(c, -10), **LONG)
    await p.exchange(p.frame(hcheck_xor=0x01) + noise(rng, 260), gap=600, **LONG)
    # a wrong header, CLK runs on beyond 110 us, and SEL stays low until 0xE4 has come; SEL was low for 504 us before
    cocotb.start_soon(p.nothing_before(p.t0 + 5000 * US, "R20", "0xE4 not before 5.0 ms after the start"))
    await p.exchange(p.frame(flags_xor=0x20) + noise(rng, 260), gap=600, clocks=330, lead=4.0, stuck=lambda: 0xE4 in pc.got)

    # the good header, P=1: one byte 00 stays behind it, no payload. The 5 ms begin at the end, not at the header
    good = await p.exchange(p.frame([0])[:24] + [1] * 128, gap=600, clocks=152, **QUICK)
    await p.exchange(p.frame(a=0, flags_xor=0x10), gap=700, clocks=16, **LAZY)          # sending 1; bit 4 is wrong
    await p.exchange(p.frame(a=0), gap=899, clocks=15, **LAZY)                          # P=0; one bit is missing
    await p.exchange(p.frame(a=0, flags_xor=0x20), gap=600, clocks=16, **LAZY)          # sending 2; bit 5
    await p.exchange(p.frame(a=0, flags_xor=0x40), gap=1000.2, clocks=16, **QUICK)      # sending 3; bit 6
    await p.exchange(p.frame(a=0, flags_xor=0x80), gap=600, clocks=16, **MIXED)         # P=0; bit 7
    at = (good.end - p.t0) / US + 4500
    x = await p.exchange(p.frame(a=0), at=at, clocks=12, **QUICK)                       # sending 4 breaks off in the header
    await p.nothing_before(good.end + 5000 * US, "R20", "0xE4 not before 5.0 ms after the end of the exchange with the last good header")
    y = await p.exchange(p.frame(some(rng, 1), a=0), gap=881.8, **QUICK)
    assert 895 * US < y.end - x.end < 899 * US, "the test itself: the acknowledgment has to end just before 900 us"
    await p.finish(60)
    await end_node(bench, pc)


@cocotb.test()
async def test_never_acknowledged(dut):
    """R5, R7 to R12, R14, R15, R17 to R19. The node's first payload is sent four times and fails. Meanwhile the partner sends
    right and wrong payloads. The fourth sending has no end: its 900 us begin 100 us after the fall of SEL and run on while
    SEL is low. The partner has taken the payload in the third sending, but its acknowledgments do not count (wrong check,
    missing end). So the second payload waits for a new good header and has S=1, the opposite of the A in it."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20261228)
    p.command(some(rng, 3))
    p.command(some(rng, 1))
    await p.exchange(p.frame(s=1), at=1000, **QUICK)                                    # S does not count with P=0
    await p.exchange(p.frame([0xFF] * 16), gap=700, deaf=True, **LAZY)                  # sending 1
    await p.exchange(p.frame([0xFF] * 16, s=0, check=0x01), gap=600, **QUICK)           # come again, but damaged: 0xE2
    await p.exchange(p.frame(some(rng, 2)), gap=600, clocks=160, deaf=True, **MIXED)    # sending 2; right, but 160 bits
    await p.exchange(p.frame([0x00]), gap=600, **LAZY)                                  # the same S, now right
    k = rng.randrange(1, 255)
    await p.exchange(p.frame([k, 255 - k], check=0xFF), gap=600, **QUICK)               # sending 3; sum 255 with the check FF
    # the acknowledgment, damaged, with 276 bits
    await p.exchange(p.frame(hcheck_xor=0x10) + noise(rng, 260), gap=600, **LONG)

    async def not_too_early():
        while not p.x.missing:
            await Timer(5, "us")
        await p.nothing_before(p.x.fall + 1000 * US, "R18", "0xF1 not before 900 us after the end of the fourth sending, which "
                               "counts from 100 us after the fall of SEL (section 9, missing end)")

    cocotb.start_soon(not_too_early())
    # sending 4; a right header, but CLK stops in the middle of a byte, and SEL stays low until 0xF1 has come
    await p.exchange(p.frame(some(rng, 2)), gap=600, clocks=101, stuck=lambda: 0xF1 in pc.got[-1:], **MIXED)
    await p.exchange(p.frame(), gap=600, **QUICK)                                       # the first good header after the failure
    await p.exchange(p.frame(some(rng, 2)), gap=655, clocks=45, **LAZY)                 # the second payload; 5 bits too many
    await p.finish(50)
    await end_node(bench, pc)


@cocotb.test()
async def test_slow_computer(dut):
    """R7, R10, R11, R13, R14, R16, R17, R22. Two commands wait from the start, the first one with 16 bytes. The acknowledgment
    of its first sending is damaged. The next one comes in the exchange that carries the payload again, together with 16 bytes
    from the partner. In the middle of it the computer stops for 420 us: 19 bytes of reports have to wait. The next exchange
    comes 420 us later (section 10). The partner's own 900 us do not move, so its payload comes again and gives no report."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20261229)
    p.command(some(rng, 15) + [0xFF])
    p.command(some(rng, 1))
    await p.exchange(p.frame(), at=1000, **QUICK)
    # sending 1, taken by the partner; its own frame has P=1 and only ones, so no byte stays
    await p.exchange(p.frame([1])[:16] + [1] * 136, gap=1030, **LAZY)
    await p.exchange(p.frame(flags_xor=0x08), gap=600, **QUICK)                         # the acknowledgment with a wrong bit 3
    data = some(rng, 16)

    async def stop_in_the_middle():
        while not p.low:
            await Timer(1, "us")
        await Timer(20, "us")
        await p.pause(420)

    cocotb.start_soon(stop_in_the_middle())
    await p.exchange(p.frame(data), gap=600, **MIXED)                                   # sending 2 with its acknowledgment
    await p.exchange(p.frame(data, s=p.node_a), gap=660, **QUICK)                       # come again; the second command
    await p.finish(50)
    await end_node(bench, pc)


@cocotb.test()
async def test_both_ways_at_once(dut):
    """R4, R6, R8, R9, R11, R13, R14, R16, R21, section 9.3. The first header has 254 bits behind it, which do not count. Then
    payloads go both ways at once, with the sums 255 and 510 on both sides and FF at the end. One exchange brings an
    acknowledgment and P=1 without a payload: 0xA1 before 0xE2, and A stays. Then the partner's A is 1 again. The next payload
    gets as S the opposite of the A in the last good header, whatever S the last payload had: 0."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20261230)
    p.command([0x5B, 0xA4])
    c = p.command([0xFF, 0x00, 0xFF], hold=1)
    await p.exchange(p.frame() + noise(rng, 254), at=1000, **LONG)
    k = rng.randrange(1, 255)
    await p.exchange(p.frame([k, 255 - k]), gap=680, **QUICK)
    await p.exchange(p.frame([0x00])[:16], gap=600, **LAZY)                             # 16 bits with P=1
    await p.exchange(p.frame(a=1), gap=600, **QUICK)                                    # a good header with A=1
    p.more(c)                                                                           # the last byte of the second command
    data = some(rng, 3) + [0x00] * 12
    data += [255 - sum(data) % 255]
    await p.exchange(p.frame(data), gap=715, **MIXED)
    await p.finish(50)
    await end_node(bench, pc)


@cocotb.test()
async def test_command_in_pieces(dut):
    """R4, R10, R13, R14. The last byte of a command comes in the middle of an exchange. Until then the node sends P=0; the
    payload is in the next exchange, which starts more than 610 us after that byte. In between the partner's header is wrong
    and has A=0: S of the payload is the opposite of the A in the last good header (1), so it is 0."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20261231)
    c = p.command(some(rng, 3), hold=1)                 # 4 bytes, so the chip's queue has room even if the node takes none
    await p.exchange(p.frame(), at=1000, **LAZY)
    await p.exchange(p.frame(some(rng, 16), a=0, hcheck_xor=0x01), gap=600, byte=(c, 8), **QUICK)
    await p.exchange(p.frame(some(rng, 5)), gap=680, **LAZY)
    await p.finish(50)
    await end_node(bench, pc)


@cocotb.test()
async def test_command_just_before_an_exchange(dut):
    """R3, R4, R6, R13. The last byte of a command comes to the chip 4 us before SEL falls. The payload may be in this exchange
    or in the next one, but the frame is whole either way: a right one with the payload, or P=0 and ones."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20270101)
    c = p.command(some(rng, 3), hold=1)
    await p.exchange(p.frame(), at=1000, **LAZY)
    await p.exchange(p.frame(some(rng, 11)), gap=600, byte=(c, -4), **QUICK)
    await p.exchange(p.frame(some(rng, 3)), gap=695, **MIXED)                           # the payload, or its acknowledgment
    await p.finish(50)
    await end_node(bench, pc)


@cocotb.test()
async def test_select_without_clock(dut):
    """R10, R19. SEL goes low and high again without a clock: fewer than 16 bits, so 0xE1. The next exchange is judged as usual,
    and the waiting command is not sent in it, because no good header has come before."""
    bench, pc, p = await begin(dut)
    rng = random.Random(20270102)
    p.command(some(rng, 1))
    await p.exchange([], at=1000, clocks=0, **QUICK)
    await p.exchange(p.frame(some(rng, 4)), gap=600, **LAZY)
    await p.finish(50)
    await end_node(bench, pc)
