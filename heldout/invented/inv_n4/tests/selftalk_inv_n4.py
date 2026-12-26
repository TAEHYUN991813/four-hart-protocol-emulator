# Tessel-4 상대 장치 모형과 노드 모형을 칩 없이 맞대어, 두 모형과 판정 문구를 확인하는 시험
"""The two models on tb_wires.v. First what is right: both examples of the text, and every node of RIGHT with all that the
text knows. Then what the partner has to do with wrong frames, cut frames and repeats (section 6). Last the faults of FAULTS:
the node does one thing wrong on purpose, and the first complaint has to name the statement that it breaks."""
import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_n4 import FAULTS, RIGHT as RIGHT_NODES, Node, build, crc
from partner_inv_n4 import FORGET, RIGHT, Answer, Desk, Partner, now, us

SILENT = Answer({})
EX1 = list(range(0x10, 0x23))
EX2 = [0xFF, 0x80, 0x7F]


async def meet(dut, strict=True, blind=False, kind=Node, **node):
    a, b = wires.start(dut)
    pc = wires.Computer()
    kind(b, pc, **node)
    await Timer(1, "us")
    partner = Partner(a, now() - 1000, strict, blind)
    return pc, partner, Desk(pc, partner)


# ---- everything that the text knows, one after the other

async def talk(pc, partner, desk):
    late = dict(drive=1440, release=300, spread=60)
    early = dict(drive=300, release=1440, spread=60, down=True)
    desk.bad(0x7E)
    desk.send(EX1, Answer({20: RIGHT}, **late))
    desk.send(EX2, SILENT, Answer({1: RIGHT}, **early))
    await desk.finish()
    for bad in ((0x81,), (0x02,), (0x01, 0x00), (0x01, 0x41), (0x01, 0x81)):
        desk.bad(*bad)
    await desk.finish()
    desk.send([0xA5], SILENT, Answer({}, late=0x6), SILENT, SILENT)
    desk.bad(0x00)
    desk.send([0x5A], Answer({5: 0x1}, **late), Answer({2: 0x6}, **early), Answer({2: 0x0, 3: RIGHT}), Answer({9: RIGHT}, **late))
    desk.send([0x00], Answer({0: RIGHT}, **late), Answer({2: RIGHT, 3: 0x3}))
    await desk.finish()


async def failures(pc, partner, desk):
    """Four wrong answers, and the next command waits already; four more, and it comes inside the pause."""
    for x in (0x11, 0x22):
        desk.send([x], *[Answer({1: nibble}) for nibble in (0x0, 0x1, 0x8, 0xE)])
    await desk.finish()
    desk.send([0x33], Answer({1: RIGHT}))
    await desk.finish()


async def burst(pc, partner, desk):
    for x in range(5):
        desk.send([x], Answer({1: RIGHT}))
    await desk.finish()


async def long_resend(pc, partner, desk):
    desk.send(list(range(40)), Answer({1: 0x0}), Answer({1: RIGHT}))
    await desk.finish()


async def slow_computer(pc, partner, desk):
    data = desk.order([1, 2, 3], Answer({2: RIGHT}))
    for part, pause in ((data[:1], 1200), (data[1:3], 2700), (data[3:], 1200)):
        pc.out += part
        await Timer(pause, "us")
    await desk.finish()
    async with pc.lock:
        await desk.push(desk.bad_order(0x03) + desk.order([5]) + desk.bad_order(0x09), fetch=False)
        await Timer(1500, "us")
        rest = await desk.fill(desk.order([7]))
        await Timer(700, "us")
    pc.out += rest
    desk.free_at = now()
    await desk.finish()


@cocotb.test()
async def examples(dut):
    pc, partner, desk = await meet(dut)
    desk.send(EX1, Answer({3: RIGHT}))
    desk.send(EX2, SILENT, Answer({1: RIGHT}))
    await desk.finish()
    assert list(pc.got) == [0x10, 0x01, 0x10, 0x02]
    frames = [bytes(a | b << 4 for a, b in zip(t.nibbles[::2], t.nibbles[1::2])).hex(" ").upper() for t in partner.log]
    assert frames == ["13 00 07 10 18 20 11 19 21 12 1A 22 13 1B 14 1C 15 1D 16 1E 17 1F DC"] + ["03 01 19 FF 80 7F 00"] * 2
    assert [t.slots for t in partner.log] == [51, 35, 17] and partner.delivered == [EX1, EX2] and partner.repeats == 1


@cocotb.test()
@cocotb.parametrize(node=list(RIGHT_NODES))
async def every_right_node(dut, node):
    pc, partner, desk = await meet(dut, **RIGHT_NODES[node])
    for part in (talk, failures, burst, long_resend, slow_computer):
        await part(pc, partner, desk)


# ---- section 6

class InTurn:
    """The first attempt of each command has another fault, the resend is right."""

    def __init__(self, faults):
        self.faults = list(faults)

    def __call__(self, payload, seq, attempt):
        frame = build(payload, seq)
        return self.faults.pop(0)(frame) if attempt == 1 else frame


def header(n=None, seq=None):
    """Another LEN or SEQ with the CRC that fits it."""
    def change(f):
        head = [f[0] if n is None else n, f[1] if seq is None else seq]
        return head + [crc(head)] + f[3:]
    return change


def byte(at, change):
    def f(frame):
        frame = list(frame)
        frame[at] = change(frame[at])
        return frame
    return f


@cocotb.test()
async def wrong_frames(dut):
    """One thing wrong in each: the partner is silent, delivers nothing, and answers the good frame that follows."""
    faults = [("R5", header(n=0)), ("R5", header(n=65)), ("R5", header(n=255)), ("R5", header(seq=2)), ("R5", header(seq=0x81))]
    faults += [("R5", byte(2, lambda c, i=i: c ^ 1 << i)) for i in range(8)]
    faults += [("R7", byte(-1, lambda s: s ^ 0x80)), ("R7", byte(-1, lambda s: s or 0xFF)), ("R7", byte(3, lambda p: p ^ 1))]
    pc, partner, desk = await meet(dut, strict=False, blind=True, build=InTurn(f for _, f in faults))
    partner.limit = 100
    for i, (rule, _) in enumerate(faults):
        payload = [0xFF] if i == 14 else [i, 0x55]
        pc.out += [1, len(payload), *payload]
        await pc.wait_got(2 * i + 2, 3000)
        assert list(pc.got[-2:]) == [0x10, 2] and partner.delivered[-1] == payload and len(partner.delivered) == i + 1
        assert len(partner.faults) == i + 1 and partner.faults[-1].startswith(rule), (i, partner.faults)
        first = partner.log[-2]
        assert first.answer is None and not first.ok and partner.log[-1].ok
    assert partner.repeats == 0


@cocotb.test()
async def cut_frame(dut):
    """A frame cut short by 25 us of rest is discarded, and so is the rest of it."""
    pc, partner, desk = await meet(dut, strict=False, blind=True, fault="pause_in_frame")
    pc.out += [1, 3, 5, 6, 7]
    await pc.wait_got(2, 3000)
    assert list(pc.got) == [0x10, 2] and partner.delivered == [[5, 6, 7]] and partner.faults[0].startswith("R2"), partner.faults


class Cut(Node):
    """Its first frame stops after ten slots, and starts anew when CK has been low for `rest` ns."""

    async def _attempt(self, nibbles, seq, attempt):
        if attempt == 1:
            for nibble in (*nibbles[:9], None):
                await self._slot(nibble)
            await self._until(self.last_fall + self.rest)
        return await super()._attempt(nibbles, seq, attempt)


@cocotb.test()
@cocotb.parametrize(rest=[19_980, 20_000])
async def limit_of_a_new_frame(dut, rest):
    """The frame after exactly 20 us of rest is answered at once. After a little less it is ignored, and its resend is answered."""
    pc, partner, desk = await meet(dut, strict=False, blind=True, kind=Cut, rest=rest)
    pc.out += [1, 3, 5, 6, 7]
    await pc.wait_got(2, 3000)
    assert list(pc.got) == [0x10, 1 if rest == 20_000 else 2] and partner.delivered == [[5, 6, 7]], (list(pc.got), partner.faults)


@cocotb.test()
@cocotb.parametrize(rest=[499_980, 500_000])
async def limit_of_the_memory(dut, rest):
    """The same SEQ again: exactly 500 us after the last falling edge it is a new frame, a little earlier a repeat."""
    pc, partner, desk = await meet(dut, blind=True, fault="seq_stays", after_ok=rest, start=0)
    pc.out += [1, 1, 0xA1, 1, 1, 0xA2]
    await pc.wait_got(4, 3000)
    new = rest == 500_000
    assert partner.log[1].rise - partner.log[0].fall == rest
    assert partner.delivered == [[0xA1], [0xA2]][:1 + new] and partner.repeats == 1 - new and list(pc.got) == [0x10, 1] * 2


@cocotb.test()
async def memory(dut):
    """A SEQ that does not change: the second frame counts as a repeat, unless CK has been low for 500 us."""
    pc, partner, desk = await meet(dut, blind=True, fault="seq_stays")
    pc.out += [1, 1, 0xA1, 1, 1, 0xA2]
    await pc.wait_got(4, 3000)
    assert partner.delivered == [[0xA1]] and partner.repeats == 1
    await Timer(FORGET // 1000 + 50, "us")
    pc.out += [1, 1, 0xA3]
    await pc.wait_got(6, 3000)
    assert partner.delivered == [[0xA1], [0xA3]] and partner.repeats == 1 and list(pc.got) == [0x10, 1] * 3


# ---- the node does one thing wrong

@cocotb.test()
@cocotb.parametrize(fault=list(FAULTS))
async def noticed(dut, fault):
    pc, partner, desk = await meet(dut, strict=False, fault=fault)
    said = None
    try:
        slow = "impatient", "impatient_later", "drops_reports", "pause_from_command", "waits_for_fetching", "late_after_waiting"
        for part in (slow_computer if fault in slow else talk, failures, burst, long_resend):
            await part(pc, partner, desk)
    except AssertionError as e:
        said = str(e)
    cocotb.log.info(f"{fault} [{us(now())}]: {said}")
    assert said, f"nobody noticed {fault}"
    assert set(FAULTS[fault][0].split()) & set(said.split(":")[0].split(", ")), f"{fault} breaks {FAULTS[fault][0]}, but the message is: {said}"
