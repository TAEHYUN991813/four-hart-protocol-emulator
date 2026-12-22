# int6 블록들이 만나는 곳(CS 글리치와 host 명령, .h 쓰기와 PEL, MBIST 중 step, step 과 tick)의 결함 수정을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Where two features of branch int6 meet (found by a review on 2026-11-14, reproduced in a
scratch copy before the fix):

- test_cs_glitch_ignored: a CS_N high pulse of 1 to 3 clocks inside a transaction is
  ignored (the bytes after it stay data of the same command); 4 clocks or more end the
  transaction. Before the fix a 3-clock pulse turned PROG_W data 01 03 into a CTRL byte that
  started two harts.
- test_h_write_keeps_pel_bit: a launch (PEL) that fires on another output bit of the hart in
  the clock the hart executes a .h write keeps its bit; before the fix the .h write landed
  all eight bits a clock later and undid the launch (a 20 ns pulse). Harts 0 to 3.
- test_h_same_bit_pel (panel 2026-11-14, R-2, V-5): a launch on the pin of a one-pin .h write
  in the clock between loses to the held write (the later write wins), also when the pin
  already had the written level; before the fix the launch won then. Harts 0 to 3 (panel
  2026-11-15, V2-3).
- test_h_port_form_pel (panel 2026-11-15, V2-3): wrp.h lands only the bits it changes: a
  launch on such a bit loses to it, a launch on a bit it leaves keeps its value. Harts 0 to 3.
- test_step_waits_for_mbist: a debug step written while the SRAM self test runs is taken
  after the test; before the fix it was spent and lost.
- test_step_is_one_tick: whatever clock the host's step write lands in, the hart's run
  input (go) is high for exactly its own clock and the next one, so a tick generator that
  runs with the hart moves two clocks per step. Harts 0 to 3.
- test_step_not_rearmed (panel 2026-11-14, R-4): a step write for one hart in the clock
  another hart spends its waiting step (after the SRAM self test) does not arm the spent
  step again; before the fix that hart stepped twice.
- test_inject_waits_for_mbist (R-3, V-6): an injection written while the SRAM self test
  runs does not run during it; the test passes, and the word runs once on its hart after it.
- test_inject_waits_for_mbist_core1 (panel 2026-11-15, V2-2): the same for hart 2 of core 1,
  through host commands only.
- test_inject_retarget_dropped (R-3): an injection waits for the self test, and the next
  injection's hart byte (register 9) is written before the test ends; the waiting word is
  dropped, not run on the new hart; before the fix it ran on the new hart.
- test_go_phase_on_resume (R-6, what docs/debug.md states): a step starts the hart's go in
  its own clock at every write phase; a start by CTRL and the clear of a breakpoint start go
  in the hart's own clock or in the clock before it (both seen over four write phases), so
  the hart's tick generator can count one clock more there. Either way the hart executes
  its first instruction in its first own clock with go.
"""
import os

import cocotb
from cocotb.handle import Force, Release
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge
from late_check import no_late_at_end

from test import Bench, SPI_HALF, assemble

GL = os.environ.get("GATES") == "yes"
SPIN = "loop: nop\nnop\njmp loop\nhart1:\nl1: jmp l1\n"


async def setup(b, text=SPIN):
    await b.start()
    await ClockCycles(b.dut.clk, 150)
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, labels.get("hart1", 0)])
    await b.xfer([0x01, 4])          # soft reset, run bits 0
    return words


async def xfer_with_cs_pulse(b, first, after, pulse):
    """One transaction for the host: `first`, CS_N high for `pulse` clocks, `after`."""
    dut = b.dut
    b.ui &= ~2
    dut.ui_in.value = b.ui
    await ClockCycles(dut.clk, SPI_HALF)
    for i, byte in enumerate(first + after):
        if i == len(first):
            b.ui |= 2
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, pulse)
            b.ui &= ~2
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, SPI_HALF)
        for bit in range(7, -1, -1):
            b.ui = (b.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
            dut.ui_in.value = b.ui
            await ClockCycles(dut.clk, SPI_HALF)
            await b._sck(1)
            await b._sck(0)
    b.ui |= 2
    dut.ui_in.value = b.ui
    await ClockCycles(dut.clk, SPI_HALF)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_cs_glitch_ignored(dut):
    b = Bench(dut)
    await setup(b)
    for pulse in (1, 2, 3):
        await xfer_with_cs_pulse(b, [0x10, 0x40], [0x01, 0x03], pulse)
        st = await b.status()
        assert (st[0] >> 4) & 3 == 0, f"CS_N pulse of {pulse} clocks: run bits {(st[0] >> 4) & 3} set"
        got = (await b.xfer([0x11, 0x40, 0, 0]))[2:]
        assert got == [0x01, 0x03], f"CS_N pulse of {pulse} clocks: word 0x40 = {got}"
        await b.xfer([0x10, 0x40, 0, 0])
    # Four clocks high end the transaction: the next bytes are a command again.
    await xfer_with_cs_pulse(b, [0x10, 0x40], [0x01, 0x00], 4)
    got = (await b.xfer([0x11, 0x40, 0, 0]))[2:]
    assert got == [0, 0], f"a 4-clock CS_N high did not end PROG_W: word 0x40 = {got}"
    cocotb.log.info("CS_N pulses of 1, 2, 3 clocks ignored inside PROG_W; 4 clocks end it")


async def setup_core(b, core, text):
    """Program one core (PROG_W 0x10 or 0x14, START1 or START3), soft reset, run bits 0."""
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    data = [0x14 if core else 0x10, 0]
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    s = labels.get("hart1", 0)
    await b.xfer([0x04 if core else 0x02] + ([s >> 8, s & 0xFF] if s > 255 else [s]))
    await b.xfer([0x01, 4])
    return words


async def h_with_pel(b, hart, hw, pin, val):
    """Run hart `hart` (0 to 3) of the loaded program; in the clock it executes the word hw (a .h write),
    fire a launch (PEL) on output bit `pin` of the same hart with value `val`. Returns the
    hart's output register three clocks later."""
    dut = b.dut
    core, slot = hart >> 1, hart & 1
    u = dut.user_project.u_core1 if core else dut.user_project.u_core

    async def fire():
        for _ in range(4000):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if int(u.ins.value) == hw and int(u.slot.value) == slot and int(u.exec.value):
                break
        else:
            raise AssertionError(f"hart {hart}: the .h write never executed")
        await FallingEdge(dut.clk)
        u.pel_fire.value = Force(1)
        u.pel_fire_hart.value = Force(slot)
        u.pel_fire_pin.value = Force(pin)
        u.pel_fire_val.value = Force(val)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        for sig in (u.pel_fire, u.pel_fire_hart, u.pel_fire_pin, u.pel_fire_val):
            sig.value = Release()

    task = cocotb.start_soon(fire())
    await b.xfer([0x01, 1 << (hart + core)])     # CTRL run bits 0, 1, 3, 4
    await task
    await ClockCycles(dut.clk, 3)
    await ReadOnly()
    out = int((u.out1_q if slot else u.out0_q).value)
    await RisingEdge(dut.clk)
    await b.xfer([0x01, 4])
    return out


HPEL_H = {0: "low 2\nnop\nhigh.h 3\nhalt\nhart1: halt\n",
          1: "halt\nhart1:\nlow 2\nnop\nhigh.h 3\nhalt\n"}


@cocotb.test(skip=GL, timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_h_write_keeps_pel_bit(dut):
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 150)
    got = []
    # Harts 0 to 3 (core 0 slots 0 and 1, core 1 slots 0 and 1): a launch on pin 2 (value 1)
    # of the hart in the clock it executes high.h 3 keeps its bit, and the .h write lands.
    for hart in range(4):
        text = HPEL_H[hart & 1]
        words = await setup_core(b, hart >> 1, text)
        hw = words[2] if hart & 1 == 0 else words[3]
        out = await h_with_pel(b, hart, hw, 2, 1)
        got.append(out)
        assert out >> 2 & 1, f"hart {hart}: the launch on pin 2 was undone by the .h write: out {out:#04x}"
        assert out >> 3 & 1, f"hart {hart}: the .h write did not land: out {out:#04x}"
    cocotb.log.info(f"a launch on pin 2 in the clock of high.h 3 keeps its bit on harts 0 to 3: "
                    f"{[f'{x:#04x}' for x in got]}")


def on_slot(slot, body):
    """A program whose slot `slot` of the core runs `body` (with the label hw on the .h
    write) and whose other slot halts."""
    return f"{body}hart1: halt\n" if slot == 0 else f"halt\nhart1:\n{body}"


async def h_case(b, hart, body, pin, val):
    """Load `body` for hart `hart` (0 to 3), fire a launch on `pin` with `val` in the clock
    it executes the word at hw, and return its output register (h_with_pel)."""
    text = on_slot(hart & 1, body)
    words = await setup_core(b, hart >> 1, text)
    return await h_with_pel(b, hart, words[assemble(text)[1]["hw"]], pin, val)


@cocotb.test(skip=GL, timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_h_same_bit_pel(dut):
    """A launch on the same pin (value 0) in the clock the hart executes high.h 3: the .h
    write lands a clock later and wins (docs/isa3.md), whether the pin was already high or
    low. Harts 0 to 3 (panel 2026-11-15, V2-3): with the pin already high, the mask of the
    one-pin form (pin_mask) and the bits the write changes (none) differ, so a hart whose
    held mask is the changed bits loses the pin to the launch."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 150)
    got = {}
    for hart in range(4):
        for name, first in (("already_high", "high 3"), ("was_low", "low 3")):
            got[(hart, name)] = await h_case(b, hart, f"{first}\nnop\nhw: high.h 3\nhalt\n", 3, 0)
    assert all(v >> 3 & 1 for v in got.values()), f"the launch beat the later .h write: {got}"
    cocotb.log.info(f"high.h 3 wins over a launch of pin 3 in the clock between on harts 0 to 3: "
                    f"{ {k: f'{v:#04x}' for k, v in got.items()} }")


H_PORT = [
    # (name, body, launch pin, launch value, output register expected) as the model's cases
    # in test_isa3.test_isa3_model_h_masks
    ("wrp.h changes bit 3, launch of pin 3 to 0", "ldi r1, 0x08\nhw: wrp.h r1\nhalt\n", 3, 0, 0x08),
    ("wrp.h leaves bit 3, launch of pin 3 to 0", "high 3\nldi r1, 0x08\nhw: wrp.h r1\nhalt\n", 3, 0, 0x00),
    ("wrp.h changes bit 3, launch of pin 2 to 1", "ldi r1, 0x08\nhw: wrp.h r1\nhalt\n", 2, 1, 0x0C),
]


@cocotb.test(skip=GL, timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_h_port_form_pel(dut):
    """The port form (wrp.h) lands only the bits it changes (docs/isa3.md, panel 2026-11-15
    V2-3): a launch in the clock between on a bit the write changes loses to it, a launch on a
    bit the write leaves keeps its value, and a launch on another bit stays. Harts 0 to 3, the
    three cases of the reference model's unit test in the RTL."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, 150)
    got, bad = {}, []
    for hart in range(4):
        for name, body, pin, val, want in H_PORT:
            out = await h_case(b, hart, body, pin, val)
            got[(hart, name)] = out
            if out != want:
                bad.append((hart, name, f"{out:#04x}", f"want {want:#04x}"))
    assert not bad, f"port-form .h writes against a launch: {bad}"
    cocotb.log.info(f"wrp.h against a launch in the clock between, harts 0 to 3: "
                    f"{ {k: f'{v:#04x}' for k, v in got.items()} }")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_step_waits_for_mbist(dut):
    b = Bench(dut)
    await setup(b)
    pc0 = (await b.status())[1]
    await b.xfer([0x48, 0x02, 0])         # MBIST of the capture SRAM, March C-
    busy = (await b.xfer([0x49, 0]))[1] >> 7
    assert busy, "the self test did not start"
    await b.xfer([0x50, 0x08, 0x01])      # step hart 0 while it runs
    assert (await b.status())[1] == pc0, "a hart ran during the self test"
    for _ in range(100):
        await ClockCycles(dut.clk, 200)
        if not (await b.xfer([0x49, 0]))[1] >> 7:
            break
    await ClockCycles(dut.clk, 10)
    pc1 = (await b.status())[1]
    pend = (await b.xfer([0x51, 0x08, 0]))[2]
    assert pc1 == pc0 + 1 and pend == 0, f"step after the self test: pc0 {pc0} -> {pc1}, pending {pend:#x}"
    cocotb.log.info(f"a step written during MBIST ran after it: pc0 {pc0} -> {pc1}")


@cocotb.test(skip=GL, timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_step_is_one_tick(dut):
    b = Bench(dut)
    await setup(b)
    go = dut.user_project.go
    widths = {}

    state = {"on": True, "n": 0, "h": 0}

    async def count():
        while state["on"]:
            await RisingEdge(dut.clk)
            await ReadOnly()
            state["n"] += (int(go.value) >> state["h"]) & 1

    for h in range(4):
        widths[h] = []
        for delay in range(6):
            await ClockCycles(dut.clk, delay)
            state["on"], state["n"], state["h"] = True, 0, h
            task = cocotb.start_soon(count())
            await b.xfer([0x50, 0x08, 1 << h])
            await ClockCycles(dut.clk, 20)
            state["on"] = False
            await task
            await RisingEdge(dut.clk)
            widths[h].append(state["n"])
    assert all(w == [2] * 6 for w in widths.values()), f"go of hart h per step: {widths} clocks"
    cocotb.log.info(f"go of each hart 0 to 3 is two clocks per step for six write phases: {widths}")


@cocotb.test(skip=GL, timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_step_not_rearmed(dut):
    """A step of hart 0 waits while the SRAM self test runs; a step of hart 1 is written
    across the clocks around the end of the test. Hart 0 steps once and hart 1 once at every
    phase, also when the write lands in the clock hart 0 spends its waiting step."""
    b = Bench(dut)
    await setup(b, "loop: nop\nnop\njmp loop\nhart1:\nl1: nop\nnop\njmp l1\n")
    mb = dut.user_project.u_mbist
    d = dut.user_project.u_dbg
    res, met = [], 0
    for target in range(4760, 4772):
        await b.xfer([0x01, 4])
        st = await b.status()
        p0, p1 = st[1], st[2]
        await b.xfer([0x48, 0x02, 0])       # MBIST of the capture SRAM, March C-
        await b.xfer([0x50, 0x08, 0x01])    # step hart 0: waits for the end of the test
        while int(mb.cyc.value) < target:
            await ClockCycles(dut.clk, 1)
        seen = {"same": False, "on": True}

        async def watch():
            while seen["on"]:
                await RisingEdge(dut.clk)
                await ReadOnly()
                # The register write and the spend of hart 0's step at the same edge.
                spend0 = (int(d.step.value) & 1) and (int(d.mine.value) & 1) and not int(d.hold.value)
                if int(d.we.value) and int(d.waddr.value) == 8 and spend0:
                    seen["same"] = True
        w = cocotb.start_soon(watch())
        await b.xfer([0x50, 0x08, 0x02])    # step hart 1
        while int(dut.user_project.mb_busy.value):
            await ClockCycles(dut.clk, 10)
        await ClockCycles(dut.clk, 20)
        seen["on"] = False
        await w
        await RisingEdge(dut.clk)
        st = await b.status()
        res.append((target, st[1] - p0, st[2] - p1))
        met += seen["same"]
    assert met >= 1, f"no phase put the step write in the clock hart 0 spends its step: {res}"
    assert all(r[1:] == (1, 1) for r in res), f"(phase, pc0 step, pc1 step): {res}"
    cocotb.log.info(f"one step each for 12 write phases, {met} with the write in the spend clock: {res}")


async def mbist_done(b, clocks=6000):
    """Wait for the self test to end and return its first result byte."""
    for _ in range(clocks // 200 + 20):
        r = (await b.xfer([0x49, 0]))[1]
        if not r & 0x80:
            return r
        await ClockCycles(b.dut.clk, 200)
    raise AssertionError("MBIST still busy")


async def inject(b, hart, text):
    """One injection transaction (DBG_W registers 9, 10, 11)."""
    w = assemble(text + "\n")[0][0]
    await b.xfer([0x50, 0x09, hart, w >> 8, w & 0xFF])


async def out_fifo(b):
    st = (await b.xfer([0x03, 0, 0, 0, 0]))[1:]
    n = st[3] & 7
    return (await b.xfer([0x21] + [0] * n))[1:] if n else []


@cocotb.test(skip=GL, timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_inject_waits_for_mbist(dut):
    b = Bench(dut)
    await setup(b)
    await inject(b, 1, "ldi r3, 0xA5")           # hart 1 r3 = 0xA5 (hart 0 r3 stays 0)
    assert (await b.xfer([0x51, 0x0B, 0]))[2] == 0, "the first injection was not taken"
    pcs = (await b.status())[1:3]
    # MBIST of the core 0 shared SRAM, March C- with five backgrounds (25,604 clocks).
    r = (await b.xfer([0x48, 0x09, 0]))[2]
    assert r == 0x89, f"the self test did not start: {r:#04x}"
    await inject(b, 1, "txb r3")                 # waits for the end of the test
    seen = []
    for _ in range(3):
        await ClockCycles(dut.clk, 1000)
        pend = (await b.xfer([0x51, 0x0B, 0]))[2] & 1
        fifo = await out_fifo(b)
        busy = (await b.xfer([0x49, 0]))[1] >> 7   # read last: still busy after the two reads
        seen.append((busy, pend, fifo))
    assert all(x == (1, 1, []) for x in seen), f"(busy, pending, FIFO) during MBIST: {seen}"
    r = await mbist_done(b, 30000)
    assert r == 0x49, f"MBIST result {r:#04x} (want done, pass, five backgrounds, macro 1)"
    await ClockCycles(dut.clk, 10)
    got = await out_fifo(b)
    pend = (await b.xfer([0x51, 0x0B, 0]))[2] & 1
    assert got == [0xA5] and pend == 0, f"after MBIST: FIFO {got}, pending {pend}"
    assert (await b.status())[1:3] == pcs, "a PC moved"
    cocotb.log.info(f"an injection during MBIST waited (busy, pending, FIFO {seen}) and ran once on hart 1: {got}")


async def out_fifo1(b):
    """Core 1's out FIFO: STATUS2 (0x05) byte 3 bits 2..0, then FIFO_R1 (0x23)."""
    st = (await b.xfer([0x05, 0, 0, 0, 0]))[1:]
    n = st[3] & 7
    return (await b.xfer([0x23] + [0] * n))[1:] if n else []


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_inject_waits_for_mbist_core1(dut):
    """The same for core 1 (panel 2026-11-15, V2-2: project.v holds inj_req[1] while the self
    test runs): an injection into hart 2 written during the self test of core 0's shared
    SRAM waits, and runs once after it. Seen through host commands only (DBG_R register 11,
    STATUS2, FIFO_R1, MBIST_R)."""
    b = Bench(dut)
    await setup(b)
    await setup_core(b, 1, SPIN)
    await inject(b, 2, "ldi r3, 0xA5")           # hart 2 r3 = 0xA5
    assert (await b.xfer([0x51, 0x0B, 0]))[2] == 0, "the first injection was not taken"
    pcs = (await b.xfer([0x05, 0, 0, 0]))[2:4]    # pc2, pc3
    r = (await b.xfer([0x48, 0x09, 0]))[2]       # core 0's shared SRAM, five backgrounds
    assert r == 0x89, f"the self test did not start: {r:#04x}"
    await inject(b, 2, "txb r3")                 # waits for the end of the test
    seen = []
    for _ in range(3):
        await ClockCycles(dut.clk, 1000)
        pend = (await b.xfer([0x51, 0x0B, 0]))[2] & 1
        fifo = await out_fifo1(b)
        busy = (await b.xfer([0x49, 0]))[1] >> 7   # read last: still busy after the two reads
        seen.append((busy, pend, fifo))
    assert all(x == (1, 1, []) for x in seen), f"(busy, pending, core 1 FIFO) during MBIST: {seen}"
    r = await mbist_done(b, 30000)
    assert r == 0x49, f"MBIST result {r:#04x} (want done, pass, five backgrounds, macro 1)"
    await ClockCycles(dut.clk, 10)
    got = await out_fifo1(b)
    pend = (await b.xfer([0x51, 0x0B, 0]))[2] & 1
    assert got == [0xA5] and pend == 0, f"after MBIST: core 1 FIFO {got}, pending {pend}"
    assert (await b.xfer([0x05, 0, 0, 0]))[2:4] == pcs, "a PC of core 1 moved"
    cocotb.log.info(f"an injection into hart 2 during MBIST waited (busy, pending, FIFO {seen}) and ran once: {got}")


@cocotb.test(skip=GL, timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_inject_retarget_dropped(dut):
    b = Bench(dut)
    await setup(b, "loop: nop\nnop\njmp loop\nhart1:\nl1: nop\nnop\njmp l1\n")
    u = dut.user_project
    mb, d = u.u_mbist, u.u_dbg
    first = assemble("jmp 0x30\n")[0][0]
    second = assemble("ldi r0, 1\n")[0][0]
    out, critical = [], 0
    for lead in (530, 470, 410, 350, 290):
        await b.xfer([0x01, 4])
        await b.xfer([0x48, 0x02, 0])                                   # MBIST of the capture SRAM
        assert (await b.xfer([0x49, 0]))[1] >> 7, "MBIST did not start"
        await b.xfer([0x50, 0x09, 0x00, first >> 8, first & 0xFF])     # jmp 0x30 into hart 0: waits
        while int(mb.cyc.value) < 5124 - lead:
            await ClockCycles(dut.clk, 1)
        ev = {"on": True, "n": 0, "acks": [], "w9": None, "w11": None, "end": None}

        async def watch():
            busy_prev = 1
            while ev["on"]:
                await RisingEdge(dut.clk)
                await ReadOnly()
                ev["n"] += 1
                busy = int(u.mb_busy.value)
                if busy_prev and not busy:
                    ev["end"] = ev["n"]
                busy_prev = busy
                if int(d.we.value):
                    a = int(d.waddr.value)
                    if a == 9 and ev["w9"] is None:
                        ev["w9"] = ev["n"]
                    if a == 11 and ev["w11"] is None:
                        ev["w11"] = ev["n"]
                ack = int(u.inj_ack.value)
                if ack:
                    ev["acks"].append((int(u.inj_word.value), (ack >> 1) * 2 + int(u.inj_hart.value)))
        w = cocotb.start_soon(watch())
        await b.xfer([0x50, 0x09, 0x01, second >> 8, second & 0xFF])   # the next injection: hart 1
        while int(u.mb_busy.value):
            await ClockCycles(dut.clk, 10)
        await ClockCycles(dut.clk, 20)
        ev["on"] = False
        await w
        await RisingEdge(dut.clk)
        pc0, pc1 = (await b.status())[1:3]
        order = "end<w9" if ev["end"] < ev["w9"] else ("w9<=end<w11" if ev["end"] < ev["w11"] else "w11<=end")
        out.append((lead, order, [(hex(x), h) for x, h in ev["acks"]], pc0, pc1))
        assert (first, 1) not in ev["acks"] and pc1 != 0x30, f"the waiting word ran on hart 1: {out[-1]}"
        if order == "end<w9":
            assert ev["acks"] == [(first, 0), (second, 1)], out[-1]
        else:
            critical += order == "w9<=end<w11"
            assert ev["acks"] == [(second, 1)], f"the waiting word was not dropped: {out[-1]}"
    assert critical >= 1, f"no phase ended the self test between registers 9 and 11: {out}"
    cocotb.log.info(f"(lead, order, words run (word, hart), pc0, pc1): {out}")


@cocotb.test(skip=GL, timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_go_phase_on_resume(dut):
    """The phase of go[0] after a start by CTRL, after the clear of hart 0's breakpoint and
    after a step, at four write phases each: the slot of core 0 in the first clock of go[0]
    (0 is hart 0's own clock) and the clock of hart 0's first execution after it. The panel
    of 2026-11-14 (R-6) proposed to align the first two to the hart's tick as the step is;
    that needed a change of the reference model (tools/peiss takes CTRL's run bits clock by
    clock, and test_iss_diff.test_iss_random_tick then failed), so the RTL keeps the phase
    difference and this test pins it."""
    b = Bench(dut)
    await setup(b)
    u = dut.user_project.u_core
    go = dut.user_project.go
    out = []
    for how in ("ctrl", "bp_clear", "step"):
        for delay in range(4):
            await b.xfer([0x01, 4])
            await b.xfer([0x50, 0x00, 0x00])                 # breakpoint of hart 0 off
            if how == "bp_clear":
                await b.xfer([0x50, 0x00, 0x80, 0x00])       # breakpoint at word 0
                await b.xfer([0x01, 1])                      # run: held at word 0
            await ClockCycles(dut.clk, delay)
            first = {}

            async def watch():
                n = 0
                while n < 400 and "exec" not in first:
                    await RisingEdge(dut.clk)
                    await ReadOnly()
                    n += 1
                    if "go" not in first and int(go.value) & 1:
                        first["go"] = (n, int(u.slot.value))
                    if int(u.exec.value) and int(u.slot.value) == 0:
                        first["exec"] = n
            w = cocotb.start_soon(watch())
            if how == "ctrl":
                await b.xfer([0x01, 1])
            elif how == "bp_clear":
                await b.xfer([0x50, 0x00, 0x00])
            else:
                await b.xfer([0x50, 0x08, 0x01])
            await w
            await RisingEdge(dut.clk)
            (n_go, slot), n_ex = first["go"], first["exec"]
            out.append((how, delay, slot, n_ex - n_go))
    await b.xfer([0x01, 4])
    slots = {h: {o[2] for o in out if o[0] == h} for h in ("ctrl", "bp_clear", "step")}
    assert slots == {"ctrl": {0, 1}, "bp_clear": {0, 1}, "step": {0}}, f"(how, delay, slot, exec - go): {out}"
    assert all(o[3] == o[2] for o in out), f"first execution not in the first own clock: {out}"
    cocotb.log.info(f"(how, write delay, slot of the first go[0], clocks to the first execution): {out}")
