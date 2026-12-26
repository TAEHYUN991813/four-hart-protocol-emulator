# 지어낸 프로토콜 inv_ra 의 상대 모형과 노드 모형을 칩 없이 맞붙이는 시험
"""The partner and the node of protocol inv_ra talk on tb_wires.v, without the chip.

The node runs at its lower limits, in the middle and at its upper limits; the partner pushes wrong frames; and nodes that
do one thing wrong on purpose must be noticed with the right statement."""
import random
import re

import cocotb
import wires
from cocotb.triggers import Timer
from node_inv_ra import Node
from partner_inv_ra import Partner, frame, judge


async def meet(dut, **node):
    a, b = wires.start(dut)
    await Timer(1, "us")
    pc = wires.Computer()
    Node(b, pc, **node)
    return Partner(a, pc)


def bits(rows):
    """Symbols from the D3 D2 D1 D0 columns of the text."""
    return [int(r, 2) for r in rows.split()]


POLL_0 = bits("0010 0000 0000 0000 1001 0010 0010 0000 0000")
DATA_1 = bits("0001 0000 0011 0000 0100 0110 1001 0001 0001 0010 0010 0000 1111 0100 0010")
CLOSE_0 = bits("0011 0000 0000 0000 1111 0101 1101 0000 0000")
DATA_2 = bits("0001 0000 0010 0000 1001 1001 0011 0101 1010 1010 0101 0000 0000")
ACK_BAD = bits("0011 0010 0000 0000 0101 1010 1010 0001 0000")
ACK_OK = bits("0011 0010 0000 0000 0101 1010 1010 0000 0000")


@cocotb.test()
async def example_1(dut):
    p = await meet(dut)
    await p.tell([0x53, 3, 0x11, 0x22, 0xF0])
    await p.push(POLL_0)
    assert await p.answer("DATA") == DATA_1
    await p.push(CLOSE_0)
    await p.finish()
    assert p.pc.got == [0x4B]


@cocotb.test()
async def example_2(dut):
    p = await meet(dut)
    await p.tell([0x46, 1])
    await p.push(DATA_2)
    assert await p.answer("ACK") == ACK_BAD
    await p.push(DATA_2)
    assert await p.answer("ACK") == ACK_OK
    await p.finish()
    assert p.pc.got == [0x52, 2, 0xA5, 0x5A, 0x46, 1]


async def tour(p, rng):
    """Everything that the node can do, at least once."""
    def some(n):
        return [rng.randrange(256) for _ in range(n)]
    await p.data(some(64))
    await p.tell([0x99], [0x53, 0], [0x53, 65], [0x46, 0], [0x46, 4], [0x53, 1] + some(1))
    await p.poll("DATA")
    await p.close()
    await p.poll("IDLE", more=5)
    await p.tell([0x53, 5] + some(5), [0x46, 1], [0x46, 2])
    await p.poll("DATA")                                                    # fault 2: the partner does not close
    await p.silent()
    await p.poll("DATA", push=dict(gap=40), gap=40, lost=True)
    await p.push(frame("ACK", 0))                                           # closing ACK with the wrong S
    await p.data(some(2), s=0)                                              # a repeat, not reported
    await p.tell([0x53, 65], [0x53, 64] + some(64), [0x53, 1] + some(1), [0x46, 3])     # all of them have to wait
    await p.poll("DATA", start=1800)
    await p.close(start=1800)                                               # now 45 02 comes, and the 64 bytes are held
    await p.poll("DATA", push=dict(skew=0.02, gap=2.06), more=2)
    await p.push(frame("ACK", 0, crc=0x100))
    await p.poll("IDLE", more=40)                                           # the other S proves the delivery; no fault yet
    await p.push(frame("POLL", p.y))
    await p.silent()                                                        # fault 3 stays armed
    await p.tell([0x53, 2] + some(1))                                       # waits for 58, and then for its last byte
    for bad in (frame("ACK", 0), frame("ACK", 1, total=1), frame("POLL", add=-3), frame("POLL", add=1)):
        await p.poll("DATA", lost=True)
        await p.push(bad)
    await p.poll("IDLE")
    await p.tell(some(1))
    await p.poll("DATA")
    await p.close()
    await p.tell([0x46, 3])
    await p.push(frame("NAK", 1))
    await p.answer("NAK")
    await p.tell([0x46, 1])
    await p.data(some(1))
    await p.poll("IDLE", count=3)
    await p.finish()


async def wrong(p, rng):
    """Wrong frames of every kind, and correct ones between them."""
    for _ in range(40):
        kind = rng.choice(["POLL", "ACK", "IDLE", "NAK"])
        load = [rng.randrange(256) for _ in range(rng.choice([0, 0, 0, 1, 5]))]
        sym = frame(kind, rng.randrange(2), load, crc=rng.choice([0, 0, 0, 0, 1 << rng.randrange(12)]),
                    total=rng.choice([None, None, None, 1, 0xFF]), add=rng.choice([0, 0, 0, -8, -4, -3, -2, -1, 1, 2]),
                    h0=rng.choice([None, None, None, rng.randrange(256) & 0xFE, rng.randrange(256) & 0xFE]))
        await p.push(sym, gap=rng.choice([2, 3.3, 40]))
        await p.answer("NAK" if judge(sym) else "IDLE", gap=rng.choice([2, 7, 40]))
    await p.finish()


def on(pace, talk):
    async def run(dut):
        await talk(await meet(dut, pace=pace), random.Random(20261226))
    return cocotb.test(name=f"{talk.__name__}_{pace}")(run)


for _pace in ("fast", "mid", "slow"):
    for _talk in (tour, wrong):
        globals()[f"{_talk.__name__}_{_pace}"] = on(_pace, _talk)


# What a node does wrong on purpose, and the statement that the partner has to name. name=us is a wrong time.
WRONG = {
    "push=2.5": "R1", "push=9": "R1", "data=7": "R2", "gap=0.5": "R2", "release=90": "R3", "release=170": "R3",
    "extra_ack": "R4", "twice": "R5", "e": "R5", "repeat_new": "R6", "short": "R7", "any_type": "R8", "no_nak": "R8",
    "nak_s": "R8", "close_answered": "R9", "idle_s0": "R10", "data_s0": "R11", "no_4b": "R12", "one_send": "R13",
    "no_proof": "R14", "three": "R15", "five": "R15", "missed_counts": "R16", "f1_high": "R17", "f2_one": "R18",
    "late=26": "R19", "overwrite": "R20", "swallow": "R21", "spread=0.08": "R2", "ack_off": "section 1", "up=1100": "section 1",
    "bad_53_at_once": "R20", "freed_fault": "R19", "order=123645": "R7"}


def noticed(bug, rule):
    async def run(dut):
        p = await meet(dut, bug=bug)
        try:
            await tour(p, random.Random(20261226))
        except AssertionError as e:
            dut._log.info(f"{bug}: {e}")
            assert re.search(rf"\b{rule}\b", str(e)), f"{bug} breaks {rule}, but the partner says: {e}"
            return
        assert False, f"the partner does not notice {bug} ({rule})"
    return cocotb.test(name="wrong_node_" + re.sub(r"\W", "_", bug))(run)


for _bug, _rule in WRONG.items():
    globals()["noticed_" + _bug] = noticed(_bug, _rule)
