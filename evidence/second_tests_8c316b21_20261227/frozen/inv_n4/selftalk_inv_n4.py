# Tessel-4 두 모형(상대 장치와 노드)을 칩 없이 tb_wires.v 위에서 맞붙이는 시험: 예제, 틀린 프레임, 일부러 틀린 노드
"""The partner of partner_inv_n4.py and the node of node_inv_n4.py talk with each other, without the chip."""
import random

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_n4 import STYLES, Node
from partner_inv_n4 import OK, SILENT, US, Book, Partner, Say, crc5, frame_bytes, nibbles_of, now, right, table_order

EX1 = [0x01, 0x13] + list(range(0x10, 0x23))
EX1_WIRES = bytes.fromhex("13 00 07 10 18 20 11 19 21 12 1A 22 13 1B 14 1C 15 1D 16 1E 17 1F DC")
EX2 = [0x01, 0x03, 0xFF, 0x80, 0x7F]
EX2_WIRES = bytes.fromhex("03 01 19 FF 80 7F 00")


async def talk(dut, plan, *sends, node=None, **knobs):
    """One conversation: the commands `sends` are sent at once, the partner answers after `plan`. Returns partner and book."""
    a, b = wires.start(dut)
    await Timer(1, "us")
    pc = wires.Computer()
    partner = Partner(a, plan)
    book = Book(pc, pc.raw, partner, now())
    (node or Node)(b, pc, **knobs)
    book.send(*sends)
    await book.done()
    book.judge()
    await pc.stop()
    return partner, book


def clean(partner):
    assert not partner.faults, "\n" + str(partner.faults)


@cocotb.test()
async def examples(dut):
    """Both examples of section 9, byte by byte."""
    partner, book = await talk(dut, [right(3), SILENT, right(1)], EX1, EX2)
    clean(partner)
    assert [bytes(a.frame) for a in partner.attempts] == [EX1_WIRES, EX2_WIRES, EX2_WIRES]
    assert book.pc.got == [0x10, 0x01, 0x10, 0x02], book.pc.got
    assert partner.delivered == [EX1[2:], EX2[2:]]
    assert [a.slots for a in partner.attempts] == [51, 35, 17]


def mixed(seed):
    """A list of commands with good, bad and empty ones, and a plan in which attempts fail in every way."""
    rng = random.Random(seed)
    sends = [EX1, [0x02], [0x01, 0x00], EX2, [0x01, 0x41], [0x01, 1, 0xAA], [0xFF], [0x01, 2, 0xFF, 0xFF], [0x01, 9, *range(9)],
             [0x01, 1, 0], [0x01, 17, *(rng.randrange(256) for _ in range(17))]]
    plan = [right(20, on=300, off=1500), Say({4: 0x6}), Say({4: 0xE}), right(1, on=1500, off=300),   # EX1; EX2: wrong, wrong, right
            SILENT, Say({20: 0x9}), Say({1: 0x1}, spread=60), Say({0: 0x6, 2: 0x7, 3: OK}),          # fails four times
            right(2, spread=60, on=1500, order=(3, 1, 0, 2)), right(3, on=300, spread=60), Say({2: OK, 3: 0x0, 4: 0x3}), right(19)]
    return sends, plan


@cocotb.test()
@cocotb.parametrize(style=list(STYLES))
async def styles(dut, style):
    """Nodes that keep to the text in very different ways: the partner finds nothing."""
    sends, plan = mixed(1)
    partner, book = await talk(dut, plan, *sends, style=style)
    clean(partner)
    assert book.pc.got == [0x10, 1, 0x1F, 2, 0x1F, 0, 0x10, 3, 0x1F, 0x41, 0x11, 4, 0x1F, 0xFF, 0x10, 1, 0x10, 1, 0x10, 1, 0x10, 1]
    blocks = [EX1[2:], EX2[2:], [0xAA], [0xFF, 0xFF], list(range(9)), [0], sends[-1][2:]]
    assert partner.delivered == blocks, partner.delivered


def swap(i, x):
    """Spoils a frame: nibble i becomes x (or is changed by the function x)."""
    def spoil(nibbles):
        out = list(nibbles)
        out[i] = x(out[i]) if callable(x) else x
        return out
    return spoil


def redo(length=None, seq=None, crc=None):
    """Spoils the header of a frame but keeps the CRC right for it, unless `crc` is given."""
    def spoil(nibbles):
        n, s = nibbles[0] | nibbles[1] << 4 if length is None else length, nibbles[2] if seq is None else seq
        c = crc5(n, s) if crc is None else crc
        return nibbles_of([n, s, c]) + nibbles[6:]
    return spoil


WRONG_FRAMES = dict(
    len_0=redo(length=0), len_65=redo(length=65), len_255=redo(length=255), len_short=redo(length=2), seq_2=redo(seq=2), seq_81=redo(seq=0x81),
    crc_bit0=swap(4, lambda x: x ^ 1), crc_bit4=swap(5, lambda x: x ^ 1), crc_bit5=swap(5, lambda x: x | 2), crc_bit7=swap(5, lambda x: x | 8),
    payload=swap(6, lambda x: x ^ 8), sum_low=swap(12, lambda x: x ^ 1), sum_high=swap(13, lambda x: x ^ 8),
    sum_ff=lambda x: x[:12] + [15, 15])


@cocotb.test()
@cocotb.parametrize(kind=list(WRONG_FRAMES))
async def wrong_frames(dut, kind):
    """The partner never answers a frame that is not good, and delivers nothing (section 6)."""
    partner, book = await talk(dut, [right(1)] * 5, [0x01, 0x03, 0xFF, 0x80, 0x81], spoil=WRONG_FRAMES[kind])
    assert book.pc.got == [0x11, 0x04], book.pc.got
    assert [a.outcome for a in partner.attempts] == ["bad"] * 4 and not partner.delivered, partner.attempts[0].why
    assert partner.faults, "the book must notice the spoilt frame"
    cocotb.log.info("%s: %s\n%s", kind, partner.attempts[0].why, partner.faults)


async def pieces(dut):
    """A partner, and a node that sends nothing by itself: the test calls its _slot() and _attempt()."""
    a, b = wires.start(dut)
    await Timer(1, "us")
    partner = Partner(a)
    node = Node(b, wires.Computer(), style="plain")
    await Timer(1100, "us")
    return partner, node


@cocotb.test()
async def cut_frame(dut):
    """A pause of 20 us or more inside a frame discards it; the next rising edge is slot 1 of a new frame (section 6)."""
    for gap in (20 * US, 25 * US, 60 * US):
        partner, node = await pieces(dut)
        good = nibbles_of(frame_bytes([1, 2, 3], 0))
        start = now()
        for x in good[:9]:
            await node._slot(start, [x >> i & 1 for i in range(4)])
            start = node.fall + 5000
        await node._data([None] * 4)
        assert await node._attempt(good, node.fall + gap), f"no answer to the frame after a pause of {gap} ns"
        assert partner.delivered == [[1, 2, 3]] and len(partner.attempts) == 2, partner.attempts
        assert "R2" in str(partner.faults), "the partner must notice the pause"
        for task in (partner.task, partner.idle_task, node.task):
            task.cancel()
        await Timer(1, "us")


@cocotb.test()
async def ignored_clocks(dut):
    """After a frame that is not good the partner ignores a good one that follows without a pause of 20 us (section 6)."""
    partner, node = await pieces(dut)
    good, bad = nibbles_of(frame_bytes([7, 8], 0)), nibbles_of([2, 0, 0, 7, 8, 15])
    assert not await node._attempt(bad, now())
    assert not await node._attempt(good, node.fall + 15 * US), "the partner answered although CK was not low for 20 us"
    assert not partner.delivered
    assert await node._attempt(good, node.fall + 30 * US) and partner.delivered == [[7, 8]]


@cocotb.test()
async def memory(dut):
    """A repeat is answered but not delivered; after 500 us with CK low nothing is remembered (section 6)."""
    partner, node = await pieces(dut)
    good = nibbles_of(frame_bytes([9], 0))
    for pause, count in ((30, 1), (100, 1), (499, 1), (500, 2), (600, 3)):
        assert await node._attempt(good, node.fall + pause * US), "a good frame is always answered"
        assert len(partner.delivered) == count, f"after a pause of {pause} us: {partner.delivered}"


BLOCKS = [[1, 3, 0x12, 0x80, 0x6D], [1, 1, 0xA5], [1, 9, *range(0x30, 0x39)]]
FAIL, WRONG_ALL = [SILENT] * 4, [Say({2: 0x3})] * 4
# name: what the node does wrong, the plan of the partner, the commands, the statement that must be named first
WRONG_NODES = dict(
    ck_high_long=(dict(high=5120), [], BLOCKS, "R2"), ck_low_short=(dict(low=4880), [], BLOCKS, "R2"),
    data_early=(dict(change=780), [], BLOCKS, "R3"), data_late=(dict(change=1220), [], BLOCKS, "R3"),
    first_early=(dict(first_change=400), [], BLOCKS, "R3"), spread=(dict(spread=120), [], BLOCKS, "R3"),
    release_early=(dict(release=500), [], BLOCKS, "R3"), release_late=(dict(release=1400), [], BLOCKS, "R8"),
    keeps_ones=(dict(wrong={"keeps_ones"}), [], [[1, 1, 0xF0]], "R8"), ones_open=(dict(wrong={"ones_open"}), [], BLOCKS, "section 2"),
    ones_at_rest=(dict(wrong={"ones_at_rest"}), [], BLOCKS, "R1"),
    high_first=(dict(wrong={"high_first"}), [], BLOCKS, "R4"), mirror=(dict(wrong={"mirror"}), [], BLOCKS, "R4"),
    crc_start=(dict(crc0=0), [], BLOCKS, "R5"), crc_poly=(dict(poly=0x05), [], BLOCKS, "R5"),
    rows=(dict(wrong={"rows"}), [], BLOCKS[2:], "R6"), short_row=(dict(wrong={"short_row"}), [], [[1, 10, *range(10)]], "R6"),
    sum_256=(dict(modulo=256), [], BLOCKS, "R7"), sum_ff=(dict(wrong={"sum_ff"}), [], [[1, 2, 0x80, 0x7F]], "R7"),
    any_answer=(dict(wrong={"any_answer"}), [Say({1: 0x9})], BLOCKS, "R11"), window_19=(dict(window=19), FAIL, BLOCKS, "R13"),
    w20_missed=(dict(window=19), [right(20)], BLOCKS, "R13"), window_21=(dict(window=21), FAIL, BLOCKS, "R13"),
    no_closing=(dict(closing=0), [], BLOCKS, "R12"), two_closing=(dict(closing=2), [], BLOCKS, "R12"),
    no_close_w20=(dict(wrong={"no_close_w20"}), [right(20)], BLOCKS, "R12"),
    turn_read=(dict(wrong={"turn_read"}), [Say({0: OK, 1: OK})] * 4, BLOCKS, "R12"),
    last_counts=(dict(wrong={"last_counts"}), [Say({2: OK, 3: 0x1})], BLOCKS, "R9"),
    late_read=(dict(wrong={"late_read"}), [Say({21: OK})], BLOCKS, "R14"),
    resend_soon=(dict(resend=29_000), [SILENT], BLOCKS, "R14"), resend_late=(dict(resend=101_000), [SILENT], BLOCKS, "R14"),
    resend_seq=(dict(wrong={"resend_seq"}), [SILENT], BLOCKS, "R14"), resend_payload=(dict(wrong={"resend_payload"}), [SILENT], BLOCKS, "R14"),
    three=(dict(attempts=3), FAIL, BLOCKS, "R14"), five=(dict(attempts=5), FAIL + [SILENT], BLOCKS, "R15"),
    keeps_seq=(dict(wrong={"keeps_seq"}), FAIL, BLOCKS, "R18"), bad_inverts=(dict(wrong={"bad_inverts"}), [], [[2], BLOCKS[0]], "R18"),
    gap_30=(dict(gap_failed=30_000), WRONG_ALL, BLOCKS, "R19"), bad_resets=(dict(wrong={"bad_resets_gap"}), FAIL, [BLOCKS[0], [2], BLOCKS[1]], "R19"),
    n_64=(dict(top=63), [], [[1, 64, *range(64)]], "R20"), n_65=(dict(top=65), [], [[1, 65, *range(65)]], "R20"),
    command_81=(dict(wrong={"loose_command"}), [], [[0x81]], "R21"),
    boot=(dict(boot=900_000), [], BLOCKS, "R22"), start_late=(dict(start=520_000), [], BLOCKS, "R22"),
    report_late=(dict(report=580_000, apart=True), [], BLOCKS[:1], "R23"), bad_late=(dict(report_bad=580_000), [], [[7]], "R23"),
    bad_waits=(dict(wrong={"bad_waits"}), [], [[7]], "R23"))


@cocotb.test()
@cocotb.parametrize(name=list(WRONG_NODES))
async def wrong_nodes(dut, name):
    """A node that breaks one statement on purpose: the partner or the book names it."""
    knobs, plan, sends, rule = WRONG_NODES[name]
    partner, _ = await talk(dut, plan, *sends, **knobs)
    cocotb.log.info("%s:\n%s", name, partner.faults)
    first = min(partner.faults, key=lambda f: f[0])[1] if partner.faults else "nothing"
    assert first == rule, f"the first fault must be {rule}, it is {first}:\n{partner.faults}"
