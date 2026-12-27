# inv_fs 의 두 모형을 칩 없이 맞대는 자기 시험: 바른 노드 셋은 통과하고, 고장 난 노드는 상대 모형이 알아채야 함
"""The partner model and the node model talk on tb_wires.v, without the chip."""
import random

import cocotb
from cocotb.triggers import Timer
from node_inv_fs import Node, check_of
from partner_inv_fs import US, Partner, hexa, header_check, judge, to_bits, to_bytes
from wires import Computer, start


async def begin(dut, **node):
    a, b = start(dut)
    await Timer(1, "us")                        # the wires are x at time 0
    pc = Computer()
    p = Partner(a, pc)
    Node(b, pc, **node)
    return p


@cocotb.test()
async def checks_of_the_text(dut):
    """Both models have their own way to the header check. The numbers are from sections 5, 9 and 12."""
    await Timer(1, "us")
    assert all(check_of(f) == header_check(f) for f in range(256))
    assert [header_check(f) for f in (0xB2, 0xB6, 0xB0, 0xB4, 0xB5)] == [0xF6, 0xC1, 0x29, 0x1E, 0xB5]
    for frame, want in (("B6 C1 3C 3C", ("right", [0x3C])), ("B4 1E 10 F7 08 FF FF", ("right", [0x10, 0xF7])),
                        ("B5 B5 5A A5 FF 00 FF", ("right", [0x5A, 0xA5, 0xFF])), ("B5 B5 01 FF 01", ("right", [1, 0xFF])),
                        ("B6 C1 00", ("wrong", None)), ("B6 C1 FF FF", ("wrong", None)), ("B6 C1", ("wrong", None)),
                        ("B6 C1 3C 3D", ("wrong", None)), ("B6 C0 3C 3C", ("header", None)), ("00 00", ("header", None)),
                        ("B2 F6 12 34", ("none", None)), ("B2", ("header", None))):
        got = judge(to_bits(bytes.fromhex(frame)))
        assert (got[0], got[3]) == want, (frame, got)


@cocotb.test()
@cocotb.parametrize(pace=["fast", "middle", "slow"])
async def examples_of_the_text(dut, pace):
    p = await begin(dut, pace=pace, fault="")
    for at, ours, theirs, command in ((1500, "B2 F6", "B2 F6", None), (2200, "B6 C1 3C 3C", "B2 F6 FF FF", None),
                                      (2866.71, "B2 F6", "B0 29", [0x10, 0xF7]), (4866.71, "B2 F6", "B4 1E 10 F7 08", None),
                                      (5574.22, "B0 29", "B0 29", [0x5A, 0xA5, 0xFF]),
                                      (7000, "B5 B5 01 FF 01", "B5 B5 5A A5 FF 00", None), (7707.51, "B2 F6", "B2 F6", None)):
        x = await p.exchange(to_bits(bytes.fromhex(ours)), at=at, tail=1.0)
        want = list(bytes.fromhex(theirs))
        got = to_bytes(x.nd)
        assert got == want + [0xFF] * (len(got) - len(want)), (hexa(got), theirs)
        if command:
            p.command(command)
    await p.finish()
    assert hexa(p.pc.got) == "D1 01 3C A1 D1 02 01 FF A1"


async def tour(p):
    """Every kind of frame, right and wrong, with everything that the node has to do about it."""
    rng = random.Random(7)
    some = lambda n: [rng.randrange(256) for _ in range(n)]
    noise = lambda n: [rng.getrandbits(1) for _ in range(n)]
    for data in ([0x5B, 0xA4], some(16), [7], [9, 0xFF], some(3)):
        p.command(data)
    q = dict(gap=600, jitter=4.8, lead=4, tail=0.4, period=339.33)
    z = dict(gap=700, jitter=4.8, lead=10, tail=2, period=340.67)
    # nothing good yet: the commands wait
    await p.exchange(p.frame(), at=1000, clocks=15)
    await p.exchange(p.frame(flags_xor=8) + noise(248), **q)
    await p.exchange([], **{**q, "clocks": 0, "stuck": 111})
    await p.exchange(p.frame(s=1) + noise(248), **q)
    # sending 1 and 2 of 5B A4 with a damaged acknowledgment in between; 0xA1 and 0xE2 from one exchange
    await p.exchange(p.frame([0xFF]), **z)
    await p.exchange(p.frame(hcheck_xor=0x80), **q)
    await p.exchange(p.frame([0])[:24] + [1] * 128, **q)
    # 16 bytes, S=1; the partner's payload has come again but is damaged; then 0xA1 and 16 bytes while the computer stops
    await p.exchange(p.frame(flags_xor=0x10, a=1), **{**z, "gap": 700})
    await p.exchange(p.frame([0xFF], s=p.node_a, check=1), **{**z, "gap": 1030} if p.clocks <= 16 else z)
    while p.a == 0:
        await p.exchange(p.frame([0xFF], s=p.node_a, check=1), **z)
    data = some(16)
    cocotb.start_soon(p.pause(1200))
    await p.exchange(p.frame(data), **q)
    await p.exchange(p.frame(data, s=p.node_a), **z)
    # 07 fails: four sendings, never acknowledged; wrong payloads meanwhile
    wrong = [dict(bits=p.frame([1, 2], s=1 - p.node_a), clocks=160), dict(bits=p.frame([3], s=1 - p.node_a), clocks=37),
             dict(bits=p.frame([4], s=1 - p.node_a, check=5)), dict(bits=p.frame([1, 0xFE], s=1 - p.node_a, check=0xFF))]
    while not (p.own and p.own.count == 3 and p.x.sending == 3):
        await p.exchange(**wrong[p.x.no % 4], deaf=True, **q)
    await p.exchange(p.frame(), deaf=True, **q)
    x = await p.exchange(p.frame([5], a=1 - p.a), deaf=True, stuck=1500, **q)
    assert x.sending == 4
    await p.exchange(p.frame([0x80, 0x7F]), **q)                    # P=0: the first good header after the failure
    await p.exchange(p.frame(), deaf=True, **z)                     # 09 FF with the same S again, because A did not move
    # 5 ms without a good header; the payload stays under way
    for k, gap in enumerate((690, 1000.5, 899, 1000.5, 1000.5)):
        await p.exchange(p.frame(a=1 - p.a, flags_xor=1 << 3 + k), **{**q, "gap": gap}, clocks=16)
    await p.exchange(p.frame(a=1 - p.a, hcheck_xor=1), **{**q, "gap": 700})
    return p


@cocotb.test()
@cocotb.parametrize(pace=["fast", "middle", "slow"])
async def right_node(dut, pace):
    p = await begin(dut, pace=pace, fault="")
    await tour(p)
    await p.finish()
    cocotb.log.info("%s: %d exchanges, the computer got %s", pace, p.x.no, hexa(p.pc.got))


# What the node does wrong on purpose (FAULTS of node_inv_fs.py), and how the message of the partner has to begin.
NOTICED = {"nd_late": "R2 ", "release_late": "section 3, point 5 (R1)", "zeros_behind": "R4 ", "a_stays": "R5 ",
           "repeat_reported": "R7 ", "ff_lost": "R8 ", "sum_256": "R9 ", "check_ignored": "R10 ",
           "damaged_repeat_silent": "R11 ", "stuck_late": "R12 ", "command_late": "R13 ", "s_toggles": "R14 ",
           "early_resend": "R15 ", "ack_lost_in_resend": "R16 ", "late_resend": "R17 ", "f1_early": "R18 ",
           "no_wait_after_failure": "R19 ", "e4_late": "R20 ", "ack_last": "R16 ", "full_queue_drops": "R6 "}


@cocotb.test()
@cocotb.parametrize(fault=list(NOTICED))
async def wrong_node(dut, fault):
    """The node breaks one statement on purpose. The partner has to notice it and to name this statement."""
    p = await begin(dut, pace="middle", fault=fault)
    try:
        await tour(p)
        await p.finish()
    except AssertionError as e:
        first = str(e).split("\n")[0]
        cocotb.log.info("%s: %s", fault, first)
        assert first.startswith(NOTICED[fault]), f"{fault} has to be noticed as {NOTICED[fault]}, but the message is: {first}"
        return
    raise AssertionError(f"the partner did not notice {fault}")
