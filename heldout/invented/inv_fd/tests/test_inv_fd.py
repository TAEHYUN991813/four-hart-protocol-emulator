# inv_fd 노드 펌웨어의 칩 시험 14개: spec.md 의 R1 ~ R22 를 선의 파형과 컴퓨터가 받은 보고로 확인
"""Tests of the node of the protocol inv_fd on the chip, written from spec.md alone.

The wires as section 1 has them: P0 SEL, P1 CK, P2 PD, P3 ND; P4 to P7 are not used. The test is the partner and the computer.

Partner (partner_inv_fd.py) knows what each transfer and each command must cause and judges all the time: every change of
ND against its window (R1, R4 to R7, R16, R17), every report with its order and its time, that nothing else comes, and that
the node drives no other wire. So a line such as `await p.transfer(...)` below is a check, too. The message of a failure
begins with the broken statement."""
import random

import cocotb
from cocotb.triggers import First, ReadOnly, RisingEdge
from cocotb.utils import get_sim_time
from node import end_node, start_node
from partner_inv_fd import LIMITS, LONGEST, SHORTEST, Partner, check, frame, wire_bits

SEL, CK, PD, ND = 0, 1, 2, 3                   # P0 to P3

IDLE = [0x00] * 8
DATA = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02]
# A node whose answer ends each byte that matters with a 0, so that ND is low, and its release visible, where a transfer
# breaks off: 34 10 32 54 76 58 7B, check 15
A, BYTES = 0x34, [0x10, 0x32, 0x54, 0x76, 0x58, 0x7B]
OWN = frame(A, DATA)


async def begin(dut, sel=1):
    """Resets and starts the node. From the reset on the partner's wires are at rest, or SEL is low, and the node must not
    drive any wire, not even ND to its released level."""
    driven = []

    async def from_reset():
        await RisingEdge(dut.rst_n)
        dut.ext_oe.value = 1 << SEL | 1 << CK | 1 << PD
        dut.ext_out.value = sel << SEL | 0 << CK | 1 << PD
        while True:
            await First(dut.uio_oe.value_change, getattr(dut, f"p{ND}").value_change)
            await ReadOnly()                                     # what lasts no time does not count
            driven.extend(f"P{pin} at {get_sim_time('us'):.2f} us" for pin in range(8) if str(dut.uio_oe.value[pin]) != "0")
    early = cocotb.start_soon(from_reset())
    bench, pc = await start_node(dut)
    early.cancel()
    assert not driven, f"sections 1 and 6: at power-up the node drives no wire, but the chip drives {driven[0]}"
    return Partner(bench, pc, (dut.uio_oe, dut.uio_out), (SEL, CK, PD, ND), sel)


async def finish(p, quiet=200):
    """All reports are there and no more come for `quiet` us; no hart was late."""
    await p.finish(quiet)
    await end_node(p.side, p.pc)


def turned(data, byte, bit):
    """The frame with one wrong bit."""
    return [b ^ 1 << bit if i == byte else b for i, b in enumerate(data)]


@cocotb.test()
async def test_example_1(dut):
    """R1, R3 to R8: the first example of the text, byte by byte and bit by bit."""
    p = await begin(dut)
    await p.command(0x01, 0x23, 0x40, 0xF0)
    await p.command(0x02, 0x10, 0x32, 0x54, 0x76, 0x98, 0xBA)
    nd = await p.transfer("11000100 01111011 10110101 01111101 11110111 10000000 01000000 10000110")
    assert p.request == wire_bits([0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02, 0x61])
    assert nd == [0xFF] * 8, f"R2: ND carried {nd} in a transfer without an answer"
    await p.reports()
    assert p.pc.got == [0x81, 0x82, 0x90, 0x01, 0x23, 0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x02], f"R5: {p.pc.got}"
    nd = await p.transfer(IDLE)
    assert p.nd == wire_bits("11000100 00001000 01001100 00101010 01101110 00011001 01011101 11000001"), f"R7: {p.nd}"
    assert nd == [0x23, 0x10, 0x32, 0x54, 0x76, 0x98, 0xBA, 0x83], f"R7: {nd}"
    await p.reports()
    assert p.pc.got[11:] == [0xA0], f"R8: {p.pc.got[11:]}"
    await finish(p, quiet=560)                                   # as long as a report may take


@cocotb.test()
async def test_example_2(dut):
    """R1, R3, R10: the second example, a group request; no mark, and no answer in the transfer after it."""
    p = await begin(dut)
    await p.command(0x01, 0x23, 0x40, 0xF0)
    nd = await p.transfer("01010010 00000000 11111111 00000001 10000000 10101010 01010101 11010011")
    assert p.request == wire_bits([0x4A, 0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA, 0xCB])
    assert nd == [0xFF] * 8, f"R10: ND carried {nd} in a transfer without an answer"
    await p.reports()
    assert p.pc.got == [0x81, 0x90, 0x02, 0x4A, 0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA], f"R10: {p.pc.got}"
    nd = await p.transfer(IDLE)
    assert nd == [0xFF] * 8, f"R10: ND carried {nd} after a group request"
    await finish(p, quiet=560)


@cocotb.test()
async def test_power_up_without_setup(dut):
    """R2, R9, R19: before SETUP only broadcast is accepted and nothing is answered; before ANSWER the answer bytes are 00."""
    p = await begin(dut)
    await p.transfer(IDLE)                                       # 00 is the node's own address now, but line 1 comes first
    for x in (0x00, 0x01, 0x23, 0x4A, 0x5A, 0x80, 0xFE):         # 23 and 4A: node and group of the test before this one
        await p.transfer(frame(x, DATA))
    await p.transfer(frame(0xFF, DATA))
    await p.transfer(IDLE)
    await p.command(0x01, 0x5A, 0x00, 0x00)
    await p.transfer(frame(0x5A, DATA))
    nd = await p.transfer(frame(0x5A, DATA))
    assert nd == [0x5A, 0, 0, 0, 0, 0, 0, 0x5A], f"R19: {nd}"
    await p.transfer(IDLE)
    await finish(p)


@cocotb.test()
async def test_sel_low_at_power_up(dut):
    """Section 6, last paragraph, and R21: SEL is low when the program starts. The node waits for its rise without any
    report, whatever CK does, and takes a command only then. The next transfer is normal."""
    p = await begin(dut, sel=0)
    await p.low_from_power_up(late=frame(0xFF, DATA), send=(0x01, A, 0x00, 0x00))
    await p.reports()
    await p.transfer(OWN)
    await p.transfer(frame(0xFF, DATA))
    await finish(p)


@cocotb.test()
async def test_address_classes(dut):
    """R9 to R13: every line of section 3, and each bit of A and of the mask alone; ND while another node answers."""
    p = await begin(dut)
    await p.command(0x01, 0x23, 0x4F, 0xF0, 0x02, *BYTES)        # G has ones outside the mask
    for x in (0x40, 0x4A, 0x4F):                                 # the group
        await p.transfer(frame(x, DATA))
    for bit in (4, 5, 6, 7):                                     # one bit under the mask is wrong
        await p.transfer(frame(0x4A ^ 1 << bit, DATA))
    for bit in range(8):                                         # one bit of A is wrong
        await p.transfer(frame(0x23 ^ 1 << bit, DATA))
    await p.transfer(frame(0x23, DATA))
    await p.transfer(frame(0xFF, DATA))                          # a broadcast while the answer travels: A0, 90 03, no mark
    await p.command(0x01, 0x4A, 0x40, 0xF0)                      # A lies in the group: own, and answered
    await p.transfer(frame(0x4A, DATA))
    await p.transfer(frame(0x4B, DATA))                          # a group request while the answer travels
    await p.command(0x01, 0x23, 0xF0, 0x0F)                      # G AND M is 00, but M is not
    for x in (0x00, 0x30, 0x31, 0x32, 0x34, 0x38):               # 00 is idle before it is of the group
        await p.transfer(frame(x, DATA))
    await p.command(0x01, 0x23, 0xFF, 0xF0)
    for x in (0xFF, 0xF5):                                       # FF is broadcast before it is of the group
        await p.transfer(frame(x, DATA))
    await p.command(0x01, 0x23, 0x5F, 0xFF)                      # a group of one address; the low bits of G are 1
    for x in (0x5F, 0x5E):
        await p.transfer(frame(x, DATA))
    for group in (0x4A, 0x00):                                   # M = 00: no group
        await p.command(0x01, 0x23, group, 0x00)
        await p.transfer(frame(0x4A, DATA))
    await p.transfer(frame(0x23, DATA), other=frame(0x4A, BYTES))    # node 4A has its mark and its answer on ND
    await p.transfer(IDLE)                                       # now the answer of this node
    await finish(p)


@cocotb.test()
async def test_wrong_check(dut):
    """R14: a wrong bit in every byte and every wrong bit of the check, FF for a check of 00, a released PD, a wrong check at
    every kind of address and inside an answer transfer: E1, no 90, no mark."""
    p = await begin(dut)
    await p.command(0x01, A, 0x4F, 0xF0, 0x02, *BYTES)
    for byte, bit in enumerate((3, 0, 7, 5, 1, 6, 2)):
        await p.transfer(turned(OWN, byte, bit))
    zero = frame(A, [0xFF - A, 0, 0, 0, 0xFF, 0])                # the sum is 510
    assert zero[7] == 0x00
    await p.transfer(zero[:7] + [0xFF])
    await p.transfer([0xFF] * 8)
    for bit, x in enumerate((0x00, 0xFF, 0x4A, 0x35, A, A, A)):  # idle, broadcast, group, another node, own
        await p.transfer(turned(frame(x, DATA), 7, bit))
    await p.transfer(OWN[:7] + [sum(OWN[:7]) % 256])             # modulo 256
    await p.transfer(zero)                                       # right
    await p.transfer(turned(OWN, 7, 7))                          # A0, then E1, and no mark
    await p.transfer(frame(0xFF, [0xFF] * 6))                    # the greatest sum, 1785; right
    await finish(p)


@cocotb.test()
async def test_wrong_count(dut):
    """R15, section 4.2: any other count than 64 gives E2 n. The request, right in its first 64 bits, is ignored, an answer
    is lost and not repeated, and ND is released 3 to 4.5 us after SEL rise or after the 65th CK rise."""
    p = await begin(dut)
    await p.command(0x01, A, 0x00, 0x00, 0x02, *BYTES)
    long = OWN + [b ^ 0xFF for b in OWN]                         # other bits behind the 64th
    for n in (0, 1, 8, 56, 63, 65, 72, 128, 130):
        times = SHORTEST if n > 100 else None                    # 130 clocks take 198.7 us; more do not fit in 200 us
        await p.transfer(OWN)
        await p.transfer(long, clocks=n, times=times)            # in place of an answer transfer
        if n in (0, 1, 63, 65, 128):
            await p.transfer(long, clocks=n, times=times)        # without an answer
    await p.transfer(OWN)
    await p.transfer(IDLE)
    await finish(p)


@cocotb.test()
async def test_missing_end(dut):
    """R16, R21: SEL stays low without a clock (twice in a row), with the mark on ND, with a whole or a part of an answer, and
    with a right request. ND is released 300 to 400 us after SEL fall, E3 is the only report, later clocks and the SEL rise do
    nothing."""
    p = await begin(dut)
    await p.command(0x01, A, 0x00, 0x00, 0x02, *BYTES)
    await p.missing_end()
    await p.missing_end()
    await p.transfer(OWN)                                        # the next transfer is normal
    await p.missing_end(late=OWN)                                # the mark was on ND; clocks behind the end
    await p.transfer(IDLE)                                       # the answer was dropped
    await p.missing_end(OWN, 64, keep=1400)                      # a right request without an end; E3 comes once
    await p.transfer(OWN)
    await p.missing_end(OWN, 64)                                 # a whole answer, its last bit 0
    await p.transfer(OWN)
    await p.missing_end(IDLE, 20, send=(0x01, A, 0x40, 0xF0))    # 20 bits, the last one 0; a command waits for SEL
    await p.transfer(OWN)
    await p.transfer(IDLE)
    await finish(p)


@cocotb.test()
async def test_answer_not_fetched(dut):
    """R17, R6: the answer is dropped 1000 to 1100 us after SEL rise, also if a command comes in between, and the transfer at
    1200 us carries none. For a fetch at 900 us the mark is still there. A long pause without a mark causes nothing."""
    p = await begin(dut)
    await p.command(0x01, A, 0x00, 0x00, 0x02, *BYTES)
    await p.transfer(OWN)
    await p.leave_answer()
    await p.transfer(OWN, gap=1200)
    await p.transfer(IDLE, gap=900)                              # the last moment
    await p.transfer(OWN, gap=2700)                              # the answer was fetched: no E4
    await p.transfer(OWN)
    await p.leave_answer()                                       # a mark behind an answer transfer
    await p.transfer(OWN, gap=1200)
    await p.leave_answer(send=(0x02, *BYTES[::-1]))              # the 1000 us still count from the SEL rise
    await p.transfer(IDLE, gap=1200)
    await finish(p)


@cocotb.test()
async def test_answers_in_a_row(dut):
    """R3 to R8, R18, R19: chains of own requests, each answered in the transfer that carries the next one, with every time of
    the partner at both of its ends, one at a time and together. The checks of the answers are 00, FE and others; the bytes of
    the last one add up to 2FF, which 2 + FF alone does not reduce."""
    ends = [{}, {}] + [{name: end} for name, both in LIMITS.items() for end in both]
    ends += [SHORTEST, LONGEST, {"high": 740, "low": 860, "data": 400}, {"high": 860, "low": 740, "data": 200},
             {"high": 740, "low": 740, "data": 400}, {**SHORTEST, "stop": 20_000}]
    p = await begin(dut)
    rows = ((0x01, [0xFE, 0x00, 0x00, 0x00, 0x00, 0x00], 0x00), (0xFE, [0xFF] * 6, 0xFE),
            (0x55, [0xAA, 0x55, 0xAA, 0x55, 0xAA, 0x55], 0x55), (0x80, [0x01, 0x80, 0x7F, 0x00, 0xFF, 0x80], 0x02))
    for k, (own, answer, last) in enumerate(rows):
        assert check([own, *answer]) == last
        await p.command(0x01, own, 0x00, 0x00, 0x02, *answer)
        for i, times in enumerate(ends[k::4]):
            await p.transfer(frame(own, [0x55, 0xAA, 0x55, 0xAA, i, 0xFF]), times=times)
        nd = await p.transfer(IDLE)
        assert nd == [own, *answer, last], f"R7: {nd}"
    await finish(p)


@cocotb.test()
async def test_values_of_the_request(dut):
    """R20, R19: an answer has the values of its request's SEL fall, though SETUP or ANSWER changes them before the fetch."""
    p = await begin(dut)
    await p.command(0x01, 0x23, 0x00, 0x00, 0x02, *BYTES)
    await p.transfer(frame(0x23, DATA))
    if await p.command_before_fetch(0x01, 0x46, 0x20, 0xF0):     # another A; the old one is in the new group
        await p.transfer(frame(0x23, DATA))                      # carries the answer of 23; the request is for the group
    await p.transfer(frame(0x46, DATA))
    if await p.command_before_fetch(0x02, 0xA5, 0x5A, 0xC3, 0x3C, 0x0F, 0xF0):
        await p.transfer(frame(0x46, DATA))                      # carries the old bytes
        await p.transfer(frame(0x46, DATA))                      # carries the new ones, which stay
        await p.transfer(IDLE)
    await p.transfer(frame(0x99, DATA), send=(0x01, 0x99, 0x90, 0xF0))      # not yet for this node when SEL fell
    await p.transfer(frame(0x99, DATA))
    await p.transfer(IDLE)
    await finish(p)


@cocotb.test()
async def test_commands(dut):
    """R21, R22: a SETUP with A = 00 or FF changes nothing, any other first byte costs one byte, and a command during a
    transfer waits for its end."""
    p = await begin(dut)
    await p.command(0x02, *BYTES)                                # ANSWER first; SETUP leaves the bytes alone
    await p.command(0x01, 0x23, 0x4F, 0xF0)
    for a in (0x00, 0xFF):
        await p.command(0x01, a, 0x02, 0x0F)                     # all four bytes go: 02 is no command
        for x in (0x23, 0x44, 0x52, a):                          # own, group, the refused group, the refused A
            await p.transfer(frame(x, DATA))
    unknown = {0x00, *range(0x03, 0x11), *(c ^ 1 << bit for c in (1, 2) for bit in range(4, 8)), 0x20, 0x40, 0x80, 0x7F}
    await p.command(*sorted(unknown), 0x90, 0xA0, *range(0xE1, 0xE6), 0xFE, 0xFF,
                    0x01, 0x23, 0x02, 0x01, 0x55, 0x02, *BYTES[::-1])
    await p.transfer(IDLE, times=LONGEST, send=(0x03,))
    await p.transfer(frame(0x35, DATA), times=LONGEST, send=(0x01, 0xFE, 0x00, 0x00))
    await p.transfer(frame(0x35, DATA), send=(0x02, *DATA))
    await p.transfer(frame(0xFE, DATA))
    await p.transfer(IDLE)
    await finish(p)


@cocotb.test()
async def test_slow_computer(dut):
    """Sections 4.2, 7.1, 7.2: pauses between the bytes of a command; a computer that looks at nothing while a request is
    reported, marked and answered. The wires keep their times, and the reports come whole and in order."""
    p = await begin(dut)
    await p.trickle((0x01, A, 0x40, 0xF0), (100, 1000, 100))
    await p.trickle((0x02, *BYTES), (0, 0, 300, 0, 0, 300))
    await p.doze(240)                                            # until the middle of the answer
    await p.transfer(OWN)
    await p.transfer(IDLE)
    await p.reports()
    await p.doze(500)                                            # until after the answer
    await p.transfer(frame(A, DATA[::-1]))
    await p.transfer(IDLE, gap=150)
    await p.reports()
    await p.command(0x03)
    await finish(p)


@cocotb.test()
async def test_random_frames(dut):
    """All statements: 24 transfers with random values, contents, times and gaps from a fixed seed; some of them wrong."""
    rng = random.Random(0x1FD)
    p = await begin(dut)

    def byte():
        return rng.choice((0x00, 0xFF, 0x55, 0x80)) if rng.random() < 0.2 else rng.randrange(256)

    def between(name):
        low, high = LIMITS[name]
        return rng.choice((low, high, rng.randint(low, high)))

    for _ in range(3):
        own, group, mask = rng.randint(1, 254), byte(), byte()
        await p.command(0x01, own, group, mask, 0x02, *[byte() for _ in range(6)])
        for _ in range(8):
            x = rng.choice((own, own, own, own, group, group & mask | byte() & ~mask, 0xFF, 0x00, byte()))
            data, clocks, luck = frame(x, [byte() for _ in range(6)]), 64, rng.random()
            if luck < 0.12:
                data = turned(data, rng.randrange(8), rng.randrange(8))
            elif luck < 0.24:
                clocks = rng.choice((rng.randrange(64), rng.randint(65, 100)))
            times = {name: (lambda name=name: between(name)) for name in LIMITS}
            await p.transfer(data, clocks, rng.choice((50, 50, 50, rng.randint(50, 250))), times)
        await p.transfer(IDLE)
    await finish(p)
