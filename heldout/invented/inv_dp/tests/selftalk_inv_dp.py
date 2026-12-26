# 칩 없이 상대 모형과 노드 모형을 맞붙이는 시험: 두 예, 노드 시간의 양 끝, 틀린 프레임, 일부러 틀리는 노드를 상대가 잡는지
"""The two models of inv_dp talk on tb_wires.v. The node is right with the values at both ends of what the text allows, and wrong
on purpose in many ways, which the partner has to notice and to name."""
import re

import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_dp import Node
from partner_inv_dp import ACK, ASK, DATA, US, WRITE, Char, Talk, Wave, around_the_looks, as_text, characters

# the ends of what the text leaves to the node: the earliest and shortest, the latest and longest, and anything in between
EARLIEST = dict(gap=51.0, mark=25.0, space=363.0, wobble=-1.0, skew=-100, answer=200.0, release=26.0, look=0.3, end=18.0,
                report=0.0, take=0.0, choose=2.0, short=0.07, low_gap=30.1, eager=True, patient=True)
LATEST = dict(gap=53.0, mark=27.0, space=390.0, wobble=1.0, skew=100, answer=600.0, release=100.0, look=0.7, end=19.0,
              report=300.0, take=99.0, choose=100.0, decide=100.0, low_gap=41.9, first=129.9, closest=18.1, farthest=34.9,
              shortest=145.1, longest=223.9, doubt=35.0, late=True)
ANY = dict(gap=(51.0, 53.0), mark=(25.0, 27.0), space=(363.0, 390.0), wobble=(-1.0, 1.0), skew=60, answer=(200.0, 600.0),
           release=(26.0, 100.0), look=(0.3, 0.7), end=(18.0, 19.0), report=(0.0, 300.0), take=(0.0, 99.0), choose=(2.0, 100.0),
           decide=(-200.0, 100.0), low_gap=(30.1, 41.9), first=(100.0, 129.9), closest=(18.1, 20.0), farthest=(33.0, 34.9),
           shortest=(145.1, 150.0), longest=(217.0, 223.9), doubt=(0.0, 35.0))


async def meet(dut, **values):
    a, b = wires.start(dut)
    pc = wires.Computer()
    node = Node(b, pc, **values)
    await Timer(50, "us")
    return Talk(a, pc), node, pc


async def part(talk, node, pc):
    talk.close()
    node.stop()
    await pc.stop()


async def converse(talk):
    """A conversation in which every statement about the answers of the node matters."""
    desk = talk.desk
    await talk.write([0x0F, 0xA0], {0: 0x5A}, T=24.0, space=(17, 14), rule="R8, R9")
    desk.load([0x12, 0x34])
    desk.hurry(0xC3)
    await talk.ask(T=29.9)
    await talk.ask(T=25.0, empty="R12")
    desk.load([0x9A])
    desk.load([0x55, 0x4C])
    await talk.ask(T=22.1)
    await talk.ask(T=22.1)
    wave = Wave(characters(WRITE, [0x77], check=0x123), 23.0)
    await talk.wrong(wave, 1, wave.at(-1, 0), wave.E, "R13")
    await talk.write([], T=26.0)
    await talk.finish()


async def commands_at_bad_moments(talk):
    """A wrong byte that is complete 3 us after a stop bit has begun, one while the node sends, and an L behind a U that has to wait."""
    desk = talk.desk
    await talk.write([0x3C], T=29.9, exact=[(1, 3, lambda: desk.junk(0x00))], during=[(650, lambda: desk.junk(0xFF))])
    desk.hurry(0x11)
    desk.hurry(0x22)
    desk.load([0x33])
    await talk.ask(T=22.1)
    await talk.finish()


async def no_edge_0(talk):
    wave = Wave([], 24.0)
    wave.cut(wave.up + 1)
    wave.end = wave.up + 510 * US
    await talk.wrong(wave, 5, wave.up + 100 * US, wave.up + 130 * US, "code 05", follow=True)
    await talk.write([], T=24.0)
    await talk.finish()


async def late_start(talk):
    wave = Wave(characters(ASK), 24.0, space=(19.5,))
    await talk.wrong(wave, 2, wave.at(0, 18), wave.at(0, 19), "R14", bad=1)
    await talk.finish()


async def two_questions(talk):
    """In the first one every change inside the characters comes almost 0.3 T late, in the second one as much early: a look in between
    sees neither. After the second answer the partner waits: the node repeats nothing."""
    for late in (True, False):
        await talk.ask(empty="R10, section 4", **around_the_looks(23.5, late))
    await talk.finish(quiet=800)


# what the node does wrong, the statement that the partner must name, and the conversation in which it shows
MISTAKES = [
    (dict(mistake="drives at rest"), "R1", converse),
    (dict(gap=50.5), "R2", converse), (dict(gap=53.5), "R2", converse), (dict(mark=24.5), "R2", converse), (dict(mark=27.5), "R2", converse),
    (dict(bit=26.12), "R3", converse), (dict(wobble=1.3), "R3", converse),
    (dict(space=362.0), "R4", converse), (dict(space=391.0), "R4", converse),
    (dict(answer=195.0), "R5", converse), (dict(answer=605.0), "R5", converse),
    (dict(release=24.0), "R6", converse), (dict(release=102.0), "R6", converse), (dict(mistake="never releases"), "R6", converse),
    (dict(skew=200), "section 1", converse),
    (dict(report=450.0), "R8, R9", converse),
    (dict(end=14.5), "R8, R9", converse),
    (dict(mistake="wrong check"), "R8, R9", converse),
    (dict(mistake="header turned round"), "R23", converse),
    (dict(mistake="urgent byte late"), "R19", converse),
    (dict(mistake="answer kept"), "R12", converse),
    (dict(mistake="answers wrong frames"), "R13", converse),
    (dict(mistake="sends twice"), "never repeats", two_questions),
    (dict(mistake="reports after the look"), "order of their causes", commands_at_bad_moments),
    (dict(mistake="deaf while it sends"), "error 06", commands_at_bad_moments),
    (dict(mistake="waits for edge 0"), "code 05", no_edge_0),
    (dict(end=20.0), "R14", late_start), (dict(end=30.0), "R14", late_start),
    (dict(look=0.25), "section 4", two_questions), (dict(look=0.75), "section 4", two_questions),
]


@cocotb.test()
async def both_examples(dut):
    """Section 9, level by level and byte by byte."""
    talk, node, pc = await meet(dut)
    wave, f = await talk.write([0x31, 0xA5], {1: 0x7E}, T=23.0)
    assert as_text(wave.chars)[3:] == ["0 000010000010 1", "0 100011000000 1", "0 011111101111 1", "0 101001010000 1", "0 110000011001 1"]
    assert as_text(f.chars) == ["--", "1", "01010101", "0 000110000000 1", "0 101111010110 1"] and f.kind == ACK
    await talk.finish()
    assert bytes(pc.got) == bytes.fromhex("57 02 44 31 55 7E 44 A5 47")
    await part(talk, node, pc)
    talk, node, pc = await meet(dut)
    talk.desk.load([0x10, 0x20, 0x30])
    talk.desk.hurry(0xC4)
    await talk.desk.told()
    wave, f = await talk.ask(T=29.0, wait=1010)
    assert as_text(wave.chars) == ["--", "1", "01010101", "0 000100000000 1", "0 001101100001 1"]
    assert as_text(f.chars) == ["--", "1", "01010101", "0 001000000011 1", "0 001000111111 1", "0 000010000000 1", "0 000001000000 1",
                                "0 000011000000 1", "0 110101011111 1"] and f.kind == DATA
    await talk.finish()
    assert bytes(pc.got) == bytes.fromhex("4B 41 56 53")


@cocotb.test()
async def node_at_the_ends_of_its_times(dut):
    """A node that is as early, as late or as uneven as the text allows is right for the partner."""
    for values in (EARLIEST, LATEST, ANY):
        for conversation in (converse, commands_at_bad_moments, no_edge_0, late_start, two_questions):
            talk, node, pc = await meet(dut, **values)
            await conversation(talk)
            await part(talk, node, pc)


@cocotb.test()
async def wrong_frames(dut):
    """One frame for each error code and cause; the node refuses each of them, and handles the next one normally."""
    talk, node, pc = await meet(dut)
    good, ask = characters(WRITE, [0x31, 0xA5], {1: 0x7E}), characters(ASK)            # H P U P C, H C
    for code, chars, i, lo, hi in (
            (1, good[:4] + [Char("C", good[4].value ^ 1)], 4, 0, 14), (1, ask[:1] + [Char("C", 0)], 1, 0, 14),
            (3, good[:1] + [good[1].spoil(13, "0")] + good[2:], 1, 13, 13.7), (3, good[:1] + [good[1].spoil(0, "1")] + good[2:], 1, 0, 0.7),
            (3, good[:1] + [good[1].spoil(5, "+")] + good[2:], 1, 5, 5.7), (3, good[:1] + [good[1].spoil(5, "-")] + good[2:], 1, 5, 7.3),
            (3, good[:1] + [Char("P", 0x231)] + good[2:], 1, 10, 13.7), (3, good[:3] + good[2:], 3, 9, 13.7),
            (4, characters(ACK), 0, 1, 13.7), (4, characters(WRITE, n=65), 0, 1, 13.7), (4, characters(ASK, [0x00]), 0, 1, 13.7)):
        wave = Wave(chars, 24.0, space=(15,))
        await talk.wrong(wave, code, wave.at(i, lo), wave.at(i, hi), f"code {code}", bad=i, loose=lo == 13)
    wave = Wave(good[:2], 24.0)
    await talk.wrong(wave, 2, wave.at(-1, 18), wave.at(-1, 19), "R14", broken=True)
    wave = Wave(good, 24.0)
    wave.cut(wave.at(2, 6.5))
    await talk.wrong(wave, 2, wave.end + 30 * US, wave.end + 42 * US, "R15", bad=2, follow=True)
    wave = Wave(good, 24.0)
    wave.cut(wave.e0 - 10 * US)
    await talk.wrong(wave, (2, 5), wave.end, wave.end + 270 * US, "R15", bad=0, follow=True)
    wave = Wave(good, 24.0, steps=[24.0] * 4 + [35.0] + [24.0] * 3)
    await talk.wrong(wave, 5, wave.edge[4] + 33 * US, wave.e0 + 270 * US, "code 05", bad=0)
    wave = Wave(good, 24.0, high=130.0)
    await talk.wrong(wave, 5, wave.up + 100 * US, wave.up + 130 * US, "code 05", bad=0)
    await talk.write([0x96], T=24.0)
    await talk.finish()


@cocotb.test()
async def node_with_mistakes(dut):
    """The partner notices each mistake of the list, and names the statement."""
    missed = []
    for values, rule, conversation in MISTAKES:
        talk, node, pc = await meet(dut, **values)
        try:
            await conversation(talk)
            text = "nothing"
        except AssertionError as e:
            text = str(e)
        print(f"{str(values):44s} {rule:10s} -> {text[:150]}")
        if not re.search(rf"\b{rule}\b", text.split(":")[0]):
            missed.append((values, rule, text))
        await part(talk, node, pc)
    assert not missed, missed
