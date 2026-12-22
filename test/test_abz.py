# 증분 encoder 데이터시트(Broadcom HEDS-55xx/56xx)로 쓴 독립 모델(4 상태 Gray 순서, A/B 앞섬, A=B=0 에 묶인 index)로 abz.pe 의 발생기와 4체배 계수기를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/abz.pe. Run from a private run directory (docs/abz.md),
COCOTB_TEST_MODULES=test_abz; ABZ_FW selects another firmware file (controls).

The model is written from the Broadcom (Avago) HEDS-55xx/56xx datasheet AV02-1046EN
(November 20, 2014), "Definitions" (a vendor datasheet: quadrature encoders have no
standard): channels A and B are square waves 90 electrical degrees apart, "there are 4
states per cycle, each nominally 90 electrical degrees"; in one direction A leads B, in
the other B leads A; the index output "is a one state width (nominally 90 electrical
degrees), high true index pulse which is coincident with the low states of channels A
and B". A 4x counter counts every state change, +1 or -1 by the direction. Only the pins,
the host bytes and the data memory addresses come from the firmware header. Results are
printed as 'ABZ ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ABZ_FW", os.path.join(HERE, "..", "firmware", "abz.pe"))
PA, PB, PZ = 0, 1, 2
CPRH, CPRL, GDIR, GDONE, CNTH, CNTL, CERR, CIDX, CLASTH, CLASTL = range(10)
# Forward: A leads B. States (A, B) in order, one line changes per state.
SEQ = [(0, 0), (1, 0), (1, 1), (0, 1)]


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def s16(hi, lo):
    v = hi << 8 | lo
    return v - 0x10000 if v & 0x8000 else v


def step_delta(old, new):
    """+1, -1, 0 (no change) or None (both lines changed) from two (A, B) states."""
    if old == new:
        return 0
    i, j = SEQ.index(old), SEQ.index(new)
    d = (j - i) % 4
    return {1: 1, 3: -1}.get(d)


def model_count(p, cpr4, steps, cnt=0, idx=0, last=None):
    """A 4x counter with index reset, from the definitions: each state change +1 or -1;
    when Z rises (entering the A = B = 0 state at position 0) the count becomes 0.
    steps: list of +1/-1. Returns (p, cnt, idx, last)."""
    for d in steps:
        p = (p + d) % cpr4
        cnt += d
        if p == 0:
            last, cnt, idx = cnt, 0, idx + 1
    return p, cnt, idx, last


class Lines:
    """Records (clock, A, B, Z) at every change of the three lines."""

    def __init__(self, b):
        self.ea, self.eb, self.ez = Edges(b, PA), Edges(b, PB), Edges(b, PZ)

    def states(self):
        cl = sorted({c for c, _ in self.ea.ev + self.eb.ev + self.ez.ev})
        return [(c, self.ea.level_at(c), self.eb.level_at(c), self.ez.level_at(c)) for c in cl]


async def counter(b):
    m = await mem(b, CNTH, 6)
    return s16(m[0], m[1]), m[2], m[3]


class ModelGen:
    """Quadrature generator on the test side (A, B, Z driven by the test)."""

    def __init__(self, b, cpr4):
        self.b, self.cpr4, self.p = b, cpr4, 0
        self.out()

    def out(self):
        a, bb = SEQ[self.p % 4]
        self.b.drive(PA, a)
        self.b.drive(PB, bb)
        self.b.drive(PZ, 1 if self.p % self.cpr4 == 0 else 0)

    async def move(self, n, period_ps, rev=False):
        for _ in range(n):
            await Timer(period_ps, unit="ps")
            self.p = (self.p + (-1 if rev else 1)) % self.cpr4
            self.out()

    async def jump(self, period_ps):
        """A and B change together (an invalid transition): two states ahead."""
        await Timer(period_ps, unit="ps")
        self.p = (self.p + 2) % self.cpr4
        a, bb = SEQ[self.p % 4]
        self.b.drive(PA, a)
        self.b.drive(PB, bb)
        self.b.drive(PZ, 1 if self.p % self.cpr4 == 0 else 0)


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_abz_model(dut):
    """The model alone: one line per state, 4 states per cycle, deltas, index state."""
    for i in range(4):
        a, b = SEQ[i], SEQ[(i + 1) % 4]
        assert (a[0] != b[0]) + (a[1] != b[1]) == 1
        assert step_delta(a, b) == 1 and step_delta(b, a) == -1
        assert step_delta(a, SEQ[(i + 2) % 4]) is None
    assert SEQ[0] == (0, 0)  # the index state: A and B low
    dut._log.info("ABZ model: Gray order, +1/-1/invalid deltas, index at A = B = 0")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_abz_gen(dut):
    """Hart 0 alone: moves forward and back through the index (CPR4 = 40) at periods of
    100, 50 and 31 ticks; every state timed to the clock, one line per state, A leads B
    forward, Z exactly the A = B = 0 state at position 0."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 1, data={CPRH: 0, CPRL: 40, GDONE: 0})
    ln = Lines(b)
    h = Host(b)
    moves = [(0, 100, 50), (1, 50, 70), (0, 40, 33), (1, 100, 13)]
    for d, per, n in moves:
        h.out += [d, per >> 8, per & 0xFF, n >> 8, n & 0xFF]
    t = sum(per * n for _, per, n in moves) * 0.04 + 200
    await h.wait_sent(t)
    while (await h.mem(GDONE))[0] < len(moves) + 1:
        await Timer(20, unit="us")
    await h.stop()
    st = ln.states()
    p, i = 0, 0
    worst = []
    for (d, per, n) in moves:
        for _ in range(n):
            c, a, bb, z = st[i + 1]
            pc = st[i][0]
            old, new = (st[i][1], st[i][2]), (a, bb)
            assert step_delta(old, new) == (-1 if d else 1), f"state {i}: {old} -> {new}, direction {d}"
            p = (p + (-1 if d else 1)) % 40
            assert z == (1 if p == 0 else 0), f"state {i}: Z {z} at position {p}"
            if i > 0 and c - pc != 2 * per:
                worst.append((i, c - pc, 2 * per))
            i += 1
    # the first state of each move follows the command, so only states inside a move count
    starts = {0}
    k = 0
    for _, _, n in moves:
        k += n
        starts.add(k)
    bad = [w for w in worst if w[0] not in starts]
    assert not bad, f"state lengths {bad[:5]}"
    assert len(st) == i + 1, f"{len(st) - 1} state changes, want {i}"
    assert await late(b) == (0, 0)
    dut._log.info(f"ABZ gen: {i} states, each exactly 2 x period clocks (200, 100, 80), one line per "
                  f"state, A leads B forward, Z only in state 00 at position 0 (one state wide), late flags 0")


@cocotb.test(timeout_time=40, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_abz_gen_fastest(dut):
    """Hart 0 alone: forward then back at falling periods; the shortest period without a
    late twait is GMIN of the firmware header, one tick less sets the late flag."""
    gmin = int(__import__("re").search(r"^\.equ GMIN, (\d+)", fw_text(), __import__("re").M).group(1))
    res = {}
    b = Bench(dut)
    await b.start()
    # CPR4 = 256 and 510 states forward: at state 255 the position's low byte carries, the
    # position wraps to 0 (Z) and the count's low byte borrows in the same period, the
    # longest path of the step loop.
    for per in (gmin + 2, gmin + 1, gmin, gmin - 1):
        await load(b, fw_text(), 1, data={CPRH: 1, CPRL: 0, GDONE: 0})
        h = Host(b)
        h.out += [0, 0, per, 0x01, 0xFE, 1, 0, per, 0x01, 0xFE]
        await h.wait_sent(2000)
        while (await h.mem(GDONE))[0] < 3:
            await Timer(10, unit="us")
        res[per] = (await h.late())[0]
        await h.stop()
    assert res == {gmin + 2: 0, gmin + 1: 0, gmin: 0, gmin - 1: 1}, f"late flags {res}"
    dut._log.info(f"ABZ gen fastest: period {gmin} ticks ({1e3 / (gmin * 0.04):.0f} k states/s) on time, "
                  f"{gmin - 1} late; flags {res}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_abz_counter(dut):
    """Hart 1 alone, model generator (CPR4 = 64): forward and back through the index, three
    invalid jumps, then shorter and shorter state periods until a count goes wrong."""
    b = Bench(dut)
    await b.start()
    g = ModelGen(b, 64)
    g.p = 10
    g.out()
    await load(b, fw_text(), 2, data={CNTH: 0, CNTL: 0, CERR: 0, CIDX: 0})
    await Timer(40, unit="us")  # the counter builds its table first (about 26 us)
    mp, mc, mi, ml = 10, 0, 0, None
    for n, per, rev in ((30, 2_000_000, False), (40, 1_500_000, False), (20, 1_500_000, True),
                        (5, 1_500_000, True)):
        await g.move(n, per, rev)
        mp, mc, mi, ml = model_count(mp, 64, [-1 if rev else 1] * n, mc, mi, ml)
        cnt, err, idx = await counter(b)
        last = s16(*(await mem(b, CLASTH, 2)))
        assert (cnt, err, idx) == (mc, 0, mi) and (ml is None or last == ml), \
            f"after {n} {'back' if rev else 'forward'}: chip {(cnt, err, idx, last)}, model {(mc, 0, mi, ml)}"
        dut._log.info(f"ABZ counter {n} {'back' if rev else 'forward'}: count {cnt}, index pulses {idx}, last {last}")
    for _ in range(3):
        await g.jump(2_000_000)
    mp = g.p
    await g.move(1, 2_000_000)
    mp, mc, mi, ml = model_count(mp, 64, [1], mc, mi, ml)
    cnt, err, idx = await counter(b)
    assert (cnt, err) == (mc, 3), f"invalid jumps: {(cnt, err, idx)}, model count {mc}"
    dut._log.info(f"ABZ counter: 3 invalid jumps counted in CERR, not in the count ({cnt})")
    ok = []
    for per_ns in (1500, 1200, 1100, 1000, 900, 800, 700):
        n = 37
        await g.move(n, per_ns * 1000)
        mp, mc, mi, ml = model_count(mp, 64, [1] * n, mc, mi, ml)
        await Timer(5, unit="us")
        cnt, err, idx = await counter(b)
        good = (cnt, err, idx) == (mc, 3, mi)
        dut._log.info(f"ABZ counter {per_ns} ns per state: count {cnt} (model {mc}), {'right' if good else 'WRONG'}")
        if not good:
            break
        ok.append(per_ns)
    assert 1200 in ok, f"periods counted right: {ok}"
    dut._log.info(f"ABZ counter: right down to {ok[-1]} ns per state ({1e3 / ok[-1]:.2f} M states/s)")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_abz_loop(dut):
    """Both harts: the counter follows the generator of the same chip (CPR4 = 400) through
    several revolutions both ways; count, index pulses and the count kept at the last index
    equal the model's."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 3, data={CPRH: 1, CPRL: 0x90, GDONE: 0, CNTH: 0, CNTL: 0, CERR: 0, CIDX: 0})
    await Timer(40, unit="us")  # the counter builds its table first
    h = Host(b)
    moves = [(0, 40, 450), (1, 40, 900), (0, 60, 123)]
    for d, per, n in moves:
        h.out += [d, 0, per, n >> 8, n & 0xFF]
    await h.wait_sent(6000)
    while (await h.mem(GDONE))[0] < len(moves) + 1:
        await Timer(50, unit="us")
    await Timer(5, unit="us")
    m = await h.mem(CNTH, 6)
    await h.stop()
    cnt, err, idx, last = s16(m[0], m[1]), m[2], m[3], s16(m[4], m[5])
    steps = []
    for d, _, n in moves:
        steps += [-1 if d else 1] * n
    _, mc, mi, ml = model_count(0, 400, steps)
    assert (cnt, err, idx, last) == (mc, 0, mi, ml), f"chip {(cnt, err, idx, last)}, model {(mc, 0, mi, ml)}"
    assert await late(b) == (0, 0)
    dut._log.info(f"ABZ loop: count {cnt} = generator position, {idx} index pulses, count before the last "
                  f"index {last}, errors 0, late flags 0")
