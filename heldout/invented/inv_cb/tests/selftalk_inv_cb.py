# 칩 없이 tb_wires.v 위에서 상대 장치 모형과 노드 모형을 맞붙이는 시험: 두 예, 틀린 프레임, 느린 노드, 고의 오류 검출
"""The two models of the bus "Longburst" against each other, without the chip. It also holds what the limit on simulated time
keeps out of the chip's tests (questions.md).

examples_byte_by_byte      both examples of the text, all bursts and all reports as the text has them
wrong_requests             every error of section 7, with the ones that hide another one; answer, fault and count stay
commands                   every first byte, every k, loads of all sizes, a byte 41 alone
long_frames                64 bytes both ways and 65 bytes, at the pace of a correct sender
time_count                 the latest of two reference events, one without an answer, and the end of the count
slowest_node, slow_link, quickest_node   the node uses up the limits of the text on one side, and the partner must accept it
random_talk                random commands and requests, good and wrong ones, against a node with random times
notices_...                the node does one thing wrong on purpose, and the partner must name the right statement"""
import random

import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_cb import LIMITS, Node
from partner_inv_cb import ANSWER_1, ANSWER_2, EXAMPLE_1, EXAMPLE_2, Partner, bursts, check, frame, now, table

SLOWEST = dict(ready=10000, answer=1800, period=28.1, low=14.4, gap=370, drift=1, reply=1200, request=1000, none=2000,
               sent=1000, error=1500)
QUICKEST = dict(ready=0, answer=1200, period=27.5, low=13.4, gap=330, drift=-1, reply=0, request=100, none=100, sent=100,
                error=1000)
# Four bytes wait in the chip. So a byte that has just been sent is taken within 1.2 ms if the node takes one every 280 us.
SLOW_LINK = dict(take=280, reply=20, later=4900, hold=True)


async def meet(dut, **kw):
    a, b = wires.start(dut)
    pc = wires.Computer()
    node = Node(b, pc, **kw)
    await Timer(1, "us")
    return Partner(a, pc), node, pc


# ---- scenarios: what the partner does with a node -----------------------------------------------------------------------
async def tour(p, node, r):
    """A short way past everything that the partner checks."""
    def x():
        return r.randrange(65536)
    await p.command([0x41, 1, r.randrange(256)])
    await p.command([0x46, 1])
    await p.request(0, [], t=x())                                               # fault 1, T = FFFF
    await p.request(0x80, [1, 2], during=lambda: (p.queue([0x41, 0]), p.queue([0x46, 2])))      # no fault, T = 1
    await p.request(0, [], t=x(), periods=(14, 26, 50), noise=True, rule="R5")  # fault 2
    await p.request(0, [], t=x())                                               # no fault
    await p.request(0, [], t=x())                                               # nothing is loaded
    await p.command([0x41, 1, r.randrange(256)])
    row = frame(0x80, x(), [])
    await p.wrong(bursts(row[:3] + [row[3] ^ 4]), 5, "R10")
    await p.wrong(bursts([1] + row[1:]), 5, "section 7")
    for row in ([27], [256 + 12], [15, 12, 24, 48]):
        await p.wrong(row, 1, "R6")
    await p.command([0x41, 61] + [0x41] * 61)
    await p.request(0, [], t=x())                                               # nothing is loaded
    await p.part([0x41, 2, 0x5A])
    await p.request(0, [], t=x(), noise=True, during=lambda: p.queue([0x41, 2, 0x5A, 0x46], sent=3))
    await p.request(0, [], t=x(), slow=True)
    await p.finish()


def one(method, *args, **kw):
    """A single command, good request or wrong request."""
    async def scenario(p, node, r):
        await getattr(p, method)(*args, **kw)
        await p.finish()
    return scenario


async def long_count(p, node, r):
    """An answer 60 s after the reference event: both sides set it back instead of waiting."""
    await p.request(0x80, [])
    await p.command([0x41, 0])
    p.ref -= 60000000
    node.ref -= 60000000
    await p.request(0, [])
    await p.finish()


async def end_of_count(p, node, r):
    """T stops at FFFF, 65.5 s after the reference event."""
    await p.request(0x80, [])
    for far in 65450000, 65550000, 131100000:
        await p.command([0x41, 0])
        p.ref = node.ref = now() - far
        await p.request(0, [])
    await p.finish()


async def events(p, node, r):
    """T counts from the latest reference event, although that one gets no answer."""
    await p.command([0x41, 0])
    await p.request(0x80, [])
    await p.request(0x80, [])
    await p.command([0x41, 0])
    await p.request(0, [])
    await p.finish()


async def half_load(p, node, r):
    """The byte 41 alone removes the loaded answer. The new one is there when the load is complete."""
    await p.command([0x41, 1, r.randrange(256)])
    await p.part([0x41])
    await p.request(0, [], during=lambda: p.queue([0x41, 0], sent=1))
    await p.request(0, [])
    await p.finish()


async def long_answer(p, node, r):
    await p.command([0x41, 60, *r.randbytes(60)])
    await p.request(0, [])
    await p.finish()


def after_fault(k):
    """Fault k changes one answer, and the next good request gets the same data without it."""
    async def scenario(p, node, r):
        await p.command([0x41, 1, r.randrange(256)])
        await p.command([0x46, k])
        await p.request(0, [])
        await p.request(0, [])
        await p.finish()
    return scenario


HEAD = [0x80, 0x12, 0x34]
WRONG = {1: [27], 2: bursts(frame(0x80, 0x1234, []), end=None), 3: bursts(frame(0x80, 0x1234, []), end=12) + [48],
         4: bursts(HEAD[:2] + [check(HEAD[:2])]), 5: bursts(HEAD + [check(HEAD) ^ 1]), 6: bursts(frame(0xC0, 0x1234, []))}


def after_error(e):
    """An answer with fault 1 and a time count shows that a wrong request before it has changed none of the three."""
    async def scenario(p, node, r):
        await p.request(0x80, [])
        await p.command([0x41, 1, r.randrange(256)])
        await p.command([0x46, 1])
        await p.wrong(WRONG[e], e, "section 7")
        await p.request(0, [])
        await p.finish()
    return scenario


# ---- both keep to the text ----------------------------------------------------------------------------------------------
@cocotb.test()
async def examples_byte_by_byte(dut):
    p, node, pc = await meet(dut)
    await p.command([0x41, 0x02, 0xA5, 0x3C])
    request, row = table(EXAMPLE_1)
    assert frame(0x80, 0xFFFF, [1, 2]) == request and bursts(request) == row
    begin = now()
    await p.request(0x80, [1, 2])
    assert [b[2] for b in p.got] == table(ANSWER_1)[1]
    assert abs(p.first - begin) < 1 and round((p.ref - p.first) / 1000, 2) == 40.77
    assert pc.got == [0x61, 2] + [0x52, 0x80, 0xFF, 0xFF, 2, 1, 2] + [0x53, 0, 0, 1], pc.got
    # Example 2 begins 1234 ms after the reference event: both sides set their reference event back instead of waiting.
    await p.command([0x41, 0x01, 0x7E])
    await p.command([0x46, 0x03])
    p.ref = node.ref = p.free + 100 - 1234000
    request, row = table(EXAMPLE_2)
    assert frame(0, 1234, []) == request and bursts(request) == row
    done, seen = p.used, p.seen
    await p.request(0, [], at=p.ref + 1234000)
    assert [b[2] for b in p.got[done:]] == table(ANSWER_2)[1]
    assert round((p.last - p.first) / 1000, 2) == 25.39
    assert pc.got[seen - 4:] == [0x61, 1, 0x66, 3] + [0x52, 0, 4, 0xD2, 0] + [0x53, 3, 4, 0xEC], pc.got
    assert p.loaded == [0x7E] == node.loaded and p.armed == node.fault == 0
    await p.request(0, [])
    await p.finish()


@cocotb.test()
async def wrong_requests(dut):
    p, node, pc = await meet(dut)
    r = random.Random(1)
    await p.request(0x80, [])
    await p.command([0x41, 2, 7, 8])
    await p.command([0x46, 3])
    for n in (1, 9, 15, 18, 21, 27, 36, 40, 45, 51, 60, 268):
        await p.wrong([12, 24, n], 1, "R6")
        await p.wrong([n, 12, 24, 48], 1, "R6")
    await p.wrong([1], 1, "section 7", stays_low=3000)
    await p.wrong([15, 48], 1, "R6", gap=930)                                   # no 1.0 ms of quiet between the bursts
    good = frame(0x80, 0x1234, [5])
    for cut in (1, 8, 31, 40):
        await p.wrong(bursts(good)[:cut], 2, "R7")
    for cut in (1, 7, 31, 33):
        await p.wrong(bursts(good)[:cut] + [48], 3, "R8")
    for size in (0, 1, 2, 3):
        await p.wrong(bursts(good[:size]), 4, "R9")
    await p.wrong(bursts(frame(0x80, 0, [0] * 60), end=12), 4, "R9")            # the 513th bit is too many
    for b in (0, 7):
        await p.wrong(bursts(good[:-1] + [good[-1] ^ 1 << b]), 5, "R10")
    for c in (1, 0x40, 0x81, 0xFF):
        await p.wrong(bursts(frame(c, r.randrange(65536), [])), 6, "R11")
        await p.wrong(bursts(frame(c, 0, [])[:-1] + [0x5A]), 5, "section 7")
    await p.request(0, [1])                                                     # fault 3, T from the first request on
    await p.request(0x80, [1])                                                  # the same data without fault
    await p.finish()


@cocotb.test()
async def commands(dut):
    p, node, pc = await meet(dut)
    r = random.Random(6)
    await p.command([0x46, 2])
    for b in range(256):
        if b not in (0x41, 0x46):
            await p.command([b])
        if b > 3:
            await p.command([0x46, b])
    for n in (0, 1, 59, 60, 61, 62, 64, 127, 128, 129, 253, 254, 255):
        await p.command([0x41, n, *r.randbytes(n)])
    await p.request(0, [])                                                      # nothing is loaded, fault 2 stays armed
    await p.command([0x41, 1, 9], pause=3000)
    await p.request(0, [])
    await p.request(0, [])
    await half_load(p, node, r)


@cocotb.test()
async def long_frames(dut):
    p, node, pc = await meet(dut)
    r = random.Random(7)
    await p.command([0x41, 60, *r.randbytes(60)])
    await p.wrong(bursts(frame(0, 0x1234, r.randbytes(61))), 4, "R9")
    await p.request(0x80, r.randbytes(60), rule="R9")
    await p.finish()


@cocotb.test()
async def time_count(dut):
    p, node, pc = await meet(dut)
    await events(p, node, None)
    await end_of_count(p, node, None)


@cocotb.test()
async def slowest_node(dut):
    p, node, pc = await meet(dut, **SLOWEST)
    await tour(p, node, random.Random(2))
    await long_count(p, node, None)


@cocotb.test()
async def slow_link(dut):
    p, node, pc = await meet(dut, **SLOW_LINK)
    await tour(p, node, random.Random(8))
    await half_load(p, node, random.Random(8))


@cocotb.test()
async def quickest_node(dut):
    p, node, pc = await meet(dut, **QUICKEST)
    await tour(p, node, random.Random(3))
    await long_count(p, node, None)


@cocotb.test()
async def random_talk(dut):
    r = random.Random(4)
    pace = {key: r.uniform(*sorted((SLOWEST[key], QUICKEST[key]))) for key in SLOWEST if key != "drift"}
    p, node, pc = await meet(dut, **pace)
    for _ in range(30):
        for _ in range(r.randrange(3)):
            await p.command(r.choice(([0x41, 3, *r.randbytes(3)], [0x41, 0], [0x46, r.randrange(4)], [0x46, r.randrange(4, 256)],
                                      [r.randrange(0x41)], [0x41, 70, *r.randbytes(70)])))
        good = frame(r.choice((0, 0x80)), r.randrange(65536), list(r.randbytes(r.randrange(4))))
        kind = r.randrange(8)
        waiting = [[0x41, 1, r.randrange(256)], [0x46, r.randrange(4)]][:r.randrange(3)]
        during = (lambda: [p.queue(c) for c in waiting]) if waiting else None
        if kind == 0:
            row = bursts(good)
            row[r.randrange(len(row))] = r.choice((9, 15, 21, 27, 45, 51))
            await p.wrong(row, 1, "R6", during=during)
        elif kind == 1:
            await p.wrong(bursts(good, end=None), 2, "R7", during=during)
        elif kind == 2:
            await p.wrong(bursts(good[:-1] + [good[-1] ^ r.randrange(1, 256)]), 5, "R10", during=during)
        else:
            await p.request(good[0], good[3:-1], t=good[1] << 8 | good[2], noise=r.random() < 0.3,
                            periods=(r.randrange(10, 15), r.randrange(22, 27), r.randrange(46, 51)), period=r.uniform(27.5, 28.1),
                            low=r.uniform(13.4, 14.4), gap=[r.uniform(330, 370) for _ in range(7)], during=during)
    await p.finish()


# ---- the node breaks the text -------------------------------------------------------------------------------------------
def notices(name, rule, scenario=tour, **kw):
    """A test in which the node of the model breaks the text, and the partner must say so, with this statement."""
    async def run(dut):
        try:
            p, node, pc = await meet(dut, **kw)
            await scenario(p, node, random.Random(5))
        except AssertionError as e:
            assert str(e).startswith(f"{rule}: ") or f"({rule})" in str(e), f"noticed, but not as {rule}: {e}"
            dut._log.info(f"noticed: {e}")
        else:
            assert False, f"the partner did not notice that the node breaks {rule}"
    run.__name__ = run.__qualname__ = f"notices_{name}"
    globals()[run.__name__] = cocotb.test()(run)


def also(name, n):
    """The accepted lengths of the text for a bit or the end mark, and one more."""
    return {name: (*LIMITS[name], n)}


for name, rule, kw in (
        ("ANS_driven_high", "R1", dict(wrong="drives high")),
        ("period_too_long", "R2", dict(period=28.2)),
        ("period_too_short", "R2", dict(period=27.4)),
        ("low_too_long", "R2", dict(low=14.5)),
        ("low_too_short", "R2", dict(low=13.3)),
        ("gap_too_long", "R3", dict(gap=371)),
        ("gap_much_too_long", "R3", dict(gap=950)),
        ("gap_too_short", "R3", dict(gap=329)),
        ("end_mark_of_47", "R4", dict(wrong="end mark 47")),
        ("bit_of_14_refused", "R5", dict(zero=range(10, 14))),
        ("bit_of_27_accepted", "R6", also("one", 27)),
        ("burst_of_268_accepted", "R6", dict(wrong="counts to 255")),
        ("no_wait_for_quiet", "R6", dict(quiet=200)),
        ("error_reported_at_once", "R10", dict(wrong="reports an error at once")),
        ("error_reported_late", "R10", dict(error=1600)),
        ("wrong_order_of_errors", "section 7", dict(wrong="C first")),
        ("request_reported_late", "R12", dict(request=1100)),
        ("answer_too_early", "R13", dict(answer=1190)),
        ("answer_too_late", "R13", dict(answer=1810)),
        ("answer_waits_for_the_computer", "R13", dict(wrong="waits for the computer")),
        ("C_not_repeated", "R14", dict(wrong="C is 0")),
        ("T_of_a_reset_is_2", "R15", dict(wrong="T 0002")),
        ("T_starts_at_0", "R16", dict(wrong="T from 0")),
        ("no_report_4E", "R17", dict(wrong="no 4E")),
        ("answer_sent_twice", "R18", dict(wrong="answer stays")),
        ("commands_taken_in_a_frame", "R21", dict(wrong="takes commands in a frame")),
        ("load_of_61_accepted", "R22", dict(data=61)),
        ("REQ_heard_during_the_answer", "section 6", dict(wrong="hears REQ during its answer")),
        ("later_byte_of_a_report_too_late", "section 6", dict(later=5200))):
    notices(name, rule, **kw)
for name, rule, scenario, kw in (
        ("frame_of_65_accepted", "R9", one("wrong", bursts(frame(0, 0, [1] * 61)), 4, "R9"), dict(bits=520)),
        ("no_error_at_the_513th_bit", "R9", one("wrong", bursts(frame(0, 0, [1] * 60), end=12), 4, "R9"),
         dict(wrong="error 4 only at the end mark")),
        ("quiet_of_0.6_ms", "R6", one("wrong", [15, 48], 1, "R6", gap=930), dict(quiet=600)),
        ("error_2_after_0.9_ms", "section 1", one("request", gap=[350] * 9 + [935], rule="section 1"), dict(missing=900)),
        ("burst_split_at_40_us", "section 1", one("request", period=40, rule="section 1"), dict(over=39)),
        ("bursts_joined_at_110_us", "section 1", one("request", gap=96, rule="section 1"), dict(over=111)),
        ("bit_of_18_accepted", "section 2", one("wrong", [18], 1, "section 2"), also("zero", 18)),
        ("bit_of_36_accepted", "section 2", one("wrong", [36], 1, "section 2"), also("one", 36)),
        ("end_mark_of_40_accepted", "section 2", one("wrong", [40], 1, "section 2"), also("mark", 40)),
        ("C_of_40_accepted", "section 3", one("wrong", bursts(frame(0x40, 0, [])), 6, "section 3"), dict(controls=(0, 0x40, 0x80))),
        ("C_of_81_accepted", "section 3", one("wrong", bursts(frame(0x81, 0, [])), 6, "section 3"), dict(controls=(0, 0x80, 0x81))),
        ("load_of_255_counted_in_8_bits", "R22", one("command", [0x41, 255] + [7] * 255), dict(wrong="counts a load in 8 bits")),
        ("command_bytes_taken_slowly", "section 6", one("command", [0x41, 9] + [7] * 9), dict(take=1500)),
        ("answer_kept_after_the_byte_41", "section 6", half_load, dict(wrong="41 removes the answer late")),
        ("K_without_turns", "R14", long_count, dict(wrong="K without turns")),
        ("K_of_8_bytes", "R14", long_answer, dict(wrong="K of 8 bytes")),
        ("answer_of_32_bytes_repeated", "R14", long_answer, dict(wrong="32 data bytes")),
        ("T_of_8_bits", "section 4", long_count, dict(wrong="T has 8 bits")),
        ("clock_too_fast", "section 4", long_count, dict(clock=1.0015)),
        ("clock_too_slow", "section 4", long_count, dict(clock=0.9985)),
        ("T_starts_again_after_FFFF", "section 4", end_of_count, dict(wrong="T starts again after FFFF")),
        ("reset_without_answer_ignored", "section 4", events, dict(wrong="a reset needs an answer")),
        ("second_reset_ignored", "section 4", events, dict(wrong="only the first reset counts"))):
    notices(name, rule, scenario, **kw)
for k in 1, 2, 3:
    notices(f"fault_{k}_stays_armed", "R20", after_fault(k), wrong=f"fault {k} stays")
    notices(f"answer_lost_with_fault_{k}", "R20", after_fault(k), wrong=f"fault {k} removes the answer")
for e in WRONG:
    notices(f"answer_lost_with_error_{e}", "R13", after_error(e), wrong=f"error {e} removes the answer")
    notices(f"fault_lost_with_error_{e}", "R19", after_error(e), wrong=f"error {e} disarms")
    notices(f"count_reset_by_error_{e}", "section 4", after_error(e), wrong=f"error {e} resets T")
