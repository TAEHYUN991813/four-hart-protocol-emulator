# 칩 없이 상대 모형과 노드 모형을 tb_wires.v 에서 맞붙이는 시험: 예제, 무작위 시간, 잘못된 프레임, 고장, 그리고 일부러 틀린 노드
"""The partner and the node model on the bare wires. First the node keeps to the text, in the middle and at the ends of its time
ranges; then it does one thing wrong on purpose, and the partner has to name the statement that is broken."""
import random

import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_q1 import VARIANTS, Node
from partner_inv_q1 import Partner, example_1, example_2, frame, now, pulses_of


async def talk(dut, **node):
    a, b = wires.start(dut)
    await Timer(1, "us")                    # the wires of the test before are released
    pc = wires.Computer()
    Node(b, pc, **node)
    return Partner(a, pc)


# ---- scenes

async def short(p):
    """One exchange with an empty reply."""
    await p.exchange(1, [0xC0, 0x31, 0x5F, 0x86, 0x2A])


async def loaded(p):
    """An exchange with a loaded reply, then one with the same s and nothing loaded. In its request a second D wire is low for a
    moment, when the node has read the wires already: that is no fault."""
    await p.loaded(p.load([0x1B, 0x72, 0x9D, 0x04, 0xE8, 0x55]))
    await p.exchange(1, [0xC0, 0x31, 0x5F, 0x86, 0x2A], [0x1B, 0x72, 0x9D, 0x04, 0xE8, 0x55])
    await p.exchange(1, late={1: 2})


async def bad_frames(p):
    """Wrong frames of every kind with nothing open, then a good request."""
    good = pulses_of(frame(0, [0x5A]))
    for pulses, what in (([*good[:9], 1, *good[10:]], "parity bit"), (pulses_of([0x00, 0x5A, 0x5B]), "check byte"),
                         (good[:5], "one byte"), (pulses_of([0x20, 0x20]), "header 20"), (good[:13], "13 pulses"),
                         ([*good[:9], 2, *good[10:]], "parity pulse on D2"), ([*good[:6], 0, *good[7:]], "one bit"),
                         (pulses_of([0x02, 0x02]), "header 02"), (pulses_of(frame(4, [0x01])), "acknowledge with payload")):
        await p.wrong(pulses, what)
    await p.silent(p.t0 + 610)
    await p.exchange(0, [0x5A])


async def broken_wires(p):
    """Stuck wires, wires low together, wires that are high for less than 100 us after that, and A low when the reply is due."""
    await p.send([0], stuck=0)
    p.why = "R14: after a fault the node ignores the wires until all five have been high for 100 us"
    await p.noise(p.A)
    await p.noise(p.D[1])
    await p.fault("D0 stuck")
    await p.send([1, (1, 2)])
    await p.fault("D1, D2 low together")
    await p.send([2, 1, 3], stuck=2)
    await p.fault("D3 stuck")
    t0 = await p.request(1, [0x10])
    await p.silent(t0 + 135)
    p.side.drive(p.A, 0)
    p.seen = (t0 + 135, t0 + 600)
    p.why = "R14: while A is low the node cannot begin its reply"
    await p.asked([0x10], t0)
    await p.fault("A low when the reply is due")
    p.side.drive(p.A, None)
    p.t0 = now()
    t0 = await p.request(0, [0x20])
    await p.reply(0)
    await p.report([0x82, 0], t0, 90, 500, "R19")
    await p.asked([0x20], t0, p.first)


async def no_acknowledge(p):
    """Four sends of a reply, two of them cut off by a fault, then 83, and the payload is gone."""
    answer = [0x3C, 0xD2]
    await p.loaded(p.load(answer))
    t0 = await p.request(0, [0x01])
    await p.reply(0, answer)
    await p.asked([0x01], t0, p.first)
    await p.request(0, [0x01])
    await p.broken_reply(0, answer, (3, "answer"))
    await p.request(0, [0x01])
    await p.broken_reply(0, answer, (4, "free"))
    await p.request(0, [0x01])
    await p.reply(0, answer, why="R15", rule="R15")
    p.why = "R17: the node sends its reply at most four times"
    await p.report([0x83], p.t0, 2800, 3800, "R17")
    await p.exchange(0, [0x02], rule="R21")


async def repeats(p):
    """A needless acknowledge, a repeat, an acknowledge with the wrong s and one with the right s; then two new requests in an
    open exchange, the second one before the reply has begun."""
    await p.acknowledge(0)
    t0 = await p.request(1, [0x01])
    await p.reply(1)
    await p.asked([0x01], t0, p.first)
    await p.request(1, [0x01])
    await p.reply(1, why="R15")
    p.no_report("R15")
    await p.acknowledge(0)
    await p.acknowledge(1)
    await p.report([0x82, 2], p.t0, 90, 500, "R18")
    t0 = await p.request(1, [0x02])
    await p.reply(1)
    await p.asked([0x02], t0, p.first)
    t0 = await p.request(0, [0x03])
    t1 = await p.request(1, [0x04], race=True)
    await p.reply(0 if t1 is None else 1)
    await p.report([0x82, 1], t0, 90, 500, "R19")
    await p.asked([0x03], t0)
    if t1 is not None:
        await p.report([0x82, 0], t1, 90, 500, "R19")
        await p.asked([0x04], t1, p.first)


async def commands(p):
    """Bad commands, a good one behind them, and a computer that fetches nothing during an exchange."""
    for data in ([0x07], [0x01, 0x00]):
        t = now()
        last = await p.say(data)
        await p.report([0x85], t, 0, last - t + 500, "R22")
    await p.loaded(p.load([0x66, 0x99]))
    async with p.pc.lock:
        await p.request(1, [0x12, 0x34, 0x56])
        await p.reply(1, [0x66, 0x99], rule="R22")
        await p.acknowledge(1)
        await p.silent(p.t0 + 200)
    free = now()
    await p.report([0x81, 3, 0x12, 0x34, 0x56], free, 0, 500, "R9")
    await p.report([0x82, 1], free, 0, 500, "R18")


# ---- a node that keeps to the text

@cocotb.test()
@cocotb.parametrize(case=[
    ("text", example_1), ("text", example_2), ("slowest", loaded), ("fastest", loaded), ("text", bad_frames),
    ("slowest", broken_wires), ("fastest", broken_wires), ("fastest", no_acknowledge), ("text", repeats),
    ("fastest", commands)])
async def keeps_to_the_text(dut, case):
    node, scene = case
    p = await talk(dut, **VARIANTS[node])
    await scene(p)
    await p.finish()


@cocotb.test()
async def random_times_and_contents(dut):
    """Both sides take a new time for every step, up to the ends of its range."""
    rng = random.Random(4)

    def step(most):
        return lambda: rng.choice((0.5, 0.7, 1.0, 1.6, most))

    p = await talk(dut, ack=step(9.9), free=step(9.9), hold=step(9.9), gap=step(19.9), end=lambda: rng.uniform(91, 109),
                   begin=lambda: rng.uniform(151, 590), tell=lambda: rng.uniform(0, 300))
    p.hold, p.gap, p.answer, p.free = step(10), step(20), step(10), step(10)
    ask, answer = ([rng.randrange(256) for _ in range(count)] for count in (9, 7))
    await p.loaded(p.load(answer))
    await p.exchange(0, ask, answer)
    await p.finish()


# ---- a node that does one thing wrong on purpose

WRONG = {
    short: ["R1 drives high", "R2 A low late", "R2 A released early", "R3 late", "R4 late after each byte", "R6 even parity",
            "R7 without the header", "R9 rows", "R10 early", "R10 late", "R10 other s"],
    loaded: ["R8 rows", "section 3 too long", "R20 keeps the payload"],
    bad_frames: ["R11 no parity", "R12 no check", "R13 short", "R13 upper bits"],
    broken_wires: ["R14 gives up early", "R14 gives up late", "R14 doubled wires", "R14 listens early"],
    repeats: ["R15 reports a repeat", "R18 always 1", "R19 no 82"],
    commands: ["R22 no 85"]}


@cocotb.test()
@cocotb.parametrize(case=[(name, scene) for scene, names in WRONG.items() for name in names])
async def notices(dut, case):
    """The partner stops the scene, and its message begins with the statement that is broken."""
    name, scene = case
    p = await talk(dut, **VARIANTS[name])
    try:
        await scene(p)
        await p.finish()
    except AssertionError as error:
        said = str(error)
    else:
        said = "nothing"
    cocotb.log.info("node '%s': the partner says %s", name, said)
    assert said.split()[0].strip(":,") == name.split()[0], f"node '{name}': the partner says {said}"
