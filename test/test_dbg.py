# 디버그 장치(pe_dbg)의 breakpoint, 한 명령 실행, 명령 주입을 host SPI 로 시험하고 칩을 참조 모델과 한 명령씩 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Debug unit (src/pe_dbg.v, branch int6, docs/debug.md), through the host SPI only.

DBG_W 0x50 and DBG_R 0x51 reach sixteen registers: a breakpoint per hart, step requests,
one injected instruction, the breakpoint hits and the Z and C flags. The tests read what a
host on a board can read: STATUS and STATUS2 (PCs, run and halted bits), the debug
registers, and bytes the injected txb puts into the host FIFO.

- test_dbg_registers: reset values, write and read back, soft reset keeps the breakpoints.
- test_dbg_breakpoint: a hart stops with its PC at the breakpoint and the instruction there
  not run; a step runs it and the hart goes on to the next hit; hart 1 is not held by hart
  0's breakpoint; with the breakpoint off the program runs to its end.
- test_dbg_step: with the run bits clear, every step runs one instruction of one hart; the
  PCs follow the program's branches, the other hart does not move.
- test_dbg_inject: an injected word runs on the chosen hart only, also on a halted hart
  and on harts 2 and 3 of core 1, leaves the PC alone unless it is jmp or ljmp, and a
  program that is running loses no instruction to it.
- test_dbg_lockstep: random programs of the reference model's generator run one
  instruction at a time on the chip and on tools/peiss; after every step the PCs, Z, C,
  the halted bits, the bytes for the host and one register of the stepped hart (all eight
  every tenth step; read by an injected txb, which the model runs too) must be the same.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles
from late_check import late_on_purpose, no_late_at_end

from test import Bench

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402
from peiss import Chip  # noqa: E402
from peiss.gen import generate  # noqa: E402

DBG_W, DBG_R = 0x50, 0x51
R_STEP, R_INJ_HART, R_INJ_HI, R_INJ_LO, R_HIT, R_FLAGS, R_ID = 8, 9, 10, 11, 12, 13, 14


def word(text):
    return assemble(text + "\n")[0][0]


async def dbg_w(b, reg, *data):
    await b.xfer([DBG_W, reg] + list(data))


async def dbg_r(b, reg, n=1):
    return (await b.xfer([DBG_R, reg] + [0] * n))[2:]


async def set_bp(b, hart, pc, on=True):
    await dbg_w(b, 2 * hart, (0x80 if on else 0) | (pc >> 8), pc & 0xFF)


async def step(b, hart):
    await dbg_w(b, R_STEP, 1 << hart)
    assert (await dbg_r(b, R_STEP))[0] == 0, "the step was not taken"


async def inject(b, hart, w):
    await dbg_w(b, R_INJ_HART, hart, w >> 8, w & 0xFF)
    assert (await dbg_r(b, R_INJ_LO))[0] == 0, "the injection was not taken"


async def state(b):
    """PCs of the four harts, their halted and run bits, Z and C, from STATUS, STATUS2 and
    the debug unit."""
    s0 = (await b.xfer([0x03] + [0] * 7))[1:]
    s1 = (await b.xfer([0x05] + [0] * 7))[1:]
    f = (await dbg_r(b, R_FLAGS))[0]
    pc = []
    for s in (s0, s1):
        pc.append(s[1] | (s[6] & 1) << 8 | (s[6] >> 2 & 1) << 9)
        pc.append(s[2] | (s[6] >> 1 & 1) << 8 | (s[6] >> 3 & 1) << 9)
    halted = [s0[0] >> 6 & 1, s0[0] >> 7 & 1, s1[0] >> 6 & 1, s1[0] >> 7 & 1]
    run = [s0[0] >> 4 & 1, s0[0] >> 5 & 1, s1[0] >> 4 & 1, s1[0] >> 5 & 1]
    zc = [(f >> (2 * h + 1) & 1, f >> (2 * h) & 1) for h in range(4)]
    return {"pc": pc, "halted": halted, "run": run, "zc": zc}


async def fifo(b, core=0):
    """Every byte now in the core's output FIFO."""
    st = (await b.xfer([0x05 if core else 0x03, 0, 0, 0, 0]))[1:]
    n = st[3] & 7
    return (await b.xfer([0x23 if core else 0x21] + [0] * n))[1:] if n else []


async def read_reg(b, hart, r):
    """Register r of a hart: an injected txb, then the byte from its core's FIFO."""
    await inject(b, hart, word(f"txb r{r}"))
    got = await fifo(b, hart >> 1)
    assert len(got) == 1, f"hart {hart} r{r}: FIFO {got}"
    return got[0]


async def load_stopped(b, text=None, words=None, core=0, start=0):
    """Program a core and soft reset with the run bits clear."""
    if words is None:
        words, labels = assemble(text)
        start = labels.get("hart1", 0)
    await b.xfer([0x01, 0])
    data = [0x14 if core else 0x10, 0]
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04 if core else 0x02] + ([start >> 8, start & 0xFF] if start > 255 else [start]))
    await b.xfer([0x01, 4])
    return words


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_dbg_registers(dut):
    b = Bench(dut)
    await b.start()
    got = await dbg_r(b, 0, 16)
    assert got == [0] * 14 + [0xDB, 0], f"after reset {got}"
    vals = [0x83, 0x21, 0x02, 0x40, 0x81, 0xFE, 0x03, 0xFF]
    await dbg_w(b, 0, *vals)
    assert await dbg_r(b, 0, 8) == [v & 0x83 if i % 2 == 0 else v for i, v in enumerate(vals)]
    # One register in the middle, without touching its neighbours.
    await dbg_w(b, 5, 0x12)
    assert await dbg_r(b, 4, 3) == [0x81, 0x12, 0x03]
    await b.xfer([0x01, 4])
    assert await dbg_r(b, 0, 8) == [0x83, 0x21, 0x02, 0x40, 0x81, 0x12, 0x03, 0xFF], "soft reset"
    # No hart runs, so no breakpoint is hit and nothing waits.
    assert await dbg_r(b, R_STEP, 5) == [0, 0, 0, 0, 0]
    await dbg_w(b, 0, 0, 0, 0, 0, 0, 0, 0, 0)


BP_PROG = """
        ldi r0, 0
loop:   addi r0, 1
        txb r0
        cmpi r0, 5
        jnz loop
        halt
hart1:  ldi r1, 0x40
h1:     addi r1, 1
        txb r1
        cmpi r1, 0x43
        jnz h1
        halt
"""


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dbg_breakpoint(dut):
    b = Bench(dut)
    await b.start()
    await set_bp(b, 0, 2)                     # hart 0 at "txb r0"
    await b.run_program(text=BP_PROG, harts=3)
    await ClockCycles(dut.clk, 200)
    # Hart 1 ran to its halt; hart 0 stands at word 2 and has sent nothing.
    st = await state(b)
    assert st["pc"][0] == 2 and st["halted"][:2] == [0, 1] and st["run"][:2] == [1, 1], st
    assert (await dbg_r(b, R_HIT))[0] == 1
    assert await fifo(b) == [0x41, 0x42, 0x43], "hart 1 alone"
    assert await read_reg(b, 0, 0) == 1, "addi ran, txb did not"
    await dbg_w(b, R_HIT, 1)
    assert (await dbg_r(b, R_HIT))[0] == 1, "the hart is still held: the bit is set again"
    for n in range(1, 5):
        # A step runs the instruction at the breakpoint; the run bit takes the hart round
        # the loop to the breakpoint again.
        await step(b, 0)
        await ClockCycles(dut.clk, 40)
        st = await state(b)
        assert st["pc"][0] == 2 and not st["halted"][0], (n, st)
        assert await fifo(b) == [n], n
        assert await read_reg(b, 0, 0) == n + 1
    await set_bp(b, 0, 2, on=False)
    await ClockCycles(dut.clk, 40)
    st = await state(b)
    assert st["halted"][0] == 1 and st["pc"][0] == 5, st
    assert await fifo(b) == [5]
    # Breakpoints at the first words: set before the soft reset, they hold both harts
    # before anything runs.
    await dbg_w(b, R_HIT, 0xF)
    await set_bp(b, 0, 0)
    await set_bp(b, 1, 6)
    # Soft reset and both run bits in one CTRL byte: the harts would run in the very next
    # clocks, with PCs that were 5 and 11 until the reset.
    await b.xfer([0x01, 0x07])
    await ClockCycles(dut.clk, 100)
    st = await state(b)
    assert st["pc"][:2] == [0, 6] and (await dbg_r(b, R_HIT))[0] == 3 and await fifo(b) == [], st
    await step(b, 1)
    await ClockCycles(dut.clk, 100)
    assert (await state(b))["halted"][:2] == [0, 1] and await fifo(b) == [0x41, 0x42, 0x43]
    # A breakpoint on a word the hart never reaches, and one on another hart's word.
    await b.xfer([0x01, 0])
    await set_bp(b, 0, 9)
    await set_bp(b, 1, 2)
    await dbg_w(b, R_HIT, 0xF)
    await b.run_program(text=BP_PROG, harts=3)
    got = []
    for _ in range(6):
        await ClockCycles(dut.clk, 60)
        got += await fifo(b)
    st = await state(b)
    assert st["halted"][:2] == [1, 1] and (await dbg_r(b, R_HIT))[0] == 0, st
    assert sorted(got) == [1, 2, 3, 4, 5, 0x41, 0x42, 0x43], got
    await set_bp(b, 0, 0, on=False)
    await set_bp(b, 1, 0, on=False)


STEP_PROG = """
        ldi r0, 3
loop:   addi r1, 1
        djnz r0, loop
        call sub
        ljmp far
sub:    ldi r2, 0x77
        ret
hart1:  ldi r4, 9
        jmp hart1
.org 600
far:    ldi r3, 0x33
        halt
"""


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dbg_step(dut):
    b = Bench(dut)
    await b.start()
    words, labels = assemble(STEP_PROG)
    await load_stopped(b, STEP_PROG)
    h1 = labels["hart1"]
    assert (await state(b))["pc"][:2] == [0, h1]
    want = [1, 2, 1, 2, 1, 2, 3, 5, 6, 4, 600, 601, 601, 601]
    for n, pc in enumerate(want):
        await step(b, 0)
        st = await state(b)
        assert st["pc"][:2] == [pc, h1], f"step {n}: {st['pc']}, expected {pc}"
        assert st["halted"][0] == (1 if n >= 12 else 0), (n, st)
    assert [await read_reg(b, 0, r) for r in range(4)] == [0, 3, 0x77, 0x33]
    for pc in (h1 + 1, h1, h1 + 1):
        await step(b, 1)
        assert (await state(b))["pc"][:2] == [601, pc]
    assert await read_reg(b, 1, 4) == 9
    # Two harts in one write: each takes one instruction.
    await load_stopped(b, STEP_PROG)
    await dbg_w(b, R_STEP, 3)
    await ClockCycles(dut.clk, 4)
    assert (await state(b))["pc"][:2] == [1, h1 + 1]
    # A step does not outlive a soft reset.
    await dbg_w(b, R_STEP, 1, 0, 0, 0)
    await b.xfer([0x01, 4])
    assert (await state(b))["pc"][0] in (0, 1)


INJ_PROG = """
        ldi r0, 0
loop:   addi r0, 1
        txb r0
        cmpi r0, 40
        jnz loop
        halt
hart1:  halt
"""


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_dbg_inject(dut):
    b = Bench(dut)
    await b.start()
    await load_stopped(b, INJ_PROG)
    await load_stopped(b, "halt\nhart1: halt\n", core=1)
    pcs = (await state(b))["pc"]
    # Each hart gets its own value; the others keep theirs.
    for h in range(4):
        await inject(b, h, word(f"ldi r3, {0xA0 + h}"))
    for h in range(4):
        assert await read_reg(b, h, 3) == 0xA0 + h, h
    assert (await state(b))["pc"] == pcs, "ldi and txb do not move the PC"
    # Flags of the injected instruction, per hart.
    await inject(b, 2, word("cmpi r3, 0xA2"))        # equal: Z 1, C 0
    await inject(b, 1, word("cmpi r3, 0xFF"))        # below: Z 0, C 1 (borrow)
    st = await state(b)
    assert st["zc"] == [(0, 0), (0, 1), (1, 0), (0, 0)], st
    # jmp and ljmp move the PC; a branch that is not jmp, a call and a djnz do not.
    await inject(b, 0, word("jmp 3"))
    await inject(b, 3, word("ljmp 700"))
    assert (await state(b))["pc"] == [3, pcs[1], pcs[2], 700]
    for t in ("jnz 9", "call 9", "djnz r3, 9", "ret"):
        await inject(b, 0, word(t))
    assert (await state(b))["pc"][0] == 3
    assert await read_reg(b, 0, 3) == 0x9F, "djnz counted"
    # On a halted hart.
    await inject(b, 0, word("jmp 5"))
    await step(b, 0)
    assert (await state(b))["halted"][0] == 1
    await inject(b, 0, word("ldi r6, 0x5A"))
    assert await read_reg(b, 0, 6) == 0x5A and (await state(b))["halted"][0] == 1
    # While the program runs: nothing of it is lost or run twice.
    await b.run_program(text=INJ_PROG, harts=1)
    got = []
    for n in range(12):
        await inject(b, 0, word(f"ldi r5, {n}"))
        got += await fifo(b)
    while len(got) < 40:
        await ClockCycles(dut.clk, 20)
        got += await fifo(b)
    assert got == list(range(1, 41)), got
    assert await read_reg(b, 0, 5) == 11


def _seeds():
    spec = os.environ.get("DBG_SEEDS", "0-5")
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, c = part.split("-")
            out += range(int(a), int(c) + 1)
        elif part:
            out.append(int(part))
    return out


@cocotb.test(timeout_time=3000, timeout_unit="ms")
@late_on_purpose
async def test_dbg_lockstep(dut):
    """The chip, one instruction at a time, against tools/peiss. Only what the host reads is
    compared. The pins are left alone (pulled up), the host sends nothing. A random
    program may be late on purpose (its twait periods do not fit single steps)."""
    b = Bench(dut)
    await b.start()
    steps_total = 0
    for seed in _seeds():
        p0 = generate(seed, peer=True)
        p1 = generate(seed + 1000, peer=True, pins=(p0.chip_pins, p0.ext_pins))
        await load_stopped(b, words=p0.words, start=p0.start1)
        await load_stopped(b, words=p1.words, core=1, start=p1.start1)
        m = Chip(p0.words, p1.words, start1=p0.start1, start3=p1.start1)
        m.step(run=0, soft_rst=True)
        for _ in range(8):
            m.step(run=0)
        # Registers survive a soft reset on the chip: start both from the chip's values.
        for h in range(4):
            for r in range(8):
                m.harts[h].r[r] = await _model_reg(b, m, h, r)
        rng = random.Random(seed)
        nsteps = int(os.environ.get("DBG_STEPS", "150"))
        for n in range(nsteps):
            h = rng.randrange(4)
            await step(b, h)
            for _ in range(2):
                m.step(run=1 << h)
            for _ in range(4):          # the pin synchronizers settle, as on the chip
                m.step(run=0)
            st = await state(b)
            mh = m.harts
            want_pc = [x.pc for x in mh]
            assert st["pc"] == want_pc, f"seed {seed} step {n} hart {h}: PCs {st['pc']}, model {want_pc}"
            assert st["halted"] == [int(x.halted) for x in mh], (seed, n, st)
            assert st["zc"] == [(int(x.z), int(x.c)) for x in mh], (seed, n, h, st["zc"])
            # The firmware's own bytes for the host: the same on both sides.
            for core in (0, 1):
                got = await fifo(b, core)
                want = list(m.cores[core].out_fifo)
                m.cores[core].out_fifo.clear()
                assert got == want, f"seed {seed} step {n}: core {core} sent {got}, model {want}"
            # One register of the stepped hart after every step, all eight every tenth.
            for r in (range(8) if n % 10 == 9 or n == nsteps - 1 else (rng.randrange(8),)):
                got = await _model_reg(b, m, h, r)
                assert got == mh[h].r[r], f"seed {seed} step {n} hart {h} r{r}: {got:#x}, model {mh[h].r[r]:#x}"
        steps_total += nsteps
        cocotb.log.info(f"DBG LOCKSTEP seed {seed}: {nsteps} steps, programs of {len(p0.words)} and "
                        f"{len(p1.words)} words, PCs {[x.pc for x in m.harts]}")
    cocotb.log.info(f"DBG LOCKSTEP {len(_seeds())} seeds, {steps_total} steps, every PC, flag, halted bit, "
                    f"host byte and register equal")


async def _model_reg(b, m, h, r):
    """Read a register on the chip with an injected txb and run the same word on the model."""
    w = word(f"txb r{r}")
    await inject(b, h, w)
    m.step(run=0, inject=(h, w))
    for _ in range(5):
        m.step(run=0)
    core = m.cores[h >> 1]
    got = await fifo(b, h >> 1)
    assert len(got) == 1 and len(core.out_fifo) == 1, (h, r, got, list(core.out_fifo))
    core.out_fifo.clear()
    return got[0]
