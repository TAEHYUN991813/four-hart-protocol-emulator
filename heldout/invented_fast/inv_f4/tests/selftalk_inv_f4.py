# 지어낸 버스 Quadrille(inv_f4)의 상대 모형과 노드 모형을 칩 없이 맞붙여 두 모형을 서로 확인하는 시험
"""The partner (side a) and the node model (side b) talk on tb_wires.v.

  the_examples           both examples of the text: every byte, every nibble on the wires, every time
  wrong_node_frames      node frames that are bad for the partner: it stays silent, and says which statement was broken
  count_window           the partner's limits for Count up to 65535, without waiting for it
  right_node_<pace>      nodes that keep to the text, from the fastest to the slowest: the partner finds nothing
  wrong_node_<fault>     every entry of FAULTS: the partner notices it and names the statement"""
import cocotb
from cocotb.triggers import Timer
from node_inv_f4 import FAULTS, PACES, Node
from partner_inv_f4 import (US, Frame, Partner, broken_off, crc, frame, good, inverted, late, now, other_kind, other_s, silent)
from wires import Computer, start


async def talk(dut, *way, **how):
    a, b = start(dut)
    await Timer(1, "us")                        # the wires still show the end of the test before
    p, pc = Partner(a, wake=(dut.b_oe, dut.b_out)), Computer()
    Node(b, pc, *way, **how)
    p.begin(pc, now(), pc.raw)
    return p


def bytes_of(line):
    return list(bytes.fromhex(line.replace("|", "")))


# The frames of section 12: the times of the fall and the rise of FR, the bytes, the row "nibble"
EXAMPLES = [
    (100.00, 101.54, "60 | FF FF | E2 89", "0  6  F  F  F  F  2  E  9  8"),
    (132.04, 133.58, "50 | 1E 00 | 71 15", "0  5  E  1  0  0  1  7  5  1"),
    (1102.00, 1104.38, "31 | E8 03 | 12 34 56 | 51 E5", "1  3  8  E  3  0  2  1  4  3  6  5  1  5  5  E"),
    (1134.88, 1136.42, "FF | FF FF | FF FF", "F  F  F  F  F  F  F  F  F  F"),
    (1186.42, 1188.80, "31 | 3C 04 | 12 34 56 | 8C 4B", "1  3  C  3  4  0  2  1  4  3  6  5  C  8  B  4"),
    (1219.30, 1220.84, "51 | 5D 04 | 78 34", "1  5  D  5  4  0  8  7  4  3"),
]


@cocotb.test()
async def the_examples(dut):
    assert crc([0x31, 0x02, 0x01, 0xA7]) == 0x5B1D, "the example of section 4"
    p = await talk(dut, "", start=lambda b: 100 if b == 1 else p.frames[0].t0 / US + 1002 - now() / US)
    p.send([0])
    await p.done()
    await p.rest(800 - (now() - p.frames[0].t0) / US)
    p.send([3, 0x12, 0x34, 0x56], silent())
    await p.quiet()
    zero = p.frames[0].t0 / US - 100
    assert len(p.frames) == len(EXAMPLES)
    for f, (fall, rise, data, nib) in zip(p.frames, EXAMPLES):
        assert f.data == bytes_of(data), (f.data, data)
        assert f.nibbles == [int(x, 16) for x in nib.split()], (f.nibbles, nib)
        assert abs(f.t0 / US - zero - fall) < 0.001 and abs(f.t1 / US - zero - rise) < 0.001, (f.t0 / US - zero, f.t1 / US - zero, fall, rise)
    assert list(p.pc.got) == bytes_of("00 1E 00 01 5D 04")
    assert p.obeyed == [[0x12, 0x34, 0x56]]


@cocotb.test()
async def wrong_node_frames(dut):
    """The first frame of each command is bad; the partner leaves the data wires released and acknowledges the repeat."""
    def spoil(kind, count, payload):
        spoil.n += 1
        right = frame(kind, count, payload)
        if spoil.n % 2 == 0:
            return right
        k = spoil.n // 2
        return [right[:-1] + [right[-1] ^ 0x80],                            # wrong Check
                frame(0x32, count, payload),                                # another Kind
                frame(0x60, count, payload),                                # ZERO, but too long
                frame(kind, count, []),                                     # DATA, but too short
                [right[0] ^ 4] + right[1:]][k]                              # one bit of Kind inverted
    spoil.n = 0
    p = await talk(dut, "", sign=spoil)
    for k in range(5):
        p.pc.out += [2, k, 0xA0 + k]
        p.expect([2, k, 0xA0 + k])
    while len(p.pc.got) < 15:
        await Timer(5, "us")
        assert now() - p.started < 5000 * US, "the exchange hangs"
    assert list(p.pc.got)[::3] == [1] * 5, "every command needed one repeat"
    assert p.obeyed == [[k, 0xA0 + k] for k in range(5)]
    assert [f.data for f in p.frames[1::4]] == [[0xFF] * 5] * 5, "the partner is silent after a bad frame"
    for rule in ("R7 broken", "R6 broken"):
        assert any(x.startswith(rule) for x in p.broken), p.broken


@cocotb.test()
async def count_window(dut):
    """Section 8: from v-10 to v+1, and 65535 for every higher value."""
    p = Partner(start(dut)[0])
    p.zero, p.on = 0, False
    await Timer(1, "us")
    for v, wrong, right in ((40, (0, 29, 42, 65535), (30, 35, 41)), (300, (289, 302, 44), (290, 301)),
                            (65533, (65522, 65535, 0), (65523, 65534)), (65534, (65523, 0), (65524, 65535)),
                            (65544, (65533, 8, 9), (65534, 65535)), (65545, (65534, 9, 0), (65535,)), (90000, (65534, 24464), (65535,))):
        for count in wrong + right:
            p.broken.clear()
            p._count(Frame(v * US + 500, False), count)
            assert (not p.broken) == (count in right), (v, count, p.broken)


async def last_byte_late(p):
    c = p.expect([5, 9, 8, 7, 6, 5])
    p.pc.out += c.data[:5]
    await p.rest(300)
    p.pc.out += c.data[5:]


async def reports_late(p):
    for x in (1, 2):
        p.send([1, x])
    await p.hold(500)


async def give_up_late(p):
    await p.hold(2000, p.expect([1, 1]), p.expect([1, 2], silent(), silent(), silent(), silent()))


async def timed_zero(p):
    await p.done()
    p.send([0])
    await p.time_report()


async def timed_give_up(p):
    p.send([1, 0x5A], silent(), silent(), silent(), silent())
    await p.time_report()


async def at_the_carry(p):
    await p.done()
    await p.carry(*range(8))


async def pause(p):
    await p.done()
    await p.rest(1100)


# A conversation is a list of steps: (command, answers ...) or a function.
TOUR = [([1, 0x5A], silent()), ([0], inverted(20), broken_off(2), late(3), good(0xFF00, put=25, release=5)),
        ([4, 1, 2, 3, 4], other_s(), other_s(), other_s(), other_s()), ([2, 0xC3, 0x0F], other_kind(0x60), good(0x1234, put=5, release=25)),
        timed_zero, last_byte_late, reports_late]
USUAL = [([1, 0x5A],), ([0], silent()), ([2, 0xC3, 0x0F],), ([1, 0x81],)]
LONG = [([0],), ([32, *range(1, 33)],), ([1, 0x81],)]
GIVE_UP = [([1, 0x5A], silent(), silent(), silent(), silent()), ([1, 0x81],)]
SCENES = {
    "count_torn": [([0],), at_the_carry], "clock_slow": LONG, "payload_31": LONG, "check_of_long_frame": LONG, "count_stops_in_frames": LONG,
    "start_before_last_byte": [last_byte_late], "loses_report_bytes": [reports_late], "loses_give_up_report": [give_up_late], "count_of_10_bits": [([0],), pause, ([1, 0x81],)],
    "report_three_as_two": [([0], silent(), silent(), silent())], "third_repeat_wrong": [([1, 0x5A], silent(), silent(), silent())],
    "five_tries": GIVE_UP, "three_tries": GIVE_UP, "give_up_report": GIVE_UP, "s_kept_after_give_up": GIVE_UP,
    "zero_keeps_s": [([1, 0x5A],), ([0],), ([1, 0x81],)], "zero_changes_s": [([1, 0x5A],), ([1, 0x33],), ([0],), ([1, 0x81],)],
    "given_up_zero_keeps_s": [([1, 0x5A],), ([0], silent(), silent(), silent(), silent()), ([1, 0x81],)],
    "repeat_with_other_s": [([1, 0x5A], silent())],
    "report_13_us_late": [timed_zero], "gives_up_early": [timed_give_up],
    "takes_begun": [([1, 0x5A], broken_off(2))], "takes_late": [([1, 0x5A], late(1))],
    "no_check": [([1, 0x5A], inverted(20))], "check_low_byte": [([1, 0x5A], inverted(39))],
    **{f"ignores_bit_{b}": [([1, 0x5A], inverted(b))] for b in range(40)},
    "any_s": [([1, 0x5A], other_s())], "any_kind": [([1, 0x5A], other_kind(0x60))],
    "kind_high_nibble": [([1, 0x5A], other_kind(0x53))], "kind_low_nibble": [([1, 0x5A], other_kind(0x31))],
}


async def converse(p, steps):
    for step in steps:
        if callable(step):
            await step(p)
        else:
            p.send(*step)
    await p.quiet()


async def right_node(dut, pace):
    p = await talk(dut, pace)
    await converse(p, TOUR if pace in ("normal", "fast", "slow", "aside", "ragged") else USUAL)
    assert p.obeyed == [c.payload for c in p.commands if not c.zero], "the partner did not use every payload once"


async def wrong_node(dut, fault):
    rule = FAULTS[fault][0]
    p = await talk(dut, "brisk+" + fault)
    try:
        await converse(p, SCENES.get(fault, USUAL))
    except AssertionError as e:
        said = str(e).split("\n")[0]
        dut._log.info("%s: %s", fault, said)
        named = " ".join(part.split(" broken: ")[0] for part in said.split(" | "))
        assert rule in named.replace(",", "").split(), f"{fault} breaks {rule}; the partner says: {said}"
    else:
        raise AssertionError(f"the partner does not notice {fault} ({rule})")


def one_test(name, talk_with, way):
    async def run(dut):
        await talk_with(dut, way)
    return cocotb.test(name=name)(run)


for _way in PACES:
    globals()[f"right_node_{_way}"] = one_test(f"right_node_{_way}", right_node, _way)
for _way in FAULTS:
    globals()[f"wrong_node_{_way}"] = one_test(f"wrong_node_{_way}", wrong_node, _way)
