# inv_od 노드가 프레임 밖에 보관하는 양(글 7.3, 64 바이트 미만)을 칩의 메모리에서 세고, 기다리는 보고가 많아도 잃지 않는지 보는 시험
"""One rule of spec.md, the last sentence of 7.3:

    "Reports are sent in cause order. Beside the running frame the node keeps only the coded fields of the request and of the
    loaded answer and a few counters (under 64 bytes)."

What can pile up in the node are the reports of rejected requests (E0): after a rejection CLK is released within 30 us (6), so
the partner can send the next wrong request while the computer has not fetched the report of the one before.

The wires do not show what a node keeps, so test_memory looks into the chip. A soft reset leaves the memory as it is, and
therefore two small programs can run before and after the node's program: PAINT sets all 1024 bytes that a program of core 0 can
store to one value, and COUNT counts the bytes that have another value. test_reports looks at the same rule from outside."""
import glob
import os

import cocotb
from cocotb.triggers import ClockCycles

import node
from partner_inv_od import FASTEST, MARK, US, Talk, frame, now
from peasm import assemble
from test_inv_od import CLK, DATA, begin, finish

LIMIT = 64                                         # "under 64 bytes"
FRAME = 16                                         # "beside the running frame": the 16 bytes of section 3

PAINT = """
        ldi r0, {paint}
        ldi r1, 0
all:    stx r0, 0:[r1]
        stx r0, 1:[r1]
        stx r0, 2:[r1]
        stx r0, 3:[r1]
        djnz r1, all
        halt
"""
COUNT = "ldi r4, {paint}\n ldi r5, 0\n ldi r1, 0\n" + "".join(f"""
        ldi r2, 0
        ldi r3, 0
p{page}:     ldx r0, {page}:[r1]
        cmp r0, r4
        jz  s{page}
        addi r2, 1
        adc r3, r5
s{page}:     djnz r1, p{page}
        txb r3
        txb r2
""" for page in range(4)) + "halt\n"


async def run_tool(bench, text, paint):
    """One of the two programs above on hart 0, in place of the node's program."""
    words, _ = assemble(text.format(paint=paint))
    await bench.xfer([0x01, 0])                    # both harts stop
    await bench.load(words)
    await bench.xfer([0x01, 4])                    # soft reset
    await bench.xfer([0x01, 1])


async def begin_painted(dut, paint):
    """The same as begin() of the round, but the node's program finds the paint in the memory."""
    bench, pc = await node.start_node(dut)
    programs = glob.glob(os.path.join(node.HERE, "..", "firmware", "*.pe"))
    assert len(programs) == 1, "this test counts the memory of core 0 only, and here is a program for core 1 too"
    async with pc.lock:
        await run_tool(bench, PAINT, paint)
        await ClockCycles(dut.clk, 256 * 5 * 2 + 50)
        await bench.xfer([0x01, 0])
        harts = await node._load(bench, programs[0], 0x10, 0x02, "hart1")
        await bench.xfer([0x01, 4])
        await bench.xfer([0x01, harts])
        await ClockCycles(dut.clk, 2500)
    talk = Talk(bench, pc, now() - 50 * US, CLK, DATA)
    await talk.power_on()
    return bench, pc, talk


async def count(bench, paint):
    """How many bytes of each quarter of the memory do not have the paint any more."""
    await run_tool(bench, COUNT, paint)
    got = []
    while len(got) < 8:
        waiting = (await bench.status())[3] & 7
        got += (await bench.xfer([0x21] + [0] * waiting))[1:]
    return [got[k] << 8 | got[k + 1] for k in range(0, 8, 2)]


ANSWER = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xAB, 0xBB, 0xCC, 0xDD, 0xEE]       # 14 coded bytes
FIELD = [0x1E, 0x2D, 0x3C, 0x4B, 0x69, 0x78, 0x87, 0x96, 0xB4, 0xC3, 0xD2, 0xE1, 0xF0, 0x0F]


async def reject(talk, code):
    """A wrong request with this code, as fast as the text allows. All 14 bytes of the field are in use."""
    if code == 1:
        return await talk.refuse(frame(14, FIELD), 1, "R14", stop=(0, "high"), pace=FASTEST)
    data = {2: frame(14, FIELD, check=0xFF), 3: frame(0x1E, FIELD), 4: frame(14, [MARK, 0] + FIELD[2:])}[code]
    await talk.refuse(data, code, "R13" if code == 2 else "R15", pace=FASTEST)


def mixed(waiting):
    """The codes of so many wrong requests. In the first ten no two neighbours are equal."""
    return [2, 1, 3, 1, 4, 1, 2, 1, 3, 1] + [1] * (waiting - 10)


@cocotb.test()
async def test_memory(dut):
    """An answer is loaded, the computer does not fetch, and 42, then 43 reports wait: beside a frame under 64 bytes are in use.

    Every byte of memory counts that the program has changed since its start (so it must set its own start values: after the paint
    no byte is 0). From this sum 16 bytes are taken off, as if the program had a separate place for the running frame, so that the
    count is not too high for a program that keeps the rule. Registers and the queue to the computer are not counted. inv_od.pe
    as handed in comes to 63 bytes with 42 reports and to 64 with 43: this is the edge. The second talk has another paint, because
    a byte that happens to have the value of the paint is not seen."""
    for paint, waiting in ((0xA5, 42), (0x5A, 43)):
        bench, pc, talk = await begin_painted(dut, paint)
        await talk.ready(talk.load(ANSWER))
        await pc.lock.acquire()                    # from now on the computer does not look at the node
        for code in mixed(waiting):
            await reject(talk, code)
        await bench.xfer([0x01, 0])                # both harts stop: the memory stays as it is
        talk.stop()
        pc.lock.release()
        await node.end_node(bench, pc)
        used = await count(bench, paint)
        dut._log.info(f"MEMORY {waiting} reports wait: {sum(used)} bytes in use, by quarters {used}")
        kept = sum(used) - FRAME
        assert kept < LIMIT, (f"7.3: {waiting} reports wait for the computer, and beside a frame of {FRAME} bytes the program uses "
                              f"{kept} bytes of memory; the text allows under {LIMIT}")


@cocotb.test()
async def test_reports(dut):
    """The computer does not fetch while 43 requests are rejected, and again while 259 are; then all reports come, in their order.

    The 43 are those of test_memory: what the node had in its memory there must be enough for all of their reports. The 259 have
    no end, all of them. Their reports are equal, so a counter can hold them, and "a few counters" is what the text gives the
    node. A node that keeps something for each report does not get this far in under 64 bytes. Neither does one with a list of 256
    bytes: two reports are in the queue to the computer and one is on its way there, so with the 259th the list runs over."""
    bench, pc, talk = await begin(dut)
    for codes in (mixed(43), [1] * 259):
        await talk.ready(talk.load(ANSWER))
        away = cocotb.start_soon(talk.desk.away(sum(55 if code == 1 else 370 for code in codes) * US))
        for code in codes:
            await reject(talk, code)
        await talk.exchange(coded=FIELD, pace=FASTEST, about="(R16: after a rejection the loaded answer is sent)")
        await away
    await finish(bench, pc, talk)
