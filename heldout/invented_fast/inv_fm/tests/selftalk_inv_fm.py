# 상대 장치 모형과 노드 모형을 칩 없이 맞붙여, 옳은 노드는 통과하고 일부러 틀린 노드는 걸리는지 보는 시험
"""Partner against node on tb_wires.v, without the chip: ./run selftalk selftalk_inv_fm

numbers_of_the_text  the worked numbers of the text, for the two models separately
example_1, _2        sections 11 and 12, byte by byte
right_node           every style of a node that keeps to the text meets all three kinds of traffic without a complaint
wrong_...            nodes that do one thing wrong each (WRONG in node_inv_fm.py) meet the same traffic, and the partner
                     has to name the statement that they break"""
import random

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_fm import STYLES, WRONG, Node
from partner_inv_fm import US, Answer, Partner, check, command, hexa, mix, now


class Computer(wires.Computer):
    """The computer of the bench. Only take() looks every 400 ns instead of 40: that makes the simulation five times faster."""

    async def take(self):
        while not self._in:
            await Timer(400, "ns")
        return self._in.pop(0)


async def begin(dut, style="plain", wrong=None, on_for=0):
    """The partner looks at the wires before the node starts."""
    side, node_side = wires.start(dut)
    await Timer(1, "us")
    partner = Partner(side, seed=1, enables=dut.b_oe)
    partner.watch()
    await Timer(1, "us")
    pc = Computer()
    partner.node = Node(node_side, pc, style, wrong)
    partner.attach(pc, pc.raw, now(), on_for)
    return partner


def order(p, rng, n, **answer):
    p.data_answers.append(Answer(**answer))
    return command(n, rng.randrange(0x8000), rng.randbytes(n))


async def sign(p, **answer):
    p.sign_answers.append(Answer(**answer))
    return await p.exchanges(len(p.log) + 1)


async def early_commands(p):
    """Commands that come early; every wrong partner frame is followed by a right one."""
    rng, data = random.Random(3), []
    for n, answer in ((3, {}), (24, dict(delay=25, release=75)), (24, dict(quiet=0)), (1, {}), (2, dict(flip=(("header", 0),))),
                      (1, dict(delay=5)), (2, dict(flip=(("header", 9),))), (1, dict(loss=1, deaf=True)), (2, dict(loss=1)),
                      (3, dict(loss=1, flip=(("payload", 23),))), (5, {}), (1, dict(flip=(("check", 7),))), (1, {}), (2, dict(stuck=0)),
                      (1, {}), (20, dict(quiet=100)), (1, {}), (2, dict(late=1)), (2, {})):
        data += order(p, rng, n, **answer)
    await p.burst(data)
    await p.finish()


async def signs_of_life(p):
    """The third missing sign in a row is told, a right frame starts the count anew, and a command that stops holds them off."""
    rng = random.Random(4)
    await p.burst(order(p, rng, 2, loss=0))
    await p.all_served()
    await sign(p, loss=1, deaf=True)
    await sign(p, loss=1)
    await sign(p, quiet=0)
    two = await sign(p, loss=1, flip=(("check", 3),))
    period = (await sign(p)).t0 - two.end                       # right: the count starts anew
    await sign(p, flip=(("header", 0),))
    await p.burst(order(p, rng, 1, flip=(("payload", 0),)))
    await p.all_served()
    last = await sign(p, stuck=0)
    stopped = order(p, rng, 2, quiet=0)
    async with p.pc.lock:                                       # the first byte comes 25 us before the next sign is due
        await p.pause((last.end + period - 30 * US - now()) / US)
        await p.feed(stopped[:1], room=4)
    await p.pause(3100)
    await p.all_taken()
    for byte in stopped[1:]:
        await p.burst([byte])
        await p.pause(120)
    await p.all_served()
    for answer in (dict(quiet=0), dict(late=1), dict(quiet=0), dict(quiet=0)):
        await sign(p, **answer)
    await p.burst(order(p, rng, 1))
    await p.all_served()
    for _ in range(4):
        last = await sign(p, quiet=0)
    data = order(p, rng, 2)
    async with p.pc.lock:                                       # 11 us before the next sign is due: it may still go ahead
        await p.pause((last.end + period - 16 * US - now()) / US)
        await p.feed(data[:1], room=4)
    await p.pause(30)
    await p.burst(data[1:])
    await p.finish()


async def slow_computer(p):
    """The computer stops taking bytes while commands go on, then takes single ones."""
    rng = random.Random(5)
    await p.burst(order(p, rng, 24) + order(p, rng, 2, loss=1) + order(p, rng, 1, quiet=0))
    async with p.hold():
        rest = await p.feed(order(p, rng, 2), take=False, us=300)
        await p.pause(1200)
        for _ in range(3):
            await p.take_one()
            await p.pause(50)
    await p.burst(rest)
    await p.finish()


async def notices(dut, group, traffic):
    """Every wrong node of the group has to be found, with the statement that it breaks."""
    missed = []
    for name, (statements, _) in WRONG.items():
        if statements.split("/")[0] not in group:
            continue
        p = await begin(dut, wrong=name)
        try:
            for part in traffic:
                await part(p)
            missed.append(f"{name} breaks {statements}, and the partner has not noticed")
        except AssertionError as error:
            dut._log.info(f"{name} breaks {statements}. The partner: {error}")
            if not set(str(error).split(" broken")[0].split(" and ")) & set(statements.split("/")):
                missed.append(f"{name} breaks {statements}, but the partner says: {error}")
        p.node.stop()
        await p.pc.stop()
    assert not missed, "; ".join(missed)


@cocotb.test()
async def numbers_of_the_text(dut):
    node = Node.__new__(Node)
    for crc, stream in ((check, mix), (node.check, node.mixed)):
        assert [crc([0x12]), crc([0x12, 0x34]), crc(b"123456789")] == [0xC0, 0x20, 0xF4]
        assert crc([0, 0]) == 0x3C and crc([0x92, 0x34]) == 0x3F
        assert [n for n in range(41) if crc([0xFF] * (n + 2)) == 0xFF] == [29], "a frame of ones"
        for start, data, wire, last in ((0x2A5C, "48 69 21", "1C D0 BB", 0x7F), (0x51C3, "52 75 6E", "F1 F2 DF", 0x9C)):
            data, wire = list(bytes.fromhex(data)), list(bytes.fromhex(wire))
            assert stream(start, data) == wire and stream(start, wire) == data and stream(0, data) == data
            assert crc([start >> 8, start & 0xFF] + wire) == last
    rng = random.Random(9)
    for _ in range(50):
        start, data = rng.randrange(0x8000), list(rng.randbytes(24))
        assert mix(start, data) == node.mixed(start, data) and check(data) == node.check(data)


@cocotb.test()
async def example_1(dut):
    p = await begin(dut)
    p.data_answers.append(Answer(loss=0, start=0x51C3, payload=[0x52, 0x75, 0x6E]))
    p.pc.out += [0x03, 0x2A, 0x5C, 0x48, 0x69, 0x21]
    x = await p.exchanges(1)
    assert (hexa(x.node), hexa(x.partner)) == ("2A 5C 1C D0 BB 7F", "51 C3 F1 F2 DF 9C")
    await p.finish()
    assert p.pc.got == [0x03, 0x52, 0x75, 0x6E]


@cocotb.test()
async def example_2(dut):
    p = await begin(dut, on_for=10000)
    x = await sign(p, start=0x1234)
    assert (hexa(x.node), hexa(x.partner)) == ("00 00 3C", "92 34 3F")
    await p.finish()
    assert p.pc.got == [0xE3]


@cocotb.test()
@cocotb.parametrize(style=list(STYLES))
async def right_node(dut, style):
    p = await begin(dut, style)
    for part in (early_commands, signs_of_life, slow_computer):
        await part(p)


@cocotb.test()
async def wrong_on_the_wires(dut):
    await notices(dut, ("section 2", "R1", "R2", "R3", "R4", "R5"), (early_commands, signs_of_life))


@cocotb.test()
async def wrong_frames(dut):
    await notices(dut, ("R6", "R7", "R8"), (early_commands,))


@cocotb.test()
async def wrong_exchanges_and_reports(dut):
    group = ("section 9", "R11", "R12", "R13", "R14", "R15", "R16", "R25", "R26", "R27")
    await notices(dut, group, (early_commands, slow_computer, signs_of_life))


@cocotb.test()
async def wrong_signs_of_life(dut):
    await notices(dut, ("R17", "R18", "R19", "R20", "R21", "R22", "R23", "R24"), (signs_of_life, early_commands))
