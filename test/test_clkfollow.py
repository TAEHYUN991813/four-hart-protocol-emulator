# 호스트 기준 펄스열의 비정수 주기를 펌웨어가 pelper 로 읽어 tick 생성기에 넣고, 기준이 멈춘 뒤 낸 응답 프레임 에지를 이상 시각과 비교하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""firmware/clkfollow_tx.pe follows the period of a reference on P4 and answers on P5 at that rate.

For each case the bench loads the firmware (soft reset: the launcher and the tick generator start
clean), drives 65 rising edges (64 periods, 50 % high) on P4 at t_n = t_0 + round(n P CLK_PS) ps,
then holds P4 low, and logs every change of P5 with its picosecond time. The firmware sends 64
bits 1010... (0xAA, MSB first), bit j on tick j + 2 after the last reference edge, so frame edge
j belongs to tick i = j + 2 and its ideal time is t_last + i P + 10 clocks. The offset of 10
clocks and the bound |r_i| <= i/16 + 1 + 1 come from the instruction timing and the docs, before
the run: test/clkfollow_expect.py (python3 test/clkfollow_expect.py prints them). Each test logs
the expected bound of its cases before it starts them.

Periods: 37.4, 211.7 and 1000.3 clocks, each at -2 %, 0 and +2 % (nine cases, none a whole
number of clocks), one cocotb test per base period.

test_clkfollow_control: the same firmware with the fraction dropped (k = 0: 'tfk r7, r2' becomes
'tfk r7, r7' by text substitution, found exactly once). For every case the edges from
I_SURE = 4 / (f - 1/16) on (f the fraction of P) must lie outside the bound, the last one too.

test_clkfollow_change: one program load, then bursts whose period differs from the last one by 7.5, 3.2
or 1.1 clocks (ce.CHANGES). The launcher keeps its estimate over a pause and approaches such a period
with the gain 1/16 only; the firmware makes it start again by looking away over two single edges. The
other tests load the program for every case and cannot see this: the board sweep over every period of
2026-12-24 found it in the first version of the firmware, which counted 40 edges and read.
test_clkfollow_change_control: the firmware never looks away ('pelsel OUT, 1' becomes 'pelsel REF, 1',
found exactly once): the last edge of every burst after a step lies outside the bound.

Run from a private build folder: COCOTB_TEST_MODULES=test_clkfollow.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import CLK_PS, Bench  # noqa: E402
import clkfollow_expect as ce  # noqa: E402

FW = "clkfollow_tx.pe"
REF, OUT = 4, 5
CONTROL_SUBST = ("tfk r7, r2", "tfk r7, r7")   # k = 0: the integer part alone
AWAY_SUBST = ("pelsel OUT, 1", "pelsel REF, 1")   # the launcher sees every edge and keeps its old estimate
assert CLK_PS == ce.CLK_PS, "clkfollow_expect assumes a 20 ns clock"


def fw_text(control=False, away=True):
    with open(os.path.join(HERE, "..", "firmware", FW), encoding="utf8") as f:
        text = f.read()
    if control:
        old, new = CONTROL_SUBST
        assert text.count(old) == 1, f"control substitution: {old!r} found {text.count(old)} times"
        text = text.replace(old, new)
    if not away:
        old, new = AWAY_SUBST
        assert text.count(old) == 1, f"control substitution: {old!r} found {text.count(old)} times"
        text = text.replace(old, new)
    return text


class EdgeLog:
    """(ps, new level) of every change of one line."""

    def __init__(self, line):
        self.events = []
        self.task = cocotb.start_soon(self._run(line))

    async def _run(self, line):
        last = int(line.value)
        while True:
            await Edge(line)
            v = int(line.value)
            if v != last:
                self.events.append((get_sim_time("ps"), v))
            last = v


async def drive_ref(b, p, t0_ps):
    """REF_EDGES rising edges on REF at t0 + round(n P CLK_PS) ps, high for half a period; returns
    the times at which the bench drove them."""
    half = round(p * CLK_PS / 2)
    got = []
    for t in ce.ref_times_ps(p, t0_ps):
        await Timer(t - get_sim_time("ps"), unit="ps")
        b.drive(REF, 1)
        got.append(get_sim_time("ps"))
        await Timer(half, unit="ps")
        b.drive(REF, 0)
    return got


async def load(dut, b, control=False, away=True):
    b.drive(REF, 0)
    await b.run_program(text=fw_text(control, away), harts=1)
    await ClockCycles(dut.clk, 200)            # the firmware has driven P5 low and waits on P4


async def run_case(dut, b, p, n, control=False):
    """Load, drive the reference, collect the frame. Returns (rows, problems) of ce.judge."""
    await load(dut, b, control)
    return await burst(dut, b, p, n, f"P {p}{' control' if control else ''}")


async def burst(dut, b, p, n, tag):
    """One reference of period p to the running firmware, and its frame."""
    log = EdgeLog(dut.p5)
    # t_0 phase: a different fraction of a clock in each case
    t0 = get_sim_time("ps") + 100 * CLK_PS + round(((0.29 * n) % 1) * CLK_PS)
    ref = await drive_ref(b, p, t0)
    await ClockCycles(dut.clk, int((ce.TICKS[-1] + 3) * p) + 200)
    log.task.cancel()
    rows, probs = ce.judge(ref, log.events, p)
    worst = max(rows, key=lambda row: abs(row[1]) / row[2]) if rows else None
    dut._log.info(f"CLKFOLLOW {tag}: {len(log.events)} edges on P5, t_last {ref[-1]} ps; "
                  + (f"worst i {worst[0]}: r {worst[1]:+.3f} clock, bound {worst[2]:.3f}; " if worst else "")
                  + "r_i (i: r) " + ", ".join(f"{i}: {r:+.2f}" for i, r, _ in rows[::8]))
    return rows, probs


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(REF, 0)
    return b


async def follow(dut, base):
    k = ce.BASES.index(base)
    cases = ce.CASES[3 * k:3 * k + 3]
    for p in cases:
        dut._log.info(f"CLKFOLLOW expected before the run: {ce.describe(p)}")
    b = await setup(dut)
    bad = []
    for p in cases:
        rows, probs = await run_case(dut, b, p, ce.CASES.index(p))
        out = [(i, round(r, 3), round(bd, 3)) for i, r, bd in rows if abs(r) > bd]
        if probs or out:
            bad.append((p, probs, out[:6]))
    assert not bad, f"edges outside the bound: {bad}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_37(dut):
    """37.4 clocks and +-2 %: every frame edge within i/16 + 2 clocks of t_last + i P + 10."""
    await follow(dut, 37.4)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_211(dut):
    """211.7 clocks and +-2 %: every frame edge within i/16 + 2 clocks of t_last + i P + 10."""
    await follow(dut, 211.7)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_1000(dut):
    """1000.3 clocks and +-2 %: every frame edge within i/16 + 2 clocks of t_last + i P + 10."""
    await follow(dut, 1000.3)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_control(dut):
    """Negative control, k = 0 (integer part alone): for all nine cases the edges from I_SURE on,
    and the last edge, lie outside the bound."""
    for p in ce.CASES:
        ic, isure = ce.control_i(p)
        dut._log.info(f"CLKFOLLOW control expected before the run: P {p}: outside the bound at the centre "
                      f"from i = {ic}, surely from i = {isure}")
    b = await setup(dut)
    bad = []
    for p in ce.CASES:
        rows, probs = await run_case(dut, b, p, ce.CASES.index(p), control=True)
        ic, isure = ce.control_i(p)
        first = next((i for i, r, bd in rows if abs(r) > bd), None)
        inside = [(i, round(r, 3), round(bd, 3)) for i, r, bd in rows if i >= isure and abs(r) <= bd]
        dut._log.info(f"CLKFOLLOW control P {p}: first edge outside the bound i = {first} "
                      f"(expected {ic} at the centre, by {isure} surely)")
        if probs or inside or not rows or abs(rows[-1][1]) <= rows[-1][2]:
            bad.append((p, probs, inside[:6]))
    assert not bad, f"control inside the bound where it must not be: {bad}"


async def change(dut, steps, away):
    """[(base, step, rows, problems)] of every burst; the program is loaded once per base."""
    b = await setup(dut)
    got = []
    for base, seq in steps.items():
        await load(dut, b, away=away)
        for n, s in enumerate(seq):
            p = round(base + s, 6)
            rows, probs = await burst(dut, b, p, n, f"P {p} step {n}{'' if away else ' control'}")
            got.append((base, n, rows, probs))
            await ClockCycles(dut.clk, 200)
    return got


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_change(dut):
    """The period changes by at most 7.5 clocks between two bursts of one program load: every frame edge
    stays within i/16 + 2 clocks, as after a load."""
    bad = [(base, n, probs, [(i, round(r, 3), round(bd, 3)) for i, r, bd in rows if abs(r) > bd][:6])
           for base, n, rows, probs in await change(dut, ce.CHANGES, True)
           if probs or any(abs(r) > bd for _, r, bd in rows)]
    assert not bad, f"edges outside the bound after a small change of the period: {bad}"


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_clkfollow_change_control(dut):
    """Negative control, the launcher never looks away: the last edge of every burst after a step of 3.2 or
    5.5 clocks lies outside the bound, the first burst after the load stays inside."""
    bad = []
    for base, n, rows, probs in await change(dut, ce.CHANGE_CTL, False):
        i, r, bd = rows[-1] if rows else (0, 0.0, 0.0)
        if probs or (abs(r) > bd) != (n > 0):
            bad.append((base, n, probs, (i, round(r, 3), round(bd, 3))))
    assert not bad, f"control not as expected: {bad}"
