# 걸려 있는 enable 발사(pelsel.oe)가 하트 정지, 브레이크포인트와 한 걸음, 끼워 넣은 명령, soft reset, pelsel 변경, pelper 읽기와 겹칠 때 문서대로 동작하는지 1 clock 간격으로 훑는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/architecture.md, "Predictive launcher": "Clearing the run bits does not touch the launcher; a pending
launch still fires"; "Soft reset clears the launcher state, the reference pin selection and err"; "the
mode bit is stored with the reference pin and polarity ... and copied into each reservation at arm
time, so a later pelsel does not change a pending launch"; "Period estimate in a firmware": pelper
reads a byte of the estimate in one tick, which changes "at a reference edge, all bits in one clock".
docs/debug.md: a step and an injected word run one instruction of a hart that stands.

The bench drives the reference on P2 (48 clocks) and GO on P3. A hart arms a launch on P4 at one P2
rise; it fires 40 clocks after the next one. A host transfer is started so that it takes effect at every
clock from about 14 before to 14 after the launch. What counts is P4 (and the pads' enable and output
bits); the clocks of the launch, of the stop and of the reset are read inside the chip only to see
that the sweep met them.
Run: make COCOTB_TEST_MODULES=test_pel_overlaps"""
import itertools
import random

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, ValueChange
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run

REF, GO, PIN, OTHER = 2, 3, 4, 5
PERIOD, OFF = 48, 40
SWEEP = range(-14, 15)
BYTE = 120                      # clocks of one byte on the host link of test.py
DBG_W = 0x50


def clocks():
    return get_sim_time("ps") / CLK_PS


class Rig:
    """The bench, the reference, and a log (clock, value) of P4 and of some signals of the chip."""

    def __init__(self, dut):
        self.dut, self.b, self.log, self.rises = dut, Bench(dut), {}, []

    async def start(self, periods=None):
        await self.b.start()
        self.b.drive(REF, 0)
        self.b.drive(GO, 0)
        u = self.dut.user_project
        for name, h in (("p4", self.b.line(PIN)), ("p5", self.b.line(OTHER)), ("fire", u.u_pel.fire), ("run", u.u_host.run), ("rst", u.soft_rst),
                        ("per", u.u_pel.per), ("oe", self.dut.uio_oe), ("out", self.dut.uio_out)):
            self.log[name] = []
            cocotb.start_soon(self._watch(name, h))
        if periods:
            cocotb.start_soon(self.ref(periods))

    async def _watch(self, name, h):
        while True:
            await ValueChange(h)
            self.log[name].append((clocks(), int(h.value)))

    async def ref(self, periods):
        for p in periods:
            self.b.drive(REF, 1)
            self.rises.append(clocks())
            await ClockCycles(self.dut.clk, p // 2)
            self.b.drive(REF, 0)
            await ClockCycles(self.dut.clk, p - p // 2)

    def since(self, name, t0):
        return [(t, v) for t, v in self.log[name] if t > t0]

    async def rise(self):
        await RisingEdge(self.b.line(REF))

    async def lock(self):
        for _ in range(38):
            await self.rise()

    async def overlap(self, data, m):
        """GO, so that the hart arms at a P2 rise R and the launch comes at R + 48 + 40, and a host transfer
        that takes effect about m clocks after the launch. Returns the clock before all this."""
        lead = BYTE * len(data) - 2 - (PERIOD + OFF - 1)    # the transfer starts lead - m clocks before R
        n = (lead + 16) // PERIOD + 2

        async def go():
            await ClockCycles(self.dut.clk, PERIOD * (n - 1) + 10)
            self.b.drive(GO, 1)

        async def act():
            await ClockCycles(self.dut.clk, PERIOD * n - lead + m)
            await self.b.xfer(data)
        await self.rise()
        t0 = clocks()
        tasks = [cocotb.start_soon(go()), cocotb.start_soon(act())]
        for t in tasks:
            await t
        await ClockCycles(self.dut.clk, 120)
        return t0

    def launch(self, t0, want):
        """The launch since t0: its clock and what is wrong with it: P4 must change once, one clock after the
        launch fires, to `want`, and stay."""
        fire = [t for t, v in self.since("fire", t0) if v]
        ch = self.since("p4", t0)
        if len(fire) != 1:
            return None, f"{len(fire)} launches"
        off = fire[0] - max(r for r in self.rises if r <= fire[0])
        if len(ch) != 1 or ch[0][1] != want or abs(ch[0][0] - fire[0] - 1) > 0.01 or abs(off - OFF + 1) > 1.5:
            return fire[0], f"launch {off:.2f} clocks after the rise, P4 (clocks after it, level) {[(round(t - fire[0], 2), v) for t, v in ch]}"
        return fire[0], None


PROG = """
        pelsel.oe 2, 1
        ldi r1, 8               ; the bit of GO
        ldi r3, {off}
        low 5
        low 4
        {back}
loop:   waitp 3, 1
        waitp 2, 0
        waitp 2, 1
        plaunchr 4, {val}, r3
x:      high 5                  ; plain writes on another pin until GO falls
        low 5
        rdp r0
        and r0, r1
        jnz x
        {back}
        jmp loop
other:  halt
"""


async def load(r, hart, text):
    """The program for one hart, the other hart of its core halts. Returns (run bits, labels)."""
    w, lab = assemble(text)
    core, k = hart >> 1, hart & 1
    await r.b.xfer([0x01, 0])                   # a program write is not taken while a hart runs
    if k:                                       # slot 0 starts at word 0: a jump to halt in front
        w, lab = assemble("        jmp other\nhx:\n" + text)
    await (load1 if core else load0)(r.b, w, lab["hx"] if k else lab["other"])
    await run(r.b, 0 if core else 3, 3 if core else 0)
    return (3 << 3 if core else 3), lab


def prog(val):
    # val 1: P4 released, the launch pulls it; val 0: P4 pulled, the launch releases it
    return PROG.format(off=OFF, val=val, back="rel 4" if val else "low 4")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_stop_while_pending(dut):
    """The host clears the run bits: the launch fires at its clock all the same and lasts."""
    r = Rig(dut)
    await r.start(itertools.repeat(PERIOD))
    bad = []
    for hart, val in ((0, 1), (3, 1), (1, 0), (2, 0)):
        bits, _ = await load(r, hart, prog(val))
        await r.lock()
        seen = []
        for m in SWEEP:
            t0 = await r.overlap([0x01, 0], m)
            fire, err = r.launch(t0, 1 - val)
            stop = [t for t, v in r.since("run", t0) if v == 0]
            seen.append(round(stop[0] - fire) if fire and stop else None)
            if err:
                bad.append((hart, val, m, err))
            r.b.drive(GO, 0)
            await r.b.xfer([0x01, bits])
            await ClockCycles(dut.clk, 60)
        dut._log.info(f"SV OVL stop: hart {hart}, value {val}: run bits cleared {seen[0]} .. {seen[-1]} clocks after the launch, "
                      f"{len(seen)} moments, wrong {sum(1 for x in bad if x[:2] == (hart, val))}")
        assert seen == list(range(seen[0], seen[0] + len(seen))) and seen[0] <= -8 and seen[-1] >= 8, seen
    assert not bad, f"(hart, value, moment, what): {bad[:6]}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_debug_while_pending(dut):
    """The hart that armed stands at a breakpoint: the launch fires and lasts, also when the hart is
    stepped, or gets a plain pin write injected, at any clock around the launch. An injected .h
    write undoes it in the launch's clock, like one of the program (the erratum), and only there."""
    r = Rig(dut)
    await r.start(itertools.repeat(PERIOD))
    bad, lost, dist = [], {}, {}
    word = {n: assemble(n + "\n")[0][0] for n in ("high 5", "high.h 5")}
    for hart, val in ((0, 1), (3, 0)):
        _, lab = await load(r, hart, prog(val))
        await r.b.xfer([DBG_W, 2 * hart, 0x80 | lab["x"] >> 8, lab["x"] & 0xFF])
        await r.lock()
        acts = {"nothing": [DBG_W, 12, 0], "step": [DBG_W, 8, 1 << hart]}
        acts.update({f"injected {n}": [DBG_W, 9, hart, w >> 8, w & 0xFF] for n, w in word.items()})
        for name, data in acts.items():
            for m in (SWEEP if name != "nothing" else (0,)):
                t0 = await r.overlap(data, m)
                fire, err = r.launch(t0, 1 - val)
                up = [t for t, v in r.since("p5", t0) if v]     # the write that was moved: high 5 or high.h 5
                if name != "nothing" and fire and up:
                    dist.setdefault((hart, val, name), []).append(round(up[0] - fire - 1))
                if err and name == "injected high.h 5":
                    lost.setdefault((hart, val), []).append((m, err))
                elif err:
                    bad.append((hart, val, name, m, err))
                r.b.drive(GO, 0)
                await r.b.xfer([DBG_W, 8, 1 << hart])       # a step: the hart runs round its loop, sees GO low, puts P4 back
                await ClockCycles(dut.clk, 100)
        dut._log.info(f"SV OVL debug: hart {hart}, value {val}: at the breakpoint, stepped, injected high 5: wrong "
                      f"{[x[2:] for x in bad if x[:2] == (hart, val)]}; injected high.h 5 undid it at moments {lost.get((hart, val))}")
    for k, d in dist.items():
        dut._log.info(f"SV OVL debug: {k}: clocks from the change of P4 to the change of P5 {d}")
        assert (1 if k[2].endswith(".h 5") else 0) in d and min(d) <= -8 and max(d) >= 8, f"the sweep did not meet the launch: {k} {d}"
    assert len(dist) == 6 and not bad, f"(hart, value, what, moment, launch): {bad[:6]}"
    assert all(1 <= len(v) <= 2 for v in lost.values()) and len(lost) in (0, 2), f"more than the erratum: {lost}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_soft_reset_while_pending(dut):
    """A soft reset at any clock around the launch: P4 is released and stays released; nothing fires later.
    Then a program without pelsel: its launches move the output bit (the mode is reset too)."""
    r = Rig(dut)
    await r.start(itertools.repeat(PERIOD))
    bits, _ = await load(r, 0, prog(1))
    bad, seen = [], []
    for m in SWEEP:
        await r.lock()
        t0 = await r.overlap([0x01, 4], m)
        await ClockCycles(dut.clk, 200)
        rst = [t for t, v in r.since("rst", t0) if v][0]
        fire = [t for t, v in r.since("fire", t0) if v]
        ch = [(round(t - rst, 2), v) for t, v in r.since("p4", t0)]
        seen.append(round(rst - fire[0]) if fire else None)
        late = [x for x in ch if x[0] > 1.01] or [t for t in fire if t > rst + 0.01]
        if late or r.b.level(PIN) != 1 or len(ch) not in (0, 2):
            bad.append((m, ch, fire))
        r.b.drive(GO, 0)
        await r.b.xfer([0x01, bits])
    dut._log.info(f"SV OVL soft reset: clocks from the launch to the reset (None: the launch never fired) {seen}, wrong {bad}")
    assert not bad, f"(moment, P4 after the reset, launches): {bad[:4]}"
    assert None in seen and max(x for x in seen if x is not None) >= 8, seen

    # the reference after a reset is P0 falling; the mode of the program before was pelsel.oe
    await r.b.xfer([0x01, 0])
    w, lab = assemble("low 4\nloop: waitp 3, 1\nwaitp 0, 1\nwaitp 0, 0\nplaunch 4, 1, 20\nwaitp 3, 0\nlow 4\njmp loop\nother: halt\n")
    await load0(r.b, w, lab["other"])
    await run(r.b, 3, 0)

    async def p0():
        while True:
            for v in (1, 0):
                r.b.drive(0, v)
                await ClockCycles(dut.clk, PERIOD // 2)
    cocotb.start_soon(p0())
    await ClockCycles(dut.clk, 40 * PERIOD)
    t0 = clocks()
    r.b.drive(GO, 1)
    await ClockCycles(dut.clk, 4 * PERIOD)
    oe, out = int(dut.uio_oe.value) >> PIN & 1, int(dut.uio_out.value) >> PIN & 1
    n = len([1 for _, v in r.since("fire", t0) if v])
    dut._log.info(f"SV OVL soft reset: then a launch without pelsel: {n} launch, P4 enable {oe}, output {out}")
    assert (n, oe, out) == (1, 1, 1), "the launch did not move the output bit"


ARM_MODE = """
loop:   waitp 3, 1
        waitp 2, 0
        pelsel{mode} 2, 1
        waitp 2, 1
        plaunch 4, {val}, -20
        {own}
        waitp 3, 0
        low 4
        jmp loop
"""
CHANGE = """
        waitp 3, 1
        waitp 2, 0
        waitp 2, 1
"""


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pelsel_while_pending(dut):
    """pelsel with the other mode, from the arming hart, the other hart of its core and a hart of the other
    core, at 14 moments from just after the arm to after the launch: the launch keeps its mode."""
    r = Rig(dut)
    await r.start(itertools.repeat(PERIOD))
    bad = []
    for mode, val, want in ((".oe", 0, (0, 0)), ("", 1, (1, 1))):       # P4 is driven low; want: (enable, output) after the launch
        new = "" if mode else ".oe"
        for who in (0, 1, 2):
            wait = f"mov r7, r5\nw{{0}}: djnz r7, w{{0}}\npelsel{new} 2, 1\naddi r5, 1\n"
            arm = f"pelsel{mode} 2, 1\nldi r5, 1\nlow 4\n" + ARM_MODE.format(mode=mode, val=val, own=wait.format("a") if who == 0 else "nop")
            chg = "chg: ldi r5, 1\nc:" + CHANGE + wait.format("b") + "waitp 3, 0\njmp c\n"
            w, lab = assemble(arm + chg + "other: halt\n")
            await r.b.xfer([0x01, 0])
            await load0(r.b, w, lab["chg"] if who == 1 else lab["other"])
            await load1(r.b, assemble(chg + "other: halt\n")[0] if who == 2 else assemble("halt\n")[0], 0)
            await run(r.b, 3, 1)
            await r.lock()
            got = []
            for _ in range(14):
                await r.rise()
                t0 = clocks()
                await ClockCycles(dut.clk, 10)
                r.b.drive(GO, 1)
                await ClockCycles(dut.clk, 3 * PERIOD)
                n = len([1 for _, v in r.since("fire", t0) if v])
                got.append((n, int(dut.uio_oe.value) >> PIN & 1, int(dut.uio_out.value) >> PIN & 1))
                r.b.drive(GO, 0)
                await ClockCycles(dut.clk, 2 * PERIOD)
            wrong = [i for i, g in enumerate(got) if g != (1, *want)]
            dut._log.info(f"SV OVL pelsel: armed with pelsel{mode}, value {val}; hart {who} then executes pelsel{new} at 14 moments: wrong {wrong} {[got[i] for i in wrong]}")
            if wrong:
                bad.append((mode, who, wrong))
    assert not bad, bad


READ_ALL = """
        pelsel.oe 2, 1
        low 4
        rel 4
        ldi r3, 20
loop:   waitp 2, 0
        {a}
        waitp 2, 1
        plaunchr 4, 1, r3
        {a}
        {b}
        {c}
        {a}
        {b}
        {c}
        plaunchr 4, 0, r3       ; stalls until the first has fired
        {a}
        {b}
        {c}
        jmp loop
other:  {a}
        {b}
        {c}
        {a}
        jmp other
"""


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_launch_times_with_pelper(dut):
    """The arming hart and the three others read the estimate in nearly every tick, or do nop in its place:
    the launches (pull and release, reference of changing period) come at the same clocks."""
    r = Rig(dut)
    await r.start()
    rnd = random.Random(5)
    periods = [48] * 34 + [48 + rnd.randrange(-3, 4) for _ in range(120)]
    res = {}
    for name, op in (("nop", ("nop",) * 3), ("pelper", ("pelper r0, frac", "pelper r1, int", "pelper r2, hi"))):
        w, lab = assemble(READ_ALL.format(a=op[0], b=op[1], c=op[2]))
        await load0(r.b, w, lab["other"])
        await load1(r.b, assemble("jmp other\n" + READ_ALL.format(a=op[0], b=op[1], c=op[2]))[0], 0)
        await run(r.b, 3, 3)
        t0 = clocks()
        await ClockCycles(dut.clk, 50)
        await r.ref(periods)
        res[name] = [(round(t - t0, 2), v) for t, v in r.since("p4", t0)]
        await r.b.xfer([0x01, 0])
    n = len(res["nop"])
    diff = [(x, y) for x, y in zip(res["nop"], res["pelper"]) if x != y]
    dut._log.info(f"SV OVL pelper: {n} changes of P4 without reads, {len(res['pelper'])} with reads of all four harts, different {len(diff)} {diff[:3]}")
    assert n > 60 and res["nop"] == res["pelper"], diff[:4]


VALUE = """
        ldi r5, 18
v:      waitp 3, 1
        waitp 2, 0
        waitp 2, 1
        mov r7, r5
vw:     djnz r7, vw
        pelper r0, int
        pelper r1, frac
        pelper r2, int
        txb r0
        txb r1
        txb r2
        waitp 3, 0
        addi r5, 1
        cmpi r5, 26
        jnz v
        ldi r5, 18
        jmp v
"""


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pelper_at_the_edge(dut):
    """Three reads (integer, fraction, integer) by a hart of each core at eight distances around the clock in
    which the next reference edge changes the estimate, eight times over, while a launch of hart 0 is
    pending: each byte is the estimate of the clock in which it is read. That clock is not
    known from outside: a hart runs in every second clock, so it is the first even (or odd) clock some
    distance after the P2 rise, and one distance and one parity must fit all rounds."""
    r = Rig(dut)
    rnd = random.Random(9)
    await r.start(itertools.chain([48] * 40, (rnd.choice((44, 45, 47, 49, 51, 52)) for _ in itertools.count())))
    arm = READ_ALL.format(a="nop", b="nop", c="nop")
    w, lab = assemble(arm + "val:\n" + VALUE)
    await load0(r.b, w, lab["val"])
    await load1(r.b, assemble(VALUE)[0], 0)
    await run(r.b, 3, 1)
    await r.lock()
    got = {1: [], 2: []}
    ROUNDS = 64
    delay = [18 + k % 8 for k in range(ROUNDS)]
    for k in range(ROUNDS):
        await r.rise()
        await ClockCycles(dut.clk, 10)
        r.b.drive(GO, 1)
        await r.rise()
        t = clocks()
        await ClockCycles(dut.clk, 120)
        r.b.drive(GO, 0)
        for hart, cmd in ((1, 0x21), (2, 0x23)):
            got[hart].append((t, (await r.b.xfer([cmd, 0, 0, 0]))[1:]))
    per = r.log["per"]

    def at(t):
        return [v for u, v in per if u <= t + 0.01][-1]
    for hart, rows in got.items():
        def first(t, k, dist, par):             # the clock of the first read in round k
            c = round(t) + dist
            return c + (c + par) % 2 + 2 * delay[k]
        fits = []
        for dist, par in itertools.product(range(40), (0, 1)):
            c = [first(t, k, dist, par) for k, (t, _) in enumerate(rows)]
            if all([at(u) >> 8 & 255, at(u + 2) & 255, at(u + 4) >> 8 & 255] == x for u, (_, x) in zip(c, rows)):
                fits.append((dist, par))
        # the change of the estimate nearest to the reads of each round
        c = [first(t, k, *(fits[0] if fits else (6, 0))) for k, (t, _) in enumerate(rows)]
        change = [min((round(u) - x for u, _ in per), key=lambda d: abs(d - 2)) for x in c]
        met = [change.count(i) for i in (0, 2, 4)]
        dut._log.info(f"SV OVL pelper at the edge: hart {hart}: (distance, parity) that fit all {ROUNDS} rounds {fits}; "
                      f"first read {-max(change)} .. {-min(change)} clocks after the change of the estimate; reads in the clock of the change: "
                      f"integer {met[0] + met[2]}, fraction {met[1]}")
        assert fits, f"hart {hart}: the bytes are not the estimate of any one clock: {rows}"
        assert min(met[1], met[0] + met[2]) >= 2 and max(change) > 4 and min(change) < 0, (met, change)
