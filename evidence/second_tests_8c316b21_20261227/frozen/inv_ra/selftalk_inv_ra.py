# 상대 모형과 노드 모형이 칩 없이 서로 대화하는 cocotb 시험: 바른 프레임, 틀린 프레임, 일부러 틀린 노드
"""The two models talk on tb_wires.v: ./run selftalk selftalk_inv_ra

First the node that keeps to the text, with the shortest, the longest and random times, with right and wrong frames. Then
nodes that do one thing wrong on purpose (`bug` of node_inv_ra.py): the partner has to notice it and to name the right
statement first."""
import cocotb

import wires
from node_inv_ra import Node
from partner_inv_ra import ACKF, DATA, IDLE, NAK, POLL, Partner, frame


def talk(dut, pace="mid", bug=None, seed=1):
    a, b = wires.start(dut)
    pc = wires.Computer()
    Node(b, pc, pace, bug, seed)
    return Partner(a, pc, seed)


# ---- short stories; each one is told with a right node and with wrong ones
async def idle(p):
    """Nothing held (R10), one REQ change too many (R4)."""
    await p.poll()
    await p.fetch("IDLE S=0 E=0", extra=40)
    await p.poll(pace="slow")
    await p.fetch("IDLE S=0 E=0", at=1800, pace="slow", extra=2)


async def data(p):
    """A new DATA frame (R5), fetched as late as possible, and the same again (R6)."""
    await p.push(frame(DATA, 0, b"\xA5\x5A"))
    await p.fetch("ACK S=0 E=1", at=1800, pace="slow")
    await p.poll()
    await p.fetch("IDLE S=0 E=1")
    await p.push(frame(DATA, 0, b"\xA5\x5A"), pace="random")
    await p.fetch("ACK S=0 E=1")


async def deliver(p):
    """Two payloads, the second one waits for the first 4B (R11, R12, R20)."""
    p.send(0x53, 3, 0x11, 0x22, 0xF0, 0x53, 1, 0xFF)
    await p.poll()
    await p.fetch("DATA S=0 E=0 N=3")
    await p.close(at=1800, pace="slow")
    await p.push(frame(DATA, 0, b"\x01"))
    await p.fetch("ACK S=0 E=1")
    await p.poll()
    await p.fetch("DATA S=1 E=1 N=1")
    await p.close()
    await p.poll()
    await p.fetch("IDLE S=0 E=1")


async def wrong(p):
    """Every test of section 6 in WAIT (R7, R8), some of them in CLOSE (R9), the delivery proven by a POLL (R14)."""
    ack = frame(ACKF, 1)
    for sym in (frame(DATA, 1, b"\xF0\x0F", total=0xFF), [2], frame(POLL, 1)[:6], frame(POLL, 1, crc=0x800), frame(POLL, 1, crc=1)[:7],
                frame(0, 1), frame(8, 0, b"\x01"), frame(POLL, 1, e=1), frame(POLL, 1, bits=0x80), frame(POLL, 1, b"\x00"),
                frame(POLL, 1)[:8], frame(POLL, 1) + [0, 0], frame(POLL, 1, total=0x10), ack[:7] + [1, 0], ack, frame(IDLE), frame(NAK)):
        await p.push(sym, pace="mixed")
        await p.fetch("NAK S=0 E=0")
    await p.ended()
    p.send(0x53, 1, 0xFF)
    await p.poll()
    await p.fetch("DATA S=0 E=0 N=1")
    await p.push(frame(ACKF, 0, total=1))
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=1")
    await p.push(frame(DATA, 0, bytes(65)))
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=1")
    await p.push(frame(POLL, 0))
    await p.push(frame(POLL, 1, total=1))
    await p.fetch("NAK S=0 E=0")
    await p.poll(1)
    await p.fetch("IDLE S=1 E=0")


async def fail(p):
    """An unfetched answer (R16), then four sends that fail: 58 (R15). A bad and a good 53 wait behind them."""
    p.send(0x53, 2, 0xAA, 0x55, 0x53, 0, 0x53, 1, 0x77)
    await p.poll(0)
    p.skip_fetch()
    for i in range(4):
        await p.poll(0)
        await p.fetch("DATA S=0 E=0 N=2", upto=1 + i, pace="random")
        if i % 2:
            p.skip_closing()
        else:
            await p.push(frame(ACKF, 1))
    await p.poll(0, soon=True)
    await p.fetch("IDLE S=0 E=0")
    await p.poll(0)
    await p.fetch("DATA S=0 E=0 N=1")


async def faults(p):
    """Each fault in a DATA frame, one in an IDLE (R17, R18, R19); one waits behind a second 53 (R20)."""
    p.send(0x46, 3, 0x46, 2)
    await p.poll()
    await p.fetch("IDLE S=0 E=0 N=0 with fault 02")
    await p.ended()
    p.send(0x53, 1, 0x0F, 0x46, 1, 0x53, 1, 0x70, 0x46, 3)
    await p.poll()
    await p.fetch("DATA S=0 E=0 N=1 with fault 01")
    for _ in range(3):
        p.skip_closing()
        await p.poll()
        await p.fetch("DATA S=0 E=0 N=1", upto=3)
    p.skip_closing()
    await p.poll()
    await p.fetch("DATA S=0 E=0 N=1 with fault 03")


async def commands(p):
    """Bad commands (R21), one of them behind a held payload (R20); the last one stays incomplete."""
    p.send(0x99, 0x53, 0, 0x53, 65, 0x46, 4, 0x46, 0x53, 0x01, 0x53, 1, 0x42, 0x53, 0, 0x46)
    await p.poll()
    await p.fetch("DATA S=0 E=0 N=1")
    await p.close()
    await p.desk.settle()
    await p.poll()
    await p.fetch("IDLE S=1 E=0")


async def paused(p):
    """The computer takes nothing while a 52 and a 42 wait (section 8)."""
    await p.desk.pause()
    await p.push(frame(DATA, 0, bytes(range(100, 164))), pace="mixed")
    await p.fetch("ACK S=0 E=1")
    await p.push(frame(POLL, 0, bytes(range(64))))
    await p.fetch("NAK S=0 E=1")
    p.desk.resume()
    await p.poll()
    await p.fetch("IDLE S=0 E=1")


STORIES = (idle, data, deliver, wrong, fail, faults, commands, paused)


def right(story, pace):
    """The node keeps to the text: nothing to complain about."""
    async def run(dut):
        p = talk(dut, pace, seed=3)
        await story(p)
        await p.finish()
    run.__name__ = run.__qualname__ = f"right_{story.__name__}_{pace}"
    run.__doc__ = f"story {story.__name__}, the node at the pace {pace}"
    return run


def noticed(bug, story, rule):
    """The node does one thing wrong: the partner has to notice it and to name `rule` first."""
    async def run(dut):
        p = talk(dut, bug=bug)
        try:
            await story(p)
            await p.finish()
        except AssertionError as e:
            first = str(e).splitlines()[0]
            dut._log.info("noticed %s: %s", bug, first)
            if not first.startswith(rule + " broken"):
                raise RuntimeError(f"the partner should have named {rule}, it says: {first}") from None
            return
        raise RuntimeError(f"the partner did not notice that the node is wrong: {bug}")
    run.__name__ = run.__qualname__ = f"noticed_{bug}"
    run.__doc__ = f"story {story.__name__}, node error {bug}: {rule}"
    return run


for _story in STORIES:
    for _pace in ("fast", "slow", "random"):
        _run = right(_story, _pace)
        globals()[_run.__name__] = cocotb.test()(_run)

for _bug, _story, _rule in (
        ("ack_late", data, "R1"), ("stall", paused, "R1"), ("data_late", idle, "R2"), ("release_from_ack", idle, "R3"),
        ("no_end", idle, "R4"), ("sum256", data, "R5"), ("report_buffer", paused, "R5"), ("repeat_told", data, "R6"),
        ("place_first", wrong, "R7"), ("nak_s", wrong, "R8"), ("close_answered", wrong, "R9"), ("old_e", deliver, "R11"),
        ("unclosed_dropped", fail, "R13"), ("other_s_data", wrong, "R14"), ("give_up_3", fail, "R15"),
        ("unfetched_counts", fail, "R15"), ("fault_plus", faults, "R17"), ("fault2_one", faults, "R18"),
        ("fault3_data", faults, "R19"), ("bad53_free", commands, "R20"), ("n127", commands, "R21"),
        ("early_report", data, "section 8"), ("freed_counts", fail, "R15 and section 8"), ("byte_blocks", commands, "R1")):
    _run = noticed(_bug, _story, _rule)
    globals()[_run.__name__] = cocotb.test()(_run)
