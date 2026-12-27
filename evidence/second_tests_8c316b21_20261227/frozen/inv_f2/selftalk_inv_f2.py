# Lamplight(inv_f2) 상대 장치 모형과 노드 모형을 칩 없이 맞붙이는 시험: 맞는 대화, 틀린 프레임, 일부러 틀린 노드
"""Each test lets Partner and Node talk on tb_wires.v. wrong_node() runs a talk with a node that breaks one thing on purpose and asks
that the partner names the broken statement."""
import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_f2 import Node
from partner_inv_f2 import DATA, LIFE, US, Frame, Partner, bits_of, frame_bits, now

OWN, GROUP, MASK = 0x35, 0x64, 0xE7


async def meet(dut, **node):
    """The two models on the wires. The node starts now, so it may release UP for 50 us."""
    a, b = wires.start(dut)
    await Timer(1, "ns")
    p = Partner(a, wires.Computer(), wake=[dut.b_oe], drives_from=now() + 50 * US)
    p.node = Node(b, p.pc, **node)
    await Timer(60, "us")
    await p.setup(OWN, GROUP, MASK)
    return p


@cocotb.test()
async def example_1(dut):
    p = await meet(dut)
    p.load(0x12, 0x34, 0x56, 0x78)
    await p.send(Frame(OWN, DATA, [0xA1, 0xB2, 0xC3, 0xD4]))
    await p.finish()
    assert list(p.pc.got) == [0xD1, 0x35, 0xA1, 0xB2, 0xC3, 0xD4]


@cocotb.test()
async def example_2(dut):
    p = await meet(dut)
    await p.send(Frame(0x6C, DATA, [0xF0, 0x0F, 0x80, 0x7F]))
    await p.send(Frame(OWN, LIFE), at=p.t0 + 1000 * US)
    await p.lost()
    await p.finish()
    assert list(p.pc.got) == [0xD1, 0x6C, 0xF0, 0x0F, 0x80, 0x7F, 0xD3]


def wrong_frames():
    d = [1, 2, 3, 4]
    return [Frame(OWN, DATA, d, 1, "DATA cut after bit 23", cut=23), Frame(OWN, DATA, d, 1, "DATA cut after bit 60", cut=60),
            Frame(OWN, DATA, d, 1, "DATA cut in a low half", cut=64, low=3000), Frame(OWN, DATA, d, 1, "DATA and a surplus byte", more=bits_of([0x5A])),
            Frame(OWN, DATA, d, 1, "DATA and a late low", lows=[(900, 965)]), Frame(OWN, DATA, d, 2, "DATA with a wrong header check", header=0x12A),
            Frame(OWN, DATA, d, 2, "DATA with a fill bit 1", header=0x92B), Frame(OWN, DATA, d, 3, "DATA with a wrong payload check", check=11),
            Frame(OWN, DATA, [0] * 4, 3, "DATA with FF for 00", check=0xFF), Frame(OWN, 0x33, d, 4, "kind 33"),
            Frame(OWN, DATA, d, None, "DATA with a wrong start word", start=0xD9), Frame(OWN, DATA, d, None, "DATA cut after bit 22", cut=22),
            Frame(OWN, DATA, d, 3, "DATA with a wrong payload check and a right frame 1.5 us later", check=11, then=(1500, Frame(OWN, DATA, d)))]


async def all_wrong_frames(p):
    p.load(9, 8, 7, 6)
    for n, f in enumerate(wrong_frames()):
        await p.send(f)
        await p.send(Frame(OWN, LIFE, [n, 0, 255, 1]))
    await p.send(Frame(OWN, DATA, [1, 1, 2, 3]))                   # the LOAD is still ready
    await p.finish()


@cocotb.test()
async def wrong_frames_and_good_ones(dut):
    await all_wrong_frames(await meet(dut))


@cocotb.test()
async def the_slowest_node(dut):
    """It takes SETUP only 390 us after its last byte, and the first byte of the LOAD 990 us after that."""
    await all_wrong_frames(await meet(dut, answer=50, report=318, err="late", take=990, release=49, begin=390))


@cocotb.test()
async def the_fastest_node(dut):
    await all_wrong_frames(await meet(dut, answer=10, report=0, err="early", late="empty"))


async def wrong_node(dut, bug, rule, talk, **node):
    """The node does one thing wrong; the partner has to say so, with this statement in front."""
    p = await meet(dut, bugs=[bug], **node)
    try:
        await talk(p)
    except AssertionError as e:
        assert any(x.startswith(rule) for x in p.breaches), f"{bug}: the partner names another statement than {rule}: {e}"
        cocotb.log.info(f"{bug}: noticed: {e}")
        return
    raise AssertionError(f"{bug}: the partner did not notice it")


async def two_datas(p):
    p.load(0xFF, 0xFF, 0xFF, 0xFF)
    await p.send(Frame(OWN, DATA, [1, 2, 3, 4]))
    await p.send(Frame(0x74, DATA, [5, 6, 7, 8]))
    await p.send(Frame(OWN, DATA, [1, 2, 3, 4]))
    await p.finish()


async def silence(p):
    await p.send(Frame(OWN, LIFE))
    await p.send(Frame(OWN, DATA, [1, 2, 3, 4], 3, "DATA with a wrong payload check", check=11), at=p.now_us(1200))
    await p.lost()
    await p.finish()


for bug, rule, talk in [("answers_twice", "R1", two_datas), ("sends_ff", "R2", two_datas), ("change_off", "R3", two_datas), ("load_stays", "R7", two_datas),
                        ("group_is_answered", "R10", two_datas), ("up_released_after", "R1 / section 2", two_datas), ("fill_ignored", "R15", all_wrong_frames),
                        ("short_window", "R14", all_wrong_frames), ("no_2us_rest", "R19", all_wrong_frames), ("wrong_uses_load", "R6", all_wrong_frames),
                        ("wrong_restarts_watch", "R21", silence), ("lost_repeats", "R21", None)]:
    def make(bug=bug, rule=rule, talk=talk):
        async def test(dut):
            await wrong_node(dut, bug, rule, talk or silence_twice)
        test.__name__ = test.__qualname__ = f"wrong_node_{bug}"
        return cocotb.test()(test)
    globals()[f"wrong_node_{bug}"] = make()


@cocotb.test()
async def wrong_node_late_report(dut):
    """The computer would get these reports within the 80 us that its slow looks need; the node's queue shows that they are late."""
    await wrong_node(dut, "WRONG 335 us after the frame", "R20", all_wrong_frames, report=335)


@cocotb.test()
async def wrong_node_late_lost(dut):
    await wrong_node(dut, "LOST 2820 us after the frame", "R21", silence, lost=2820)


async def silence_twice(p):
    await p.send(Frame(OWN, LIFE))
    await p.lost()
    await p.quiet(now() + 2900 * US)
    await p.finish()
