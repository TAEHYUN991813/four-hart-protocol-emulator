# 외부 host 최상위(zcu104_pe_ext_top)의 J55, J87 포트에 host 라이브러리의 bring-up 을 가해 통과하는지와 reset 처리(짧은 glitch 무시, VIO hold)를 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The host library against fpga/zcu104/zcu104_pe_ext_top.v, through the ports the
NUCLEO-G474RE is wired to (tb_ext.v). The Xilinx primitives and the VIO/ILA are replaced
by xilinx_stubs.v, so this checks the logic of the top (which chip pin is on which port,
the tied inputs, the reset path); it says nothing about the placed design, its I/O
standards and pulls, or timing.

  test_ext_top_bringup_j55   nine wires on J55: the sequence passes, the lines that have
                             no wire are skipped (with CTRL=1 the gpo0 wire is missing
                             and step gpio must fail)
  test_ext_top_bringup_uio   with the eight J87 lines driven and read by the host too
  test_ext_top_reset         a 30 ns low glitch on RST_N does not reset the chip, 10
                             clocks low do, and the VIO hold bit keeps it in reset
"""
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

from host_cocotb import CocotbPins, in_thread
from cocotb.task import resume
from pehost.bringup import FAIL, PASS, SKIP, STEPS
from pehost.chip import CHIP_ID, Chip
from pehost.images import IMAGES
from pehost.pins import PartialPins
from test_host_bringup import bringup, statuses

CTRL = bool(os.environ.get("EXT_CTRL"))
J55_ONLY = dict(ui=0x0F, uo=0x07, uio=0x00)
J55_J87 = dict(ui=0x0F, uo=0x07, uio=0xFF)


class ExtTopPins(CocotbPins):
    """CocotbPins on tb_ext: the test drives the 300 MHz board clock (3.334 ns here) and
    counts the chip clock the top makes from it."""

    def __init__(self, dut):
        CocotbPins.__init__(self, dut, pulldown=0)

    async def _clock(self, hz):
        if not self.started:
            dut = self.dut
            dut.ui_in.value = 0x02
            dut.rst_n.value = 1
            self._ext()
            cocotb.start_soon(Clock(dut.clk_300, 3334, unit="ps").start())
            self.started = True
            await ClockCycles(dut.clk, 40)   # clock locked, reset filter passed

    async def _glitch(self, ns):
        """RST_N low for ns, not aligned to the chip clock."""
        await Timer(7, unit="ns")
        self.dut.rst_n.value = 0
        await Timer(ns, unit="ns")
        self.dut.rst_n.value = 1
        await ClockCycles(self.dut.clk, 20)

    async def _hold(self, on):
        self.dut.u_top.u_vio.hold.value = 1 if on else 0
        await ClockCycles(self.dut.clk, 20)


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_ext_top_bringup_j55(dut):
    steps = ("id", "gpio") if CTRL else STEPS
    b = await in_thread(bringup, dut, PartialPins(ExtTopPins(dut), **J55_ONLY), steps)
    got = statuses(b)
    if CTRL:
        dut._log.info(f"CONTROL gpo0_open: {got}")
        assert got == {"id": PASS, "gpio": FAIL}, got
        return
    want = {s: PASS for s in STEPS}
    want["board"] = want["uio_in"] = SKIP
    assert got == want, {s: got[s] for s in got if got[s] != want[s]}
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio", "uio_out"], b.skipped


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=CTRL)
async def test_ext_top_bringup_uio(dut):
    steps = ("id", "gpio", "uio_out", "uio_in", "i2c")
    b = await in_thread(bringup, dut, PartialPins(ExtTopPins(dut), **J55_J87), steps)
    got = statuses(b)
    assert got == {s: PASS for s in steps}, got


def reset_checks(dut, pins):
    pins.clock(50_000_000)
    c = Chip(pins)
    c.hard_reset()
    seen = []
    c.load_image(IMAGES["echo"], None, 0)
    c.run(1)
    seen.append(("running", c.status().run))
    resume(pins._glitch)(30)                    # shorter than four chip clocks
    seen.append(("after a 30 ns glitch", c.status().run))
    c.hard_reset()                              # 10 clocks low
    st = c.status()
    seen.append(("after hard_reset", st.run, st.chip_id))
    c.run(1)
    resume(pins._hold)(True)
    seen.append(("VIO hold", c.status_raw(16)))
    resume(pins._hold)(False)
    st = c.status()
    seen.append(("VIO released", st.run, st.chip_id))
    return seen


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=CTRL)
async def test_ext_top_reset(dut):
    seen = await in_thread(reset_checks, dut, ExtTopPins(dut))
    dut._log.info(f"RESET {seen}")
    assert seen[0] == ("running", 1)
    assert seen[1] == ("after a 30 ns glitch", 1), "a 30 ns glitch on RST_N reset the chip"
    assert seen[2] == ("after hard_reset", 0, CHIP_ID)
    assert seen[3] == ("VIO hold", [0] * 16), "the chip answers while the VIO holds it in reset"
    assert seen[4] == ("VIO released", 0, CHIP_ID)
