# 명령어 카드와 예제 프로그램을 칩의 RTL 에서 호스트 SPI 만으로 돌려 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/instructions/README.md, Check it yourself. Everything goes through the host link and the pins.
PART=k/n runs every n-th card from the k-th on. Each card runs twice: with both flags 0 and with both flags 1 before the example."""
import os

import check
import cocotb
from cards import CARDS
from cocotb.triggers import ClockCycles, FallingEdge, First, ReadOnly, RisingEdge, Timer, with_timeout
from cocotb.utils import get_sim_time
from test import Bench

CLK = 20
PART, PARTS = (int(x) for x in os.environ.get("PART", "0/1").split("/"))
TODO = [c for c in CARDS if c.get("example")][PART::PARTS]


def clocks():
    return round(get_sim_time("ns") / CLK)


def driven(dut):
    return int(dut.uio_out.value), int(dut.uio_oe.value)


async def load(b, command, text, first=0):
    """Writes the words of a program from word first on. The address is one byte, so words above 255 are reached from 255 on."""
    ws = check.peasm.assemble(text)[0]
    used = max([k for k in range(min(256, len(ws))) if ws[k]] + [first]) + 1
    for a, e in [(first, used)] + ([(255, len(ws))] if len(ws) > 256 else []):
        await b.xfer([command, a] + [x for w in ws[a:e] for x in (w >> 8, w & 255)])


async def watch(b, got):
    """The clock numbers of the two changes of P7 and of every change of P0 between them."""
    d = b.dut
    while True:
        p7, p0 = b.level(7), b.level(0)
        await First(d.p7.value_change, d.p0.value_change)
        await ReadOnly()
        if b.level(7) != p7:
            got["end" if b.level(7) else "start"] = clocks()
        if b.level(0) != p0 and got["start"] is not None and (got["end"] is None or got.get("late_p0")):
            got["p0"].append(clocks())
        await Timer(1, "ps")


async def other_side(b, card, got):
    """The other device and the host: their changes count from the start of the example."""
    if "clock" in card:
        while True:
            b.drive(1, 1)
            await ClockCycles(b.dut.clk, card["clock"] // 2)
            b.drive(1, 0)
            got["falls"].append(clocks())
            await ClockCycles(b.dut.clk, card["clock"] // 2)
    await FallingEdge(b.dut.p7)
    for at, pin, level in card.get("device", []):
        await ClockCycles(b.dut.clk, at)
        b.drive(pin, level)


async def run_card(b, card, flags):
    d = b.dut
    await b.xfer([0x01, 0])
    await b.xfer([0x12, check.SAVE + 8, 0])          # no exit yet, so that an old result cannot pass
    for p in range(8):
        b.drive(p, check.device(card).get(p))
    gpi = check.words(card["before"]).get("gpi", 0)
    b.ui = b.ui & 7 | gpi << 3
    d.ui_in.value = b.ui
    for a, v in check.memory(card).items():
        await b.xfer([0x12, a, v])
    await load(b, 0x10, check.program(card, flags), check.MAIN)
    if "core1" in card:
        await load(b, 0x14, "\n".join(check.lines(card["core1"])))
    if "capture" in card:
        await b.xfer([0x30, 0x01, 0])
    got = dict(start=None, end=None, p0=[], sent=[], falls=[], late_p0="launch" in card or "late" in card)
    await b.xfer([0x01, 4])
    tasks = [cocotb.start_soon(watch(b, got)), cocotb.start_soon(other_side(b, card, got))]
    await b.xfer([0x01, 0b01001 if "core1" in card else 1])
    for byte in card.get("host", []):
        await b.xfer([0x20, byte])
    for _ in range(200):
        st = (await b.xfer([0x03, *[0] * 7]))[1:]
        if st[3] & 7:
            got["sent"] += (await b.xfer([0x21, *[0] * (st[3] & 7)]))[1:]
        if halted(st):
            break
    got["halted"] = halted(st)
    for t in tasks:
        t.cancel()
    got["out"], got["oe"] = driven(d)
    got["gpo"] = int(d.uo_out.value) >> 2
    got["saved"] = (await b.xfer([0x13, check.SAVE, *[0] * 10]))[2:]
    got["mem"] = {int(k[1:]): (await b.xfer([0x13, int(k[1:]), 0]))[2] for k in check.words(card["after"]) if k[0] == "m"}
    if "capture" in card:
        st = (await b.xfer([0x03, *[0] * 8]))[1:]
        got["capture"] = st[0] & 3, st[4] & 63
    return got


def halted(st):
    return bool(st[0] >> 6 & 1)


async def run_cards(dut):
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 130)
    await load(b, 0x10, check.program(TODO[0], (0, 0)))
    wrong = []
    for c in TODO:
        for flags in ((0, 0), (1, 1)):
            got = await with_timeout(run_card(b, c, flags), 4, "ms")
            bad = check.judge(c, flags, got)
            if "launch" in c and not got["p0"]:
                bad.append("P0 did not change")
            elif "launch" in c:
                off = min((got["p0"][0] - f for f in got["falls"]), key=abs)
                if abs(off - c["launch"]) > 1:
                    bad.append(f"P0 changed {off} clocks from the edge, not {c['launch']}")
            if "capture" in c and (got["capture"][0] > 0, got["capture"][1] > 0) != (bool(c["capture"]), bool(c["capture"])):
                bad.append(f"the recorder is in state {got['capture'][0]} with {got['capture'][1]} entries")
            if bad:
                wrong.append(f"{c['name']} with Z, C = {flags}: {'; '.join(bad)}")
                dut._log.error(wrong[-1])
    dut._log.info(f"{len(TODO)} cards, {2 * len(TODO)} runs on the circuit, {len(wrong)} wrong")
    assert not wrong, f"{len(wrong)} wrong, first: {wrong[0]}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_cards(dut):
    await run_cards(dut)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_programs(dut):
    """sum.pe, largest.pe and multiply.pe: the host writes the numbers, runs the program and reads the result."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 130)
    for name, mem, want in check.PROGRAMS:
        await b.xfer([0x01, 0])
        await b.xfer([0x12, 0, *mem])
        await b.run_program(text=check.source(name))
        for _ in range(200):
            if halted((await b.xfer([0x03, 0]))[1:]):
                break
        got = (await b.xfer([0x13, 16, *[0] * (len(want))]))[-len(want):]
        assert got == want, f"{name} {mem}: {got}, not {want}"
        dut._log.info(f"{name} {mem}: {got}")
