# Tiltpair(inv_fp) 두 모형의 대화 시험: 칩 없이 상대 장치 모형과 노드 모형을 맞붙이고, 일부러 틀린 노드를 상대가 잡는지 확인
"""The partner and the node of Tiltpair talk on tb_wires.v, without the chip."""
import os
import sys
import types

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_fp import Node
from partner_inv_fp import *  # noqa: F403

EX1_REQUEST = ("0101010101010101010101010010011111110000000111110000000101010110101000000011001000110100010101100111100010"
               "0110101011110011011110111111000011")
EX1_ANSWER = ("01010101010101010101010100100111101000000101101000000111000110101111111010000000101111111010000000100000"
              "00100000001000000010000100000001100000001")
EX2_REQUEST = ("01010101010101010101010100100111111100001001111010000010101111000000100000010000000111000001000000011010000"
               "000101111000000010000000100000001000")
EX2_ANSWER = ("01010101010101010101010100100111010100010000000100000010100010000000100000001000000010000000100000001000000"
              "0100000001000000010000000100000001000000")


@cocotb.test()
async def arithmetic(dut):
    """The frame arithmetic of the partner against every number of the two examples."""
    assert crc11("11110000") == 0x336 and crc11("1111000000111100") == 0x2B5
    for bits, data in ((EX1_REQUEST, "F0 3C 02 B5 01 23 45 67 89 AB CD EF C3"), (EX1_ANSWER, "A0 5A 07 1A FF 00 FF 00 00 00 00 80 80"),
                       (EX2_REQUEST, "F1 3D 05 78 10 20 30 40 50 0F 00 00 00"), (EX2_ANSWER, "51 00 05 10 00 00 00 00 00 00 00 00 00")):
        want = list(bytes.fromhex(data))
        assert body(want[0], want[1], want[4:12]) == want, hexs(body(want[0], want[1], want[4:12]))
        assert frame(want)[0] == bits, f"\n{frame(want)[0]}\n{bits}"
        assert unframe(bits) == (want, None, None), unframe(bits)
    assert [len(b) for b in (EX1_REQUEST, EX1_ANSWER, EX2_REQUEST, EX2_ANSWER)] == [140, 145, 143, 147]


@cocotb.test()
async def first_talk(dut):
    """Example 1 on the wires, bare: one load, one request, one answer."""
    a, b = wires.start(dut)
    pc = wires.Computer()
    Node(b, pc)
    partner = Partner(a)
    pc.out += bytes.fromhex("5A FF 00 FF 00 00 00 00 80")
    await Timer(1000, "us")
    start, end = await partner.send(EX1_REQUEST)
    assert end - start == 21 * US, us(end - start)
    await Timer(400, "us")
    got = partner.answer(end, now())
    assert got, "no answer"
    dut._log.info(f"answer {us(got.start - end)} after the end, {got.troubles}, got {hexs(pc.got)}")
    assert got.bits == EX1_ANSWER and not got.troubles, got.troubles
    assert list(pc.got) == list(bytes.fromhex("61 3C 01 23 45 67 89 AB CD EF"))


def scene(dut, seed=1, **node):
    a, b = wires.start(dut)
    pc = wires.Computer()
    Node(b, pc, **node)
    return Scene(a, pc, now(), pc.raw, seed, dut._log, wake=drivers(dut))


@cocotb.test()
async def both_examples(dut):
    """Example 1 and example 2, byte by byte."""
    s = scene(dut)
    s.give(bytes.fromhex("5A FF 00 FF 00 00 00 00 80"))
    await s.fed()
    assert await s.new(0x3C, list(bytes.fromhex("01 23 45 67 89 AB CD EF"))) == "full"
    assert s.said == EX1_ANSWER
    assert await s.new(0x3D, list(bytes.fromhex("10 20 30 40 50 0F 00 00"))) == "empty"
    assert s.said == EX2_ANSWER
    assert await s.copy() == "same"
    assert list(s.pc.got) == list(bytes.fromhex("61 3C 01 23 45 67 89 AB CD EF 60 3D 10 20 30 40 50 0F 00 00"))
    await s.finish()


@cocotb.test()
@cocotb.parametrize(style=["plain", "early", "slow", "mixed"])
async def a_long_talk(dut, style):
    """Loads, repeats, wrong frames, restarts, short lows and a sleeping computer, with every style of a right node."""
    s = scene(dut, 5, style=style)
    for i in range(2):
        s.give(s.bytes(9))
    await s.fed(count=False)
    for bit, shake in ((149_700, "early"), (150_300, "random")):
        await s.new(bit=bit, shake=shake)
        await s.copy(bit=300_000 - bit, shake=shake)
        good = frame(body(REQUEST + 1 - s.seq, 0x12, s.bytes()))[0]
        await s.wrong(good[:60], 0xE1, "R20", "a frame that stops after 60 bits")
        await s.wrong(flip(good, 60), 0xE2, "R16", "a wrong header check", look=True)
        await s.wrong(good[:30], None, "R24", "a frame that stops in its start word")
        await s.short(5 * US, (0, 5000), (5000, 0), 3 * US)
        await s.sleep()
        await s.copy(0x33, s.bytes())
        await s.wake()
    await s.restart(look=True)
    await s.new(seq=1)
    await s.finish()


# ---- the tests of the chip on the node model, without the clock of the chip: fast enough to try many wrong nodes
OPTIONS, RUNNING = {}, []


async def start_node(dut):
    for job in RUNNING:                 # the node of the test before
        job.cancel()
    a, b = wires.start(dut)
    pc = wires.Computer()
    a.xfer = pc.raw
    RUNNING[:] = Node(b, pc, **OPTIONS).jobs + [pc.task]
    await Timer(50, "us")
    return a, pc


async def end_node(side, pc):
    pc.on = False


sys.modules["node"] = types.SimpleNamespace(start_node=start_node, end_node=end_node)
import test_inv_fp as chip  # noqa: E402


@cocotb.test()
@cocotb.parametrize(style=["plain", "early", "slow", "mixed"])
async def chip_tests_on_a_right_node(dut, style):
    """Every test of test_inv_fp.py passes on every style of a right node."""
    OPTIONS.clear()
    OPTIONS.update(style=style)
    total = 0
    for test in chip.TESTS:
        begin = now()
        await test(dut)
        total += now() - begin
        dut._log.info(f"TEST {test.__name__} {style}: {(now() - begin) / US / 1000:.3f} ms, together {total / US / 1000:.3f} ms")


#        what the node does wrong on purpose                 a test that has to notice it                   and with which statement
BUGS = [("starts the answer after 21 us",                   "the_two_examples",                             "R2"),
        ("starts the answer after 9 us",                    "the_two_examples",                             "R2"),
        ("reports before it answers",                       "a_slow_computer_a_long_restart_and_short_lows", "R2"),
        ("one change 20 ns late",                           "the_two_examples",                             "R3"),
        ("drives both wires high in one bit",               "the_two_examples",                             "R3"),
        ("releases a wire instead of driving it high",      "the_two_examples",                             "section 2"),
        ("releases the wires 1 us late",                    "the_two_examples",                             "R"),
        ("keeps N driven after its answer",                 "the_two_examples",                             "R1"),
        ("no stuffed bit at the end",                       "the_two_examples",                             "R6"),
        ("a stuffed bit does not count (tx)",               "the_two_examples",                             "R7"),
        ("sends 0xFF for a sum of 255",                     "loads_repeats_and_wrong_start_words",          "R9"),
        ("answers with sequence bit 0",                     "the_two_examples",                             "R10"),
        ("a part of a load counts",                         "parts_of_a_load_and_wrong_payload_checks",     "R12"),
        ("a load counts until the answer starts",           "loads_repeats_and_wrong_start_words",          "R12"),
        ("a load counts until the answer starts",           "parts_of_a_load_and_wrong_payload_checks",     "R12"),
        ("first bit 1 is a repeat",                         "loads_repeats_and_wrong_start_words",          "R13"),
        ("reports a repeat",                                "the_two_examples",                             "R14"),
        ("a repeat with other bytes is new",                "loads_repeats_and_wrong_start_words",          "R14"),
        ("a repeat uses a load that came since",            "loads_repeats_and_wrong_start_words",          "R14"),
        ("the next load overwrites the answer",             "loads_repeats_and_wrong_start_words",          "R14"),
        ("loses the last byte of a report",                 "the_two_examples",                             "R13"),
        ("reports after 330 us",                            "the_two_examples",                             "R"),
        ("does not compare the five zeros",                 "wrong_header_checks_and_kinds",                "R16"),
        ("looks at the high half of the kind only",         "wrong_header_checks_and_kinds",                "R17"),
        ("0xE2 before the end",                             "wrong_header_checks_and_kinds",                "R28"),
        ("a wrong frame uses up the load",                  "wrong_header_checks_and_kinds",                "R11"),
        ("takes 0xFF for 0x00",                             "parts_of_a_load_and_wrong_payload_checks",     "R18"),
        ("answers a wrong payload check",                   "parts_of_a_load_and_wrong_payload_checks",     "R18"),
        ("a wrong payload check changes the sequence bit",  "parts_of_a_load_and_wrong_payload_checks",     "R14"),
        ("a restart drops a part of a load",                "parts_of_a_load_and_wrong_payload_checks",     "R11"),
        ("drops an eighth equal bit",                       "eight_equal_bits_and_missing_ends",            "R19"),
        ("expects no stuffed bit at the end",               "eight_equal_bits_and_missing_ends",            "R"),
        ("a stuffed bit does not count (rx)",               "eight_equal_bits_and_missing_ends",            "R"),
        ("counts equal bits from the kind on (rx)",         "eight_equal_bits_and_missing_ends",            "R"),
        ("does not look at the end",                        "eight_equal_bits_and_missing_ends",            "R21"),
        ("0xE1 before the end",                             "eight_equal_bits_and_missing_ends",            "R28"),
        ("a wrong frame forgets the last answer",           "wrong_header_checks_and_kinds",                "R14"),
        ("a wrong frame forgets the last answer",           "equal_wires_and_frames_that_stop",             "R14"),
        ("a wrong frame drops a part of a load",            "parts_of_a_load_and_wrong_payload_checks",     "R11"),
        ("takes both wires low as a restart anywhere",      "loads_repeats_and_wrong_start_words",          "R24"),
        ("takes both wires low as a restart anywhere",      "equal_wires_and_frames_that_stop",             "R20"),
        ("loses the bytes that a slow computer does not take", "a_slow_computer_a_long_restart_and_short_lows", "R28"),
        ("reads P only",                                    "equal_wires_and_frames_that_stop",             "R20"),
        ("a short rest is enough",                          "equal_wires_and_frames_that_stop",             "R20"),
        ("the first fault in time wins",                    "several_faults_in_one_frame",                  "R22"),
        ("0xE1 for a wrong start word",                     "loads_repeats_and_wrong_start_words",          "R24"),
        ("0xE1 for eight equal bits after a wrong start word", "loads_repeats_and_wrong_start_words",       "R24"),
        ("hunts for the start word",                        "loads_repeats_and_wrong_start_words",          "R24"),
        ("looks at the first two bits of the start word only", "loads_repeats_and_wrong_start_words",       "R24"),
        ("a restart keeps the sequence bit",                "the_two_examples",                             "R13"),
        ("0xB0 before the end of the restart",              "the_two_examples",                             "R28"),
        ("a restart drops the load",                        "the_two_examples",                             "R11"),
        ("short lows add up",                               "the_two_examples",                             "R27"),
        ("restart after 4 us",                              "the_two_examples",                             "R27"),
        ("a low soon after a restart is another one",       "the_two_examples",                             "R27"),
        ("a short low drops the answer",                    "a_slow_computer_a_long_restart_and_short_lows", "R27"),
        ("a short rest is enough",                          "loads_repeats_and_wrong_start_words",          "R24"),
        ("samples 25 ns into each bit",                     "eight_equal_bits_and_missing_ends",            "R"),
        ("samples 125 ns into each bit",                    "eight_equal_bits_and_missing_ends",            "R"),
        ("samples 25 ns into each bit",                     "loads_repeats_and_wrong_start_words",          "R"),
        ("samples 125 ns into each bit",                    "loads_repeats_and_wrong_start_words",          "R")]


@cocotb.test()
@cocotb.parametrize(part=[0, 1, 2, 3])
async def the_partner_notices_a_wrong_node(dut, part):
    """Each wrong node breaks the test that looks for its mistake, with a message that names the statement."""
    missed = []
    for bug, name, statement in BUGS[part::4]:
        OPTIONS.clear()
        OPTIONS.update(bug=bug)
        Scene.enough = statement
        begin, said = now(), "nothing"
        try:
            await next(t for t in chip.TESTS if t.__name__ == name)(dut)
        except Broken as e:
            said = str(e)
        first = said.split("\n")[1] if "\n" in said else said
        good = any(names(line, statement) for line in said.split("\n") if line.startswith("["))
        dut._log.info(f"BUG {'noticed' if good else 'MISSED'} ({(now() - begin) / US / 1000:.1f} ms): {bug} | {name} | {first[:300]}")
        if not good:
            missed.append((bug, name, statement))
    Scene.enough = None
    assert not missed, missed
