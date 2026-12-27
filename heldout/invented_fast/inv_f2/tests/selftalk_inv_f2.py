# Lamplight(inv_f2) 상대 장치 모형과 노드 모형을 칩 없이 맞붙이는 시험: 바른 대화, 틀린 틀, 일부러 틀린 노드 적발
"""The two models of Lamplight against each other on tb_wires.v, without the chip.

The partner has to be content with every node that keeps to the text, also with the slowest and the fastest one, and has to
notice each of the MISTAKES of the node model and name the statement that it breaks."""
import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_f2 import MISTAKES, Node
from partner_inv_f2 import *

SLOWEST = dict(answer_us=50, report_us=320, lost_us=2800, load_us=200, shelf=1, shake=15)
FASTEST = dict(answer_us=10, report_us=0, lost_us=2400, shake=-15)
# the statement that the partner has to name for each mistake of the node
NOTICED = {
    "late answer": "R4", "releases UP": "section 2", "slow bits": "R3", "answers the group": "R10", "modulo 256": "R9",
    "no fill bits": "R15", "own frames only": "R16", "wrong starts watch": "R24", "LOST again": "R21",
    "eats the LOAD": "R26", "waits for the rest": "R7", "takes the next": "R19", "watch before length": "R24",
}
assert NOTICED.keys() == MISTAKES.keys()


async def begin(dut, own=0x35, group=0x64, mask=0xE7, pause=0, seed=0, **node):
    a, b = wires.start(dut)
    pc = wires.Computer()
    watch = Watch(a, (dut.b_oe, dut.b_out))
    await Timer(1, "us")
    Node(b, pc, **node)
    await Timer(50, "us")
    p = Partner(a, pc, watch, seed)
    await p.setup(own, group, mask, pause)
    return p


async def talk(p):
    """Right and wrong frames; every mistake that has nothing to do with LOST shows here."""
    own, group, other = 0x35, 0x6C, 0x99
    data = p.rng.randbytes
    p.load(*data(4))
    p.load(0xFF, 0xFF, 0x01, 0x00)
    await p.send(frame(own, DATA, (0xFF, 0xFE, 0xFD, 0xFC)))
    await p.send(frame(own, DATA, data(4), pay=0x01), 3)
    await p.send(frame(own, DATA, data(4)))                     # the LOAD is still there
    await p.send(frame(group, DATA, data(4)))
    await p.send(frame(other, LIFE, pay=0xFF), 3)
    await p.send(frame(own, LIFE, head=0x0800), 2)
    await p.play(wave(frame(own, DATA)[:24]) + [(4890 * NS + t, level) for t, level in wave(frame(own, DATA, data(4)))], 1)
    p.load(*data(4), only=3)
    await p.send(frame(own, DATA, data(4)))                     # EMPTY: the LOAD is not complete
    await p.finish()


async def silence(p):
    """Right DATA for a slow computer, wrong frames, LOST, and more silence; then the node serves the partner again."""
    async with p.slow_computer():
        x = await p.send(frame(0x35, DATA, p.rng.randbytes(4)))
        await p.until(x.end + 800 * US)
    await p.send(frame(0x35, LIFE))                         # from here on LOST has to come in time again
    await p.send(frame(0x99, DATA, pay=0x10), 3)
    await p.send(frame(0x99, LIFE) + bits_of(0x00), 1)      # right but for a surplus byte
    await p.lost()
    await p.until(p.lost_at + 2900 * US)
    await p.send(frame(0x35, LIFE))
    await p.finish()


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def example_1(dut):
    p = await begin(dut)
    p.load(0x12, 0x34, 0x56, 0x78)
    x = await p.send(bits_of(*bytes.fromhex("AA AA D8 35 11 2B 01 A1 B2 C3 D4 EC")), at=p.zero + 400 * US, style=NORMAL)
    assert (x.answer.kind, x.answer.data) == (ANSWER, [0x12, 0x34, 0x56, 0x78])
    assert x.answer.changes == wave(bits_of(*bytes.fromhex("AA AA D8 00 33 AD 03 12 34 56 78 15")))
    await p.finish()
    assert p.pc.got == [0xD1, 0x35, 0xA1, 0xB2, 0xC3, 0xD4]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def example_2(dut):
    p = await begin(dut)
    await p.send(bits_of(*bytes.fromhex("AA AA D8 6C 11 8E 02 F0 0F 80 7F 00")), at=p.zero + 400 * US, style=NORMAL)
    x = await p.send(bits_of(*bytes.fromhex("AA AA D8 35 22 F5 06 00 00 00 00 00")), at=p.zero + 1000 * US, style=NORMAL)
    assert x.answer.changes == wave(bits_of(*bytes.fromhex("AA AA D8 00 22 94 05 00 00 00 00 00")))
    await p.lost()
    assert p.pc.got == [0xD1, 0x6C, 0xF0, 0x0F, 0x80, 0x7F, 0xD3]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def wrong_frames(dut):
    """Every verdict of section 9 with an address of every sort, and a good exchange after the six frames of each address."""
    p = await begin(dut, seed=1)
    data = p.rng.randbytes
    for address in 0x35, 0x74, 0xFF, 0x99:
        for bits, fault in ((frame(address, DATA, data(4))[:70], 1), (frame(address, DATA, data(4)) + bits_of(0xA5), 1),
                            (frame(address, LIFE, head=0x0400), 2), (frame(address, DATA, data(4), pay=0x02), 3),
                            (frame(address, EMPTY), 4), (frame(address, LIFE, start=0xD9), None)):
            await p.send(bits, fault)
        await p.send(frame(0x35, LIFE))
    await p.finish()


def right_node(name, node):
    async def test(dut):
        p = await begin(dut, seed=2, **node)
        await talk(p)
        await silence(p)
    return cocotb.test(timeout_time=30, timeout_unit="ms", name=name)(test)


def bad_node(name, mistake):
    async def test(dut):
        p = await begin(dut, seed=2, wrong=(mistake,))
        try:
            await (silence if NOTICED[mistake] in ("R21", "R24") else talk)(p)
        except Broken as broken:
            cocotb.log.info(f"The node {MISTAKES[mistake]}. The partner: {broken}")
            assert NOTICED[mistake] in str(broken).split(":")[0], f"the partner does not name {NOTICED[mistake]}: {broken}"
        else:
            raise AssertionError(f"the partner has not noticed that the node {MISTAKES[mistake]}")
    return cocotb.test(timeout_time=30, timeout_unit="ms", name=name)(test)


the_slowest_node = right_node("the_slowest_node", SLOWEST)
the_fastest_node = right_node("the_fastest_node", FASTEST)
for _mistake in MISTAKES:
    _name = "bad_node_" + _mistake.replace(" ", "_")
    globals()[_name] = bad_node(_name, _mistake)
