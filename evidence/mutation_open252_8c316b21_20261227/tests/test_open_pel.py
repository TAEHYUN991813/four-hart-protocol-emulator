# 발사기가 잠긴 바로 뒤, 쉬었다 이어진 뒤, 가장 긴 주기에서도 예측한 때에 핀을 바꾸는지와 틱 발생기의 12비트 분수를 핀에서 재는 시험
# SPDX-License-Identifier: Apache-2.0
"""The predictive launcher at the edges of its range, and a tick generator with a large fraction.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources: docs/architecture.md, Predictive launcher ("The pin changes ... at edge + offset within one
clock"; "It locks after 32 consistent intervals"; "An interval more than 7 clocks too long is a
pause: the edge that ends it re-anchors the phase and keeps the period, so the lock returns at that
edge"; periods of 8 to 32767 clocks) and docs/tickgen.md (a tick every N + k/M clocks, k and M of 12
bits). Run: make COCOTB_TEST_MODULES=test_open_pel"""
import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from pel_step_expect import Pel
from test import Bench, CLK_PS

REF, OUT, GO, OFF = 0, 3, 4, 10

LAUNCH = f"""
start:  pelsel {REF}, 1
        low {OUT}
        ldi r1, {{off}}
again:  waitp {GO}, 1
        plaunchr {OUT}, 1, r1   ; at the next rise of the reference + off clocks
        waitp {OUT}, 1
        low {OUT}
        waitp {GO}, 0
        jmp again
"""


class Ref:
    """The bench's reference clock: one rise at a time, and the launches seen on the line."""

    def __init__(self, dut, b):
        self.dut, self.b, self.rises, self.ups = dut, b, [], []
        cocotb.start_soon(self.watch())

    def now(self):
        return round(get_sim_time("ps") / CLK_PS)

    async def watch(self):
        line = self.b.line(OUT)
        while True:
            await Edge(line)
            if self.b.level(OUT) == 1:
                self.ups.append(self.now())

    async def rise(self, clocks):
        """A rise, then `clocks` clocks until the next one."""
        self.rises.append(self.now())
        self.b.drive(REF, 1)
        await ClockCycles(self.dut.clk, clocks // 2)
        self.b.drive(REF, 0)
        await ClockCycles(self.dut.clk, clocks - clocks // 2)

    async def launch(self, period):
        """Arm after a rise; the clocks from the next rise to the change of the pin, or None."""
        n = len(self.ups)
        self.b.drive(GO, 1)
        await self.rise(period)
        self.b.drive(GO, 0)
        await self.rise(period)
        return self.ups[n] - self.rises[-1] if len(self.ups) == n + 1 else None


async def setup(dut, off):
    b = Bench(dut)
    await b.start()
    b.drive(REF, 0)
    b.drive(GO, 0)
    await b.run_program(text=LAUNCH.format(off=off))
    await ClockCycles(dut.clk, 100)
    return b, Ref(dut, b)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launch_after_lock_and_after_pauses(dut):
    """The first launch the lock allows, launches after a pause of 3,000 clocks that follows an
    interval 7 clocks too long, and after a pause of 20,000 clocks: all within one clock of the
    predicted edge + offset."""
    b, ref = await setup(dut, OFF)
    for _ in range(33):
        await ref.rise(100)
    got = {"after the lock (rise 34)": await ref.launch(100)}
    for _ in range(40):
        await ref.rise(100)
    got["locked"] = await ref.launch(100)
    await ref.rise(107)                       # one late edge, still consistent
    await ref.rise(3000)                      # and a pause
    got["after 3,000 clocks"] = await ref.launch(100)
    for _ in range(80):
        await ref.rise(100)
    await ref.rise(20000)
    got["after 20,000 clocks"] = await ref.launch(100)
    err = (await b.status())[4] >> 7
    dut._log.info(f"OPEN PEL: clocks from the reference edge to the launch at offset {OFF}: {got}, err {err}")
    assert err == 0
    assert all(v is not None and abs(v - got["locked"]) <= 1 for v in got.values()), got
    assert abs(got["locked"] - OFF) <= 1, got


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_launch_after_a_pause_to_the_clock(dut):
    """Four uneven intervals leave an estimate of exactly 100 clocks (test/pel_step_expect.py, the integer
    model of the estimator). A pause keeps the estimate and puts the phase correction back to 0, so the
    launch after it comes as many clocks after the model's prediction as every other launch. A correction
    of 1/256 clock below 0 would make it one clock early."""
    b, ref = await setup(dut, OFF)
    model, last, late = Pel(), 0, {}

    async def rise(clocks):
        nonlocal last
        model.edge(last)
        last = clocks
        await ref.rise(clocks)

    async def launch(name):
        """The first edge arms, the launch belongs to the second one."""
        nonlocal last
        model.edge(last)
        want = ref.now() + model.ph_int() + OFF
        assert model.locked and await ref.launch(100) is not None, name
        late[name] = ref.ups[-1] - want
        model.edge(100)
        last = 100

    for _ in range(35):
        await rise(100)
    await launch("locked")
    for clocks in (101, 102, 98, 99, 3000):
        await rise(clocks)
    assert model.per == 100 << 8, model.per
    await launch("after the pause")
    dut._log.info(f"OPEN PEL: clocks from the model's launch to the launch: {late}")
    assert len(set(late.values())) == 1 and late["locked"] in (0, 1), late


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_launch_with_the_longest_period(dut):
    """A reference of 32,700 clocks (1.53 kHz) and an offset of 100 clocks. (only: pe_pel)"""
    b, ref = await setup(dut, 100)
    for _ in range(33):
        await ref.rise(32700)
    got = await ref.launch(32700)
    err = (await b.status())[4] >> 7
    dut._log.info(f"OPEN PEL: period 32,700 clocks: launch {got} clocks after the edge, offset 100, err {err}")
    assert err == 0 and got is not None and abs(got - 100) <= 1, (got, err)


TICK = """
start:  ldi r2, {kh}
        ldi r3, {kl}
        tfk r2, r3
        ldi r2, {mh}
        ldi r3, {ml}
        tfm r2, r3
        ldi r2, 0
        ldi r3, 40
        low 1
        ldi r1, 16
        tfn r2, r3
next:   twait.f
        high 1
        twait.f
        low 1
        djnz r1, next
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_tick_fraction_of_twelve_bits(dut):
    """k = 3000, M = 4000: a tick every 40.75 clocks."""
    b = Bench(dut)
    await b.start()
    at = []

    async def watch():
        while True:
            await Edge(b.line(1))
            at.append(round(get_sim_time("ps") / CLK_PS))
    w = cocotb.start_soon(watch())
    await b.run_program(text=TICK.format(kh=3000 >> 8, kl=3000 & 255, mh=4000 >> 8, ml=4000 & 255))
    await ClockCycles(dut.clk, 2000)
    w.cancel()
    t = at[-32:]
    off = [x - t[0] - 40.75 * i for i, x in enumerate(t)]
    assert len(t) == 32 and max(off) - min(off) <= 2, off
