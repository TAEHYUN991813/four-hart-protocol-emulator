# FourDrop: 칩 없이 상대 장치 모형과 노드 모형이 tb_wires.v 위에서 서로 말하는 시험
"""The two models against each other on tb_wires.v: clean exchanges, wrong frames, wire faults and resends at every speed that
the text allows, and nodes that do something wrong on purpose, where the partner has to name the broken statement."""
import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_q1 import Node
from partner_inv_q1 import Broken, Talk, acknowledge, frame, hexs, pulses_of, reply, request

SPEEDS = ("mid", "fast", "slow", "any")


async def begin(dut, **node):
    """Both models on the wires, 50 us after the node was made."""
    a, b = wires.start(dut)
    await Timer(1, "us")                # at time 0 the wires have no level yet
    pc = wires.Computer()
    k = Talk(a, pc)
    k.node = Node(b, pc, **node)
    await k.p.sleep(50)
    return k


async def finish(k):
    """Take both models off the wires, so that the next pair can take their place."""
    k.node.stop()
    k.p.stop()
    await k.pc.stop()


@cocotb.test()
async def t01_coding(dut):
    """The coding of the partner gives the bytes and pulses of the two examples of the text."""
    assert hexs(request(0, [0x41, 0x42, 0x43, 0x44, 0x45])) == "00 41 45 42 43 44 41"
    assert hexs(reply(0, [0x10, 0x20, 0x30, 0x40, 0x50, 0x60])) == "02 10 50 20 60 30 40 72"
    assert hexs(request(1, [1, 2, 3, 4, 5, 6])) == "01 01 05 02 06 03 04 06"
    assert hexs(reply(1, [0x5A])) == "03 5A 59"
    assert hexs(acknowledge(0)) == "04 04" and hexs(acknowledge(1)) == "05 05"
    assert pulses_of([0x5A, 0x59]) == [2, 2, 1, 1, 0, 1, 2, 1, 1, 0]


@cocotb.test()
async def t02_clean_exchanges(dut):
    """A loaded and an empty reply, and a request of nine bytes."""
    for speed in SPEEDS:
        k = await begin(dut, speed=speed)
        await k.load([0x10, 0x20, 0x30, 0x40, 0x50, 0x60])
        await k.exchange(0, [0x41, 0x42, 0x43, 0x44, 0x45], [0x10, 0x20, 0x30, 0x40, 0x50, 0x60])
        await k.exchange(1, list(range(0xF0, 0xF9)), [])
        await k.end()
        await finish(k)


@cocotb.test()
async def t03_wrong_frames(dut):
    """Codes 01, 02 and 03 and three wire faults, then a good exchange with a pause of 89 us in the request."""
    parity = pulses_of(request(0, [0x55]))
    parity[9] ^= 1
    shape = pulses_of(request(0, [0x55]))
    shape[4] = 3
    for speed in SPEEDS:
        k = await begin(dut, speed=speed)
        k.p.quiet = "R11 to R14: a wrong frame gets no reply"
        for what, pulses, code in (("a wrong parity pulse", parity, 1), ("a wrong check byte", pulses_of([0x00, 0x55, 0x56]), 2),
                                   ("a parity pulse on D3", shape, 3), ("12 pulses", pulses_of([0, 0]) + [0, 0], 3),
                                   ("header 08", pulses_of(frame(0x08, [1])), 3), ("4 bytes 04", pulses_of([4, 4, 4, 4]), 3)):
            k.bad(await k.frame(None, pulses=pulses, name=what), code, what)
        for what, fault in (("a doubled wire", (5, (0, 2), 12)), ("a stuck wire", (6, "stuck", 30)), ("three wires", (0, (1, 2, 3), 12))):
            await k.frame(None, pulses=parity, name=what, fault=fault)
            k.fault(what)
        await k.exchange(1, [0x12, 0x34], [], pause={7: 89})
        await k.end()
        await finish(k)


@cocotb.test()
async def t04_resends(dut):
    """Two sends by the timer, one after a reply that got no A, a repeat, and 83 after the fourth."""
    for speed in SPEEDS:
        k = await begin(dut, speed=speed)
        await k.load([0x5A, 0xA5])
        k.new(await k.request(1, [7]), [7])
        await k.answer(1, [0x5A, 0xA5], fault=("step2", 3))
        k.fault("no A for the fourth pulse of the reply")
        await k.again(1, [0x5A, 0xA5])
        await k.again(1, [0x5A, 0xA5], bump=(1, 0.4), d2=2)
        await k.request(1, [8])
        await k.answer(1, [0x5A, 0xA5], stmt="R15", pstmt="R15")
        k.p.quiet = "R17: at most four sends"
        k.given_up(k.t0)
        await k.end()
        await finish(k)


WRONG_NODES = {                         # what the node does wrong on purpose, and the statement that the partner has to name
    "drives_high": "R1 ", "late_a": "R2 ", "short_wait": "R2 ", "fast_release": "R3 ", "long_gap": "R4 ", "short_end": "R5",
    "bad_parity": "R6 ", "bad_check": "R7 ", "bad_order": "R8 ", "no_double": "R14 ",
}


@cocotb.test()
async def t05_wrong_nodes(dut):
    """Ten nodes, each with one thing wrong; the same talk passes with the right node."""
    for bug, stmt in [(None, None), *WRONG_NODES.items()]:
        k = await begin(dut, bugs=[bug] if bug else [])
        said = None
        try:
            await k.load([0x5A, 1, 2, 3, 4, 5])
            await k.frame(None, pulses=pulses_of(request(0, [3])), name="a request", fault=(7, (1, 3), 12), quiet="R14: no reply to a fault")
            k.fault("D1 and D3 low together")
            t0 = await k.request(0, [0x21, 0x43], pause={12: 89}, hold=lambda i: 44 if i == 3 else 0.5, quiet="R5: a pause of 89 us is "
                                 "inside the frame, no reply begins in it")
            k.new(t0, [0x21, 0x43], "R5/R9")
            await k.answer(0, [0x5A, 1, 2, 3, 4, 5], stmt="R5/R10")
            k.over(await k.ack(0), 1)
            await k.end()
        except Broken as e:
            said = str(e)
        print(f"wrong node {bug}: {said and said.splitlines()[0]}")
        assert (said is None) if bug is None else (said is not None and said.startswith(stmt)), f"{bug}: {said}"
        await finish(k)
