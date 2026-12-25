# 발사기가 잠긴 뒤 호스트 클록 주기가 8 클럭 미만 바뀌면 예측 edge 가 얼마나 어긋나고 몇 edge 뒤 돌아오는지 plaunch 로 재고, 두 처방(soft reset, 두 번 눈 돌리기)과 대조군을 보는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The launcher keeps its period estimate over a pause; a new period within -8..+7 clocks of it is
followed with the gain 1/16 while the lock stays on (src/pe_pel.v e_gap and e_norm). This module
measures how far the predicted edge is off and for how many edges, on the whole chip, and checks the
two ways to start the estimate again. The expected values come from the integer model of
test/pel_step_expect.py (python3 test/pel_step_expect.py prints them), before the run.

The bench drives rising edges on P4 on whole clocks, half a clock after a clock edge. The firmware
(FW below) counts 41 edges after a soft reset, then arms 'plaunch OUT, v, 0' after every reference
edge it sees, v alternating, so every change of P5 is the launcher's prediction of the next edge;
the change minus the reference edge nearest to it, minus LAUNCH_OFS = 0.5 clock, is the prediction
error e_i of the model (i the edge the launch was armed after). The firmware notices a pause with a
1,000-clock timeout and arms again after the first edge that ends it; nothing is pending during
the pause, so err stays 0.

test_pel_step_sizes: lock at 100 clocks, a 3,000-clock pause, then 100 + s clocks for s = -8, -7,
-4, -2, -1, +1, +2, +4, +7 (90 edges each). Every launch within 1 clock of the model, the peak
error and the last edge more than 1 clock off equal to the model's, STATUS locked 1 and err 0
read four times during the 90 edges and at the end, and PEL_R equal to the model's estimate.
test_pel_step_workarounds: s = -8 and +7, once with a soft reset in the pause (the host), once with
the firmware looking away twice after the pause (P6, held low by the bench, as the reference over
one edge, twice: firmware/clkfollow_tx.pe), each followed by 40 counted edges: every launch of the
next 30 edges within 1 clock of the reference edge.
test_pel_step_control: the look-away firmware with 'pelsel IDLE, 1' replaced by 'pelsel REF, 1'
(found exactly once): the same 30 launches; the check 'within 1 clock' must fail, at the edges
the model gives.

Run from a private build folder: COCOTB_TEST_MODULES=test_pel_step.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import CLK_PS, Bench  # noqa: E402
import pel_step_expect as pe  # noqa: E402

REF, OUT, IDLE = 4, 5, 6
assert pe.RELEARN_EDGES == 40, "FW counts 40 edges after the restart"
FW = """
.equ REF, 4
.equ OUT, 5
.equ IDLE, 6
start:  pelsel REF, 1
        low OUT
        ldi r6, 41              ; the first edge after the soft reset and 40 more (the lock needs 34)
cnt:    waitp REF, 0
        waitp REF, 1
        djnz r6, cnt
a1:     plaunch OUT, 1, 0       ; the next edge
        tset 500                ; 1,000 clocks: no edge means a pause
        waitp.to REF, 0
        jz gone
        waitp.to REF, 1
        jz gone
        plaunch OUT, 0, 0
        tset 500
        waitp.to REF, 0
        jz gone
        waitp.to REF, 1
        jz gone
        jmp a1
gone:   waitp REF, 1            ; edge 1 after the pause: a gap, the lock returns at once
        jmp a1
away:   ldi r6, 2               ; look away over one edge, twice (firmware/clkfollow_tx.pe)
aw:     pelsel IDLE, 1
        waitp REF, 0
        waitp REF, 1
        waitp REF, 0
        pelsel REF, 1
        waitp REF, 1
        djnz r6, aw
        ldi r6, 40
cnt2:   waitp REF, 0
        waitp REF, 1
        djnz r6, cnt2
        jmp a1
"""
AWAY_SUBST = ("gone:   waitp REF, 1            ; edge 1 after the pause: a gap, the lock returns at once\n"
              "        jmp a1", "gone:   waitp REF, 1\n        jmp away")
CONTROL_SUBST = ("pelsel IDLE, 1", "pelsel REF, 1")


def fw_text(away=False, control=False):
    text = FW
    for on, (old, new) in ((away, AWAY_SUBST), (control, CONTROL_SUBST)):
        if on:
            assert text.count(old) == 1, f"substitution {old!r} found {text.count(old)} times"
            text = text.replace(old, new)
    return text


class Case:
    """One run: the reference edge times (ps) and every change of P5."""

    def __init__(self, dut, b):
        self.dut, self.b = dut, b
        self.edges = []
        self.out = []
        self.task = cocotb.start_soon(self._log(dut.p5))

    async def _log(self, line):
        last = int(line.value)
        while True:
            await Edge(line)
            v = int(line.value)
            if v != last:
                self.out.append(get_sim_time("ps"))
            last = v

    async def ref(self, p, n, gap=None):
        """n rising edges p clocks apart (the first gap clocks after the last edge), high half a period."""
        t = self.edges[-1] + (gap if gap else p) * CLK_PS if self.edges else None
        if t is None:
            await RisingEdge(self.dut.clk)
            t = get_sim_time("ps") + 20 * CLK_PS + CLK_PS // 2
        for _ in range(n):
            await Timer(t - get_sim_time("ps"), unit="ps")
            self.b.drive(REF, 1)
            self.edges.append(t)
            await Timer(p // 2 * CLK_PS, unit="ps")
            self.b.drive(REF, 0)
            t += p * CLK_PS

    def errors(self, first, last):
        """{i: measured e_i} for the launches armed after edges first .. last after the pause
        (self.edges[base + j] is edge j). A change more than 45 clocks from every edge is not a
        launch on an edge (the launch armed after the last edge before a pause, 'low OUT' at a load)."""
        got = {}
        for t in self.out:
            k = min(range(len(self.edges)), key=lambda j: abs(self.edges[j] - t))
            if abs(t - self.edges[k]) > 45 * CLK_PS:
                continue
            i = k - self.base - 1        # aimed at edge i + 1 after the pause: armed after edge i
            if first <= i <= last:
                e = (t - self.edges[k]) / CLK_PS - pe.LAUNCH_OFS
                assert i not in got, f"two launches on edge {i + 1}"
                got[i] = e
        return got


async def status(b):
    st = await b.status()
    return (st[0] >> 2) & 1, st[4] >> 7


async def pel_r(b):
    hi, lo = (await b.xfer([0x34, 0, 0]))[1:]
    return hi << 8 | lo


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(REF, 0)
    b.drive(IDLE, 0)
    return b


async def run(dut, b, s, workaround=None, control=False):
    """Lock at P0, pause, step to P0 + s. Returns (case, status reads during the tracking)."""
    await b.run_program(text=fw_text(away=workaround == "away", control=control), harts=1)
    await ClockCycles(dut.clk, 100)
    c = Case(dut, b)
    await c.ref(pe.P0, pe.LEARN_EDGES)
    p = pe.P0 + s
    if workaround == "reset":
        await ClockCycles(dut.clk, 3 * pe.P0)
        await b.run_program(text=fw_text(), harts=1)          # the host's soft reset in the pause
        gap = (get_sim_time("ps") - c.edges[-1]) // CLK_PS + 200
    else:
        gap = pe.PAUSE
    c.base = len(c.edges) - 1                                  # edges[base + i] is edge i after the pause
    n = pe.TRACK_EDGES if workaround is None and not control else 5 + pe.RELEARN_EDGES + 31
    reads = []
    drv = cocotb.start_soon(c.ref(p, n, gap))
    if workaround is None and not control:
        for k in (15, 35, 55, 75):
            while len(c.edges) - c.base < k:
                await ClockCycles(dut.clk, 50)
            reads.append(await status(b))
    await drv
    reads.append(await status(b))                              # the reference still within 2 periods
    await ClockCycles(dut.clk, 3 * p)
    c.task.cancel()
    return c, reads


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_step_sizes(dut):
    """After a pause the period changes by -8..+7 clocks: the predicted edge is off by the model's
    error for the model's number of edges, with locked 1 and err 0 all the time."""
    exp = {s: pe.step_case(s) for s in pe.STEPS}
    for s in pe.STEPS:
        peak, last = pe.summary(exp[s][0])
        dut._log.info(f"PELSTEP expected before the run: step {s:+d}: peak {peak:+d} clocks, more than 1 clock "
                      f"off up to edge {last}, PEL_R {exp[s][1] & 0xFFFF:#06x}")
    b = await setup(dut)
    bad = []
    for s in pe.STEPS:
        rows, per = exp[s]
        c, reads = await run(dut, b, s)
        got = c.errors(1, pe.TRACK_EDGES - 1)
        model = {i: e for i, e, _ in rows if i <= pe.TRACK_EDGES - 1}
        miss = sorted(set(model) - set(got))
        off = [(i, got[i], model[i]) for i in sorted(got) if abs(got[i] - model[i]) > pe.TOL]
        m_peak = max(got.values(), key=abs)
        m_last = max((i for i, e in got.items() if abs(e) > 1 + pe.TOL / 2), default=0)
        reg = await pel_r(b)
        peak, last = pe.summary(rows)
        dut._log.info(f"PELSTEP step {s:+d}: {len(got)} launches, measured peak {m_peak:+.2f} (model {peak:+d}), "
                      f"last edge more than 1.5 clocks off {m_last} (model {last}), status reads {reads}, "
                      f"PEL_R {reg:#06x} (model {per & 0xFFFF:#06x}); e_i (i: e) "
                      + ", ".join(f"{i}: {got[i]:+.1f}" for i in sorted(got)[::8]))
        if (len(miss) > 1 or off or abs(m_peak - peak) > pe.TOL or abs(m_last - last) > 2
                or any(r != (1, 0) for r in reads) or reg != per & 0xFFFF):
            bad.append((s, miss[:4], off[:4], m_peak, m_last, reads, hex(reg)))
    assert not bad, f"not as the model: {bad}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_step_workarounds(dut):
    """s = -8 and +7: a soft reset in the pause, or the firmware looking away twice, and every launch
    of the 30 edges after the relearning is within 1 clock of its reference edge."""
    b = await setup(dut)
    bad = []
    for s in pe.WORK_STEPS:
        for w in ("reset", "away"):
            rows, _ = pe.step_case(s, w)
            i0 = rows[0][0]
            dut._log.info(f"PELSTEP expected before the run: step {s:+d} {w}: largest model error "
                          f"{max(abs(e) for i, e, _ in rows if i <= i0 + 29)} from edge {i0}")
            c, reads = await run(dut, b, s, w)
            got = c.errors(i0, i0 + 29)
            worst = max(got.values(), key=abs) if got else None
            dut._log.info(f"PELSTEP step {s:+d} {w}: {len(got)} launches from edge {i0}, worst {worst}, "
                          f"status at the end {reads[-1]}")
            if len(got) < 29 or abs(worst) > 1 or reads[-1] != (1, 0):
                bad.append((s, w, len(got), worst, reads[-1]))
    assert not bad, f"a workaround left an error above 1 clock: {bad}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pel_step_control(dut):
    """Negative control: the look-away firmware with the look away taken out. On the same 30 edges the
    check 'within 1 clock' fails, at the edges the model gives, with locked 1 and err 0."""
    b = await setup(dut)
    bad = []
    lo, _ = pe.control_window()
    for s in pe.WORK_STEPS:
        rows, _ = pe.step_case(s)
        model = {i: e for i, e, _ in rows if lo <= i <= lo + 29}
        m_out = sorted(i for i, e in model.items() if abs(e) > 1)
        dut._log.info(f"PELSTEP control expected before the run: step {s:+d}: more than 1 clock off at "
                      f"{len(m_out)} of the edges {lo}..{lo + 29}, largest {max(model.values(), key=abs):+d}")
        c, reads = await run(dut, b, s, "away", control=True)
        got = c.errors(lo, lo + 29)
        within = bool(got) and all(abs(e) <= 1 for e in got.values())
        off = [(i, got[i], model[i]) for i in sorted(got) if abs(got[i] - model[i]) > pe.TOL]
        dut._log.info(f"PELSTEP control step {s:+d}: {len(got)} launches, within 1 clock: {within}, worst "
                      f"{max(got.values(), key=abs) if got else None}, status at the end {reads[-1]}")
        if within or len(got) < 29 or off or reads[-1] != (1, 0):
            bad.append((s, within, len(got), off[:4], reads[-1]))
    assert not bad, f"control not as expected: {bad}"
