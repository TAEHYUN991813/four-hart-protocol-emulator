# 정오표 시험: enable 비트 발사(pelsel.oe)가 같은 하트의 .h 쓰기에 1 clock 만에 지워지는 결함이 있음을 보이고, 우회법 두 가지가 12 자리 모두에서 통함을 보이는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Erratum of src/pe_core.v (RTL_REV 0x0E to 0x10): an open-drain launch (pelsel.oe) is undone after
one clock by a .h pin write that the same hart executes in the clock in which the launch fires.

- test_erratum_is_present: PASSES WHILE THE ERRATUM IS PRESENT, FAILS ON A CORRECTED CIRCUIT. It
  records what the chip does, not what it should do.
- test_workaround_plain_write, test_workaround_other_hart: a plain write in place of the .h write,
  or a launch armed by another hart: the launch lasts at every moment. They pass on both circuits.

A launch on P4 is armed at the next P2 rise + 10 or 11 clocks, a pull (the enable bit to 1), then a
release (to 0). A write on P5 comes one tick (two clocks) later from round to round, over 12
moments; the two offsets put the launch into the clocks of either hart of the core. Everything is
judged on the pins: how long P4 keeps the launched level, and, from the distance of the P5 change
to the P4 change, whether the write was executed in the clock of the launch (a .h write then shows
one clock after the launch, a plain write together with it).

Run from the root of the repository, with this file in the folder E (it need not be test/):
  E=$PWD/<folder>; (cd test && PYTHONPATH=$E make -B NODUMP=1 SIM_BUILD=/tmp/erratum COCOTB_TEST_MODULES=test_erratum_pel_h)"""
import cocotb
from cocotb.triggers import Edge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run

REF, GO, PIN, OTHER = 2, 3, 4, 5
PERIOD = 48                     # clocks of the reference on P2
LOCK = 40                       # reference periods before GO: the launcher has locked
OFFSETS, MOMENTS = (10, 11), 12
FIRST = 21                      # count of the first moment
HOLD = 20                       # ticks from the write until the hart puts the pins back


def program(lab, arms, write):
    """The program of one hart: arms: it arms the launches on P4 and puts P4 back; write: the pin
    write it does on P5 (None: none). A nop takes the place of what a hart does not do, so two
    harts that share the work stay in step."""
    a = (lambda s: s) if arms else (lambda s: "nop")
    w = (lambda s: s) if write else (lambda s: "nop")
    t = f"{lab}:\n{a(f'pelsel.oe {REF}, 1')}\n{w(f'low {OTHER}')}\n{a(f'low {PIN}')}\n{a(f'rel {PIN}')}\nwaitp {GO}, 1\n"
    for val, back in ((1, f"rel {PIN}"), (0, f"low {PIN}")):
        x = f"{lab}{val}"
        t += f"""{a(back)}
        ldi r3, {OFFSETS[0]}
        ldi r2, {len(OFFSETS)}
o{x}:   ldi r5, {FIRST}
        ldi r6, {MOMENTS}
r{x}:   waitp {REF}, 0
        waitp {REF}, 1
        {a(f"plaunchr {PIN}, {val}, r3")}
        mov r7, r5
w{x}:   djnz r7, w{x}
        {w(f"{write} {OTHER}")}
        ldi r7, {HOLD}
v{x}:   djnz r7, v{x}
        {a(back)}
        {w(f"low {OTHER}")}
        addi r5, 1
        djnz r6, r{x}
        addi r3, 1
        djnz r2, o{x}
"""
    return t + "halt\n"


async def load(b, core, *progs):
    """progs: (arms, write) of slot 0 and slot 1; one entry: both slots run the same words."""
    words, lab = assemble("".join(program(f"s{n}", *p) for n, p in enumerate(progs)))
    await b.xfer([0x01, 0])         # a program write is not taken while a hart of the core runs
    await (load1 if core else load0)(b, words, lab.get("s1", 0))


async def moments(b, harts, write):
    """Run the harts (a mask). Returns (faults of the run, launches in whose clock the write was
    executed, launches that did not last), a launch as (value, offset, moment)."""
    dut = b.dut
    b.drive(REF, 0)
    b.drive(GO, 0)
    await run(b, harts & 3, harts >> 2)
    ch, rises = {PIN: [], OTHER: []}, []

    async def watch(p):
        while True:
            await Edge(b.line(p))
            ch[p].append((get_sim_time("ps"), int(b.level(p))))
    await RisingEdge(dut.clk)
    await Timer(5, "ns")
    tasks = []
    for k in range(LOCK + 3 * 2 * len(OFFSETS) * MOMENTS + 4):
        if k == LOCK:
            tasks = [cocotb.start_soon(watch(p)) for p in (PIN, OTHER)]
            b.drive(GO, 1)
        b.drive(REF, 1)
        rises.append(get_sim_time("ps"))
        await Timer(PERIOD // 2 * CLK_PS, "ps")
        b.drive(REF, 0)
        await Timer(PERIOD // 2 * CLK_PS, "ps")
    for t in tasks:
        t.cancel()
    n = len(OFFSETS) * MOMENTS
    p4 = ch[PIN]
    # P4: n pulls (0, 1), one 0 when the hart changes over to the releases, n releases (1, 0)
    if [v for _, v in p4] != [0, 1] * n + [0] + [1, 0] * n:
        return [f"P4 changed {len(p4)} times, {4 * n + 1} expected"], [], []
    faults, met, lost = [], [], []
    for val, start in ((1, 0), (0, 2 * n + 1)):
        for i in range(n):
            t0, t1 = p4[start + 2 * i][0], p4[start + 2 * i + 1][0]
            off, m = OFFSETS[i // MOMENTS], i % MOMENTS
            after = (t0 - max(r for r in rises if r <= t0)) / CLK_PS
            if abs(after - off - 0.8) > 1.5:
                faults.append(f"launch {(val, off, m)} came {after:.1f} clocks after the P2 rise")
            if min((round((u - t0) / CLK_PS) for u, v in ch[OTHER] if v), key=lambda d: abs(d - 0.5)) == write.endswith(".h"):
                met.append((val, off, m))
            if t1 - t0 < (2 * HOLD - 30) * CLK_PS:
                lost.append(((val, off, m), round((t1 - t0) / CLK_PS)))
    dut._log.info(f"ERRATUM PEL .h: harts {harts:04b}, {write} {OTHER}: {2 * n} launches (value, offset, moment); write in the clock "
                  f"of the launch {met}; launch that did not last, with its clocks {lost}")
    return faults, met, lost


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_erratum_is_present(dut):
    """PASS = the erratum is present. Each hart arms and writes high.h 5: of its 24 pulls and of its 24
    releases the one in whose clock it executes the write lasts one clock, all others last."""
    b = Bench(dut)
    await b.start()
    for core in (0, 1):
        await load(b, core, (True, "high.h"))
    kept = []
    for hart in range(4):
        faults, met, lost = await moments(b, 1 << hart, "high.h")
        assert not faults and [x[0] for x in met] == [1, 0], f"hart {hart}: the test did not meet the launch as planned: {faults} {met}"
        if not lost:
            kept.append(hart)
        else:
            assert lost == [(x, 1) for x in met], f"hart {hart}: not the erratum described here: {lost}, {met}"
    assert not kept, f"harts {kept} kept every launch: the erratum is not present in this circuit"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_workaround_plain_write(dut):
    """The hart that arms the launch writes with the plain form, high 5: every launch lasts."""
    b = Bench(dut)
    await b.start()
    for core in (0, 1):
        await load(b, core, (True, "high"))
    for hart in range(4):
        faults, met, lost = await moments(b, 1 << hart, "high")
        assert not faults and [x[0] for x in met] == [1, 0], f"hart {hart}: the test did not meet the launch as planned: {faults} {met}"
        assert not lost, f"hart {hart}: launches that did not last: {lost}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_workaround_other_hart(dut):
    """Another hart arms the launch, of the same core or of the other one, and the .h write stays:
    every launch lasts. Each hart arms once with a writer in either core."""
    b = Bench(dut)
    await b.start()
    arm, wr = (True, None), (False, "high.h")
    for flip in (False, True):
        await load(b, 0, *((wr, arm) if flip else (arm, wr)))
        await load(b, 1, *((arm, wr) if flip else (wr, arm)))
        arming, writing = ((1, 2), (0, 3)) if flip else ((0, 3), (1, 2))
        for x in arming:
            for y in writing:
                faults, met, lost = await moments(b, 1 << x | 1 << y, "high.h")
                assert not faults and [z[0] for z in met] == [1, 0], f"harts {x}, {y}: the test did not meet the launch as planned: {faults} {met}"
                assert not lost, f"hart {x} arms, hart {y} writes: launches that did not last: {lost}"
