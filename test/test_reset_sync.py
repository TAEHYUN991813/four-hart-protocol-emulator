# rst_n 해제 시점을 clock 주기 안에서 sweep 해 내부 reset 이 항상 clock edge 에서 풀리는지, assert 는 clock 없이도 즉시 되는지 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Reset synchronizer of src/project.v (rst_m, rst_s).

rst_n low resets every flip-flop at once, with or without a clock. After rst_n rises, the
reset the blocks see (rst_s) rises at the second rising clk edge, wherever in the clock
period rst_n rose, so every flip-flop leaves reset at the same edge and with a whole
clock of recovery time. The first clock in which anything moves is therefore two clocks
later than without the synchronizer.

A zero-delay RTL simulation cannot show a recovery violation, so the tests check what
makes one impossible: the time at which the reset of the blocks rises, to the picosecond,
against the clock edges (RTL only, it reads the hierarchy), and the first-moving
registers (the slot of both cores, the zero-fill counters of both shared SRAMs). The
control in test/controls.sh (reset_no_sync) hands rst_n to the blocks directly; the sweep
then fails at every release that is not on a clock edge.
"""
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS

GL = os.environ.get("GATES") == "yes"
# Gate level with SDF delays (test/run_sdf_gl.sh sets SDF_CORNER): rst_n low reaches the pins
# through the reset tree and the output buffers, so the outputs are read once they settle
# (at most RST_SETTLE_PS) and the delay is reported instead of being required to be 0.
SDF = os.environ.get("SDF_CORNER", "none") != "none"
RST_SETTLE_PS = 10000

# Release offsets after a rising clk edge, in 1/20000 of the clock period (ps at 50 MHz):
# every nanosecond, and 1 ps either side of both clock edges. Offset 0 is a release in
# the time step of the rising edge itself (the edge does not see it).
OFFSETS = sorted(set(list(range(0, 20000, 1000)) + [1, 9999, 10001, 19999]))


def ps(n):
    return n * CLK_PS // 20000


async def begin(dut):
    """Clock running, reset held, inputs idle. Returns the bench and a rising edge time."""
    b = Bench(dut)
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = b.ui
    dut.ext_oe.value = 0
    dut.ext_out.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    return b, get_sim_time("ps")


def next_edge(t_ref, t, n):
    """Time of the n-th rising clk edge strictly after t (edges at t_ref + k * CLK_PS)."""
    k = (t - t_ref) // CLK_PS + n
    return t_ref + k * CLK_PS


async def release_at(dut, off):
    """rst_n high off ps after a rising edge. Returns the release time."""
    await RisingEdge(dut.clk)
    if off:
        await Timer(ps(off), unit="ps")
    dut.rst_n.value = 1
    return get_sim_time("ps")


def first_movers(dut):
    u = dut.user_project
    return (int(u.u_core.slot.value), int(u.u_core1.slot.value),
            int(u.u_shm.ic.value), int(u.u_shm1.ic.value))


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_release_sweep_internal_reset_on_clock_edge(dut):
    """For every release offset: the reset of the blocks rises exactly at the second
    rising clk edge after rst_n, never between edges, and falls in the time step in which
    rst_n falls (also between edges). The slot of both cores and both zero-fill counters
    hold their reset values up to that edge and count from the next one, together."""
    b, t_ref = await begin(dut)
    leaf = dut.user_project.u_core.rst_n
    for off in OFFSETS:
        t_rel = await release_at(dut, off)
        assert int(leaf.value) == 0, f"offset {off}: the blocks left reset with rst_n"
        await RisingEdge(leaf)
        t_up = get_sim_time("ps")
        want = next_edge(t_ref, t_rel, 2)
        assert t_up == want, (f"offset {off} ps: block reset rose {t_up - t_rel} ps after rst_n, "
                              f"{(t_up - t_ref) % CLK_PS} ps after a clock edge; want the second "
                              f"edge, {want - t_rel} ps after rst_n")
        # Half a clock after edge k from there: k clocks out of reset.
        for k in range(4):
            await FallingEdge(dut.clk)
            got = first_movers(dut)
            assert got == (k & 1, k & 1, k, k), f"offset {off} ps, {k} clocks after release: {got}"
        # Assert again between edges: at once, no clock edge needed.
        await RisingEdge(dut.clk)
        await Timer(ps((off + 7000) % 20000) or 1, unit="ps")
        dut.rst_n.value = 0
        t_dn = get_sim_time("ps")
        await Timer(1, unit="ps")
        assert int(leaf.value) == 0 and get_sim_time("ps") == t_dn + 1, f"offset {off}: reset not asserted at once"
        assert first_movers(dut) == (0, 0, 0, 0), f"offset {off}: state after assert {first_movers(dut)}"
        await ClockCycles(dut.clk, 2)
    dut._log.info(f"{len(OFFSETS)} release offsets, block reset always at the second clock edge")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_release_sweep_chip_answers(dut):
    """For a release at each of eight offsets the chip answers STATUS with its reset
    state, loads a program and runs it (pins only, so it also runs at gate level)."""
    b, _ = await begin(dut)
    for off in OFFSETS[::3]:
        await release_at(dut, off)
        await ClockCycles(dut.clk, 5)
        st = (await b.xfer([0x03] + [0] * 11))[1:]
        assert st[:5] == [0] * 5 and st[5] == 0x50 and st[6:] == [0] * 5, f"offset {off} ps: STATUS {st}"
        await b.run_program(text="ldi r0, 0xA5\ntxb r0\nlow 2\nhalt\n")
        assert await b.recv(1) == [0xA5], f"offset {off} ps"
        assert int(dut.uio_oe.value) == 0x04 and b.level(2) == 0, f"offset {off} ps: pin 2 not driven"
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 2)
        assert int(dut.uio_oe.value) == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_assert_without_clock(dut):
    """With the clock stopped (high or low) and a hart driving a pin, rst_n low releases
    the pins and clears the outputs at once; they stay so when rst_n rises without a
    clock, and through the first two edges after the clock returns."""
    for level in (0, 1):
        b = Bench(dut)
        clock = cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        dut.ena.value = 1
        dut.ui_in.value = b.ui
        dut.ext_oe.value = 0
        dut.ext_out.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 3)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
        await b.run_program(text="ldi r0, 0x3F\ngpo r0\nlow 1\nlow 5\nhalt\n")
        await ClockCycles(dut.clk, 20)
        assert int(dut.uio_oe.value) == 0x22 and (int(dut.uo_out.value) >> 2) == 0x3F
        await (RisingEdge(dut.clk) if level else FallingEdge(dut.clk))
        clock.cancel()
        await Timer(ps(3000), unit="ps")
        assert int(dut.clk.value) == level
        dut.rst_n.value = 0
        t_dn = get_sim_time("ps")
        await Timer(1, unit="ps")
        if SDF:
            while get_sim_time("ps") - t_dn < RST_SETTLE_PS and not all(
                    s.value.is_resolvable and int(s.value) == 0 for s in (dut.uo_out, dut.uio_out, dut.uio_oe)):
                await Timer(10, unit="ps")
            dut._log.info(f"clock stopped {level}: outputs 0 {get_sim_time('ps') - t_dn:.0f} ps after rst_n low")
        out = (int(dut.uo_out.value), int(dut.uio_out.value), int(dut.uio_oe.value))
        assert out == (0, 0, 0), f"clock stopped {level}: outputs after rst_n low {out}"
        await Timer(ps(50000), unit="ps")
        dut.rst_n.value = 1
        await Timer(ps(50000), unit="ps")
        out = (int(dut.uo_out.value), int(dut.uio_out.value), int(dut.uio_oe.value))
        assert out == (0, 0, 0), f"clock stopped {level}: outputs after rst_n high, no clock {out}"
        if not GL:
            assert int(dut.user_project.u_core.rst_n.value) == 0, "blocks left reset without a clock"
        clock = cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        await ClockCycles(dut.clk, 6)
        st = (await b.xfer([0x03] + [0] * 7))[1:]
        assert st == [0, 0, 0, 0, 0, 0x50, 0], f"clock stopped {level}: STATUS after the clock returned {st}"
        clock.cancel()
        await Timer(CLK_PS, unit="ps")


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_short_and_repeated_reset(dut):
    """A rst_n pulse of 2 ns between two clock edges resets everything; rst_n falling
    again one edge after it rose keeps the blocks in reset (no half-released state), and
    the release is two edges after the last rise."""
    b, t_ref = await begin(dut)
    leaf = dut.user_project.u_core.rst_n
    await release_at(dut, 0)
    await ClockCycles(dut.clk, 5)
    await b.run_program(text="low 3\nhalt\n")
    await ClockCycles(dut.clk, 20)
    assert int(dut.uio_oe.value) == 0x08
    assert int(dut.user_project.u_shm.ic.value) == 128, "zero fill over"
    # 2 ns pulse, 6 ns after a rising edge: no clock edge inside it.
    await RisingEdge(dut.clk)
    await Timer(ps(6000), unit="ps")
    dut.rst_n.value = 0
    await Timer(ps(2000), unit="ps")
    dut.rst_n.value = 1
    t_rel = get_sim_time("ps")
    await Timer(1, unit="ps")
    assert int(dut.uio_oe.value) == 0 and int(leaf.value) == 0, "short pulse did not reset"
    assert int(dut.user_project.u_shm.ic.value) == 0, "zero fill counter not reset"
    await RisingEdge(leaf)
    assert get_sim_time("ps") == next_edge(t_ref, t_rel, 2)
    # Rise, one edge, fall, rise: the first rise must not release anything.
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 2)
    await release_at(dut, 4000)
    await RisingEdge(dut.clk)              # rst_m is 1 now, rst_s still 0
    await Timer(ps(4000), unit="ps")
    dut.rst_n.value = 0
    await Timer(ps(3000), unit="ps")
    dut.rst_n.value = 1
    t_rel = get_sim_time("ps")
    await Timer(1, unit="ps")
    assert int(leaf.value) == 0, "released by the first rise"
    await RisingEdge(leaf)
    assert get_sim_time("ps") == next_edge(t_ref, t_rel, 2), "release not two edges after the last rise"
