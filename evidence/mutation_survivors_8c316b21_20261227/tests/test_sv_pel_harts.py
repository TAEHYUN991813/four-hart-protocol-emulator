# 네 hart 가 저마다 자기 핀에 발사를 걸고 같은 핀을 자기 명령으로 되돌려, 발사가 무장한 hart 의 레지스터만 바꾸는지 핀에서 재는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/architecture.md: "Each of the four harts drives P0 to P7 through its own output and enable
registers", "A launch changes the output bit of the hart that armed it", and for pelsel.oe "A
launch armed in this mode writes val to the enable bit of pin (1 pulls the line, 0 releases it)".

Harts 0, 1 (core 0), 2 and 3 (core 1) use P4, P5, P6 and P7, one pin each, at the same time. The
reference clock is P2 (85.33 clocks a period, so its edges drift through every clock phase); P3
goes high once the launcher has locked. In every round a hart changes its pin once by a launch
and once by an instruction, in both directions:

- test_launch_enable_each_hart (pelsel.oe, open drain): the launch pulls the line and the hart
  lets it go with rel; then the hart pulls it with low and the launch lets it go.
- test_launch_output_each_hart (pelsel): the launch drives the pin high and the hart drives it
  low; then the hart drives it high and the launch low.

A launch that changes another hart's register leaves the pin where it was, or leaves it low after
the hart has let go. Judged on the lines P4 to P7 only: every line makes four changes a round,
the changes of the launches lie on a P2 rise plus the offset, within 1.5 clocks.
Run: make COCOTB_TEST_MODULES=test_sv_pel_harts"""
import cocotb
from cocotb.triggers import Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run

HALF_PS = 853333
REF, GO = 2, 3
ROUNDS = 3

ENABLE = """
{name}: {pelsel}
        low {pin}
        rel {pin}               ; open drain: released, the pull-up holds the line high
        waitp {go}, 1           ; the launcher has locked
        ldi r7, {rounds}
{name}l: plaunch {pin}, 1, 10   ; the launch pulls the line
        waitp {pin}, 0
        rel {pin}               ; this hart lets it go
        waitp {pin}, 1
        low {pin}               ; this hart pulls it
        plaunch {pin}, 0, 20    ; the launch lets it go
        waitp {pin}, 1
        djnz r7, {name}l
        halt
"""
OUTPUT = """
{name}: {pelsel}
        low {pin}               ; driven low
        waitp {go}, 1
        ldi r7, {rounds}
{name}l: plaunch {pin}, 1, 10   ; the launch drives it high
        waitp {pin}, 1
        low {pin}               ; this hart drives it low
        waitp {pin}, 0
        high {pin}              ; this hart drives it high
        plaunch {pin}, 0, 20    ; the launch drives it low
        waitp {pin}, 0
        djnz r7, {name}l
        halt
"""


async def four_harts(dut, text, pelsel):
    """Run text on the four harts (P4 to P7); return the changes (ps, level) of each line and the
    times of the P2 rises."""
    b = Bench(dut)
    await b.start()
    b.drive(REF, 0)
    b.drive(GO, 0)
    await b.xfer([0x01, 0])

    def core(first, pins):
        t = "".join(text.format(name=n, pin=p, go=GO, rounds=ROUNDS, pelsel=pelsel if first and k == 0 else "nop")
                    for k, (n, p) in enumerate(zip(("a", "b"), pins)))
        return assemble(t)
    w0, l0 = core(True, (4, 5))
    w1, l1 = core(False, (6, 7))
    await load0(b, w0, l0["b"])
    await load1(b, w1, l1["b"])
    await run(b, 3, 3)
    log = {p: [] for p in (4, 5, 6, 7)}

    async def watch(p):
        while True:
            await Edge(b.line(p))
            log[p].append((get_sim_time("ps"), b.level(p)))
    await Timer(2, "us")
    tasks = [cocotb.start_soon(watch(p)) for p in log]
    rises = []
    for k in range(40 + 4 * 2 * ROUNDS + 24):
        if k == 40:
            b.drive(GO, 1)      # 40 rises seen: the launcher has locked (32 consistent periods)
        b.drive(REF, 1)
        rises.append(get_sim_time("ps"))
        await Timer(HALF_PS, "ps")
        b.drive(REF, 0)
        await Timer(HALF_PS, "ps")
    for t in tasks:
        t.cancel()
    return b, log, rises


def judge(dut, what, log, rises, first, launches):
    """first: the level of the first change; launches: {position in the round: offset in clocks}."""
    res = {}
    for hart, p in enumerate(sorted(log)):
        ch = [(t, v) for t, v in log[p] if t > rises[39]]
        levels = [v for _, v in ch]
        want = [first ^ (k & 1) for k in range(4 * ROUNDS)]
        off = [min((t - r for r in rises if r <= t), default=0) / CLK_PS for k, (t, _) in enumerate(ch) if k % 4 in launches]
        exp = [launches[k % 4] for k in range(len(ch)) if k % 4 in launches]
        bad = [(round(o, 2), e) for o, e in zip(off, exp) if abs(o - e) > 1.5]
        res[hart] = (p, len(ch), levels == want, len(off), bad)
    for hart, (p, n, ok, k, bad) in res.items():
        dut._log.info(f"SV PEL {what}: hart {hart} on P{p}: {n} changes of the line (expected {4 * ROUNDS}), "
                      f"levels right {ok}, launches {k}, off the P2 rise + offset {bad}")
    for hart, (p, n, ok, k, bad) in res.items():
        assert n == 4 * ROUNDS and ok, (f"hart {hart}, P{p}: the line made {n} changes, expected {4 * ROUNDS}: "
                                        f"a launch and the hart's own instruction do not act on the same register")
        assert not bad, f"hart {hart}, P{p}: launches off the predicted edge: {bad}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launch_enable_each_hart(dut):
    _, log, rises = await four_harts(dut, ENABLE, f"pelsel.oe {REF}, 1")
    # a round: 0 pulled by the launch, 1 released by rel, 2 pulled by low, 3 released by the launch
    judge(dut, "enable", log, rises, 0, {0: 10, 3: 20})


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launch_output_each_hart(dut):
    _, log, rises = await four_harts(dut, OUTPUT, f"pelsel {REF}, 1")
    # a round: 0 high by the launch, 1 low by low, 2 high by high, 3 low by the launch
    judge(dut, "output", log, rises, 1, {0: 10, 3: 20})
